#!/usr/bin/env python3
"""Record what mama learned about the user in ~/.claude/mama/patterns.md (locked, dated, counted).

Usage:
  learn.py seen    "<pattern>" [section]   # one more consistent observation (new → Watching 1 of 1)
  learn.py contra  "<pattern>"             # the user did the opposite (counts against it; twice in a row → Watching)
  learn.py stated  "<pattern>" [section]   # the user said it outright → learned at once
  learn.py choice  <mode|pr|base> "<value>"  # what the user picked at approval: one tally line per kind
  learn.py goal    "<what it was> (<type>, <n> steps): est <m>m / <size>, actual <m>m / ~<n>k"
  … --repo <store>   # a preference that holds only in this repo: <store>/patterns.md, which wins there

A choice is tallied, not worded: `- pr: auto ×3 · ask-at-end ×1 — last <date>` (mode: checkpointed |
autonomous | quick; pr: ask-at-end | auto | none; base: a few words) — the most picked is the
recommended option next time.

Match an existing line by copying its pattern text (the part before the first " — ").
A new pattern worded like an existing one is refused with that line shown — count it there
instead, or add --new if it really is different. The previous file is kept as patterns.md.bak;
"Goals and estimates" keeps the last 12 goals.
Counts read `— <s> of <m> —`: s = times seen, m = all observations (old `<n>/<m>` lines are read as s=(m+n)/2 and
rewritten on their next write). A line is learned at s >= 3 and (s+1)/(m+2) >= 0.75, else it sits in Watching;
a seen/contra that crosses that moves it to [section] (default "How you like things done") or back.
seen/stated of `mode:`/`pr:`/`base:` text is refused: use `choice`.
Sections: "Choices you make", "How you like things done", "Corrections you've made".
"""
import datetime, difflib, os, re, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fileio  # noqa: E402

PATH = os.path.expanduser("~/.claude/mama/patterns.md")
LOCK = os.path.expanduser("~/.claude/mama/.patterns.lock")
WATCH = "## Watching (fewer than 3 observations)"
GOALS = "## Goals and estimates"
DEFAULT = "How you like things done"
STREAK = "contradicted last time"  # marks one contra since the last seen
KEEP_GOALS = 12
STOP = set("a an the and or of to for on in at by as is are be it its with when every each this that "
           "than then not no from into over under".split())
TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates", "patterns.md")


def is_learned(s, m):
    """Learned: seen 3+ times and the smoothed (Laplace) rate (s+1)/(m+2) is at least 75%."""
    return s >= 3 and (s + 1) / (m + 2) >= 0.75


def find(lines, text):
    key = text.strip().lower()
    for i, l in enumerate(lines):
        if l.startswith("- ") and l[2:].split(" — ")[0].strip().lower() == key:
            return i
    return None


def words(text):
    return {w[:-1] if len(w) >= 3 and w.endswith("s") and not w.endswith("ss") else w
            for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP}


def similar(lines, text):
    """An existing pattern line worded much like `text` (outside Goals and estimates), or None."""
    new, sec = words(text), ""
    for l in lines:
        if l.startswith("## "):
            sec = l
        if sec == GOALS or not l.startswith("- ") or l.startswith("- <"):
            continue
        old_text = l[2:].split(" — ")[0]
        old = words(old_text)
        shared, short = len(new & old), min(len(new), len(old))
        if (shared >= 3 and shared / max(short, 1) >= 0.7) or (2 <= short <= 3 and shared == short) or \
                difflib.SequenceMatcher(None, text.lower(), old_text.lower()).ratio() >= 0.8:
            return l
    return None


def save(lines):
    if os.path.exists(PATH):
        shutil.copyfile(PATH, PATH + ".bak")
    text_out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
    fileio.write_atomic(PATH, text_out.rstrip("\n") + "\n")


def trim_goals(lines):
    try:
        h = lines.index(GOALS)
    except ValueError:
        return
    j = h + 1
    while j < len(lines) and not lines[j].startswith("## "):
        j += 1
    rows = [i for i in range(h + 1, j) if lines[i].startswith("- ")]
    for i in reversed(rows[:-KEEP_GOALS] if len(rows) > KEEP_GOALS else []):
        del lines[i]


def insert(lines, heading, line):
    try:
        h = lines.index(heading)
    except ValueError:
        lines += ["", heading, ""]
        h = len(lines) - 2
    j = h + 1
    while j < len(lines) and not lines[j].startswith("## "):
        j += 1
    while j > h + 1 and not lines[j - 1].strip():
        j -= 1
    lines.insert(j, line)


def section_of(lines, i):
    for j in range(i, -1, -1):
        if lines[j].startswith("## "):
            return lines[j]
    return ""


def fresh():
    """A new patterns.md from templates/patterns.md: its sections, without the comment or examples."""
    try:
        t = open(TEMPLATE, encoding="utf-8").read()
    except OSError:
        return ["# How you work", ""]
    t = re.sub(r"<!--.*?-->\s*", "", t, flags=re.S)
    return [l for l in t.split("\n") if not l.startswith("- <")]


CHOICES = {"mode": {"checkpointed", "autonomous", "quick"}, "pr": {"ask-at-end", "auto", "none"}, "base": None}
CHOICE_SECTION = "## Choices you make"


