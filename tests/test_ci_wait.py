#!/usr/bin/env python3
"""ci-wait.py: waits for the CI runs on a pushed commit and logs green / red / pending / none.
A fake `gh` on PATH plays GitHub. Run: python3 tests/test_ci_wait.py
"""
import json
import os
import re
import stat
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import S, Base  # noqa: E402

FAKE_GH = """#!{py}
import json, os, sys
calls = os.environ["FAKE_GH_STATE"]
answers = json.load(open(calls))
if sys.argv[1:3] == ["workflow", "list"]:
    print(json.dumps(answers.get("workflows", [{{"name": "CI", "state": "active", "path": ".github/workflows/ci.yml"}}])))
    sys.exit(0)
n = len(answers["seen"])
answers["seen"].append(sys.argv[1:])
json.dump(answers, open(calls, "w"))
replies = answers["replies"]
reply = replies[min(n, len(replies) - 1)]
if isinstance(reply, str):
    sys.stderr.write(reply + "\\n")
    sys.exit(1)
print(json.dumps(reply))
"""


def run(name, status="completed", conclusion="success", at="2026-11-20T10:00:00Z", id=1):
    return {"databaseId": id, "workflowName": name, "status": status, "conclusion": conclusion,
            "url": f"https://gh/{name}", "createdAt": at}


