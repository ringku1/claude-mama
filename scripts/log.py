#!/usr/bin/env python3
"""Append one line to a mama log.md with the next ID and the real clock time.

Usage: log.py [--no-record] <log.md> <E|D|F|Q|U> "<text>"
  log.py log.md E "dispatch S1"
  log.py log.md D "decision | Q1 output | react-markdown | why: ... | tag: user"
  log.py log.md F "finding | <claim> | <file:line> | verified"
  log.py log.md U "Filter API done and tested"    # a user-facing Timeline row in overview.md
A U line also regenerates overview.md's generated block (its mtime kept, as plan writes do); a
failure there never fails the log write.
Prints the line written; a `wait` line identical to the last line is not written again. IDs and times are never typed by hand, so they can't drift.
Lines carry only HH:MM: when the date differs from the log's last date (or the plan's `started:`
date, for the first line), a marker `-- YYYY-MM-DD` is written first (see clock.py).
A text with a hand-typed `HH:MM–HH:MM` range that has started but ends over a minute from now is
refused: log it when it ends. Ranges wholly ahead (a planned window) or across midnight pass.
--no-record: don't record this write in activity.log (hooks logging an event, e.g. a compaction,
must not make the goal this session's).
"""
import datetime
import re
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import activity  # noqa: E402
import clock  # noqa: E402
import fileio  # noqa: E402

KINDS = {"E", "D", "F", "Q", "U"}
ANY = r"^[EDFQU]\d+ "  # any ID'd line
RANGE = re.compile(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)\s*[–—-]\s*([01]?\d|2[0-3]):([0-5]\d)(?![\d:])")


def future_end(text, now=None):
    """The refusal for a `HH:MM–HH:MM` range in text that started by now but ends over a minute
    after now (local clock, as lines are stamped), else None. An end before its start crossed
    midnight; a start still ahead is a planned window or yesterday's run: both pass."""
    now = now or datetime.datetime.now()
    cur = now.hour * 60 + now.minute
    for m in RANGE.finditer(text or ""):
        a, b = int(m.group(1)) * 60 + int(m.group(2)), int(m.group(3)) * 60 + int(m.group(4))
        if a <= b and a <= cur + 1 and b > cur + 1:
            return f"REFUSED: end time {m.group(3).zfill(2)}:{m.group(4)} is in the future — log it when it ends"
    return None


def write(path, kind, text, record=True, now=None):
    """Append a `<kind><n> HH:MM text` line (plus a date marker when the day changed) and return
    it. record=False leaves activity.log alone, so the write never claims the goal for a session."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {sorted(KINDS)}")
    text = " ".join(text.split())
    now = now or datetime.datetime.now()
    with open(path, "a+", encoding="utf-8") as f, fileio.locked(f):
        f.seek(0)
        content = f.read()
        last = [l for l in content.splitlines() if re.match(ANY, l)][-1:]
        if kind == "E" and text.startswith("wait") and last and re.sub(r"^E\d+ \d\d:\d\d ", "", last[0]) == text:
            return last[0]  # still waiting on the same thing: one line is enough
        ids = [int(n) for n in re.findall(rf"^{kind}(\d+) ", content, re.M)]
        line = f"{kind}{max(ids, default=0) + 1} {now:%H:%M} {text}"
        out = []
        if content and not content.endswith("\n"):
            out.append("")
        if last_date(path, content) != now.date():
            out.append(clock.marker(now))
        out.append(line)
        f.write("\n".join(out) + "\n")
    if record:
        activity.record(os.path.dirname(os.path.abspath(path)))
    if kind == "U":
        _refresh_overview(os.path.dirname(os.path.abspath(path)))
    return line


def _refresh_overview(goal):
    """Show the new U line in the overview's Timeline now, not at the next plan write."""
    try:
        import overview  # here, not at the top: overview imports this module
        overview.regenerate(goal)
    except Exception:
        pass  # the line is written; the overview catches up at the next plan write


def last_date(path, content):
    """The date of the log's last line (markers, then rollover), or the plan's start date for an
    empty log; None when neither is known."""
    plan = os.path.join(os.path.dirname(os.path.abspath(path)), "plan.md")
    try:
        with open(plan, encoding="utf-8") as f:
            start = clock.start_of(f.read())
    except OSError:
        start = None
    tl = timeline(content, start)
    if tl:
        return tl[-1][0].date()
    if re.search(ANY, content, re.M):
        return None  # lines with no date to anchor them: mark today
    dates = re.findall(r"^-- (\d{4}-\d\d-\d\d)", content, re.M)
    if dates:
        return datetime.datetime.strptime(dates[-1], "%Y-%m-%d").date()
    return start.date() if start else None


def timeline(content, start=None):
    """clock.timeline with U lines too: [(datetime, kind, id, text)] in file order. clock knows
    E/D/F/Q only, so each U line passes through it as an E line tagged in its text."""
    tag = "\x00U "
    tl = clock.timeline(re.sub(r"^U(\d+) (\d\d:\d\d) ?", lambda m: f"E{m.group(1)} {m.group(2)} {tag}",
                               content or "", flags=re.M), start)
    return [(dt, "U", n, text[len(tag):]) if text.startswith(tag) else (dt, kind, n, text)
            for dt, kind, n, text in tl]


def main():
    args = sys.argv[1:]
    record = "--no-record" not in args
    args = [a for a in args if a != "--no-record"]
    if len(args) != 3 or args[1] not in KINDS:
        sys.exit(__doc__)
    late = future_end(args[2])
    if late:
        sys.exit(late)
    print(write(args[0], args[1], args[2], record=record))


if __name__ == "__main__":
    main()
