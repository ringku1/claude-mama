#!/usr/bin/env python3
"""mama's settings: one file the user edits, ~/.claude/mama/settings.yml (created from
templates/settings.yml on first read). Flat `key: value` lines, `#` comments. A missing key gets its
default; a value that doesn't parse gets its default and is listed in `problems`.

Usage: settings.py    # prints the settings in force, one line, and any problems

Environment overrides kept from before the file: MAMA_SUPERVISOR (empty = off), MAMA_AUTO_UPDATE=0.
"""
import os
import re
import shutil
import sys

PATH = os.path.expanduser("~/.claude/mama/settings.yml")
TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates", "settings.yml")
MODEL = re.compile(r"[a-z0-9][a-z0-9.\-\[\]]*")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
ON, OFF = ("on", "true", "yes", "1"), ("off", "false", "no", "0", "")


def _model(v, off_ok=False):
    v = v.lower()
    if off_ok and v in ("off", "none", ""):
        return ""
    if MODEL.fullmatch(v):
        return v
    raise ValueError


def _int(lo, hi):
    def parse(v):
        n = int(v)
        if not lo <= n <= hi:
            raise ValueError
        return n
    return parse


def _num(lo, hi):
    def parse(v):
        f = float(v)
        if not lo <= f <= hi:
            raise ValueError
        return f
    return parse


def _factor(v):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[x×]?", v)
    f = float(m.group(1)) if m else 0
    if not 1.0 <= f <= 2.0:
        raise ValueError
    return f"{f:g}x"


def _tokens(v):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([kKmM]?)", v)
    if not m:
        raise ValueError
    n = float(m.group(1)) * {"": 1, "k": 1e3, "m": 1e6}[m.group(2).lower()]
    if n < 1000:
        raise ValueError
    return int(n)


def _onoff(v):
    v = v.lower()
    if v in ON:
        return True
    if v in OFF:
        return False
    raise ValueError


def _percent_or_off(v):
    if v.lower() in ("off", "none", "no", "false", ""):
        return 0
    n = int(v.rstrip("%"))
    if not 1 <= n <= 100:
        raise ValueError
    return n


def _effort(v):
    if v.lower() not in EFFORTS:
        raise ValueError
    return v.lower()


# key: (default, parser)
SPEC = {
    "supervisor": ("opus", lambda v: _model(v, off_ok=True)),
    "planner": ("fable", _model),
    "coder": ("sonnet", _model),
    "operator": ("opus", _model),
    "effort": ("medium", _effort),
    "build_agents": (8, _int(1, 32)),
    "read_agents": (8, _int(1, 32)),
    "cores_per_agent": (2.0, _num(0.25, 16)),
    "ram_per_agent_gb": (1.5, _num(0.25, 64)),
    "auto_raise": ("1.5x", _factor),
    "hunt_rounds_quick": (1, _int(1, 5)),
    "hunt_rounds_standard": (1, _int(1, 5)),
    "hunt_rounds_full": (2, _int(1, 5)),
    "quick_tokens": (300_000, _tokens),
    "quick_minutes": (30, _int(1, 24 * 60)),
    "auto_update": (True, _onoff),
    "compact_at": (40, _percent_or_off),
}


def parse(text):
    """(values set in the text, problems). Unknown keys and bad values are problems, not errors."""
    got, problems = {}, []
    for n, raw in enumerate(text.splitlines(), 1):
        line = re.sub(r"(^|\s)#.*", "", raw).strip()
        if not line:
            continue
        m = re.fullmatch(r"([A-Za-z_][\w-]*)\s*:\s*(.*)", line)
        if not m:
            problems.append(f"line {n} isn't `key: value`")
            continue
        key, val = m.group(1).lower().replace("-", "_"), m.group(2).strip().strip("\"'")
        if key not in SPEC:
            problems.append(f"unknown setting {key!r} (line {n})")
            continue
        try:
            got[key] = SPEC[key][1](val)
        except (ValueError, KeyError):
            problems.append(f"{key}: {val!r} isn't valid, using {fmt(key, SPEC[key][0])}")
    return got, problems


def load(path=None, create=True):
    """(settings dict with every key, problems). Creates the file from the template when it's missing."""
    path = path or PATH
    text = ""
    try:
        if create and not os.path.exists(path) and os.path.exists(TEMPLATE):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            shutil.copyfile(TEMPLATE, path)
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        pass
    got, problems = parse(text)
    s = {k: got.get(k, d) for k, (d, _) in SPEC.items()}
    if "MAMA_SUPERVISOR" in os.environ:
        s["supervisor"] = os.environ["MAMA_SUPERVISOR"].strip().lower()
    if os.environ.get("MAMA_AUTO_UPDATE") == "0":
        s["auto_update"] = False
    return s, problems


def get(key):
    try:
        return load()[0][key]
    except Exception:  # noqa: BLE001 — a broken settings file never breaks a script or hook
        return SPEC[key][0]


def hunt_cap(tier):
    return get(f"hunt_rounds_{tier}") if f"hunt_rounds_{tier}" in SPEC else 2


def fmt(key, v):
    if key == "quick_tokens":
        return f"{v // 1000}k" if v % 1_000_000 else f"{v // 1_000_000}M"
    if key == "auto_update":
        return "on" if v else "off"
    if isinstance(v, float):
        return f"{v:g}"
    if key == "compact_at":
        return f"{v}%" if v else "off"
    if key == "supervisor" and not v:
        return "off"
    return str(v)


def summary():
    """One line for the model: the settings in force (and any problems), from ~/.claude/mama/settings.yml."""
    s, problems = load()
    line = "settings (~/.claude/mama/settings.yml): " + " ".join(f"{k}={fmt(k, v)}" for k, v in s.items())
    return line + "".join(f"\nsettings problem: {p}" for p in problems)


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import fileio  # noqa: E402,F401  (UTF-8 output)
    print(summary())