@unittest.skipIf(os.name == "nt", "the fake gh is a shebang script")
class CIWait(Base):
    def wait(self, replies, *extra, gh=True, workflows=None):
        env = self.fake_env(replies, gh, workflows)
        r = subprocess.run([sys.executable, os.path.join(S, "ci-wait.py"), self.repo, "abc1234def", *extra],
                           capture_output=True, text=True, env=env)
        self.seen = json.load(open(env["FAKE_GH_STATE"]))["seen"]
        return r.returncode, r.stdout.strip()

    def fake_env(self, replies, gh=True, workflows=None):
        bin_ = os.path.join(self.tmp, "bin" if gh else "bin-empty")
        os.makedirs(bin_, exist_ok=True)
        state = os.path.join(self.tmp, "gh.json")
        with open(state, "w") as f:
            json.dump(dict({"replies": replies, "seen": []}, **({"workflows": workflows} if workflows is not None else {})), f)
        if gh:
            path = os.path.join(bin_, "gh")
            with open(path, "w") as f:
                f.write(FAKE_GH.format(py=sys.executable))
            os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        env = self.env()
        env.update(PATH=bin_ + os.pathsep + env.get("PATH", "") if gh else bin_,  # no gh: nothing else on PATH
                   FAKE_GH_STATE=state, MAMA_CI_POLL="0", MAMA_CI_APPEAR="0")
        return env

    def test_waits_until_every_run_finishes_then_green(self):
        code, out = self.wait([[run("test", "in_progress", None)], [run("test"), run("lint", "queued", None)],
                               [run("test"), run("lint", conclusion="skipped")]])
        self.assertEqual((code, out), (0, "ci abc1234de: green — 2 runs"))
        self.assertEqual(len(self.seen), 3)
        self.assertIn("--commit", self.seen[0])

    def test_a_short_hash_is_asked_for_in_full(self):
        full = self.commit_with_workflows({"ci.yml": "name: CI\non: push\n"})
        flows = [{"name": "CI", "state": "active", "path": ".github/workflows/ci.yml"}]
        self.assertEqual(self.wait_on(full[:7], [[run("CI")]], flows), (0, f"ci {full[:7]}: green — 1 run"))
        seen = json.load(open(os.path.join(self.tmp, "gh.json")))["seen"]
        self.assertEqual(seen[0][seen[0].index("--commit") + 1], full)

    def test_red_names_each_failed_workflow(self):
        code, out = self.wait([[run("test", conclusion="failure"), run("lint"), run("e2e", conclusion="cancelled")]], "--no-rerun")
        self.assertEqual(code, 1)
        self.assertEqual(out, "ci abc1234de: red — test (failure) https://gh/test; e2e (cancelled) https://gh/e2e")

    def test_close_check_regex_matches_every_line_form(self):
        rx = re.compile(r"^E\d+ \S+ ci (?:\S+: )?(green|red|pending|none)\b(.*)$")
        for line, kind in [("ci abc: green — 1 run", "green"), ("ci abc: green (flaky: test) — 1 run", "green"),
                           ("ci abc: red — t (failure) u (also red on main as of 2026-11-20) (red again after a rerun)", "red"),
                           ("ci abc: pending — 1 of 1 runs still running after 0m", "pending"), ("ci none: gh not installed", "none")]:
            self.assertEqual(rx.match("E1 10:00 " + line).group(1), kind)

    def rerun_calls(self):
        return [c for c in self.seen if c[:2] == ["run", "rerun"]]

    def test_red_then_green_after_one_rerun_is_flaky(self):
        code, out = self.wait([[run("test", conclusion="failure", id=7), run("lint")], {}, [run("test", id=7), run("lint")]])
        self.assertEqual((code, out), (0, "ci abc1234de: green (flaky: test) — 2 runs"))
        self.assertEqual(self.rerun_calls(), [["run", "rerun", "7", "--failed"]])

    def test_red_again_after_the_rerun_is_reported_with_base_notes(self):
        red = [run("test", conclusion="failure", id=7)]
        code, out = self.wait([red, {}, red, [{"conclusion": "failure", "createdAt": "2026-11-18T09:00:00Z"}]], "--base", "main")
        self.assertEqual(code, 1)
        self.assertEqual(out, "ci abc1234de: red — test (failure) https://gh/test (also red on main as of 2026-11-18) (red again after a rerun)")
        self.assertEqual(len(self.rerun_calls()), 1)
        base = [c for c in self.seen if "--branch" in c]
        self.assertEqual(len(base), 1)
        self.assertEqual(base[0][base[0].index("--workflow") + 1], "test")

    def test_base_green_and_unknown(self):
        red = [run("test", conclusion="failure"), run("e2e", conclusion="failure")]
        code, out = self.wait([red, [{"conclusion": "success", "createdAt": "2026-11-18T09:00:00Z"}], []],
                              "--base", "main", "--no-rerun")
        self.assertEqual(out, "ci abc1234de: red — test (failure) https://gh/test (green on main); e2e (failure) https://gh/e2e")
        code, out = self.wait([red[:1], "gh: boom"], "--base", "main", "--no-rerun")
        self.assertEqual(out, "ci abc1234de: red — test (failure) https://gh/test")

    def test_no_rerun_makes_no_rerun_call(self):
        code, out = self.wait([[run("test", conclusion="failure")]], "--no-rerun")
        self.assertEqual(code, 1)
        self.assertNotIn("again", out)
        self.assertEqual(self.rerun_calls(), [])

    def test_a_refused_rerun_reports_red_as_today(self):
        code, out = self.wait([[run("test", conclusion="failure")], "HTTP 403: not allowed"])
        self.assertEqual((code, out), (1, "ci abc1234de: red — test (failure) https://gh/test"))
        self.assertEqual(len(self.rerun_calls()), 1)

    def test_a_rerun_replaces_the_older_result(self):
        code, out = self.wait([[run("test", conclusion="failure", at="2026-11-20T10:00:00Z"),
                                run("test", at="2026-11-20T10:05:00Z")]])
        self.assertEqual((code, out), (0, "ci abc1234de: green — 1 run"))

    def test_none_when_no_run_starts_or_gh_cant_answer(self):
        self.assertEqual(self.wait([[]]), (0, "ci none: no CI run started for abc1234de within 0s"))
        self.assertEqual(self.wait(["To get started with GitHub CLI, please run:  gh auth login"]),
                         (0, "ci none: gh: To get started with GitHub CLI, please run:  gh auth login"))
        self.assertEqual(self.wait([[]], gh=False), (0, "ci none: gh not installed"))

    def test_ci_switched_off_answers_at_once(self):
        off = [{"name": "CI", "state": "disabled_manually", "path": ".github/workflows/ci.yml"},
               {"name": "Release", "state": "disabled_inactivity", "path": ".github/workflows/release.yml"}]
        self.assertEqual(self.wait([[run("test", "in_progress", None)]], workflows=off),
                         (0, "ci none: no active workflow runs on a push or PR (off: CI, Release)"))
        self.assertEqual(self.seen, [])  # no run was waited for
        self.assertEqual(self.wait([[run("test")]], workflows=[]), (0, "ci none: the repo has no CI workflows"))

    def commit_with_workflows(self, files):
        """A commit holding these workflow files; its full hash."""
        for name, text in files.items():
            path = os.path.join(self.repo, ".github", "workflows", name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(text)
        git = ["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-q", "-m", "wf"], check=True)
        return subprocess.run(git + ["rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()

    def wait_on(self, sha, replies, workflows):
        env = self.fake_env(replies, True, workflows)
        r = subprocess.run([sys.executable, os.path.join(S, "ci-wait.py"), self.repo, sha],
                           capture_output=True, text=True, env=env)
        return r.returncode, r.stdout.strip()

    def test_only_workflows_a_push_starts_are_waited_for(self):
        sha = self.commit_with_workflows({
            "manual.yml": "name: Manual\non:\n  workflow_dispatch:\n",
            "nightly.yml": "name: Nightly\non: [schedule]\n",
            "ci.yml": "name: CI\n'on':\n  pull_request:\n  push:\n    branches: [main]\n"})
        flows = [{"name": "Manual", "state": "active", "path": ".github/workflows/manual.yml"},
                 {"name": "Nightly", "state": "active", "path": ".github/workflows/nightly.yml"},
                 {"name": "Gone", "state": "active", "path": ".github/workflows/gone.yml"},  # not in this commit
                 {"name": "Dependabot", "state": "active", "path": "dynamic/dependabot/updates"},
                 {"name": "CI", "state": "disabled_manually", "path": ".github/workflows/ci.yml"}]
        self.assertEqual(self.wait_on(sha[:7], [[run("CI")]], flows),
                         (0, "ci none: no active workflow runs on a push or PR (off: CI)"))
        flows[-1]["state"] = "active"  # CI on: it runs on a PR, so it's waited for
        self.assertEqual(self.wait_on(sha[:7], [[run("CI")]], flows), (0, f"ci {sha[:7]}: green — 1 run"))

    def test_an_old_run_of_a_workflow_now_off_doesnt_count(self):
        flows = [{"name": "CI", "state": "active", "path": ".github/workflows/ci.yml"},
                 {"name": "Deploy", "state": "disabled_manually", "path": ".github/workflows/deploy.yml"}]
        self.assertEqual(self.wait([[run("CI"), run("Deploy", conclusion="cancelled")]], workflows=flows),
                         (0, "ci abc1234de: green — 1 run"))

    def test_pending_after_the_timeout(self):
        code, out = self.wait([[run("test", "in_progress", None)]], "--timeout", "0")
        self.assertEqual(code, 3)
        self.assertEqual(out, "ci abc1234de: pending — 1 of 1 runs still running after 0m")

    def test_log_writes_the_line_close_check_reads(self):
        g = self.new_goal()
        log = os.path.join(g, "log.md")
        self.wait([[run("test")]], "--log", log)
        self.assertRegex(self.read(log).splitlines()[-1], r"^E\d+ \d\d:\d\d ci abc1234de: green — 1 run$")


if __name__ == "__main__":
    unittest.main()
