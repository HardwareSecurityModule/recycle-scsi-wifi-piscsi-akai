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


from contextlib import contextmanager


@contextmanager
def transfer_lock(folder):
    """Serialize desktop submissions and recovery. Windows releases the lock on exit."""
    import msvcrt
    folder.mkdir(exist_ok=True)
    with (folder/"transfer.lock").open("a+b") as stream:
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as exc:
            raise RuntimeError("Another transfer is running. Wait for its result.") from exc
        yield


def check_status(host):
    result=subprocess.run(transfer_command(host,"read"),
        input=b'{"action":"check","kind":"sample","channel":0}',
        capture_output=True, timeout=35, creationflags=subprocess.CREATE_NO_WINDOW)
    require(result.returncode==0,"Pi busy or unavailable. Check the connection and disk ID 5.")
    status=json.loads(result.stdout)
    require(status.get("ready") is True and status.get("protocol")==4,
            "Use Set up Pi to update the bridge helpers.")
    return status


def expected(job):
    samples,p,g=decode_job(job)
    return dict(program=name(p[3:15]),groups=len(g),created=list(samples),
                verified={k:hashlib.sha256(v[1]).hexdigest() for k,v in samples.items()}
                         if job.get("verify_audio",True) else None)


def validate(reply,pending):
    require(reply.get("operation")==pending["operation"] and
            all(k in reply and reply[k]==v for k,v in pending["expected"].items())
            and type(reply.get("program_number")) is int and 0<=reply["program_number"]<128,
            "Invalid transfer receipt")
    return reply


def atomic(path,data):
    import tempfile
    with tempfile.NamedTemporaryFile("w",dir=path.parent,delete=False,encoding="utf8") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(f.name,path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def submit(job,host,*,folder=None,operation=None):
    import secrets
    details=expected(job)
    folder=folder or activity.folder
    folder.mkdir(exist_ok=True)
    marker=folder/"pending.json"
    require(not marker.exists(),"Earlier send unresolved. Use Check Pi before sending.")
    status=check_status(host)
    require(status.get("model","S1000")=="S1000","RAM creation requires the S1000 profile")
    job=dict(job,operation=operation or secrets.token_hex(16),
             previous=status["last"].get("operation",""),disk=status["disk"])
    activity.begin(job)
    raw=json.dumps(job).encode("ascii")
    require(len(raw)<48000000,"Too much audio")
    pending=dict(host=host,operation=job["operation"],disk=job["disk"],expected=details)
    # Only one worker can pass this point, even when ReCycle submits twice.
    with marker.open("x",encoding="utf8") as f:
        json.dump(pending,f)
        f.flush()
        os.fsync(f.fileno())
    result=subprocess.run(transfer_command(host,"create"),
                          input=raw,capture_output=True,timeout=600,creationflags=subprocess.CREATE_NO_WINDOW)
    error=activity.finish(job,result)
    if result.returncode:
        raise RuntimeError(error[:400] or "Connection lost; inspect RAM")
    reply=validate(json.loads(result.stdout),pending)
    if operation is None:  # direct CLI
        atomic(folder/(job["operation"]+".result.json"),json.dumps(reply))
        marker.unlink()
    return reply


def reconcile(folder,host,status,acknowledge=False):
    marker=folder/"pending.json"
    if not marker.exists():
        return ""
    pending=json.loads(marker.read_text())
    op=pending["operation"]
    require(pending["host"]==host and pending["disk"]==status["disk"],
            "Use the original Pi and disk for the unresolved transfer.")
    last=status["last"]
    if last.get("operation")==op and last.get("state")=="complete" and last.get("disk")==pending["disk"]:
        result=validate(last["result"],pending)
        verb="Verified" if result["verified"] is not None else "Sent"
        msg=f"{verb} {result['program']} (recovered Pi receipt {op[:8]}). MIDI program {result['program_number']}."
        success=True
    elif acknowledge:
        msg=f"Inspection acknowledged for {op[:8]}. No resend. Audio outcome unknown."
        success=False
    else:
        raise RuntimeError(f"Unknown outcome {op[:8]}. Check RAM and disk ID 5 before clearing.")
    atomic(folder/(op+".recovery.json"),json.dumps(dict(success=success,message=msg)))
    atomic(folder/"last-transfer.txt",msg)
    marker.unlink()
    return msg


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
        with transfer_lock(activity.folder):
            print(submit(job,args.create))
