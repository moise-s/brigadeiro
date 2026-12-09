"""A ticket's folder in a plans repo, and its state.json: lane, stage, gates, agents, waiting.

state.json (contract version 1):
  {"version": 1, "ticket": "", "title": "", "lane": "ticket|investigation|errand",
   "stage": "order-in|recipe|cook|taste|pass|served",
   "gates": {"recipe": null, "pr": null, "posts": null},   # null, or when the person approved
   "agents": [], "waiting": null | {"on": "", "why": "", "since": ""},
   "tasting": null | {"blocks": 0, "head": ""}, "updated": ""}
Gates are set only by `brig approve`, which an agent runs only on the person's go in chat.
"""
import datetime
import json
import os
import pkgutil
import re
import tempfile

from . import CONTRACT, BrigError

LANES = ("ticket", "investigation", "errand")
STAGES = ("order-in", "recipe", "cook", "taste", "pass", "served")
GATES = ("recipe", "pr", "posts")
WAITING_ON = ("you", "ci", "review", "someone", "other")
TICKET = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
STATE = "state.json"


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def template(name):
    return pkgutil.get_data("brig", f"templates/{name}").decode("utf-8")


def folder(plans, ticket):
    if not TICKET.match(ticket or ""):
        raise BrigError(f"{ticket!r} isn't a ticket key or a folder-safe name")
    return os.path.join(plans, ticket)


def read(path):
    """The state in a ticket folder, or None when it has none."""
    try:
        with open(os.path.join(path, STATE), encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return None
    except ValueError as e:
        raise BrigError(f"{os.path.join(path, STATE)} isn't valid JSON: {e}")


def write(path, state):
    """Save atomically: a reader never sees half a file."""
    state["updated"] = now()
    os.makedirs(path, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path, prefix=".state-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, os.path.join(path, STATE))
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return state


def new(ticket, lane, title=""):
    return {"version": CONTRACT, "ticket": ticket, "title": title, "lane": lane, "stage": "order-in",
            "gates": {g: None for g in GATES}, "agents": [], "waiting": None, "tasting": None, "updated": now()}


def start(plans, ticket, lane="ticket", title=""):
    """Make the ticket folder with state.json and a recipe to fill in. Errands keep no files: returns None."""
    if lane not in LANES:
        raise BrigError(f"the lane is one of {', '.join(LANES)}")
    if lane == "errand":
        return None
    path = folder(plans, ticket)
    if read(path) is not None:
        raise BrigError(f"{ticket} is already started: {path}")
    write(path, new(ticket, lane, title))
    recipe = os.path.join(path, "recipe.md")
    if not os.path.exists(recipe):
        text = template("recipe.md").replace("<TICKET>", ticket).replace("- Lane: ticket | investigation",
                                                                         f"- Lane: {lane}")
        if title:
            text = text.replace("<title>", title, 1)
        with open(recipe, "w", encoding="utf-8") as fh:
            fh.write(text)
    return path


def load(plans, ticket):
    path = folder(plans, ticket)
    state = read(path)
    if state is None:
        raise BrigError(f"{ticket} isn't started in {plans}: run brig start {ticket}")
    return path, state


def set_stage(state, stage):
    if stage not in STAGES:
        raise BrigError(f"the stage is one of {', '.join(STAGES)}")
    gates = state.get("gates") or {}
    if STAGES.index(stage) >= STAGES.index("cook") and not gates.get("recipe"):
        raise BrigError("cooking waits for the recipe gate: the person runs brig approve <ticket> recipe")
    if stage == "served" and state.get("lane") == "ticket" and not gates.get("pr"):
        raise BrigError("serving waits for the PR gate: the person runs brig approve <ticket> pr")
    state["stage"] = stage


def set_waiting(state, why, on="you"):
    if why and on not in WAITING_ON:
        raise BrigError(f"waiting on is one of {', '.join(WAITING_ON)}")
    state["waiting"] = {"on": on, "why": why, "since": now()} if why else None


def add_agent(state, agent):
    agents = state.setdefault("agents", [])
    if agent and agent not in agents:
        agents.append(agent)


def approve(plans, ticket, gate):
    """Record the person's approval of a gate. An agent runs this only on the person's go in chat."""
    if gate not in GATES:
        raise BrigError(f"the gate is one of {', '.join(GATES)}")
    path, state = load(plans, ticket)
    state.setdefault("gates", {g: None for g in GATES})[gate] = now()
    return write(path, state)
