#!/usr/bin/env python3
"""graph.py via plan-set.py: deps, owns conflicts, ready order, case coverage. Run: python3 tests/test_graph.py"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import Base  # noqa: E402
from test_plan import fill_overview  # noqa: E402


class G(Base):
    def setUp(self):
        super().setUp()
        self.g = self.new_goal()
        self.p = self.plan(self.g)
        self.log = os.path.join(self.g, "log.md")
        self.run_s("plan-set.py", self.p, "--header", "budget=M")
        fill_overview(self.g)

    def ps(self, *a, ok=True):
        return self.run_s("plan-set.py", self.p, *a, ok=ok)

    def lg(self, kind, text):
        self.run_s("log.py", self.log, kind, text)

    def logs(self):
        for t in ("research: 2 findings, 1 cases, 0 open", "overlap: none — t", "expectations: 9 settled, 0 asked",
                  "db: none — t", "playback: confirmed"):
            self.lg("E", t)

    def add(self, deps="—", owns="", est="10m", **kw):
        args = ["S+", "title=t", "verify=v", f"deps={deps}", f"owns={owns}", f"est={est}"]
        return self.ps(*args, *[f"{k}={v}" for k, v in kw.items()])

    def approve(self, ok=True):
        return self.ps("--header", "status=approved", "mode=checkpointed", ok=ok)


class Deps(G):
    def test_cycle_via_edit(self):
        self.add()
        self.add(deps="S1")
        out = self.ps("S1", "deps=S2", ok=False)
        self.assertIn("REFUSED: dependency cycle S1→S2→S1", out)
        self.assertNotIn("deps=S2", self.read(self.p))

    def test_unknown_and_self_on_edit(self):
        self.add()
        self.add()
        self.assertIn("REFUSED: unknown deps S9", self.ps("S1", "deps=S9", ok=False))
        self.assertIn("REFUSED: S2 depends on itself", self.ps("S2", "deps=S2", ok=False))
        self.ps("S2", "deps=S1")  # a valid change still goes through


class Owns(G):
    def test_warn_parallel_not_ordered(self):
        self.add(owns="apps/api/x")
        out = self.add(owns="apps/api/x/")
        self.assertIn("WARNING: S1 and S2 can run together but both own apps/api/x", out)
        self.assertNotIn("WARNING", self.ps("S2", "deps=S1"))
        self.assertNotIn("WARNING", self.add(owns="README"))  # not a path: ignored

    def test_prefix_boundary_and_cap(self):
        self.add(owns="apps/api/**")
        self.assertNotIn("WARNING", self.add(owns="apps/api2/y"))
        for _ in range(4):
            out = self.add(owns="./apps/api/z")
        self.assertEqual(len(re.findall("WARNING", out)), 3)
        self.assertIn("… and ", out)

    def test_approval_refused_then_accepted(self):
        self.logs()
        self.add(owns="a/b")
        self.add(owns="a/b/c.go")
        out = self.approve(ok=False)
        self.assertIn("REFUSED", out)
        self.assertIn("own the same paths", out)
        self.lg("D", "owns | accept parallel | ok | why: x | tag: user")
        self.approve()


class Ready(G):
    def test_order_and_running_owner_excluded(self):
        self.add(owns="a/x", est="10m")            # S1 -> S2 (chain 40)
        self.add(deps="S1", owns="a/x2/y", est="30m")
        self.add(owns="b/y", est="25m")            # S3
        self.add(owns="c/z", est="5m")             # S4
        self.logs()
        out = self.approve()
        self.assertIn("ready: S1 (chain 40m), S3 (25m), S4 (5m)", out)
        self.ps("S3", "status=running")
        self.add(owns="b/y/q", est="50m")          # S5 blocked by running S3's owns
        out = self.ps("S4", "est=6m")
        self.assertIn("ready: S1 (chain 40m)", out)
        self.assertNotIn("S5", out.split("ready:")[1])
        self.assertNotIn("S2", out.split("ready:")[1])


class Cases(G):
    def setUp(self):
        super().setUp()
        self.logs()
        self.add(owns="a/x")
        self.lg("F", "case: empty list — unknown")
        self.lg("F", "case: expired token — unknown")

    def test_refused_then_covered(self):
        out = self.approve(ok=False)
        self.assertIn("REFUSED: research cases not covered", out)
        self.assertIn("F1, F2", out)
        self.ps("S1", "notes=handles F1")
        self.assertIn("F2", self.approve(ok=False))
        self.lg("D", "F2 | expired token | refresh | why: x | tag: verified")
        self.approve()

    def test_word_bounded(self):
        self.ps("S1", "notes=F10 F20")
        self.assertIn("F1, F2", self.approve(ok=False))

    def test_quick_tier_skips(self):
        self.ps("--header", "tier=quick")
        self.approve()


if __name__ == "__main__":
    unittest.main()
