"""Executed by the administrator during setup only. No system SSH config edits."""
import base64
import hashlib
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
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data.encode("utf8"))
    os.chmod(tmp.name, mode)
    os.replace(tmp.name, path)


def fingerprint():
    return "".join(hashlib.sha256(p.read_bytes()).hexdigest()+"  "+str(p)+"\n"
                   for p in FILES if p.exists())


def find_user():
    try:
        return pwd.getpwnam(ACCOUNT)
    except KeyError:
        return None


def configure(action, key, writer, files):
    os.environ.clear()
    os.environ.update(PATH="/usr/sbin:/usr/bin:/sbin:/bin", LANG="C.UTF-8")
    os.umask(0o022)
    require(os.geteuid() == 0 and action in ("Install", "Remove"), "Invalid setup request")
    require(run("dpkg", "--print-architecture") == "arm64" and
            "VERSION_CODENAME=trixie" in Path("/etc/os-release").read_text(),
            "Requires Debian Trixie arm64")
    access = authorization(key)
    for parent in (ROOT.parent, RULE.parent):
        safe(parent)
    import fcntl
    lock = open("/run/akaisds-s1000.lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    account = find_user()
    exists = os.path.lexists(ROOT)
    if exists:
        for path in (ROOT, KEY.parent, MANIFEST, GATE, KEY, RULE, ROOT/"read"):
            safe(path)
        if os.path.lexists(ROOT/"create"):
            safe(ROOT/"create")
        require(account and account.pw_dir == str(ROOT) and account.pw_shell == str(GATE)
                and account.pw_uid != 0 and run("id", "-Gn", ACCOUNT) == ACCOUNT,
                "Unrecognized account or unexpected groups")
        require(MANIFEST.read_text() == fingerprint() and KEY.read_text() == access,
                "Bridge files or key differ. Have the Pi administrator inspect them.")
        require(set(ROOT.iterdir()) <= {GATE, KEY.parent, ROOT/"read", ROOT/"create", MANIFEST}
                and list(KEY.parent.iterdir()) == [KEY], "Unexpected files in bridge home")
    else:
        require(not account and not os.path.lexists(RULE) and action == "Install",
                "Existing account, conflicting rule or no managed installation")
    if action == "Remove":
        run("userdel", ACCOUNT)
        for p in FILES + (MANIFEST,):
            p.unlink(missing_ok=True)
        KEY.parent.rmdir()
        ROOT.rmdir()
        return
    require(run("systemctl","is-active","piscsi") == "active", "Start PiSCSI first")
    require(os.access("/usr/local/bin/s2pexec", os.X_OK), "Install s2pexec first")
    for data in files.values():
        compile(data, "bridge", "exec")
    policy = rules(writer)
    with tempfile.NamedTemporaryFile(mode="w") as f:
        f.write(policy)
        f.flush()
        run("visudo", "-cf", f.name)
    if not exists:
        ROOT.mkdir(mode=0o755)
        KEY.parent.mkdir(mode=0o755)
    # Disable new SSH login during changes. Publish the key last.
    KEY.unlink(missing_ok=True)
    put(GATE, files["gateway"], 0o755)
    put(ROOT/"read", files["read"], 0o755)
    if writer:
        put(ROOT/"create", files["create"], 0o755)
    else:
        (ROOT/"create").unlink(missing_ok=True)
    if not exists:
        run("useradd", "--system", "--user-group", "--no-create-home",
            "--home-dir", str(ROOT), "--shell", str(GATE), ACCOUNT)
    put(RULE, policy, 0o440)
    require(run("id", "-Gn", ACCOUNT) == ACCOUNT, "Unexpected account groups")
    put(KEY, access, 0o644)
    put(MANIFEST, fingerprint(), 0o600)
