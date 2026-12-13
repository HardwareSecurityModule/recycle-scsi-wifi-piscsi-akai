"""Setup uses the admin login interactively. Normal checks always use the restricted key."""
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from transport import SSH, KEY, transfer_command


def check(address, writer):
    if not KEY.exists():
        raise RuntimeError("Use Set up Pi to create a restricted bridge key first.")
    reply = subprocess.run(transfer_command(address,"read"),
        input=b'{"action":"check","kind":"sample","channel":0}', capture_output=True, timeout=30)
    if reply.returncode:
        raise RuntimeError("Restricted SSH or disk check failed. Check the address, host key, bridge setup and PiSCSI.")
    if json.loads(reply.stdout) != {"ready": True}:
        raise RuntimeError("Invalid reader response.")
    if writer:
        r = subprocess.run(transfer_command(address,"can-write"),capture_output=True,timeout=15)
        if r.returncode:
            raise RuntimeError("Read access only. Use Set up Pi with Transmit enabled to grant RAM creation.")
    print("Restricted login, reader and disk checked." + (" RAM creation allowed." if writer else ""))


def setup(address, writer, action):
    if address.startswith("recycle@"):
        raise ValueError("Use your Pi administrator login for setup.")
    options=["-o","ConnectTimeout=10","-o","StrictHostKeyChecking=yes"]
    print("Compare the host fingerprint with the Pi before trusting a new host.", flush=True)
    subprocess.run([SSH,"-o","StrictHostKeyChecking=ask","-o","ConnectTimeout=10",address,"true"],check=True)
    if action == "Install" and not KEY.exists():
        KEY.parent.mkdir(parents=True,exist_ok=True)
        if KEY.with_suffix(".pub").exists():
            raise RuntimeError("Found an unmatched public key. Inspect the local bridge keys first.")
        print("Creating a dedicated Ed25519 key for unattended bridge requests.",flush=True)
        subprocess.run([SSH.with_name("ssh-keygen.exe"),"-q","-t","ed25519","-N","","-f",KEY],check=True)
    public = " ".join(KEY.with_suffix(".pub").read_text().split()[:2])
    if not KEY.is_file() or not re.fullmatch("ssh-ed25519 [a-zA-Z0-9+/]{68}",public):
        raise ValueError("Expected the matching local bridge key pair.")
    # Copy a readable, self-contained installer. Never upload a private key.
    files = {op:(ROOT/file).read_text(encoding="utf8") for op,file in
             [("read","pi_reader.py"),("create","pi_create.py"),("gateway","gateway.py")]}
    source = (ROOT/"provision.py").read_text(encoding="utf8")
    source += "\nconfigure("+repr(action)+","+repr(public)+","+repr(writer)+","+repr(files)+")\n"
    ssh=[SSH,*options,address]
    folder = subprocess.check_output(ssh+["mktemp -d /tmp/recycle.XXXXXXXX"],text=True).strip()
    if not re.fullmatch(r"/tmp/recycle\.[A-Za-z0-9]{8}",folder):
        raise ValueError("Unexpected setup folder.")
    try:
        subprocess.run(ssh+["cat > "+folder+"/setup.py"],input=source.encode(),check=True)
        subprocess.run([SSH,"-t",*options,address,"sudo /usr/bin/python3 -I "+folder+"/setup.py"],check=True)
    finally:
        subprocess.run(ssh+["rm -f "+folder+"/setup.py && rmdir "+folder],check=False)
    if action == "Install":
        check(address,writer)


def main():
    action, address, permission = sys.argv[1:]
    if not re.fullmatch(r"[a-z_][a-z0-9_-]*@[a-zA-Z0-9][a-zA-Z0-9.-]{0,149}", address):
        raise ValueError("Expected admin@hostname")
    if action not in {"Check","Install","Remove"} or permission not in {"read","write"}:
        raise ValueError("Invalid request")
    if action=="Check":
        check(address, permission=="write")
    else:
        setup(address,permission=="write",action)


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        print(str(exc))
        sys.exit(1)
