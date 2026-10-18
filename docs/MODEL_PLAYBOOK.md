# Model playbook: building this project without hitting usage limits

How we split the work across Claude models while building AI_DS, so the 5-hour and weekly
limits on the Claude plan last. This is about **building** the app with Claude Code and the
claude.ai Project. It is separate from the tokens the **running app** spends through its own
API key (that is controlled by `DS_BUDGET` and `ANTHROPIC_MODEL`; see the README).

## The two facts that matter

1. **Limits are shared.** Chats in the claude.ai Project and Claude Code sessions draw on the
   same plan allowance, which resets on a rolling 5-hour window and a weekly window. Switching
   models does not get you past a session or weekly limit; it only changes how fast you use it.
2. **Cost per turn is roughly: model price × everything in the context.** Opus uses several times
   more allowance per turn than Sonnet, and Sonnet more than Haiku. Every turn re-sends the whole
   conversation plus files Claude has read, so a long session gets more expensive with each message.

So the plan is: cheapest model that can do the job, small contexts, and the expensive model only
for decisions that are costly to get wrong.

## Who does what

| Role | Model | Where | Use it for |
|---|---|---|---|
| Architect | **Opus** (via `/model opusplan` + plan mode) | Claude Code | Designing a backlog item before code is written: data flow, interfaces, test plan. Plan mode uses Opus; when you approve, execution switches to Sonnet automatically. |
| Builder (default) | **Sonnet**, effort `medium` | Claude Code (set in `.claude/settings.json`) | Writing code and tests, fixing failures, most day-to-day work. |
| Test runner | **Haiku**, effort `low` | `test-runner` subagent | Running `pytest` and returning only failures, so 80 s of test output never enters the main conversation. |
| Reviewer | **Sonnet**, effort `high`, read-only | `reviewer` subagent | One review of the finished diff against `AGENTS.md`, before committing. |
| Doc writer | **Sonnet**, effort `low` | `doc-writer` subagent | README (plain language) and HANDOFF updates at the end of an item. |
| Chores | **Haiku** (`/model haiku`) | Claude Code | Dependency clean-up, CI file, renames, formatting, small mechanical edits. |
| Thinking partner | **Sonnet** by default; Opus only for a hard trade-off | claude.ai Project chat | Discussing direction, reading results, drafting prompts for Claude Code. Do not paste code or logs here; Claude Code can read the repo itself. |

Not used for this project: **Fable / Mythos-tier** models and `max` effort. The work here does not
need them, and they use the allowance fastest. Reach for `xhigh` effort on Opus only for a genuinely
hard bug.

## Backlog items (HANDOFF section 14) mapped to models

| # | Item | Plan with | Build with | Why |
|---|---|---|---|---|
| 1 | Verify live pieces (real API, caching, crawl of iab.com / ana.net) | none | Sonnet; Haiku `test-runner` | Mostly running commands and reading output. Fixes to selectors and PDF extraction are small. |
| 2 | Decide the UMD source (robots.txt, terms, `Source`, attribution line) | none | Sonnet | Small, well-specified change following an existing pattern. |
| 3 | Direct-response analysis: conversion by segment with CIs, lift/gains, fatigue, leakage check | **Opus** (plan mode) | Sonnet | New recipes and a leakage heuristic: design mistakes are expensive to undo. |
| 4 | Prompt/behaviour evals on golden questions | **Opus** (plan mode) | Sonnet | Choosing what to measure is the hard part; writing the harness is routine. Eval runs call the API key, not the plan. |
| 5 | Better retrieval (glossary term capture, embeddings as second ranker, dedupe) | **Opus** (plan mode) | Sonnet | Architecture choice with token-budget and offline consequences. |
| 6 | Interactive charts, report export, model download | Sonnet (plan mode is enough) | Sonnet | Front-end and plumbing; event contract changes need care but not Opus. |
| 7 | Hardening (containerised worker, limits, auth) | **Opus** (plan mode) | Sonnet; Opus `reviewer` pass if it touches the worker | Security work: worth the extra cost. |
| 8 | Housekeeping (duplicate `httpx`, pandas deprecation, GitHub Actions CI) | none | **Haiku** | Mechanical. |

## Session habits (these save more than model choice)

- **One backlog item per session.** Start each item with `/clear`. Use `/rename` first if you may want to come back to it.
- **Plan before anything that touches more than 2–3 files.** `/model opusplan`, then Shift+Tab into plan mode, approve the plan, let Sonnet build. Re-planning is cheaper than a wrong implementation.
- **Delegate noisy work.** Ask "use the test-runner agent" rather than running tests in the main session.
- **Point at files, do not paste them.** "See `app/agent.py`, function `run_turn`" lets Claude read only what it needs. Trim logs to the 20–30 relevant lines.
- **Do not leave a big session idle for over an hour.** The prompt cache expires and the next message re-processes the whole context. If you are coming back later, `/clear` and start from the handoff instead.
- **Prefer `/clear` to `/compact`.** Compacting reads the whole conversation to summarise it, which is itself a large request; `/clear` is free.
- **Check where usage went** with `/usage` (in Claude Code; `d`/`w` toggles day/week). It shows the share used by subagents and flags things like long context or cache misses.
- **Write specific prompts.** "Add a leakage check for post-outcome columns in `app/profiler.py` with a test" costs far less than "improve the analysis".

## Ready-to-use prompts

Start of a design-heavy item (after `/clear` and `/model opusplan`, in plan mode):

> Read docs/HANDOFF.md section 14 item 3 and AGENTS.md. Plan the implementation: files to change, new functions, the event or prompt changes, and the tests. Do not write code yet.

Build (after approving the plan, Sonnet takes over):

> Implement the approved plan. After each file, use the test-runner agent on the relevant test file. When done, run the full suite with the test-runner agent.

Finish:

> Use the reviewer agent on the diff and fix what it finds. Then use the doc-writer agent to update README.md and HANDOFF.md. Commit with a clear message.

Chores (after `/clear` and `/model haiku`):

> Do HANDOFF backlog item 8: remove the duplicate httpx dependency with uv, fix the pandas select_dtypes deprecation in app/profiler.py, and add a GitHub Actions workflow that runs `uv run pytest` and `node tests/md.test.mjs`. Use the test-runner agent to confirm.

## Configuration in this repo

- `.claude/settings.json`: default model `sonnet`, effort `medium` for everyone who opens the repo in Claude Code. Personal overrides go in `.claude/settings.local.json` (not committed).
- `.claude/agents/test-runner.md`, `reviewer.md`, `doc-writer.md`: the subagents above, each pinned to its model.
- `CLAUDE.md`: kept short on purpose, because it is loaded into every turn.

Model names change over time; run `/model` in Claude Code to see what your plan offers.
Sources: [Manage costs effectively](https://code.claude.com/docs/en/costs) ·
[Model configuration](https://code.claude.com/docs/en/model-config) ·
[Subagents](https://code.claude.com/docs/en/sub-agents) ·
[Models, usage, and limits in Claude Code](https://support.claude.com/en/articles/14552983-models-usage-and-limits-in-claude-code)