def choice(lines, key, value, today):
    """Count one more pick of `value` on the `<key>:` tally line (made if missing), most picked first."""
    head = f"- {key}: "
    i = next((n for n, l in enumerate(lines) if l.startswith(head)), None)
    counts = {}
    if i is not None:
        for v, n in re.findall(r"([^·×]+?) ×(\d+)", lines.pop(i)[len(head):].split(" — ")[0]):
            counts[v.strip()] = int(n)
    counts[value] = counts.get(value, 0) + 1
    tally = " · ".join(f"{v} ×{n}" for v, n in sorted(counts.items(), key=lambda kv: -kv[1]))
    line = f"{head}{tally} — last {today}"
    if i is not None:
        lines.insert(i, line)
    else:
        insert(lines, CHOICE_SECTION, line)
    return line


def main():
    global PATH, LOCK
    force = "--new" in sys.argv
    argv = [a for a in sys.argv if a != "--new"]
    if "--repo" in argv:
        i = argv.index("--repo")
        if i + 1 >= len(argv):
            sys.exit(__doc__)
        store = argv[i + 1]
        del argv[i:i + 2]
        PATH, LOCK = os.path.join(store, "patterns.md"), os.path.join(store, ".shared.lock")
    if len(argv) < 3 or argv[1] not in {"seen", "contra", "stated", "goal", "choice"}:
        sys.exit(__doc__)
    if argv[1] == "choice":
        if len(argv) != 4 or argv[2] not in CHOICES:
            sys.exit(f"usage: learn.py choice <{'|'.join(CHOICES)}> \"<value>\"")
        key, value = argv[2], " ".join(argv[3].split()).lower()
        if CHOICES[key] is not None and value not in CHOICES[key]:
            sys.exit(f"REFUSED: {key} is one of {' | '.join(sorted(CHOICES[key]))}")
        if not value or "×" in value or "·" in value or " — " in value:
            sys.exit("REFUSED: a choice is a few plain words")
    kind, text = argv[1], " ".join(argv[2].split())
    mt = re.match(r"(mode|pr|base):", text.lower())
    if kind in ("seen", "stated") and mt:
        sys.exit(f"REFUSED: {mt.group(1)} picks are tallied, not worded: learn.py choice mode|pr|base \"<value>\"")
    section = "## " + (argv[3] if len(argv) > 3 else DEFAULT)
    today = datetime.date.today().isoformat()
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(LOCK, "a+") as lk, fileio.locked(lk):
        lines = open(PATH, encoding="utf-8").read().split("\n") if os.path.exists(PATH) else fresh()
        if not os.path.exists(PATH) and PATH != os.path.expanduser("~/.claude/mama/patterns.md"):
            lines = ["# How you work in this repo (wins over ~/.claude/mama/patterns.md here)"] + lines[1:]
        if kind == "choice":
            out = choice(lines, argv[2], " ".join(argv[3].split()).lower(), today)
        elif kind == "goal":
            insert(lines, GOALS, f"- {text} — last {today}")
            trim_goals(lines)
            out = lines[[i for i, l in enumerate(lines) if l.startswith(f"- {text}")][-1]]
        else:
            i = find(lines, text)
            if i is None and kind == "contra":
                sys.exit(f"not found: {text!r}. To record what the user wants instead, use: learn.py seen \"<their preference>\"")
            near = similar(lines, text) if i is None and not force else None
            if near:
                print(f"SIMILAR, not added: {near}\nCount it there: learn.py {kind} \"{near[2:].split(' — ')[0]}\" "
                      "— or, if it really is a different pattern, rerun with --new.")
                sys.exit(2)
            old = lines.pop(i) if i is not None else None
            where = section_of(lines, i) if i is not None else WATCH
            if old and " — stated — " in old and kind != "stated":
                # a stated preference keeps its status; only the date moves
                if kind == "contra":
                    print(f"NOTE: the user went against a stated preference — ask once if it changed: {text}")
                lines.insert(i, re.sub(r" — last \S+$", f" — last {today}", old))
                save(lines)
                print(lines[i])
                return
            sn, m, streak = 0, 0, 0
            if old:
                c = re.search(r" — (\d+) of (\d+) — ", old)
                o = re.search(r" — (\d+)/(\d+) — ", old)
                if c:
                    sn, m = int(c.group(1)), int(c.group(2))
                elif o:  # old n/m (seen − contra / all): seen = (m + n) / 2
                    sn, m = (int(o.group(2)) + int(o.group(1))) // 2, int(o.group(2))
                elif " — stated — " in old:
                    sn, m = 3, 3
                streak = 1 if STREAK in old else 0
            if kind == "stated":
                line, where = f"- {text} — stated — last {today}", (section if where == WATCH or not old else where)
            else:
                # a seen resets the contradiction streak; two contras in a row demote a learned line
                sn, m = (sn + 1, m + 1) if kind == "seen" else (sn, m + 1)
                streak = streak + 1 if kind == "contra" else 0
                if kind == "contra" and where != WATCH and streak >= 2:
                    where, streak = WATCH, 0
                if is_learned(sn, m):
                    if where == WATCH:
                        where = section
                else:
                    where = WATCH
                line = f"- {text} — {sn} of {m}" + (f" — {STREAK}" if streak else "") + f" — last {today}"
                if kind == "contra" and (sn + 1) / (m + 2) <= 0.5:
                    print(f"dropped: {text} (contradicted)")
                    line = None
            if line:
                insert(lines, where, line)
            out = line or ""
        save(lines)
    print(out)


if __name__ == "__main__":
    main()
