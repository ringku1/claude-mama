#!/usr/bin/env python3
"""estimate.py p80 budget: shown with 5+ samples, sizes the suggestion. Run: python3 tests/test_budget.py"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import S, Base  # noqa: E402

sys.path.insert(0, S)
import estimate  # noqa: E402


class Budget(Base):
    def history(self, per_step_k):
        os.makedirs(self.store, exist_ok=True)
        with open(os.path.join(self.store, "lessons.md"), "w", encoding="utf-8") as f:
            for i, k in enumerate(per_step_k):
                f.write(f"- 2026-01-0{i % 9 + 1} g{i} fix | steps 1 | time est 10m critical path / actual 5m"
                        f" | tokens est M / ~{k}k | x\n")

    def line(self, steps):
        with mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home}):
            return estimate.tokens_line(steps, os.path.join(self.store, "g", "plan.md"))

    def line_spent(self, steps, spent):
        with mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home}):
            return estimate.tokens_line(steps, os.path.join(self.store, "g", "plan.md"), spent=spent)

    def test_p80_shown_with_five_samples(self):
        self.history([100, 100, 100, 100, 500])  # median 100k, nearest-rank p80 = 4th = 100k
        self.assertIn("p80 ~", self.line(2))
        self.history([100, 100, 200, 300, 900])  # p80 = 4th of 5 = 300k
        out = self.line(2)
        self.assertTrue(out.startswith("tokens likely ~400k (2 steps × ~200k per step, last 5 goals"), out)
        self.assertIn(", p80 ~600k)", out)
        self.assertTrue(out.endswith(" — to cover it: budget=M"), out)  # no size yet: the size to type
        self.assertEqual(len(out.splitlines()), 1)

    def test_suggestion_is_typeable(self):
        self.history([1000, 1000, 2000, 3300, 9000])  # p80 = 3.3M per step
        out = self.line(1)
        self.assertIn("p80 ~3.3M)", out)
        self.assertTrue(out.endswith("budget='L 3.3M'"), out)
        with mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home}):
            out = estimate.tokens_line(1, os.path.join(self.store, "g", "plan.md"), "M")
        self.assertIn("over the budget size M: size it to cover this (budget='L 3.3M')", out)

    def test_spent_counts(self):
        self.history([200, 200, 200])
        out = self.line_spent(2, 700_000)
        self.assertIn("tokens likely ~1.1M (~700k spent + 2 steps left × ~200k per step, last 3 goals)", out)
        self.assertTrue(out.endswith("budget='L 1.1M'"), out)
        text = ("budget: ~700k / M\n\n## Steps\n\n| id | deps | est | status |\n| -- | -- | -- | -- |\n"
                "| S1 | — | 5m | done |\n| S2 | — | 5m | todo |\n| S3 | — | 5m | running |\n| S4 | — | 5m | obsolete |\n")
        plan = os.path.join(self.store, "g", "plan.md")
        with mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home}):
            self.assertEqual(estimate.spent_of(text), 700_000)
            self.assertEqual(estimate.tokens_likely(text, plan), (1_100_000, 200_000, 3))  # 2 steps left
            self.assertEqual(estimate.budget_tokens(text, plan), 1_100_000)
            self.assertIn("~700k spent + 2 steps left", estimate.summary(text, plan))

    def test_p80_absent_with_four(self):
        self.history([100, 100, 200, 300])
        out = self.line(2)
        self.assertIn("tokens likely ~300k (2 steps × ~150k per step, last 4 goals)", out)
        self.assertNotIn("p80", out)

    def test_size_suggestion_uses_p80(self):
        self.history([100, 100, 200, 300, 900])
        plan = os.path.join(self.store, "g", "plan.md")
        text = "| S1 | a | 5m | todo |\n| S2 | b | 5m | todo |\n"
        with mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home}), \
                mock.patch.object(estimate, "steps_of", lambda t: [("S1", "", "5m", "todo")] * 4):
            likely, rate, n = estimate.tokens_likely(text, plan)
            self.assertEqual((likely, rate, n), (800_000, 200_000, 5))  # the median stays what refuses
            self.assertEqual(estimate.size_for(likely), "M")
            self.assertEqual(estimate.budget_tokens(text, plan), 1_200_000)
            self.assertEqual(estimate.size_for(estimate.budget_tokens(text, plan)), "L 1.2M")


if __name__ == "__main__":
    unittest.main()
