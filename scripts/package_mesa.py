"""Package only the XP adapter and read-only Windows host. No Akai media required."""
from pathlib import Path
import hashlib
import io
import math
import shutil
import subprocess
import sys
import tempfile
import zipfile

import pycdlib
from package_alpha import root, dist, runtime, run

src = root / "src/mesa"
tests = root / "tests/mesa"
version = "MESA-PiSCSI-XP-0.1.0-alpha"


def compile_guest(toolchain, work, guest):
    cc = toolchain / "i686-w64-mingw32-clang.exe"
    tone = b"".join(round(32767 * math.sin(2 * math.pi * i / 256)).to_bytes(
        2, "little", signed=True) for i in range(256))
    (work / "sine.inc").write_text(",".join(map(str, tone)), encoding="ascii")
    flags = ["-I", work, "-march=i686", "-mno-sse", "-D_WIN32_WINNT=0x0501",
             "-D__USE_MINGW_ANSI_STDIO=0", "-O2", "-fno-stack-protector", "-fno-builtin",
             "-nostdlib", "-Wall", "-Werror", "-s",
             "-Wl,--major-os-version,5,--minor-os-version,1",
             "-Wl,--major-subsystem-version,5,--minor-subsystem-version,1"]
    targets = {
        "wnaspi32.dll": ["-shared", src/"mesa.c", src/"mesa.def", "-Wl,--entry,_Entry@12"],
        "Check.exe": [tests/"check.c", "-Wl,--entry,_run"],
    }
    for name, sources in targets.items():
        binary = guest / name
        run(cc, *flags, *sources, "-o", binary, "-lkernel32", "-lmsvcrt-os")
        report = subprocess.check_output([toolchain/"llvm-readobj.exe", "--file-headers",
                                          "--coff-imports", binary], text=True)
        imports = {line.split()[-1].lower() for line in report.splitlines()
                   if line.strip().startswith("Name: ")}
        assert imports == {"kernel32.dll", "msvcrt.dll"}, imports
        assert "COFF-i386" in report
        for field in ("OperatingSystem", "Subsystem"):
            assert f"Major{field}Version: 5" in report and f"Minor{field}Version: 1" in report


def cd_image(files, image):
    cd = pycdlib.PyCdlib()
    cd.new(interchange_level=3, joliet=3, vol_ident="MESA_XP_TEST")
    for f in files:
        cd.add_file(str(f), iso_path="/"+f.name.upper().replace("-", "_")+";1",
                    joliet_path="/"+f.name)
    cd.write(str(image))
    cd.close()
    cd.open(str(image))
    for f in files:
        buf = io.BytesIO()
        cd.get_file_from_iso_fp(buf, joliet_path="/"+f.name)
        assert buf.getvalue() == f.read_bytes()
    cd.close()


def build(toolchain, work):
    package = work / "package"
    guest, host = package/"XP", package/"Host"
    guest.mkdir(parents=True)
    host.mkdir()
    compile_guest(toolchain, work, guest)
    for name in ("Check.cmd", "MESA-XP.ini", "Host.cmd"):
        target = host if name == "Host.cmd" else guest
        (target/name).write_text((src/name).read_text(encoding="ascii"),
                                 newline="\r\n", encoding="ascii")
    shutil.copyfile(src/"host.py", host/"host.py")
    for name in ("activity.py", "receive.py", "transport.py"):
        shutil.copyfile(root/"src/bridge"/name, host/name)
    runtime(host/"runtime")
    (host/"licenses").mkdir()
    for name in ("LIBFFI.txt", "MINGW.txt", "ZLIB.txt"):
        shutil.copyfile(root/"licenses"/name, host/"licenses"/name)
    for name in ("LICENSE", "NOTICE"):
        shutil.copyfile(root/name, package/name)
    (package/"START.txt").write_text((root/"docs/MESA-XP.md").read_text(encoding="ascii"),
                                     newline="\r\n", encoding="ascii")
    run(sys.executable, "-B", tests/"verify.py", package)
    image = work / (version+"-guest.iso")
    cd_image(list(guest.iterdir()) + [package/f for f in ("START.txt","LICENSE","NOTICE")], image)
    archive = work / (version+".zip")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(package.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(package).as_posix())
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for name in z.namelist():
            assert z.read(name) == (package/name).read_bytes()
    for f in (archive, image):
        digest = hashlib.sha256(f.read_bytes()).hexdigest()
        f.replace(dist/f.name)
        (dist/(f.name+".sha256")).write_text(digest+"  "+f.name+"\n", encoding="ascii")
        print(f.name, digest)


if __name__ == "__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.version_info[:2]!=(3,12) or sys.maxsize<2**32:
        sys.exit("Use 64-bit Windows Python 3.12 without -O and pass the LLVM-MinGW bin folder.")
    dist.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dist) as temp:
        build(Path(sys.argv[1]).resolve(), Path(temp))
