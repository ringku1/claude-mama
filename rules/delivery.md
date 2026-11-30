# Git, delivery, Trello, close

Research goals: no git. A file deliverable the user won't commit stays untracked, marked "not committed" in overview Deliverables and the final message.

## Branch setup (after plan approval)

1. Base branch = the user's answer; never assume.
2. Branch name: `profile.md` convention (default `<type>/<kebab-summary>`). Log it.
3. `git -C <main checkout> fetch origin`, then from it:
   `git worktree add --no-track <main checkout>/.claude/worktrees/mama-<slug> -b <branch> origin/<base>`
   Existing branch → worktree on it, merge latest `origin/<base>`. Record `worktree:` and `branch:` in the header.
4. Install only what verifies need; note slow installs in `profile.md`.
5. Never commit or push to the base branch or `main`.
6. **Continuing an existing feature branch** ("commit on <branch> itself"): `branch:` = it, `base:` = its PR target. Checked out in another worktree → work there (`worktree:` = that path), don't remove it at close.
7. **The user chose the default branch itself** ("work directly on main"): commit in the main checkout, `worktree: n/a`. The only case that commits to `main`; merge nothing else into it, never force-push.

## Merging the base

Before work and right before push: `git -C <main checkout> fetch origin`, then `git merge origin/<base>` in the worktree (never rebase). Conflict: keep both intents, run the conflicted files' tests, log `conflict` with the resolution; product decision needed → ask.

## Commits

- Only at stable states: the step's verify passed, touched code builds/typechecks.
- One commit per completed step (batched steps share one). Revisions are new commits; never squash or rewrite pushed history.
- Message per repo convention (`type(scope): description`), short, imperative, not `implement S3` or `wip`; body only for a non-obvious why.
- No attribution, no local artifacts, never mention mama.
- Never bypass hooks (`--no-verify`, `LEFTHOOK=0`); fix the cause.
- Record it: `step.py <plan> S3 done "…" --commit <shorthash>` (outside a step: log `E commit <shorthash>`).

## Push

Once every criterion has evidence, the hunt is clean and the milestone check passed: run `profile.md`'s full gate once (under `scripts/lock.py <store>/.heavy.lock`), merge the latest base, push (`git -C <main checkout> push -u origin <branch>`). On exit 0, log `E pushed <sha> to <branch or PR>`. No remote: commit only, `pr: none`, say so.

**Then wait for CI**: the goal is met only when its CI is green. Run `scripts/ci-wait.py <worktree> <sha> --log <log> --base <base>` in the background (log `E wait ci <sha>`); it reruns failed jobs once itself and logs `E ci <sha>: green | red | pending` (a flake: `green (flaky: …)`; red says per workflow `(also red on <base> …)` or `(green on <base>)`) or `E ci none: <why>` (no `gh` or run; say so in the report). **Red** → back to the loop (`rules/loop.md`): read `gh run view <id> --log-failed`, fix in a failing-first fix step, push, wait again. A failure not this goal's (`also red on <base>`) → ask: fix it here / deliver with red CI (`D ci: deliver with red CI … (tag: user)`). The close check refuses a code goal whose last push has no green (or accepted) CI.

## Pull request (only per the user's choice)

Header `pr`: `ask-at-end | auto | none | declined | <url>`, nothing else.
- `pr: ask-at-end` → show draft title + body; yes → open, `pr=<url>`; no → `pr=declined`, draft in the final message.
- `pr: auto` → open, `pr=<url>`.
- `pr: none` → skip.

Repo PR template if any. Short body: **What** (2-4 bullets), **Why** (1-2 lines), **How verified**, **Notes** (if any). Separate PRs for independent parts if repo rules say so. Log `pr <url>`.

## Trello (if a card is linked and a Trello connector is available)

Before saying the connector can't do something, read its write tool's action list once; what it can't set (members, custom fields, attachments) goes once in the final message, never tried as made-up actions. An issue goal's card gets only its report (`rules/issue.md` → Report). Else comment after plan approval (what will change, 1-2 lines), each push, PR and test result, and a decision changing what the card describes: ≤5 plain lines (done, test result, next). Comments only; card moves per CONTRIBUTING. Log each as `trello`; a linked card without one blocks close. No connector → list what to set in the final message.

