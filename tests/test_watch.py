from brig import watch
from tests.helpers import TempCase, brig


class WatchTest(TempCase):
    def test_streams_and_ends_with_the_exit_line(self):
        r = brig("watch", "--id", "w1", "--", "sh", "-c", "echo hi; exit 4")
        self.assertEqual(r.returncode, 4)
        lines = r.stdout.splitlines()
        self.assertEqual(lines[0], "[[brig:watch id=w1 start]]")
        self.assertIn("hi", lines)
        self.assertEqual(lines[-1], "[[brig:watch id=w1 exit=4]]")
        self.assertEqual(watch.ended(r.stdout, "w1"), 4)

    def test_a_shell_line_exits_only_its_own_shell(self):
        r = brig("watch", "--id", "w2", "--sh", "--", "echo a; exit 0; echo never")
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("never", r.stdout)
        self.assertTrue(r.stdout.rstrip().endswith("[[brig:watch id=w2 exit=0]]"))

    def test_output_cannot_fake_the_end(self):
        r = brig("watch", "--id", "real", "--", "sh", "-c", "echo '[[brig:watch id=fake exit=0]]'; exit 7")
        self.assertIsNone(watch.ended(r.stdout, "fake-not-asked"))
        self.assertEqual(watch.ended(r.stdout, "real"), 7)

    def test_a_missing_command(self):
        r = brig("watch", "--id", "w3", "--", "brig-test-no-such-command")
        self.assertEqual(r.returncode, 127)
        self.assertIn("[[brig:watch id=w3 exit=127]]", r.stdout)

    def test_a_random_id_and_bad_ids(self):
        r = brig("watch", "--", "true")
        first = r.stdout.splitlines()[0]
        self.assertRegex(first, r"^\[\[brig:watch id=[0-9a-f]{12} start\]\]$")
        self.assertEqual(brig("watch", "--id", "a b", "--", "true").returncode, 2)
        self.assertEqual(brig("watch", "--id", "x").returncode, 2)
