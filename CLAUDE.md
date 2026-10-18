# Claude Code instructions

Read these first, in order:

1. @AGENTS.md: conventions and rules for working in this repo.
2. docs/HANDOFF.md: decisions, architecture, status, and the prioritised backlog (section 14). Read the sections a task needs (status = 2, backlog = 14, the relevant subsystem in 7), not the whole file every time.
3. docs/ARCHITECTURE.md (design detail, when needed) and docs/MODEL_PLAYBOOK.md (which model does what).

Quick commands: `uv sync`, `uv run pytest` (must stay green), `uv run python -m app`.
Never commit `.env` or API keys. Use `uv add`, never `pip`.

## Saving usage
- Run tests through the `test-runner` agent, not in this conversation.
- Work on one backlog item per session. For changes touching more than 3 files, plan first.
- Read only the files and functions a task needs; do not scan the whole repo.

## Compact instructions
When compacting, keep: the backlog item being worked on, files changed so far, failing tests and their causes, and decisions made. Drop file contents and full test output.
