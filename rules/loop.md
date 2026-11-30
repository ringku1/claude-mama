# The loop

Builder and checker are apart where judgement is involved; where the proof is a command result (tests, typecheck), the command judges.

## Per step, by kind

Worker → proof → output. **Related tests** = the tests beside the touched files (`profile.md` → Map naming), plus test files naming a changed module or exported symbol (`git grep -lw <name> -- <test globs>`, one hop).
- **build**: you or a dev agent (see sizing) → step verify + related tests pass → commit.
- **fix**: same; first a test that reproduces the bug: fails before the fix, passes after; related tests pass → notes carry `failing-first: <test>` or `no test: <why>` (close-check refuses a done fix step with neither) → commit.
- **research**: you or read-only agents in parallel → findings you read yourself are `verified`; spot-check agent-reported ones; the report marks confirmed-by-you vs. reviewer-only (never verified); a citation checker only for claims in a deliverable → findings in log / deliverable.
- **document**: you or a writer agent → reader check: fits audience, meets criteria, factual claims sourced, no loop state → file at chosen path.
- **hunt**: see Bug hunt → hunt line in log.
- **decide**: you → user answer, or decision rules applied and logged → decision line.
- **release**: you → `rules/delivery.md` → push / PR.

## Sizing: who does the work

- **Tiny** (a few tool calls: one-line fix, rename, config value): main thread (an agent costs 14–36k tokens to start); the verify command is the proof. Read your diff once before committing.
- **Everything else**, mechanical included: its own agent, parallel with other ready steps, on its role's model (`rules/agents.md` → Models).
- **Judgement-heavy** (design choices, or a proof like "does this test cover the criterion?"): a dev agent builds; a separate test agent checks the tests really exercise the criterion, and may write them from it meanwhile.

## Cycle

