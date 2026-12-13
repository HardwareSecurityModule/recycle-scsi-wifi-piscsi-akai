import base64
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import admin
import gateway
import pi_create
import pi_reader
import provision
import transport
import send
from test_send import example


class SecurityTests(unittest.TestCase):
    def test_no_admin_fallback(self):
        for op in ("read","create","can-write"):
            cmd=transport.transfer_command("pi@piscsi.local",op)
            self.assertEqual(cmd[-2:],["recycle@piscsi.local",op])
            for opt in ("IdentitiesOnly=yes","IdentityAgent=none","BatchMode=yes",
                        "StrictHostKeyChecking=yes",str(transport.identity("pi@piscsi.local"))):
                self.assertIn(opt,cmd)
            self.assertNotIn("pi@piscsi.local",cmd)
        for address in ("pi@x;y","x","root@-o","user@host\n"):
            with self.assertRaises(ValueError):
                transport.transfer_command(address,"read")

    def test_no_default_keys_when_missing(self):
        with tempfile.TemporaryDirectory() as d, patch("transport.KEY",Path(d)/"missing"):
            cmd=transport.transfer_command("pi@example","read")
            r=subprocess.run([cmd[0],"-G",*cmd[1:]],capture_output=True,text=True,check=True)
            self.assertEqual([x for x in r.stdout.splitlines() if x.startswith("identityfile ")],
                             ["identityfile none"])

    def test_no_shell(self):
        for args,cmd in [([], "read"),(["-c","sh"],"read"),(["-c","bridge"],None),
                         (["-c","bridge"],"read extra"),(["-c","bridge"],"create\n")]:
            with self.assertRaises(ValueError):
                gateway.dispatch(args,cmd)
        for op in ("read","create"):
            self.assertEqual(gateway.dispatch(["-c","bridge"],op),
                             ["/usr/bin/sudo","-n","--",(provision.ROOT/op).as_posix()])

    @patch("gateway.os.access",return_value=False)
    def test_can_write_disabled(self, access):
        with self.assertRaisesRegex(ValueError,"Writer disabled"):
            gateway.dispatch(["-c","bridge"],"can-write")

    def test_permissions(self):
        self.assertEqual(provision.rules(False),
                         'recycle ALL=(root) NOPASSWD: /usr/local/lib/recycle-bridge/read ""\n')
        self.assertEqual(provision.rules(True),provision.rules(False)+
                         'recycle ALL=(root) NOPASSWD: /usr/local/lib/recycle-bridge/create ""\n')

    def test_key(self):
        with tempfile.TemporaryDirectory() as d:
            key=Path(d)/"testkey"
            subprocess.run([transport.SSH.with_name("ssh-keygen.exe"),"-q","-t","ed25519",
                            "-N","","-f",key],check=True)
            pub=" ".join(key.with_suffix(".pub").read_text().split()[:2])
            self.assertEqual(provision.authorization(pub),'restrict,command="bridge" '+pub+'\n')
            with self.assertRaises(RuntimeError):
                provision.authorization(pub+'\n'+pub)

    def test_reject_unknown_fields(self):
        with patch("pi_reader.run") as run:
            for extra in ({"extra":True},{"channel":False},{"name":" "},{"name":"X"*13}):
                req={"action":"get","channel":0,"kind":"sample","name":"SINE"}
                with self.assertRaises(ValueError):
                    pi_reader.transaction({**req,**extra},None)
            run.assert_not_called()
        for field in ("root","sample"):
            job=send.parse(example())
            target=job if field=="root" else job["samples"][0]
            target["index"]=2
            with patch("send.subprocess.run") as run:
                with self.assertRaises(ValueError):
                    send.submit(job,"pi@example")
                run.assert_not_called()

    def test_setup_transport(self):
        pub="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI"+"A"*43
        with tempfile.TemporaryDirectory() as d, patch("admin.identity",return_value=Path(d)/"test"), patch("admin.LEGACY_KEY",Path(d)/"legacy"), \
                patch("admin.subprocess.check_output",return_value="/tmp/recycle.abcdefgh"), \
                patch("admin.subprocess.run") as run, patch("admin.check") as check:
            (Path(d)/"test").write_text("private-key-sentinel")
            (Path(d)/"test").with_suffix(".pub").write_text(pub)
            admin.setup("pi@example",False,"Install")
            data=run.call_args_list[1].kwargs["input"]
            compile(data,"setup.py","exec")
            self.assertNotIn(b"private-key-sentinel",data)
            self.assertIn(pub.encode(),data)
            check.assert_called_once_with("pi@example",False)
