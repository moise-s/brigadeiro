import json
import os

from brig import __version__
from tests.helpers import REPO, TempCase, brig


class CliTest(TempCase):
    def test_version_and_help(self):
        self.assertIn(__version__, brig("--version").stdout)
        r = brig("help")
        self.assertEqual(r.returncode, 0)
        for word in ("prove", "watch", "approve", "kitchen", "privacy"):
            self.assertIn(word, r.stdout)

    def test_where(self):
        os.makedirs(self.path("code/work/app"))
        cfg = self.write("config.json", json.dumps({"contexts": {"work": {
            "roots": [self.path("code/work")], "plans": self.path("code/work/plans")}}}))
        r = brig("where", "--json", cwd=self.path("code/work/app"), config=cfg)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["context"], "work")
        r = brig("where", cwd=self.tmp, config=cfg)
        self.assertEqual(r.returncode, 1)
        r = brig("start", "T-1", cwd=self.tmp, config=cfg)
        self.assertEqual(r.returncode, 2)
        self.assertIn("none of the config's contexts", r.stderr)

    def test_a_broken_config_is_one_clear_line(self):
        cfg = self.write("config.json", "{not json")
        r = brig("where", config=cfg)
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stderr.startswith("brig: can't read"))

    def test_privacy(self):
        words = self.write("words.txt", "# private\nsecretword\nre:\\bQQ-\\d+\\b\n")
        self.write("clean/readme.md", "nothing to see\n")
        self.assertEqual(brig("privacy", self.path("clean"), "--words", words).returncode, 0)
        self.write("dirty/notes.md", "a SecretWord here\nticket QQ-12\n")
        r = brig("privacy", self.path("dirty"), "--words", words)
        self.assertEqual(r.returncode, 1)
        self.assertIn("notes.md:1: private word 'SecretWord'", r.stdout)
        self.assertIn("notes.md:2: private word 'QQ-12'", r.stdout)
        self.assertEqual(brig("privacy", self.path("clean"), "--words", self.path("none.txt")).returncode, 2)

    def test_the_repo_has_no_config_of_its_own(self):
        self.assertFalse(os.path.exists(os.path.join(REPO, "config.json")))