## Close

Delivery ends at the push (and PR): close in that turn, never `waiting` on the user's review or merge; later asks reopen it (`/mama change <slug>`).

1. Regenerate `overview.md` with the Final report: built/found, how verified, `unverified` steps (what didn't run, where it will), the user's acceptance (`D unverified accepted: … (tag: user)`), decisions worth review, parked follow-ups, spend.
2. Learning, all required:
   - `<store>/lessons.md` (append under `scripts/lock.py <store>/.shared.lock`): one metrics line, then any lessons:
     `<date> <slug> <type> | steps <n> | time est <m>m critical path (sum <m>m) / actual <m>m (active <m>m) | tokens est <S/M/L> / ~<n>k | questions <n> (changed plan: <n>) | fix rounds <n> | hunt rounds <n> (real bugs <n>) | checker findings <n> | compactions <n> | wrong assumptions <n> | reversed decisions <n>`
     Actual = first to last log line, across days (log.py marks date changes); active excludes user waits and idle gaps over 2h. Tokens: close-check's `METRICS:` line (step 4; run it first).
   - `<store>/profile.md`: update facts this goal changed.
   - `~/.claude/mama/patterns.md` via `scripts/learn.py`: `choice mode|pr|base "<value>"` per approval choice (a tally, never reworded), and `goal "<kind, steps>: est <m>m critical path / <size>, actual <m>m (active <m>m) / <n>k measured"` as close-check prints it in `LEARN:` (never guessed).
3. Clean up only what this run created (step worktrees, temp files, processes), never the user's servers or containers. Goal worktree pushed, clean → `git worktree remove` (branch stays); else keep it, say where. After `git -C <main checkout> fetch --prune origin`: a branch this goal created, merged into its base (fast-forward or merged PR) → delete on origin and locally, log `E branch deleted <branch>`; one it only continued → `E branch kept: <why>`.
4. Run `bash ${CLAUDE_SKILL_DIR}/scripts/py ${CLAUDE_SKILL_DIR}/scripts/close-check.py <store>/<slug>`. It lists what's missing and prefills the metrics line for `lessons.md` (fill the `?` fields). Status `done` only when it prints OK.
5. Tell the user briefly: done, branch, PR status, overview location.

## Done (`/mama done`)

The command is the user's go-ahead to clean up finished work.

1. **Which goals:** a slug → it; `all` → every goal `scripts/list.py` shows done or aborted; nothing → this session's goal, else ask among closed goals (multiSelect).
2. **An open goal** is closed first (Close). Steps left → ask: finish / abort (`status=aborted`) and clean. Another session's running goal only if the user named it.
3. **PR merged?** A goal with a PR (`pr:`, `E pr` lines): `gh pr view <pr> --json state,mergedAt` first. Merged → do the after-merge duties `profile.md`/CONTRIBUTING name (card move to the after-merge list, merge comment; log each `trello`), then clean (deletes the merged branch). Still open → say "PR still open — run `/mama done` again after it merges"; archive anyway (`cleanup.py … --pr-open`) only if the user says so. `cleanup.py` refuses an open PR without it.
4. **Find what's outside the obvious.** The script finds the goal's worktrees (`mama-<slug>`, `-<n>` per card, `.S<n>` per step) and header `branch:`; pass the rest from `log.md` and the header: `--branch <name>` per card branch (`E pushed`, `E pr`, `branch kept`), `--branch <repo>:<name>` and `--worktree <path>` for another repo.
5. **Run** `scripts/cleanup.py <store> <slug> [--worktree …] [--branch …]` per goal. Several goals: `--dry-run` each, show them, ask once: clean (recommended) / archive only (`--archive-only`: folders only) / cancel. The script removes only what's safe elsewhere (never forced; origin branches once merged, not with an open PR; never base, default or checked-out), keeps unpushed work and says why, logs `E cleaned: …` and moves the folder to `<store>/.archive/<slug>/`.
6. **Tell the user** briefly: what was removed, kept (and why), what they decide. `ask`, `doc` and `fix` read an archived goal from `.archive/<slug>/`; `change` moves it back first; rerunning `/mama done <slug>` cleans it in place.
