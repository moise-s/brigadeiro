"""The person's settings: ~/.config/brigadeiro/config.json, or the file $BRIG_CONFIG names.

The repo holds none of them. See config.example.json for every key.
"""
import json
import os

from . import BrigError

HOME = os.path.expanduser("~")


def default_path():
    return os.environ.get("BRIG_CONFIG") or os.path.join(HOME, ".config", "brigadeiro", "config.json")


def expand(path):
    return os.path.normpath(os.path.expanduser(path)) if isinstance(path, str) and path else path


def load(path=None):
    path = path or default_path()
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            cfg = json.load(fh)
    except (OSError, ValueError) as e:
        raise BrigError(f"can't read {path}: {e}")
    if not isinstance(cfg, dict):
        raise BrigError(f"{path} must hold a JSON object")
    return cfg


def contexts(cfg):
    return cfg.get("contexts") or {}


def context_of(cfg, path):
    """The name of the context (work, personal, ...) whose roots hold path, or None."""
    real = os.path.realpath(expand(path))
    for name, ctx in contexts(cfg).items():
        for root in ctx.get("roots", []):
            r = os.path.realpath(expand(root))
            if real == r or real.startswith(r + os.sep):
                return name
    return None


def plans_for(cfg, cwd, override=None):
    """The plans repo for work started in cwd: --plans, else the plans repo of cwd's context."""
    if override:
        return os.path.abspath(expand(override))
    name = context_of(cfg, cwd)
    if not name:
        raise BrigError(f"{cwd} is in none of the config's contexts: pass --plans, or start from a repo folder")
    plans = contexts(cfg)[name].get("plans")
    if not plans:
        raise BrigError(f"the {name} context has no plans repo in the config")
    return expand(plans)
