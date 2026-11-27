# Questions

Ask only what code, docs, lessons or profile can't answer and whose answer changes the work.

## Before asking

- All research lenses have returned (`rules/research.md`). Cite findings ("Courses use soft delete (store.go:88). Lessons too?"), not "How should deletion work?"
- Thing **already exists** → lead with it: reuse, extend, or build anyway?
- **Value filter**: every option leads to the same work → decide, log (tag `inferred`), don't ask.
- **Patterns** settle what they answer (SKILL.md → Learning the user): log (tag `user`, "from patterns").
- **Cover the case map**: walk every `case:` line. Settled by code, precedent, input or patterns → decide, log (`inferred`); product-facing ones go in overview Key decisions. Open and changes the work → a question; several small ones in one area → one question, recommended handling for all.
- **Pre-mortem**: likely reasons the goal would fail are the best questions.

## Database changes — settle these first

Research found a database change (`F … db:`) → discuss the whole design **before** other questions and any plan, alone in its message: other answers depend on it.

1. **Propose it whole**, one AskUserQuestion with a preview: tables, columns (type, null, default), keys, foreign keys (on delete), indexes, constraints, enums; existing rows (default, backfill, move, delete); the migration (one file per repo rules and naming, reversible?, locks on large tables); readers and writers (queries, API shape, caches). Follow and cite repo precedent.
2. **Suggest, don't just ask**: recommend one design, offer the real alternatives (column vs table, soft vs hard delete, enum vs lookup table), each with a one-line trade-off. Options: recommended design (Recommended) · each alternative · change something.
3. **Discuss until agreed.** Fold questions and corrections into a revised proposal, shown again until approved.

Each agreed part → `D … db: <decision> (tag: user)`, then `E db: agreed <n> changes`; no change → `E db: none — <why>`. Plan approval of a build, fix or mixed goal is refused without it; the playback follows it. A later schema change, or one found mid-run, goes back to the user the same way (`D … db:` again) before any step uses it.

## Expectations — what "done right" means to the user

Settle each from input, code, precedent or patterns (cited `D … (tag: inferred)`), else ask. Inapplicable → one word in the log ("n/a: no UI"); never a vague "anything else?".

1. **Outcome**: what the user sees, gets or can do, in their words; what they check first.
2. **People & access**: who uses it, roles, what others must not see or do.
3. **Behaviour & edge cases**: open `case:` lines: empty, limits, errors, concurrency, undo, old data.
4. **Look & copy**: design or screen to follow, wording, states (loading, empty, error), what must match an existing screen.
5. **Data & interfaces**: the agreed design ("Database changes"), shapes, names, API contract, existing-client compatibility.
6. **Speed & scale**: data sizes and response times to hold; "no worse than today" counts.
7. **Must not change**: behaviour, screens, APIs, other teams' work.
8. **Proof**: tests or checks that prove it; what the user tries by hand.
9. **Delivery**: base branch, PR, where deliverables go ("Always asked").

Research goals: outcome = question answered and depth, people = readers, proof = how claims are sourced, delivery = format and path.

After the batch, log `E expectations: <n> settled, <m> asked`; plan approval is refused without it.

## Playback — confirm before planning

One AskUserQuestion previewing what the user gets:

- 4–8 **concrete, observable examples** ("A teacher with no files opens Storage → sees 'No files yet' and an Upload button"): the main path, edge cases the user cares about, one per must-not-change.
- **Not included**: non-goals, one line each.
- Options: "Yes, that's what I expect (Recommended)" / "Change something" (they type what).

Corrections → `D … (tag: user)` lines and changed examples; reshow only if one changed the outcome. Log `E playback: confirmed` or `E playback: corrected <n>`; plan approval is refused without it. Confirmed examples become the criteria (`rules/planning.md`) and what the bug hunt checks (`rules/loop.md`).

Quick goals skip the checklist log; their playback is one line ("You'll get: …" + not included), one more option set in their AskUserQuestion; vital for a page, document or review.

Standard goals (a database change makes them full): log `E db: none — <why>`, one batch, then the playback; a second batch only if an answer opens a new case.

## Always asked

| Goal | Must ask |
| --- | --- |
| build / fix / mixed | **Base branch**: repo's default (recommended), other relevant branches (current, recent), no duplicates, free text allowed; continuing an unmerged feature branch → offer "commit on <branch> itself" and "new branch off <branch>". Never assumed. **PR**: ask me at the end (recommended) / open automatically / no PR → header `pr=ask-at-end | auto | none`. No remote (`git remote` empty): don't ask; `pr=none`, commit only, say so. |
| research with a file deliverable | **Commit it?**: leave uncommitted (recommended) / commit on a branch (then base branch + PR). Plus scope, depth, output path. |
| research, findings only | Scope, depth. No git questions. |
| quick | Base branch; PR choice if it changes code. |

**After the answers:** each override of a recommendation or stated preference → `scripts/learn.py seen|stated "<pattern>"` before planning; nothing new → log `E learn none`. The Stop hook blocks until one follows the last `tag: user` decision.

**Mode** is asked only at plan approval (SKILL.md step 4), never in the batch; recommend checkpointed for a repo's first goals.

## How to ask

- AskUserQuestion: ≤4 questions per screen, 2-4 options, recommended first with "(Recommended)", one-line trade-off each.
- A Recommended option that depends on code is checked feasible first (file:line or a quick probe), else marked "unproven".
- Broad → specific, each round narrowed by answers. Ask every open checklist point, even in a third round; over ~3 rounds → propose splitting the goal. Options name concrete effects, never abstract labels.
- Log each question as a `Q` line before asking.

## After answers

- Each answer → `D` line, tag `user`.
- Unanswered and non-blocking → `D` line with your recommended default, tag `assumed`, in overview "Needs your input"; confirm it before a dependent step starts.
- Recurring answers (test style, naming) → `profile.md`, never asked again.

## Mid-run

Ask only for one-way choices (`rules/planning.md` → Reversibility), a real goal change, or a blocker you can't route around. Otherwise decide, log, flag for review in overview "Key decisions".

Autonomous with agents running: never block on AskUserQuestion. Decide reversible things (`D … (tag: assumed)`, flagged in overview), keep verifying and committing, ask only where status goes `waiting`.
