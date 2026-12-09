"""The Kitchen's data: health, memory, stats and search, as JSON. Read-only.

The shapes are the ones Herdr's Kitchen panels read. `brig kitchen` combines them with the contract
version, the time and an error per part, so one failing part never hides the others. Every path and name
comes from the config (see config.example.json); a check with nothing configured says so.
"""
import base64
import datetime as dt
import hashlib
import json
import os
import re
import select
import shutil
import statistics
import subprocess
import sys
import time

from . import CONTRACT, __version__
from .config import HOME, contexts, expand

TICKET = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
DONE_DEFAULT = r"completed and checked at (\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)"


def front_matter(path, limit=8000):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            head = fh.read(limit)
    except OSError:
        return {}
    if not head.startswith("---"):
        return {}
    end = head.find("\n---", 3)
    out = {}
    for line in head[3:end if end > 0 else 0].splitlines():
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return out


def run(args, timeout=8, cwd=None):
    """(exit code, stdout); the code is None when the program couldn't run or timed out."""
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, cwd=cwd)
        return r.returncode, r.stdout
    except (OSError, subprocess.SubprocessError):
        return None, ""


def git(repo, *args, timeout=6):
    return run(["git", "--no-optional-locks", "-C", repo, *args], timeout=timeout)


def roots(cfg, ctx):
    return [expand(r).rstrip("/") for r in contexts(cfg).get(ctx, {}).get("roots", [])]


def git_repos(root):
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return []
    return [os.path.join(root, n) for n in names if os.path.isdir(os.path.join(root, n, ".git"))]


def notes_root(cfg):
    return expand(cfg.get("notes") or "")


# ---------- memory ----------

def memory(cfg, now=None):
    now = now or time.time()
    today = dt.date.fromtimestamp(now).isoformat()
    base_root, notes = notes_root(cfg), []
    for scope, ctx in contexts(cfg).items():
        rel = ctx.get("memory")
        if not rel or not base_root:
            continue
        for dirpath, dirnames, filenames in os.walk(os.path.join(base_root, rel)):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for fn in filenames:
                if not fn.endswith(".md"):
                    continue
                path = os.path.join(dirpath, fn)
                fm = front_matter(path)
                if fm.get("type") != "memory":
                    continue
                notes.append({
                    "title": fn[:-3], "path": path, "scope": scope,
                    "kind": fm.get("memory_kind") or "memory", "status": fm.get("status", ""),
                    "created": fm.get("created", ""), "updated": fm.get("updated", ""),
                    "review_after": fm.get("review_after", ""), "mtime": int(os.path.getmtime(path) * 1000),
                })
    scopes = list(contexts(cfg)) or ["work", "personal"]
    accepted = [n for n in notes if n["status"] == "active"]
    waiting = [n for n in notes if n["status"] == "inbox"]
    overdue = [n for n in notes if n["status"] in ("active", "inbox")
               and re.match(r"\d{4}-\d{2}-\d{2}$", n["review_after"] or "") and n["review_after"] < today]
    by_kind = {}
    for n in accepted:
        by_kind[n["kind"]] = by_kind.get(n["kind"], 0) + 1
    oldest = {}
    for s in scopes:
        ages = [(now * 1000 - n["mtime"]) / 86400000 for n in waiting if n["scope"] == s]
        oldest[s] = round(max(ages)) if ages else 0
    mem_file = None
    path = expand(cfg.get("memory_file") or "")
    if path:
        try:
            st = os.stat(path)
            with open(path, encoding="utf-8", errors="replace") as fh:
                lines = sum(1 for line in fh if line.strip())
            mem_file = {"bytes": st.st_size, "lines": lines, "cap_bytes": 25000, "cap_lines": 200,
                        "budget_lines": int(cfg.get("memory_file_budget_lines", 15))}
        except OSError:
            mem_file = None
    recent = sorted(accepted, key=lambda n: n["updated"] or n["created"], reverse=True)[:8]
    return {
        "accepted": {s: sum(1 for n in accepted if n["scope"] == s) for s in scopes},
        "waiting": {s: sum(1 for n in waiting if n["scope"] == s) for s in scopes},
        "oldest_days": oldest,
        "by_kind": by_kind,
        "overdue": sorted(overdue, key=lambda n: n["review_after"])[:12],
        "overdue_count": {s: sum(1 for n in overdue if n["scope"] == s) for s in scopes},
        "recent": recent,
        "memory_file": mem_file,
    }


