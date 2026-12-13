"""Opt-in metadata only. Never log requests, credentials or audio buffers."""
import os
from pathlib import Path
import re
import time

base = Path(__file__).resolve().parent
# Keep developer captures and pending receipts in the repository's build directory.
folder = base.parents[1]/"build" if base.name=="bridge" and base.parent.name=="src" else base/"session"


def enabled():
    return (folder/"logging.enabled").is_file()


def rotate():
    try:
        path=folder/"aspi.log"
        if path.stat().st_size>=5*1024*1024:
            path.replace(folder/"aspi.previous.log")
    except OSError:
        pass


def record(message):
    try:
        if enabled():
            rotate()
            with (folder/"aspi.log").open("ab") as log:
                line = time.strftime("%Y-%m-%d %H:%M:%S")+f" pid={os.getpid()} {message}\r\n"
                log.write(line.encode("utf8"))
    except OSError:
        pass


def begin(request):
    if enabled():
        request["trace"]=True
        record("BRIDGE "+request["action"]+" started")


def finish(request, result):
    errors=[]
    action=request["action"]
    for line in (getattr(result,"stderr",b"") or b"").splitlines():
        if line.startswith(b"RC-SCSI ") and re.fullmatch(rb"[a-zA-Z0-9=:. \[\]-]{1,220}",line):
            if request.get("trace"):
                record("PI "+line[8:].decode("ascii"))
        else:
            errors.append(line)
    if request.get("trace"):
        record(f"BRIDGE {action} ssh_status={result.returncode}")
    return b"\n".join(errors).decode(errors="replace").strip()
