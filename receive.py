"""Read-only client for the existing PiSCSI S1000 helper. No raw SCSI input."""
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys

CHARS = "0123456789 ABCDEFGHIJKLMNOPQRSTUVWXYZ#+-."
MAX_SAMPLES = 16383


def encode_name(name):
    if not isinstance(name, str) or len(name) > 12 or not name.strip():
        raise ValueError("Invalid S1000 sample name")
    return bytes(CHARS.index(c) for c in name.ljust(12))


def fetch(key):
    host = os.environ["RECYCLE_PI"]
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*@[A-Za-z0-9][A-Za-z0-9_.-]*", host):
        raise ValueError("Expected user@host")
    # Construct from scratch. The only accepted input is 'list' or a 12-byte Akai name.
    request = dict(kind="sample", channel=0, action="list")
    if key != "list":
        if not re.fullmatch("[A-F0-9]{24}", key):
            raise ValueError("Invalid sample key")
        encoded = bytes.fromhex(key)
        if max(encoded) >= len(CHARS):
            raise ValueError("Invalid Akai characters")
        name = "".join(CHARS[c] for c in encoded).rstrip()
        if encode_name(name) != encoded:
            raise ValueError("Invalid sample name")
        request.update(action="get", name=name)
    ssh = Path(os.environ["SystemRoot"]) / "System32/OpenSSH/ssh.exe"
    result = subprocess.run(
        [str(ssh), "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
         "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=10",
         "-o", "ServerAliveCountMax=3", host, "sudo -n /usr/local/sbin/recycle-reader"],
        input=json.dumps(request).encode("ascii"), capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW, timeout=150)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace").strip()[:300] or "SSH failed")
    reply = json.loads(result.stdout)
    if key == "list":
        names = reply["names"]
        if not isinstance(names, list) or len(names) > MAX_SAMPLES:
            raise ValueError("Invalid catalog")
        entries = [encode_name(n) for n in names]
        if len(set(entries)) != len(entries):
            raise ValueError("Ambiguous duplicate names")
        return b"".join(entries)
    raw = base64.b64decode(reply["data"], validate=True)
    frames = int.from_bytes(raw[26:30], "little")
    if (len(raw) != 150 + 2*frames or not 0 < frames <= 0x7fffff or
            raw[0] != 3 or raw[3:15] != encoded):
        raise ValueError("Mismatched S1000 header or PCM length")
    if frames > 447429:
        raise ValueError("Alpha limit is 447429 frames per sample")
    # Pass the shared sample fields through. Clear internal pointers and XL-only fields.
    header = bytearray(192)
    header[:141] = raw[:141]
    header[22:26] = bytes(4)
    header[136:138] = bytes(2)
    return bytes(header) + raw[150:]


if __name__ == "__main__":
    key, output = sys.argv[1:]
    try:
        Path(output).write_bytes(fetch(key))
    except Exception as error:
        Path(output).write_text(" ".join(str(error).split())[:320], encoding="utf8")
        sys.exit(1)