# ---------- health ----------

def check(cid, name, points, maxp, status, value, hint, fix=None):
    return {"id": cid, "name": name, "points": points, "max": maxp, "status": status, "value": value,
            "hint": hint, "fix": fix}


def not_set(cid, name, maxp, key):
    return check(cid, name, 0, maxp, "warn", "not set up", f"Set {key} in the brig config to check this.")


def backup_check(cfg, now):
    b = cfg.get("backup") or {}
    log = expand(b.get("log") or "")
    if not log:
        return not_set("backup", "Nightly backup", 15, "backup.log")
    try:
        with open(log, "rb") as fh:
            fh.seek(max(0, os.path.getsize(log) - 65536))
            tail = fh.read().decode("utf-8", "replace")
    except OSError:
        return check("backup", "Nightly backup", 0, 15, "bad", "no log found", "The backup log is missing.")
    stamps = re.findall(b.get("done") or DONE_DEFAULT, tail)
    if not stamps:
        return check("backup", "Nightly backup", 0, 15, "bad", "no completed run in the log",
                     "The last runs didn't finish.", {"kind": "backup"})
    at = dt.datetime.strptime(stamps[-1], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).timestamp()
    hours = (now - at) / 3600
    label = f"checked {round(hours)} h ago" if hours < 48 else f"checked {round(hours / 24)} days ago"
    if hours <= 30:
        return check("backup", "Nightly backup", 15, 15, "ok", label, "Encrypted backup to the home server, checked.")
    return check("backup", "Nightly backup", 7 if hours <= 72 else 0, 15, "warn" if hours <= 72 else "bad", label,
                 "The home server may be off, or the job failed: see its error log.", {"kind": "backup"})


def offsite_check(cfg):
    word = (cfg.get("offsite_word") or "offsite").lower()
    agents = os.path.join(HOME, "Library/LaunchAgents")
    found = [f for f in (os.listdir(agents) if os.path.isdir(agents) else []) if word in f.lower()]
    if found:
        return check("offsite", "Copy outside the house", 15, 15, "ok", found[0], "A second encrypted backup leaves the house.")
    return check("offsite", "Copy outside the house", 0, 15, "bad", "none",
                 "Every copy of the notes, plans and agent memory is in one house.", {"kind": "start", "what": "offsite"})


def server_check(cfg):
    alias = cfg.get("home_server")
    if not alias:
        return not_set("server", "Home server", 10, "home_server")
    code, out = run(["ssh", "-G", alias], timeout=4)
    host = next((line.split(None, 1)[1].strip() for line in out.splitlines()
                 if line.lower().startswith("hostname ")), None)
    if code != 0 or not host or host.lower() == alias.lower():
        # ssh -G prints the alias itself as the host name when ~/.ssh/config has no entry for it
        return check("server", "Home server", 0, 10, "warn", "no ssh entry", f"No {alias} entry in ~/.ssh/config.")
    code, _ = run(["/usr/bin/nc", "-z", "-G", "3", host, "22"], timeout=5)
    if code == 0:
        return check("server", "Home server", 10, 10, "ok", "reachable", "The notes copy and backups are up.")
    return check("server", "Home server", 0, 10, "bad", "unreachable",
                 "Backups and home apps stop while it's down; work goes on.", {"kind": "homelab"})


def memory_file_check(mem):
    f = mem.get("memory_file")
    if not f:
        return check("memfile", "Always-loaded memory", 10, 10, "ok", "none", "No always-loaded memory file.")
    value = f"{f['lines']} lines, {f['bytes'] / 1000:.1f} of 25 KB"
    if f["lines"] <= f["budget_lines"]:
        return check("memfile", "Always-loaded memory", 10, 10, "ok", value, f"Within the {f['budget_lines']}-line budget.")
    share = f["bytes"] / f["cap_bytes"]
    pts = 6 if share < 0.5 else 3 if share < 1 else 0
    return check("memfile", "Always-loaded memory", pts, 10, "warn" if share < 1 else "bad", value,
                 f"Loads into every session (about {round(f['bytes'] / 4 / 1000, 1)}K tokens); past 25 KB new lines silently stop loading.",
                 {"kind": "start", "what": "memfile"})


