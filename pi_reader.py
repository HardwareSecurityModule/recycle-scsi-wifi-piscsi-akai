#!/usr/bin/python3 -I
"""Standalone Pi-side helper. One complete transaction per SSH connection."""
import base64
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time

EXECUTOR = "/usr/local/bin/s2pexec"
CHARS = "0123456789 ABCDEFGHIJKLMNOPQRSTUVWXYZ#+-."
MAX_PCM = 0xFFFFFE
ALPHA_FRAMES = 447429
# Lakai's conservative bulk read size. A pending count can span many CDBs.
BULK_READ_BYTES = 16382


def run(*args, timeout=30):
    result = subprocess.run(args, capture_output=True, timeout=timeout, text=True)
    if result.returncode:
        raise RuntimeError(f"{args[0]} failed: {(result.stderr or result.stdout).strip()[:300]}")
    return result.stdout.strip()


def disk():
    listing = run("scsictl", "-l")
    rows = [line for line in listing.splitlines() if line.startswith("|")]
    if len(rows) != 2 or not re.fullmatch(r"\|\s*5\s*\|\s*0\s*\|\s*SCHD\s*\| +/.*", rows[1]):
        raise RuntimeError("Expected one PiSCSI hard disk on ID 5, LUN 0")
    image = rows[1].split("|", 4)[4].strip()
    info = run("scsictl", "-i", "5", "-c", "show")
    if not info.endswith(image) or not re.search(r"\b512 bytes per sector\s+\d+ bytes capacity\s+", info):
        raise RuntimeError("Unsupported disk configuration")
    return image, info


def restore(saved):
    run("systemctl", "start", "piscsi")
    for attempt in range(20):
        try:
            listing = run("scsictl", "-l", timeout=3)
            break
        except (RuntimeError, subprocess.TimeoutExpired):
            if attempt == 19:
                raise
            time.sleep(.25)
    if not re.search(r"(?m)^\|\s*\d", listing):
        run("scsictl", "-i", "5", "-c", "attach", "-t", "hd", "-f", saved[0])
    if disk() != saved:
        raise RuntimeError("Disk details changed after PiSCSI restart")


class Bus:
    def __init__(self, folder, trace=False):
        self.path = Path(folder) / "data"
        self.trace = trace
        self.seq = 0

    def command(self, cdb, *, read=0, data=None):
        if not self.trace:
            return self._command(cdb, read=read, data=data)
        self.seq += 1
        start = time.monotonic()
        outcome = "failed"
        try:
            result = self._command(cdb, read=read, data=data)
            outcome = "ok"
            return result
        finally:
            # stderr travels over SSH separately from the JSON response.
            # Only the command descriptor and byte counts leave this layer.
            try:
                print(f"RC-SCSI seq={self.seq} target=6:0 cdb=[{cdb.hex(' ')}] "
                      f"read={read} write={len(data) if data else 0} "
                      f"ms={(time.monotonic()-start)*1000:.1f} status={outcome}",
                      file=sys.stderr, flush=True)
            except OSError:
                pass

    def _command(self, cdb, *, read=0, data=None):
        args = [EXECUTOR, "-B", "7", "-i", "6:0", "-t", "15", "-c", cdb.hex()]
        if read:
            self.path.unlink(missing_ok=True)
            args.extend(["-b", str(max(131072, read)), "-x", "-l", str(read), "-T", str(self.path)])
        if data is not None:
            self.path.write_bytes(data)
            args.extend(["-f", str(self.path)])
        run(*args)
        if read:
            # Avoid s2pexec 6.3 binary output truncation.
            result = bytes.fromhex(self.path.read_text("ascii").replace(":", " "))
            if len(result) != read:
                raise RuntimeError(f"Short SCSI read {cdb.hex()}: got {len(result)} of {read} bytes")
            return result

    def mode(self, mode):
        self.command(bytes([9, 0, int(mode != "normal"), int(mode == "bulk"), 0, 0]))

    def send(self, data):
        self.command(b"\x0c\0" + len(data).to_bytes(3, "big") + bytes(1), data=data)

    def receive(self, size=None):
        # Pending length describes the bytes ready now. A header can still
        # be arriving when we poll. Keep a single request outstanding.
        flag = bytes([128 if size is not None else 0])
        limit = 200000 if size is None else size
        result = bytearray()
        empty = 0
        deadline = time.monotonic() + 60
        while empty < 12 and time.monotonic() < deadline:
            count = int.from_bytes(self.command(b"\x0d\0\0\0\0" + flag, read=3), "big")
            if not count:
                empty += 1
                time.sleep(.05)
                continue
            if count > limit - len(result):
                raise RuntimeError(f"SCSI response exceeds {limit} bytes ({len(result)} + {count})")
            empty = 0
            # Drain the reported byte count before polling again. Never retry a
            # short data read in place: the sampler may have advanced already.
            remaining = count
            while remaining:
                length = min(remaining, BULK_READ_BYTES) if size is not None else remaining
                cdb = b"\x0e\0" + length.to_bytes(3, "big") + flag
                try:
                    chunk = self.command(cdb, read=length)
                except RuntimeError as error:
                    raise RuntimeError(f"{error} (offset {len(result)}, pending {count})") from error
                result.extend(chunk)
                remaining -= length
            if size is None:
                if b"\xf7" in chunk:
                    return bytes(result)
            elif len(result) == size:
                return bytes(result)
        if not result:
            raise TimeoutError("No sampler response")
        expected = "SysEx end (F7)" if size is None else f"{size} PCM bytes"
        raise TimeoutError(f"Received {len(result)} bytes before timeout waiting for {expected}, "
                           f"end={result[-12:].hex()}")


