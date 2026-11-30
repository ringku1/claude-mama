#!/usr/bin/env python3
"""close-check.py: this goal's commits only, overview flags, placeholders, metrics and clock time.
Run: python3 tests/test_close.py
"""
import datetime
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import SKILL, S, HOOK, NOW, utc, Base  # noqa: E402,F401


def load_cc():
    sys.path.insert(0, S)
    spec = importlib.util.spec_from_file_location("cc", os.path.join(S, "close-check.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class CloseBase(Base):
    def ready_goal(self, base="main", branch="feat/x"):
        g = self.new_goal()
        self.fill_steps(g)
        p = self.plan(g)
        self.run_s("plan-set.py", p, "--header", "mode=autonomous", f"base={base}", f"branch={branch}",
                   "worktree=n/a", "pr=none", "deliverable commit=n/a", "trello=none", "budget=~0k / S")
        self.run_s("plan-set.py", p, "S1", "status=running")
        self.run_s("plan-set.py", p, "S1", "status=done")
        self.run_s("plan-set.py", p, "C1", "evidence=go test ok")
        self.run_s("log.py", os.path.join(g, "log.md"), "E", "hunt 1: 2 found, 0 real, 0 fixed — /code-review high")
        open(os.path.join(g, "overview.md"), "w", encoding="utf-8").write(
            "# Demo\n\n**Status:** Done\n\n## Final report\n\nok\n")
        open(os.path.join(self.store, "lessons.md"), "w", encoding="utf-8").write(
            f"- {datetime.date.today()} demo build | steps 1 | tokens est S / ~0k\n")
        open(os.path.join(self.store, "profile.md"), "w", encoding="utf-8").write("repo facts\n")
        open(os.path.join(self.home, ".claude", "mama", "patterns.md"), "a", encoding="utf-8").write("# How you work\n")
        open(os.path.join(g, ".heartbeat"), "w", encoding="utf-8").write("2026-11-19T10:00:00 0k\n")  # the Stop hook ran
        return g

    def test_bug_hunt_must_end_clean(self):
        g = self.ready_goal()
        log = os.path.join(g, "log.md")
        self.run_s("log.py", log, "E", "hunt 2: 4 found, 2 real, 2 fixed — /code-review high")
        out = self.close(g, ok=False)
        self.assertIn("the last bug hunt (round 2) found 2 real bug(s)", out)
        self.run_s("log.py", log, "D", "hunt: extra round, one more low pass (tag: user)")  # round 2 was the full cap
        self.run_s("log.py", log, "E", "hunt 3: 1 found, 0 real, 0 fixed — /code-review low")
        out = self.close(g, ok=True)
        self.assertIn("hunt rounds 3 (real bugs 2)", out)  # metrics draft

    def test_known_issues_accepted_by_the_user_close(self):
        g = self.ready_goal()
        log = os.path.join(g, "log.md")
        self.run_s("log.py", log, "E", "hunt 2: 3 found, 1 real, 0 fixed — /code-review high")
        self.close(g, ok=False)
        self.run_s("log.py", log, "D", "deliver with 1 known issue listed in the report (tag: user)")
        self.assertIn("known issue", self.read(log))
        self.close(g, ok=False)  # "known issue" singular isn't the agreed marker
        self.run_s("log.py", log, "D", "deliver with known issues listed in the report (tag: user)")
        self.close(g, ok=True)

    def test_hunt_round_names_code_review(self):
        g = self.ready_goal()
        self.run_s("log.py", os.path.join(g, "log.md"), "E", "hunt 2: 0 found, 0 real, 0 fixed (full suites pass)")
        self.assertIn("hunt round 2 doesn't name /code-review", self.close(g, ok=False))

    def test_progress_lines_are_not_hunt_rounds(self):
        g = self.ready_goal()
        self.run_s("log.py", os.path.join(g, "log.md"), "E", "hunt 1 fixed: 2 of 2, commit abc")
        self.close(g, ok=True)

    def set_tier(self, g, tier):
        """A `tier:` header field after `mode:` (missing on old goals)."""
        p = self.plan(g)
        s = self.read(p)
        if re.search(r"\btier: ", s):  # new goals carry one already
            s = re.sub(r"\btier: [^|\n]*?(?= \||\n)", f"tier: {tier}", s, count=1)
        else:
            s = re.sub(r"(mode: [^|\n]*?)( \||\n)", rf"\1 | tier: {tier}\2", s, count=1)
        open(p, "w", encoding="utf-8").write(s)

    def fresh_hunt(self, g, *lines):
        """Replace the log's hunt lines with these (kind, text) lines, in order."""
        log = os.path.join(g, "log.md")
        s = re.sub(r"(?m)^E\d+ \S+ hunt .*\n", "", self.read(log))
        open(log, "w", encoding="utf-8").write(s)
        for kind, text in lines:
            self.run_s("log.py", log, kind, text)

    def test_full_goal_hunts_with_code_review_high(self):
        g = self.ready_goal()
        self.fresh_hunt(g, ("E", "hunt 1: 0 found, 0 real, 0 fixed — /code-review low"))
        self.assertIn("hunt round 1 used a light /code-review", self.close(g, ok=False))

    def test_rounds_after_the_first_may_be_low(self):
        # failing-first: test_rounds_after_the_first_may_be_low
        g = self.ready_goal()
        self.fresh_hunt(g, ("E", "hunt 1: 3 found, 1 real, 1 fixed — /code-review high"),
                        ("E", "hunt 2: 1 found, 0 real, 0 fixed — /code-review low"))
        self.close(g, ok=True)

    def test_standard_goal_hunts_round_one_high(self):
        g = self.ready_goal()
        self.set_tier(g, "standard")
        self.fresh_hunt(g, ("E", "hunt 1: 0 found, 0 real, 0 fixed — /code-review low"))
        self.assertIn("hunt round 1 used a light /code-review", self.close(g, ok=False))

    def test_trade_offs_are_not_real_bugs(self):
        g = self.ready_goal()
        self.fresh_hunt(g, ("E", "hunt 1: 3 found, 0 real, 0 fixed, 1 minor, 2 trade-off — /code-review high"))
        self.close(g, ok=True)

    def test_rounds_past_the_cap_need_the_users_ok(self):
        # failing-first: test_rounds_past_the_cap_need_the_users_ok
        g = self.ready_goal()
        self.fresh_hunt(g, ("E", "hunt 1: 3 found, 2 real, 2 fixed — /code-review high"),
                        ("E", "hunt 2: 2 found, 1 real, 1 fixed — /code-review low"),
                        ("D", "hunt: extra round, one more low pass (tag: user)"),
                        ("E", "hunt 3: 0 found, 0 real, 0 fixed — /code-review low"))
        self.close(g, ok=True)  # round 3 had the user's OK
        self.run_s("log.py", os.path.join(g, "log.md"), "E", "hunt 4: 0 found, 0 real, 0 fixed — /code-review low")
        out = self.close(g, ok=False)  # one OK buys one round
        self.assertIn("round 4 is past the full cap of 2 without the user's OK", out)
        self.assertNotIn("round 3 is past", out)

    def test_extra_round_ok_must_come_from_the_user_before_the_round(self):
        # failing-first: test_extra_round_ok_must_come_from_the_user_before_the_round
        g = self.ready_goal()
        self.fresh_hunt(g, ("E", "hunt 1: 3 found, 1 real, 1 fixed — /code-review high"),
                        ("E", "hunt 2: 2 found, 1 real, 1 fixed — /code-review low"),
                        ("D", "hunt: extra round, one more low pass (tag: auto)"),
                        ("E", "hunt 3: 0 found, 0 real, 0 fixed — /code-review low"),
                        ("D", "hunt: extra round, one more low pass (tag: user)"))
        self.assertIn("round 3 is past the full cap of 2 without the user's OK", self.close(g, ok=False))

    def test_a_round_logged_twice_needs_one_ok(self):
        # failing-first: test_a_round_logged_twice_needs_one_ok
        g = self.ready_goal()
        self.fresh_hunt(g, ("E", "hunt 1: 3 found, 1 real, 1 fixed — /code-review high"),
                        ("E", "hunt 2: 2 found, 1 real, 1 fixed — /code-review low"),
                        ("D", "hunt: extra round, one more low pass (tag: user)"),
                        ("E", "hunt 3: 1 found, 1 real, 0 fixed — /code-review low"),
                        ("E", "hunt 3: 1 found, 1 real, 1 fixed — /code-review low"))
        self.assertNotIn("round 3 is past", self.close(g, ok=False))
        self.run_s("log.py", os.path.join(g, "log.md"), "E", "hunt 4: 0 found, 0 real, 0 fixed — /code-review low")
        self.assertIn("round 4 is past the full cap of 2 without the user's OK", self.close(g, ok=False))

    def test_standard_and_quick_cap_at_one_round(self):
        # failing-first: test_standard_and_quick_cap_at_one_round
        g = self.ready_goal()
        self.set_tier(g, "standard")
        self.fresh_hunt(g, ("E", "hunt 1: 3 found, 1 real, 1 fixed — /code-review high"),
                        ("E", "hunt 2: 0 found, 0 real, 0 fixed — /code-review low"))
        self.assertIn("round 2 is past the standard cap of 1 without the user's OK", self.close(g, ok=False))
        p = self.plan(g)
        s = self.read(p).replace("tier: standard", "tier: quick")
        open(p, "w", encoding="utf-8").write(s)
        self.assertIn("round 2 is past the quick cap of 1 without the user's OK", self.close(g, ok=False))

    def test_cap_round_with_real_bugs_closes_with_deliver_decision(self):
        g = self.ready_goal()
        self.set_tier(g, "standard")
        self.fresh_hunt(g, ("E", "hunt 1: 3 found, 1 real, 1 fixed — /code-review high"))
        self.assertIn("the last bug hunt (round 1) found 1 real bug(s)", self.close(g, ok=False))
        self.run_s("log.py", os.path.join(g, "log.md"), "D", "hunt: deliver with known issues listed in the report (tag: user)")
        self.close(g, ok=True)

    def test_tier_picks_the_close_requirements(self):
        # failing-first: test_tier_picks_the_close_requirements
        g = self.ready_goal()
        os.remove(os.path.join(self.store, "lessons.md"))
        self.set_tier(g, "standard")
        self.assertIn("no metrics line for demo", self.close(g, ok=False))  # standard closes like full
        p = self.plan(g)
        s = self.read(p).replace("tier: standard", "tier: quick")
        open(p, "w", encoding="utf-8").write(s)
        self.close(g, ok=True)  # quick: no lessons line, mode autonomous notwithstanding
        s = re.sub(r" ?\|? tier: quick", "", self.read(p))
        open(p, "w", encoding="utf-8").write(s)
        self.assertIn("no metrics line for demo", self.close(g, ok=False))  # no tier: full

    def test_quick_round_one_is_low(self):
        g = self.ready_goal()
        self.set_tier(g, "quick")
        self.fresh_hunt(g, ("E", "hunt 1: 0 found, 0 real, 0 fixed — /code-review low"))
        self.close(g, ok=True)

    def append_log(self, g, *lines):
        """Append raw `E<n> HH:MM text` lines (log.py stamps the real clock; these need set times)."""
        with open(os.path.join(g, "log.md"), "a", encoding="utf-8") as f:
            f.write("".join(l + "\n" for l in lines))

    def test_dispatch_without_a_heartbeat_means_no_stop_hook(self):
        # failing-first: test_dispatch_without_a_heartbeat_means_no_stop_hook
        g = self.ready_goal()
        os.remove(os.path.join(g, ".heartbeat"))
        self.append_log(g, "E90 23:50 dispatch S1 — build", "E91 23:51 wait on S1", "E92 23:53 S1 done")
        msg = "the Stop hook never ran for this goal (no .heartbeat) — check the hooks are installed"
        self.assertIn(msg, self.close(g))
        open(os.path.join(g, ".heartbeat"), "w", encoding="utf-8").write("2026-11-19T10:00:00 12k\n")
        self.assertNotIn(msg, self.close(g))

    def test_goal_closed_in_its_first_turn_needs_no_heartbeat(self):
        # failing-first: test_goal_closed_in_its_first_turn_needs_no_heartbeat
        g = self.ready_goal()
        os.remove(os.path.join(g, ".heartbeat"))
        self.append_log(g, "E90 23:50 dispatch S1 — build", "E91 23:52 S1 done")
        msg = "the Stop hook never ran for this goal (no .heartbeat)"
        self.assertNotIn(msg, self.close(g))  # no wait: the turn never ended, so no Stop yet
        self.append_log(g, "E92 23:52 wait on S2", "E93 23:52 S2 done")
        self.assertNotIn(msg, self.close(g))  # a wait under a minute before the last line: same turn
        self.append_log(g, "E94 23:54 S2 checked")
        self.assertIn(msg, self.close(g))  # the turn ended on the wait, so the Stop hook should have run

    def test_no_dispatch_needs_no_heartbeat(self):
        self.assertNotIn(".heartbeat", self.close(self.ready_goal(), ok=True))

    def test_push_before_the_hunt_refused_until_pushed_again(self):
        g = self.ready_goal()
        log = os.path.join(g, "log.md")
        self.run_s("log.py", log, "E", "pushed abc1234 to feat/x")
        self.run_s("log.py", log, "E", "hunt 2: 1 found, 0 real, 0 fixed — /code-review high")
        self.assertIn("the last push came before the last hunt", self.close(g, ok=False))
        self.run_s("log.py", log, "E", "push: feat/x up to date after the clean hunt")
        self.run_s("log.py", log, "E", "ci abc1234: green — 1 run")
        self.close(g, ok=True)

    def test_hunt_none_and_research_goals(self):
        g = self.ready_goal()
        self.run_s("log.py", os.path.join(g, "log.md"), "E", "hunt none: no code changed")
        self.close(g, ok=True)
        r = self.run_s("new-goal.py", self.store, "study", "research", "t").splitlines()[0]
        self.assertNotIn("bug hunt", self.close(r))

    def test_fix_step_needs_a_failing_first_test(self):
        g = self.ready_goal()
        p = self.plan(g)
        self.run_s("plan-set.py", p, "S1", "kind=fix")
        out = self.close(g, ok=False)
        self.assertIn("fix step S1 has no failing-first test — add `failing-first: <test>` or `no test: <why>` "
                      "to its notes (rules/loop.md → Bug hunt)", out)
        self.run_s("plan-set.py", p, "S1", "notes=failing-first: TestFilterEmpty")
        self.close(g, ok=True)
        self.run_s("plan-set.py", p, "S1", "notes=no test: a copy change only")
        self.close(g, ok=True)
        self.run_s("plan-set.py", p, "S1", "notes=", "status=running")
        self.assertNotIn("fix step S1", self.close(g, ok=False))  # an open step is reported as open

    def test_unverified_steps_close_only_once_the_user_accepts(self):
        g = self.ready_goal()
        p, log = self.plan(g), os.path.join(g, "log.md")
        self.run_s("plan-set.py", p, "S1", "status=unverified")
        out = self.close(g, ok=False)
        self.assertNotIn("still unverified", out)  # finished, not open
        self.assertIn("unverified accepted: S1", out)  # names the line to log
        self.run_s("log.py", log, "D", "ship it, unverified accepted: S2 (tag: user)")
        self.close(g, ok=False)  # doesn't list S1
        self.run_s("log.py", log, "D", "unverified accepted: S1 — no device here (tag: agent)")
        self.close(g, ok=False)  # not the user's
        self.run_s("log.py", log, "D", "unverified accepted: S1 — no device here (tag: user)")
        out = self.close(g, ok=True)
        self.assertIn("unverified S1 (accepted)", out)  # metrics draft
        self.run_s("log.py", log, "E", "S1 reworked after review")
        self.close(g, ok=False)  # the acceptance came before the step changed again

    def test_unverified_evidence_counts_only_when_accepted(self):
        g = self.ready_goal()
        p, log = self.plan(g), os.path.join(g, "log.md")
        self.run_s("plan-set.py", p, "S1", "status=unverified")
        self.run_s("plan-set.py", p, "C1", "evidence=unverified: needs a real phone")
        self.assertIn("criterion C1 is unverified and not yet accepted", self.close(g, ok=False))
        self.run_s("log.py", log, "D", "unverified accepted: S1 (tag: user)")
        self.assertNotIn("criterion C1", self.close(g, ok=True))

    def test_unverified_acceptance_takes_ranges(self):
        g = self.ready_goal()
        p, log = self.plan(g), os.path.join(g, "log.md")
        self.run_s("plan-set.py", p, "S+", "title=b", "verify=v")
        self.run_s("plan-set.py", p, "S2", "status=unverified", "start=now", "end=now")
        self.run_s("plan-set.py", p, "S1", "status=unverified")
        self.run_s("log.py", log, "D", "unverified accepted: S1-S2 — no device here (tag: user)")
        self.assertIn("unverified S1,S2 (accepted)", self.close(g, ok=True))

    def test_any_later_line_naming_the_step_voids_the_acceptance(self):
        g = self.ready_goal()
        p, log = self.plan(g), os.path.join(g, "log.md")
        self.run_s("plan-set.py", p, "S1", "status=unverified")
        self.run_s("log.py", log, "D", "unverified accepted: S1 — no device here (tag: user)")
        self.run_s("log.py", log, "E", "S2 started")
        self.close(g, ok=True)  # another step's line leaves it
        for later in ("re-dispatch S1 — retry", "S1 fixed", "S1 done", "S1 blocked", "report: S1 listed under follow-ups"):
            with self.subTest(later=later):
                self.run_s("log.py", log, "E", later)
                self.assertIn("changed after the user accepted them unverified", self.close(g, ok=False))
                self.run_s("log.py", log, "D", "unverified accepted: S1 — still no device (tag: user)")
                self.close(g, ok=True)  # asked again: a new acceptance is not a change

    def test_step_ids_expand_only_plan_ids(self):
        cc = load_cc()
        known = ["S1", "S2", "S3", "S4", "S6", "S6a", "S6b", "S6c", "S7"]
        self.assertEqual(cc.step_ids("accepted: S2-S4", known), {"S2", "S3", "S4"})
        self.assertEqual(cc.step_ids("accepted: S2\u2013S4", known), {"S2", "S3", "S4"})  # en dash
        self.assertEqual(cc.step_ids("accepted: S6a-S6c", known), {"S6a", "S6b", "S6c"})
        self.assertEqual(cc.step_ids("S1, S7 and S6b", known), {"S1", "S7", "S6b"})
        t = time.time()
        self.assertIn("S1", cc.step_ids("E dispatch S1-20261119", known))  # no S on the end: its ends only
        self.assertEqual(cc.step_ids("see S1-S20261119", known), {"S1", "S20261119"})  # past the plan: its ends
        self.assertEqual(cc.step_ids("S4-S2", known), {"S4", "S2"})  # backwards: its ends
        self.assertEqual(cc.step_ids("accepted: S2-4", known), {"S2", "S3", "S4"})  # bare end in the plan
        self.assertEqual(cc.step_ids("E dispatch S1-20261119", known), {"S1", "20261119"})
        self.assertLess(time.time() - t, 0.5)

    def test_range_upper_end_takes_its_lettered_steps(self):
        cc = load_cc()
        known = ["S2", "S3", "S4", "S4a", "S4b", "S5"]
        self.assertEqual(cc.step_ids("S2-S4", known), {"S2", "S3", "S4", "S4a", "S4b"})
        self.assertEqual(cc.step_ids("S2-4", known), {"S2", "S3", "S4", "S4a", "S4b"})
        self.assertEqual(cc.step_ids("S3-S4a", known), {"S3", "S4", "S4a"})

    def test_backwards_bare_range_keeps_its_literal_ends(self):
        cc = load_cc()
        known = ["S1", "S2", "S3", "S4", "S5"]
        self.assertEqual(cc.step_ids("S5-2", known), {"S5", "2"})  # backwards: its literal ends
        self.assertEqual(cc.step_ids("S9-2", known), {"S9", "2"})  # start no plan id: its literal ends
        self.assertEqual(cc.step_ids("S5-S2", known), {"S5", "S2"})
        self.assertEqual(cc.step_ids("S5-7", known), {"S5", "7"})  # S7 is no plan step: literal

    def test_range_ends_need_not_be_plan_ids(self):
        cc = load_cc()
        known = ["S1", "S2", "S3", "S4a", "S4b", "S5"]
        self.assertEqual(cc.step_ids("S2-S4", known), {"S2", "S3", "S4a", "S4b"})
        self.assertEqual(cc.step_ids("S2-4", known), {"S2", "S3", "S4a", "S4b"})
        known = ["S1", "S2", "S3", "S4a", "S5", "S6"]
        self.assertEqual(cc.step_ids("S4-S6", known), {"S4a", "S5", "S6"})
        t = time.time()
        self.assertEqual(cc.step_ids("E dispatch S1-20261119", known), {"S1", "20261119"})
        self.assertEqual(cc.step_ids("see S1-S20261119", known), {"S1", "S20261119"})
        self.assertEqual(cc.step_ids("S4c-S5", known), {"S4c", "S5"})  # a lettered end not in the plan: literal
        self.assertLess(time.time() - t, 0.5)

    def test_unverified_fix_step_needs_a_failing_first_test(self):
        g = self.ready_goal()
        p, log = self.plan(g), os.path.join(g, "log.md")
        self.run_s("plan-set.py", p, "S1", "kind=fix", "status=unverified")
        self.run_s("log.py", log, "D", "unverified accepted: S1 (tag: user)")
        self.assertIn("fix step S1 has no failing-first test", self.close(g, ok=False))
        self.run_s("plan-set.py", p, "S1", "notes=failing-first: TestFilterEmpty")
        self.close(g, ok=True)

    def test_unaccepted_unverified_evidence_has_its_own_message(self):
        g = self.ready_goal()
        p = self.plan(g)
        self.run_s("plan-set.py", p, "S1", "status=unverified")
        self.run_s("plan-set.py", p, "C1", "evidence=unverified: needs a real phone")
        out = self.close(g, ok=False)
        self.assertIn("criterion C1 is unverified and not yet accepted by the user — ask, then log "
                      "`D … unverified accepted: <ids> … (tag: user)`", out)
        self.assertNotIn("criterion C1 has no evidence", out)

    def test_no_unverified_steps_no_metrics_field(self):
        self.assertNotIn("unverified", self.close(self.ready_goal(), ok=True))

    def close(self, g, ok=None):
        r = subprocess.run([sys.executable, os.path.join(S, "close-check.py"), g], capture_output=True,
                           text=True, env=self.env())
        if ok is True:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        elif ok is False:
            self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout + r.stderr


class Commits(CloseBase):
    BAD = "fix: S3 per plan.md\n\nCo-Authored-By: Claude <x@y>"

    def git(self, *a, when=None):
        env = dict(os.environ)
        if when:
            stamp = when.strftime("%Y-%m-%dT%H:%M:%S")
            env.update(GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
        return subprocess.run(["git", "-C", self.repo, *a], check=True, capture_output=True, env=env)

    def setup_repo(self):
        origin = os.path.join(self.tmp, "origin.git")
        subprocess.run(["git", "init", "-q", "--bare", origin], check=True)
        self.git("config", "user.email", "t@t")
        self.git("config", "user.name", "t")
        old = NOW - datetime.timedelta(days=2)
        self.git("commit", "-q", "--allow-empty", "-m", "init", when=old)
        self.git("branch", "-M", "main")
        self.git("remote", "add", "origin", origin)
        self.git("push", "-q", "origin", "main")
        return old

    def problems(self, g):
        return [l for l in self.close(g).splitlines() if "attribution" in l]

    def test_continued_branch_ignores_commits_before_the_goal(self):
        old = self.setup_repo()
        self.git("checkout", "-q", "-b", "feat/x")
        self.git("commit", "-q", "--allow-empty", "-m", self.BAD, when=old)  # an earlier goal's, already pushed
        self.git("push", "-q", "origin", "feat/x")
        g = self.ready_goal()
        self.assertEqual(self.problems(g), [])
        self.assertIn("OK", self.close(g, ok=True))
        self.git("commit", "-q", "--allow-empty", "-m", self.BAD)
        self.assertEqual(len(self.problems(g)), 1)

    def test_work_on_base_branch_is_checked(self):
        old = self.setup_repo()
        self.git("commit", "-q", "--allow-empty", "-m", self.BAD, when=old)
        self.git("push", "-q", "origin", "main")
        g = self.ready_goal(base="main", branch="main")
        self.git("commit", "-q", "--allow-empty", "-m", "feat(api): add filter")
        self.assertEqual(self.problems(g), [])
        self.git("commit", "-q", "--allow-empty", "-m", self.BAD)
        out = self.problems(g)
        self.assertEqual(len(out), 1, out)
        self.assertEqual(len(re.findall(r"[0-9a-f]{9}", out[0])), 1, out)  # only the new one

    def test_loop_words_that_name_tracked_files_are_allowed(self):
        self.setup_repo()
        g = self.ready_goal(base="main", branch="main")
        self.git("commit", "-q", "--allow-empty", "-m", "fix: the plan.md parser")
        self.assertEqual(len(self.problems(g)), 1)  # plan.md isn't this repo's file: a loop internal
        os.makedirs(os.path.join(self.repo, "templates"), exist_ok=True)
        with open(os.path.join(self.repo, "templates", "plan.md"), "w") as f:
            f.write("x\n")
        self.git("add", "templates/plan.md")
        self.git("commit", "-q", "-m", "feat: add the plan template")
        self.assertEqual(self.problems(g), [])  # now it names a tracked file: product vocabulary

    def test_no_branch_skips(self):
        self.setup_repo()
        g = self.ready_goal(base="n/a", branch="n/a")
        self.git("commit", "-q", "--allow-empty", "-m", self.BAD)
        self.assertEqual(self.problems(g), [])



class CI(CloseBase):
    """A code goal is met only when CI on its last push is green (rules/delivery.md → Push)."""

    def pushed(self):
        g = self.ready_goal()
        log = os.path.join(g, "log.md")
        self.run_s("log.py", log, "E", "pushed abc1234 to feat/x")
        return g, log

    def test_push_needs_a_ci_result(self):
        g, log = self.pushed()
        self.assertIn("pushed but CI wasn't checked", self.close(g, ok=False))
        self.run_s("log.py", log, "E", "ci abc1234: green — 3 runs")
        self.close(g, ok=True)

    def test_red_ci_reopens_the_loop_until_green_again(self):
        g, log = self.pushed()
        self.run_s("log.py", log, "E", "ci abc1234: red — test (failure) https://x/1")
        out = self.close(g, ok=False)
        self.assertIn("CI is red on the last push (test (failure) https://x/1)", out)
        self.run_s("log.py", log, "E", "pushed def5678 to feat/x")  # the fix, pushed
        self.assertIn("pushed but CI wasn't checked", self.close(g, ok=False))  # the old red doesn't count either way
        self.run_s("log.py", log, "E", "ci def5678: green — 3 runs")
        self.close(g, ok=True)

    def test_red_ci_closes_only_with_the_users_ok(self):
        g, log = self.pushed()
        self.run_s("log.py", log, "E", "ci abc1234: red — e2e (failure)")
        self.run_s("log.py", log, "D", "ci: deliver with red CI — e2e fails on main too (tag: inferred)")
        self.close(g, ok=False)  # not the user's choice
        self.run_s("log.py", log, "D", "ci: deliver with red CI — e2e fails on main too (tag: user)")
        self.close(g, ok=True)

    def test_pending_and_bare_none_dont_count(self):
        g, log = self.pushed()
        self.run_s("log.py", log, "E", "ci abc1234: pending — 1 of 2 runs still running after 30m")
        self.assertIn("CI is still running", self.close(g, ok=False))
        self.run_s("log.py", log, "E", "ci none")
        self.assertIn("needs its reason", self.close(g, ok=False))
        self.run_s("log.py", log, "E", "ci none: no workflows in this repo")
        self.close(g, ok=True)

    def test_no_push_or_research_goal_needs_no_ci(self):
        self.assertNotIn("CI", self.close(self.ready_goal(), ok=True))
        r = self.run_s("new-goal.py", self.store, "study", "research", "t").splitlines()[0]
        self.run_s("log.py", os.path.join(r, "log.md"), "E", "pushed abc1234 to docs/x")
        self.assertNotIn("CI", self.close(r))


class Issue(CloseBase):
    """An issue goal (/mama issue) closes when it was checked first, its repro passes after the last
    fix, and every place it was reported got the report after the delivered state (rules/issue.md)."""
    CARD = "https://trello.com/c/AbC123/45-save-button-does-nothing"
    PR = "https://github.com/o/r/pull/12"

    def issue_goal(self, issue=None):
        g = self.ready_goal()
        self.run_s("plan-set.py", self.plan(g), "--header", f"issue={issue or self.CARD + ', ' + self.PR}")
        return g, os.path.join(g, "log.md")

    def test_closes_after_the_check_the_recheck_and_every_report(self):
        g, log = self.issue_goal()
        out = self.close(g, ok=False)
        self.assertIn("the issue was never checked", out)
        self.assertIn("repro wasn't run again after the last fix", out)
        self.assertIn(f"{self.CARD} has no report", out)
        self.assertIn(f"{self.PR} has no report", out)
        self.run_s("log.py", log, "E", "repro: confirmed — Save on the lesson form returns 500")
        self.run_s("log.py", log, "E", "repro: passes — the form saves; lesson_test.go TestSave")
        self.run_s("log.py", log, "E", "pushed abc1234 to feat/x")
        self.run_s("log.py", log, "E", "ci abc1234: green — 3 runs")
        self.run_s("log.py", log, "E", "reported https://trello.com/c/AbC123 — fixed, how to check")  # the card's short link
        out = self.close(g, ok=False)
        self.assertNotIn("trello.com", out)
        self.assertIn(f"{self.PR} has no report", out)
        self.run_s("log.py", log, "E", "reported to https://github.com/o/r/pull/12#issuecomment-99 — noted on the PR")
        self.close(g, ok=True)

    def test_a_report_before_the_last_push_and_ci_is_stale(self):
        g, log = self.issue_goal(self.PR)
        self.run_s("log.py", log, "E", "repro: confirmed — 500 on save")
        self.run_s("log.py", log, "E", "repro: passes — saves")
        self.run_s("log.py", log, "E", f"reported {self.PR} — fixed")
        self.run_s("log.py", log, "E", "pushed abc1234 to feat/x")
        self.run_s("log.py", log, "E", "ci abc1234: green — 1 run")
        self.assertIn(f"{self.PR} has no report since the last push", self.close(g, ok=False))
        self.run_s("log.py", log, "E", f"reported {self.PR} — fixed, CI green")
        self.close(g, ok=True)

    def test_a_fix_after_the_recheck_needs_another_recheck(self):
        g, log = self.issue_goal("text")  # typed in: nowhere to report
        self.run_s("log.py", log, "E", "repro: confirmed — 500 on save")
        self.run_s("log.py", log, "E", "repro: passes — saves")
        self.close(g, ok=True)
        p = self.plan(g)
        self.run_s("plan-set.py", p, "S+", "kind=fix", "title=hunt fix", "verify=go test")
        self.run_s("step.py", p, "S2", "running")
        self.run_s("step.py", p, "S2", "done", "failing-first: TestSaveEmpty")
        self.assertIn("repro wasn't run again after the last fix", self.close(g, ok=False))
        self.run_s("log.py", log, "E", "repro: fails — empty title still 500")
        self.assertIn("repro wasn't run again after the last fix", self.close(g, ok=False))
        self.run_s("log.py", log, "E", "repro: passes — saves, empty title too")
        self.close(g, ok=True)

    def test_already_fixed_needs_no_recheck_only_the_report(self):
        g, log = self.issue_goal(self.CARD)
        self.run_s("plan-set.py", self.plan(g), "S1", "status=obsolete", "notes=already fixed on main")
        self.run_s("log.py", log, "E", "repro: already fixed — 1a2b3c4 on main (PR #40)")
        self.assertIn(f"{self.CARD} has no report", self.close(g, ok=False))
        self.run_s("log.py", log, "E", f"reported {self.CARD} — already fixed by PR #40")
        self.close(g, ok=True)

    def test_a_card_report_is_its_trello_line(self):
        g, log = self.issue_goal(self.CARD)
        self.run_s("plan-set.py", self.plan(g), "--header", f"trello={self.CARD}")
        self.run_s("log.py", log, "E", "repro: confirmed — 500")
        self.run_s("log.py", log, "E", "repro: passes — saves")
        self.assertIn("no `trello` log line", self.close(g, ok=False))
        self.run_s("log.py", log, "E", f"reported {self.CARD} — fixed")
        self.close(g, ok=True)

    def test_other_goals_are_not_issue_goals(self):
        self.assertNotIn("repro", self.close(self.ready_goal(), ok=True))

    def test_url_key_matches_a_place_however_it_is_linked(self):
        k = load_cc().url_key
        self.assertEqual(k(self.CARD), k("https://trello.com/c/AbC123"))
        self.assertEqual(k(self.PR), k("https://github.com/o/r/pull/12/files#discussion_r5"))
        self.assertEqual(k("https://github.com/O/R/issues/3"), k("http://www.github.com/o/r/issues/3?x=1"))
        self.assertNotEqual(k("https://github.com/o/r/issues/12"), k(self.PR))
        self.assertNotEqual(k("https://github.com/o/r/pull/1"), k(self.PR))


def ago(minutes):
    """HH:MM `minutes` from now (negative: ahead) — raw log lines must keep times rising, or the
    log's clock rolls them to the next day."""
    return (datetime.datetime.now() - datetime.timedelta(minutes=minutes)).strftime("%H:%M")


class LateHunt(CloseBase):
    """A round written up after the push says when it ran; the order checks use that time."""

    def test_round_that_ran_before_the_push_needs_no_second_push_line(self):
        g = self.ready_goal()  # hunt 1 clean, logged now
        log = os.path.join(g, "log.md")
        self.run_s("log.py", log, "E", "pushed abc1234 to feat/x")
        self.run_s("log.py", log, "E", "ci abc1234: green — 1 run")
        self.run_s("log.py", log, "E", f"hunt 2: 1 found, 0 real, 0 fixed — /code-review low (ran {ago(9)}–{ago(8)})")
        out = self.close(g)
        self.assertNotIn("the last push came before the last hunt", out)

    def test_without_a_ran_time_order_is_file_order(self):
        g = self.ready_goal()
        log = os.path.join(g, "log.md")
        self.run_s("log.py", log, "E", "pushed abc1234 to feat/x")
        self.run_s("log.py", log, "E", "hunt 2: 1 found, 0 real, 0 fixed — /code-review low")
        self.assertIn("the last push came before the last hunt", self.close(g, ok=False))

    def test_a_ran_time_after_the_push_still_counts_as_after(self):
        g = self.ready_goal()
        log = os.path.join(g, "log.md")
        self.append_log(g, f"E90 {ago(-2)} pushed abc1234 to feat/x",
                        f"E91 {ago(-10)} hunt 2: 1 found, 0 real, 0 fixed — /code-review low (ran {ago(-5)})")
        self.assertIn("the last push came before the last hunt", self.close(g, ok=False))

    def test_extra_round_ok_given_before_a_round_written_up_late(self):
        g = self.ready_goal()
        log = os.path.join(g, "log.md")
        self.set_tier(g, "standard")  # cap 1: round 2 needs the user's OK
        self.append_log(g, f"D90 {ago(-2)} hunt: extra round, one low pass (tag: user)",
                        f"E91 {ago(-2)} learn none",
                        f"E92 {ago(-6)} hunt 2: 0 found, 0 real, 0 fixed — /code-review low (ran {ago(-3)}–{ago(-4)})")
        self.assertNotIn("past the standard cap", self.close(g))
        self.append_log(g, f"E93 {ago(-8)} hunt 3: 0 found, 0 real, 0 fixed — /code-review low (ran {ago(-1)})")
        self.assertIn("round 3 is past the standard cap", self.close(g, ok=False))  # it ran before any OK for it

    def test_metrics_draft_counts_fixes_and_findings(self):
        g = self.ready_goal()  # hunt 1: 2 found
        log = os.path.join(g, "log.md")
        self.run_s("log.py", log, "E", "hunt 2: 5 found, 1 real, 0 fixed yet — /code-review high")
        self.run_s("log.py", log, "E", "hunt 2: 5 found, 1 real, 1 fixed — /code-review high")  # the same round
        self.run_s("plan-set.py", self.plan(g), "S+", "title=fix the race", "kind=fix", "verify=v", "notes=failing-first: T")
        self.run_s("plan-set.py", self.plan(g), "S2", "status=running")
        self.run_s("plan-set.py", self.plan(g), "S2", "status=done")
        out = self.close(g)
        self.assertIn("| fix rounds 1 |", out)
        self.assertIn("hunt rounds 2 (real bugs 1)", out)
        self.assertIn("| checker findings 7 |", out)

    def test_metrics_line_must_hold_counts(self):
        g = self.ready_goal()
        with open(os.path.join(self.store, "lessons.md"), "w", encoding="utf-8") as f:
            f.write(f"- {datetime.date.today()} demo build | steps 1 | tokens est S / ~0k | questions 1 "
                    "(changed plan: yes) | fix rounds 0 | hunt rounds 1 (real bugs 0) | checker findings ?\n")
        out = self.close(g, ok=False)
        self.assertIn("has non-numbers (changed plan: yes, checker findings: ?)", out)
        with open(os.path.join(self.store, "lessons.md"), "w", encoding="utf-8") as f:
            f.write(f"- {datetime.date.today()} demo build | steps 1 | tokens est S / ~0k | questions 1 "
                    "(changed plan: 1) | fix rounds 0 | hunt rounds 1 (real bugs 0) | checker findings 2\n")
        self.close(g, ok=True)

    def test_repo_patterns_count_as_learning(self):
        g = self.ready_goal()
        p = os.path.join(self.home, ".claude", "mama", "patterns.md")
        os.utime(p, (1, 1))  # the user's file: untouched this goal
        self.assertIn("patterns.md not updated", self.close(g, ok=False))
        with open(os.path.join(self.store, "patterns.md"), "w", encoding="utf-8") as f:
            f.write("# How you work in this repo\n")
        self.close(g, ok=True)


class MergedBranch(CloseBase):
    """A goal branch already merged into its base is deleted, so none is left behind."""
    git, setup_repo = Commits.git, Commits.setup_repo  # the repo, without rerunning Commits' tests

    def branch_goal(self):
        self.setup_repo()
        self.git("checkout", "-q", "-b", "feat/x")
        self.git("commit", "-q", "--allow-empty", "-m", "feat(api): add filter")
        self.git("push", "-q", "origin", "feat/x")
        return self.ready_goal()

    def merged(self, g):
        return [l for l in self.close(g).splitlines() if "is merged into" in l]

    def test_unmerged_branch_is_left_alone(self):
        self.assertEqual(self.merged(self.branch_goal()), [])

    def test_merged_branch_must_be_deleted_or_kept_with_a_reason(self):
        g = self.branch_goal()
        self.git("push", "-q", "origin", "feat/x:main")  # fast-forwarded into the base
        self.git("fetch", "-q", "origin")
        out = self.merged(g)
        self.assertEqual(len(out), 1, out)
        self.assertIn("still exists (origin and local)", out[0])
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "origin/main")
        self.git("push", "-q", "origin", "--delete", "feat/x")
        self.git("branch", "-d", "feat/x")
        self.git("fetch", "-q", "--prune", "origin")
        self.assertEqual(self.merged(g), [])  # gone: nothing to flag even before it's logged

    def test_kept_branch_is_not_flagged(self):
        g = self.branch_goal()
        self.git("push", "-q", "origin", "feat/x:main")
        self.git("fetch", "-q", "origin")
        self.run_s("log.py", os.path.join(g, "log.md"), "E", "branch kept: the user's own feature branch")
        self.assertEqual(self.merged(g), [])

    def test_work_on_the_base_itself_has_no_branch_to_delete(self):
        self.setup_repo()
        g = self.ready_goal(base="main", branch="main")
        self.assertEqual(self.merged(g), [])


class Overview(CloseBase):
    def test_ids_only_when_the_goal_has_them(self):
        cc = load_cc()
        g = self.new_goal()
        self.fill_steps(g)  # plan has S1, C1; log has E1, E2
        clean = ("# Goal\n\n**Status:** Working\nQ4 numbers are in. Files go to S3.\n"
                 "Running at 127.0.0.1:8088, http://localhost:8088/x and api.example.com:443; "
                 "see [docs](https://x.io/a.md:12).\n")
        self.assertEqual(cc.overview_problems(clean, g), [])
        out = cc.overview_problems("# Goal\nS1 is done, see store.go:185\n" + "line\n" * 70, g)
        self.assertEqual(len(out), 3, out)
        self.assertIn("(S1)", out[0])
        self.assertEqual(cc.overview_problems("S1 and E2 done", None), [])  # no goal: IDs unchecked
        self.assertEqual(cc.overview_problems("`S1` in code, S1x, S1-alpha", g), [])

    def test_checks_cover_the_generated_block(self):
        g = self.ready_goal()
        ov = os.path.join(g, "overview.md")
        block = "<!-- mama:auto:start -->\n**Status:** Done\n\n## Timeline\n{}<!-- mama:auto:end -->\n"
        open(ov, "w", encoding="utf-8").write(
            "# Demo\n\n" + block.format("- 10:00 S1 finished\n") + "\n## Final report\n\nok\n")
        self.assertIn("internal IDs (S1)", self.close(g, ok=False))
        open(ov, "w", encoding="utf-8").write(
            "# Demo\n\n" + block.format("- 10:00 a part finished\n" * 60) + "\n## Final report\n\nok\n")
        self.assertIn("keep it to one screen", self.close(g, ok=False))
        open(ov, "w", encoding="utf-8").write(
            "# Demo\n\n" + block.format("- 10:00 the build finished\n") + "\n## Final report\n\nok\n")
        self.close(g, ok=True)

    def test_close_reports_known_ids(self):
        g = self.ready_goal()
        open(os.path.join(g, "overview.md"), "w", encoding="utf-8").write(
            "# Demo\n\n**Status:** Done\n\n## Final report\n\nC1 proven; server on localhost:8088 for Q4.\n")
        out = self.close(g, ok=False)
        self.assertIn("internal IDs (C1)", out)
        self.assertNotIn("file:line", out)


class Placeholders(CloseBase):
    def test_quoted_hh_mm_in_a_finding_is_fine(self):
        g = self.ready_goal()
        self.run_s("log.py", os.path.join(g, "log.md"), "F", "finding | template line reads `E1 HH:MM start` | t.md:1")
        self.assertIn("OK", self.close(g, ok=True))

    def test_template_line_flagged(self):
        g = self.ready_goal()
        with open(os.path.join(g, "log.md"), "a", encoding="utf-8") as f:
            f.write("E1 HH:MM start <goal type> from <input source>\n")
        self.assertIn("log.md still has template placeholders", self.close(g, ok=False))


class Metrics(CloseBase):
    def test_latest_metrics_line_for_the_slug(self):
        cc = load_cc()
        lessons = ("- 2026-01-01 demo build | steps 1 | tokens est S / ~40k\n"
                   "- 2026-01-02 demo-2 build | steps 1 | tokens est S / ~9k\n"
                   "- 2026-02-01 demo build | steps 3 | tokens est M / ~1.2M\n")
        self.assertEqual(cc.claimed_tokens(lessons, "demo"), ("1.2", "M"))
        self.assertIsNone(cc.claimed_tokens(lessons, "other"))

    def test_actual_time_across_days(self):
        cc = load_cc()
        start = datetime.datetime(2026, 1, 1, 22, 0)
        log = ("E1 22:00 start\nE2 23:50 wait agent\nE3 00:10 agent done\n"
               "-- 2026-01-03\nD1 09:00 go | tag: user\nE4 09:30 done\n")
        self.assertEqual(cc.actual_minutes(log, start), 2 * 1440 - 22 * 60 + 9 * 60 + 30)
        # 00:10 Jan 2 → 09:00 Jan 3 is one idle gap, not 8h50m
        self.assertEqual(cc.waiting_minutes(log, start), 1440 + 8 * 60 + 50)
        self.assertIsNone(cc.actual_minutes("", start))

    def test_metrics_line_uses_the_clock(self):
        g = self.ready_goal()
        p, log = self.plan(g), os.path.join(g, "log.md")
        started = datetime.datetime.strptime(re.search(r"started: (\S+ \S+)", self.read(p)).group(1), "%Y-%m-%d %H:%M")
        first = re.search(r"^E1 (\d\d:\d\d)", self.read(log), re.M).group(1)
        e1 = datetime.datetime.combine(started.date(), datetime.datetime.strptime(first, "%H:%M").time())
        nxt = e1 + datetime.timedelta(days=1, minutes=30)
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"-- {nxt:%Y-%m-%d}\nE99 {nxt:%H:%M} done\n")
        minutes = int((nxt - e1).total_seconds() // 60)
        self.assertIn(f"actual {minutes}m", self.close(g))

    def test_step_end_before_start_left_to_plan_set(self):
        g = self.ready_goal()
        p = self.plan(g)
        s = re.sub(r"^(\| S1 .*)$", lambda m: re.sub(r"\| \d\d:\d\d \| \d\d:\d\d \|", "| 23:50 | 00:20 |", m.group(1)),
                   self.read(p), flags=re.M)
        open(p, "w", encoding="utf-8").write(s)
        self.assertNotIn("before it starts", self.close(g))


class Archived(CloseBase):
    def test_archived_goal_is_checked_against_its_store(self):
        # <store>/.archive/<slug>: the store is the parent of .archive (profile.md, lessons.md live there), and an
        # archive made before .heartbeat was kept has none — no "Stop hook never ran" for it
        g = self.ready_goal()
        os.remove(os.path.join(g, ".heartbeat"))
        self.append_log(g, "E90 23:50 dispatch S1 — build", "E91 23:51 wait on S1", "E92 23:53 S1 done")
        os.makedirs(os.path.join(self.store, ".archive"))
        archived = os.path.join(self.store, ".archive", "demo")
        os.rename(g, archived)
        out = self.close(archived)
        self.assertNotIn("no profile.md in the store", out)
        self.assertNotIn(".heartbeat", out)
        self.assertNotIn("no metrics line", out)


class Tables(unittest.TestCase):
    def test_one_parser(self):
        sys.path.insert(0, S)
        import estimate
        plan = ("## Criteria\n\n| id | criterion | evidence |\n| -- | -- | -- |\n| C1 | works | ok |\n|  | blank | |\n"
                "## Steps\n\n| id | deps | est | status |\n| -- | -- | -- | -- |\n| S1 | — | 5m | done |\n| S2 | S1 | 10m |\n")
        self.assertEqual(estimate.table(plan, "Criteria"), (["id", "criterion", "evidence"], [["C1", "works", "ok"]]))
        self.assertEqual(estimate.steps_of(plan), [("S1", "—", "5m", "done"), ("S2", "S1", "10m", "")])
        self.assertEqual(estimate.table(plan, "Parked"), ([], []))
        self.assertFalse(hasattr(load_cc(), "table"))  # close-check reuses estimate's parser



class SpendDeadline(Base):
    """close-check.py measures spend inside the Stop hook's close-check budget: the hook passes
    MAMA_SPEND_DEADLINE (epoch seconds); run by hand or by plan-set it reads every transcript."""

    def goal_with_spend(self):
        g = self.new_goal()
        t = os.path.join(self.home, ".claude", "projects", "p", "sess-a.jsonl")
        os.makedirs(os.path.dirname(t), exist_ok=True)
        with open(t, "w", encoding="utf-8") as f:
            for n in range(20):
                f.write(json.dumps({"type": "assistant", "timestamp": utc(datetime.datetime.now()), "message": {
                    "id": f"m{n}", "usage": {"input_tokens": 100000, "output_tokens": 0}, "content": []}}) + "\n")
        return g, t

    def cached(self, g, t):
        with open(os.path.join(g, ".spend-cache.json"), encoding="utf-8") as f:
            return json.load(f)["files"][t]

    def close_check(self, g, **extra):
        env = self.env()
        env.pop("MAMA_SPEND_DEADLINE", None)
        env.update(extra)
        r = subprocess.run([sys.executable, os.path.join(S, "close-check.py"), g], capture_output=True, text=True, env=env)
        self.assertNotIn("Traceback", r.stderr)
        return r.stdout

    def test_hook_deadline_cuts_the_measure(self):
        g, t = self.goal_with_spend()
        with open(os.path.join(self.store, "lessons.md"), "w", encoding="utf-8") as f:
            f.write(f"- {datetime.date.today()} demo build | tokens est S / ~2000k\n")  # 20 x 100k: right
        out = self.close_check(g, MAMA_SPEND_DEADLINE="0")
        self.assertNotIn("but measured is", out)  # a sum cut short is not compared to the claim
        e = self.cached(g, t)
        self.assertTrue(e.get("cut"), e)
        self.assertLess(e["off"], os.path.getsize(t))

    def test_cut_measure_prints_a_partial_marker_only_under_the_hook(self):
        g, t = self.goal_with_spend()
        self.assertIn("PARTIAL: spend measure cut", self.close_check(g, MAMA_SPEND_DEADLINE="0"))
        os.remove(os.path.join(g, ".spend-cache.json"))
        self.assertNotIn("PARTIAL", self.close_check(g))  # by hand: read in full, output unchanged

    def test_budget_check_uses_its_own_measure(self):
        g, t = self.goal_with_spend()
        self.run_s("log.py", os.path.join(g, "log.md"), "E", "dispatch S1 — build")
        self.assertIn("budget: ~0k", self.read(self.plan(g)))  # the hook writes the header after close-check
        self.assertNotIn("no spend measured", self.close_check(g))  # measured 2000k: work was counted
        os.remove(os.path.join(g, ".spend-cache.json"))
        self.assertNotIn("no spend measured", self.close_check(g, MAMA_SPEND_DEADLINE="0"))  # cut: not judged
        os.remove(t)
        os.remove(os.path.join(g, ".spend-cache.json"))
        self.assertIn("no spend measured", self.close_check(g))  # measured nothing though work ran

    def run_in_process(self, g, cc=None, **extra):
        """Run close-check's main() in this process (HOME the test's), returning its stdout."""
        import contextlib, io
        from unittest import mock
        def drop_script_modules():  # activity.py fixes its path from HOME at import: re-import per HOME
            for name, m in list(sys.modules.items()):
                if os.path.dirname(os.path.abspath(getattr(m, "__file__", None) or "/")) == os.path.abspath(S):
                    del sys.modules[name]

        self.addCleanup(drop_script_modules)
        cc = cc or load_cc()
        env = self.env()
        env.pop("MAMA_SPEND_DEADLINE", None)
        env.update(extra)
        out = io.StringIO()
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(sys, "argv", ["close-check.py", g]), \
                contextlib.redirect_stdout(out):
            drop_script_modules()
            try:
                cc.main()
            except SystemExit:
                pass
        return cc, out.getvalue()

    def gits_seen(self, g, timeout=False, **extra):
        """Run close-check in process on a goal with a branch, recording each git call's timeout."""
        from unittest import mock
        self.run_s("plan-set.py", self.plan(g), "--header", "base=main", "branch=feat/x")
        real_run, gits = subprocess.run, []

        def run(cmd, **k):
            if cmd and cmd[0] == "git":
                gits.append(k.get("timeout"))
                if timeout:
                    raise subprocess.TimeoutExpired(cmd, k.get("timeout"))
            return real_run(cmd, **k)

        with mock.patch.object(subprocess, "run", run):
            _, out = self.run_in_process(g, **extra)
        return gits, out

    def test_hook_run_makes_no_git_calls(self):
        """The Stop hook's run (MAMA_SPEND_DEADLINE set) skips the commit checks: plan-set's run at
        status=done checks them in full, so slow git can't block a finished goal."""
        g, t = self.goal_with_spend()
        gits, out = self.gits_seen(g, MAMA_SPEND_DEADLINE=str(time.time() + 30))
        self.assertEqual(gits, [])
        self.assertNotIn("commits", out)
        self.assertIn("~2000k", out)  # the measure still ran

    def test_by_hand_git_waits_10s_and_a_timeout_reports_nothing(self):
        g, t = self.goal_with_spend()
        gits, out = self.gits_seen(g, timeout=True)
        self.assertTrue(gits)
        self.assertEqual(set(gits), {10})
        self.assertNotIn("commits", out)
        self.assertIn("METRICS:", out)

    def test_no_spend_message_names_the_measure(self):
        g, t = self.goal_with_spend()
        self.run_s("log.py", os.path.join(g, "log.md"), "E", "dispatch S1 — build")
        self.run_s("plan-set.py", self.plan(g), "--header", "budget=~50k / S")
        os.remove(t)
        out = self.close_check(g)
        self.assertIn("no spend measured though work ran", out)
        self.assertNotIn("budget still ~0k", out)

    def test_by_hand_reads_it_all(self):
        g, t = self.goal_with_spend()
        self.close_check(g)
        e = self.cached(g, t)
        self.assertFalse(e.get("cut"), e)
        self.assertEqual(e["off"], os.path.getsize(t))
        self.close_check(g, MAMA_SPEND_DEADLINE="soon")  # unreadable: as by hand
        self.assertEqual(self.cached(g, t)["off"], os.path.getsize(t))


if __name__ == "__main__":
    import warnings
    warnings.simplefilter("ignore", ResourceWarning)
    unittest.main(verbosity=1, warnings="ignore")
