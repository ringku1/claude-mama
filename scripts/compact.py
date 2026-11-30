#!/usr/bin/env python3
"""Keep Claude Code's auto-compact point at the `compact_at` setting (~/.claude/mama/settings.yml).

Claude Code compacts a conversation by itself when its context reaches CLAUDE_AUTOCOMPACT_PCT_OVERRIDE
percent of the auto-compact window (it can only lower the default). mama writes that variable into the
"env" block of <claude folder>/settings.json, so it applies to every session, not only mama's.

- `compact_at: <1-100>` → the variable is set to it; `compact_at: off` → the value mama wrote is removed.
- A value the user set themselves (one mama didn't write) is never changed or removed.
- settings.json is only edited when it exists, is a JSON object, and the value has to change.
mama records the value it wrote in ~/.claude/mama/.compact-owned.

Usage: compact.py [--remove]   # apply the setting now (--remove: take mama's value out, as at uninstall)
Called by hooks/mama-hook.py on every hook run and by install.py.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fileio  # noqa: E402
import settings  # noqa: E402

KEY = "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"
OWNED = os.path.expanduser("~/.claude/mama/.compact-owned")


def settings_json():
    base = os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join("~", ".claude"))
    return os.path.join(base, "settings.json")


def _owned():
    try:
        with open(OWNED, encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def _own(value):
    try:
        if value is None:
            os.remove(OWNED)
        else:
            os.makedirs(os.path.dirname(OWNED), exist_ok=True)
            fileio.write_atomic(OWNED, value + "\n")
    except OSError:
        pass


def apply(want, path=None):
    """want: a percent (int) or None to remove mama's value. Returns a line saying what changed, or None."""
    path = path or settings_json()
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None  # missing or unreadable: never create or repair the user's settings here
    env = data.get("env", {}) if isinstance(data, dict) else None
    if not isinstance(env, dict):
        return None
    cur, owned = env.get(KEY), _owned()
    if want is not None:
        want = str(want)
        if cur not in (None, owned, want):
            return None  # the user's own value wins
        if cur == want:
            if owned != want:
                _own(want)
            return None
        env[KEY] = want
        data["env"] = env
        note = f"auto-compact set to {want}% in {path}"
    else:
        if cur is None or cur != owned:
            if owned and cur != owned:
                _own(None)
            return None
        del env[KEY]
        if env:
            data["env"] = env
        else:
            data.pop("env", None)
        note = f"auto-compact setting removed from {path}"
    fileio.write_atomic(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    _own(want)
    return note


def sync():
    """Apply the compact_at setting now."""
    return apply(settings.get("compact_at") or None)


if __name__ == "__main__":
    out = apply(None) if "--remove" in sys.argv[1:] else sync()
    if out:
        print(out)
