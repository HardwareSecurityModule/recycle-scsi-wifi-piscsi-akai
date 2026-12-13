"""Read-only client for the PiSCSI helper. No raw SCSI input."""
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from transport import transfer_command
import activity

CHARS = "0123456789 ABCDEFGHIJKLMNOPQRSTUVWXYZ#+-."
MAX_SAMPLES = 16383


def encode_name(name):
    if not isinstance(name, str) or len(name) > 12 or not name.strip():
        raise ValueError("Invalid S1000 sample name")
    return bytes(CHARS.index(c) for c in name.ljust(12))


def fetch(key):
    model=os.environ.get("RECYCLE_MODEL","S1000")
    if model not in ("S1000","S2000","S3000XL"):
        raise ValueError("Unsupported sampler")
    extended=model!="S1000"
    host = os.environ["RECYCLE_PI"]
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*@[A-Za-z0-9][A-Za-z0-9_.-]*", host):
        raise ValueError("Expected user@host")
    # Construct from scratch. The only accepted input is 'list' or a 12-byte Akai name.
    request = dict(kind="sample", channel=0, action="list")
    if extended:
        request["model"]=model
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
    activity.begin(request)
    result = subprocess.run(
        transfer_command(host,"read"),
        input=json.dumps(request).encode("ascii"), capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW, timeout=150)
    error = activity.finish(request,result)
    if result.returncode:
        raise RuntimeError(error[:300] or "SSH failed")
    reply = json.loads(result.stdout)
    if reply.get("model","S1000")!=model:
        raise ValueError("Incorrect sampler profile")
    if key == "list":
        names = reply["names"]
        if not isinstance(names, list) or len(names) > MAX_SAMPLES:
            raise ValueError("Invalid catalog")
        entries = [encode_name(n) for n in names]
        if len(set(entries)) != len(entries):
            raise ValueError("Ambiguous duplicate names")
        if extended:
            report(f"{model} - {reply['identity']} - {len(entries)} samples")
        return b"".join(entries)
    raw = base64.b64decode(reply["data"], validate=True)
    frames = int.from_bytes(raw[26:30], "little")
    size=192 if extended else 150
    if (len(raw) != size + 2*frames or not 0 < frames <= 0x7fffff or
            raw[0] != 3 or raw[3:15] != encoded):
        raise ValueError("Mismatched Akai header or PCM length")
    if extended and frames>8192:
        raise ValueError("Tester limit exceeded")
    if frames > 447429:
        raise ValueError("Alpha limit is 447429 frames per sample")
    # Pass the shared sample fields through. Clear internal pointers and XL-only fields.
    header = bytearray(192)
    used=192 if extended else 141
    header[:used] = raw[:used]
    header[22:26] = bytes(4)
    header[136:138] = bytes(2)
    if extended:
        report(f"{model} received {frames} frames. SDS checksums passed.")
    return bytes(header) + raw[size:]


def report(message):
    from send import atomic
    try:
        atomic(activity.folder/"last-transfer.txt",message)
    except OSError:
        pass


if __name__ == "__main__":
    key, output = sys.argv[1:]
    try:
        Path(output).write_bytes(fetch(key))
    except Exception as error:
        if os.environ.get("RECYCLE_MODEL","S1000")!="S1000":
            report("Transfer failed - "+" ".join(str(error).split())[:300])
        Path(output).write_text(" ".join(str(error).split())[:320], encoding="utf8")
        sys.exit(1)

