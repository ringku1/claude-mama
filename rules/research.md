# Research

Map every branch of the work before asking anything; a case found mid-run costs a second round.

## Lenses

Read `rules/agents.md` and `profile.md` → Map (give lenses its lines as Already known; they cite code, not the map), then dispatch the **research lenses** as read-only agents in one message (`read_limit`). Meanwhile read yourself the repo rules, `~/.claude/mama/patterns.md` (learned lines only), this repo's `<store>/patterns.md` if any (it wins here), `lessons.md` and `profile.md` (create it if absent), and run the overlap check below.

| Lens | Finds |
| ---- | ----- |
| **Exists & precedent** | Whether it (or most of it) exists, shrinking or changing the goal; the closest similar feature end to end, as the template. |
| **Architecture & reach** | Every layer and module touched: data (tables, migrations, existing rows), API (routes, services, permissions, jobs, cache, events), web (routes, screens, shared components, generated clients). Every caller or consumer of what changes, by search. The **database changes** needed (tables, columns, indexes, constraints, migrations, backfills, deletes), or none. |
| **Cases** | Every branch to handle: entity variants, roles and permissions, states and transitions, tenancy, empty / limits / errors, concurrency, existing data, i18n; per input its valid and invalid classes and boundaries (0, 1, limit, limit+1); per pair of conditions the code branches on together (role × state), each combination it treats differently — never the full cross-product. Each with how the code handles it today, or "unknown". |
| **Rules & proof** | Applicable repo rules, skills, enforcement tests; how this area is tested and what tests need (DB env, fixtures). |
| **Design** (UI work) | The design screen(s): regions, states, copy; what the input asks for that the design lacks, and the reverse. |

## Overlap

Before any question on a build, fix or mixed goal: is this work already done or under way elsewhere? For each feature or card in the goal, search `origin/<base>` (`git log origin/<base> -i --grep '<keyword>'`, and whether the files you'd add exist there) and PRs (`gh pr list --state all --search '<keyword>'`). Found → change the goal (build on it, drop it, or ask) before planning. Log `E overlap: none — <what you searched>` or `E overlap: <what exists> → <what it changes>`; plan-set refuses a standard or full approval without it. A brief the user brought (findings, fixes, research done elsewhere) settles questions, not this check: the code may have moved.

## Pick the tier

Research picks it; set it before the questions (`plan-set.py <plan> --header tier=<t>`, or `new-goal.py … --tier <t>` when the input settles it):
- **full** — a database or migration change, security or permissions, or 3+ modules.
- **quick** — under ~30 min, one area (SKILL.md → Tiers).
- **standard** — everything else.

| Tier | Research | Questions | Hunt cap |
| ---- | -------- | --------- | -------- |
| quick | no lenses | base, PR, one-line playback | 1 (`low`) |
| standard | ≥1 lens | one batch, `E db` line, playback | 1 |
| full | the lenses the area needs | as many batches as needed, db design, playback | 2 |

Standard and full share the approval guards. A finding mid-run that meets a higher tier's test (a migration appears) → raise the tier, log a `D`, do what it adds.

## Ask what the work is for first

A review, audit or "check X" goal with no stated outcome (report only or fixes too; which severities; which area) gets that one question before any lens runs. Size the research to the answer.

## Size and record

Economy matters as much as coverage: standard gets one or two lenses; a big area, more agents split by module. Merge the returns yourself: findings → `F` lines (tag what you checked `verified`), each case → `log.py <log> F "case: <branch> — <how handled>"` (the text starts with `case:`, so the line reads `F4 13:21 case: …`), each needed database change → an `F … db:` line, then one `E research: <n> findings, <m> cases, <k> open` line. New or wrong facts about where areas, tests and precedents live → update `profile.md` → Map (≤15 lines, `at <sha>`). Spot-check what the plan rests on; a recommendation resting on code is checked feasible (file:line or a quick probe) or marked "unproven". Open cases feed the questions; the plan covers every case. Plan a research step only for what stays open; never re-prove a finding.

## Lens brief (≤ ~200 words)

```
Goal (1 line): ...    Repo: <absolute path> — read only, change nothing.
Lens: <Exists & precedent | Architecture & reach | Cases | Rules & proof | Design> — scope: <dirs / modules>
Already known (don't re-prove): F2 <claim>, F5 <claim>
Every caller/usage comes from a grep, not memory.
Return ≤15 lines: `claim — file:line` · `case: <branch> — handled how today (file:line) | unknown` · `db: <change needed> — why (file:line)` · open questions only the user can answer.
```
