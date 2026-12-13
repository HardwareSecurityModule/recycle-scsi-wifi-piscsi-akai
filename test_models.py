"""Synthetic responses only. No adapter, SSH or hardware needed."""
import base64
import json
import os
import unittest
from unittest.mock import Mock, patch, call

import admin
import pi_reader as pi
import receive


def inquiry(product):
    return bytes(8)+b"AKAI EMI"+product.ljust(16)+b"2.00"


def packet(seq):
    # Signed bit patterns 0x8000, 0xffff, zero and 0x7fff.
    body=bytes([126,0,2,seq,64,0,0,127,127,96,0,0,0,63,127,96])+bytes(108)
    checksum=0
    for b in body:
        checksum ^= b
    return bytes([240])+body+bytes([checksum,247])


class Profiles(unittest.TestCase):
    def test_inquiry(self):
        for model in pi.XL_MODELS:
            bus=Mock()
            bus.command.return_value=inquiry(model.encode()+b" SAMPLER")
            self.assertIn(model,pi.identify_xl(bus,model))
            bus.command.assert_called_once_with(bytes.fromhex("120000002400"),read=36)

    def test_wrong_device_restores_disk_before_mode(self):
        bus=Mock()
        bus.command.return_value=inquiry(b"S3000")
        with patch.multiple(pi, CONFIGURED_MODEL="S3000XL",run=Mock(return_value="0"),
                            disk=Mock(return_value="disk"),remember_disk=Mock(),finish_disk=Mock()):
            with self.assertRaisesRegex(RuntimeError,"INQUIRY"):
                pi.transaction(dict(action="list",kind="sample",channel=0,model="S3000XL"),bus)
            pi.finish_disk.assert_called_once_with("disk")
            bus.mode.assert_not_called()
            bus.send.assert_not_called()

    def test_profile_enforced_before_disk(self):
        with patch.object(pi,"CONFIGURED_MODEL","S2000"), patch.object(pi,"run") as run:
            for args in ({},{"model":"S1000"},{"model":"S3000XL"}):
                with self.assertRaisesRegex(ValueError,"profile"):
                    pi.transaction(dict(action="list",kind="sample",channel=0,**args),Mock())
            run.assert_not_called()

    def test_no_writer(self):
        for model in (*pi.XL_MODELS,"S3000","other"):
            with self.assertRaises(ValueError):
                admin.setup("pi@test",True,"Install",model)
            with self.assertRaises(ValueError):
                admin.check("pi@test",True,model=model)

    def test_extended_block(self):
        bus=Mock()
        bus.command.return_value=bytes(3)
        prefix=bytes.fromhex("01010000004001")
        bus.receive.return_value=bytes.fromhex("f047002c48")+prefix+b"\x03\x0a"*192+b"\xf7"
        sampler=pi.ExtendedSampler(bus,0)
        self.assertEqual(sampler.block(10,pi.number(129)),bytes([163])*192)
        bus.send.assert_called_once_with(bytes.fromhex("f047002b48")+prefix+b"\xf7")
        with self.assertRaises(ValueError):
            sampler.block(10,bytes(2))

    def test_sds_stream(self):
        bus=Mock()
        sampler=pi.ExtendedSampler(bus,0)
        data=packet(0)+packet(1)
        sampler.pending=Mock(side_effect=[0,10,len(data)-10])
        sampler.chunk=Mock(side_effect=[data[:10],data[10:]])
        pcm=sampler.read_audio(bytes(2),41)
        self.assertEqual(len(pcm),82)
        self.assertEqual(pcm[:8],bytes.fromhex("0080ffff0000ff7f"))
        self.assertEqual(pcm[-2:],b"\x00\x80")
        self.assertEqual(bus.send.call_args_list,[
            call(bytes.fromhex("f047000c48000000000000290000000100f7")),
            call(bytes.fromhex("f07e007f00f7")),call(bytes.fromhex("f07e007f01f7"))])
        bus.mode.assert_not_called()

    def test_corruption(self):
        bad=bytearray(packet(0))
        bad[5]^=1
        for data in (bad,packet(1),packet(0)[:-1]):
            with self.assertRaises(ValueError):
                pi.decode_packet(data,0,0)

    def test_limit_before_request(self):
        bus=Mock()
        with self.assertRaisesRegex(ValueError,"8192"):
            pi.ExtendedSampler(bus,0).read_audio(bytes(2),8193)
        bus.send.assert_not_called()

    def test_windows_fetch(self):
        header=bytearray([3])+bytearray(191)
        header[3:15]=receive.encode_name("TEST")
        header[26]=1
        header[-1]=93
        raw=bytes(header)+b"\x80\x01"
        reply=dict(model="S2000",data=base64.b64encode(raw).decode())
        with patch.dict(os.environ,RECYCLE_PI="pi@test",RECYCLE_MODEL="S2000"), \
                patch.object(receive,"transfer_command",return_value=[]), \
                patch.object(receive,"report"), patch.object(receive.subprocess,"run") as run:
            run.return_value=Mock(returncode=0,stdout=json.dumps(reply),stderr=b"")
            self.assertEqual(receive.fetch(header[3:15].hex().upper()),raw)
            self.assertEqual(json.loads(run.call_args.kwargs["input"])["model"],"S2000")
