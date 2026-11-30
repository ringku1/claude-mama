#!/usr/bin/env python3
"""How many agents this goal may start now, from live CPU load and free memory. Linux, macOS, Windows.

Usage: resources.py <ready_steps> [store_dir] [own_slug] [--wait [minutes]]
Prints:
  limit      — agents that edit and build at once: min(cores / cores_per_agent (halved if load is high),
               free RAM GB / ram_per_agent_gb, build_agents, ready) minus steps other goals are running; ≥ 1
  running    — this goal's steps in progress (running, testing, fixing)
  start      — editing agents to start now: limit − running; 0 = hold (the machine is busy: ready steps
               wait, running ones finish). Nothing of this goal running → at least 1, so work never stalls.
  read_limit — read-only agents (research, review, test design; no local load): min(read_agents, ready)
  planner= coder= operator= effort= — the model per role and the agents' effort, on the same first
               line (a `| head -1` after a compaction still gets them)
--wait: re-measure every 20s until start > 0 or the minutes run out (default 15), then print as above.
Run it in the background while steps are held; its exit wakes the supervisor to dispatch.
The caps, per-agent shares and models come from ~/.claude/mama/settings.yml (scripts/settings.py).
"""
import glob
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fileio  # noqa: E402,F401  (UTF-8 output)
import settings  # noqa: E402


def free_ram_gb():
    """Available memory in GB, or None if this OS can't tell."""
    try:
        if os.path.exists("/proc/meminfo"):  # Linux
            m = re.search(r"MemAvailable:\s+(\d+) kB", open("/proc/meminfo", encoding="utf-8").read())
            return int(m.group(1)) / 1048576 if m else None
        if sys.platform == "darwin":  # free + inactive + speculative pages are available
            out = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5).stdout
            ps = re.search(r"page size of (\d+)", out)
            pages = sum(int(n) for n in re.findall(r"Pages (?:free|inactive|speculative):\s+(\d+)", out))
            return pages * int(ps.group(1) if ps else 4096) / 1073741824
        if os.name == "nt":
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            st = MemoryStatus()
            st.dwLength = ctypes.sizeof(MemoryStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return st.ullAvailPhys / 1073741824
    except Exception:
        pass
    return None


IN_PROGRESS = re.compile(r"^\| S\d+ .*\| (?:running|testing|fixing) \|", re.M)
POLL = 20


def others_running(store, own):
    """Steps other goals in this store are running right now (running/testing/fixing; never a
    finished one — done, unverified — nor todo/blocked/obsolete/parked)."""
    n = 0
    for plan in glob.glob(os.path.join(store, "*", "plan.md")):
        if os.path.basename(os.path.dirname(plan)) == own:
            continue
        text = open(plan, encoding="utf-8", errors="ignore").read()
        if not re.search(r"^goal: .*status: running", text, re.M):
            continue
        n += len(IN_PROGRESS.findall(text))
    return n


def own_running(store, own):
    try:
        return len(IN_PROGRESS.findall(open(os.path.join(store, own, "plan.md"), encoding="utf-8").read()))
    except OSError:
        return 0


def measure(ready, store, own, s):
    cores = os.cpu_count() or 2
    free = free_ram_gb()
    load = os.getloadavg()[0] if hasattr(os, "getloadavg") else None
    by_cpu = max(int(cores / s["cores_per_agent"]), 1)
    if load is not None and load > cores * 0.7:
        by_cpu = max(by_cpu // 2, 1)
    by_ram = max(int(free / s["ram_per_agent_gb"]), 1) if free is not None else s["build_agents"]
    here = store and os.path.isdir(store)
    others = others_running(store, own) if here else 0
    running = own_running(store, own) if here and own else 0
    limit = max(min(by_cpu, by_ram, s["build_agents"], ready) - others, 1)
    start = max(limit - running, 0) if running else min(limit, max(ready, 1))
    return {"limit": limit, "running": running, "start": min(start, ready) if ready else 0,
            "read_limit": max(min(s["read_agents"], ready), 1), "cores": cores,
            "free_ram_gb": "?" if free is None else f"{free:.1f}", "load": "?" if load is None else f"{load:.2f}",
            "other_goals_running_steps": others}


def main():
    args = sys.argv[1:]
    wait = None
    if "--wait" in args:
        i = args.index("--wait")
        nxt = args[i + 1] if i + 1 < len(args) else ""
        wait = float(nxt) if re.fullmatch(r"\d+(?:\.\d+)?", nxt) else 15.0
        del args[i:i + (2 if re.fullmatch(r"\d+(?:\.\d+)?", nxt) else 1)]
    ready = int(args[0]) if args else 5
    store = args[1] if len(args) > 1 else ""
    own = args[2] if len(args) > 2 else ""
    s, _ = settings.load()
    m = measure(ready, store, own, s)
    if wait is not None:
        end = time.time() + wait * 60
        while m["start"] == 0 and time.time() < end:
            time.sleep(POLL)
            m = measure(ready, store, own, s)
    m.update((k, s[k]) for k in ("planner", "coder", "operator", "effort"))
    print(" ".join(f"{k}={v}" for k, v in m.items()))
    if m["start"] == 0 and ready:
        print(f"hold: machine busy (load {m['load']} on {m['cores']} cores, {m['free_ram_gb']} GB free) — "
              f"start nothing now; run `resources.py {ready} <store> <slug> --wait` in the background")


if __name__ == "__main__":
    main()
