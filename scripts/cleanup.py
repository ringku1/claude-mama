#!/usr/bin/env python3
"""Clean up what a finished goal left behind (`/mama done`, rules/delivery.md → Done).

Usage:
  cleanup.py <store> <slug> [--dry-run] [--archive-only] [--pr-open] [--worktree <path>]... [--branch [<repo>:]<name>]...

Refuses a goal that isn't closed (status done or aborted): close it first. Refuses a done goal whose PR
(header `pr:` and `E pr <url>` lines; `gh pr view`) is still open: its after-merge duties (card move,
comment, branch delete) wait for the merge — run it again then; --pr-open archives anyway (only when the
user says so). gh missing or unsure: not refused. Then, deleting only work that is safe elsewhere:
- worktrees: the goal's (`<main checkout>/.claude/worktrees/mama-<slug>`, `…-<n>` per card, `….S<n>` per
  step), the header's `worktree:` paths and each --worktree; never a main checkout. Removed with
  `git worktree remove` (never forced) only when clean and every commit is on a remote; else kept.
- branches: those the removed worktrees had checked out, the header's `branch:` (one name) with its
  `<branch>-S<n>` step branches, and each --branch (`<repo>:` for another repo). After one
  `git fetch --prune origin` per repo: the local branch is deleted when every commit is on a remote;
  the branch on origin is deleted only when merged (its PR merged, or it is in origin/<base>), never
  while its PR is open. Never the base, the default branch, main/master, a checked-out branch or one
  an open goal of the store names in its plan.md or log.md.
- the goal folder: logs `E cleaned: …`, then moves to `<store>/.archive/<slug>/` (a taken name gets
  `-2`, `-3`…) without its dot-files (caches, locks; .heartbeat stays). A goal already there is cleaned in place.
--dry-run prints what would happen and changes nothing (it still fetches). --archive-only touches no
worktree or branch: it only logs and moves the folder.
Prints one line per item (removed / deleted / kept — why) and a summary line. Exit 2 on a refusal.
"""
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import log as mama_log  # noqa: E402

CLOSED = ("done", "aborted")
ENV = dict(os.environ, GIT_TERMINAL_PROMPT="0")


def canon(path):
    """One spelling per folder (macOS /private/var, Windows short names, case), for comparing paths."""
    return os.path.normcase(os.path.realpath(path))


def git(repo, *args):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, env=ENV)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def out(repo, *args):
    code, o, _ = git(repo, *args)
    return o if code == 0 else None


def header(goal_dir):
    with open(os.path.join(goal_dir, "plan.md"), encoding="utf-8") as f:
        head = f.read().split("\n## ")[0]
    return {k.strip(): v.strip() for k, v in re.findall(r"(\w[\w ]*?): ([^|\n]*)", head)}


def worktrees(repo):
    """[(path, branch or None)] of every worktree of repo's repository, main checkout first."""
    text = out(repo, "worktree", "list", "--porcelain") or ""
    rows = []
    for block in text.split("\n\n"):
        path = re.search(r"^worktree (.+)$", block, re.M)
        if not path or re.search(r"^bare$", block, re.M):
            continue
        branch = re.search(r"^branch refs/heads/(.+)$", block, re.M)
        rows.append((os.path.normpath(path.group(1)), branch.group(1) if branch else None))
    return rows


def repo_of(path):
    """The main checkout of the repository a worktree belongs to, or None (not a linked worktree)."""
    def where(flag):  # git < 2.31 has no --path-format: resolve its relative answer from the path
        found = out(path, "rev-parse", "--path-format=absolute", flag)
        if found is None:
            found = out(path, "rev-parse", flag)
            found = os.path.join(path, found) if found else None
        return found
    common, gitdir = where("--git-common-dir"), where("--git-dir")
    if not common or not gitdir or os.path.normpath(common) == os.path.normpath(gitdir):
        return None
    return os.path.dirname(os.path.normpath(common))


