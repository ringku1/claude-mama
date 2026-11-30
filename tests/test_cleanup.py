"""cleanup.py (`/mama done`): a closed goal's worktrees, branches and folder are cleaned up, and only
work that is safe elsewhere is deleted. Run: python3 tests/test_cleanup.py"""
import os
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import Base  # noqa: E402

FAKE_GH = """#!{py}
print("OPEN 7")
"""


class Cleanup(Base):
    def setUp(self):
        super().setUp()
        self.origin = os.path.join(self.tmp, "origin.git")
        subprocess.run(["git", "init", "-q", "--bare", self.origin], check=True)
        self.git("checkout", "-q", "-b", "main")
        self.commit(self.repo, "readme")
        self.git("remote", "add", "origin", self.origin)
        self.git("push", "-q", "-u", "origin", "main")
        self.git("remote", "set-head", "origin", "main")

    def git(self, *args, cwd=None, ok=True):
        r = subprocess.run(["git", "-C", cwd or self.repo, "-c", "user.name=t", "-c", "user.email=t@t", *args],
                           capture_output=True, text=True)
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def commit(self, where, name):
        with open(os.path.join(where, name), "w") as f:
            f.write(name)
        self.git("add", name, cwd=where)
        self.git("commit", "-q", "-m", name, cwd=where)

    def worktree(self, name, branch, push=True):
        path = os.path.join(self.repo, ".claude", "worktrees", name)
        self.git("worktree", "add", "-q", path, "-b", branch)
        self.commit(path, name)
        if push:
            self.git("push", "-q", "-u", "origin", branch, cwd=path)
        return path

    def goal(self, slug="demo", status="done", branch="—", worktree="—"):
        g = self.new_goal(slug)
        p = self.plan(g)
        s = self.read(p).replace("status: planning", f"status: {status}")
        s = re.sub(r"(?m)^(base: )[^|\n]*", r"\g<1>main ", s)
        s = re.sub(r"branch: [^|\n]*", lambda m: f"branch: {branch} ", s, count=1)
        s = re.sub(r"worktree: [^|\n]*", lambda m: f"worktree: {worktree} ", s, count=1)
        open(p, "w", encoding="utf-8").write(s)
        return g

    def clean(self, slug="demo", *extra, ok=True, env=None):
        r = subprocess.run([sys.executable, os.path.join(self.skill_scripts(), "cleanup.py"), self.store, slug, *extra],
                           capture_output=True, text=True, env=env or self.env())
        (self.assertEqual if ok else self.assertNotEqual)(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stdout

    def skill_scripts(self):
        from helpers import S
        return S

    def on_origin(self, branch):
        return bool(self.git("ls-remote", "--heads", "origin", branch))

    def local(self, branch):
        return bool(self.git("branch", "--list", branch))

    def test_an_open_goal_is_refused(self):
        self.goal(status="waiting")
        out = self.clean(ok=False)
        self.assertIn("REFUSED", out)
        self.assertTrue(os.path.isdir(os.path.join(self.store, "demo")))

    def test_a_merged_goal_is_cleaned_and_archived(self):
        wt = self.worktree("mama-demo", "feat/x")
        self.goal(branch="feat/x", worktree=".claude/worktrees/mama-demo")
        for dot in (".heartbeat", ".spend-cache.json", ".last-block"):
            open(os.path.join(self.store, "demo", dot), "w").close()
        self.git("merge", "-q", "feat/x")
        self.git("push", "-q", "origin", "main")
        out = self.clean()
        self.assertFalse(os.path.exists(wt))
        self.assertFalse(self.local("feat/x"))
        self.assertFalse(self.on_origin("feat/x"))
        self.assertIn("delete branch feat/x on origin (merged)", out)
        archived = os.path.join(self.store, ".archive", "demo")
        self.assertFalse(os.path.exists(os.path.join(self.store, "demo")))
        self.assertTrue(os.path.isfile(os.path.join(archived, "plan.md")))
        self.assertRegex(self.read(os.path.join(archived, "log.md")), r"(?m)^E\d+ \d\d:\d\d cleaned: 3 removed")
        self.assertEqual([n for n in os.listdir(archived) if n.startswith(".")], [".heartbeat"])  # caches go; close-check reads it
        self.assertTrue(self.on_origin("main"))  # the base stays
        self.assertNotIn("demo", self.run_s("list.py", self.store))

    def test_unsafe_work_is_kept_and_a_rerun_finishes_it(self):
        dirty = self.worktree("mama-demo-1", "fix/a")
        with open(os.path.join(dirty, "mama-demo-1"), "a") as f:
            f.write(" edited")
        unpushed = self.worktree("mama-demo-2", "fix/b", push=False)
        open_pr = self.worktree("mama-demo-3", "fix/c")
        other = self.worktree("mama-demo-extra-1", "fix/other")  # goal demo-extra's, not demo's
        self.goal("demo-extra", status="running")
        self.goal(branch="per card: fix/qa-<n>")
        out = self.clean()
        self.assertTrue(os.path.isdir(dirty))
        self.assertIn("1 uncommitted change(s)", out)
        self.assertTrue(os.path.isdir(unpushed))
        self.assertIn("1 commit(s) not on any remote", out)
        self.assertFalse(os.path.exists(open_pr))
        self.assertFalse(self.local("fix/c"))
        self.assertTrue(self.on_origin("fix/c"))  # pushed, not merged: kept on origin
        self.assertIn("kept branch fix/c on origin — not merged", out)
        self.assertTrue(os.path.isdir(other))
        self.assertTrue(os.path.isdir(os.path.join(self.store, ".archive", "demo")))
        # the user commits and pushes the rest: a rerun cleans the archived goal in place
        self.git("checkout", "-q", "--", ".", cwd=dirty)
        self.git("push", "-q", "-u", "origin", "fix/b", cwd=unpushed)
        out = self.clean()
        self.assertFalse(os.path.exists(dirty))
        self.assertFalse(os.path.exists(unpushed))
        self.assertIn("goal folder at " + os.path.join(self.store, ".archive", "demo"), out)

    def test_a_dry_run_changes_nothing(self):
        wt = self.worktree("mama-demo", "feat/x")
        self.goal(branch="feat/x")
        out = self.clean("demo", "--dry-run")
        self.assertIn("would remove worktree", out)
        self.assertIn("would delete local branch feat/x", out)
        self.assertTrue(os.path.isdir(wt))
        self.assertTrue(self.local("feat/x"))
        self.assertTrue(os.path.isdir(os.path.join(self.store, "demo")))

    def test_the_base_and_named_branches_in_other_places(self):
        self.goal(branch="main")
        side = self.worktree("side", "fix/side")  # not named after the goal: only cleaned when passed
        self.git("worktree", "remove", side)
        out = self.clean("demo", "--branch", "fix/side")
        self.assertIn("kept branch main — the base or default branch", out)
        self.assertTrue(self.local("main"))
        self.assertFalse(self.local("fix/side"))

    def test_a_branch_an_open_goal_names_is_kept(self):
        self.worktree("mama-demo", "feat/shared")
        self.goal("later", status="waiting", branch="feat/shared")
        self.goal(branch="feat/shared")
        out = self.clean()
        self.assertIn("kept branch feat/shared — open goal later names it", out)
        self.assertTrue(self.local("feat/shared"))

    def test_a_bare_main_checkout_still_finds_the_first_worktree(self):
        wt = self.worktree("mama-demo", "feat/x")
        self.goal(branch="feat/x")
        self.git("config", "core.bare", "true")
        self.clean()
        self.assertFalse(os.path.exists(wt))

    def test_archive_only_touches_no_worktree_or_branch(self):
        wt = self.worktree("mama-demo", "feat/x")
        self.goal(branch="feat/x")
        out = self.clean("demo", "--archive-only")
        self.assertTrue(os.path.isdir(wt))
        self.assertTrue(self.local("feat/x"))
        self.assertIn("0 removed or deleted, 0 kept", out)
        self.assertTrue(os.path.isdir(os.path.join(self.store, ".archive", "demo")))

    @unittest.skipIf(os.name == "nt", "the fake gh is a shebang script")
    def test_an_open_pr_keeps_its_branch_on_origin(self):
        self.worktree("mama-demo", "feat/x")
        self.goal(branch="feat/x")
        self.git("merge", "-q", "feat/x")
        self.git("push", "-q", "origin", "main")
        bin_ = os.path.join(self.tmp, "bin")
        os.makedirs(bin_)
        gh = os.path.join(bin_, "gh")
        with open(gh, "w") as f:
            f.write(FAKE_GH.format(py=sys.executable))
        os.chmod(gh, 0o755)
        env = self.env()
        env["PATH"] = bin_ + os.pathsep + env.get("PATH", "")
        out = self.clean(env=env)
        self.assertIn("kept branch feat/x on origin — PR #7 open", out)
        self.assertTrue(self.on_origin("feat/x"))

    def fake_gh(self, state):
        """A gh on PATH whose `pr view` says state and whose `pr list` finds nothing."""
        bin_ = tempfile.mkdtemp(dir=self.tmp)
        gh = os.path.join(bin_, "gh")
        with open(gh, "w") as f:
            f.write(f"#!{sys.executable}\nimport json, sys\n"
                    f"if 'view' in sys.argv:\n    print(json.dumps({{'state': {state!r}, 'mergedAt': None}}))\n")
        os.chmod(gh, 0o755)
        env = self.env()
        env["PATH"] = bin_ + os.pathsep + env.get("PATH", "")
        return env

    def pr_goal(self):
        g = self.goal()
        url = "https://github.com/o/r/pull/12"
        s = self.read(self.plan(g))
        s = re.sub(r"(?m)^(.*?)\bpr: [^|\n]*", lambda m: m.group(1) + f"pr: {url} ", s, count=1)
        open(self.plan(g), "w", encoding="utf-8").write(s)
        self.assertIn(f"pr: {url}", self.read(self.plan(g)))
        return g, url

    @unittest.skipIf(os.name == "nt", "the fake gh is a shebang script")
    def test_an_open_pr_waits_for_the_merge(self):
        g, url = self.pr_goal()
        out = self.clean(ok=False, env=self.fake_gh("OPEN"))
        self.assertIn(f"REFUSED: PR still open ({url}) — run `/mama done` again after it merges", out)
        self.assertTrue(os.path.isfile(self.plan(g)))  # nothing archived
        self.assertNotIn("cleaned", self.read(os.path.join(g, "log.md")))
        self.clean("demo", "--pr-open", env=self.fake_gh("OPEN"))  # the user said archive anyway
        self.assertTrue(os.path.isdir(os.path.join(self.store, ".archive", "demo")))

    @unittest.skipIf(os.name == "nt", "the fake gh is a shebang script")
    def test_a_merged_pr_is_cleaned(self):
        self.pr_goal()
        self.clean(env=self.fake_gh("MERGED"))
        self.assertTrue(os.path.isdir(os.path.join(self.store, ".archive", "demo")))


if __name__ == "__main__":
    unittest.main()
