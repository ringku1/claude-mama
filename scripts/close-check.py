#!/usr/bin/env python3
"""Check a mama goal is ready to close, and draft its lessons metrics line.

Usage: close-check.py <store>/<slug>
Checks evidence, step times, placeholders, Trello, metrics, patterns, profile, commits, the Stop
hook's heartbeat, and — for build/fix/mixed goals — the bug hunt against the plan's tier (its round-1
level, its round cap, a clean last round or the user's deliver decision); for an issue goal, that it
was checked first, its repro passes after the last fix, and every place it was reported got the report.
Prints each missing item, then a prefilled metrics line (fill the `?` fields from memory
of the run). Exit 0 = ready to set status done; exit 1 = something is missing.
"""
import datetime, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clock  # noqa: E402
import estimate  # noqa: E402
import fileio  # noqa: E402,F401  (UTF-8 output)
import settings  # noqa: E402

OPEN_STEP = {"todo", "running", "testing", "fixing", "blocked"}
FINISHED_STEP = {"done", "unverified"}  # unverified: verify couldn't run here; finished, needs the user's acceptance


IDLE_GAP = 120  # minutes with no log line and no user wait open: the session sat idle (overnight, away)


def _timeline(log, start=None):
    """clock.timeline, with a stand-in start day when the plan has none (the rollover rule)."""
    if start is None:
        m = re.search(r"^[EDFQ]\d+ (\d\d):(\d\d) ", log or "", re.M)
        start = datetime.datetime(2000, 1, 1, int(m.group(1)) % 24, int(m.group(2)) % 60) if m else None
    return clock.timeline(log, start)


