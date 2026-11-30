#!/usr/bin/env python3
"""Wait for the CI runs on a pushed commit and report them — a goal is met only when its CI is green.

Usage: ci-wait.py <repo dir> <sha> [--log <log.md>] [--timeout <minutes>] [--base <branch>] [--no-rerun]
  ci-wait.py <worktree> 1a2b3c4 --log <store>/<slug>/log.md     # run it in the background
Asks GitHub (`gh run list --commit`) until every run on <sha> has finished, then prints one line and,
with --log, appends it to the goal's log through log.py:
  ci <sha>: green — 3 runs                                          exit 0
  ci <sha>: green (flaky: test) — 3 runs                            exit 0 (red, then green after the one rerun)
  ci <sha>: red — test (failure) <url> (also red on main as of 2026-11-20); …   exit 1
  ci <sha>: red — test (failure) <url> (red again after a rerun)    exit 1
  ci <sha>: pending — 2 of 3 runs still running after <m>m          exit 3
  ci none: <why> (no gh, not signed in, no workflows or all of them off, no run started)   exit 0
When no active workflow in <sha>'s own files runs on a push or PR (`gh workflow list --all`, `on:`),
it answers at once instead of waiting for a run that won't come.
On the first red it re-runs the failed runs once (`gh run rerun --failed`) and keeps waiting within the
same timeout; --no-rerun skips that. With --base <branch>, each red workflow gets `(also red on <branch>
as of <date>)` or `(green on <branch>)` from that branch's latest finished run of it (nothing if unknown).
MAMA_CI_POLL (seconds between asks, default 15) and MAMA_CI_APPEAR (seconds to wait for a first run,
default 120) are for tests.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PASS = {"success", "skipped", "neutral"}


def runs(repo, sha):
    """The workflow runs on <sha>, newest first per workflow (a re-run replaces the old result);
    or a string saying why GitHub couldn't be asked."""
    gh = shutil.which("gh")
    if not gh:
        return "gh not installed"
    try:
        r = subprocess.run([gh, "run", "list", "--commit", sha, "-L", "50", "--json",
                            "databaseId,workflowName,status,conclusion,url,createdAt"],
                           cwd=repo, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"gh failed: {e}"
    if r.returncode != 0:
        msg = (r.stderr or r.stdout).strip().splitlines()
        return f"gh: {msg[0] if msg else 'exit ' + str(r.returncode)}"
    try:
        found = json.loads(r.stdout or "[]")
    except ValueError:
        return "gh printed no JSON"
    latest = {}
    for run in sorted(found, key=lambda x: x.get("createdAt", "")):
        latest[run.get("workflowName", "?")] = run
    return list(latest.values())


PUSH_EVENTS = {"push", "pull_request", "pull_request_target", "merge_group"}


def triggers(text):
    """The events a workflow file's top-level `on:` names, or None when it can't be read simply."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"""^(?:on|"on"|'on'|true):\s*(.*?)\s*(?:#.*)?$""", line)
        if not m:
            continue
        if m.group(1):  # on: push  /  on: [push, pull_request]
            return set(re.findall(r"[a-z_]+", m.group(1)))
        found, indent = set(), None
        for nxt in lines[i + 1:]:
            if not nxt.strip() or nxt.lstrip().startswith("#"):
                continue
            if not nxt[0].isspace():
                break
            ind = len(nxt) - len(nxt.lstrip())
            indent = ind if indent is None else indent
            if ind == indent:
                k = re.match(r"\s*-?\s*([a-z_]+)", nxt)
                if k:
                    found.add(k.group(1))
        return found or None
    return None


def workflows(repo):
    """The repo's workflows [{name, state, path}], or None when GitHub can't say."""
    gh = shutil.which("gh")
    if not gh:
        return None
    try:
        r = subprocess.run([gh, "workflow", "list", "--all", "--json", "name,state,path"],
                           cwd=repo, capture_output=True, text=True, timeout=60)
        flows = json.loads(r.stdout or "null") if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return flows if isinstance(flows, list) else None


def no_ci(repo, sha, flows):
    """Why no CI runs on <sha> — no active workflow that a push or PR starts, read from that commit's
    own workflow files — or None (one may run, or GitHub or git couldn't say: then the runs decide)."""
    if flows is None:
        return None
    off = sorted({f.get("name", "?") for f in flows if f.get("state") != "active"})
    why = "no active workflow runs on a push or PR" + (f" (off: {', '.join(off)})" if off else "")
    if not flows:
        return "the repo has no CI workflows"
    if not any(f.get("state") == "active" and f.get("path", "").startswith(".github/") for f in flows):
        return why  # nothing that a push starts is on: no need to read the commit
    try:
        known = subprocess.run(["git", "-C", repo, "cat-file", "-e", f"{sha}^{{commit}}"],
                               capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        known = False
    if not known:
        return None  # the commit isn't here to read its workflows: the runs decide
    for f in flows:
        path = f.get("path", "")
        if f.get("state") != "active" or not path.startswith(".github/"):
            continue  # off, or GitHub's own (dynamic/…: Dependabot), which a push doesn't start
        try:
            r = subprocess.run(["git", "-C", repo, "show", f"{sha}:{path}"], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if r.returncode != 0:
            continue  # not in this commit: it can't run on it
        on = triggers(r.stdout)
        if on is None or on & PUSH_EVENTS:
            return None
    return why


def full_sha(repo, sha):
    """`gh run list --commit` matches only a full hash; a short one finds nothing."""
    try:
        r = subprocess.run(["git", "-C", repo, "rev-parse", "--verify", "-q", sha + "^{commit}"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return sha
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else sha


def rerun(repo, run_id):
    """Ask GitHub to re-run the failed jobs of a run; True when it accepted."""
    gh = shutil.which("gh")
    if not gh or not run_id:
        return False
    try:
        r = subprocess.run([gh, "run", "rerun", str(run_id), "--failed"], cwd=repo,
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def base_note(repo, base, workflow):
    """` (also red on <base> as of <date>)` or ` (green on <base>)` from the base branch's latest finished
    run of <workflow>; empty when that can't be told."""
    gh = shutil.which("gh")
    if not gh or not base:
        return ""
    try:
        r = subprocess.run([gh, "run", "list", "--branch", base, "--workflow", workflow, "--status", "completed",
                            "-L", "1", "--json", "conclusion,createdAt"],
                           cwd=repo, capture_output=True, text=True, timeout=60)
        found = json.loads(r.stdout or "[]") if r.returncode == 0 else []
        last = found[0] if isinstance(found, list) and found else {}
    except (OSError, subprocess.TimeoutExpired, ValueError, AttributeError, KeyError):
        return ""
    if not isinstance(last, dict):
        return ""
    if last.get("conclusion") in PASS:
        return f" (green on {base})"
    if last.get("conclusion") in ("failure", "timed_out", "startup_failure"):
        day = str(last.get("createdAt", ""))[:10]
        return f" (also red on {base} as of {day})" if re.fullmatch(r"\d{4}-\d\d-\d\d", day) else ""
    return ""


def verdict(repo, sha, timeout_min=30, base=None, auto_rerun=True):
    poll = float(os.environ.get("MAMA_CI_POLL", "15"))
    appear = float(os.environ.get("MAMA_CI_APPEAR", "120"))
    start = time.time()
    full = full_sha(repo, sha)
    short = sha[:9] if re.fullmatch(r"[0-9a-fA-F]{4,40}", sha) else full[:9]  # a ref (HEAD) shows its commit
    flows = workflows(repo)
    off = no_ci(repo, full, flows)
    if off:
        return 0, f"ci none: {off}"
    switched_off = {f.get("name") for f in flows or [] if f.get("state") != "active"}
    rerun_ids, rerun_names, rerun_at, seen_open, tried = set(), [], 0.0, set(), False
    while True:
        found = runs(repo, full)
        if isinstance(found, str):
            return 0, f"ci none: {found}"
        found = [r for r in found if r.get("workflowName") not in switched_off]  # an old run of a workflow now off
        waited = time.time() - start
        if not found:
            if waited >= appear:
                return 0, f"ci none: no CI run started for {short} within {round(appear)}s"
        else:
            open_ = [r for r in found if r.get("status") != "completed"]
            seen_open.update(r.get("databaseId") for r in open_)
            if not open_:
                bad = [r for r in found if r.get("conclusion") not in PASS]
                if bad:
                    if auto_rerun and not tried:  # the one rerun for flakes
                        tried = True
                        ok = [r for r in bad if rerun(repo, r.get("databaseId"))]
                        if ok:
                            rerun_ids = {r.get("databaseId") for r in ok}
                            rerun_names = [r.get("workflowName", "?") for r in ok]
                            rerun_at = time.time()
                            time.sleep(poll)
                            continue
                    elif any(r.get("databaseId") in rerun_ids and r.get("databaseId") not in seen_open
                             for r in bad) and time.time() - rerun_at < appear:
                        time.sleep(poll)  # GitHub still shows the old result: the rerun hasn't started yet
                        continue
                    parts = []
                    for r in bad:
                        name = r.get("workflowName", "?")
                        part = f"{name} ({r.get('conclusion')}) {r.get('url', '')}".strip()
                        parts.append(part + (base_note(repo, base, name) if base else ""))
                    return 1, f"ci {short}: red — " + "; ".join(parts) + (" (red again after a rerun)" if rerun_ids else "")
                flaky = f" (flaky: {', '.join(dict.fromkeys(rerun_names))})" if rerun_ids else ""
                return 0, f"ci {short}: green{flaky} — {len(found)} run{'s' if len(found) != 1 else ''}"
            if waited >= timeout_min * 60:
                return 3, (f"ci {short}: pending — {len(open_)} of {len(found)} runs still running after "
                           f"{round(waited / 60)}m")
        time.sleep(poll)


def main():
    args = sys.argv[1:]
    log, timeout, base, auto_rerun = None, 30.0, None, True
    if "--no-rerun" in args:
        args.remove("--no-rerun")
        auto_rerun = False
    for flag in ("--log", "--timeout", "--base"):
        if flag in args:
            i = args.index(flag)
            if i + 1 >= len(args):
                sys.exit(__doc__)
            if flag == "--log":
                log = args[i + 1]
            elif flag == "--base":
                base = args[i + 1]
            else:
                timeout = float(args[i + 1])
            del args[i:i + 2]
    if len(args) != 2:
        sys.exit(__doc__)
    repo, sha = args
    code, line = verdict(repo, sha, timeout, base, auto_rerun)
    print(line)
    if log:
        import log as logmod  # noqa: E402 — only when writing: records the session that owns the goal
        logmod.write(log, "E", line)
    sys.exit(code)


if __name__ == "__main__":
    main()
