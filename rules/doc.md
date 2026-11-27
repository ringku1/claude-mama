# Explaining a goal's work (`/mama doc`)

For `/mama doc [<slug>]`: one page explaining everything a goal built or found, so a new teammate understands it in one read. Works on open and closed goals, from any session.

- **Which goal:** as in `ask` (`rules/ask-test.md`), named in the reply's first line.
- **Read-only:** no edits to the goal's code, `plan.md`, `log.md` or `overview.md`. Only the page (`<store>/<slug>/doc.html`) and its link (`doc.url`) are written, both through `scripts/doc-save.py`, plus a temporary detached worktree for read-only agents when the goal's own is gone, removed after. Work found wrong or missing: say so and offer `/mama change <slug> …` (open goal) or a new goal (closed).

- **Cost:** every step re-reads this session's history. If the session has done other work, suggest in the first line that a fresh session is cheaper, then carry on.
- **A page is on record** (`doc.html`) and the goal's branch is still at the commit it names: copy it to a scratch file and update it with what's new (decisions, answers, status), don't rebuild. Branch moved, no commit named, or no branch: rebuild.

## 1. Gather the record

Cheapest first: `overview.md` → `plan.md` (criteria and evidence, steps and notes, Parked) → `log.md` (`^D` decisions with reasons, `^F` findings, `db:` lines, last `hunt` rounds) → `tests.md` → the code: the goal's worktree if it exists, else the branch (`git -C <main checkout> diff --stat <base>...<branch>`, files via `git show <branch>:<path>`). For a research goal the "code" is what it studied; its findings are the content.

## 2. Research in parallel

Up to 10 changed files in one area: inline. Otherwise one read-only agent per lens, all in one message (`rules/agents.md` for model and limits). Each gets the goal line, the worktree or branch, the changed files and the relevant `D`/`F` lines, and returns plain notes (≤ ~600 words), a `file:line` for every claim:

- **Flow:** every entry point (route, screen action, command, job, event), then each function or method the goal added or changed, in call order: what it takes, does and why, returns, calls, and which errors it handles.
- **Data:** every table, view and type created or changed. Per column: type, nullable, default, key, what it holds, why (from `D … db:`), who reads or writes it. Plus indexes, constraints, the migration, what happened to existing rows. None → "no database change".
- **Depends on / used by:** modules, packages, services, config, env var *names* (never values), other branches or goals this work relies on: how it uses each, what breaks if it changes. Then what relies on this work.
- **Left to do:**
  - open criteria, unfinished or blocked steps;
  - Parked ideas;
  - known issues and follow-ups from bug hunts and the final report;
  - delivery state: pushed or not, PR open or merged (`gh`), merges still needed;
  - tests the user hasn't run yet (`tests.md`).

Record and code disagree → the code wins, and the page says so. What neither shows is "not recorded", never guessed.

## 3. Write the page

Pick one small, concrete example that runs through the page (e.g. "Rina uploads `notes.pdf`, 2 MB, to Course 12"); reuse its values in the flow, function and data sections. Sections, in order:

1. **At a glance:** what it does in 2–3 sentences; the example as a short story; status and progress; the commit the page was built from.
2. **The whole flow:** a trigger-to-result diagram (sequence or flowchart), then a numbered walk-through following the example values.
3. **Each part:** by module or screen. Per function or method: what it does and why, the example's input and output, what it calls, what can go wrong. Names in `monospace`, `file:line` in small text. A few-line snippet only when it clarifies.
4. **Data:** an entity-relationship diagram, then one table per database table with columns: column, type, can be empty, default, meaning, why. Plus an example row with the example's values, indexes and constraints, and what the migration did to existing rows.
5. **Why it's built this way:** each user decision, its reason, the rejected alternative.
6. **Depends on / used by:** a diagram, then a table: thing, how it's used, what breaks if it changes.
7. **What's left:** each item, why it matters, its next action.
8. **Words used:** a one-line definition of each term used.

Plain words: short sentences; each technical term explained on first use; no plan or log IDs; no secrets, keys, env values or customer data.

One self-contained HTML file: inline CSS, light and dark themes, no scripts loaded from elsewhere. Diagrams are inline `<svg>` boxes and labelled arrows laid out by hand, so they draw the same on claude.ai and from disk. Artifact tool available → follow its page contract first (quickstart or design guidance); the page stays one whole `<html>…</html>` document, as `doc-save.py` refuses anything else. Big goals: one agent writes the page from the lens notes, so you don't hold the HTML; the notes go in a scratch file its brief points to.

## 4. Publish and reply

- Write the page to a scratch file (session scratchpad, else a temp folder; file tools treat `.claude/` as sensitive). Save: `bash ${CLAUDE_SKILL_DIR}/scripts/py ${CLAUDE_SKILL_DIR}/scripts/doc-save.py <store>/<slug> <scratch file>`. It refuses a page that isn't whole, has no `<svg>` diagram, uses Mermaid, loads scripts from elsewhere, or cites a `file:line` the goal's branch lacks; fix and save again. It can't tell whether a line holds what the page claims, so on an update recheck each `file:line` the changed text cites. It prints the link on record (`doc.url: …`).
- **Artifact tool available:** publish the scratch file as a private page, only after `doc-save.py` saved it and unchanged since (so it matches `doc.html`).
  - Link on record: read that artifact first (Artifact `read`), then publish with it as `url` to update the same page.
  - First publish: record the link with `doc-save.py <store>/<slug> --url <link>`.
- **No Artifact tool, or publishing declined:** give the path of `doc.html` to open in a browser.
- **Reply** with the link or path, one line on what the page covers, and what the record doesn't show.