def waiting_minutes(log, start=None):
    """Minutes not spent working: waiting for the user — a question (Q) or a stop for them
    (`E waiting`, `checkpoint`, `asked`) until their next live answer (`D … tag: user`, not one
    settled "from patterns") or `E resume` — plus any gap of over IDLE_GAP minutes between log
    lines (no agent runs that long without a log line; the session sat idle). Lines are dated by
    clock.timeline, so waits across days count in full."""
    total, since, prev = 0, None, None
    for dt, kind, _, text in _timeline(log, start):
        gap = int((dt - prev).total_seconds() // 60) if prev else 0
        prev = dt
        if since is None and gap > IDLE_GAP:
            total += gap
        if since is None and (kind == "Q" or (kind == "E" and re.match(r"(waiting|checkpoint|ask)", text)) or
                              (kind == "E" and "asked" in text)):
            since = dt
        elif since is not None and ((kind == "D" and "tag: user" in text and "from patterns" not in text) or (kind == "E" and text.startswith("resume"))):
            total += int((dt - since).total_seconds() // 60)
            since = None
    return total


def actual_minutes(log, start=None):
    """First to last log line, in minutes (multi-day aware), or None with no dated line."""
    tl = _timeline(log, start)
    return int((tl[-1][0] - tl[0][0]).total_seconds() // 60) if tl else None


ID_TOKEN = re.compile(r"(?<![\w./:#-])([SDCQFE]\d+[a-z]?)(?![\w/:-]|\.\w)")
HOST_TLD = r"(?:com|org|net|io|dev|app|ai|co|cloud|local|localhost|internal|test|lan|me|sh|xyz)"
FILE_LINE = re.compile(r"\b[\w./-]*\.[A-Za-z]\w{0,3}:\d+\b")


def goal_ids(goal):
    """The IDs this goal uses: step and criterion rows in plan.md, E/D/F/Q lines in log.md."""
    ids = set()
    for name, rx in (("plan.md", r"^\| *([SC]\d+[a-z]?) *\|"), ("log.md", r"^([EDFQ]\d+) ")):
        try:
            ids |= set(re.findall(rx, open(os.path.join(goal, name), encoding="utf-8").read(), re.M))
        except OSError:
            pass
    return ids


def overview_problems(ov, goal=None):
    """The overview is the user's window: plain words, one screen. Internal IDs are flagged only
    when this goal's plan or log has them (pass the goal dir; without it, IDs aren't checked).
    The whole file is checked: the hand-written parts and the generated mama:auto block alike."""
    out = []
    body = re.sub(r"`[^`]*`|\]\([^)]*\)|\b[a-z][\w+.-]*://\S+", "", ov)
    body = re.sub(rf"\b(?:\d{{1,3}}(?:\.\d{{1,3}}){{3}}|localhost|[\w-]+(?:\.[\w-]+)*\.{HOST_TLD}):\d+\b", "", body)
    known = goal_ids(goal) if goal else set()
    ids = sorted({t for t in ID_TOKEN.findall(body) if t in known})
    if ids:
        out.append(f"overview.md shows internal IDs ({', '.join(ids[:4])}) — say it in plain words")
    if FILE_LINE.search(body):
        out.append("overview.md has file:line references — those belong in log.md")
    n = len([l for l in ov.splitlines() if l.strip()])
    if n > 60:
        out.append(f"overview.md is {n} lines — keep it to one screen (≤60), detail goes to plan/log")
    return out


def _git(goal, *args):
    try:
        r = subprocess.run(["git", "-C", goal, *args], capture_output=True, text=True, timeout=10)
    except Exception:
        return None
    return r.stdout if r.returncode == 0 else None


def commit_problems(goal, head):
    """This goal's commits — those on the branch (past origin/<base> when base differs) committed
    since the plan's `started:` — carry no attribution lines and no loop internals. Commits pushed
    before this goal began (a continued branch, or work straight on the base) are not its own.
    The Stop hook's run (MAMA_SPEND_DEADLINE set) skips them: plan-set's run at status=done checks
    them in full, and slow git inside the hook must not block a finished goal."""
    if spend_deadline() != float("inf"):
        return []
    base, branch = head.get("base", "").split(" ")[0], head.get("branch", "").split(" ")[0]
    if not branch or branch in ("—", "n/a"):
        return []
    rev = branch
    if base and base not in ("—", "n/a") and base != branch and _git(goal, "rev-parse", "-q", "--verify", f"origin/{base}") is not None:
        rev = f"origin/{base}..{branch}"
    start = clock.start_of("started: " + head.get("started", ""))
    since = []
    if start:
        since = [f"--since={(start - datetime.timedelta(days=1)):%Y-%m-%d %H:%M}"]  # cheap prefilter; exact below
    out = _git(goal, "log", "--format=%H%x00%ct%x00%B%x01", *since, rev)
    if out is None:
        return []
    # loop words that name files this repo tracks (mama's own repo has templates/plan.md) are its vocabulary
    tracked = (_git(goal, "ls-files", "--full-name", ":/") or "").lower()
    internal = [w for w in (r"\bmama\b", r"\bplan\.md\b") if not re.search(w, tracked)]
    pattern = "|".join([r"Co-Authored-By:", r"Generated with \[?Claude", r"\b(step|criterion) [SC]\d+\b"] + internal)
    bad = []
    for entry in out.split("\x01"):
        if entry.count("\x00") < 2:
            continue
        sha, ct, msg = entry.strip().split("\x00", 2)
        if start and int(ct) < start.timestamp():
            continue
        if re.search(pattern, msg, re.I):
            bad.append(sha[:9])
    return [f"commits carry attribution or loop internals ({', '.join(bad[:5])}) — reword before push"] if bad else []


def claimed_tokens(lessons, slug):
    """(number, k|M) from the slug's latest metrics line — a reopened goal has several, and the
    latest is the one this close writes — or None."""
    found = re.findall(rf"^- ?\d{{4}}-\d\d-\d\d {re.escape(slug)} .*?tokens est [^/|]*/ ~?([\d.]+)([kM])", lessons, re.M)
    return found[-1] if found else None


HUNT = re.compile(r"^E\d+ \S+ hunt (\d+|none):(.*)$", re.M)  # a round's result; `hunt 3 fixed …` is progress
PUSH = re.compile(r"^E\d+ \S+ push(ed)?\b", re.M)
DELIVER = re.compile(r"^D\d+ \S+ .*deliver with known issues.*tag: user", re.M)
EXTRA = re.compile(r"^D\d+ \S+ hunt: extra round.*tag: user", re.M)
CI = re.compile(r"^E\d+ \S+ ci (?:\S+: )?(green|red|pending|none)\b(.*)$", re.M)
CI_RED_OK = re.compile(r"^D\d+ \S+ .*ci: deliver with red CI.*tag: user", re.M)
BRANCH_DONE = re.compile(r"^E\d+ \S+ branch (?:deleted|kept)\b", re.M)
RAN = re.compile(r"\bran (\d{1,2}):(\d\d)(?:\s*[\u2013-]\s*(\d{1,2}):(\d\d))?")
HUNT_DECISION = re.compile(r"^D\d+ \S+ (?:hunt: extra round|.*deliver with known issues).*tag: user", re.M)


def line_clock(log, start=None):
    """A sort key for a matched log line: when it happened, then where it was written. A line written
    up late that says when its work ran (`E hunt 2: … (ran 10:51–10:55)`) sorts at that time — its
    start, or with end=True its end — so the order checks below follow what happened, not when it was
    typed. Times are to the minute, so a tie with a line logged that minute goes the way the ran time
    claims: its start sorts after that minute's lines (an OK logged at 10:57 came before a round that
    ran 10:57), its end before them (a push at 11:14 came after a round that ran until 11:14).
    Undated logs keep plain file order."""
    dts = {(k, n): dt for dt, k, n, _ in _timeline(log, start)}

    def key(m, end=False):
        idm = re.match(r"([EDFQ])(\d+) ", m.group(0))
        dt = dts.get((idm.group(1), int(idm.group(2)))) if idm else None
        if dt is None:
            return (datetime.datetime.min, m.start())
        r = RAN.search(m.group(0))
        if not r:
            return (dt, m.start())
        h, mi = (r.group(3), r.group(4)) if end and r.group(3) else (r.group(1), r.group(2))
        try:
            t = datetime.datetime.combine(dt.date(), datetime.time(int(h), int(mi)))
        except ValueError:
            return (dt, m.start())
        return (t - datetime.timedelta(days=1) if t > dt else t, -1 if end else float("inf"))
    return key


def hunt_decided(log, k, start=None):
    """The user's hunt decision (an extra round, or deliver with known issues) came after round k ended."""
    key = line_clock(log, start)
    ends = [key(m, end=True) for m in HUNT.finditer(log) if m.group(1) == str(k)]
    return bool(ends) and any(key(d) >= max(ends) for d in HUNT_DECISION.finditer(log))


def tier_of(head):
    """The plan's tier: `tier:` in the header; without one (goals from before tiers) `mode: quick`
    is quick and anything else full."""
    tier = head.get("tier", "")
    if tier in ("quick", "standard", "full"):
        return tier
    return "quick" if head.get("mode") == "quick" else "full"


def hunt_problems(log, head, tier, start=None):
    """Code goals close only after a bug hunt (rules/loop.md → Bug hunt): each round names its
    method (`/code-review …`; round 1 high on a full or standard goal, low will do after it and on
    a quick goal); rounds past the tier's cap (settings hunt_rounds_<tier>) each follow a `D hunt: extra round …
    (tag: user)` logged since the round before; the last round has 0 real bugs (trade-offs aren't
    real), or the user chose to deliver with known issues after it (quick goals skip this); and the
    last push comes after the last hunt, so what was delivered was hunted. Order is by when things
    happened (line_clock): a round written up late with its `(ran HH:MM–HH:MM)` counts at that time.
    `E hunt none: <why>` when no code changed."""
    if head.get("type") not in ("build", "fix", "mixed"):
        return []
    hunts = list(HUNT.finditer(log))
    if not hunts:
        return ["no bug hunt logged — run rules/loop.md → Bug hunt and log each round as "
                "`E hunt <k>: <n> found, <r> real, <x> fixed — /code-review <level> …` "
                "(or `E hunt none: <why>` if no code changed)"]
    out = []
    quick = tier == "quick"
    rounds = [h for h in hunts if h.group(1) != "none"]
    unnamed = [h.group(1) for h in rounds if "/code-review" not in h.group(2)]
    if unnamed:
        out.append(f"hunt round {unnamed[0]} doesn't name /code-review — a test run is verify, not a hunt; run "
                   "/code-review (rules/loop.md → Bug hunt) and log `E hunt <k>: … — /code-review <level> …`")
    light = [h.group(1) for h in rounds if h.group(1) == "1" and re.search(r"/code-review (low|medium)\b", h.group(2))]
    if light and not quick:
        out.append(f"hunt round 1 used a light /code-review — a {tier} goal's first round is "
                   "`/code-review high` (later rounds and quick goals may use low)")
    key = line_clock(log, start)
    extras = [key(m) for m in EXTRA.finditer(log)]
    cap, prev, seen = settings.hunt_cap(tier), None, set()
    for h in rounds:  # each round once, by its first line: a round may be logged twice (found, then fixed)
        if h.group(1) in seen:
            continue
        seen.add(h.group(1))
        if int(h.group(1)) > cap and not any((prev is None or prev <= e) and e <= key(h) for e in extras):
            out.append(f"round {h.group(1)} is past the {tier} cap of {cap} without the user's OK — ask: deliver "
                       "with known issues / one more low round, and log `D hunt: extra round … (tag: user)` "
                       "before running it")
        prev = key(h, end=True)
    last = hunts[-1]
    pushes = [key(p) for p in PUSH.finditer(log)]
    if pushes and max(pushes) < key(last, end=True) and last.group(1) != "none":
        out.append("the last push came before the last hunt, so what was delivered wasn't hunted — the hunt "
                   "goes before delivery; once it's clean, push again and log `E pushed …`")
    if quick or last.group(1) == "none":
        return out
    m = re.search(r"(\d+) real", last.group(2))
    if m is None:
        return out + [f"hunt line has no real-bug count: {last.group(0)!r} — log `E hunt <k>: <n> found, <r> real, <x> fixed`"]
    if int(m.group(1)) and not any(key(d) >= key(last, end=True) for d in DELIVER.finditer(log)):
        out.append(f"the last bug hunt (round {last.group(1)}) found {m.group(1)} real bug(s) — fix them; then hunt "
                   "again if under the cap, or ask the user: deliver with known issues "
                   "(`D hunt: deliver with known issues … (tag: user)`) / one more low round "
                   "(`D hunt: extra round … (tag: user)`)")
    return out


def ci_problems(log, head):
    """A code goal is met only when the CI on what it delivered is green: after the last push, the
    last `E ci …` line (scripts/ci-wait.py writes it) says green, or `none: <why>` for a push no CI
    runs on. Red reopens the loop — fix, push, check again — unless the user chose to deliver with a
    failure that isn't this goal's (`D ci: deliver with red CI … (tag: user)` after it)."""
    if head.get("type") not in ("build", "fix", "mixed"):
        return []
    pushes = [m for m in PUSH.finditer(log)]
    if not pushes:
        return []
    after = [m for m in CI.finditer(log) if m.start() > pushes[-1].start()]
    if not after:
        return ["pushed but CI wasn't checked — run scripts/ci-wait.py <worktree> <sha> --log <log> in the "
                "background (`E wait ci …`), or log `E ci none: <why>` when no CI runs on this push"]
    last = after[-1]
    state, rest = last.group(1), last.group(2).strip(" —-:")
    if state == "none" and not rest:
        return ["`E ci none` needs its reason: `E ci none: <why>`"]
    if state == "pending":
        return ["CI is still running on the last push — wait for it: scripts/ci-wait.py <worktree> <sha> --log <log>"]
    if state == "red" and not CI_RED_OK.search(log, last.end()):
        return [f"CI is red on the last push ({rest[:200]}) — the goal isn't met: read the failing job's log, "
                "fix it as a fix step (failing-first), push and check again; a failure that isn't this goal's "
                "(it fails on the base too) → ask the user, and log `D ci: deliver with red CI … (tag: user)`"]
    return []


REPRO = re.compile(r"^E\d+ \S+ repro: (confirmed|already fixed|not reproduced|passes|fails)\b", re.M)
REPORTED = re.compile(r"^E\d+ \S+ reported\b(.*)$", re.M)
PR_OPENED = re.compile(r"^E\d+ \S+ pr https?://", re.M)
STEP_DONE = re.compile(r"^E\d+ \S+ (?:done|unverified) (S\d+)\b", re.M)


def url_key(url):
    """One key per place — a card, a GitHub issue or PR — whatever link form or comment anchor is used:
    a card's long or short link, a PR's #issuecomment or #discussion anchor."""
    u = re.sub(r"^https?://(www\.)?", "", url.strip().rstrip(".,;:)")).split("#")[0].split("?")[0].rstrip("/")
    m = re.match(r"(trello\.com/c/[^/]+|github\.com/[^/]+/[^/]+/(?:issues|pull)/\d+)", u)
    return (m.group(1) if m else u).lower()


def issue_problems(log, head, code_steps):
    """An issue goal (/mama issue, rules/issue.md; header `issue:` set) closes only when the issue was
    checked first (`E repro: confirmed | already fixed | not reproduced`); when it changed code (a
    build or fix step in `code_steps` finished), the issue's own repro was run again after the last
    of them and passed (`E repro: passes`); and each place in `issue:` got the report
    (`E reported <url> …`) after the last push, CI result, PR and repro line, so it tells the end state."""
    value = head.get("issue", "")
    if value in ("", "—", "-", "none"):
        return []
    out = []
    repros = list(REPRO.finditer(log))
    if not any(r.group(1) not in ("passes", "fails") for r in repros):
        out.append("the issue was never checked — reproduce it by its own steps on the latest base and log "
                   "`E repro: confirmed — <what fails, how>` (or `already fixed — …` / `not reproduced — …`) "
                   "(rules/issue.md → Check)")
    if code_steps:
        done = [m.start() for m in STEP_DONE.finditer(log) if m.group(1) in code_steps]
        after = [r for r in repros if r.start() > (done[-1] if done else -1)]
        if not after or after[-1].group(1) != "passes":
            out.append("the issue's repro wasn't run again after the last fix — rerun it the way it first failed "
                       "and log `E repro: passes — <how>`; `fails` → another fix step (rules/issue.md → Fix until it holds)")
    marks = [m.start() for rx in (PUSH, CI, PR_OPENED, REPRO) for m in rx.finditer(log)]
    since = max(marks) if marks else -1
    reported = {url_key(u) for m in REPORTED.finditer(log) if m.start() > since
                for u in re.findall(r"https?://[^\s,]+", m.group(1))}
    for url in dict.fromkeys(re.findall(r"https?://[^\s,]+", value)):
        if url_key(url) not in reported:
            out.append(f"{url} has no report since the last push, CI result and repro — post what was wrong, what "
                       "changed, how it was verified and where, then log `E reported <url> — …` (rules/issue.md → Report)")
    return out


def branch_problems(goal, head, log):
    """A goal branch that is already merged into its base (a fast-forward, or a PR merged before
    close) is deleted, locally and on origin, so no merged branch is left behind; a branch the goal
    only continued (rules/delivery.md → Branch setup) is kept: `E branch kept: <why>`. Skipped in
    the Stop hook's run (MAMA_SPEND_DEADLINE set), like every git check."""
    if spend_deadline() != float("inf") or BRANCH_DONE.search(log):
        return []
    base, branch = head.get("base", "").split(" ")[0], head.get("branch", "").split(" ")[0]
    if not branch or branch in ("—", "n/a") or not base or base in ("—", "n/a") or base == branch:
        return []
    left = []
    for ref in (f"refs/remotes/origin/{branch}", f"refs/heads/{branch}"):
        if (_git(goal, "rev-parse", "-q", "--verify", ref) is not None
                and _git(goal, "merge-base", "--is-ancestor", ref, f"origin/{base}") is not None):
            left.append("origin" if "remotes" in ref else "local")
    if not left:
        return []
    return [f"branch {branch} is merged into {base} but still exists ({' and '.join(left)}) — delete it "
            f"(`git -C <main checkout> push origin --delete {branch}`, `git -C <main checkout> branch -d {branch}`) "
            f"and log `E branch deleted {branch}`; a branch this goal only continued: log `E branch kept: <why>`"]


def heartbeat_problems(goal, log, start=None):
    """Work was dispatched and a turn ended on the goal, but the Stop hook, which writes
    <goal>/.heartbeat on every stop of an open goal, never ran: the hooks aren't installed. A turn
    has ended when an `E wait …` / `E waiting` line (the agent ends its turn after one) is at least a
    minute before the last log line; a goal created, dispatched and closed in one turn has no Stop
    yet. Skipped in the hook's own run (MAMA_SPEND_DEADLINE set), which proves the hook runs and may
    come before its first heartbeat write. An archived goal (<store>/.archive/<slug>) is skipped: archiving
    used to drop its dot-files, .heartbeat with them."""
    if os.path.basename(os.path.dirname(os.path.normpath(goal))) == ".archive":
        return []
    if spend_deadline() != float("inf") or not re.search(r"^E\d+ \S+ (?:re-)?dispatch\b", log, re.M):
        return []
    if os.path.exists(os.path.join(goal, ".heartbeat")):
        return []
    tl = _timeline(log, start)
    waits = [dt for dt, kind, _, text in tl if kind == "E" and re.match(r"wait(?:ing)?\b", text)]
    if not waits or (tl[-1][0] - waits[0]).total_seconds() < 60:
        return []
    return ["the Stop hook never ran for this goal (no .heartbeat) — check the hooks are installed"]


ACCEPT = re.compile(r"^D\d+ \S+ .*unverified accepted:(.*)$", re.M)
STEP_REF = re.compile(r"(?<![\w./:#-])(S\d+[a-z]?)(?:[-\u2013](S?\d+[a-z]?))?(?![\w/:-])")  # S3, S6a, S2-S4, S6a\u2013S6c


def _key(sid):
    m = re.fullmatch(r"S(\d+)([a-z]?)", sid)
    return (int(m.group(1)), m.group(2)) if m else None


def step_ids(text, known):
    """Step ids a log line names. A forward range (S2-S4, S2-4, S6a-S6c, an en dash too) expands to the
    plan's own step ids (known) between its ends by numeric order, an end without a letter taking its
    lettered steps (S2-S4 takes S4a, S4b; S4-S6 takes S4a), so the ends need not be ids themselves. Each
    end must be a plan id or the number of one; otherwise, or when the range runs backwards, it counts
    as its literal ends only (S1-20261119 is S1 and 20261119; S5-2 is S5 and 2)."""
    keys = [(k, sid) for sid in known for k in [_key(sid)] if k]
    nums = {k[0] for k, _ in keys}

    def bound(sid):
        return sid in known or (_key(sid) is not None and not _key(sid)[1] and _key(sid)[0] in nums)

    out = set()
    for lo, hi in STEP_REF.findall(text):
        if not hi:
            out.add(lo)
            continue
        end = hi if hi.startswith("S") else "S" + hi
        if not (bound(lo) and bound(end) and _key(lo) <= _key(end)):
            out.update((lo, hi))  # S5-2: S5 and 2, its literal ends
            continue
        top = _key(end)
        top = top if top[1] else (top[0], "\uffff")  # an end without a letter takes its lettered steps
        out.update(sid for k, sid in keys if _key(lo) <= k <= top)
    return out


def unverified_problems(log, ids, known):
    """Unverified steps close only once the user accepted them: the last `D … unverified accepted:
    <ids> … (tag: user)` line lists every one (ranges like S2-S4 count), and no later E/D/F/Q log line
    names one (another `unverified accepted:` line aside) — a step named after the acceptance is asked
    about again. known: the plan's step ids, which bound a range."""
    if not ids:
        return []
    line = f"`D unverified accepted: {','.join(ids)} — <why> (tag: user)`"
    accepts = [a for a in ACCEPT.finditer(log) if "tag: user" in a.group(1)]
    if not accepts:
        return [f"steps {', '.join(ids)} are unverified — ask the user to accept them unverified, then log {line}"]
    last = accepts[-1]
    listed = step_ids(last.group(1), known)
    absent = [i for i in ids if i not in listed]
    if absent:
        return [f"the last unverified acceptance doesn't list {', '.join(absent)} — ask the user about every "
                f"unverified step, then log {line}"]
    later = [l for l in log[last.end():].splitlines()
             if re.match(r"[EDFQ]\d+ ", l) and "unverified accepted:" not in l and step_ids(l, known) & set(ids)]
    if later:
        return [f"steps {', '.join(ids)} changed after the user accepted them unverified — ask again, then log {line}"]
    return []


def hunt_rounds(log):
    """[(round, real bugs or None)] in log order, `hunt none` lines left out."""
    out = []
    for h in HUNT.finditer(log):
        if h.group(1) != "none":
            m = re.search(r"(\d+) real", h.group(2))
            out.append((int(h.group(1)), int(m.group(1)) if m else None))
    return out


def hunt_counts(log):
    """(rounds, real bugs, findings, rounds with real bugs) over the distinct rounds, each by its last
    line — a round logged twice (found, then fixed) counts once."""
    last = {h.group(1): h.group(2) for h in HUNT.finditer(log) if h.group(1) != "none"}

    def total(word):
        return sum(int(m.group(1)) for text in last.values() for m in [re.search(rf"(\d+) {word}", text)] if m)
    fixed = sum(1 for text in last.values() for m in [re.search(r"(\d+) real", text)] if m and int(m.group(1)))
    return len(last), total("real"), total("found"), fixed


def hunt_summary(log):
    rounds, real = hunt_counts(log)[:2]
    return f"hunt rounds {rounds} (real bugs {real})"


METRIC_FIELDS = ("steps", "questions", "changed plan", "fix rounds", "hunt rounds", "real bugs",
                 "checker findings", "compactions", "wrong assumptions", "reversed decisions")


def metrics_problems(lessons, slug):
    """The slug's latest lessons metrics line carries counts, not `?` or words, so goals compare."""
    lines = re.findall(rf"^- ?\d{{4}}-\d\d-\d\d {re.escape(slug)} \S+ \|.*$", lessons, re.M)
    if not lines:
        return []
    bad = [f"{f}: {m.group(1)}" for f in METRIC_FIELDS
           for m in [re.search(rf"\b{f}:? ([^|()\s]+)", lines[-1])] if m and not m.group(1).isdigit()]
    return [f"the lessons.md metrics line for {slug} has non-numbers ({', '.join(bad)}) — write counts "
            "(0 when none) so goals compare"] if bad else []


def spend_deadline():
    """When to stop reading transcripts: MAMA_SPEND_DEADLINE (epoch seconds), which the Stop hook
    sets to fit its close-check budget; none (read it all) when run by hand. (plan-set uses spend's
    default DEADLINE and prints no budget line when that cuts the read.)"""
    try:
        return float(os.environ["MAMA_SPEND_DEADLINE"])
    except (KeyError, ValueError):
        return float("inf")


def measured_spend(goal, head):
    """(the goal's measured token spend, cut): spend is None if unknown or cut short by spend_deadline,
    and cut is True only when the deadline cut the read. A closed goal whose cache the Stop hook
    already deleted reads the final number from the plan header instead of rebuilding the cache."""
    if head.get("status") in ("done", "aborted") and not os.path.exists(os.path.join(goal, ".spend-cache.json")):
        m = re.match(r"~(\d+)k", head.get("budget", ""))
        return (int(m.group(1)) * 1000 if m else None), False
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("mama_spend", os.path.join(os.path.dirname(os.path.abspath(__file__)), "spend.py"))
        sp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sp)
        total = sp.measure(os.path.join(goal, "plan.md"), deadline=spend_deadline())
        return (None, True) if sp.measure.partial else (total, False)  # cut short: not the spend, so not compared
    except Exception:
        return None, False


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    goal = sys.argv[1].rstrip("/")
    slug, store = os.path.basename(goal), os.path.dirname(goal)
    if os.path.basename(store) == ".archive":  # <store>/.archive/<slug> (`/mama done`): its store is the parent
        store = os.path.dirname(store)
    plan = open(os.path.join(goal, "plan.md"), encoding="utf-8").read()
    log = open(os.path.join(goal, "log.md"), encoding="utf-8").read()
    head = dict(re.findall(r"(\w[\w ]*?): ([^|\n]*)", plan.split("## ")[0]))
    head = {k.strip(): v.strip() for k, v in head.items()}
    missing = []

    start = clock.start_of(plan)
    hdr, steps = estimate.table(plan, "Steps")
    si = {k: i for i, k in enumerate(hdr)}
    live = [s for s in steps if s[si["status"]] not in ("obsolete", "parked")]
    for s in live:
        if s[si["status"]] in OPEN_STEP:
            missing.append(f"step {s[0]} is still {s[si['status']]}")
        if s[si["status"]] in FINISHED_STEP and not (s[si["start"]] and s[si["end"]]):
            missing.append(f"step {s[0]} has no start/end time (plan-set.py ... start=now / end=now)")
        notes = s[si["notes"]] if "notes" in si else ""
        if ("kind" in si and s[si["kind"]] == "fix" and s[si["status"]] in FINISHED_STEP
                and "failing-first:" not in notes and "no test:" not in notes):
            missing.append(f"fix step {s[0]} has no failing-first test — add `failing-first: <test>` or "
                           "`no test: <why>` to its notes (rules/loop.md → Bug hunt)")
    unverified = [s[0] for s in live if s[si["status"]] == "unverified"]
    unverified_missing = unverified_problems(log, unverified, [s[0] for s in steps])
    missing += unverified_missing
    accepted = any("tag: user" in a.group(1) for a in ACCEPT.finditer(log)) and not unverified_missing

    # the templates' own placeholders: `<a|b>` header fields and comments; the log's `E1 HH:MM` line
    for name, text, rx in (("plan.md", plan.split("## ")[0], r"<[a-z][^<>\n]*\|[^<>\n]*>|<YYYY-MM-DD HH:MM>|<!--"),
                           ("log.md", log, r"(?m)^<!--|^[EDFQ]\d+ HH:MM\b")):
        junk = re.findall(rx, text)
        if junk:
            missing.append(f"{name} still has template placeholders ({', '.join(sorted(set(junk))[:3])})")

    chdr, crit = estimate.table(plan, "Criteria")
    ci = {k: i for i, k in enumerate(chdr)}
    for c in crit:
        ev = c[ci["evidence"]]
        if ev in ("", "—", "-"):
            missing.append(f"criterion {c[0]} has no evidence (plan-set.py <plan> {c[0]} \"evidence=...\")")
        elif ev.startswith("unverified:") and not accepted:
            missing.append(f"criterion {c[0]} is unverified and not yet accepted by the user — ask, then log "
                           "`D … unverified accepted: <ids> … (tag: user)`")

    if (head.get("trello", "none") not in ("none", "—", "")
            and not re.search(r"^E\d+ \d\d:\d\d (?:trello|reported \S*trello\.com)", log, re.M)):
        missing.append("Trello card linked but no `trello` log line")

    tier = tier_of(head)
    quick = tier == "quick"  # standard closes like full: its extra guards are approval-time (plan-set)
    lessons_p = os.path.join(store, "lessons.md")
    lessons = open(lessons_p, encoding="utf-8").read() if os.path.exists(lessons_p) else ""
    if not quick and not re.search(rf"^- ?\d{{4}}-\d\d-\d\d {re.escape(slug)} \S+ \| steps ", lessons, re.M):
        missing.append(f"no metrics line for {slug} in lessons.md (draft below)")

    started = head.get("started", "")
    mtimes = [os.path.getmtime(p) for p in (os.path.expanduser("~/.claude/mama/patterns.md"),
                                             os.path.join(store, "patterns.md")) if os.path.exists(p)]
    try:
        start_ts = datetime.datetime.strptime(started, "%Y-%m-%d %H:%M").timestamp()
        if not quick and mtimes and max(mtimes) < start_ts:
            missing.append("patterns.md not updated during this goal (choices, size, real time/tokens)")
    except ValueError:
        pass

    profile_p = os.path.join(store, "profile.md")
    try:
        start_ts = datetime.datetime.strptime(started, "%Y-%m-%d %H:%M").timestamp()
        if not quick and os.path.getmtime(profile_p) < start_ts and not re.search(r"^E\d+ \S+ profile\b", log, re.M):
            missing.append("profile.md not refreshed — update facts this goal changed, or log `E profile none`")
    except (ValueError, OSError):
        pass

    ov_p = os.path.join(goal, "overview.md")
    ov = open(ov_p, encoding="utf-8").read() if os.path.exists(ov_p) else ""
    if "**Status:**" not in ov:
        missing.append("overview.md has no **Status:** line — write it from templates/overview.md")
    if not quick and "## Final report" not in ov:
        missing.append("overview.md has no ## Final report (what was done, how verified, decisions, follow-ups)")
    missing += overview_problems(ov, goal)
    missing += commit_problems(goal, head)
    missing += hunt_problems(log, head, tier, start)
    missing += heartbeat_problems(goal, log, start)
    missing += ci_problems(log, head)
    missing += branch_problems(goal, head, log)
    code_steps = {s[0] for s in live if "kind" in si and s[si["kind"]] in ("build", "fix")
                  and s[si["status"]] in FINISHED_STEP}
    missing += issue_problems(log, head, code_steps)

    # the measure may use the Stop hook's time up to MAMA_SPEND_DEADLINE.
    # The hook writes the final spend to the header after close-check, so judge by this run's own
    # measure; a measure the hook's deadline cut proves nothing, so that run skips the check
    measured, cut = measured_spend(goal, head)
    no_spend = measured < 500 if measured is not None else bool(re.search(r"budget: ~0k", plan))
    if not cut and no_spend and re.search(r"^E\d+ \S+ (dispatch|wait)", log, re.M):
        missing.append("no spend measured though work ran — the Stop hook writes it; run "
                       "scripts/spend.py <transcript> <plan> --write")

    if not quick and not os.path.exists(profile_p):
        missing.append("no profile.md in the store — create it from templates/profile.md (research goals too)")

    missing += metrics_problems(lessons, slug)
    ml = claimed_tokens(lessons, slug)
    if measured and ml:
        claimed = float(ml[0]) * (1000 if ml[1] == "M" else 1)
        if abs(claimed - measured / 1000) > 0.25 * (measured / 1000) + 10:
            missing.append(f"lessons metrics says ~{ml[0]}{ml[1]} tokens but measured is {round(measured / 1000)}k — use the measured number")

    total = actual_minutes(log, start)
    mins = "?m" if total is None else f"{total}m (active {total - waiting_minutes(log, start)}m)"
    rows = [(s[0], s[si["deps"]], s[si["est"]], s[si["status"]]) for s in live]
    est, est_sum = estimate.critical_path(rows), estimate.total(rows)
    att = sum(int(s[si["att"]] or 0) for s in live if s[si["att"]].isdigit())
    # fix rounds: a step sent back to fixing (att), and each hunt round whose real bugs had to be fixed
    fixes = hunt_counts(log)[3]
    budget = head.get("budget", "?")
    size = budget.split("/")[-1].strip() if "/" in budget else "?"
    approved = head.get("approved", "—")
    if approved not in ("—", "", size) and size != "?":
        size = f"{approved} -> {size}"  # approved at planning -> final ceiling
    spent = f"{round(measured / 1000)}k" if measured else (budget.split("/")[0].strip().lstrip("~") if "/" in budget else "?")
    questions = len(re.findall(r"^Q", log, re.M))
    compactions = len(re.findall(r"^E\d+ \S+ compaction", log, re.M))
    reversed_ = len(re.findall(r"supersedes", log))
    unverified_field = (f"unverified {','.join(unverified)} ({'accepted' if not unverified_missing else 'not accepted'}) | "
                        if unverified else "")
    line = (f"- {datetime.date.today()} {slug} {head.get('type', '?')} | steps {len(live)} | "
            f"time est {est}m critical path (sum {est_sum}m) / actual {mins} | tokens est {size} / ~{spent} | "
            f"questions {questions} (changed plan: ?) | fix rounds {att + fixes} | {hunt_summary(log)} | "
            f"{unverified_field}"
            f"checker findings {hunt_counts(log)[2]} | compactions {compactions} | "
            f"wrong assumptions ? | reversed decisions {reversed_}")

    for m in missing:
        print("MISSING:", m)
    if cut:  # only under MAMA_SPEND_DEADLINE (the Stop hook): by hand the measure is never cut
        print("PARTIAL: spend measure cut")
    print("METRICS:", line)
    print(f'LEARN: learn.py goal "<what it was> ({head.get("type", "?")}, {len(live)} steps): est {est}m critical path / {size}, actual {mins} / {spent} measured"')
    print("OK — ready to close" if not missing else f"NOT READY — {len(missing)} missing")
    sys.exit(1 if missing else 0)


if __name__ == "__main__":
    main()
