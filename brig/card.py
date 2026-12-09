"""Cards: the one-page record of a served ticket, and DELIVERIES.md, the list of them.

A card is <plans>/<ticket>/card.md: front matter (ticket, title, status, repos, updated) and eight sections
in order. Every served ticket needs a valid card, listed in DELIVERIES.md by its ticket key.
"""
import os
import re

from . import BrigError
from . import state as st

HEADINGS = ["TL;DR", "In", "Out", "How it works", "What changed", "Verified by", "Risks, limits, follow-ups",
            "Where to look"]
KEYS = ["ticket", "title", "status", "repos", "updated"]
STATUSES = {"merged", "released", "rolled-back"}
TLDR_MAX_BULLETS, TLDR_MAX_CHARS = 5, 900
LEFTOVERS = re.compile(r"<TICKET>|<title>|<one line|<repo>#|<!-- guide:")
BULLET = re.compile(r"^ {0,3}(?:[-*+]|\d+[.)])\s+\S", re.M)
PR_REF = re.compile(r"(?:#|/pull/)\d+")


def front_matter(text):
    """(fields or None, body). Reads key: value, key: [a, b], and a key followed by '- item' lines."""
    text = text.lstrip("﻿").replace("\r\n", "\n")
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---", 3)
    if end < 0:
        return None, text
    fields, key = {}, None
    for line in text[4:end].split("\n"):
        item = re.match(r"^\s+-\s*(.*)$", line)
        if item and key:
            if not isinstance(fields[key], list):
                fields[key] = []
            if item.group(1).strip():
                fields[key].append(item.group(1).strip().strip("'\""))
            continue
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if not m:
            continue
        key, value = m.group(1), m.group(2).strip()
        if value.startswith("[") and value.endswith("]"):
            fields[key] = [v.strip().strip("'\"") for v in value[1:-1].split(",") if v.strip()]
        else:
            fields[key] = value.strip("'\"")
    body = text[end + 4:]
    return fields, body[1:] if body.startswith("\n") else body


def sections(body):
    """[(heading, text)] for '## ' headings outside fenced code; the last section runs to the end."""
    out, fence, title, buf = [], None, None, []
    for line in body.split("\n"):
        m = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if m:
            mark = m.group(1)
            if fence is None:
                fence = mark
            elif mark[0] == fence[0] and len(mark) >= len(fence):
                fence = None
        elif fence is None and line.startswith("## "):
            if title is not None:
                out.append((title, "\n".join(buf)))
            title, buf = line[3:].strip(), []
            continue
        if title is not None:
            buf.append(line)
    if title is not None:
        out.append((title, "\n".join(buf)))
    return out


def check_card(text):
    """The problems with one card's text; an empty list means it's valid."""
    fm, body = front_matter(text)
    if fm is None:
        return ["missing front matter (--- lines at the top)"]
    errs = [f"front matter: {k} is missing or empty" for k in KEYS if not fm.get(k)]
    if fm.get("status") and fm["status"] not in STATUSES:
        errs.append(f"front matter: status {fm['status']!r} isn't one of {', '.join(sorted(STATUSES))}")
    secs = sections(body)
    names = [t for t, _ in secs]
    errs += [f"section {h!r} appears {names.count(h)} times" for h in HEADINGS if names.count(h) > 1]
    missing = [h for h in HEADINGS if h not in names]
    errs += [f"missing section: {h}" for h in missing]
    order = [t for t in dict.fromkeys(names) if t in HEADINGS]
    if not missing and order != HEADINGS:
        errs.append("sections out of order: " + ", ".join(order))
    first = {}
    for t, s in secs:
        first.setdefault(t, s)
    tldr = first.get("TL;DR")
    if tldr is not None:
        n = len(BULLET.findall(tldr))
        if not 1 <= n <= TLDR_MAX_BULLETS:
            errs.append(f"TL;DR has {n} bullets (1 to {TLDR_MAX_BULLETS})")
        if len(tldr.strip()) > TLDR_MAX_CHARS:
            errs.append(f"TL;DR is {len(tldr.strip())} characters (at most {TLDR_MAX_CHARS})")
    out = first.get("Out")
    if out is not None and not PR_REF.search(out):
        errs.append("Out: no PR (write repo#123 or a PR link)")
    if LEFTOVERS.search(text):
        errs.append("template text left in (a <placeholder> or a <!-- guide: --> comment)")
    return errs


def listed(index_text, ticket):
    """Whether DELIVERIES.md names the ticket as a whole key (T-19 is not T-190)."""
    return re.search(r"(?<![\w-])" + re.escape(ticket) + r"(?![\w-])", index_text) is not None


def read_text(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def check_store(plans):
    """{ticket folder: [problems]} for every served ticket or card in a plans repo."""
    if not os.path.isdir(plans):
        raise BrigError(f"no folder {plans}")
    index_path = os.path.join(plans, "DELIVERIES.md")
    index = read_text(index_path) if os.path.exists(index_path) else ""
    report = {}
    for name in sorted(os.listdir(plans)):
        path = os.path.join(plans, name)
        if name.startswith(".") or not os.path.isdir(path):
            continue
        errs = []
        try:
            state = st.read(path)
        except BrigError as e:
            state, errs = None, [str(e)]
        card = os.path.join(path, "card.md")
        if not os.path.exists(card):
            if state and state.get("stage") == "served":
                errs.append("served, but there's no card.md")
        else:
            text = read_text(card)
            errs += check_card(text)
            ticket = (front_matter(text)[0] or {}).get("ticket") or name
            if ticket != name:
                errs.append(f"the card says ticket {ticket}, but its folder is {name}")
            if not listed(index, ticket):
                errs.append(f"{ticket} isn't listed in DELIVERIES.md")
        if errs:
            report[name] = errs
    return report


def new_card(plans, ticket):
    """Start a card from the template in the ticket's folder."""
    path, state = st.load(plans, ticket)
    card = os.path.join(path, "card.md")
    if os.path.exists(card):
        raise BrigError(f"{card} already exists")
    text = st.template("card.md").replace("<TICKET>", ticket)
    if state.get("title"):
        text = text.replace("<title>", state["title"])
    with open(card, "w", encoding="utf-8") as fh:
        fh.write(text)
    return card
