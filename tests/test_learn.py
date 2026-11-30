#!/usr/bin/env python3
"""learn.py (contradiction streak) and list.py, in a throwaway HOME. Run: python3 tests/test_learn.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_mama import Base, S  # noqa: E402

LEARNED = "## How you like things done"
WATCH = "## Watching (fewer than 3 observations)"


class Learn(Base):
    def path(self):
        return os.path.join(self.home, ".claude", "mama", "patterns.md")

    def learn(self, kind, text="short replies", *rest):
        return self.run_s("learn.py", kind, text, *rest)

    def section(self, text="short replies"):
        with open(self.path(), encoding="utf-8") as f:
            lines = f.read().split("\n")
        i = next((i for i, l in enumerate(lines) if l.startswith(f"- {text} — ")), None)
        if i is None:
            return None, None
        return next(l for l in reversed(lines[:i]) if l.startswith("## ")), lines[i]

    def test_new_file_from_template(self):
        self.learn("seen")
        text = open(self.path(), encoding="utf-8").read()
        self.assertTrue(text.startswith("# How you work"), text)
        for h in ("## Choices you make", LEARNED, "## Corrections you've made", "## Goals and estimates", WATCH):
            self.assertIn(h, text)
        self.assertNotIn("<!--", text)
        self.assertNotIn("<e.g.", text)
        self.assertEqual(self.section()[0], WATCH)

    def test_one_contra_keeps_learned(self):
        for _ in range(5):
            self.learn("seen")
        self.assertEqual(self.section()[0], LEARNED)
        self.learn("contra")
        sec, line = self.section()
        self.assertEqual(sec, LEARNED)
        self.assertIn(" — 5 of 6 — contradicted last time — last ", line)

    def test_two_contras_in_a_row_demote(self):
        for _ in range(6):
            self.learn("seen")
        self.learn("contra")
        self.learn("contra")
        sec, line = self.section()
        self.assertEqual(sec, WATCH)
        self.assertIn(" — 6 of 8 — last ", line)
        self.assertNotIn("contradicted", line)

    def test_seen_resets_streak(self):
        for _ in range(8):
            self.learn("seen")
        for _ in range(3):
            self.learn("contra")
            self.learn("seen")
        sec, line = self.section()
        self.assertEqual(sec, LEARNED)
        self.assertIn(" — 11 of 14 — last ", line)
        self.assertNotIn("contradicted", line)

    def test_old_line_without_marker_parses(self):
        with open(self.path(), "w", encoding="utf-8") as f:
            f.write(f"# How you work\n\n{LEARNED}\n\n- short replies — 5/5 — last 2026-01-01\n\n{WATCH}\n")
        self.learn("contra")
        self.assertEqual(self.section()[0], LEARNED)
        self.learn("contra")
        sec, line = self.section()
        self.assertEqual(sec, WATCH)
        self.assertIn(" — 5 of 7 — last ", line)  # old 5/5 = 5 seen of 5

    def test_watching_drops_and_promotes(self):
        self.learn("seen")
        self.learn("contra")
        self.assertEqual(self.section(), (None, None))
        for _ in range(3):
            self.learn("seen", "tabs")
        self.assertEqual(self.section("tabs")[0], LEARNED)

    def test_old_n_m_line_is_read_and_rewritten(self):
        with open(self.path(), "w", encoding="utf-8") as f:
            f.write(f"# How you work\n\n{WATCH}\n\n- short replies — 15/35 — last 2026-01-01\n")
        self.learn("seen")  # 15/35 = 25 seen of 35 -> 26 of 36
        sec, line = self.section()
        self.assertIn(" — 26 of 36 — last ", line)
        self.assertNotIn("/", line.split(" — last")[0])

    def test_three_seen_is_learned(self):
        for _ in range(3):
            self.learn("seen")
        sec, line = self.section()
        self.assertEqual(sec, LEARNED)
        self.assertIn(" — 3 of 3 — ", line)

    def test_low_rate_sits_in_watching_and_recovers(self):
        with open(self.path(), "w", encoding="utf-8") as f:
            f.write(f"# How you work\n\n{LEARNED}\n\n- short replies — 15/35 — last 2026-01-01\n\n{WATCH}\n")
        self.learn("seen")  # 26 of 36: 27/38 = 71% -> Watching
        self.assertEqual(self.section()[0], WATCH)
        for _ in range(3):
            self.learn("seen")  # 29 of 39: 30/41 = 73%
        self.assertEqual(self.section()[0], WATCH)
        for _ in range(3):
            self.learn("seen")  # 32 of 42: 33/44 = 75%
        sec, line = self.section()
        self.assertEqual(sec, LEARNED)
        self.assertIn(" — 32 of 42 — ", line)

    def test_mode_pr_base_are_refused(self):
        for kind in ("seen", "stated"):
            for t in ("mode: autonomous", "PR: auto", "base: main"):
                r = self.run_s("learn.py", kind, t, ok=False)
                self.assertIn("learn.py choice mode|pr|base", r)
        self.assertFalse(os.path.exists(self.path()))

    def test_stated_keeps_status(self):
        self.learn("stated")
        out = self.learn("contra")
        self.assertIn("NOTE", out)
        self.learn("contra")
        sec, line = self.section()
        self.assertEqual(sec, LEARNED)
        self.assertIn(" — stated — last ", line)


class LearnLean(Learn):
    def test_similar_pattern_refused_new_forces(self):
        self.learn("seen", "Picks the recommended options when asked")
        r = self.run_s("learn.py", "seen", "Picks the recommended option when asked to", ok=False)
        self.assertIn("SIMILAR, not added: - Picks the recommended options when asked", r)
        self.assertIn('learn.py seen "Picks the recommended options when asked"', r)
        self.learn("seen", "Picks the recommended option when asked to", "--new")
        self.assertIsNotNone(self.section("Picks the recommended option when asked to")[1])
        self.learn("seen", "Writes commit messages in English")  # unrelated: added
        self.assertTrue(os.path.exists(self.path() + ".bak"))

    def test_short_pattern_inside_a_longer_one_is_similar(self):
        self.learn("seen", "Picks 'ask me at the end' for PRs")
        r = self.run_s("learn.py", "seen", "Ask at the end for PR", ok=False)
        self.assertIn("SIMILAR, not added: - Picks 'ask me at the end' for PRs", r)
        self.learn("seen", "PR description at the end")  # shares two words, lacks 'ask': a different pattern
        self.assertIsNotNone(self.section("PR description at the end")[1])

    def test_choices_are_tallied_most_picked_first(self):
        for v in ("ask-at-end", "auto", "auto", "AUTO"):
            self.learn("choice", "pr", v)
        text = open(self.path(), encoding="utf-8").read()
        line = [l for l in text.split("\n") if l.startswith("- pr: ")]
        self.assertEqual(len(line), 1, text)
        self.assertRegex(line[0], r"^- pr: auto ×3 · ask-at-end ×1 — last \d{4}-\d\d-\d\d$")
        self.assertLess(text.index("## Choices you make"), text.index("- pr: "))
        self.assertLess(text.index("- pr: "), text.index("## How you like things done"))
        self.learn("choice", "base", "the PR branch itself")
        self.assertIn("- base: the pr branch itself ×1 — last ", open(self.path(), encoding="utf-8").read())
        self.assertIn("REFUSED", self.run_s("learn.py", "choice", "pr", "sometimes", ok=False))
        self.assertIn("usage", self.run_s("learn.py", "choice", "colour", "blue", ok=False))

    def test_repo_preference_goes_to_the_store(self):
        os.makedirs(self.store, exist_ok=True)
        self.learn("stated", "Commit straight to main, no extra branches", "--repo", self.store)
        repo_p = os.path.join(self.store, "patterns.md")
        text = open(repo_p, encoding="utf-8").read()
        self.assertTrue(text.startswith("# How you work in this repo"), text)
        self.assertIn("- Commit straight to main, no extra branches — stated — last ", text)
        self.assertFalse(os.path.exists(self.path()))  # the user's own file untouched
        self.learn("choice", "pr", "none", "--repo", self.store)
        self.assertIn("- pr: none ×1", open(repo_p, encoding="utf-8").read())

    def test_replace_drops_the_old_line_and_states_the_new(self):
        self.learn("stated", "One PR per card")
        self.learn("seen", "Short replies")
        out = self.run_s("learn.py", "replace", "PR per card", "One PR for all the goal's issues")
        self.assertIn("removed: - One PR per card — stated — last ", out)
        text = open(self.path(), encoding="utf-8").read()
        self.assertNotIn("One PR per card", text)
        sec, line = self.section("One PR for all the goal's issues")
        self.assertEqual(sec, LEARNED)
        self.assertIn(" — stated — last ", line)
        self.assertIsNotNone(self.section("Short replies")[1])  # others untouched

    def test_replace_as_seen_and_from_watching(self):
        self.learn("seen", "Tabs for indentation")
        self.run_s("learn.py", "replace", "Tabs for indentation", "Spaces for indentation", "seen")
        self.assertEqual(self.section("Tabs for indentation"), (None, None))
        sec, line = self.section("Spaces for indentation")
        self.assertEqual(sec, WATCH)
        self.assertIn(" — 1 of 1 — ", line)

    def test_replace_refuses_no_match_or_several(self):
        self.learn("stated", "One PR per card")
        self.learn("stated", "One commit per card", "--new")
        before = open(self.path(), encoding="utf-8").read()
        r = self.run_s("learn.py", "replace", "per card", "x y z", ok=False)
        self.assertIn("REFUSED: 'per card' matches 2 lines", r)
        r = self.run_s("learn.py", "replace", "nothing like it", "x y z", ok=False)
        self.assertIn("REFUSED: no pattern line matches 'nothing like it'", r)
        self.assertIn("usage", self.run_s("learn.py", "replace", "One PR per card", ok=False))
        self.assertIn("learn.py choice", self.run_s("learn.py", "replace", "One PR per card", "pr: auto", ok=False))
        self.assertEqual(open(self.path(), encoding="utf-8").read(), before)

    def test_usage_shows_choice_and_replace(self):
        r = self.run_s("learn.py", "pick", "x", ok=False)
        self.assertIn('learn.py choice <mode|pr|base> "<value>"', r)
        self.assertIn("learn.py replace", r)
        self.assertIn('e.g. learn.py choice pr "auto"', self.run_s("learn.py", "choice", "auto", ok=False))
        self.learn("choice", "pr=auto")  # key=value is read as two arguments
        self.assertIn("- pr: auto ×1", open(self.path(), encoding="utf-8").read())

    def test_goals_keep_the_last_12(self):
        for n in range(15):
            self.learn("goal", f"goal {n} (fix, 1 steps): est {n + 1}m critical path / S, actual 1m / ~1k")
        with open(self.path(), encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("- goal 2 ", text)
        self.assertIn("- goal 3 ", text)
        self.assertIn("- goal 14 ", text)


class List(Base):
    def test_lists_open_first(self):
        self.new_goal("old-one")
        self.new_goal("live-one")
        plan = os.path.join(self.store, "old-one", "plan.md")
        with open(plan, encoding="utf-8") as f:
            text = f.read().replace("status: planning", "status: done")
        with open(plan, "w", encoding="utf-8") as f:
            f.write(text)
        os.makedirs(os.path.join(self.store, "stray"))
        out = self.run_s("list.py", self.store).strip().split("\n")
        self.assertEqual(len(out), 3, out)
        self.assertTrue(out[-1].startswith("old-one ") and " done " in out[-1], out)
        live = next(l for l in out if l.startswith("live-one "))
        self.assertIn("planning", live)
        self.assertIn("0/0 (0%)", live)
        self.assertTrue(any(l.startswith("stray ") and "no plan.md" in l for l in out[:2]), out)

    def test_usage_and_empty(self):
        self.run_s("list.py", ok=False)
        os.makedirs(self.store)
        self.assertEqual(self.run_s("list.py", self.store).strip(), "no goals")


if __name__ == "__main__":
    unittest.main()
