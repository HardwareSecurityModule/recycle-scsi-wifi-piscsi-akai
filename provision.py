"""Executed by the administrator during setup only. No system SSH config edits."""
import base64
import hashlib
import json
import os
from pathlib import Path
if os.name == "posix":
    import pwd
import re
import stat
import subprocess
import tempfile

ROOT = Path("/usr/local/lib/recycle-bridge")
RULE = Path("/etc/sudoers.d/recycle-bridge")
ACCOUNT = "recycle"
KEY = ROOT/".ssh/authorized_keys"
GATE = ROOT/"gateway"
MANIFEST = ROOT/"installed.sha256"
FILES = (GATE, ROOT/"read", ROOT/"create", KEY, RULE)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def rules(writer):
    return "".join(f'{ACCOUNT} ALL=(root) NOPASSWD: {ROOT.as_posix()}/{command} ""\n'
                   for command in (["read", "create"] if writer else ["read"]))


def authorization(key):
    require(re.fullmatch(r"ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI[A-Za-z0-9+/]{43}", key),
            "Invalid public key")
    require(len(base64.b64decode(key.split()[1], validate=True)) == 51, "Invalid key length")
    return 'restrict,command="bridge" ' + key + "\n"


def safe(path):
    meta = path.lstat()
    require(meta.st_uid == 0 and not meta.st_mode & 0o022
            and (stat.S_ISDIR(meta.st_mode) or stat.S_ISREG(meta.st_mode)),
            f"Unexpected permissions or link at {path}")


def put(path, data, mode):
    # Stable staging names in root-only directories make replay idempotent.
    temp=path.with_name("."+path.name+".bridge-staging")
    temp.unlink(missing_ok=True)
    with temp.open("xb") as tmp:
        tmp.write(data.encode("utf8"))
        os.fchmod(tmp.fileno(),mode)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(temp,path)
    sync_dir(path.parent)


def fingerprint():
    return "".join(hashlib.sha256(p.read_bytes()).hexdigest()+"  "+str(p)+"\n"
                   for p in FILES if p.exists())


def find_user():
    try:
        return pwd.getpwnam(ACCOUNT)
    except KeyError:
        return None


JOURNAL=Path("/var/lib/recycle-bridge-setup.json")


def validate_user(account):
    require(account and account.pw_dir==str(ROOT) and account.pw_shell==str(GATE)
            and account.pw_uid!=0 and run("id","-Gn",ACCOUNT)==ACCOUNT,
            "Unexpected bridge account or groups")


def sync_dir(directory):
    fd=os.open(directory,os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def complete(plan):
    """Replay the administrator's fixed install plan after interruption."""
    account=find_user()
    if account:
        validate_user(account)
    for p in (ROOT,KEY.parent,*FILES,MANIFEST):
        if os.path.lexists(p):
            safe(p)
    if plan["action"]=="Remove":
        if account:
            run("userdel",ACCOUNT)
        for p in FILES+(MANIFEST,):
            p.unlink(missing_ok=True)
        for directory in (KEY.parent,ROOT):
            if directory.exists():
                directory.rmdir()
    else:
        files=plan["files"]
        ROOT.mkdir(mode=0o755,exist_ok=True)
        KEY.parent.mkdir(mode=0o755,exist_ok=True)
        KEY.unlink(missing_ok=True)
        put(GATE,files["gateway"],0o755)
        put(ROOT/"read",files["read"],0o755)
        if plan["writer"]:
            put(ROOT/"create",files["create"],0o755)
        else:
            (ROOT/"create").unlink(missing_ok=True)
        if not account:
            run("useradd","--system","--user-group","--no-create-home",
                "--home-dir",str(ROOT),"--shell",str(GATE),ACCOUNT)
        validate_user(find_user())
        put(RULE,rules(plan["writer"]),0o440)
        put(KEY,authorization(plan["key"]),0o644)
        put(MANIFEST,fingerprint(),0o600)
    for directory in (ROOT.parent,RULE.parent):
        sync_dir(directory)
    JOURNAL.unlink()
    sync_dir(JOURNAL.parent)


def journal_secure():
    return JOURNAL.is_file() and JOURNAL.stat().st_mode & 0o077==0


def install_locked(action,key,writer,files,previous_key=None):
    access=authorization(key)
    if os.path.lexists(JOURNAL):
        safe(JOURNAL)
        require(journal_secure(),"Unsafe setup journal")
        plan=json.loads(JOURNAL.read_text())
        require(plan["key"]==key and plan["action"]==action and
                (action=="Remove" or plan["writer"]==writer),
                "Repeat interrupted setup with the original operation, key and write setting")
        complete(plan)
        return
    account=find_user()
    if os.path.lexists(ROOT):
        for path in (ROOT,KEY.parent,MANIFEST,GATE,KEY,RULE,ROOT/"read"):
            safe(path)
        if os.path.lexists(ROOT/"create"):
            safe(ROOT/"create")
        validate_user(account)
        allowed=[access]
        if previous_key and action=="Install":
            allowed.append(authorization(previous_key))
        require(MANIFEST.read_text()==fingerprint() and KEY.read_text() in allowed,
                "Bridge files or key differ. Have the Pi administrator inspect them.")
        require(set(ROOT.iterdir()) <= {GATE,KEY.parent,ROOT/"read",ROOT/"create",MANIFEST}
                and list(KEY.parent.iterdir())==[KEY],"Unexpected files in bridge home")
    else:
        require(not account and not os.path.lexists(RULE) and action=="Install",
                "Existing account, conflicting rule or no managed installation")
    if action=="Install":
        require(run("systemctl","is-active","piscsi")=="active","Start PiSCSI first")
        require(os.access("/usr/local/bin/s2pexec",os.X_OK),"Install s2pexec first")
        for data in files.values():
            compile(data,"bridge","exec")
        with tempfile.NamedTemporaryFile(mode="w") as f:
            f.write(rules(writer))
            f.flush()
            run("visudo","-cf",f.name)
    plan=dict(action=action,key=key,writer=writer,files=files if action=="Install" else {})
    put(JOURNAL,json.dumps(plan),0o600)
    complete(plan)


def configure(action, key, writer, files, previous_key=None):
    os.environ.clear()
    os.environ.update(PATH="/usr/sbin:/usr/bin:/sbin:/bin", LANG="C.UTF-8")
    os.umask(0o022)
    require(os.geteuid() == 0 and action in ("Install", "Remove"), "Invalid setup request")
    require(run("dpkg", "--print-architecture") == "arm64" and
            "VERSION_CODENAME=trixie" in Path("/etc/os-release").read_text(),
            "Requires Debian Trixie arm64")
    for parent in (ROOT.parent, RULE.parent):
        safe(parent)
    import fcntl
    lock = open("/run/akaisds-s1000.lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    install_locked(action,key,writer,files,previous_key)
