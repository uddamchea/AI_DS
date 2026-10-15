# AGENTS.md: guide for AI coding assistants

Project: local "AI data scientist" chat app (FastAPI + static JS front-end + sandboxed Python worker). Read `docs/ARCHITECTURE.md` first.

## Commands
- Install/run: `uv sync`, `uv run python -m app` (serves http://127.0.0.1:8000)
- Tests: `uv run pytest` (about 1 minute; spawns real workers), `node tests/md.test.mjs`
- Add a dependency with `uv add <pkg>`; never use pip directly. Commit `uv.lock`.

## Conventions
- Python 3.12+, type hints, `from __future__ import annotations`. Keep modules small and single-purpose.
- Anything that executes user/model code goes through `executor.PythonWorker`; never `exec` in the server process.
- New offline analysis: add a routine in `app/fallback.py`, a route in `route()`, and a test in `tests/test_fallback.py`.
- Changing the model's behaviour: edit `app/prompts.py` only; keep "numbers must come from tool output".
- UI events are a public contract between `events.py`/`agent.py` and `static/app.js`; change both together and update `tests/test_api.py`.
- Anything that adds model calls or context must respect the token budget (`app/budget.py`, `config` presets): keep prompts cache-friendly (stable prefix first, volatile content last), and update `usage` accounting.
- Streamed events end with a `usage` event after the answer; tests should read the answer via the last non-`usage` event.
- Network fetches of reference material go only through `knowledge.fetcher.PoliteFetcher` (allowlist + robots.txt). Never add a second fetch path. Tests must not touch the network: use the fixture server in `tests/test_knowledge.py`.
- The marketing agent must cite sources and label unsourced knowledge; keep that wording in `app/domain.py` and covered by `tests/test_marketing_agent.py`.
- Keep the server bound to 127.0.0.1. Never log or commit API keys; `.env` and `workspace/` are git-ignored.
- Front-end: plain ES modules, no build step; escape all model/user text before inserting into the DOM (see `md.js`).

## Definition of done
Tests pass, new behaviour has a test, README/ARCHITECTURE updated if user-visible or structural.
