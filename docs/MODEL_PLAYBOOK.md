# Model playbook: how we build Backstory without hitting usage limits

**How this project works:** the team does not write code. You give instructions in plain English in
the claude.ai Project "Backstory"; Claude plans, writes the code, tests it, documents it and pushes it
to GitHub. You pull the latest version to try it and tell Claude what you saw.

This page is about the usage limits of the **Claude plan** used to build the app (the rolling
5-hour window and the weekly window). It is separate from the API key the **running app** uses,
which is controlled by `DS_BUDGET` and `ANTHROPIC_MODEL` (see the README).

## The two facts that matter

1. **Everything shares one allowance.** Project chats, the work Claude does in them, and any helper
   agents it starts all count against the same 5-hour and weekly limits. A different model doesn't
   get you past a limit; it changes how fast you use it.
2. **Cost per message ≈ model price × the length of the chat so far.** Opus uses several times more
   than Sonnet, and Sonnet more than Haiku. Every message re-sends the whole conversation, so the
   50th message in a chat costs far more than the 1st.

## Setting up the claude.ai Project (one time)

1. In claude.ai, open **Projects → Create project** and name it "Backstory".
2. **Project instructions**: paste this short text (it's sent with every message, so keep it short):
   > We build the Backstory app in GitHub repo uddamchea/AI_DS. We don't code: Claude plans, codes, tests,
   > documents and pushes. Follow CLAUDE.md and docs/MODEL_PLAYBOOK.md in the repo. One backlog item
   > per chat. End each reply with a short summary and numbered "How to test" steps.
3. **Project knowledge**: add only `docs/HANDOFF.md` (or connect the GitHub repo). Don't upload the
   whole code; Claude reads it from GitHub when needed, and extra files make every message cost more.
4. Keep the HANDOFF in the Project up to date: after a big change, re-upload the latest
   `docs/HANDOFF.md` from GitHub (Claude tells you when).

## What you do

| Step | You | Time |
|---|---|---|
| 1. Ask | Start a **new chat in the Project** for each new piece of work and describe what you want, in your own words. | 1 min |
| 2. Pick the model | Use the model picker on the chat. **Sonnet** for most requests. **Opus** only for the bigger items marked below. | – |
| 3. Wait | Claude works and replies with a short summary and a **"How to test"** list. | varies |
| 4. Try it | Pull the update and follow the "How to test" list (commands below). | 5–10 min |
| 5. Report | Reply in the **same chat**: "worked", or what went wrong (see *Reporting a problem*). | 1 min |

Getting the latest version (in a terminal, inside the `AI_DS` folder):

```bash
git pull
uv sync
uv run python -m app
```

If you downloaded a ZIP instead of using git, download a fresh ZIP and keep your `.env` file.

### Which model to pick for a request

| Pick | When | Examples |
|---|---|---|
| **Sonnet** (default) | Almost everything | "Fix the error in this screenshot", "add a download button", "update the README", "what does the usage meter count?", backlog items 1, 2, 6, 8 |
| **Opus** | New capabilities where a wrong design is costly to undo | Backlog items 3 (direct-response analysis), 4 (quality checks of the AI's answers), 5 (better source search), 7 (security hardening) |
| **Haiku** | Quick questions about the project | "Which file holds the marketing prompt?", "summarise the backlog" |

Not needed for this project: Fable / Mythos-tier models. They use the allowance fastest.

### Habits that save the most

- **One task per chat.** When a task is done and tested, start a new chat for the next one. A fresh
  chat starts small; a long chat makes every message expensive. Claude picks up context from the
  Project docs and the repo, so nothing is lost.
- **Report back within the hour.** Replying to a chat that has been idle for more than about an hour
  re-processes the whole conversation at full price. If it's been longer, a new chat is usually
  cheaper ("Continue backlog item 3; last time X failed when I tested").
- **Batch small requests.** "Change the button label, fix the typo on the start page and make the
  chart title bigger" in one message costs much less than three separate messages.
- **Be specific about what you saw.** "Clicked *marketing campaigns*, asked about ROAS, got
  'not grounded in IAB/ANA'" saves Claude a long search.
- **Paste only the last 20–30 lines** of an error, not the whole terminal.

## What Claude does (its delegation rules)

Inside each request, Claude splits the work across models so the expensive model does as little as
possible:

| Part of the job | Who does it | Model |
|---|---|---|
| Understanding the request, planning, deciding | The chat itself | whichever model you picked |
| Running the tests (about 90 of them, every time) | `test-runner` helper | **Haiku** |
| Writing code for a large item, once the plan is settled | A builder helper, when the chat model is Opus | **Sonnet** |
| Checking the finished change against the project rules | `reviewer` helper, once per item | **Sonnet** |
| Updating the README, changelog and handoff | `doc-writer` helper, or directly if it's a few lines | **Sonnet** |
| Keeping charts on-brand (colors, light/dark, print) | `chart-stylist` helper | **Sonnet** |

Rules Claude follows:

1. **Nothing reaches GitHub untested.** All tests must pass before a push. You only ever pull a
   working version.
2. **Every push comes with a plain-language entry in [CHANGELOG.md](../CHANGELOG.md)**: what
   changed, and how to test it.
3. **Small tasks stay in the chat.** Starting a helper costs a fresh read of the project, so Claude
   only delegates when it saves more than that (tests always; building only for large items).
4. **Read narrowly.** Claude opens the files a task needs, not the whole project.
5. **No secrets in chat.** Claude never asks for your API key. Things that need the key are tested
   on your computer, and you report the result.

## What only you can test

Claude's workspace has no access to your API key, and its internet access is limited, so these
checks happen on your computer:

- answers in **AI mode** (needs your key in `.env`);
- whether **prompt caching** works (the sidebar's "read from cache" should go above 0 after one
  question);
- building the **IAB/ANA reference library** (`uv run python -m app.knowledge sync`);
- that the app **starts on your Mac or Windows** machine.

## Backlog (HANDOFF section 14) in this setup

| # | Item | Model to pick | What you'll test |
|---|---|---|---|
| 1 | Verify the live pieces | Sonnet | Run the commands Claude gives you and paste back the results. A self-check command that prints a plain-English report would make this easier; ask Claude to add it first. |
| 2 | Universal Marketing Dictionary as a third source | Sonnet | Ask a marketing question; see a UMD entry under "Sources consulted". |
| 3 | Direct-response analysis (conversion by segment, lift, contact fatigue, leakage warning) | **Opus** | Load bank-style data; ask "which segments convert best?"; see confidence ranges and a warning about `duration`. |
| 4 | Quality checks of the AI's answers | **Opus** | Run one command; read a pass/fail summary. (Uses your API key, a few cents per run.) |
| 5 | Better source search | **Opus** | Marketing questions find the right definitions more often. |
| 6 | Interactive charts, report export | Sonnet | Hover over charts; download a report. |
| 7 | Security hardening | **Opus** | Mostly invisible; Claude explains what changed. |
| 8 | Housekeeping and automatic tests on GitHub | Sonnet (or Haiku) | A green tick next to each update on GitHub. |

## Reporting a problem

Reply in the chat where the change was made with:

1. what you did (which sample or file, what you typed);
2. what you expected, and what happened instead;
3. a screenshot, or the **last 20–30 lines** of the terminal if there was an error.

Never paste the contents of `.env`.

## Configuration in this repo

- `.claude/agents/test-runner.md` (Haiku), `reviewer.md`, `doc-writer.md` and `chart-stylist.md` (Sonnet):
  the helpers above, each pinned to its model. `chart-stylist` keeps every chart on Backstory's blue/orange scheme.
- `.claude/settings.json`: Sonnet at medium effort for anyone opening the repo in Claude Code
  directly.
- `CLAUDE.md`: Claude's standing instructions, kept short because it is loaded into every message.

Model names change; the model picker shows what your plan offers.
Sources: [Manage costs effectively](https://code.claude.com/docs/en/costs) ·
[Model configuration](https://code.claude.com/docs/en/model-config) ·
[Subagents](https://code.claude.com/docs/en/sub-agents) ·
[Models, usage, and limits in Claude Code](https://support.claude.com/en/articles/14552983-models-usage-and-limits-in-claude-code)