def number(value, width=2):
    return bytes((value >> (7 * i)) & 127 for i in range(width))


def sysex_reply(raw, prefix, code):
    # Only decode the SysEx channel here. PCM can contain every byte value.
    # MIDI clock and active sensing can occur even within a SysEx message.
    frame = raw.translate(None, b"\xf8\xfe")
    end = frame.find(b"\xf7")
    if (not frame.startswith(prefix) or end < len(prefix)
            or any(frame[end + 1:]) or any(b >= 128 for b in frame[5:end])):
        high = next((f"{i}:{b:02x}" for i, b in enumerate(raw[5:], 5) if b >= 128), "none")
        raise RuntimeError(
            f"Unexpected reply to {code:02x}: {len(raw)} bytes, "
            f"start={raw[:10].hex()}, end={raw[-12:].hex()}, "
            f"F7={raw.find(bytes([247]))}, first status={high}"
        )
    return frame[5:end]


def name(raw):
    if len(raw) != 12 or max(raw) >= len(CHARS):
        raise ValueError("Invalid Akai name")
    return "".join(CHARS[c] for c in raw).rstrip()


def frames(header):
    count = int.from_bytes(header[26:30], "little")
    if not 0 < count <= MAX_PCM // 2:
        raise ValueError("Sample length outside single SCSI transfer range")
    return count


