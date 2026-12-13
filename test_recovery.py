"""Fault injection for 0.2.4. No SSH, sampler, real sudo or service commands."""
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

import activity
import pi_create
import pi_reader
import provision as setup
import review
import send
import transport
from test_send import example


class Transfers(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.path=self.folder/"job.rcp"
        self.path.write_bytes(example())
        self.job=send.parse(example())
        self.status=dict(last={},disk="fake",ready=True,protocol=4)
        self.marker=self.folder/"pending.json"
        self.host="pi@example"
        self.op="1"*32

    def lose_reply(self):
        with patch("send.check_status",return_value=self.status), \
             patch("send.subprocess.run",side_effect=subprocess.TimeoutExpired(["ssh"],1)) as ssh:
            with self.assertRaises(subprocess.TimeoutExpired):
                send.submit(self.job,self.host,folder=self.folder,operation=self.op)
            with self.assertRaisesRegex(ValueError,"unresolved"):
                send.submit(self.job,self.host,folder=self.folder)
            ssh.assert_called_once()
        self.assertTrue(self.marker.exists())

    def test_lost_reply_never_resends(self):
        self.lose_reply()
        reply=dict(send.expected(self.job),operation=self.op,program_number=3)
        self.status["last"]=dict(operation=self.op,disk="fake",state="complete",result=reply)
        with patch("send.subprocess.run") as ssh:
            self.assertIn("Verified",send.reconcile(self.folder,self.host,self.status))
            ssh.assert_not_called()
        self.assertFalse(self.marker.exists())

    def test_unknown_or_wrong_disk(self):
        self.lose_reply()
        for status in (self.status,dict(self.status,disk="other")):
            with self.assertRaises((ValueError,RuntimeError)):
                send.reconcile(self.folder,self.host,status)
        with self.assertRaises(ValueError):
            send.reconcile(self.folder,self.host,dict(self.status,disk="other"),True)
        self.assertTrue(self.marker.exists())
        self.assertIn("No resend",send.reconcile(self.folder,self.host,self.status,True))

    def test_reject_bad_receipt(self):
        self.lose_reply()
        reply=dict(send.expected(self.job),verified=None,operation=self.op,program_number=0)
        self.status["last"]=dict(operation=self.op,disk="fake",state="complete",result=reply)
        with self.assertRaisesRegex(ValueError,"receipt"):
            send.reconcile(self.folder,self.host,self.status)
        self.assertTrue(self.marker.exists())

    def test_overlap_blocked(self):
        with send.transfer_lock(self.folder),patch("review.submit") as submit:
            self.assertFalse(review.review(self.path,self.host,Mock()))
            submit.assert_not_called()

    def test_saved_before_summary(self):
        with patch("review.submit",return_value=dict(program="TEST",program_number=2,groups=1)), \
             patch("review.publish",side_effect=[None,OSError("full")]):
            self.assertTrue(review.review(self.path,self.host,Mock()))
        self.assertTrue(json.loads(self.path.with_suffix(".result.json").read_text())["success"])
        self.assertTrue(self.path.exists())

    def test_opt_in_audio_removal(self):
        (self.folder/"remove-audio.enabled").touch()
        with patch("review.submit",return_value=dict(program="TEST",program_number=2,groups=1)):
            self.assertTrue(review.review(self.path,self.host,Mock()))
        self.assertFalse(self.path.exists())

    def test_log_limit(self):
        with patch("activity.folder",self.folder):
            (self.folder/"logging.enabled").touch()
            log=self.folder/"aspi.log"
            with log.open("wb") as f:
                f.truncate(5*1024*1024)
            activity.record("next")
            self.assertIn("next",log.read_text())
            self.assertTrue((self.folder/"aspi.previous.log").exists())

    def test_disk_restore_precedes_success(self):
        saved=("disk","info")
        job=dict(self.job,operation=self.op,previous="",disk=pi_reader.disk_id(saved))
        events=[]
        def record(item):
            events.append(item["state"])
        with patch("pi_reader.run",return_value="0"),patch("pi_reader.latest",return_value={}), \
             patch("pi_reader.record_write",side_effect=record),patch("pi_reader.remember_disk"), \
             patch("pi_reader.finish_disk",side_effect=lambda _:events.append("restored")), \
             patch("pi_create.upload",return_value={}):
            pi_create.commit_write(job,(),Mock(),saved)
        self.assertEqual(events,["started","restored","complete"])

    def test_restore_failure_never_completed(self):
        saved=("disk","info")
        job=dict(self.job,operation=self.op,previous="",disk=pi_reader.disk_id(saved))
        with patch("pi_reader.run",return_value="0"),patch("pi_reader.latest",return_value={}), \
             patch("pi_reader.record_write") as record,patch("pi_reader.remember_disk"), \
             patch("pi_reader.finish_disk",side_effect=OSError("disk")),patch("pi_create.upload",return_value={}):
            with self.assertRaises(OSError):
                pi_create.commit_write(job,(),Mock(),saved)
        self.assertEqual(record.call_args.args[0]["state"],"inspect")

    def test_stale_write_refused_before_bus(self):
        job=dict(self.job,operation=self.op,previous="",disk="unknown")
        with patch("pi_reader.latest",return_value=dict(operation=self.op)),patch("pi_reader.run") as run:
            with self.assertRaisesRegex(ValueError,"history"):
                pi_create.commit_write(job,(),Mock(),("disk","info"))
            run.assert_not_called()

    def test_different_keys(self):
        self.assertNotEqual(transport.identity("pi@a"),transport.identity("pi@b"))
        self.assertEqual(transport.identity("pi@a"),transport.identity("admin@A"))


class Installer(unittest.TestCase):
    def test_resume_after_key_removal(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            root=base/"managed"
            key=root/".ssh"/"authorized_keys"
            gate=root/"gateway"
            manifest=root/"installed.sha256"
            journal=base/"pending"
            rule=base/"rule"
            account=None
            pub="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI"+"A"*43
            src={"gateway":"pass","create":"pass","read":"pass"}
            def run(*cmd):
                nonlocal account
                if cmd[0]=="useradd":
                    account=SimpleNamespace(pw_dir=str(root),pw_shell=str(gate),pw_uid=999)
                if cmd[0]=="userdel":
                    account=None
                return {"systemctl":"active","id":"recycle"}.get(cmd[0],"")
            def put(path,text,mode):
                path.write_text(text)
            with patch.multiple(setup,ROOT=root,KEY=key,GATE=gate,MANIFEST=manifest,JOURNAL=journal,
                                RULE=rule,FILES=(gate,root/"read",root/"create",key,rule),
                                put=put,run=run,safe=lambda p:p.stat(),find_user=lambda:account,
                                sync_dir=lambda p:None),patch("provision.os.access",return_value=True):
                setup.install_locked("Install",pub,False,src)
                def fail(path,text,mode):
                    if path==gate:raise OSError("interrupted")
                    put(path,text,mode)
                with patch("provision.put",side_effect=fail),self.assertRaises(OSError):
                    setup.install_locked("Install",pub,True,src)
                self.assertFalse(key.exists())
                self.assertTrue(journal.exists())
                with patch("provision.journal_secure",return_value=True):
                    with self.assertRaises(RuntimeError):
                        setup.install_locked("Install",pub,False,src)
                    setup.install_locked("Install",pub,True,src)
                self.assertTrue(key.exists())
                self.assertFalse(journal.exists())
                self.assertIn("create",rule.read_text())
                setup.install_locked("Remove",pub,False,{})
                self.assertFalse(root.exists())
                self.assertIsNone(account)