def inbox_check(mem):
    n = sum(mem["waiting"].values())
    old = max(list(mem["oldest_days"].values()) or [0])
    pts = 10 if n <= 20 else 5 if n <= 60 else 0
    return check("inbox", "Memory inbox", pts, 10, "ok" if n <= 20 else "warn" if n <= 60 else "bad",
                 f"{n} waiting, oldest {old} days", "Candidates nobody reviewed; the pitfalls that matter hide here.",
                 {"kind": "review"})


def overdue_check(mem):
    n = sum(mem["overdue_count"].values())
    pts = 10 if n == 0 else 5 if n <= 5 else 0
    return check("overdue", "Memory past review date", pts, 10, "ok" if n == 0 else "warn" if n <= 5 else "bad",
                 f"{n} notes", "Time-sensitive memory that may no longer be true.", {"kind": "review"})


def guardrails_section(path):
    """The '# Guardrails' section of an instruction file, heading included; None when it has none."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return None
    m = re.search(r"^# Guardrails\b.*?(?=^# |\Z)", text, re.S | re.M)
    return m.group(0).strip() if m else None


def guardrails_check(cfg):
    files = [expand(p) for p in cfg.get("guardrails") or []]
    if not files:
        return not_set("guardrails", "Guardrails", 10, "guardrails")
    sections = {f: guardrails_section(f) for f in files}
    missing = [os.path.basename(f) for f, s in sections.items() if not s]
    fix = {"kind": "start", "what": "guardrails"}
    if missing:
        return check("guardrails", "Guardrails", 0, 10, "bad", "missing in " + ", ".join(missing),
                     "An agent whose file has no Guardrails section works without the rules.", fix)
    rules = [sum(1 for line in s.splitlines() if line.startswith("- ")) for s in sections.values()]
    if len(set(sections.values())) == 1:
        return check("guardrails", "Guardrails", 10, 10, "ok", f"{rules[0]} rules, same in {len(rules)} files",
                     "Every agent reads the same rules.")
    return check("guardrails", "Guardrails", 5, 10, "warn",
                 ", ".join(f"{os.path.basename(f)} {n}" for f, n in zip(sections, rules)) + " rules, worded differently",
                 "The files differ, so agents follow different rules.", fix)


def uncommitted_check(cfg):
    dirty, unknown = [], []
    for root in roots(cfg, cfg.get("watch_repos") or "personal"):
        for repo in git_repos(root):
            code, out = git(repo, "status", "--porcelain", "-uall")
            if code != 0:
                unknown.append(os.path.basename(repo))  # a timeout or an error is not "clean"
                continue
            n = len([line for line in out.splitlines() if line.strip()])
            if n:
                dirty.append({"repo": os.path.basename(repo), "files": n})
    dirty.sort(key=lambda d: -d["files"])
    if not dirty and not unknown:
        return check("uncommitted", "Uncommitted personal work", 5, 5, "ok", "clean", "Nothing at risk outside git.")
    if not dirty:
        return check("uncommitted", "Uncommitted personal work", 3, 5, "warn", f"couldn't read {', '.join(unknown[:3])}",
                     "git didn't answer in time for these repos.")
    worst = dirty[0]
    value = ", ".join(f"{d['repo']} {d['files']}" for d in dirty[:3]) + (f" (+{len(unknown)} unread)" if unknown else "")
    big = worst["files"] >= 20
    return check("uncommitted", "Uncommitted personal work", 0 if big else 3, 5, "bad" if big else "warn", value,
                 "Files that exist on one disk only.", {"kind": "start", "what": "uncommitted", "repo": worst["repo"]})


def disk_check():
    u = shutil.disk_usage("/")
    free = u.free / u.total
    pts = 5 if free >= 0.15 else 2 if free >= 0.08 else 0
    return check("disk", "Disk space", pts, 5, "ok" if free >= 0.15 else "warn" if free >= 0.08 else "bad",
                 f"{round(free * 100)}% free ({u.free // 10**9} GB)", "Agents, worktrees and caches need room.")


def identity_check(cfg):
    ident = cfg.get("identity") or {}
    owner, other = ident.get("owner"), ident.get("not")
    if not owner or not other:
        return not_set("identity", "Commit identity", 5, "identity.owner and identity.not")
    wrong = []
    for root in roots(cfg, cfg.get("watch_repos") or "personal"):
        for repo in git_repos(root):
            code, remote = git(repo, "remote", "get-url", "origin", timeout=4)
            if code != 0 or owner not in remote:
                continue
            code, out = git(repo, "log", "-300", "--format=%an %ae")
            n = sum(1 for line in out.splitlines() if other in line)
            if n:
                wrong.append({"repo": os.path.basename(repo), "commits": n})
    if not wrong:
        return check("identity", "Commit identity", 5, 5, "ok", "personal account everywhere",
                     "Personal repos carry only the personal account.")
    value = ", ".join(f"{w['repo']} {w['commits']}" for w in wrong[:3])
    return check("identity", "Commit identity", 0, 5, "warn", value,
                 "Personal repos with commits by the work account; set the account by folder and remote.",
                 {"kind": "start", "what": "identity"})


def health(cfg, mem=None, now=None):
    now = now or time.time()
    mem = mem or memory(cfg, now)
    checks = [backup_check(cfg, now), offsite_check(cfg), server_check(cfg), memory_file_check(mem), inbox_check(mem),
              overdue_check(mem), guardrails_check(cfg), uncommitted_check(cfg), disk_check(), identity_check(cfg)]
    return {"checks": checks, "score": sum(c["points"] for c in checks), "max": sum(c["max"] for c in checks)}


# ---------- stats ----------

def session_span(path, kind):
    """(start, end, cwd) of a Claude transcript or Codex rollout, reading only its head and tail."""
    start = cwd = None
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for i, line in enumerate(fh):
                if i > 400 or (start and cwd):
                    break
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                ts = d.get("timestamp")
                if kind == "codex" and d.get("type") == "session_meta":
                    cwd = cwd or (d.get("payload") or {}).get("cwd")
                    ts = ts or (d.get("payload") or {}).get("timestamp")
                cwd = cwd or d.get("cwd")
                start = start or ts
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            fh.seek(max(0, size - 131072))
            tail = fh.read().decode("utf-8", "replace").splitlines()
        end = None
        for line in reversed(tail):
            m = re.search(r'"timestamp"\s*:\s*"([^"]+)"', line)
            if m:
                end = m.group(1)
                break
    except OSError:
        return None
    parse = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() if s else None
    try:
        a, b = parse(start), parse(end)
    except ValueError:
        return None
    if not a:
        return None
    return {"start": a, "end": max(a, b or a), "cwd": cwd}


def sessions(cfg, now):
    cache_dir = expand(cfg.get("cache") or "~/.cache/brigadeiro")
    os.makedirs(cache_dir, exist_ok=True)
    cache_path = os.path.join(cache_dir, "sessions.json")
    try:
        with open(cache_path, encoding="utf-8") as fh:
            cache = json.load(fh)
    except (OSError, ValueError):
        cache = {}
    horizon = now - 40 * 86400
    files = []
    proj = expand(cfg.get("claude_projects") or "~/.claude/projects")
    for d in (os.listdir(proj) if os.path.isdir(proj) else []):
        full = os.path.join(proj, d)
        for fn in (os.listdir(full) if os.path.isdir(full) else []):
            if fn.endswith(".jsonl"):
                files.append((os.path.join(full, fn), "claude"))
    for dirpath, _dirs, filenames in os.walk(expand(cfg.get("codex_sessions") or "~/.codex/sessions")):
        for fn in filenames:
            if fn.startswith("rollout-") and fn.endswith(".jsonl"):
                files.append((os.path.join(dirpath, fn), "codex"))
    out, fresh = [], {}
    for path, kind in files:
        try:
            st = os.stat(path)
        except OSError:
            continue
        if st.st_mtime < horizon:
            continue
        key = f"{st.st_mtime:.0f}:{st.st_size}"
        rec = cache.get(path)
        if not rec or rec.get("key") != key:
            span = session_span(path, kind)
            rec = {"key": key, "kind": kind, **(span or {"start": None})}
        fresh[path] = rec
        if rec.get("start"):
            out.append(rec)
    tmp = cache_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(fresh, fh)
    os.replace(tmp, cache_path)
    return out


def pr_snapshot(cfg):
    snap = cfg.get("pr_snapshot") or {}
    folder, login = expand(snap.get("dir") or ""), snap.get("login")
    if not folder or not login:
        return None
    try:
        with open(os.path.join(folder, "pr_stats.json"), encoding="utf-8") as fh:
            rows = json.load(fh)["rows"]
        with open(os.path.join(folder, "git_stats.json"), encoding="utf-8") as fh:
            git_rows = {r["label"]: r for r in json.load(fh)["rows"]}
    except (OSError, ValueError, KeyError):
        return None
    mine = [r for r in rows if r.get("author") == login]
    others = [r for r in rows if r.get("author") != login]
    if not mine or not others:
        return None

    def non_test(r):
        return max(0, r.get("add", 0) - (r.get("comp") or {}).get("test:total", 0))
    return {
        "asof": snap.get("asof", ""), "prs": len(mine),
        "median_added": round(statistics.median(r.get("add", 0) for r in mine)),
        "median_added_others": round(statistics.median(r.get("add", 0) for r in others)),
        "median_non_test": round(statistics.median(non_test(r) for r in mine)),
        "median_non_test_others": round(statistics.median(non_test(r) for r in others)),
        "test_share": round(git_rows.get(snap.get("mine_label", ""), {}).get("test_pct", 0)),
        "test_share_others": round(git_rows.get(snap.get("others_label", ""), {}).get("test_pct", 0)),
    }


def stats(cfg, now=None):
    now = now or time.time()
    today = dt.date.fromtimestamp(now)
    days = [(today - dt.timedelta(days=13 - i)) for i in range(14)]
    index = {d.isoformat(): i for i, d in enumerate(days)}
    count = {"claude": [0] * 14, "codex": [0] * 14}
    for s in sessions(cfg, now):
        day = dt.date.fromtimestamp(s["start"]).isoformat()
        if day in index:
            count[s["kind"]][index[day]] += 1
    scopes = list(contexts(cfg)) or ["work", "personal"]
    shipped = {s: [0] * 14 for s in scopes}
    weekly = {s: [0] * 8 for s in scopes}
    base = notes_root(cfg)
    for ctx, c in contexts(cfg).items():
        if not c.get("tasks") or not base:
            continue
        for dirpath, dirnames, filenames in os.walk(os.path.join(base, c["tasks"])):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for fn in filenames:
                if not fn.endswith(".md"):
                    continue
                done = front_matter(os.path.join(dirpath, fn)).get("completed", "")[:10]
                if done in index:
                    shipped[ctx][index[done]] += 1
                if re.match(r"\d{4}-\d{2}-\d{2}$", done):
                    weeks = (today - dt.date.fromisoformat(done)).days // 7
                    if 0 <= weeks < 8:
                        weekly[ctx][7 - weeks] += 1
    return {"days": [d.isoformat() for d in days], "sessions": count, "shipped": shipped, "shipped_weekly": weekly,
            "prs": pr_snapshot(cfg)}


# ---------- search ----------

def strip_md(s):
    s = re.sub(r"\[\[([^\]|]+\|)?([^\]]+)\]\]", r"\2", s)
    s = re.sub(r"[*_`#>]+", "", s)
    return re.sub(r"\s+", " ", s).strip()


def search(cfg, words, scope="all", limit=6):
    """Keyword search over the notes each context lists under "search"."""
    base = notes_root(cfg)
    terms = [w.lower() for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9_.-]{2,}", words)][:8]
    keys = {k.lower() for k in TICKET.findall(words.upper())}
    if not terms or not base:
        return {"results": [], "terms": terms}
    places = [(name, rel) for name, ctx in contexts(cfg).items() if scope in ("all", name)
              for rel in ctx.get("search", [])]
    hits = []
    for sc, rel in places:
        for dirpath, dirnames, filenames in os.walk(os.path.join(base, rel)):
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in ("Archive", "Imports")]
            for fn in filenames:
                if not fn.endswith(".md") or fn in ("Index.md", "Log.md"):
                    continue
                path = os.path.join(dirpath, fn)
                try:
                    with open(path, encoding="utf-8", errors="replace") as fh:
                        text = fh.read(200000)
                except OSError:
                    continue
                low, title = text.lower(), fn[:-3]
                tl = title.lower()
                matched = [t for t in terms if t in low or t in tl]
                if not matched:
                    continue
                score = sum(min(10, low.count(t)) + (6 if t in tl else 0) for t in matched)
                score += 25 * sum(1 for k in keys if k in tl)
                score *= (len(matched) / len(terms)) ** 2
                fm = front_matter(path)
                parts = rel.split("/") + os.path.relpath(path, os.path.join(base, rel)).split(os.sep)
                kind = ("memory" if "Memory" in parts else "meeting" if "Meetings" in parts
                        else "ticket note" if fm.get("type") == "task" or "Tasks" in parts else "project")
                if kind == "memory":
                    kind = "candidate" if "Inbox" in parts else (fm.get("memory_kind") or "memory")
                best = max((line for line in text.splitlines() if line.strip() and not line.startswith("---")),
                           key=lambda line: sum(line.lower().count(t) for t in matched), default="")
                hits.append({"title": title, "path": path, "scope": sc, "kind": kind, "score": round(score, 2),
                             "unreviewed": kind == "candidate", "date": fm.get("updated") or fm.get("created") or "",
                             "snippet": strip_md(best)[:240]})
    hits.sort(key=lambda h: -h["score"])
    return {"results": hits[:limit], "terms": terms}


# ---------- frames, for readers that see only a terminal's text ----------

FRAME = re.compile(r"^\[\[brig:kitchen id=(?P<id>[\w-]+) n=(?P<n>\d+) (?P<kind>begin|end)(?: lines=(?P<lines>\d+) sha=(?P<sha>[0-9a-f]{12}))?\]\]$")


def frame_lines(obj, fid, seq, width=64):
    """The object as base64 lines between a begin and an end marker. Rejoining every line between
    them gives the base64 back even when a narrow terminal wraps them."""
    data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    b64 = base64.b64encode(data).decode("ascii")
    body = [b64[i:i + width] for i in range(0, len(b64), width)] or [""]
    sha = hashlib.sha256(data).hexdigest()[:12]
    return ([f"[[brig:kitchen id={fid} n={seq} begin]]"] + body
            + [f"[[brig:kitchen id={fid} n={seq} end lines={len(body)} sha={sha}]]"])


def read_frame(lines, fid):
    """(seq, object) of the newest complete frame for this id in a terminal's lines, or None."""
    lines = [line.strip() for line in lines]
    for i in range(len(lines) - 1, -1, -1):
        m = FRAME.match(lines[i])
        if not m or m["id"] != fid or m["kind"] != "end":
            continue
        for j in range(i - 1, -1, -1):
            b = FRAME.match(lines[j])
            if b and b["id"] == fid and b["n"] == m["n"] and b["kind"] == "begin":
                data = base64.b64decode("".join(lines[j + 1:i]))
                if hashlib.sha256(data).hexdigest()[:12] == m["sha"]:
                    return int(m["n"]), json.loads(data.decode("utf-8"))
                break
    return None


