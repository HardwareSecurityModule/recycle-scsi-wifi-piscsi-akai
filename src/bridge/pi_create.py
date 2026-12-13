#!/usr/bin/python3 -I
"""New RAM items only. No user-supplied command or destination index."""
import base64
import hashlib
import json
import os
import runpy
import signal
import sys
import tempfile

if __name__ == "__main__":
    from types import SimpleNamespace
    io = SimpleNamespace(**runpy.run_path("/usr/local/lib/recycle-bridge/read"))
else:
    import pi_reader as io


def require(condition, message):
    if not condition:
        raise ValueError(message)


def decode_job(job):
    require(isinstance(job,dict) and set(job)-{"trace","verify_audio","operation","previous","disk"}=={"action","program","samples","groups"},
            "Unexpected request fields")
    require(isinstance(job["samples"],list) and 1<=len(job["samples"])<=99
            and isinstance(job["groups"],list) and 1<=len(job["groups"])<=99,
            "Invalid samples or keygroups")
    require(type(job.get("trace",False)) is bool and type(job.get("verify_audio",True)) is bool,
            "Expected boolean transfer options")
    require(job["action"] == "create", "Only new RAM items supported")
    program = bytes.fromhex(job["program"])
    groups = [bytes.fromhex(k) for k in job["groups"]]
    require(len(program)==150 and program[0]==1 and 1<=len(groups)==program[42]<=99,
            "Invalid program")
    require(io.name(program[3:15]) and program[15]<128, "Invalid program name or number")
    samples = {}
    for entry in job["samples"]:
        require(isinstance(entry,dict) and set(entry)=={"header","pcm"}, "Unexpected sample fields")
        h = bytes.fromhex(entry["header"])
        pcm = base64.b64decode(entry["pcm"],validate=True)
        require(len(h)==150 and h[0]==3 and len(pcm)==io.frames(h)*2, "Bad sample length")
        require(io.frames(h)<=447429, "Alpha limit is 447429 frames per sample")
        require(0<=int.from_bytes(h[30:34],"little")<=int.from_bytes(h[34:38],"little")<=io.frames(h),
                "Invalid playback range")
        name = io.name(h[3:15])
        require(name and name not in samples, "Blank or duplicate sample")
        require(not any(h[22:26]+h[136:138]), "Internal sample addresses must be zero")
        samples[name]=(h,pcm)
    require(1<=len(samples)<=99, "No samples or too many samples")
    refs=set()
    for k in groups:
        require(len(k)==150 and k[0]==2 and k[3]<=k[4]<=127, "Invalid keygroup")
        refs.update(io.name(k[i:i+12]) for i in (34,58,82,106))
    require(refs-{""}==set(samples), "Keygroups must refer only to this upload")
    return samples,program,groups


def programs(s):
    raw=s.request(2)
    require(len(raw)>=2 and len(raw)==2+12*(raw[0]+128*raw[1]),"Invalid program catalog")
    return [io.name(raw[i:i+12]) for i in range(2,len(raw),12)]


def write(s,fn,address,block):
    data=bytes(v for b in block for v in (b&15,b>>4))
    if fn==11:
        s.send(fn,address+data)
        ack=s.bus.receive()
        require(ack in (bytes.fromhex("f04700164800f7"),bytes.fromhex("f07e007f00f7")),
                "Unexpected SDATA acknowledgement "+ack[:20].hex())
        return
    reply=s.request(fn,address+data,22)
    require(reply==b"\0",f"Block {fn:02x} rejected: {reply.hex()}")


