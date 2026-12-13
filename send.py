"""Decode a complete ReCycle transmit capture. Preview unless explicitly approved."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from transport import transfer_command
import activity

from pi_create import decode_job, require
from pi_reader import name


def parse(data):
    pos=0
    samples=[]
    groups=[]
    program=None
    remaining=0
    end=False
    while pos<len(data):
        require(pos+5<=len(data),"Truncated capture")
        flag=data[pos]
        n=int.from_bytes(data[pos+1:pos+5],"little")
        pos+=5
        require(pos+n<=len(data),"Truncated record")
        d=data[pos:pos+n]
        pos+=n
        if flag==255:
            require(n==0 and remaining==0,"Incomplete capture")
            end=True
            continue
        require(not end,"More than one transmission. Select a single completed capture.")
        if flag==128:
            require(0<n<=remaining,"Unexpected audio length")
            samples[-1][1].extend(d)
            remaining-=n
            continue
        require(not remaining and flag==0 and n in (392,393) and d[:3]==b"\xf0\x47\0"
                and d[4]==72 and d[-1]==247,"Malformed or unsupported ReCycle transfer")
        fn=d[3]
        require(fn in (7,9,11) and n==392+(fn==9),"Unsupported block")
        raw=d[-385:-1]
        require(max(raw)<=15,"Invalid header nibbles")
        block=bytes(a+16*b for a,b in zip(raw[::2],raw[1::2]))
        if fn==11:
            require(program is None,"Sample after program")
            h=block[:22]+bytes(4)+block[26:136]+bytes(2)+block[138:141]+bytes(9)
            remaining=2*int.from_bytes(h[26:30],"little")
            samples.append((h,bytearray()))
        elif fn==7:
            require(program is None,"Multiple programs")
            program=block[:1]+bytes(2)+block[3:72]+bytes(78)
            # Limit polyphony to the original S1000's 16 voices.
            program=program[:17]+bytes([min(16,program[17])])+program[18:]
        else:
            require(program is not None and d[7]==len(groups),"Keygroup order")
            groups.append((block[:1]+bytes(2)+block[3:149]+bytes(1)).hex())
    require(end and program and groups,"No complete program in capture")
    job=dict(action="create",program=program.hex(),groups=groups,
             samples=[dict(header=h.hex(),pcm=base64.b64encode(pcm).decode()) for h,pcm in samples])
    decode_job(job)
    return job


def submit(job,host):
    require(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*@[A-Za-z0-9][A-Za-z0-9_.-]*",host),"Invalid host")
    decode_job(job)
    job=job.copy()
    activity.begin(job)
    raw=json.dumps(job).encode("ascii")
    require(len(raw)<48000000,"Too much audio")
    result=subprocess.run(transfer_command(host,"create"),
                          input=raw,capture_output=True,timeout=600,creationflags=subprocess.CREATE_NO_WINDOW)
    error=activity.finish(job,result)
    if result.returncode:
        raise RuntimeError(error[:400] or "Connection lost; inspect RAM")
    reply=json.loads(result.stdout)
    samples,p,g=decode_job(job)
    require(reply["program"]==name(p[3:15]) and reply["groups"]==len(g),
            "Invalid program report")
    if job.get("verify_audio",True):
        require(reply["verified"]=={k:hashlib.sha256(v[1]).hexdigest() for k,v in samples.items()},
                "Invalid verification report")
    else:
        require(reply["verified"] is None and reply["created"]==list(samples),
                "Invalid creation report")
    return reply


def describe(job):
    samples,p,g=decode_job(job)
    return dict(program=name(p[3:15]),groups=len(g),samples={k:len(v[1])//2 for k,v in samples.items()})


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("capture",type=Path)
    parser.add_argument("--create",metavar="USER@HOST")
    args=parser.parse_args()
    job=parse(args.capture.read_bytes())
    print(describe(job))
    if args.create:
        print(submit(job,args.create))
