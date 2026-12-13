"""Setup uses the admin login interactively. Normal checks always use the restricted key."""
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from transport import SSH, KEY as LEGACY_KEY, identity, transfer_command
import send, activity


def validate_profile(model,writer):
    if model not in ("S1000","S2000","S3000XL") or (writer and model!="S1000"):
        raise ValueError("Unsupported sampler or Transmit mode")


def check(address, writer, acknowledge=False, model="S1000"):
    validate_profile(model,writer)
    activity.folder.mkdir(exist_ok=True)
    if not identity(address).exists():
        raise RuntimeError("Use Set up Pi to create a restricted bridge key first.")
    with send.transfer_lock(activity.folder):
        status=send.check_status(address)
        if status.get("model","S1000")!=model:
            raise RuntimeError("Pi profile differs. Run Set up Pi for the selected model.")
        outcome=send.reconcile(activity.folder,address,status,acknowledge)
    if outcome:
        print(outcome)
    if writer:
        r = subprocess.run(transfer_command(address,"can-write"),capture_output=True,timeout=15)
        if r.returncode:
            raise RuntimeError("Read access only. Use Set up Pi with Transmit enabled to grant RAM creation.")
    print("Restricted login, reader and disk checked." + (" RAM creation allowed." if writer else ""))


def setup(address, writer, action, model="S1000"):
    validate_profile(model,writer)
    KEY=identity(address)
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
    marker='CONFIGURED_MODEL = "S1000"'
    if files["read"].count(marker)!=1:
        raise RuntimeError("Cannot configure reader profile")
    files["read"]=files["read"].replace(marker,"CONFIGURED_MODEL = "+json.dumps(model))
    source = (ROOT/"provision.py").read_text(encoding="utf8")
    previous=None
    if LEGACY_KEY.with_suffix(".pub").is_file():
        previous=" ".join(LEGACY_KEY.with_suffix(".pub").read_text().split()[:2])
    source += "\nconfigure("+repr(action)+","+repr(public)+","+repr(writer)+","+repr(files)+","+repr(previous)+")\n"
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
        if model=="S1000":
            check(address,writer)
        else:
            check(address,writer,model=model)


def main():
    action, address, permission = sys.argv[1:4]
    model, = sys.argv[4:] or ["S1000"]
    if not re.fullmatch(r"[a-z_][a-z0-9_-]*@[a-zA-Z0-9][a-zA-Z0-9.-]{0,149}", address):
        raise ValueError("Expected admin@hostname")
    if action not in {"Check","Install","Remove","Resolve"} or permission not in {"read","write"}:
        raise ValueError("Invalid request")
    if action in ("Check","Resolve"):
        check(address, permission=="write",action=="Resolve",model)
    else:
        setup(address,permission=="write",action,model)


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        print(str(exc))
        sys.exit(1)
