"""Build a Windows alpha in a fresh directory. Never copy the developer build."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

root=Path(__file__).resolve().parent
dist=root/"dist"
windows=Path(os.environ["SystemRoot"])
ps=windows/"System32/WindowsPowerShell/v1.0/powershell.exe"
csc=windows/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
zig=root/".tools/ziglang/zig.exe"
version="ReCycle-PiSCSI-0.3.0-alpha-win64"

def run(*args,cwd=root):
    subprocess.run(args,cwd=cwd,check=True,timeout=180)

def runtime(folder):
    base=Path(sys.base_prefix)
    folder.mkdir()
    for f in ("python.exe","python312.dll","vcruntime140.dll","vcruntime140_1.dll","LICENSE.txt",
              "DLLs/_ctypes.pyd","DLLs/libffi-8.dll","DLLs/select.pyd","DLLs/zlib1.dll"):
        shutil.copyfile(base/f,folder/Path(f).name)
    (folder/"python312._pth").write_text("python312.zip\n.\n",encoding="ascii")
    lib=base/"Lib"
    with zipfile.ZipFile(folder/"python312.zip","w",zipfile.ZIP_DEFLATED) as z:
        for f in sorted(lib.rglob("*.py")):
            rel=f.relative_to(lib)
            if len(rel.parts)==1 or rel.parts[0] in {
                "collections","ctypes","encodings","json","re","importlib","email","unittest",
                "urllib","concurrent","asyncio","xml","logging","html","http","multiprocessing"}:
                if not set(rel.parts)&{"test","tests","__pycache__"}:
                    z.write(f,rel.as_posix())
    print("Bundled",sys.version)

def build(work):
    package=work/version
    payload=package/"payload"
    session=payload/"session"
    session.mkdir(parents=True)
    for f in ("aspi.c","test.c","probe.c","reader.h","transmit.h","wnaspi32.def","build.ps1"):
        shutil.copyfile(root/f,work/f)
    run(ps,"-NoProfile","-ExecutionPolicy","Bypass","-File",work/"build.ps1","-Compiler",zig,cwd=work)
    shutil.copyfile(work/"build/wnaspi32.dll",session/"wnaspi32.dll")
    for f in ("receive.py","send.py","review.py","pi_reader.py","pi_create.py","transport.py",
              "admin.py","activity.py","gateway.py","provision.py","bridge.ps1","legacy_rules.py","SECURITY.md","START.txt"):
        shutil.copyfile(root/f,payload/f)
    for target,source in ((payload/"ReCycle-PiSCSI.exe","Launcher.cs"),(package/"Setup.exe","Setup.cs")):
        run(csc,"/nologo","/optimize+","/platform:x64","/target:winexe","/codepage:65001","/out:"+str(target),root/source)
    for doc in ("LICENSE","NOTICE","TESTING.md"):
        shutil.copyfile(root/doc,payload/doc)
    (payload/"licenses").mkdir()
    for license_name in ("ZLIB.txt","LIBFFI.txt","MINGW.txt","ZIG.txt"):
        shutil.copyfile(root/"licenses"/license_name,payload/"licenses"/license_name)
    runtime(payload/"runtime")
    run(payload/"runtime/python.exe","-I","-B","-c",
        "import sys;sys.path.insert(0,'.');import review,receive,send,hashlib,ctypes,admin;"
        "assert hashlib.sha256(b'').hexdigest().startswith('e3b0');assert ctypes.windll.user32",cwd=payload)
    run(ps,"-NoProfile","-Command",
        "$ErrorActionPreference='Stop';Get-ChildItem *.ps1 | ForEach-Object { [void][scriptblock]::Create((Get-Content $_.FullName -Raw)) }",cwd=payload)
    run(package/"Setup.exe","--self-test",cwd=package)
    shutil.copyfile(root/"START.txt",package/"START.txt")
    for doc in ("LICENSE","NOTICE","TESTING.md"):
        shutil.copyfile(root/doc,package/doc)
    archive=work/(version+".zip")
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as z:
        for f in sorted(package.rglob("*")):
            if f.is_file():
                if f.name.lower() in {"recycle.exe","settings.txt"} or f.suffix.lower() in {".rcp",".log",".wav",".hds",".pyc",".json",".png"}:
                    raise ValueError(f)
                z.write(f,f.relative_to(package).as_posix())
    with zipfile.ZipFile(archive) as z:
        if z.testzip(): raise RuntimeError("Archive failed verification")
    digest=hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.replace(dist/archive.name)
    (dist/(archive.name+".sha256")).write_text(digest+"  "+archive.name+"\n",encoding="ascii")
    print(dist/archive.name,digest)

if __name__=="__main__":
    if sys.version_info[:2]!=(3,12) or sys.maxsize<2**32 or not zig.exists():
        sys.exit("Use Windows x64 Python 3.12 and set up Zig 0.13 in .tools first.")
    run(sys.executable,"-B","-m","unittest","test_reader","test_send","test_security","test_recovery","test_models")
    dist.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dist) as d:
        build(Path(d))
