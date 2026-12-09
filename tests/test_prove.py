import os
import sys

from brig import BrigError, prove
from brig import state as st
from tests.helpers import TempCase, brig


class ProveTest(TempCase):
    def run_check(self, *argv, sh=False):
        return prove.prove(list(argv), sh=sh, target=self.tmp, echo=False)

    def tasting(self):
        return self.read("tasting.md")

    def test_arguments_run_exactly_as_given(self):
        code = self.run_check(sys.executable, "-c", "import sys; print(sys.argv[1:])", "a  b", "c'd")
        self.assertEqual(code, 0)
        self.assertIn("['a  b', \"c'd\"]", self.tasting())

    def test_multi_line_shell_and_exit_code(self):
        self.assertEqual(self.run_check("echo one\necho two\nexit 3", sh=True), 3)
        text = self.tasting()
        self.assertIn("- exit: 3", text)
        self.assertIn("one\ntwo\n", text)
        self.assertEqual(prove.verify(self.tmp), ([], 1))

    def test_odd_bytes_colours_and_progress(self):
        code = self.run_check(sys.executable, "-c",
                              "import sys; sys.stdout.buffer.write(b'\\xff\\xfeok \\x1b[31mred\\x1b[0m\\x00\\n10%\\r99%\\r100%\\n')")
        self.assertEqual(code, 0)
        text = self.tasting()
        output = text.split("```text\n", 1)[1]
        self.assertIn("ok red", output)
        self.assertIn("\n100%\n", output)
        self.assertNotIn("\x1b", text)
        self.assertNotIn("99%", output)
        self.assertEqual(prove.verify(self.tmp)[0], [])

    def test_backticks_in_command_and_output(self):
        self.run_check("printf '```\\n````\\n'", sh=True)
        self.assertEqual(prove.verify(self.tmp)[0], [])
        self.assertIn("`````text", self.tasting())

    def test_long_output_keeps_the_tail(self):
        self.run_check(sys.executable, "-c", "[print(i) for i in range(100)]")
        text = self.tasting()
        self.assertIn("[70 earlier lines not kept]", text)
        self.assertIn("\n99\n", text)
        self.assertNotIn("\n29\n", text)

    def test_missing_command_is_recorded(self):
        self.assertEqual(self.run_check("brig-test-no-such-command"), 127)
        self.assertIn("command not found", self.tasting())

    def test_only_a_file_named_tasting_md(self):
        with self.assertRaises(BrigError):
            prove.prove(["true"], target=self.path("notes.md"), echo=False)

    def three_checks(self):
        for word in ("one", "two", "three"):
            self.run_check("echo", word)
        return self.tasting()

    def blocks(self, text):
        return [m.group(0) for m in prove.BLOCK.finditer(text)]

    def test_an_edited_block_fails(self):
        text = self.three_checks()
        with open(self.path("tasting.md"), "w", encoding="utf-8") as fh:
            fh.write(text.replace("```text\ntwo\n", "```text\n2\n"))
        problems = prove.verify(self.tmp)[0]
        self.assertTrue(any("check 2" in p for p in problems), problems)

    def test_a_removed_block_fails_the_ones_after_it(self):
        text = self.three_checks()
        with open(self.path("tasting.md"), "w", encoding="utf-8") as fh:
            fh.write(text.replace(self.blocks(text)[1], ""))
        problems = prove.verify(self.tmp)[0]
        self.assertTrue(any("check 3" in p for p in problems), problems)

    def test_swapped_blocks_fail(self):
        text = self.three_checks()
        b = self.blocks(text)
        swapped = text.replace(b[0], "\0").replace(b[1], b[0]).replace("\0", b[1])
        with open(self.path("tasting.md"), "w", encoding="utf-8") as fh:
            fh.write(swapped)
        self.assertTrue(prove.verify(self.tmp)[0])

    def test_text_added_by_hand_fails(self):
        self.three_checks()
        with open(self.path("tasting.md"), "a", encoding="utf-8") as fh:
            fh.write("All checks pass.\n")
        self.assertIn("text not written by brig prove at the end", prove.verify(self.tmp)[0])

    def test_state_json_catches_a_removed_last_block(self):
        st.write(self.tmp, st.new("T-1", "ticket"))
        text = self.three_checks()
        self.assertEqual(st.read(self.tmp)["tasting"]["blocks"], 3)
        with open(self.path("tasting.md"), "w", encoding="utf-8") as fh:
            fh.write(text.replace(self.blocks(text)[2], ""))
        problems = prove.verify(self.tmp)[0]
        self.assertTrue(any("state.json records 3 checks" in p for p in problems), problems)

    def test_the_command_line_shows_output_live_and_exits_with_the_code(self):
        r = brig("prove", "--file", self.tmp, "--", sys.executable, "-c", "print('live'); raise SystemExit(4)")
        self.assertEqual(r.returncode, 4)
        self.assertIn("live", r.stdout)
        r = brig("verify", self.tmp)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1 checks, no problems", r.stdout)

    def test_usage_errors(self):
        self.assertEqual(brig("prove", "--file", self.tmp).returncode, 2)
        self.assertEqual(brig("prove", "--sh", "--file", self.tmp, "--", "a", "b").returncode, 2)
        self.assertFalse(os.path.exists(self.path("tasting.md")))