def upload(s,entries,verify_audio=True):
    samples,program,groups=entries
    title=io.name(program[3:15])
    previous=s.names()
    titles=programs(s)
    require(not set(samples).intersection(previous) and title not in titles,
            "Refusing duplicate sample or program name. Use a new name.")
    require(len(previous)+len(samples)<=255 and len(titles)<255,"Catalog full")
    # Never target an existing block. Allocate a distinct MIDI program number.
    headers=[s.block(6,io.number(i)) for i in range(len(titles))]
    require([io.name(h[3:15]) for h in headers]==titles,"Program catalog changed")
    free=set(range(128))-{h[15] for h in headers}
    require(free,"No free MIDI program number")
    number=program[15] if program[15] in free else min(free)
    program=program[:15]+bytes([number])+program[16:]
    checked={}
    for name,(h,pcm) in samples.items():
        require(s.names()==previous,"Sample catalog changed")
        write(s,11,io.number(len(previous)),h)
        after=s.names()
        require(sorted(after)==sorted(previous+[name]),"Unexpected sample allocation")
        index=after.index(name)
        addr=io.number(index)
        require(s.block(10,addr)[3:15]==h[3:15],"Wrong sample allocated")
        s.bus.mode("bulk")
        s.send(13,addr+bytes(4)+io.number(io.frames(h),4))
        ack=s.bus.receive()
        require(ack in (bytes.fromhex("f04700164800f7"),bytes.fromhex("f07e007f00f7")),
                "Unexpected sample ACK "+ack[:20].hex())
        for pos in range(0,len(pcm),16382):
            part=pcm[pos:pos+16382]
            s.bus.command(b"\x0c\0"+len(part).to_bytes(3,"big")+b"\x80",data=part)
        s.bus.mode("midi")
        if verify_audio:
            actual=base64.b64decode(s.download(index,name)["data"])
            s.bus.mode("midi")
            require(actual[150:]==pcm,"PCM verification failed for "+name)
            require(actual[26:38]==h[26:38] and actual[138:140]==h[138:140],"Playback header mismatch")
            checked[name]=hashlib.sha256(pcm).hexdigest()
        previous=after
    require(programs(s)==titles,"Program catalog changed")
    write(s,7,io.number(len(titles)),program)
    for i,k in enumerate(groups):
        write(s,9,io.number(255)+bytes([i]),k)
    after=programs(s)
    require(sorted(after)==sorted(titles+[title]),"Unexpected program allocation")
    addr=io.number(after.index(title))
    got=s.block(6,addr)
    require(got[3:16]==program[3:16] and got[42]==len(groups),"Program readback mismatch")
    for i,k in enumerate(groups):
        actual=s.block(8,addr+bytes([i]))
        require(actual[3:5]==k[3:5] and all(actual[j:j+12]==k[j:j+12] for j in (34,58,82,106)),
                "Keygroup readback mismatch")
    require(s.names()==previous,"Unexpected final sample catalog")
    return dict(program=title,program_number=number,groups=len(groups),verified=checked if verify_audio else None,created=list(samples))


def commit_write(job,entries,bus,saved):
    operation=job.get("operation","")
    previous=io.latest().get("operation","")
    require(isinstance(operation,str) and len(operation)==32 and
            all(c in "0123456789abcdef" for c in operation),
            "Upgrade the Windows client to 0.2.4")
    require(operation!=previous and job.get("previous")==previous,"Write history changed")
    require(job.get("disk")==io.disk_id(saved),"Disk changed after preflight")
    receipt=dict(operation=operation,disk=job["disk"],state="started")
    io.remember_disk(saved)
    io.record_write(receipt)
    try:
        try:
            io.run("systemctl","stop","piscsi")
            require(io.run("systemctl","show","piscsi","-p","MainPID","--value")=="0","Adapter busy")
            try:
                bus.mode("midi")
                result=upload(io.Sampler(bus,0),entries,job.get("verify_audio",True))
            finally:
                bus.mode("normal")
        finally:
            io.finish_disk(saved)
    except Exception:
        io.record_write(dict(receipt,state="inspect"))
        raise
    result["operation"]=operation
    io.record_write(dict(receipt,state="complete",result=result))
    return result


def main():
    if io.CONFIGURED_MODEL != "S1000":
        raise ValueError("RAM creation requires the S1000 profile")
    import fcntl
    os.environ["PATH"]="/usr/local/bin:/usr/bin:/bin:/usr/sbin"
    raw=sys.stdin.buffer.read(48000000)
    require(len(raw)<48000000,"Oversized request")
    job=json.loads(raw)
    entries=decode_job(job)
    signal.signal(signal.SIGHUP,signal.SIG_IGN)
    with open("/run/akaisds-s1000.lock","a") as lock,tempfile.TemporaryDirectory() as folder:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        bus=io.Bus(folder,job.get("trace",False))
        io.run(io.EXECUTOR,"-v")
        io.run("systemctl","is-active","piscsi")
        saved=io.disk()
        result=commit_write(job,entries,bus,saved)
    print(json.dumps(result))


if __name__=="__main__":
    try:
        main()
    except Exception as error:
        sys.exit(str(error))