class Sampler:
    def __init__(self, bus, channel):
        self.bus = bus
        self.channel = channel

    def send(self, code, payload):
        self.bus.send(bytes([240, 71, self.channel, code, 72]) + payload + b"\xf7")

    def request(self, code, payload=b"", expected=None):
        self.send(code, payload)
        reply = self.bus.receive()
        prefix = bytes([240, 71, self.channel, expected or code + 1, 72])
        return sysex_reply(reply, prefix, code)

    def names(self):
        raw = self.request(4)
        if len(raw) < 2 or len(raw) != 2 + 12 * (raw[0] + 128 * raw[1]):
            raise RuntimeError("Invalid sampler list length")
        return [name(raw[i:i + 12]) for i in range(2, len(raw), 12)]

    def block(self, code, address):
        raw = self.request(code, address)
        payload = raw[len(address):]
        if not raw.startswith(address) or len(payload) != 300 or max(payload) > 15:
            raise RuntimeError(
                f"Invalid block {code:02x}: address={raw[:len(address)].hex()} "
                f"expected={address.hex()}, {len(payload)} nibbles (expected 300), "
                f"max={max(payload, default=0):02x}"
            )
        return bytes(a | b << 4 for a, b in zip(payload[::2], payload[1::2]))

    def download(self, index, selected):
        address = number(index)
        header = self.block(10, address)
        if header[0] != 3 or name(header[3:15]) != selected:
            raise ValueError("Sampler selection changed")
        count = frames(header)
        if count > ALPHA_FRAMES:
            raise ValueError("Alpha limit is 447429 frames per sample")
        audio = self.read_audio(address, count)
        return {"data": base64.b64encode(header+audio).decode("ascii")}

    def read_audio(self, address, count):
        # Use the hardware-tested single request for all supported transfers.
        if count <= ALPHA_FRAMES:
            self.bus.mode("bulk")
            self.send(12, address + number(0,4) + number(count,4) + b"\x01\0")
            data = self.bus.receive(count*2)
            if len(data) != count*2:
                raise RuntimeError("Incomplete S1000 audio")
            return data
        raise ValueError("Alpha limit is 447429 frames per sample")

    def experimental_read_ranges(self, address, count):
        # Reissue RSPACK at absolute frame offsets. Verify 32 frames across
        # each join, so the new request cannot silently skip or duplicate audio.
        result = bytearray()
        self.bus.mode("bulk")
        while len(result) < count * 2:
            done = len(result) // 2
            overlap = min(done, 32)
            start = done - overlap
            length = min(count - start, 131072)
            self.send(12, address + number(start,4) + number(length,4) + b"\x01\0")
            chunk = self.bus.receive(length * 2)
            if len(chunk) != length*2 or (overlap and result[-2*overlap:] != chunk[:2*overlap]):
                raise RuntimeError(f"Inconsistent S1000 read near frame {done}")
            result.extend(chunk[2*overlap:])
        return bytes(result)


CONFIGURED_MODEL = "S1000"
XL_MODELS = ("S2000", "S3000XL")
XL_FRAMES = 8192


def identify_xl(bus, model):
    raw=bus.command(bytes.fromhex("120000002400"),read=36)
    if len(raw)!=36:
        raise ValueError("Short SCSI INQUIRY response")
    def field(data):
        return re.sub("[^A-Z0-9 ._-]", "?", data.strip(b"\0 ").decode("ascii","replace").upper())
    vendor,product,revision=field(raw[8:16]),field(raw[16:32]),field(raw[32:36])
    identity=f"{vendor} / {product} / {revision}"
    # Do not send Akai mode commands to an unexpected target.
    if (model not in XL_MODELS or not vendor.startswith("AKAI") or
            not re.fullmatch(model+r"(?:SAMPLER)?",product.replace(" ",""))):
        raise RuntimeError(f"Expected {model} at ID 6. INQUIRY returned {identity}")
    return identity


def decode_packet(frame,channel,sequence):
    if (len(frame)!=127 or frame[:5]!=bytes([240,126,channel,2,sequence])
            or frame[-1]!=247 or max(frame[1:-1])>127):
        raise ValueError(f"Unexpected SDS packet, expected {sequence}")
    checksum=0
    for byte in frame[1:-1]:
        checksum ^= byte
    if checksum:
        raise ValueError(f"SDS checksum failed at packet {sequence}")
    out=bytearray()
    for i in range(5,125,3):
        hi,mid,lo=frame[i:i+3]
        if lo & 31:
            raise ValueError("Invalid 16-bit SDS alignment")
        # Akai RSPACK carries the original signed word in three 7-bit fields.
        out.extend(((hi<<9)|(mid<<2)|(lo>>5)).to_bytes(2,"little"))
    return out


