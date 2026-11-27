# Agents and resources

## Models

Each role has one model, set in the user's `~/.claude/mama/settings.yml` (default in the table). `new-goal.py` and `resources.py` print the ones in force: use those. The user's own instructions win over both.

| Role | Setting (default) | Who |
| --- | --- | --- |
| Supervision | `supervisor` (Opus) | You, the main thread: research synthesis, questions, dispatch, verify, record, commit, deliver. `/mama` turns start on Opus (`SKILL.md` frontmatter). A turn on another model than the setting gets a Stop-hook note telling the user to type `/model <it>`. |
| Planning | `planner` (Fable) | One planner agent drafts the plan of a standard or full goal, or of a change that adds 3+ steps (Planner, below). |
| Code writing | `coder` (Sonnet) | Agents for `build` and `fix` steps, fix rounds, test-writing agents, and the hunt's fixes. |
| Operation | `operator` (Opus) | Research lenses, `research`, `document`, `decide` and `release` step agents, checkers and test agents that check without fixing, the expectations check, re-verifying findings, and doc lenses and the doc page. |

Every spawn sets `model` from its role's setting and `effort` from `effort` (default `"medium"`). Read-only agents also set `subagent_type: Explore`. Your own small work stays with you, whatever its role: a tiny step, a trivial fix, a quick goal's 1-3 steps. A spawn costs 14–36k tokens before it works, more than that work.

## Planner

After the playback is confirmed, spawn one planner in the foreground: `subagent_type: Plan`, `model:` the `planner` setting (default `model: "fable"`), `effort:` the `effort` setting. Brief, ≤ ~150 words:

```
Goal (1 line) · tier · repo/worktree: <absolute path> (read-only)
Read: <skill dir>/rules/planning.md (Steps; Validate before showing),
<goal>/log.md (D, F, case:, playback lines), <store>/profile.md (verify commands).
Return only: criteria as `C+ "criterion=…" "proven by=…"` lines, then steps as
`S+ kind=… "title=…" deps=… "owns=…" "verify=…" est=…` lines in id order, then ≤5 lines of
risks or open questions. No prose.
```

Then check the draft against `rules/planning.md` → Validate before showing, fix what fails, and write it with `plan-set.py`. A small change asked at approval: make it yourself. A re-plan: brief the planner again with the change.

## When to spawn — parallel by default

- Every ready step goes out at once: one message, several background Agent calls. Verify each return and dispatch the next ready step right away (no waves). Inline work never holds up a dispatch.
- **Fan out inside a step too**: independent research questions, review areas or dimensions, test suites (API and web as parallel background commands), fixes for failures in different areas.
- **Doesn't fan out**: a step whose deps aren't done, two edits to the same files, verifies under the heavy lock (they queue; keep them short).
- One agent takes several steps only when they are tiny and touch the same files. Step sizing and when checkers are required: `rules/loop.md`.

## Concurrency

Load decides how many agents run. Before every dispatch or refill, run `scripts/resources.py <ready steps> <store> <own slug>`; it measures CPU load and free memory now:
- `start=N`: editing agents to start now — `limit` (min of ready, cores ÷ `cores_per_agent` (halved under high load), free RAM ÷ `ram_per_agent_gb`, `build_agents`, minus other goals' running steps) less this goal's steps in progress. Start exactly that many.
- `start=0` with a `hold:` line: the machine is busy. Start nothing; the ready steps stay `todo` and the running ones finish (never stop an agent to free the machine — its work is lost). Run `resources.py <ready> <store> <slug> --wait` as a background command (one at a time) and log `E wait machine busy`; when it exits, or an agent returns, check again and start what it allows. So the count shrinks while the machine is busy and grows back when it frees up.
- `read_limit=M`: read-only agents (research, review, test design; no local load): min(ready, `read_agents`).

- Heavy verifies (full build, e2e) and anything touching shared services run one at a time across all goals: `scripts/lock.py <store>/.heavy.lock <cmd>`.
- All agents of a goal work in the goal's worktree (absolute path in the brief).
- **Parallel editing agents share it** when their `owns` are disjoint files or directories at any depth (e.g. two modules, a test and its code); a step worktree costs a fresh install. No agent commits; each runs only its own area's checks; after its verify you commit the step with `git add <its owns>`. Generated files have one owner, or you regenerate them once after the parallel steps land. A typecheck error in another agent's files is reported, not fixed.
- Only when owns must overlap, or a step needs its own build state, a parallel editing agent gets a step worktree from the goal branch: `git -C <goal worktree> worktree add <goal worktree>.<step> -b <branch>-<step>`. Never the Agent tool's worktree isolation (it branches from the session's checkout, not the goal branch). Merge each into the goal branch in planned order, resolve conflicts yourself, then remove the step worktree and branch.

## Brief (what an agent receives) — ≤ ~300 words

```
Goal (1 line): ...
Repo: <absolute path> — work only here.
Your step: <id> <title> — <kind>
You own: <files/dirs>; don't edit anything else.
Done when: <criterion> — proven by: <verify command>
Relevant decisions: D3 <choice>, D7 <choice>
Relevant findings: F2 <claim — file:line>
Repo rules: <the 1-3 that matter, e.g. "use the api-module skill">
Rules: no commits (orchestrator commits); no git stash/checkout/reset/restore/switch (shared worktree); no tracking-file edits; quiet commands, failures only.
Return ≤10 lines: done? · files changed · verify result (pass/fail + key line) · issues/decisions you had to make.
```

Research-lens brief: `rules/research.md`. Test-agent brief: same frame, but "Check, don't fix: run <verify>, read the diff for <files>, judge whether the test really exercises <criterion>. Return pass/fail + evidence."

Read-only agents (research lenses, checkers, reviewers) spawn with `subagent_type: Explore` and a short brief (≤ ~150 words: question, scope, return shape). A spawn costs 14–36k tokens before any work, so anything a handful of tool calls can do stays in the main thread. Never pass the conversation, the whole plan or the log. Agents never write `plan.md`, `log.md` or `overview.md`; you record what they report.

## Token hygiene (for you and agents)

- Search, then read line ranges, not whole large files.
- Quiet commands: `-q`, failures only, `| tail -n 40`; long output → file, read only on failure.
- Narrow tests per step; full gate once before delivery.
- Reuse `log.md` findings instead of re-reading code.
