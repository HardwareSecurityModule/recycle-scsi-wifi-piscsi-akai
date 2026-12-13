import unittest
from unittest.mock import Mock,patch
from pathlib import Path
from send import parse,decode_job,describe
import pi_create
from receive import encode_name

def record(flag,d):
    return bytes([flag])+len(d).to_bytes(4,"little")+d


def block(code,h,index=0):
    prefix=bytes([240,71,0,code,72,0,0])+(bytes([index]) if code==9 else b"")
    return record(0,prefix+bytes(i for b in h for i in (b&15,b>>4))+bytes([247]))


def example():
    h,p,k=(bytearray(192) for _ in range(3))
    h[0],p[0],k[0]=3,1,2
    h[3:15]=p[3:15]=k[34:46]=encode_name("TEST")
    for j in (58,82,106):
        k[j:j+12]=bytes([10])*12
    h[26]=1
    p[42]=1
    return block(11,h)+record(128,bytes(2))+block(7,p)+block(9,k)+record(255,b"")


class TestSend(unittest.TestCase):
    def capture(self,data):
        import tempfile
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path=Path(folder.name)/"transfer.rcp"
        path.write_bytes(data)
        return path

    def test_convert(self):
        self.assertEqual(describe(parse(example())),dict(program="TEST",groups=1,samples={"TEST":1}))

    def test_slice_mapping(self):
        from review import review
        p=bytearray(192)
        p[0],p[42]=1,4
        p[3:15]=encode_name("DRUMS")
        audio,groups=[],[]
        for i in range(4):
            h,k=bytearray(192),bytearray(192)
            h[0],h[26],k[0]=3,1,2
            k[3]=k[4]=36+i
            h[3:15]=k[34:46]=encode_name(f"HIT{i+1}")
            for j in (58,82,106):
                k[j:j+12]=bytes([10])*12
            audio.extend([block(11,h),record(128,bytes(2))])
            groups.append(block(9,k,i))
        path=self.capture(b"".join(audio+[block(7,p)]+groups+[record(255,b"")]))
        dialog=Mock(return_value=6)
        with patch("review.submit") as submit:
            submit.return_value=dict(program="DRUMS",program_number=2,verified=[1]*4,groups=4)
            self.assertTrue(review(path,"pi@example",dialog))
        dialog.assert_not_called()
        self.assertIn("36   HIT1\n37   HIT2\n38   HIT3\n39   HIT4",(path.parent/"last-transfer.txt").read_text())

    def test_large_upload_rejected_before_ssh(self):
        import base64
        job=parse(example())
        h=bytearray.fromhex(job["samples"][0]["header"])
        h[26:30]=(447430).to_bytes(4,"little")
        job["samples"][0].update(header=h.hex(),pcm=base64.b64encode(bytes(447430*2)).decode())
        with self.assertRaisesRegex(ValueError,"Alpha limit"):
            decode_job(job)

    def test_incomplete(self):
        for d in [example()[:-1],example()[:-5],example()*2,example()[397:]]:
            with self.assertRaises(ValueError):
                parse(d)

    def test_duplicate(self):
        s=Mock()
        s.names.return_value=["TEST"]
        s.request.return_value=b"\0\0"
        with self.assertRaisesRegex(ValueError,"duplicate"):
            pi_create.upload(s,decode_job(parse(example())))
        s.send.assert_not_called()
        s.bus.command.assert_not_called()

    def test_ack(self):
        s=Mock()
        s.bus.receive.return_value=bytes.fromhex("f07e007f00f7")
        pi_create.write(s,11,bytes(2),bytes(150))
        s.bus.receive.return_value=bytes.fromhex("f07e007e00f7")
        with self.assertRaises(ValueError):
            pi_create.write(s,11,bytes(2),bytes(150))

    def test_no_dangling_samples(self):
        job=parse(example())
        job["samples"]=[]
        with self.assertRaises(ValueError):
            decode_job(job)

    def test_review(self):
        from review import review
        import json
        for verify in (False,True):
            path=self.capture(example())
            if verify:(path.parent/"verify-audio.enabled").touch()
            with patch("review.submit") as submit:
                dialog=Mock()
                submit.return_value=dict(program="TEST",program_number=1,verified={} if verify else None,groups=1)
                self.assertTrue(review(path,"pi@example",dialog))
                submit.assert_called_once()
                self.assertEqual(submit.call_args.args[0].get("verify_audio",True),verify)
                dialog.assert_not_called()
                result=json.loads(path.with_suffix(".result.json").read_text())
                self.assertEqual(result["verified"],verify)
                self.assertTrue(result["success"])
                self.assertIn("Verified" if verify else "Sent",(path.parent/"last-transfer.txt").read_text())

    def test_optional_readback(self):
        import base64
        job=parse(example())
        samples,p,groups=decode_job(job)
        h,pcm=samples["TEST"]
        for verify in (False,True):
            s=Mock()
            s.names.side_effect=[[],[],["TEST"],["TEST"]]
            s.block.side_effect=[h,p,groups[0]]
            s.bus.receive.return_value=bytes.fromhex("f07e007f00f7")
            s.download.return_value={"data":base64.b64encode(h+pcm)}
            with patch("pi_create.programs",side_effect=[[],[],["TEST"]]),patch("pi_create.write"):
                result=pi_create.upload(s,(samples,p,groups),verify)
            self.assertEqual(s.download.call_count,int(verify))
            self.assertEqual(s.block.call_count,3)
            self.assertEqual(result["verified"] is not None,verify)
            self.assertEqual(result["created"],["TEST"])

    def test_activity(self):
        import activity,pi_reader,io,contextlib
        from types import SimpleNamespace
        folder=self.capture(example()).parent
        with patch.object(activity,"folder",folder):
            request={"action":"create"}
            activity.begin(request)
            self.assertNotIn("trace",request)
            self.assertFalse((folder/"aspi.log").exists())
            (folder/"logging.enabled").touch()
            activity.begin(request)
            bus=pi_reader.Bus(folder,request["trace"])
            output=io.StringIO()
            with patch.object(bus,"_command"),contextlib.redirect_stderr(output):
                bus.command(bytes.fromhex("0c0000000680"),data=b"SECRET")
            reply=SimpleNamespace(stderr=output.getvalue().encode()+b"failure",returncode=1)
            self.assertEqual(activity.finish(request,reply),"failure")
            log=(folder/"aspi.log").read_text()
            self.assertIn("PI seq=1 target=6:0 cdb=[0c 00 00 00 06 80]",log)
            self.assertNotIn("SECRET",log)

    def test_failed_transfer_reports_once(self):
        from review import review
        path,dialog=self.capture(example()),Mock()
        with patch("review.submit",side_effect=RuntimeError("duplicate")) as submit:
            self.assertFalse(review(path,"pi@example",dialog))
            submit.assert_called_once()
            dialog.assert_called_once()
            self.assertEqual(dialog.call_args.args[1],0x10)
            self.assertIn("duplicate",dialog.call_args.args[0])

    def test_slot_changed(self):
        s=Mock()
        s.names.return_value=[]
        s.request.return_value=bytes(2)
        s.names.side_effect=[[],["CHANGED"]]
        with self.assertRaisesRegex(ValueError,"catalog changed"):
            pi_create.upload(s,decode_job(parse(example())))
        s.send.assert_not_called()
