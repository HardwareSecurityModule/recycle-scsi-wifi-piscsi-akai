"""Build a Windows alpha in a fresh directory. Never copy the developer build."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

root=Path(__file__).resolve().parents[1]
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
    run(ps,"-NoProfile","-ExecutionPolicy","Bypass","-File",root/"scripts/build.ps1",
        "-Compiler",zig,"-PackageOutput",work/"build")
    shutil.copyfile(work/"build/wnaspi32.dll",session/"wnaspi32.dll")
    for f in ("receive.py","send.py","review.py","pi_reader.py","pi_create.py","transport.py",
              "admin.py","activity.py","gateway.py","provision.py"):
        shutil.copyfile(root/"src/bridge"/f,payload/f)
    for source in ("installer/bridge.ps1","tools/legacy_rules.py","docs/START.txt"):
        shutil.copyfile(root/source,payload/Path(source).name)
    # Source links are relative to the repository. Installed documents sit together.
    security=(root/"SECURITY.md").read_text(encoding="utf8")
    (payload/"SECURITY.md").write_text(security.replace("](docs/","](").replace("](tools/","]("),encoding="utf8")
    guide=(root/"docs/TESTING.md").read_text(encoding="utf8").replace("](../SECURITY.md)","](SECURITY.md)")
    (payload/"TESTING.md").write_text(guide,encoding="utf8")
    (package/"TESTING.md").write_text(guide.replace("](SECURITY.md)","](payload/SECURITY.md)"),encoding="utf8")
    for target,source in ((payload/"ReCycle-PiSCSI.exe","src/launcher/Launcher.cs"),(package/"Setup.exe","installer/Setup.cs")):
        run(csc,"/nologo","/optimize+","/platform:x64","/target:winexe","/codepage:65001","/out:"+str(target),root/source)
    for doc in ("LICENSE","NOTICE"):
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
    shutil.copyfile(payload/"START.txt",package/"START.txt")
    for doc in ("LICENSE","NOTICE"):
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
    run(sys.executable,"-B",root/"scripts/test.py")
    dist.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dist) as d:
        build(Path(d))
