# Asking about and testing a goal's work

## Asking about the work

`/mama ask [<slug>] <question>`: open or closed goals, any session.

- **Which goal:** the slug, else this session's, else the store's latest, named in the first line. Unsure → list and ask.
- **Sources, cheapest first:** `overview.md` → `plan.md` (evidence, verify, notes) → `log.md` (`grep '^D'` decisions, `^F` findings, `^Q` questions) → code (the worktree, else `git -C <main checkout> log/diff <base>...<branch>`) → `tests.md` → `lessons.md`.
- **Answer** briefly, citing sources (decision, commit, `file:line`, test). Say what the record lacks; never guess.
- **Read-only:** never edit the goal's files or code. Wrong or missing → offer `/mama change <slug> …` (open) or a new goal (closed); act once they pick.

## Testing the work

`/mama test [<slug>] [<what>]` (bare: whole goal). Goal choice as in `ask`.

1. **Scope:** criteria and steps matching `<what>` (none: all criteria); read their verify, evidence, decisions, code.
2. **Manual test guide:** the user tests in their own app; never start, stop, reseed or migrate it. Per scenario: where (URL/screen/command, branch), setup data, exact steps, expected result. Cover happy path, edges, handled errors (empty, limits, permissions); name what's out of scope.
3. **Our check, in parallel:** rerun those criteria's narrow tests in the goal's worktree, else a temporary `.claude/worktrees/mama-<slug>-test` on the branch, removed after. Shared services under `scripts/lock.py <store>/.heavy.lock`. Report pass/fail and command.
4. **Record** in `<slug>/tests.md`, not log.md (closed logs stay closed): date, scope, scenarios, automated result, later the user's report.
5. **User reports a problem:** confirm it (reproduce or read code), log it in `tests.md`, offer `/mama change <slug>` (reopens a closed goal, `rules/changes.md` step 0). Don't fix before they pick.
