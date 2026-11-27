# Issue goals (`/mama issue`)

A reported problem (a Trello card, a GitHub issue, a PR comment, or a description) is fixed end to end. Check it first, fix it, and prove the fix on the issue's own steps. Then report back everywhere it was reported. Everything else follows the normal flow and tier.

## Intake

Read each issue in full:
- Trello card: description, checklist, comments, attachments and screenshots.
- GitHub issue: `gh issue view <n> --comments`.
- PR: `gh pr view <n> --comments`, plus review threads from `gh api repos/<o>/<r>/pulls/<n>/comments`.

Several issues → one goal, with one repro and one fix step per issue. Collect every place the issue lives, each as a link (a card number can't be reported to): the card, the issue, and the PR it was found on (a card often links one). Then run `new-goal.py <store> <slug> fix "issue <source>" --issue "<url>, <url>"` (typed in → `--issue text`). The header's `issue:` lists where the report goes. It stands in for `trello:`: the card gets one comment, the report, not delivery's start and push comments.

## Check

Do this before any question, as the research for the tier (`rules/research.md`):

1. **Overlap.** Is it already fixed on `origin/<base>`, or is a PR under way (`rules/research.md` → Overlap)? Log `E overlap: …`.
2. **Reproduce** on the latest base, by the issue's own steps: an existing test, a command, an API call, or the page in a browser. Stay read-only against the user's running app and data (`rules/loop.md` → Environment); anything that writes goes in a test.
3. **Find the cause** (file:line) and grep for the same cause elsewhere: `F … cause: …`, each other place a `case:` line.
4. **Log one verdict:**
   - `E repro: confirmed — <what fails, how>`. A cause seen only in code is `confirmed — by reading <file:line>`; the fix step's failing-first test then becomes the runnable repro.
   - `E repro: already fixed — <commit or PR>`.
   - `E repro: not reproduced — <what you tried>`.

Plan approval of an issue goal, at any tier, is refused without `E overlap` and `E repro`.

What to do with each verdict:
- **Already fixed** → ask: report it and close (recommended) / look further. If closing: the report names the commit or PR that fixed it, the template step goes obsolete, and log `E hunt none: no code changed`.
- **Not reproduced** → ask, saying what you tried: keep digging (say what you'd try next) / ask the reporter for steps (show the comment) / close as not reproduced. Never fix what you couldn't confirm.
- **Confirmed** → questions as the tier sets them.
  - Recommended base: the PR's own branch when the issue was found on an open PR (`rules/delivery.md` → Branch setup), else the default branch.
  - Ask the expected result when the issue doesn't state it.
  - Playback: "Fixed means: <the issue's steps> → <expected result>", plus the other places with the same cause, and what's not included.
  - The approval shows where the report will go.

## Fix until it holds

**Plan:**
- One `fix` step per issue: a failing-first test of the issue's case, then the fix (`rules/loop.md` → Per step).
- One criterion per issue: its own steps now give the expected result.

**Loop:** a failing verify → fix again → verify again. After two failures, rethink. `blocked` only with the evidence and options for the user.

**Recheck:** after the last fix step (hunt fixes included), rerun each issue's repro the way it first failed:
- it passes → `E repro: passes — <how>`;
- it fails → `E repro: fails — <what>`, and add another fix step.

The close check refuses an issue goal that changed code without a `passes` after its last fix. Then hunt, push, and wait for green CI (`rules/delivery.md`).

## Report

Report once CI is green (or `E ci none`) and the PR, if any, is open. Post to every place in `issue:`, in 5 plain lines or fewer, with no goal files or step IDs:
- what was wrong, in the reporter's terms;
- what changed;
- how it was verified: the repro, the tests, CI;
- where: the PR link, or the branch and commit;
- what to check by hand.

Where each report goes:
- **Trello card:** a comment. Move the card only if the repo's CONTRIBUTING says to.
- **GitHub issue:** `gh issue comment`. Never close the issue; `Fixes #<n>` in the PR body closes it on merge.
- **A review comment on a PR:** reply in its thread (`gh api repos/<o>/<r>/pulls/<n>/comments/<id>/replies -f body=…`). Never resolve the thread.
- **Any other PR:** `gh pr comment`.
- **A PR this goal opens:** its body links every issue.

Log each post once it has succeeded: `E reported <comment url, or the place's url> — <one line>`. If it couldn't be posted (no connector, no access), log `E reported <url> — not posted: <why>` and give the text in your final message. The close check refuses an issue goal until every place has a report logged after the last push, CI result and repro.
