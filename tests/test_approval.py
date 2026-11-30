#!/usr/bin/env python3
"""The first approval: what counts as one, --check, overview placeholders, case lines, spent budget.
Run: python3 tests/test_approval.py"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import S  # noqa: E402
from test_plan import PlanBase, fill_overview, history_files  # noqa: E402

sys.path.insert(0, S)
import graph  # noqa: E402


class ApprovalBase(PlanBase):
    def lg(self, kind, text):
        self.run_s("log.py", self.logp, kind, text)

    @property
    def logp(self):
        return os.path.join(self.g, "log.md")

    def new_overview(self):
        tpl = open(os.path.join(os.path.dirname(S), "templates", "overview.md"), encoding="utf-8").read()
        open(os.path.join(self.g, "overview.md"), "w", encoding="utf-8").write(re.sub(r"(?s)^<!--.*?-->\n*", "", tpl))


class FirstApproval(ApprovalBase):
    def test_waiting_to_running_after_approval_runs_no_guards(self):
        # failing-first: test_waiting_to_running_after_approval_runs_no_guards
        self.ps("--header", "status=approved", "mode=checkpointed", "budget=M")
        self.ps("--header", "status=waiting")
        self.lg("F", "case: empty list — unknown")  # uncovered, and the overview back to the template
        self.new_overview()
        self.ps("--header", "status=running")  # a checkpoint, not an approval
        self.assertIn("status: running", self.read(self.p))
        self.assertEqual(len(re.findall(r"(?m)^E\d+ \S+ approved:", self.read(self.logp))), 1)

    def test_waiting_before_the_first_approval_still_guards(self):
        self.ps("--header", "budget=M", "status=waiting")
        self.lg("F", "case: empty list — unknown")
        self.assertIn("research cases not covered", self.ps("--header", "status=running", "mode=autonomous", ok=False))


class CaseLines(ApprovalBase):
    def test_words_before_case(self):
        # failing-first: test_words_before_case
        self.assertEqual(graph.uncovered_cases("## Criteria\n", "F4 13:21 1942 case: rollover — unknown\n"
                                               "F5 13:22 case: empty — unknown\nF6 13:23 not a case\n"), ["F4", "F5"])
        self.lg("F", "1942 case: year rollover — unknown")
        out = self.ps("--header", "status=approved", "mode=checkpointed", "budget=M", ok=False)
        self.assertRegex(out, r"research cases not covered.*: F\d+ ")


class Overview(ApprovalBase):
    def test_template_overview_refused(self):
        self.new_overview()
        out = self.ps("--header", "status=approved", "mode=checkpointed", "budget=M", ok=False)
        self.assertIn("REFUSED: overview.md still has template text (title, Goal, Key decisions) — write the Goal "
                      "and Key decisions before approval", out)
        fill_overview(self.g)
        self.ps("--header", "status=approved", "mode=checkpointed", "budget=M")

    def test_key_decisions_may_be_dropped_not_left_empty(self):
        ov = os.path.join(self.g, "overview.md")
        s = self.read(ov)
        open(ov, "w", encoding="utf-8").write(re.sub(r"(?s)## Key decisions\n.*?(?=\n## )", "## Key decisions\n", s))
        self.assertIn("(Key decisions)", self.ps("--header", "status=approved", "mode=checkpointed", "budget=M", ok=False))
        open(ov, "w", encoding="utf-8").write(re.sub(r"(?s)## Key decisions\n.*?(?=\n## )", "", s))
        self.ps("--header", "status=approved", "mode=checkpointed", "budget=M")

    def test_quick_goal_not_checked(self):
        q = self.run_s("new-goal.py", self.store, "q", "fix", "t", "--quick").splitlines()[0]
        self.run_s("plan-set.py", self.plan(q), "S+", "title=a", "verify=v")
        self.run_s("log.py", os.path.join(q, "log.md"), "E", "playback: confirmed")
        self.run_s("plan-set.py", self.plan(q), "--header", "status=approved")


class Check(ApprovalBase):
    def snapshot(self):
        return [self.read(os.path.join(self.g, f)) for f in ("plan.md", "log.md", "overview.md")]

    def test_lists_every_problem_and_writes_nothing(self):
        self.new_overview()
        s = self.read(self.logp)
        open(self.logp, "w", encoding="utf-8").write(re.sub(r"(?m)^E\d+ \S+ expectations.*\n", "", s))
        self.ps("S1", "owns=a/b")
        self.ps("S+", "title=b", "verify=go test ./b", "owns=a/b/c.go", "kind=build")
        self.lg("F", "1942 case: rollover — unknown")
        history_files(self, lessons=[(1, 500), (1, 500), (1, 500)])
        before = self.snapshot()
        out = self.ps("--check", "budget=S", ok=False)
        self.assertEqual(self.snapshot(), before)
        for want in ("REFUSED: expectations not covered", "REFUSED: steps that can run together own the same paths",
                     "REFUSED: research cases not covered", "REFUSED: overview.md still has template text",
                     "REFUSED: budget S is below the tokens likely ~1.0M"):
            self.assertIn(want, out)
        self.assertIn("Set budget=M with the approval", out)
        self.assertIn("  S2 · build · — · go test ./b", out)
        self.assertIn("tokens likely ~1.0M", out)
        self.assertIn("check: 5 problem(s)", out)
        self.assertNotIn("check: ok", out)

    def test_clean_goal_is_ok(self):
        out = self.ps("--check", "budget=M")
        self.assertIn("steps (step · kind · depends on · verify):", out)
        self.assertNotIn("REFUSED", out)
        self.assertTrue(out.rstrip().endswith("check: ok — ready to ask for approval"), out)
        self.assertIn("status: planning", self.read(self.p))
        self.assertNotRegex(self.read(self.logp), r"(?m)^E\d+ \S+ approved:")

    def test_no_ceiling_and_a_bad_size_are_problems(self):
        self.assertIn("no budget ceiling", self.ps("--check", ok=False))
        self.assertIn("REFUSED: budget size '3.3M'", self.ps("--check", "budget=3.3M", ok=False))


class Spent(ApprovalBase):
    def test_floor_counts_tokens_already_spent(self):
        history_files(self, lessons=[(1, 200), (1, 200), (1, 200)])
        s = self.read(self.p).replace("budget: ~0k / —", "budget: ~900k / —")  # the Stop hook's measure
        open(self.p, "w", encoding="utf-8").write(s)
        out = self.ps("--header", "status=approved", "mode=checkpointed", "budget=M", ok=False)
        self.assertIn("tokens likely ~1.1M (~900k spent + 1 steps left × ~200k per step over the last 3 goals)", out)
        self.assertIn("Set budget='L 1.1M' with the approval", out)
        self.ps("--header", "status=approved", "mode=checkpointed", "budget=L 1.1M")


if __name__ == "__main__":
    unittest.main()
