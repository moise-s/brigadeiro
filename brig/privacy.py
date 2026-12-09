"""privacy: fail when a folder holds any of the person's private words.

The words live outside the repo, one per line, in ~/.config/brigadeiro/private-words.txt (or the file
--words names): plain words match anywhere, case-insensitively; a line starting with "re:" is a regular
expression; lines starting with # are comments.
"""
import os
import re

from . import BrigError
from .config import HOME

DEFAULT_WORDS = os.path.join(HOME, ".config", "brigadeiro", "private-words.txt")
SKIP_DIRS = {".git", "dist", "build", "__pycache__", ".venv", "node_modules"}


def load_words(path=None):
    path = path or DEFAULT_WORDS
    if not os.path.exists(path):
        raise BrigError(f"no word list at {path}: write one word per line (it stays outside the repo)")
    pats = []
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            word = raw.strip()
            if not word or word.startswith("#"):
                continue
            try:
                pats.append(re.compile(word[3:] if word.startswith("re:") else re.escape(word), re.I))
            except re.error as e:
                raise BrigError(f"{path}: bad pattern {word!r}: {e}")
    if not pats:
        raise BrigError(f"{path} lists no words")
    return pats


def scan(root, pats):
    """[(file, line number, the matching text)] for every hit under root."""
    hits = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, root)
            for p in pats:
                if p.search(rel):
                    hits.append((rel, 0, p.search(rel).group(0)))
            try:
                with open(path, encoding="utf-8") as fh:
                    lines = fh.read().splitlines()
            except (UnicodeDecodeError, OSError):
                continue
            for i, line in enumerate(lines, 1):
                for p in pats:
                    m = p.search(line)
                    if m:
                        hits.append((rel, i, m.group(0)))
    return hits
