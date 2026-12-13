"""Private bridge identity. Never fall back to the administrator account."""
import os
from pathlib import Path
import re

SSH = Path(os.environ["SystemRoot"]) / "System32/OpenSSH/ssh.exe"
KEY = Path(os.environ["LOCALAPPDATA"]) / "ReCycle-PiSCSI/keys/bridge_ed25519"


def identity(address):
    import hashlib
    label=hashlib.sha256(address.split("@")[-1].lower().encode()).hexdigest()[:24]
    return KEY.with_name("bridge_"+label)


def transfer_command(address, operation):
    if operation not in ("read", "create", "can-write"):
        raise ValueError("Unknown bridge operation")
    if not re.fullmatch(r"[a-z_][a-z0-9_-]*@[A-Za-z0-9][A-Za-z0-9.-]{0,149}", address):
        raise ValueError("Expected user@hostname")
    target = "recycle@" + address.split("@")[1]
    return [str(SSH), "-F", "none", "-T", "-i", str(identity(address)),
            "-o", "IdentityFile=none", "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none",
            "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=10",
            "-o", "ServerAliveCountMax=3", target, operation]
