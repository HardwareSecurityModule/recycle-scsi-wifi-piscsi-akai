import base64
import json
import os
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import pi_reader
import receive


class TestReader(unittest.TestCase):
    def test_reject_before_hardware(self):
        with patch.object(pi_reader, "run") as run:
            for other in [dict(action="put"), dict(action="delete"), dict(kind="program"),
                          dict(channel=1), dict(action="get",name=7)]:
                req=dict(action="list", kind="sample", channel=0)
                req.update(other)
                with self.assertRaises(ValueError):
                    pi_reader.transaction(req,None)
            run.assert_not_called()

    @patch.dict(os.environ, RECYCLE_PI="pi@example")
    @patch("receive.subprocess.run")
    def test_bad_keys(self,run):
        for key in ("put","FF"*12,"00;"*8,"0A"*12):
            with self.assertRaises(ValueError):
                receive.fetch(key)
        run.assert_not_called()

    @patch.dict(os.environ, RECYCLE_PI="pi@example")
    @patch("receive.subprocess.run")
    def test_sample(self,run):
        b=bytearray(152)
        b[0]=3
        b[3:15]=receive.encode_name("SINE")
        b[26]=1
        b[150:]=b"ab"
        run.return_value=SimpleNamespace(returncode=0,stdout=json.dumps({"data":base64.b64encode(b).decode()}))
        result=receive.fetch(b[3:15].hex().upper())
        self.assertEqual(len(result),194)
        self.assertEqual(result[192:],b"ab")
        self.assertEqual(json.loads(run.call_args.kwargs["input"]),dict(action="get",name="SINE",kind="sample",channel=0))
        with self.assertRaises(ValueError):
            receive.fetch(receive.encode_name("OTHER").hex().upper())

    @patch.dict(os.environ, RECYCLE_PI="pi@example")
    @patch("receive.subprocess.run")
    def test_duplicates(self,run):
        run.return_value=SimpleNamespace(returncode=0,stdout='{"names":["SINE","SINE"]}')
        with self.assertRaises(ValueError):
            receive.fetch("list")

class AlphaLimits(unittest.TestCase):
    def test_supported_single_request(self):
        from unittest.mock import Mock
        bus=Mock()
        sampler=pi_reader.Sampler(bus,0)
        bus.receive.return_value=bytes(447429*2)
        self.assertEqual(len(sampler.read_audio(bytes(2),447429)),894858)
        bus.send.assert_called_once()
        self.assertEqual(bus.send.call_args.args[0][7:15],bytes(4)+pi_reader.number(447429,4))
        with self.assertRaisesRegex(ValueError,"Alpha limit"):
            sampler.read_audio(bytes(2),447430)
        bus.send.assert_called_once()

class RangeTests(unittest.TestCase):
    def test_ranges(self):
        from unittest.mock import Mock
        import random
        for count in (256,131072,131073,623561):
            audio=random.Random(1).randbytes(count*2)
            bus=Mock()
            def read(n):
                frame=bus.send.call_args.args[0]
                offset=sum(x<<(i*7) for i,x in enumerate(frame[7:11]))
                length=sum(x<<(i*7) for i,x in enumerate(frame[11:15]))
                self.assertEqual(n,2*length)
                self.assertLessEqual(length,131072)
                return audio[2*offset:2*offset+n]
            bus.receive.side_effect=read
            self.assertEqual(pi_reader.Sampler(bus,0).experimental_read_ranges(bytes(2),count),audio)

    def test_overlap_mismatch(self):
        from unittest.mock import Mock
        bus=Mock()
        bus.receive.side_effect=[bytes(262144),bytes([1])*66]
        with self.assertRaisesRegex(RuntimeError,"Inconsistent"):
            pi_reader.Sampler(bus,0).experimental_read_ranges(bytes(2),131073)


class RestoreTests(unittest.TestCase):
    @patch("pi_reader.finish_disk")
    @patch("pi_reader.disk")
    @patch("pi_reader.run")
    @patch("pi_reader.remember_disk")
    def test_interrupted_read(self,remember,run,disk,restore):
        from unittest.mock import Mock,call
        run.return_value="0"
        bus=Mock()
        with patch.object(pi_reader.Sampler,"names",side_effect=TimeoutError("interrupted")):
            with self.assertRaisesRegex(TimeoutError,"interrupted"):
                pi_reader.transaction(dict(kind="sample",channel=0,action="list"),bus)
        self.assertEqual(bus.mode.call_args_list,[call("midi"),call("normal")])
        restore.assert_called_once_with(disk.return_value)

    @patch("pi_reader.finish_disk")
    @patch("pi_reader.disk")
    @patch("pi_reader.run")
    def test_check_never_stops_service(self,run,disk,restore):
        from unittest.mock import call
        disk.return_value=("fixture","disk")
        self.assertTrue(pi_reader.transaction(dict(kind="sample",channel=0,action="check"),None)["ready"])
        self.assertEqual(run.call_args_list,[call(pi_reader.EXECUTOR,"-v"),call("systemctl","is-active","piscsi")])
        restore.assert_not_called()

    @patch("pi_reader.disk")
    @patch("pi_reader.run")
    def test_reattach_only_when_empty(self,run,disk):
        from unittest.mock import call
        saved=("/images/one.hds","disk details")
        disk.return_value=saved
        run.return_value="no devices"
        pi_reader.restore(saved)
        self.assertEqual(run.call_args_list[-1],call("scsictl","-i","5","-c","attach","-t","hd","-f",saved[0]))
        run.reset_mock()
        run.return_value="| 5 | 0 | SCHD | /images/other.hds |"
        disk.return_value=("another","disk")
        with self.assertRaisesRegex(RuntimeError,"Disk details changed"):
            pi_reader.restore(saved)
        self.assertEqual(run.call_count,2)
