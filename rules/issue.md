# Issue goals (`/mama issue`)

A reported problem (card, GitHub issue, PR comment or text), fixed end to end: check, fix, prove the fix on its own steps, report wherever reported. All else follows the normal flow and tier.

## Intake

Read each issue fully: card description, checklist, comments, attachments; `gh issue view <n> --comments`; `gh pr view <n> --comments` plus `gh api repos/<o>/<r>/pulls/<n>/comments`.

Several issues → one goal; one repro and fix step each. Collect each place it lives as a link (not a card number): card, issue, PR it was found on. Run `new-goal.py <store> <slug> fix "issue <source>" --issue "<url>, <url>"` (typed in → `--issue text`). Header `issue:` (where the report goes) replaces `trello:`: the card gets only the report.

## Check

Before any question, as research (`rules/research.md`):

1. **Overlap.** Fixed on `origin/<base>` or a PR under way (`rules/research.md` → Overlap)? Log `E overlap: …`.
2. **Reproduce** on the latest base by the issue's steps (test, command, API call, page). Read-only on the user's app and data (`rules/loop.md` → Environment); writes go in a test.
3. **Find the cause** (file:line), grep for it elsewhere: `F … cause: …`, each other place a `case:` line. "It used to work" → `git bisect run <the failing-first test, untracked>` from a known-good commit finds the breaking one; its message is the intent the fix keeps.
4. **Log one verdict:**
   - `E repro: confirmed — <what fails, how>`. Seen only in code: `confirmed — by reading <file:line>`; the failing-first test becomes the runnable repro.
   - `E repro: already fixed — <commit or PR>`.
   - `E repro: not reproduced — <what you tried>`.

At any tier, plan approval is refused without `E overlap` and `E repro`.

- **Already fixed** → ask: report and close (recommended) / look further. Closing: the report names the fixing commit or PR, template step goes obsolete, log `E hunt none: no code changed`.
- **Not reproduced** → ask, with what you tried: keep digging (what next) / ask the reporter for steps (show the comment) / close as not reproduced. Never fix the unconfirmed.
- **Confirmed** → questions per tier. Recommended base: the PR's branch if found on an open PR (`rules/delivery.md` → Branch setup), else the default. Ask the expected result if unstated. Playback: "Fixed means: <the issue's steps> → <expected result>", other places with the same cause, what's excluded. The approval shows where the report goes.

## Fix until it holds

**Plan:** per issue, one `fix` step (failing-first test of its case, then the fix; `rules/loop.md` → Per step) and one criterion: its steps now give the expected result.

**Loop:** failing verify → fix → verify. After two failures, rethink. `blocked` only with evidence and options.

**Recheck:** after the last fix step (hunt fixes included), rerun each repro as it first failed: `E repro: passes — <how>`, or `E repro: fails — <what>` and add a fix step.

The close check refuses changed code without a `passes` after the last fix. Then hunt, push, wait for green CI (`rules/delivery.md`).

## Report

Once CI is green (or `E ci none`) and any PR is open, post to each place in `issue:`, ≤5 plain lines, no goal files or step IDs: what was wrong (reporter's terms), what changed, how verified (repro, tests, CI), where (PR, or branch and commit), what to check by hand.

- **Trello card:** a comment; move it only per CONTRIBUTING.
- **GitHub issue:** `gh issue comment`. Never close it; `Fixes #<n>` in the PR body closes it on merge.
- **PR review comment:** reply in its thread (`gh api repos/<o>/<r>/pulls/<n>/comments/<id>/replies -f body=…`); never resolve it.
- **Other PR:** `gh pr comment`.
- **A PR this goal opens:** its body links every issue.
- **On merge:** the card's after-merge move and comment run at `/mama done`, which checks the PR is merged first (`rules/delivery.md` → Done).

Log each successful post: `E reported <comment url, or the place's url> — <one line>`. Not posted (no connector/access) → `E reported <url> — not posted: <why>`, text in the final message. The close check refuses an issue goal until each place has a report logged after the last push, CI result and repro.