class ExtendedSampler(Sampler):
    """Experimental MIDI-over-SCSI reads for the XL family. No bulk writes."""
    def pending(self):
        return int.from_bytes(self.bus.command(bytes.fromhex("0d0000000000"),read=3),"big")

    def chunk(self,n):
        return self.bus.command(b"\x0e\x00"+n.to_bytes(3,"big")+b"\x00",read=n)

    def drain(self):
        for _ in range(8):
            n=self.pending()
            if not n:
                return
            self.chunk(min(n,8192))
        raise RuntimeError("Sampler has pending data. Wait for it to become idle.")

    def request(self,code,payload=b"",expected=None):
        self.drain()
        return super().request(code,payload,expected)

    def block(self,code,address):
        # Extended SysEx uses a selector, zero byte offset and two 7-bit size bytes.
        if code not in (6,8,10) or len(address)!=(3 if code==8 else 2):
            raise ValueError("Unexpected extended header request")
        prefix=address+(b"" if code==8 else b"\0")+number(0)+number(192)
        raw=self.request({6:0x27,8:0x29,10:0x2b}[code],prefix)
        payload=raw[len(prefix):]
        if not raw.startswith(prefix) or len(payload)!=384 or max(payload)>15:
            raise ValueError(f"Expected 192-byte extended header, received {len(payload)} nibbles")
        return bytes(a|(b<<4) for a,b in zip(payload[::2],payload[1::2]))

    def read_audio(self,address,count):
        if not 1<=count<=XL_FRAMES:
            raise ValueError("Tester limit is 8192 frames. Select a shorter mono sample.")
        self.drain()
        self.send(12,address+number(0,4)+number(count,4)+b"\x01\x00")
        raw=bytearray()
        pcm=bytearray()
        seq=0
        header_seen=False
        deadline=time.monotonic()+100
        idle=0
        while time.monotonic()<deadline:
            n=self.pending()
            if not n:
                idle+=1
                if idle>=20:
                    break
                time.sleep(.04)
                continue
            idle=0
            raw.extend(self.chunk(min(n,8192)).translate(None,b"\xf8\xfe"))
            while raw:
                if raw[0]!=240:
                    raise ValueError("Expected SDS start byte")
                end=raw.find(b"\xf7")
                if end<0:
                    if len(raw)>127:
                        raise ValueError("SDS packet too long")
                    break
                frame=bytes(raw[:end+1])
                del raw[:end+1]
                if frame[:4]==bytes([240,126,self.channel,1]):
                    if (header_seen or pcm or len(frame)!=21 or frame[4:6]!=address or
                            frame[6]!=16 or frame[10:13]!=number(count,3)):
                        raise ValueError("Mismatched SDS header")
                    header_seen=True
                    ack=0
                else:
                    pcm.extend(decode_packet(frame,self.channel,seq))
                    ack=seq
                    seq=(seq+1)&127
                self.bus.send(bytes([240,126,self.channel,127,ack,247]))
                if len(pcm)>=2*count:
                    if raw or n>8192:
                        raise ValueError("Unexpected extra SDS data")
                    return bytes(pcm[:2*count])
        raise TimeoutError(f"SDS stalled after {len(pcm)//2} of {count} frames")


# Kept outside the install directory so a helper upgrade cannot erase a receipt.
STATE = Path("/var/lib/recycle-bridge")
RECEIPT = STATE/"last-write.json"


def disk_id(saved):
    import hashlib
    return hashlib.sha256(json.dumps(saved).encode()).hexdigest()


def latest():
    try:
        return json.loads(RECEIPT.read_text())
    except FileNotFoundError:
        return {}