def name_pattern(slug):
    return re.compile(rf"^mama-{re.escape(slug)}(?:-\d+)?(?:\.S\d+)?$")


def find_worktrees(main, slug, head, extra, other_slugs):
    found = []
    own, longer = name_pattern(slug), [name_pattern(s) for s in other_slugs if len(s) > len(slug)]
    for path, _ in worktrees(main):
        if canon(path) == canon(main):
            continue
        name = os.path.basename(path)
        if own.match(name) and not any(p.match(name) for p in longer):
            found.append(path)
    for tok in re.split(r"[;\s]+", head.get("worktree", "")) + list(extra):
        if "/" not in tok and "\\" not in tok or "<" in tok:
            continue
        p = os.path.normpath(os.path.join(main, os.path.expanduser(tok)))
        if os.path.isdir(p) and canon(p) not in {canon(f) for f in found} and repo_of(p):
            found.append(p)
    return found


def default_branch(repo):
    ref = out(repo, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
    return ref.split("/", 1)[1] if ref and "/" in ref else None


def not_pushed(repo, ref):
    n = out(repo, "rev-list", "--count", ref, "--not", "--remotes")
    return int(n) if n and n.isdigit() else None


def pr_state(repo, branch):
    """'OPEN' (#n), 'MERGED' (#n) or None, from gh; None when gh can't tell."""
    try:
        r = subprocess.run(["gh", "pr", "list", "--head", branch, "--state", "all", "--json", "number,state",
                            "--jq", '.[] | "\\(.state) \\(.number)"'], cwd=repo, capture_output=True, text=True,
                           timeout=30, env=ENV)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    rows = [ln.split() for ln in r.stdout.split("\n") if ln.strip()]
    for want in ("OPEN", "MERGED"):
        for row in rows:
            if row[0] == want:
                return f"{want} #{row[1]}"
    return None


PR_URL = re.compile(r"https://github\.com/[^/\s]+/[^/\s]+/pull/\d+")


def goal_prs(goal_dir, head):
    """The goal's PR links: the header's `pr:` and each `E pr <url>` log line."""
    try:
        with open(os.path.join(goal_dir, "log.md"), encoding="utf-8", errors="replace") as f:
            log = f.read()
    except OSError:
        log = ""
    lines = [head.get("pr", "")] + re.findall(r"^E\d+ \S+ pr (.*)$", log, re.M)
    return list(dict.fromkeys(u for text in lines for u in PR_URL.findall(text)))


def pr_view(repo, url):
    """The PR's state from `gh pr view` ('OPEN', 'MERGED', 'CLOSED'), or None when gh can't tell."""
    try:
        r = subprocess.run(["gh", "pr", "view", url, "--json", "state,mergedAt"], cwd=repo, capture_output=True,
                           text=True, timeout=30, env=ENV)
        state = json.loads(r.stdout).get("state") if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError, AttributeError):
        return None
    return state if isinstance(state, str) else None


class Run:
    def __init__(self, dry):
        self.dry, self.lines, self.done, self.kept, self.removed = dry, [], [], [], set()

    def did(self, text):
        self.done.append(text)
        self.lines.append(("would " if self.dry else "") + text)

    def keep(self, text):
        self.kept.append(text)
        self.lines.append("kept " + text)


def clean_worktree(run, path, branches):
    repo = repo_of(path)
    if not repo:
        return
    branch = out(path, "symbolic-ref", "-q", "--short", "HEAD")
    status = out(path, "status", "--porcelain")
    if status is None:
        return run.keep(f"worktree {path} — git can't read it")
    if status:
        return run.keep(f"worktree {path} — {len(status.splitlines())} uncommitted change(s)")
    ahead = not_pushed(path, "HEAD")
    if ahead:
        return run.keep(f"worktree {path} — {ahead} commit(s) not on any remote")
    if not run.dry:
        code, _, err = git(repo, "worktree", "remove", path)
        if code != 0:
            return run.keep(f"worktree {path} — {err.splitlines()[-1] if err else 'remove failed'}")
    run.did(f"remove worktree {path}")
    run.removed.add(canon(path))
    if branch:
        branches.append((repo, branch))


