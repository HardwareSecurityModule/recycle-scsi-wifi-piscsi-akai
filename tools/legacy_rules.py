"""Optional local Pi administration for verified 0.1 rules. No SSH endpoint."""
from pathlib import Path
import os
import re
import subprocess
import sys

BACKUP=Path("/var/lib/recycle-bridge-legacy")
RULES=Path("/etc/sudoers.d")


def inspect(user):
    if not re.fullmatch("[a-z_][a-z0-9_-]*",user):
        raise ValueError("Run via sudo as the original installing user")
    for item in ("recycle-create","recycle-reader"):
        active=RULES/item
        archive=BACKUP/item
        paths=[p for p in (active,archive) if os.path.lexists(p)]
        if len(paths)>1:
            raise ValueError("Conflicting copies of "+item)
        if not paths:
            continue
        p=paths[0]
        if p.is_symlink() or not p.is_file() or p.stat().st_uid or p.stat().st_mode & 0o022:
            raise ValueError("Unexpected ownership, link or permissions")
        if p.read_text()!=f'{user} ALL=(root) NOPASSWD: /usr/local/sbin/{item} ""\n':
            raise ValueError("Unexpected rule "+item)
        subprocess.run(["/usr/sbin/visudo","-cf",str(p)],check=True)
        yield active,archive,p


def main(action):
    if action not in ("check","disable","restore") or os.geteuid():
        raise SystemExit("Use sudo with check, disable or restore")
    if action=="disable":
        BACKUP.mkdir(mode=0o700,exist_ok=True)
    if os.path.lexists(BACKUP) and (BACKUP.is_symlink() or BACKUP.stat().st_uid or BACKUP.stat().st_mode & 0o077):
        raise ValueError("Unsafe backup directory")
    items=list(inspect(os.environ.get("SUDO_USER","")))
    for active,archive,current in items:
        if action=="disable" and current==active:
            active.rename(archive)
        elif action=="restore" and current==archive:
            archive.rename(active)
        print(active.name,"enabled" if active.exists() else "disabled")
    if not items:
        print("No legacy ReCycle grants found.")


if __name__=="__main__":
    main(sys.argv[1] if len(sys.argv)==2 else "")