def record_write(data,path=None):
    STATE.mkdir(mode=0o700, exist_ok=True)
    if STATE.is_symlink() or STATE.stat().st_uid != 0 or STATE.stat().st_mode & 0o077:
        raise RuntimeError("Unsafe bridge state directory")
    with tempfile.NamedTemporaryFile(mode="w",dir=STATE,delete=False) as f:
        json.dump(data,f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,path or RECEIPT)
    fd=os.open(STATE,os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def remember_disk(saved):
    path=STATE/"disk.json"
    if path.exists() and json.loads(path.read_text())!=list(saved):
        raise RuntimeError("Previous disk recovery is outstanding. Inspect disk ID 5.")
    record_write(saved,path)


def finish_disk(saved):
    restore(saved)
    (STATE/"disk.json").unlink(missing_ok=True)


def recover_disk():
    """Administrator-only recovery. No user-supplied paths or bus commands."""
    import fcntl
    if os.geteuid()!=0:
        raise PermissionError("Run as the Pi administrator")
    os.environ["PATH"]="/usr/local/bin:/usr/bin:/bin:/usr/sbin"
    with open("/run/akaisds-s1000.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        path=STATE/"disk.json"
        if not path.exists():
            raise RuntimeError("No interrupted disk transaction recorded")
        if STATE.is_symlink() or STATE.stat().st_uid or STATE.stat().st_mode & 0o077:
            raise RuntimeError("Unsafe disk record directory")
        saved=tuple(json.loads(path.read_text()))
        if len(saved)!=2 or not saved[0].startswith("/") or not saved[1].endswith(saved[0]):
            raise RuntimeError("Invalid disk record")
        finish_disk(saved)
        print("Original PiSCSI disk confirmed. Inspect RAM separately before sending.")


def check_status(saved):
    last=latest()
    return dict(ready=True,model=CONFIGURED_MODEL,protocol=4,disk=disk_id(saved),last=last)


def transaction(request, bus):
    if not isinstance(request,dict):
        raise ValueError("Expected a request object")
    action = request.get("action")
    model=CONFIGURED_MODEL
    extended=model in XL_MODELS
    if action != "check":
        request=request.copy()
        if request.pop("model","S1000")!=model or (not extended and model!="S1000"):
            raise ValueError("Wrong Pi profile. Run Set up Pi for the selected sampler.")
    if set(request) != ({"action","kind","channel","name"} if action=="get" else {"action","kind","channel"}):
        raise ValueError("Unexpected request fields")
    if type(request["channel"]) is not int:
        raise ValueError("Invalid channel")
    if action=="get":
        key=request["name"]
        if not isinstance(key,str) or not 1<=len(key)<=12 or not key.strip() or any(c not in CHARS for c in key):
            raise ValueError("Invalid sample name")
    if (action not in ("check", "list", "get") or request.get("kind") != "sample"
            or request.get("channel") != 0 or
            (action == "get" and not isinstance(request.get("name"),str))):
        raise ValueError("Only sample reads on channel 0 are supported")
    run(EXECUTOR, "-v")
    run("systemctl", "is-active", "piscsi")
    saved = disk()
    if action == "check":
        return check_status(saved)
    remember_disk(saved)
    try:
        run("systemctl", "stop", "piscsi")
        if run("systemctl", "show", "piscsi", "-p", "MainPID", "--value") != "0":
            raise RuntimeError("PiSCSI still owns the adapter")
        identity=identify_xl(bus,model) if extended else None
        try:
            bus.mode("midi")
            sampler = (ExtendedSampler if extended else Sampler)(bus, 0)
            names = sampler.names()
            if action == "list":
                result={"names": names}
            else:
                if names.count(request["name"]) != 1:
                    raise ValueError("Refresh the sample list")
                result=sampler.download(names.index(request["name"]), request["name"])
            if extended:
                result.update(model=model,identity=identity)
            return result
        finally:
            bus.mode("normal")
    finally:
        try:
            finish_disk(saved)
        except Exception as error:
            raise RuntimeError(f"Check PiSCSI disk ID 5 immediately: {error}") from error


def main():
    import fcntl

    os.environ["PATH"] = "/usr/local/bin:/usr/bin:/bin:/usr/sbin"
    raw = sys.stdin.buffer.read(2049)
    if len(raw)>2048:
        raise ValueError("Oversized request")
    request = json.loads(raw)
    trace = request.pop("trace",False)
    if type(trace) is not bool:
        raise ValueError("Invalid trace option")
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    with open("/run/akaisds-s1000.lock", "a") as lock, tempfile.TemporaryDirectory() as folder:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = transaction(request, Bus(folder,trace))
    print(json.dumps(result))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        sys.exit(str(error))