def serve_frames(cfg, part, fid, every=None, count=None, out=None, stdin=None):
    """Print a frame now, then every `every` seconds or as soon as a line (Enter) arrives on stdin."""
    out, stdin, seq = out or sys.stdout, stdin or sys.stdin, 0
    pick = {"all": kitchen, "health": health, "memory": memory, "stats": stats}[part]
    while True:
        seq += 1
        try:
            obj = pick(cfg)
        except Exception as e:  # a frame with the error beats a dead loop
            obj = {"version": CONTRACT, "errors": {part: f"{type(e).__name__}: {e}"}}
        out.write("\n".join(frame_lines(obj, fid, seq)) + "\n")
        out.flush()
        if not every or (count and seq >= count):
            return 0
        try:
            ready, _, _ = select.select([stdin], [], [], every)
        except (ValueError, OSError):
            ready = []
            time.sleep(every)
        if ready and not stdin.readline():  # stdin closed: keep the timer only
            stdin = open(os.devnull)
            time.sleep(every)


# ---------- all of it ----------

def kitchen(cfg, parts=("health", "memory", "stats"), now=None):
    """The combined output: version, time and each part, with an error per part instead of a crash."""
    now = now or time.time()
    out = {"version": CONTRACT, "brig": __version__,
           "at": dt.datetime.fromtimestamp(now).astimezone().isoformat(timespec="seconds"), "errors": {}}
    mem = None
    for part in ("memory", "health", "stats"):
        if part not in parts:
            continue
        try:
            if part == "memory":
                out["memory"] = mem = memory(cfg, now)
            elif part == "health":
                out["health"] = health(cfg, mem, now)
            else:
                out["stats"] = stats(cfg, now)
        except Exception as e:  # one broken part must not hide the others
            out[part] = None
            out["errors"][part] = f"{type(e).__name__}: {e}"
    return out
