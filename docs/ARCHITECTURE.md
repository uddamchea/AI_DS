# Architecture

## Goals
1. Upload data, ask questions in a chat, get analyses automatically.
2. Cover visualization, exploratory analysis, statistical testing and predictive modeling.
3. Run entirely on a laptop with `uv`; useful even without an LLM key.

## Components

```
Browser (app/static: index.html, app.js, md.js, style.css)
   |  REST + NDJSON stream
FastAPI (app/main.py)
   |-- sessions.py   session state, datasets, transcript, persistence (workspace/sessions/<id>/)
   |-- loaders.py    CSV/TSV/Excel/JSON/Parquet -> DataFrames (one per sheet)
   |-- profiler.py   column typing, missing/duplicate stats, suggested questions
   |-- agent.py      LLM tool-use loop (AI mode)
   |-- fallback.py   keyword router + tested analysis routines (offline mode)
   |-- events.py     worker result -> UI events (step, table, figure, file)
   `-- executor.py   parent side of the Python worker
          |  JSON lines over stdin/stdout
       worker.py     long-lived process: notebook-like namespace, captures stdout,
                     figures (PNG) and tables; helpers show_table(), export()
```

## Data flow for one question
1. `POST /api/sessions/{id}/chat {message}`; the response is a stream of JSON lines.
2. **AI mode:** `agent.run_turn` sends history + dataset profiles + the `run_python` tool to Claude. Each tool call runs in the session worker; stdout, tables and figures stream to the UI as they are produced, and charts are also shown to the model so it can critique them. Tracebacks go back to the model for self-repair. Capped at `DS_MAX_STEPS` rounds, then the model must conclude.
3. **Offline mode:** `fallback.route` picks an intent (overview, distribution, correlation, compare groups, trend, model, ...) and resolves column names mentioned in the text; the routine runs in the same worker and writes a summary from the computed numbers.
4. Events: `status` (transient), `step` (code + output), `table`, `figure`, `file`, `text`, `error`, `done`. The transcript is kept for the life of the session only.

## Token budget
`app/budget.py` holds the token-saving logic and `config.py` the presets (`DS_BUDGET`). Per model call, `agent.run_turn` marks the system prompt and the last message block with `cache_control` (only on the outgoing copy, never in stored history), collapses old turns (`collapse_old_turns`), sends downscaled charts (`figure_block`), and adds each response's `usage` to `session.usage`. A `usage` event closes every turn so the UI can show spend. Before a turn, `_answerable_offline` can route simple requests to `fallback.run_turn` (0 tokens); when `SESSION_TOKEN_BUDGET` is reached the same path takes over, and mid-question the model is forced to conclude with `tool_choice: none`. Offline answers are written into the model history so later questions can refer to them.

## Session lifecycle
Sessions are ephemeral by design. The browser creates a new session on every load and calls `DELETE /api/sessions/{id}` (or `POST .../close` via `sendBeacon` on `pagehide`) to remove the old one; `manager.purge_all()` runs at server start and stop. State is still mirrored to `workspace/sessions/<id>/state.json` while a session is alive, but nothing is resumed afterwards.

## Key decisions
- **LLM writes code instead of a fixed function menu.** Open-ended questions need flexibility; one `run_python` tool keeps the contract tiny. Reliability comes from the system prompt (numbers must come from output), self-repair, and image feedback.
- **Persistent worker per session** behaves like a notebook kernel: trained models and intermediate frames survive between questions. Dataset pickles are replayed after a crash or timeout.
- **Offline fallback** makes the product demonstrable and testable without network or keys, and keeps data local.
- **No JS build step.** Static files served by FastAPI keep setup to `uv sync`.
- **Matplotlib/seaborn PNGs** (not interactive) were chosen so the model can look at its own charts and so output is identical in the transcript, downloads and tests.

## Limits and next steps
- Sandbox is process-level only; for multi-user hosting move the worker into a container or gVisor and add auth.
- One worker per session holds data in memory; very large files should be sampled or read lazily (Polars/DuckDB).
- Ideas: interactive Plotly output, report export (HTML/PDF), model download, time-series forecasting routine in offline mode, streaming tokens.
