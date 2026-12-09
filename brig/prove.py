"""prove and verify: a check's evidence in tasting.md, sealed in a chain.

Each block holds the command, its exit code, the time, the last lines of output and a seal: a hash of
those and of the previous block's seal. Editing, moving or deleting a block breaks every seal from there
on. When the folder has a state.json, the last seal is kept there too, so removing the last blocks shows.

Seals catch mistakes and casual edits, not a forger with a hash function: the guard refuses hand edits to
tasting.md, and the fresh-session review reads the evidence.
"""
import collections
import datetime
import hashlib
import os
import re
import shlex
import subprocess
import sys

from . import BrigError
from . import state as st

NAME = "tasting.md"
TAIL = 30
KEEP_BYTES = 256 * 1024
HEADER = "<!-- Written by brig prove. Don't edit by hand: brig verify checks every block. -->\n\n"
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
BLOCK = re.compile(
    r"^### (?P<n>\d+)\. (?P<title>[^\n]*)\n"
    r"- exit: (?P<exit>-?\d+)\n- at: (?P<at>[^\n]+)\n- seal: (?P<seal>[0-9a-f]{16})\n\n"
    r"(?P<f1>`{3,})sh\n(?P<cmd>.*?)\n(?P=f1)\n\n"
    r"(?P<f2>`{3,})text\n(?P<out>.*?)(?P=f2)\n",
    re.S | re.M)


def seal(prev, n, cmd, code, at, out):
    data = "\0".join([prev, str(n), cmd, str(code), at, out]).encode("utf-8", "surrogatepass")
    return hashlib.sha256(data).hexdigest()[:16]


def fence(text):
    """A code fence longer than any run of backticks inside text."""
    return "`" * max(3, max((len(r) for r in re.findall(r"`+", text)), default=0) + 1)


def clean(raw):
    """Output bytes as text lines: any encoding, no colours, progress redraws reduced to their last state."""
    text = ANSI.sub("", raw.decode("utf-8", "replace").replace("\r\n", "\n"))
    lines = [CONTROL.sub("", line.rstrip("\r").rsplit("\r", 1)[-1]) for line in text.split("\n")]
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def tasting_path(target):
    """The tasting.md that target names: a ticket folder, or a file called tasting.md."""
    path = os.path.abspath(target or NAME)
    if os.path.isdir(path):
        path = os.path.join(path, NAME)
    if os.path.basename(path) != NAME:
        raise BrigError(f"evidence goes in a file named {NAME}, which the guard protects; not in {os.path.basename(path)}")
    return path


def read_blocks(path):
    if not os.path.exists(path):
        return "", []
    with open(path, encoding="utf-8", newline="") as fh:
        text = fh.read()
    return text, list(BLOCK.finditer(text))


def run_command(argv, sh=False, cwd=None, echo=True):
    """Run argv as given (or one shell line with sh), show the output live; return (exit code, output tail)."""
    cmd = ["/bin/sh", "-c", argv[0]] if sh else list(argv)
    try:
        p = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT)
    except FileNotFoundError:
        return 127, f"{cmd[0]}: command not found\n".encode()
    except PermissionError:
        return 126, f"{cmd[0]}: permission denied\n".encode()
    kept, size = collections.deque(), 0
    shown = sys.stdout.buffer if echo else None
    try:
        fd = p.stdout.fileno()
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            if shown:
                shown.write(chunk)
                shown.flush()
            kept.append(chunk)
            size += len(chunk)
            while size > KEEP_BYTES and len(kept) > 1:
                size -= len(kept.popleft())
        code = p.wait()
    except KeyboardInterrupt:
        p.terminate()
        p.wait()
        kept.append(b"\n[interrupted]\n")
        code = 130
    finally:
        p.stdout.close()
    return (128 - code if code < 0 else code), b"".join(kept)


def prove(argv, sh=False, target=None, cwd=None, echo=True, now=None):
    """Run a check and append its sealed evidence. Returns the command's exit code."""
    if not argv or (sh and len(argv) != 1):
        raise BrigError("usage: brig prove [--file <folder or tasting.md>] -- <command> [args...]"
                        "   or   brig prove --sh -- '<shell line>'")
    path = tasting_path(target)
    text, blocks = read_blocks(path)
    if blocks:
        problems = verify(path)[0]
        if problems:
            print(f"brig: warning: {path} already fails verify: {problems[0]}", file=sys.stderr)
    cmd_text = argv[0].rstrip("\n") if sh else shlex.join(argv)
    at = (now or datetime.datetime.now().astimezone()).strftime("%Y-%m-%d %H:%M:%S %z")
    code, raw = run_command(argv, sh=sh, cwd=cwd, echo=echo)
    lines = clean(raw)
    out = (f"[{len(lines) - TAIL} earlier lines not kept]\n" if len(lines) > TAIL else "")
    out += "".join(line + "\n" for line in lines[-TAIL:])
    n = len(blocks) + 1
    s = seal(blocks[-1]["seal"] if blocks else "", n, cmd_text, code, at, out)
    first = cmd_text.split("\n", 1)[0]
    title = first[:72] + ("…" if len(first) > 72 or "\n" in cmd_text else "")
    f1, f2 = fence(cmd_text), fence(out)
    block = (f"### {n}. {title}\n- exit: {code}\n- at: {at}\n- seal: {s}\n\n"
             f"{f1}sh\n{cmd_text}\n{f1}\n\n{f2}text\n{out}{f2}\n\n")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        if not text:
            fh.write(HEADER)
        fh.write(block)
    folder = os.path.dirname(path)
    state = st.read(folder)
    if state is not None:
        state["tasting"] = {"blocks": n, "head": s}
        st.write(folder, state)
    return code


def verify(target):
    """Return (problems, number of blocks) for a tasting.md."""
    path = tasting_path(target)
    if not os.path.exists(path):
        raise BrigError(f"no {path}")
    text, blocks = read_blocks(path)
    problems, pos, prev = [], 0, ""
    if text.startswith(HEADER):
        pos = len(HEADER)
    for i, m in enumerate(blocks, 1):
        if text[pos:m.start()].strip():
            problems.append(f"text not written by brig prove before check {m['n']}")
        if int(m["n"]) != i:
            problems.append(f"check {m['n']} is out of place (expected {i})")
        if seal(prev, int(m["n"]), m["cmd"], int(m["exit"]), m["at"], m["out"]) != m["seal"]:
            problems.append(f"check {m['n']} ({m['title']}) was edited, or a check before it was moved or removed")
        prev, pos = m["seal"], m.end()
    if text[pos:].strip():
        problems.append("text not written by brig prove at the end")
    state = st.read(os.path.dirname(path))
    head = (state or {}).get("tasting")
    if head and (head.get("blocks") != len(blocks) or head.get("head") != prev):
        problems.append(f"state.json records {head.get('blocks')} checks, the file has {len(blocks)}: "
                        f"checks were removed or added by hand")
    return problems, len(blocks)
