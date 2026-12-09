"""watch: run a command where a person or a panel can see it, and end with a line a program can wait for.

  [[brig:watch id=<id> start]]
  ... the command's own output, live ...
  [[brig:watch id=<id> exit=<code>]]

The caller picks the id (a panel uses a fresh random one), so output that merely looks like the end
line can't be mistaken for it. A shell line runs with --sh in its own sh, so its `exit` ends only it.
"""
import re
import secrets
import subprocess
import sys

from . import BrigError

ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
END = re.compile(r"^\[\[brig:watch id=(?P<id>[A-Za-z0-9_-]+) exit=(?P<code>-?\d+)\]\]$", re.M)


def line(wid, code=None):
    return f"[[brig:watch id={wid} start]]" if code is None else f"[[brig:watch id={wid} exit={code}]]"


def watch(argv, sh=False, wid=None):
    if not argv or (sh and len(argv) != 1):
        raise BrigError("usage: brig watch [--id <id>] -- <command> [args...]   or   brig watch --sh -- '<shell line>'")
    wid = wid or secrets.token_hex(6)
    if not ID.match(wid):
        raise BrigError("the id takes letters, digits, - and _ only")
    sys.stdout.write(line(wid) + "\n")
    sys.stdout.flush()
    cmd = ["/bin/sh", "-c", argv[0]] if sh else list(argv)
    try:
        p = subprocess.Popen(cmd)
        try:
            code = p.wait()
        except KeyboardInterrupt:
            p.terminate()
            p.wait()
            code = 130
    except FileNotFoundError:
        sys.stderr.write(f"{cmd[0]}: command not found\n")
        code = 127
    except PermissionError:
        sys.stderr.write(f"{cmd[0]}: permission denied\n")
        code = 126
    code = 128 - code if code < 0 else code
    sys.stdout.write("\n" + line(wid, code) + "\n")
    sys.stdout.flush()
    return code


def ended(text, wid):
    """The exit code if text holds the end line for this id, else None."""
    for m in END.finditer(text):
        if m["id"] == wid:
            return int(m["code"])
    return None
