"""Opt-in Transmit review. Windows prompts only after a complete local capture."""
import ctypes
import json
import os
from pathlib import Path
import sys

# Launched with -I. Resolve project imports beside this script only.
sys.path.insert(0,str(Path(__file__).resolve().parent))
from send import parse, describe, submit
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


def review(path, host, dialog):
    try:
        job=parse(path.read_bytes())
        info=describe(job)
        mapping=key_map(job)
        names=list(info["samples"])
        summary=", ".join(names[:6])+(" ..." if len(names)>6 else "")
        text=(f"Create {info['program']} in S1000 RAM on {host}?\n\n"
              f"{len(names)} samples, {info['groups']} keygroups\n{summary}{mapping}\n\n"
              "Confirm the sampler is idle and backed up. Disk emulation will pause. "
              "Existing names are refused. A failed transfer may leave partial items.")
        if dialog(text,0x134)!=6:  # Yes/No, default No
            return False
        result=submit(job,host)
        dialog(f"Verified {result['program']} in RAM.\n"
               f"MIDI program {result['program_number']} (zero-based), "
               f"{len(result['verified'])} samples, {result['groups']} keygroups.{mapping}",0x40)
        return True
    except Exception as exc:
        dialog(f"Transfer failed: {exc}\nCheck sampler RAM and disk ID 5 before retrying.",0x10)
        return False


if __name__=="__main__":
    def prompt(message,flags):
        return ctypes.windll.user32.MessageBoxW(None,message,"ReCycle - S1000 RAM",flags|0x10000)
    path=Path(sys.argv[1])
    def logged_prompt(message,flags):
        # Keep the physical result separate from the local ASPI acknowledgement.
        if flags in (0x40,0x10):
            try:
                path.with_suffix(".result.json").write_text(json.dumps({
                    "verified": flags==0x40, "message": message
                }),encoding="utf8")
            except OSError:
                pass
        return prompt(message,flags)
    review(path,os.environ["RECYCLE_PI"],logged_prompt)
