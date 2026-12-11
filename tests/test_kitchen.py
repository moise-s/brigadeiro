import json
import os
import subprocess
import time
from unittest import mock

from brig import kitchen
from tests.helpers import TempCase, brig, load_schema, schema_errors

NOW = time.time()
OLD_DAY = time.strftime("%Y-%m-%d", time.localtime(NOW - 40 * 86400))
TODAY = time.strftime("%Y-%m-%d", time.localtime(NOW))
BUILT_IN = ["memfile", "inbox", "overdue", "guardrails", "uncommitted", "disk", "identity"]
STATS_KEYS = ["days", "sessions", "shipped", "shipped_weekly"]
EXTRAS = """from brig.kitchen import check


def extra_checks(cfg, now):
    return [check("lamp", "Desk lamp", 3, 5, "warn", "dim", "Made up for the tests.")]


def extra_stats(cfg):
    return {"cups": 2}
"""


def note(kind="memory", status="active", review="", extra=""):
    return (f"---\ntype: {kind}\nstatus: {status}\nmemory_kind: pitfall\ncreated: 2026-01-01\n"
            f"review_after: {review}\n{extra}---\n\nThe import reads batches; the work queue stays short.\n")


class KitchenTest(TempCase):
    def setUp(self):
        super().setUp()
        self.write("notes/W/Memory/batches.md", note(review=OLD_DAY))
        self.write("notes/W/Memory/Inbox/queue idea.md", note(status="inbox"))
        self.write("notes/P/Memory/garden.md", note())
        self.write("notes/W/Tasks/T-1 import.md", f"---\ntype: task\ncompleted: {TODAY}\n---\nT-1 shipped\n")
        self.write("notes/W/Meetings/Weekly.md", "# Weekly\nwe talked about the work queue\n")
        self.write("mem.md", "".join(f"- line {i}\n" for i in range(20)))
        rules = "# Guardrails (all work)\n\nAlways on.\n\n- Ask before a push.\n- No deploys.\n\n# Other\n\ntext\n"
        self.write("CLAUDE.md", "@notes.md\n\n" + rules)
        self.write("AGENTS.md", rules)
        os.makedirs(self.path("code/personal/app"))
        subprocess.run(["git", "init", "-q", self.path("code/personal/app")], check=True)
        self.write("code/personal/app/new.txt", "x")
        self.cfg = {
            "notes": self.path("notes"),
            "contexts": {
                "work": {"roots": [self.path("code/work")], "memory": "W/Memory", "tasks": "W/Tasks",
                         "search": ["W/Memory", "W/Meetings"]},
                "personal": {"roots": [self.path("code/personal")], "memory": "P/Memory",
                             "search": ["P/Memory"]},
            },
            "memory_file": self.path("mem.md"),
            "guardrails": [self.path("CLAUDE.md"), self.path("AGENTS.md")],
            "kitchen_extras": self.path("no-extras.py"),  # never the real ~/.config/brigadeiro/kitchen_extras.py
            "cache": self.path("cache"),
            "claude_projects": self.path("none"),
            "codex_sessions": self.path("none"),
        }

    def test_memory(self):
        m = kitchen.memory(self.cfg, NOW)
        self.assertEqual(m["accepted"], {"work": 1, "personal": 1})
        self.assertEqual(m["waiting"], {"work": 1, "personal": 0})
        self.assertEqual(m["overdue_count"], {"work": 1, "personal": 0})
        self.assertEqual(m["memory_file"]["lines"], 20)

    def test_health(self):
        h = kitchen.health(self.cfg, now=NOW)
        by = {c["id"]: c for c in h["checks"]}
        self.assertEqual(list(by), BUILT_IN)
        self.assertEqual(by["guardrails"]["value"], "2 rules, same in 2 files")
        self.assertEqual(by["uncommitted"]["value"], "app 1")
        self.assertEqual(by["identity"]["value"], "not set up")
        self.assertEqual(by["memfile"]["status"], "warn")
        self.assertEqual(h["score"], sum(c["points"] for c in h["checks"]))

    def test_guardrails_that_differ_or_are_missing(self):
        self.write("AGENTS.md", "# Guardrails (all work)\n\n- Ask before a push.\n")
        c = kitchen.guardrails_check(self.cfg)
        self.assertEqual((c["status"], c["points"]), ("warn", 5))
        self.assertEqual(c["value"], "CLAUDE.md 2, AGENTS.md 1 rules, worded differently")
        self.write("AGENTS.md", "# Notes\n\n- Ask before a push.\n")
        c = kitchen.guardrails_check(self.cfg)
        self.assertEqual((c["status"], c["points"], c["value"]), ("bad", 0, "missing in AGENTS.md"))

    def test_a_repo_git_cannot_read_is_not_clean(self):
        with mock.patch.object(kitchen, "git", return_value=(None, "")):
            c = kitchen.uncommitted_check(self.cfg)
        self.assertEqual(c["status"], "warn")
        self.assertIn("couldn't read app", c["value"])

    def test_stats(self):
        s = kitchen.stats(self.cfg, NOW)
        self.assertEqual(len(s["days"]), 14)
        self.assertEqual(s["shipped"]["work"][-1], 1)
        self.assertEqual(sum(s["sessions"]["claude"]), 0)
        self.assertEqual(list(s), STATS_KEYS)

    def test_search_keeps_every_word(self):
        r = kitchen.search(self.cfg, "work queue", "work")
        self.assertEqual(r["terms"], ["work", "queue"])
        self.assertEqual({h["title"] for h in r["results"]}, {"batches", "Weekly", "queue idea"})
        self.assertTrue(next(h for h in r["results"] if h["title"] == "queue idea")["unreviewed"])
        self.assertEqual(kitchen.search(self.cfg, "garden", "work")["results"], [])

    def test_the_combined_output_and_its_schema(self):
        out = kitchen.kitchen(self.cfg, now=NOW)
        self.assertEqual(out["errors"], {})
        self.assertEqual(schema_errors(out, load_schema("kitchen.schema.json")), [])

    def test_one_failing_part_keeps_the_others(self):
        with mock.patch.object(kitchen, "stats", side_effect=OSError("disk gone")):
            out = kitchen.kitchen(self.cfg, now=NOW)
        self.assertIsNone(out["stats"])
        self.assertEqual(out["errors"], {"stats": "OSError: disk gone"})
        self.assertIsNotNone(out["health"])
        self.assertEqual(schema_errors(out, load_schema("kitchen.schema.json")), [])

    def test_an_extras_file_adds_checks_first_and_stats(self):
        base = kitchen.health(self.cfg, now=NOW)
        self.cfg["kitchen_extras"] = self.write("extras.py", EXTRAS)
        h = kitchen.health(self.cfg, now=NOW)
        self.assertEqual([c["id"] for c in h["checks"]], ["lamp"] + BUILT_IN)
        self.assertEqual((h["score"], h["max"]), (base["score"] + 3, base["max"] + 5))
        self.assertEqual(kitchen.stats(self.cfg, NOW)["cups"], 2)
        out = kitchen.kitchen(self.cfg, now=NOW)
        self.assertEqual(out["errors"], {})
        self.assertEqual(schema_errors(out, load_schema("kitchen.schema.json")), [])
        r = brig("kitchen", "--compact", config=self.write("config.json", json.dumps(self.cfg)))
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual((out["health"]["checks"][0]["id"], out["stats"]["cups"]), ("lamp", 2))

    def test_a_broken_extras_file_is_an_error_not_a_crash(self):
        cases = [
            ("def extra_checks(cfg, now):\n    return [\n", None),  # a syntax error: both functions fail
            ("def extra_checks(cfg, now):\n    raise ValueError('no lamp')\n\n"
             "def extra_stats(cfg):\n    raise SystemExit(3)\n",
             {"extra_checks": "ValueError: no lamp", "extra_stats": "SystemExit: 3"}),
            ("def extra_checks(cfg, now):\n    return [{'id': 'lamp'}]\n\n"
             "def extra_stats(cfg):\n    return ['cups']\n",
             {"extra_checks": "TypeError: extra_checks must return a list of check() dicts",
              "extra_stats": "TypeError: extra_stats must return a dict"}),
        ]
        for i, (source, errors) in enumerate(cases):
            self.cfg["kitchen_extras"] = self.write(f"broken{i}.py", source)
            out = kitchen.kitchen(self.cfg, now=NOW)
            if errors:
                self.assertEqual(out["errors"], errors)
            else:
                self.assertEqual(sorted(out["errors"]), ["extra_checks", "extra_stats"])
                self.assertTrue(out["errors"]["extra_checks"].startswith("SyntaxError: "))
            self.assertEqual([c["id"] for c in out["health"]["checks"]], BUILT_IN)
            self.assertEqual(list(out["stats"]), STATS_KEYS)
            self.assertEqual(schema_errors(out, load_schema("kitchen.schema.json")), [])
        self.cfg["kitchen_extras"] = self.write("noisy.py", "print('hello from extras')\n\n"
                                                "def extra_checks(cfg, now):\n    raise ValueError('no lamp')\n")
        cfg = self.write("config.json", json.dumps(self.cfg))
        r = brig("kitchen", "health", "--compact", config=cfg)  # one part alone: the error goes to stderr
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([c["id"] for c in json.loads(r.stdout)["checks"]], BUILT_IN)
        self.assertIn("brig: kitchen_extras: extra_checks: ValueError: no lamp", r.stderr)
        self.assertIn("hello from extras", r.stderr)
        r = brig("kitchen", "--compact", config=cfg)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["errors"], {"extra_checks": "ValueError: no lamp"})

    def test_a_missing_extras_file_is_fine(self):
        out = kitchen.kitchen(self.cfg, now=NOW)  # the config names a file that doesn't exist
        self.assertEqual(out["errors"], {})
        self.assertEqual([c["id"] for c in out["health"]["checks"]], BUILT_IN)
        self.assertEqual(list(out["stats"]), STATS_KEYS)
        cfg = {k: v for k, v in self.cfg.items() if k != "kitchen_extras"}
        with mock.patch.dict(os.environ, {"HOME": self.tmp}):  # the default path, in a made-up home
            self.assertEqual([c["id"] for c in kitchen.health(cfg, now=NOW)["checks"]], BUILT_IN)
            self.write(".config/brigadeiro/kitchen_extras.py", EXTRAS)
            self.assertEqual(kitchen.health(cfg, now=NOW)["checks"][0]["id"], "lamp")

    def test_frames_survive_wrapping_and_pick_the_newest(self):
        obj = {"note": "ação ✓", "n": list(range(50))}
        lines = kitchen.frame_lines(obj, "k1", 1) + kitchen.frame_lines({"n": 2}, "k1", 2)
        self.assertEqual(kitchen.read_frame(lines, "k1"), (2, {"n": 2}))
        wrapped = [piece for line in kitchen.frame_lines(obj, "k1", 7) for piece in
                   ([line] if line.startswith("[[") else [line[:20], line[20:]])]
        self.assertEqual(kitchen.read_frame(["$ prompt"] + wrapped + ["$"], "k1"), (7, obj))
        self.assertIsNone(kitchen.read_frame(kitchen.frame_lines(obj, "k1", 1)[:-1], "k1"))
        self.assertIsNone(kitchen.read_frame(kitchen.frame_lines(obj, "other", 1), "k1"))
        bad = kitchen.frame_lines(obj, "k1", 3)
        bad[1] = bad[1][::-1]
        self.assertIsNone(kitchen.read_frame(bad, "k1"))

    def test_the_command_line(self):
        cfg = self.write("config.json", json.dumps(self.cfg))
        r = brig("kitchen", "memory", "--frame", "k9", "--every", "0.05", "--count", "2", config=cfg, stdin="\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        seq, obj = kitchen.read_frame(r.stdout.splitlines(), "k9")
        self.assertEqual((seq, obj["accepted"]["work"]), (2, 1))
        self.assertEqual(brig("kitchen", "--every", "5", config=cfg).returncode, 2)
        r = brig("kitchen", "memory", "--compact", config=cfg)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["accepted"]["work"], 1)
        r = brig("search", "work", "queue", "--scope", "personal", config=cfg)
        self.assertEqual(json.loads(r.stdout)["terms"], ["work", "queue"])
        self.assertEqual(brig("search", "x", "--scope", "elsewhere", config=cfg).returncode, 2)
