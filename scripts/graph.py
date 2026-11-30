#!/usr/bin/env python3
"""Step graph checks for plan-set.py: deps, owns conflicts, ready order, research case coverage.

All functions take the plan text (or the log text); one-line messages, n <= ~50 steps, O(n^2) at worst.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from estimate import FINISHED, expand, minutes, table  # noqa: E402

DEAD = FINISHED | {"obsolete"}  # steps that no longer run or block
NOT_LIVE = DEAD | {"parked"}
RUNNING = {"running", "testing", "fixing"}


def steps(text):
    """{id: {deps, owns, est, status}} in plan order."""
    hdr, rows = table(text, "Steps")
    i = {k: n for n, k in enumerate(hdr)}
    out = {}
    for r in rows:
        g = lambda k: r[i[k]] if k in i else ""
        out[r[0]] = {"deps": [d for d in expand(g("deps"))], "owns": owns_of(g("owns")),
                     "est": minutes(g("est")), "status": g("status")}
    return out


def owns_of(value):
    """Normalised paths from a comma-separated owns cell; non-path values (no / and no .) are ignored."""
    out = []
    for p in (value or "").split(","):
        p = p.strip().strip("`")
        if "/" not in p and "." not in p:
            continue
        p = re.sub(r"^(\./)+", "", p)
        p = re.sub(r"(/\*\*|/\*|/)+$", "", p)
        if p:
            out.append(p)
    return out


def overlap(a, b):
    return any(x == y or x.startswith(y + "/") or y.startswith(x + "/") for x in a for y in b)


def check_deps(text, sid):
    """Error message for step `sid`'s deps (unknown, itself, cycle), or None."""
    g = steps(text)
    if sid not in g:
        return None
    bad = [d for d in g[sid]["deps"] if d not in g]
    if bad:
        return f"REFUSED: unknown deps {', '.join(bad)}"
    if sid in g[sid]["deps"]:
        return f"REFUSED: {sid} depends on itself"
    seen = set()

    def walk(cur, path):
        for d in g[cur]["deps"]:
            if d == sid:
                return path + [sid]
            if d not in seen:
                seen.add(d)
                found = walk(d, path + [d])
                if found:
                    return found
        return None

    cyc = walk(sid, [sid])
    return f"REFUSED: dependency cycle {'→'.join(cyc)}" if cyc else None


def deps_problems(text):
    """Every step's deps problem (unknown, itself, cycle), each once: a cycle is named from its first step."""
    out, named = [], set()
    for sid in steps(text):
        msg = None if sid in named else check_deps(text, sid)
        if not msg:
            continue
        if " cycle " in msg:
            named |= set(msg.split(" cycle ", 1)[1].split("→"))
        msg = msg.replace("REFUSED: unknown deps", f"REFUSED: {sid} has unknown deps")
        if msg not in out:
            out.append(msg)
    return out


def ancestors(g):
    """{id: set of every step it reaches through deps}."""
    memo = {}

    def up(s, active=()):
        if s not in memo:
            acc = set()
            for d in g[s]["deps"]:
                if d in g and d not in active and d != s:
                    acc |= {d} | up(d, active + (s,))
            memo[s] = acc
        return memo[s]

    return {s: up(s) for s in g}


def conflicts(text):
    """[(a, b, path)] for live steps that can run together and own overlapping paths."""
    g = steps(text)
    live = [s for s in g if g[s]["status"] not in DEAD | {"parked"} and g[s]["owns"]]
    anc = ancestors(g)
    out = []
    for i, a in enumerate(live):
        for b in live[i + 1:]:
            if a in anc[b] or b in anc[a] or not overlap(g[a]["owns"], g[b]["owns"]):
                continue
            path = next(x for x in g[a]["owns"] for y in g[b]["owns"]
                        if x == y or x.startswith(y + "/") or y.startswith(x + "/"))
            out.append((a, b, path))
    return out


def warn_conflicts(text):
    """Print up to 3 WARNING lines, then `… and <n> more`."""
    c = conflicts(text)
    for a, b, p in c[:3]:
        print(f"WARNING: {a} and {b} can run together but both own {p} — re-split or add a dep")
    if len(c) > 3:
        print(f"… and {len(c) - 3} more")


def approval_conflicts(text, log):
    """Refusal message while conflicts remain and no `D… owns … (tag: user)` line accepts them."""
    c = conflicts(text)
    if not c or re.search(r"^D\d+ \S+ .*owns.*tag: user", log, re.M):
        return None
    pairs = ", ".join(f"{a}/{b}" for a, b, _ in c[:3]) + (f" +{len(c) - 3}" if len(c) > 3 else "")
    return (f"REFUSED: steps that can run together own the same paths: {pairs} — re-split or add a dep, "
            "or log `D owns … accepted (tag: user)`")


def ready_line(text):
    """`ready: S5 (chain 40m), S2 (25m)` or "": todo steps with deps finished and owns free of running steps."""
    g = steps(text)
    live = {s for s in g if g[s]["status"] not in NOT_LIVE}
    users = {}
    for s in live:
        for d in g[s]["deps"]:
            users.setdefault(d, []).append(s)
    memo, active = {}, set()

    def bl(s):
        if s not in memo:
            if s in active:
                return 0
            active.add(s)
            memo[s] = g[s]["est"] + max((bl(u) for u in users.get(s, [])), default=0)
            active.discard(s)
        return memo[s]

    busy = [g[s]["owns"] for s in g if g[s]["status"] in RUNNING]
    ready = [s for s in g if g[s]["status"] == "todo"
             and all(d not in g or g[d]["status"] in DEAD for d in g[s]["deps"])
             and not any(overlap(g[s]["owns"], o) for o in busy)]
    if not ready:
        return ""
    ready.sort(key=lambda s: (-bl(s), int(re.sub(r"\D", "", s) or 0)))
    parts = [f"{s} (chain {bl(s)}m)" if n == 0 else f"{s} ({bl(s)}m)" for n, s in enumerate(ready[:6])]
    more = f", … +{len(ready) - 6} more" if len(ready) > 6 else ""
    return "ready: " + ", ".join(parts) + more


def uncovered_cases(plan_text, log):
    """F ids of F log lines whose text has `case:` (`F4 13:21 case: …`, `F4 13:21 1942 case: …`) not
    referenced in the plan's Criteria/Steps/Parked or a D/P log line."""
    cases = re.findall(r"^(F\d+) \S+ .*?\bcase:", log, re.M)
    if not cases:
        return []
    m = re.search(r"^## Criteria\b.*", plan_text, re.M | re.S)
    hay = (m.group(0) if m else plan_text) + "\n" + "\n".join(
        l for l in log.splitlines() if re.match(r"[DP]\d+ ", l))
    return [f for f in dict.fromkeys(cases) if not re.search(rf"\b{f}\b", hay)]


def cases_refusal(plan_text, log):
    miss = uncovered_cases(plan_text, log)
    if not miss:
        return None
    return (f"REFUSED: research cases not covered by a criterion, step, decision or parked line: "
            f"{', '.join(miss)} — reference each case's F id where it's handled")
