"""Private VM shared-folder relay for the ReCycle-PiSCSI 0.3 reader."""
from pathlib import Path
import json,os,subprocess,sys,time,stat
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import receive,activity
from transport import transfer_command
from math import sin,pi
# The standalone relay never loads the ReCycle transmitter.
receive.report=lambda message: print(message,flush=True)

def simulate(key):
    name=receive.encode_name("SINE")
    if key=="list":
        return name
    if key!=name.hex().upper():
        raise ValueError("Expected SINE")
    h=bytearray(192)
    h[:3]=bytes([3,1,60])
    h[3:15]=name
    h[15]=128
    h[19]=2
    h[27]=1
    h[34]=255
    h[39]=1
    h[138:140]=bytes([68,172])
    return bytes(h)+b"".join(round(32767*sin(2*pi*i/256)).to_bytes(2,"little",signed=True) for i in range(256))

def session(folder,model,fetch,limit=None):
    folder.mkdir(exist_ok=True)
    if folder.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise RuntimeError("Use a dedicated local exchange directory")
    req=folder/"mesa.req"
    res=folder/"mesa.res"
    tmp=folder/"reply.tmp"
    if any(p.exists() for p in (req,res,tmp,folder/"mesa.tmp")):
        raise RuntimeError("Close MESA, clear the exchange folder and restart.")
    print("Ready. Share only this folder with the VM",folder,flush=True)
    names=set()
    count=0
    while limit is None or count<limit:
        if not req.exists():
            time.sleep(.06)
            continue
        if req.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise RuntimeError("Unexpected request link")
        with req.open("rb") as f:
            msg=f.read(27)
        req.unlink()
        if len(msg)!=26:
            raise ValueError("Malformed request")
        try:
            if msg[12] != (2 if model=="S2000" else 3):
                raise ValueError("Host and guest model settings differ")
            if msg[13:]==bytes(13):
                names.clear()
                data=fetch("list")
                names={data[i:i+12] for i in range(0,len(data),12)}
                print("Catalog received,",len(names),"samples",flush=True)
            elif msg[13]==1 and msg[14:] in names:
                data=fetch(msg[14:].hex().upper())
                print("Received",(len(data)-192)//2,"frames",flush=True)
            else:
                raise ValueError("Request a fresh catalog first")
            reply=msg[:13]+b"\0"+data
        except Exception as exc:
            print("Stopping after error:",exc,flush=True)
            reply=msg[:13]+b"\1"
        with tmp.open("xb") as f:
            f.write(reply)
        tmp.rename(res)
        if reply[13]:
            raise RuntimeError("Check the host, sampler and disk before retrying.")
        count+=1

def main():
    model=input("Physical model [S3000XL or S2000, default S3000XL] ").strip().upper() or "S3000XL"
    if model not in ("S2000","S3000XL"):
        raise ValueError("Unsupported profile")
    print("Enter for simulated SINE. Type LIVE for read-only Pi access.")
    mode=input("> ").strip()
    fetch=simulate
    if mode=="LIVE":
        host=input("Pi setup address (admin@host) ").strip()
        status=json.loads(subprocess.check_output(transfer_command(host,"read"),
            input=b'{"action":"check","kind":"sample","channel":0}',timeout=35))
        if status.get("model")!=model or status.get("protocol")!=4 or status.get("ready") is not True:
            raise ValueError("Set up the selected profile with ReCycle-PiSCSI 0.3 first.")
        print("Each read pauses disk 5. Keep the sampler idle and close MIDI applications.")
        if input("Type IDLE to start ")!="IDLE":
            return
        os.environ.update(RECYCLE_PI=host,RECYCLE_MODEL=model)
        activity.folder.mkdir(exist_ok=True)
        fetch=receive.fetch
    elif mode:
        raise ValueError("Unknown mode")
    print(model,mode or "SIMULATOR")
    session(root/"Exchange",model,fetch)

if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Relay closed")
    except Exception as exc:
        sys.exit(str(exc))
