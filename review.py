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
    verify=False
    try:
        job=parse(path.read_bytes())
        mapping=key_map(job)
        verify=(path.parent/"verify-audio.enabled").is_file()
        if not verify:
            job["verify_audio"]=False
        title=name(bytes.fromhex(job["program"])[3:15])
        publish(path,f"Sending {title} to RAM... Wait for completion before using the sampler.")
        result=submit(job,host)
        verb="Verified" if verify else "Sent"
        where="in" if verify else "to"
        message=(f"{verb} {result['program']} {where} RAM. "
                 + ("" if verify else "Audio readback off.")+
                 f"\nMIDI program {result['program_number']} (zero-based), "
                 f"{len(job['samples'])} sample(s), {result['groups']} keygroup(s).{mapping}")
        success=True
    except Exception as exc:
        success=False
        message=f"Transfer failed: {exc}\nCheck sampler RAM and disk ID 5 before retrying."
    try:
        activity.record("BRIDGE "+("transfer completed verify_audio="+str(verify) if success else "transfer failed"))
        publish(path,message)
        path.with_suffix(".result.json").write_text(json.dumps({
            "success":success, "verified":success and verify, "message":message
        }),encoding="utf8")
    except OSError as exc:
        message+=f"\nCould not save the transfer result: {exc}"
        dialog(message,0x10)
        return success
    if not success:
        dialog(message,0x10)
    return success


if __name__=="__main__":
    def prompt(message,flags):
        return ctypes.windll.user32.MessageBoxW(None,message,"ReCycle - S1000 RAM",flags|0x10000)
    if os.environ.get("RECYCLE_REVIEW")!="1" or os.environ.get("RECYCLE_CAPTURE")!="1":
        sys.exit("Transmit is disabled")
    review(Path(sys.argv[1]),os.environ["RECYCLE_PI"],prompt)
