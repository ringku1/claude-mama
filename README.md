# mama — finish real work with Claude Code

[![test](https://github.com/ringku1/claude-mama/actions/workflows/test.yml/badge.svg)](https://github.com/ringku1/claude-mama/actions/workflows/test.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

You tell mama what you want done. It studies your code, asks you a few clear questions, makes a plan you approve, and then works until the job is finished and tested. You follow along in one short, plain-language page.

Works on **macOS, Linux and Windows**.

## Quick start

**1. Install** — pick **one** of the two ways below, not both.

**A. One line** (recommended). It also sets up git and Python if they're missing.

macOS or Linux (Terminal):

```bash
curl -fsSL https://raw.githubusercontent.com/ringku1/claude-mama/main/install.sh | bash
```

Windows (PowerShell):

```powershell
irm https://raw.githubusercontent.com/ringku1/claude-mama/main/install.ps1 | iex
```

**B. As a Claude Code plugin.** You still type `/mama`; the command menu lists it as `/mama:mama`, the long form to use only if another `/mama` exists. You need git and Python 3.8+ already; on Windows, also [Git for Windows](https://gitforwindows.org).

```bash
claude plugin marketplace add ringku1/claude-mama
claude plugin install mama@claude-mama
```

To switch from one way to the other, remove the first one before installing the second (see "Remove").

**2. Restart Claude Code.**

**3. Open your project in Claude Code and type** `/mama` followed by what you want:

```
/mama add a price filter to the course list
/mama the login button does nothing — see https://github.com/you/app/issues/42
/mama quick fix the typo on the pricing page
```

That's it. mama asks you questions, shows you its plan before it starts, and tells you when it's done.

Don't have Claude Code yet? Get it at [code.claude.com](https://code.claude.com).

## Everyday use

| Type | To |
| --- | --- |
| `/mama <what you want>` | start a piece of work |
| `/mama quick <small task>` | do a small task with fewer questions |
| `/mama status` | see progress and when it will finish |
| `/mama ask <question>` | ask about the work ("why did you choose X?") |
| `/mama test` | get steps to try it yourself, plus an automatic re-check |
| `/mama doc` | get one page that explains the whole work in plain words: the flow with diagrams, each function, each database column and why, what it depends on, and what's left |
| `/mama issue <card, issue or PR>` | fix a reported bug: it reproduces it first, fixes and re-tests until the issue's own steps pass, then comments the result on the card, issue and PR |
| `/mama done [<goal> or all]` | you accept finished work: it closes the goal if it's still open; with a pull request, it waits until that's merged (it says so; archive anyway only if you ask), then does your team's after-merge steps (card move, comment), removes its worktrees, deletes its branches that are safe to delete (pushed; on GitHub only once merged), and moves its folder to `.claude/mama/.archive/`. Anything with unsaved or unpushed work is kept and named |
| `/mama fix` | fix what a test or review found |
| `/mama change <what>` | change the plan |
| `/mama pause` · `/mama resume` · `/mama list` | pause, continue, or see all work |

Your progress page is `.claude/mama/<name>/overview.md` inside your project.

## Update

Your notes in each project are kept.

**One-line install: automatic.** Once a day, in the background, mama checks for a new version and updates itself; the next session uses it. It leaves the folder alone if you changed files in it. To turn it off, set `auto_update: off` in `~/.claude/mama/settings.yml`.

To update right away, run the install line again, then restart Claude Code:

macOS or Linux:

```bash
curl -fsSL https://raw.githubusercontent.com/ringku1/claude-mama/main/install.sh | bash
```

Windows (PowerShell):

```powershell
irm https://raw.githubusercontent.com/ringku1/claude-mama/main/install.ps1 | iex
```

**Plugin: turn on auto-update once.** In Claude Code, type `/plugin`, open **Marketplaces**, pick **claude-mama** and choose **Enable auto-update**. Claude Code then brings in each new version when it starts (it's off by default for marketplaces outside Anthropic's own).

To update right away, then restart Claude Code:

```bash
claude plugin marketplace update claude-mama
claude plugin update mama@claude-mama
```

## Remove

Your notes in each project are kept.

**One-line install:**

macOS or Linux:

```bash
curl -fsSL https://raw.githubusercontent.com/ringku1/claude-mama/main/install.sh | bash -s -- --uninstall
```

Windows (PowerShell):

```powershell
$env:MAMA_UNINSTALL=1; irm https://raw.githubusercontent.com/ringku1/claude-mama/main/install.ps1 | iex
```

**Plugin:**

```bash
claude plugin uninstall mama@claude-mama
```

## If something goes wrong

| You see | Do this |
| --- | --- |
| `/mama` isn't recognised | Restart Claude Code. Still missing? Paste the install line again. |
| macOS: "Command Line Tools" window opened | Click Install, wait for it to finish, then paste the install line again. |
| Windows: "not available — open a new PowerShell window" | Close PowerShell, open a new one, paste the install line again. |
| Linux: asks for your password | It's installing git or Python for you; type your password. |
| mama stopped working after Python moved or was upgraded | Paste the install line again. |
| "the mama@claude-mama plugin is enabled" | You have both ways installed. Keep one: uninstall the plugin, or remove the one-line install. |
| A problem with mama's checks at the end of a turn | Look in `~/.claude/mama/hook-errors.log`; the hooks write their errors there and never block you. |

---

## Details

### What the installer does

1. Installs anything missing:
   - **git** and **Python 3.8+**: Homebrew or Apple's Command Line Tools on macOS, your package manager on Linux (apt, dnf, yum, pacman, zypper or apk), `winget` on Windows.
   - **Windows only:** Git for Windows, which also gives Claude Code the Bash tool it needs there.
2. Downloads mama to `~/.claude/skills/mama` (`%USERPROFILE%\.claude\skills\mama` on Windows; `$CLAUDE_CONFIG_DIR/skills/mama` when that is set). If something else is already there, it's moved aside, not deleted.
3. Registers three Claude Code hooks in `~/.claude/settings.json` (or `$CLAUDE_CONFIG_DIR/settings.json`). It keeps your other settings; the first install saves your original file as `settings.json.bak`. It also sets Claude Code's auto-compact point from the `compact_at` setting (below). After a compaction or a `claude --resume`, the hooks remind the session of its open goals and of agents a resumed session may have lost. The hooks call Python by its full path, so they work in any shell. Claude Code also loads the folder as plugin `mama@skills-dir`, so each hook may be registered twice; that plugin copy sees these hooks and steps aside, so each runs once.
4. From then on the hooks keep it current: at most once a day they start a quiet background update (`git` fast-forward of `main`, then the installer again so the hooks match the release). It skips a folder with local changes or on another branch, and `auto_update: off` in `~/.claude/mama/settings.yml` turns it off.

It stops with nothing changed if `settings.json` isn't valid JSON, and refuses to add hooks when the mama plugin is enabled. When an update fails, the message says why (local changes, no connection, and so on).

### How it works

- **Research first.** Parallel read-only agents map the code the work touches, and every case it must handle, before asking anything. It also checks that the work isn't already on main or in a pull request, even when you bring a ready brief.
- **Database design agreed first.** If the work needs database changes, mama proposes the whole design — tables, columns, indexes, what happens to existing rows, the migration — with a recommendation and the alternatives, and discusses it with you until you agree. Only then does it plan, and any later change to that design comes back to you.
- **Questions that pin down what you expect.** Multiple choice, each with a recommended answer, covering a fixed checklist: the outcome, who uses it, edge cases, look and wording, data, speed, what must not change, and how it's tested. Then it shows you "here's exactly what you'll get" as concrete examples to confirm or correct before planning. It remembers your preferences (`~/.claude/mama/patterns.md`, plus a project's own in its `.claude/mama/patterns.md`) and counts your usual picks, so it recommends what you usually choose; a preference counts as learned only once it has held at least 3 times and in most observations.
- **A wide plan, run in parallel.** Steps own separate files, so many run at once, each on the model its role needs (Fable plans, Sonnet writes code, Opus supervises, researches and reviews). Before starting each agent, mama measures CPU load and free memory: on a busy machine ready work waits while running agents finish, and more start as it frees up. The plan is checked as a graph: a dependency cycle is refused, steps that can run at the same time may not own the same files, and every case research found must be handled somewhere in the plan. Ready steps start longest chain first, and time estimates come from that chain.
- **Evidence, not claims.** A step is done when its check passes. After building, it hunts for bugs (a code review plus a check of every promised example and edge case), fixes the reproduced bugs that matter (minor ones become listed follow-ups), and hunts again until a round comes back clean, all before anything is pushed. If the fixes keep making new bugs, it stops and asks — usually to simplify. A regression ("it used to work") is found with `git bisect`. After pushing, it waits for your CI, reruns a failed job once to tell a flaky test from a real failure, and says whether the same check is also red on the base branch; red CI caused by the work sends it back to fixing, so the work closes only when CI is green and a final check passes — and it closes right then, instead of waiting on your review. A branch already merged into its base is deleted, so none is left behind.
- **Measured cost and time.** It reads real token spend. The budget you approve starts from what your past goals in this repo really took, sized so about 4 in 5 of them would have fitted. At 70% of it mama raises the budget once by itself (to 1.5× of what you approved, set at approval; not after you've changed the budget), and the next time asks you; when running on its own it may still go up to 2× for work you already approved and tells you — never further without asking.
- **Reported bugs, closed the loop.** `/mama issue` reads the card, issue or PR in full, checks that the bug isn't already fixed, and reproduces it before asking anything; if it can't, it asks you instead of guessing a fix. Once fixed, it reruns the issue's own steps on the final code. When CI is green, it comments on every place the bug was reported: what was wrong, what changed, how it was verified, where to look, and what to check by hand.
- **Sized to the task.** Small tasks run as quick goals, most as standard, and only database, security or multi-module work as full goals; the bug hunt stops after one round (two for full goals; both are settings) and then asks you, instead of looping.
- **Safe by default.**
  - Each piece of work gets its own git branch and worktree.
  - It stops at `git push` and opens a pull request only if you say so.
  - It never touches your running servers or shared databases, and adds no AI credit lines to commits.

### Where things live

- **In each project:** `.claude/mama/` holds an `overview.md` (for you), plus `plan.md` and `log.md` (for mama) per piece of work, `doc.html` when you ask for `/mama doc` (also published as a private claude.ai page when Claude Code can), and `profile.md` and `lessons.md` for the project. `/mama done` moves a finished goal's folder into `.archive/`. mama keeps these out of git automatically.
- **Your machine:** `~/.claude/mama/settings.yml`, your settings (below); `~/.claude/mama/patterns.md`, how you like to work (you can edit it; the version before mama's last change is kept as `patterns.md.bak`), and `activity.log`, which records which session wrote to which piece of work. It decides which work the hooks treat as a session's own, and cost counts the sessions recorded there (plus a transcript scan only for work started before `activity.log` existed).
- **The skill:** `SKILL.md` (the flow, loaded on every `/mama`), `rules/` (read at the step that needs them), `scripts/`, `hooks/`, `templates/`.

### Settings

Everything you can change is in one file, `~/.claude/mama/settings.yml`. mama creates it with every setting at its default and a comment on each. Edit a value and the next `/mama` turn uses it; delete a line to go back to the default. Updates never overwrite it, and a value mama can't read is ignored and named at the start of the next goal.

| Setting | Default | What it does |
| --- | --- | --- |
| `supervisor` | `opus` | Model of the main thread. `/mama` turns start on Opus; when a turn runs on another model, the Stop hook tells you to type `/model <it>` (`off`: no note). |
| `planner` · `coder` · `operator` | `fable` · `sonnet` · `opus` | Models for drafting plans · writing code · research, checks, reviews and docs. |
| `effort` | `medium` | Effort of every agent. |
| `build_agents` · `read_agents` | `8` · `8` | Most agents at once that build, and that only read. |
| `cores_per_agent` · `ram_per_agent_gb` | `2` · `1.5` | What each building agent needs. Before each start mama measures CPU load and free memory: when the machine is busy, ready work waits while running agents finish, and more start when it frees up. |
| `auto_raise` | `1.5x` | At 70% of the budget, raise it once by itself to approved × this (`1x`: always ask; up to `2x`). |
| `hunt_rounds_quick` · `_standard` · `_full` | `1` · `1` · `2` | Bug-hunt rounds before mama asks whether to deliver. |
| `quick_tokens` · `quick_minutes` | `300k` · `30` | Past either, a quick goal is offered to continue as a full one. |
| `compact_at` | `40` | Claude Code compacts a conversation by itself at this % of its context window, in every session (it sets `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` in `~/.claude/settings.json`). `off` leaves Claude Code's default. A value you set there yourself is never changed, and uninstalling removes mama's. |
| `auto_update` | `on` | The daily background update of a one-line install. |

Budget sizes: S up to 300k tokens, M up to 1M, L a number with a unit you set at approval (`L 800k`, `L 1.5M`). The references in `rules/planning.md` come from real runs on one project; yours are learned in `lessons.md`.

### Not supported

claude.ai chat and Claude Code on the web: mama needs your personal skills folder and its hooks, which those don't load.

### Development

Run all the tests with `python3 tests/test_mama.py`. They run every script and hook in a throwaway home folder and never touch your real `~/.claude`. CI runs them on Linux (Python 3.8 and current), macOS and Windows, and also tests the one-line installers there.

End-to-end evals in `evals/` run real `/mama` sessions in throwaway repos and grade what happened (the questions asked, the files written, what stayed unchanged). Run them with `claude plugin eval . --scaffold --trust-plugin --allow-tools Bash Write Edit --no-publish`. On a Linux host that restricts user namespaces (recent Ubuntu), the runner's nested sandbox stops every shell command inside the evals, so the cases that run scripts fail there; run them on another machine.

Issues and pull requests are welcome. Keep changes small and add a test for any script or hook change. `SKILL.md` and `rules/` are read by the model on every run, so keep them short and current.

## License

[MIT](LICENSE)
