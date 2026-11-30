# Goals on disk: isolation, guards, learning

## Several goals at once

- **Worktree** (also a research goal that commits a deliverable): on the goal's branch, in the plan header; shell commands start `cd <worktree> &&`, file tools take absolute paths. Research-only goals read the main checkout.
- **Shared files** (`profile.md`, `lessons.md`, `info/exclude`, `patterns.md`): create only if absent (`set -C`), add exclude lines only if missing, edit under `scripts/lock.py <store>/.shared.lock` (`~/.claude/mama/.patterns.lock` for patterns).
- **Heavy runs:** verifies touching shared services (database, Redis), full gates, builds, e2e and commits whose hooks build or lint: under `scripts/lock.py <store>/.heavy.lock <cmd>` (shell syntax in `bash -c '…'`), yours too, only when `resources.py` says `start` ≥ 1.
- **Agent limit:** `scripts/resources.py <ready> <store> <own slug>` (`rules/agents.md` → Concurrency); its first line ends with the models (`planner= coder= operator= effort=`): dispatch on those.
- **`git fetch` / `git push`:** `git -C <main checkout> ...` (refs are shared).
- **Same branch, two goals:** the second shares the first's worktree and runs after it, never in parallel. Both overviews say one push carries both goals' commits; never push while the other goal has uncommitted work.

## Which session owns a goal

`step.py`, `log.py`, `plan-set.py` and `new-goal.py` record each write's session in `~/.claude/mama/activity.log` (`CLAUDE_CODE_SESSION_ID`; unset: warn, record nothing). Hooks claim a goal for this session only from that record; `spend.py` counts tokens from it (plus a transcript scan for goals older than `activity.log`). Goal files written otherwise leave the goal unowned and unmeasured.

Estimates use active time: `plan-set --header status=waiting` logs `E waiting`, the switch back `E resume`; questions are `Q` lines, answers `D … tag: user`.

## Guards (scripts and hooks enforce these — don't work around them)

- `plan-set.py`:
  - stamps step start/end; warns on a step started before its deps; refuses a typed end before the start (past midnight: `end=now`);
  - refuses `status=approved|running` without a mode;
  - refuses a full or standard goal's first approval without `E research …`, `E expectations …`, `E playback …` (build/fix/mixed: `E overlap …` and `E db …` before the playback) and `budget=…` in the same call; a quick goal's without its one-line playback; an issue goal's, any tier, without `E overlap …` and `E repro: …`; a budget below tokens likely without `D budget … (tag: user)`;
  - refuses `status=done` until `close-check.py` passes;
  - keeps `budget` as `~<n>k / S|M|L <n>k|M`; refuses a raise past 2× the `approved:` size without `D budget … (tag: user)`;
  - allows `pr` only as `ask-at-end | auto | none | declined | <url>`;
  - fills blank template rows on `S+`/`C+`, parks ideas with `P+`, prints the estimate, reminds of the Trello start comment;
  - warns "the Stop hook hasn't run for <n> min" when a turn ended on the goal (`E wait …` / `waiting` line over 10 min old) and `.heartbeat` is older: hooks aren't firing: check `install.py` installed them, tell the user; spend and guards below are off till then.