def clean_branch(run, repo, branch, base, fetched):
    label = f"{branch}" + ("" if canon(repo) == canon(run.main) else f" ({repo})")
    protected = {base, default_branch(repo), "main", "master"}
    if branch in protected:
        return run.keep(f"branch {label} — the base or default branch")
    users = [s for s, text in run.open_goals if re.search(rf"(?<![\w/.-]){re.escape(branch)}(?![\w/.-])", text)]
    if users:
        return run.keep(f"branch {label} — open goal {', '.join(users)} names it")
    if branch in {b for p, b in worktrees(repo) if canon(p) not in run.removed}:  # a dry run's too
        return run.keep(f"branch {label} — checked out in a worktree")
    if out(repo, "rev-parse", "--verify", "-q", f"refs/heads/{branch}") is not None:
        ahead = not_pushed(repo, f"refs/heads/{branch}")
        if ahead is None or ahead:
            return run.keep(f"branch {label} — {ahead or 'its'} commit(s) not on any remote")
        if not run.dry:
            code, _, err = git(repo, "branch", "-D", branch)
            if code != 0:
                return run.keep(f"branch {label} — {err or 'delete failed'}")
        run.did(f"delete local branch {label}")
    if not fetched:
        return run.keep(f"branch {label} on origin — fetch failed, merge state unknown")
    if out(repo, "rev-parse", "--verify", "-q", f"refs/remotes/origin/{branch}") is None:
        return
    pr = pr_state(repo, branch)
    if pr and pr.startswith("OPEN"):
        return run.keep(f"branch {label} on origin — PR {pr.split()[1]} open")
    merged = (pr or "").startswith("MERGED") or (
        base and git(repo, "merge-base", "--is-ancestor", f"origin/{branch}", f"origin/{base}")[0] == 0)
    if not merged:
        return run.keep(f"branch {label} on origin — not merged")
    if not run.dry:
        code, _, err = git(repo, "push", "-q", "origin", "--delete", branch)
        if code != 0:
            return run.keep(f"branch {label} on origin — {err.splitlines()[-1] if err else 'delete failed'}")
    run.did(f"delete branch {label} on origin (merged{', PR ' + pr.split()[1] if pr else ''})")


def open_goal_texts(store, slug):
    """[(slug, plan.md + log.md text)] of the store's other open goals: a branch they name stays."""
    found = []
    for s in sorted(os.listdir(store)):
        d = os.path.join(store, s)
        if s == slug or s.startswith(".") or not os.path.isfile(os.path.join(d, "plan.md")):
            continue
        if header(d).get("status", "?") in CLOSED:
            continue
        text = ""
        for name in ("plan.md", "log.md"):
            try:
                with open(os.path.join(d, name), encoding="utf-8", errors="replace") as f:
                    text += f.read()
            except OSError:
                pass
        found.append((s, text))
    return found


def archive(store, goal_dir, slug):
    root = os.path.join(store, ".archive")
    os.makedirs(root, exist_ok=True)
    dest, n = os.path.join(root, slug), 2
    while os.path.exists(dest):
        dest, n = os.path.join(root, f"{slug}-{n}"), n + 1
    shutil.move(goal_dir, dest)
    for name in os.listdir(dest):
        p = os.path.join(dest, name)
        if name.startswith(".") and name != ".heartbeat" and os.path.isfile(p):  # close-check reads .heartbeat
            os.remove(p)
    return dest


