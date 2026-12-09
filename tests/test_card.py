import os

from brig import card
from brig import state as st
from tests.helpers import TempCase, brig

GOOD = """---
ticket: T-1
title: The import runs in a minute
status: released
released: 2026-01-03
repos:
  - app#12
  - lib#3
related: [T-2]
updated: 2026-01-04
---
# T-1: The import runs in a minute

## TL;DR
- The nightly import takes 1 minute instead of 9.
- A load test guards it.

## In
The ticket and its two criteria.

## Out
| Repo | PR | What shipped |
|---|---|---|
| app | [#12](https://example.invalid/app/pull/12) | batch reads |

## How it works
Reads come in batches of 500.

```text
## not a heading: inside a fence
```

## What changed
| | Before | After |
|---|---|---|
| time | 9 min | 1 min |

## Verified by
<!-- a note the author kept on purpose -->
tasting.md, checks 1 to 3.

## Risks, limits, follow-ups
None known.

## Where to look
app/import.py
"""


class CardTest(TempCase):
    def test_a_good_card(self):
        self.assertEqual(card.check_card(GOOD), [])

    def test_windows_line_ends_and_a_byte_order_mark(self):
        self.assertEqual(card.check_card("﻿" + GOOD.replace("\n", "\r\n")), [])

    def test_front_matter(self):
        self.assertEqual(card.check_card(GOOD.replace("---\nticket", "ticket", 1))[0][:7], "missing")
        errs = card.check_card(GOOD.replace("  - app#12\n  - lib#3\n", ""))
        self.assertIn("front matter: repos is missing or empty", errs)
        self.assertEqual(card.check_card(GOOD.replace("repos:\n  - app#12\n  - lib#3", "repos: [app#12]")), [])
        self.assertTrue(any("status" in e for e in card.check_card(GOOD.replace("released\n", "shipped\n", 1))))

    def test_the_last_section_is_checked_too(self):
        text = GOOD.split("## TL;DR")[0] + "## TL;DR\n" + "".join(f"- point {i}\n" for i in range(8))
        errs = card.check_card(text)
        self.assertIn("TL;DR has 8 bullets (1 to 5)", errs)

    def test_out_needs_a_pr(self):
        self.assertEqual(card.check_card(GOOD.replace("[#12](https://example.invalid/app/pull/12)", "app#12")), [])
        self.assertEqual(card.check_card(GOOD.replace("[#12](https://example.invalid/app/pull/12)",
                                                      "https://example.invalid/app/pull/12")), [])
        self.assertIn("Out: no PR (write repo#123 or a PR link)",
                      card.check_card(GOOD.replace("[#12](https://example.invalid/app/pull/12)", "the change")))

    def test_sections(self):
        self.assertIn("missing section: Where to look", card.check_card(GOOD.split("## Where to look")[0]))
        twice = GOOD + "\n## In\nagain\n"
        self.assertIn("section 'In' appears 2 times", card.check_card(twice))
        swapped = GOOD.replace("## In\n", "## TEMP\n").replace("## Out\n", "## In\n").replace("## TEMP\n", "## Out\n")
        self.assertTrue(any("out of order" in e for e in card.check_card(swapped)))

    def test_template_leftovers_but_not_every_comment(self):
        self.assertEqual(card.check_card(GOOD), [])  # GOOD keeps an ordinary comment
        self.assertTrue(card.check_card(GOOD.replace("None known.", "<!-- guide: open issues -->")))
        template = st.template("card.md").replace("<TICKET>", "T-1")
        self.assertTrue(any("template text" in e for e in card.check_card(template)))

    def test_listed_matches_whole_keys(self):
        self.assertTrue(card.listed("- 2026-01-04 T-1: import\n", "T-1"))
        self.assertFalse(card.listed("- 2026-01-04 T-10: other\n", "T-1"))
        self.assertFalse(card.listed("- 2026-01-04 XT-1: other\n", "T-1"))

    def test_the_store(self):
        plans = self.path("plans")
        for t in ("T-1", "T-2", "T-3", "T-4"):
            st.start(plans, t)
        for t in ("T-1", "T-2"):
            s = st.read(os.path.join(plans, t))
            s["stage"] = "served"
            st.write(os.path.join(plans, t), s)
        self.write("plans/T-1/card.md", GOOD)
        self.write("plans/T-3/card.md", GOOD.replace("T-1", "T-3"))
        self.write("plans/T-4/card.md", GOOD)  # says T-1
        self.write("plans/DELIVERIES.md", "- 2026-01-04 T-1: the import runs in a minute\n")
        report = card.check_store(plans)
        self.assertNotIn("T-1", report)
        self.assertEqual(report["T-2"], ["served, but there's no card.md"])
        self.assertEqual(report["T-3"], ["T-3 isn't listed in DELIVERIES.md"])
        self.assertIn("the card says ticket T-1, but its folder is T-4", report["T-4"])

    def test_the_command_line(self):
        good = self.write("card.md", GOOD)
        self.assertEqual(brig("check", "--file", good).returncode, 0)
        bad = self.write("bad.md", GOOD.replace("## Out", "## Output"))
        r = brig("check", "--file", bad)
        self.assertEqual(r.returncode, 1)
        self.assertIn("missing section: Out", r.stdout)
        self.assertEqual(brig("check", "--file").returncode, 2)

    def test_new_card_starts_from_the_template(self):
        plans = self.path("plans")
        st.start(plans, "T-5", title="Faster import")
        path = card.new_card(plans, "T-5")
        text = self.read("plans/T-5/card.md")
        self.assertIn("ticket: T-5", text)
        self.assertIn("title: Faster import", text)
        self.assertTrue(card.check_card(text))  # unfilled: still has guide comments
        self.assertTrue(os.path.exists(path))
