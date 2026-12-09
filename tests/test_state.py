import json
import os

from brig import BrigError
from brig import state as st
from tests.helpers import TempCase, brig, load_schema, schema_errors


class StateTest(TempCase):
    def setUp(self):
        super().setUp()
        self.plans = self.path("plans")

    def test_start_makes_the_folder(self):
        path = st.start(self.plans, "T-1", "ticket", "Faster import")
        s = st.read(path)
        self.assertEqual((s["ticket"], s["lane"], s["stage"]), ("T-1", "ticket", "order-in"))
        self.assertEqual(s["gates"], {"recipe": None, "pr": None, "posts": None})
        recipe = self.read("plans/T-1/recipe.md")
        self.assertTrue(recipe.startswith("# T-1: Faster import"))
        self.assertIn("- Lane: ticket\n", recipe)
        self.assertEqual(schema_errors(s, load_schema("state.schema.json")), [])

    def test_errands_keep_no_files(self):
        self.assertIsNone(st.start(self.plans, "E-1", "errand"))
        self.assertFalse(os.path.exists(self.plans))

    def test_start_refuses_twice_and_bad_names(self):
        st.start(self.plans, "T-1")
        with self.assertRaises(BrigError):
            st.start(self.plans, "T-1")
        for bad in ("../x", "", "a/b", ".hidden"):
            with self.assertRaises(BrigError):
                st.start(self.plans, bad)

    def test_gates_hold_the_stages(self):
        path = st.start(self.plans, "T-1")
        s = st.read(path)
        with self.assertRaises(BrigError):
            st.set_stage(s, "cook")
        st.approve(self.plans, "T-1", "recipe")
        s = st.read(path)
        st.set_stage(s, "taste")
        with self.assertRaises(BrigError):
            st.set_stage(s, "served")
        st.approve(self.plans, "T-1", "pr")
        s = st.read(path)
        st.set_stage(s, "served")
        with self.assertRaises(BrigError):
            st.approve(self.plans, "T-1", "merge")

    def test_an_investigation_serves_without_a_pr(self):
        path = st.start(self.plans, "I-1", "investigation")
        st.approve(self.plans, "I-1", "recipe")
        s = st.read(path)
        st.set_stage(s, "served")
        self.assertEqual(s["stage"], "served")

    def test_waiting_and_agents(self):
        path = st.start(self.plans, "T-1")
        s = st.read(path)
        st.set_waiting(s, "review of the recipe", "you")
        st.add_agent(s, "agent-1")
        st.add_agent(s, "agent-1")
        st.write(path, s)
        s = st.read(path)
        self.assertEqual(s["waiting"]["why"], "review of the recipe")
        self.assertEqual(s["agents"], ["agent-1"])
        self.assertEqual(schema_errors(s, load_schema("state.schema.json")), [])
        st.set_waiting(s, None)
        self.assertIsNone(s["waiting"])
        with self.assertRaises(BrigError):
            st.set_waiting(s, "x", "nobody")

    def test_writes_are_atomic(self):
        path = st.start(self.plans, "T-1")
        st.write(path, st.read(path))
        self.assertEqual([f for f in os.listdir(path) if f.startswith(".state-")], [])

    def test_the_command_line(self):
        r = brig("start", "T-9", "--plans", self.plans, "--title", "Nine")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = brig("state", "T-9", "--plans", self.plans, "--waiting", "CI on the branch", "--on", "ci")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["waiting"]["on"], "ci")
        r = brig("state", "T-9", "--plans", self.plans, "--stage", "cook")
        self.assertEqual(r.returncode, 2)
        self.assertIn("recipe gate", r.stderr)
        r = brig("approve", "T-9", "recipe", "--plans", self.plans)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("recipe approved", r.stdout)
        self.assertEqual(brig("state", "T-9", "--plans", self.plans, "--stage", "cook").returncode, 0)
        self.assertEqual(brig("start", "E-9", "--plans", self.plans, "--lane", "errand").stdout.strip(),
                         "an errand keeps no files")
