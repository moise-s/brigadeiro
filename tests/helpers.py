"""Shared test helpers: temp folders, running bin/brig, and a small JSON Schema checker.

Everything here is made up: no real tickets, people, repos or paths.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRIG = [sys.executable, "-I", os.path.join(REPO, "bin", "brig")]


class TempCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="brig-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def path(self, *parts):
        return os.path.join(self.tmp, *parts)

    def write(self, rel, text):
        p = self.path(rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
        return p

    def read(self, rel):
        with open(self.path(rel), encoding="utf-8") as fh:
            return fh.read()


def brig(*args, cwd=None, config=None, stdin=None):
    env = dict(os.environ)
    env.pop("BRIG_CONFIG", None)
    if config:
        env["BRIG_CONFIG"] = config
    return subprocess.run(BRIG + list(args), cwd=cwd, env=env, input=stdin, capture_output=True, text=True,
                          timeout=60)


def load_schema(name):
    with open(os.path.join(REPO, "schemas", name), encoding="utf-8") as fh:
        return json.load(fh)


TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "object": dict, "array": list,
         "null": type(None)}


def schema_errors(value, schema, root=None, where="$"):
    """The subset of JSON Schema the two schemas use: type, enum, required, properties,
    additionalProperties, items, oneOf and local $ref."""
    root = root or schema
    if "$ref" in schema:
        node = root
        for part in schema["$ref"].lstrip("#/").split("/"):
            node = node[part]
        return schema_errors(value, node, root, where)
    errs = []
    if "type" in schema:
        kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        ok = any(isinstance(value, TYPES[k]) and not (k in ("integer", "number") and isinstance(value, bool))
                 for k in kinds)
        if not ok:
            return [f"{where}: {type(value).__name__} is not {kinds}"]
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{where}: {value!r} not in {schema['enum']}")
    if "oneOf" in schema:
        good = [s for s in schema["oneOf"] if not schema_errors(value, s, root, where)]
        if len(good) != 1:
            errs.append(f"{where}: matches {len(good)} of oneOf")
    if isinstance(value, dict):
        errs += [f"{where}: missing {k}" for k in schema.get("required", []) if k not in value]
        props = schema.get("properties", {})
        for k, v in value.items():
            if k in props:
                errs += schema_errors(v, props[k], root, f"{where}.{k}")
            elif schema.get("additionalProperties") is False:
                errs.append(f"{where}: unexpected {k}")
            elif isinstance(schema.get("additionalProperties"), dict):
                errs += schema_errors(v, schema["additionalProperties"], root, f"{where}.{k}")
    if isinstance(value, list) and "items" in schema:
        for i, v in enumerate(value):
            errs += schema_errors(v, schema["items"], root, f"{where}[{i}]")
    return errs
