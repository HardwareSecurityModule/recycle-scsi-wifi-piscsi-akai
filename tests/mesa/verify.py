"""Run the real guest programs through a temporary file share with simulated audio."""
from pathlib import Path
import subprocess,sys,tempfile,shutil
package=Path(sys.argv[1]).resolve()
host=package/"Host"
for model in ["S2000","S3000XL"]:
    with tempfile.TemporaryDirectory(dir=package.parent) as t:
        d=Path(t).resolve()
        for f in ("Check.exe","wnaspi32.dll"):
            shutil.copyfile(package/"XP"/f,d/f)
        ini=d/"MESA-XP.ini"
        ini.write_text("[Bridge]\nDrive=M:\n")
        assert subprocess.run([d/"Check.exe"],cwd=d,timeout=5).returncode==3
        ini.write_text(f"[Bridge]\nModel={model}\nDrive=\n")
        subprocess.run([d/"Check.exe"],cwd=d,check=True,timeout=10)
        ini.write_text(f"[Bridge]\nModel={model}\nDrive=TEST\n")
        cmd=[host/"runtime/python.exe","-I","-B","-c",
            "import sys;sys.path.insert(0,sys.argv[1]);import host;host.session(host.Path.cwd(),sys.argv[2],host.simulate,2)",host,model]
        with subprocess.Popen(cmd,cwd=d,stdout=subprocess.PIPE,text=True) as relay:
            try:
                assert relay.stdout.readline().startswith("Ready.")
                subprocess.run([d/"Check.exe"],cwd=d,check=True,timeout=10)
                assert relay.wait(timeout=3)==0
                print(model,relay.stdout.read())
            finally:
                if relay.poll() is None:relay.terminate()
        assert not list(d.glob("mesa.*"))
        assert "Live Akai catalog" in (d/"mesa-aspi.log").read_text()