- `step.py`: plan-set + log in one call, same checks.
- `close-check.py` needs criteria evidence, step times, placeholders, Trello, metrics, patterns, profile (or `E profile none`). Code goals: a last hunt round with 0 real bugs or a `D hunt: deliver with known issues … (tag: user)` after it; a `D hunt: extra round … (tag: user)` before each round past the tier's cap; every round naming `/code-review` (round 1 `high` unless quick); a push after the last hunt; green CI after the last push (`E ci <sha>: green`, `E ci none: <why>`, or red with `D ci: deliver with red CI … (tag: user)`); a goal branch merged into its base but not deleted (`E branch deleted|kept …`). Issue goals: `E repro: passes` after the last fix, an `E reported <url>` per place in `issue:` after the last push, CI and repro lines. Any goal: a `.heartbeat` once a turn ended (`E wait` / `waiting` line). It refuses this goal's commits (on the branch since `started:`, also when base == branch) with attribution lines or loop internals (mama, plan.md, "step S3" / "criterion C2"; bare IDs pass). At close and every turn, the overview fails on this goal's step/log IDs, file:line refs (not URLs or host:port) or length over one screen.
- The Stop hook writes real spend to the plan header each turn end (`scripts/spend.py`); it blocks, listing every problem, when the goal:
  - is `running` at ≥70% of budget after its one auto-raise per goal (none after a budget change since approval; `rules/loop.md` → Budget);
  - has a cap hunt round with real bugs and no `D hunt: …` after it (ask: deliver with known issues / one more low round);
  - can't measure spend ("spend not measured: <error> — see ~/.claude/mama/hook-errors.log"): read that log; fix the cause if it's in this goal (e.g. plan header), else tell the user; never go on as if budget were checked;
  - is `running` without a final E line that waits (`E dispatch …`, `E wait …` or `E <what happened>; wait <what>`);
  - is quick, past `quick_tokens` or `quick_minutes` (settings), with no `D … quick …` answer (offer a full goal);
  - changed scope, went `waiting` or closed since the overview's hand-written parts were written;
  - has a user decision with no learning after it (not quick);
  - has every step done and pushed, yet is open (`running` / `waiting`, no question pending): close it (`rules/delivery.md` → Close);
  - is `done` while the close check fails.

  It blocks when the list appears or changes, never twice on one list. Hook failures never block; they go to `~/.claude/mama/hook-errors.log`. Each Stop on an open goal writes `<goal>/.heartbeat`. A turn of an open goal on a model other than the `supervisor` setting (default Opus): it tells the user, once per session and model, to type `/model <it>`.
- `cleanup.py` (`/mama done`): refuses a goal not done or aborted, or done with its PR still open (`--pr-open` overrides); deletes only work safe elsewhere (`rules/delivery.md` → Done).

## Learning the user

Beyond SKILL.md: a pattern also shapes plan and overview; explicit user instructions and repo rules beat it.
- **Learn** at once when the user corrects your work or plan, overrides a recommendation or states a preference; at close: their choices (options, mode, PR), goal size, estimate vs actual.
- **Write** with `scripts/learn.py seen|contra|stated|goal "<pattern>"`; an approval choice with `learn.py choice mode|pr|base "<value>"` (one tally line each). Reuse an existing line's exact words (learn.py refuses near-duplicates). The user overrides a line → `learn.py replace "<old line's words>" "<new pattern>"` (drops the old, states the new); never leave both. Only for this repo (branches, PR flow, tools) → `--repo <store>`: `<store>/patterns.md`, which wins here. After any user decision: learn.py, or log `E learn none`.
- **Format**: `<pattern> — <s> of <m> — last <date>`, one per line (s fits of m observations). Learned when s ≥ 3 and (s+1)/(m+2) ≥ 0.75, else under "Watching"; stated outright → learned at once (`stated`). A contradiction adds to m; two in a row move a learned line to Watching; a mostly contradicted line ((s+1)/(m+2) ≤ 0.5) is deleted. Mode, PR and base picks go only through `learn.py choice`.
- **Never** record secrets, client data or repo facts (they go in `profile.md` / `lessons.md`).

## Overview

`overview.md`'s block between `<!-- mama:auto:start -->` and `<!-- mama:auto:end -->` is generated by `step.py` / `plan-set.py` / `log.py U`; never edit inside it. Its Timeline is the `U` lines: `log.py <log> U "<plain text>"` at milestones the user cares about (part working end to end, hunt done, budget raised, pushed, blocked), a few per goal, not one per step; start and approval rows are automatic. Hand-written parts (title, Goal, Key decisions, What changed, Deliverables, Final report) are refreshed only when the plan is shown, scope changes, the goal goes `waiting`, and at close. An old overview without the markers syncs only its Status line; write the rest by hand.