1. **Dispatch** the ready steps in the order of plan-set's `ready:` line (longest chain first), as many as `scripts/resources.py <ready> <store> <slug>` says to `start` (`start=0` → hold, `rules/agents.md` → Concurrency), as background Agent calls in one message. Each step `running` (`step.py`; the first one sets an `approved` goal `running`); log one `dispatch` line naming them all. Refill as each returns, checking again first.
2. **Self-check**: the worker runs the cheapest checks on touched files (format, typecheck) before handing off.
3. **Verify**: run the step's verify (and checker, if needed) while others work; independent ones in parallel in the background, heavy ones queue on the lock. Status `testing`.
4. **Pass** → commit (`rules/delivery.md`), then one call: `step.py <plan> S3 done "<evidence, covered files>" --commit <sha> [--crit C2="<evidence>"]` (writes row, notes, `E` line, Criteria evidence, overview). Same call for every status change: `running`, `testing`, `fixing "<failing line>"`, `unverified "<what didn't run>"`.
5. **Fail** → focused fix: trimmed failing output, the file, expected behaviour; parallel fix agents per area. Status `fixing` (plan-set counts rounds in `att`). Trivial fixes (a checker's nit, a typo): inline, re-proven by the command only. A test that passed before (an earlier step, before a base merge) now fails, over more than 3 commits → `git bisect run <that test>` from the last good commit (skip if one run takes over 2 min); the first bad commit's intent is what the fix keeps.
6. **Flaky?** A failure that doesn't reproduce on one rerun: if it also fails on the base or its test touches no changed code, log it, don't count it; else rerun it 5 times — any failure is real. The same test flaky twice in a goal → a `P+` follow-up.
7. **Cap**: after 2 failed fix rounds, or the same error twice, rethink, never retry blindly: re-read decisions in force, check `lessons.md`, try another approach. Third failure → `blocked`, reason in log and overview "Needs your input"; continue other steps.
8. **Can't run here**: a verify needing a service or tool this machine lacks (see Environment) → status `unverified`, notes say what didn't run and where it will (e.g. CI), log it, continue. Criteria it proves get evidence `unverified: …`. At close the user must accept them (`D unverified accepted: <step ids> … (tag: user)`), or close-check refuses.

**Pipeline**: verify A while B is worked on; no phase barriers. Don't re-verify a done step whose covered files are unchanged.

## Bug hunt — capped by tier

Starts when all build and fix steps are done, before the pre-delivery gate; covers the goal's whole change. **Cap** (rounds): the `hunt_rounds_<tier>` setting (default full 2, standard 1, quick 1).

**One round** (k = 1, 2, …), both in parallel:
- **Review**: built-in `/code-review <level> <goal branch>` (Skill tool). Round 1: `high` on the goal's changes since its base (quick: `low`). Round 2+: `low` on only the fix commits since the last round, plus code they call.
- **Expectations check** (not quick): one read-only Explore agent gets the confirmed playback examples, criteria, `case:` lines and diff; for each: handled? where (file:line)? proven by which test? Returns only the gaps. Round 2+: only the fixes' cases.

**Triage every finding before fixing it**: merge findings with the same file:line or cause into one. Judge it first: if true, would it be real (below)? No → minor or trade-off, without a repro. Yes → reproduce it with a failing test or a command; not reproducible or out of scope = not a bug: log why (`F … not a bug: …`), park out-of-scope ones. A finding is **real** only when a user hits it, data is lost, wrong or exposed, a promised example fails, or a test the repo or a criterion requires is missing (fix: the test, plus code if it fails). Others (robustness past the promise, unlikely edge, naming, dead code, cleanup) are **minor**: one `P+` parked line each, for the report's follow-ups; fixed only if a line or two inside a fix step that runs anyway. A finding that reverses an earlier round's fix or decision is a **trade-off**, not real: `F … trade-off: <both sides>`, kept for the report. Minor and trade-off findings never extend the hunt.

**Fix**: each real bug → a fix step (`plan-set.py <plan> S+ kind=fix …`), test first, through the normal cycle, parallel by area. A fix for a rule or lint finding keeps the replaced code's user-visible behaviour, proven by a test. Log each round once, when it ends: `E hunt <k>: <n> found, <r> real, <x> fixed, <m> minor[, <t> trade-off] — /code-review <level> + expectations check`. Progress in between avoids `hunt <k>:` (e.g. `fixes for round 2 verified`). A test-suite run is verify, not a hunt; the close check refuses a round that doesn't name `/code-review`.

**Stop rule**: a round with **0 real** ends the hunt. Below the cap, real bugs → fix, hunt again. **Cap round** with real bugs → still fix them (failing-first), then one decision — status `waiting`, ask: deliver with the known issues listed (recommended when fixes were small) / one extra `low` round on the fixes. Log `D hunt: deliver with known issues … (tag: user)` or `D hunt: extra round … (tag: user)`; each extra round that finds real bugs needs another such D line. Never run a round past the cap unasked. The Stop hook blocks once, and the close check refuses a code goal, when a non-clean last hunt has no such decision after it (an older `D deliver with known issues … (tag: user)` still counts).

**Before the push**: hunt what will be delivered; the close check refuses a goal whose last push precedes its last hunt (push again once clean, log it). A round logged late says when it ran — `E hunt 2: … — /code-review high (ran 10:51–10:55)` — the checks order by that time. **After the push**: CI on it must be green (`rules/delivery.md` → Push); red CI is a failed verify — fix, push, check again.

**No code changed** (research, docs only): log `E hunt none: <why>`.

## Milestones and checkpoints

- Milestones are steps marked ★ in `plan.md` (`rules/planning.md`). At each ★: a **drift check** (recent work vs Goal and non-goals; correct and log if off).
- **Checkpointed mode** pauses at each ★ and once before delivery (before the push / the deliverable is final): let running steps finish, dispatch nothing new, status `waiting`, regenerate overview with what's ready to see, log `checkpoint`, wait for the user's go. Autonomous: log and continue.
- **Before delivery**: hunt clean, full gate run, every criterion evidenced. Criteria proven by judgement (behaviour read from a diff, a doc's accuracy, "the test really covers X") get one independent checker agent, unless one already covered all criteria in the final step. All proven by commands → the full gate is the check.
- Order: pre-delivery checks, then the pre-delivery checkpoint, so the user sees the result.

## Guards

- **Scope**: anything outside the goal → a `parked` line (`plan-set.py <plan> P+ "text=…"`), not work — including existing code breaking a repo rule, unless the goal is about it; new code follows the rules.
- **Budget**: mandatory; measured by the Stop hook (main thread + this goal's subagents, into the plan header each turn), not estimated. At approval set `budget=` to cover the **tokens likely** plan-set prints (S 300k, M 1M, else `L <n>k|M`; smaller is refused unless `D budget … (tag: user)` accepts it) with `auto-raise` (default: the `auto_raise` setting, filled in by plan-set; user may pick 1x–2x; `1x` = always ask). Every step update prints `budget: <pct>% of <ceiling>`, with a WARNING from 70% — read it. At 70% of the ceiling:
  - once per goal (never after a `budget auto-raised` line or a budget change since approval), ceiling below approved × auto-raise → the Stop hook raises it to approved × auto-raise and logs `D budget auto-raised to <size> (tag: auto)`; mention it in the overview's next `U` line, continue.
  - after that → stop dispatching, status `waiting`, ask: continue / cut scope / stop. On continue, raise once (`--header budget='L <n>k|M'`) to measured spend + remaining estimate + 30%, never in small steps. **Autonomous** with the rest in the approved plan may raise it itself up to 2× `approved:` (`D budget raised to … (tag: auto)`); plan-set refuses past 2× without `D budget … (tag: user)`.
- **Stop at done**: all criteria evidenced → deliver. No polish beyond the criteria.

## Interruptions

Mid-run user messages, sorted at once:
- question → answer; loop continues
- new requirement / test change / goal change → `rules/changes.md`
- stop / pause → record state, stop now
- side idea → `parked`, acknowledge in one line

## Environment

Before a verify that needs services (DB, Redis, a running app), check them with the `profile.md` command; down → report and wait; absent on this machine → `unverified` (Cycle §8). Run such verifies, and heavy ones, under `scripts/lock.py <store>/.heavy.lock` (goals share the services). So do commits whose hooks build, lint or test (lefthook, husky). Your own heavy commands count against the agent limit: run one only when `resources.py` prints `start` ≥ 1, else wait. Never start, stop, restart or reseed them.
