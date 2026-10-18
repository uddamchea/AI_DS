# Claude Code instructions

Read these first, in order:

1. @AGENTS.md: conventions and rules for working in this repo.
2. docs/HANDOFF.md: decisions, architecture, status, and the prioritised backlog (section 14). Read the sections a task needs (status = 2, backlog = 14, the relevant subsystem in 7), not the whole file every time.
3. docs/ARCHITECTURE.md (design detail, when needed) and docs/MODEL_PLAYBOOK.md (which model does what).

Quick commands: `uv sync`, `uv run pytest` (must stay green), `uv run python -m app`.
Never commit `.env` or API keys. Use `uv add`, never `pip`.

## Working agreement (the team does not code)
- The team gives instructions in plain English and only pulls from GitHub to test. Claude does all coding, testing and docs.
- Push to `main` only when `uv run pytest` and `node tests/md.test.mjs` pass. Run the `reviewer` agent once per finished item.
- Every push adds a dated entry to CHANGELOG.md: what changed and numbered "How to test" steps a non-coder can follow in the app.
- End each reply with a short summary and the same "How to test" steps. Explain technical terms; no code in replies unless asked.
- Never ask for API keys. Anything that needs the user's key, internet or OS is tested by the user: give exact commands and say what output to paste back.
- See docs/MODEL_PLAYBOOK.md for which model does what.

## Saving usage
- Run tests through the `test-runner` agent, not in this conversation.
- Work on one backlog item per session. For changes touching more than 3 files, plan first.
- Read only the files and functions a task needs; do not scan the whole repo.

## Compact instructions
When compacting, keep: the backlog item being worked on, files changed so far, failing tests and their causes, and decisions made. Drop file contents and full test output.
