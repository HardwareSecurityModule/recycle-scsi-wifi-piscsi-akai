"""Submit a complete capture and report results to the launcher."""
import ctypes
import json
import os
from pathlib import Path
import sys

# Launched with -I. Resolve project imports beside this script only.
sys.path.insert(0,str(Path(__file__).resolve().parent))
from send import parse, submit
import activity
from pi_reader import name


def key_map(job):
    groups=job["groups"]
    if len(groups)<2:
        return ""
    lines=["", "MIDI notes and samples"]
    for raw in groups[:12]:
        k=bytes.fromhex(raw)
        low,high=k[3:5]
        notes=str(low) if low==high else f"{low}-{high}"
        zones=[name(k[j:j+12]) for j in (34,58,82,106)]
        lines.append(f"{notes}   "+", ".join(filter(None,zones)))
    if len(groups)>12:
        lines.append(f"... and {len(groups)-12} more keygroups")
    return "\n".join(lines)


def publish(path, message):
    from datetime import datetime
    temp=path.with_suffix(".status.tmp")
    temp.write_text(datetime.now().strftime("%H:%M:%S   ")+message, encoding="utf8")
    temp.replace(path.parent/"last-transfer.txt")


def review(path, host, dialog):
    from send import transfer_lock
    try:
        with transfer_lock(path.parent):
            return perform(path,host,dialog)
    except (OSError, RuntimeError) as exc:
        dialog(str(exc),0x10)
        return False


def perform(path,host,dialog):
    from send import atomic
    import time
    operation=os.urandom(16).hex()
    short=operation[:8]
    folder=path.parent
    marker=folder/"pending.json"
    verify=False
    success=False
    try:
        job=parse(path.read_bytes())
        mapping=key_map(job)
        verify=(folder/"verify-audio.enabled").is_file()
        if not verify:
            job["verify_audio"]=False
        title=name(bytes.fromhex(job["program"])[3:15])
        if marker.exists():
            raise RuntimeError("Earlier send unresolved. Use Check Pi before sending.")
        publish(path,f"Sending {title} to RAM... [{short}] Wait for completion.")
        result=submit(job,host,folder=folder,operation=operation)
        verb="Verified" if verify else "Sent"
        where="in" if verify else "to"
        message=(f"{verb} {result['program']} {where} RAM. [{short}] "
                 + ("" if verify else "Audio readback off.")+
                 f"\nMIDI program {result['program_number']} (zero-based), "
                 f"{len(job['samples'])} sample(s), {result['groups']} keygroup(s).{mapping}")
        success=True
    except Exception as exc:
        if marker.exists():
            message=f"Outcome unknown [{short}]. Use Check Pi. Do not resend.\n{str(exc)[:260]}"
        else:
            message=f"Transfer failed before submission [{short}]: {str(exc)[:260]}"
    activity.record("BRIDGE "+short+(" completed verify_audio="+str(verify) if success else " failed or unknown"))
    report=dict(operation=operation,time=int(time.time()),success=success,
                verified=success and verify,message=message)
    errors=[]
    try:
        atomic(path.with_suffix(".result.json"),json.dumps(report))
    except OSError as exc:
        errors.append(str(exc))
    try:
        publish(path,message)
    except OSError as exc:
        errors.append(str(exc))
    if success and not errors:
        try:
            marker.unlink(missing_ok=True)
            if (folder/"remove-audio.enabled").exists():
                path.unlink(missing_ok=True)
        except OSError as exc:
            errors.append(str(exc))
    if errors:
        message+="\nLocal reporting or cleanup error. Do not resend. "+errors[0]
    if not success or errors:
        dialog(message,0x10)
    return success


if __name__=="__main__":
    def prompt(message,flags):
        return ctypes.windll.user32.MessageBoxW(None,message,"ReCycle - S1000 RAM",flags|0x10000)
    if os.environ.get("RECYCLE_REVIEW")!="1" or os.environ.get("RECYCLE_CAPTURE")!="1":
        sys.exit("Transmit is disabled")
    review(Path(sys.argv[1]),os.environ["RECYCLE_PI"],prompt)
