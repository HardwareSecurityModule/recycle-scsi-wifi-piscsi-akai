#!/usr/bin/python3 -I
"""Restricted login shell and forced SSH command for the bridge user."""
import os
import sys

ROOT = "/usr/local/lib/recycle-bridge"
SUDO = "/usr/bin/sudo"


def dispatch(args, operation):
    if args != ["-c", "bridge"]:
        raise ValueError("Restricted login")
    if operation in ("read", "create"):
        return [SUDO, "-n", "--", ROOT + "/" + operation]
    if operation == "can-write":
        if not os.access(ROOT + "/create", os.X_OK):
            raise ValueError("Writer disabled")
        return [SUDO, "-n", "-l", ROOT + "/create"]
    raise ValueError("Unsupported operation")


if __name__ == "__main__":
    try:
        argv = dispatch(sys.argv[1:], os.environ.get("SSH_ORIGINAL_COMMAND"))
    except ValueError as error:
        sys.exit(str(error))
    os.execve(SUDO, argv, {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