def parse(argv):
    args, dry, only, pr_open, wts, brs, i = [], False, False, False, [], [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--dry-run":
            dry = True
        elif a == "--archive-only":
            only = True
        elif a == "--pr-open":
            pr_open = True
        elif a in ("--worktree", "--branch") and i + 1 < len(argv):
            (wts if a == "--worktree" else brs).append(argv[i + 1])
            i += 1
        elif a.startswith("--"):
            sys.exit(f"unknown option {a}\n{__doc__}")
        else:
            args.append(a)
        i += 1
    if len(args) != 2:
        sys.exit(__doc__)
    return args[0], args[1], dry, only, pr_open, wts, brs


def main():
    store, slug, dry, only, pr_open, extra_wts, extra_brs = parse(sys.argv[1:])
    store = os.path.abspath(store)
    goal_dir, archived = os.path.join(store, slug), False
    if not os.path.isfile(os.path.join(goal_dir, "plan.md")):
        goal_dir, archived = os.path.join(store, ".archive", slug), True
    if not os.path.isfile(os.path.join(goal_dir, "plan.md")):
        sys.exit(f"no goal '{slug}' in {store}")
    head = header(goal_dir)
    status = head.get("status", "?")
    if status not in CLOSED:
        print(f"REFUSED: '{slug}' is {status}, not closed — close it first (rules/delivery.md → Close), "
              "or abort it, then run this again.")
        sys.exit(2)
    main_checkout = os.path.dirname(os.path.dirname(store))
    open_prs = [] if pr_open or status != "done" else [
        u for u in goal_prs(goal_dir, head) if pr_view(main_checkout, u) == "OPEN"]
    if open_prs:
        print(f"REFUSED: PR still open ({', '.join(open_prs)}) — run `/mama done` again after it merges: the "
              "after-merge duties (card move and comment per profile.md/CONTRIBUTING, the merged branch's "
              "deletion) wait for it. To archive anyway, only if the user says so: add --pr-open.")
        sys.exit(2)
    others = [s for s in os.listdir(store) if s != slug and os.path.isdir(os.path.join(store, s))]
    run = Run(dry)
    run.main = main_checkout
    run.open_goals = open_goal_texts(store, slug)

    branches = []
    for path in ([] if only else find_worktrees(main_checkout, slug, head, extra_wts, others)):
        clean_worktree(run, path, branches)
    named = head.get("branch", "")
    if re.fullmatch(r"[\w./-]+", named) and git(main_checkout, "check-ref-format", "--branch", named)[0] == 0:
        branches.append((main_checkout, named))
        steps = out(main_checkout, "for-each-ref", "--format=%(refname:short)", f"refs/heads/{named}-S*") or ""
        branches += [(main_checkout, b) for b in steps.split() if re.fullmatch(re.escape(named) + r"-S\d+", b)]
    if only:
        branches = []
    for spec in ([] if only else extra_brs):
        repo, _, name = spec.rpartition(":") if ":" in spec and not re.match(r"^[A-Za-z]:\\", spec) else ("", "", spec)
        branches.append((os.path.normpath(os.path.join(main_checkout, os.path.expanduser(repo))) if repo
                         else main_checkout, name))

    fetched, seen = {}, set()
    for repo, branch in branches:
        if (canon(repo), branch) in seen:
            continue
        seen.add((canon(repo), branch))
        if repo not in fetched:
            fetched[repo] = git(repo, "fetch", "-q", "--prune", "origin")[0] == 0
        base = head.get("base", "") if canon(repo) == canon(main_checkout) else ""
        if not re.fullmatch(r"[\w./-]+", base or ""):
            base = default_branch(repo) or ""
        clean_branch(run, repo, branch, base, fetched[repo])

    for line in run.lines:
        print(line)
    summary = f"{len(run.done)} removed or deleted, {len(run.kept)} kept"
    if dry:
        print(f"dry run for '{slug}': {summary}; the goal folder would move to {os.path.join(store, '.archive')}"
              if not archived else f"dry run for '{slug}': {summary}")
        return
    text = f"cleaned: {summary}" + (" — kept: " + "; ".join(run.kept) if run.kept else "")
    mama_log.write(os.path.join(goal_dir, "log.md"), "E", text, record=False)
    where = goal_dir if archived else archive(store, goal_dir, slug)
    print(f"cleaned '{slug}': {summary}; goal folder at {where}")


if __name__ == "__main__":
    main()
