# AI Data Scientist

A local chat app that works like a junior data scientist. Upload a CSV, Excel, JSON or Parquet file, ask questions in plain English, and get tables, charts, statistics and predictive models back, with a written explanation of the findings.

- **Front-end:** chat UI (drag-and-drop upload, streaming results, inline charts and tables, collapsible "show code").
- **Back-end:** FastAPI + a persistent per-session Python worker (pandas, scikit-learn, statsmodels, scipy, matplotlib/seaborn).
- **Brain:** Claude writes and runs the analysis code via tool use, reads the output, fixes its own errors, then explains the results. **No API key?** An offline rule-based engine still handles overviews, distributions, correlations, group comparisons, trends and auto-modeling.

## Quick start

```bash
uv sync                              # creates .venv and installs everything
cp .env.example .env                 # optional: add ANTHROPIC_API_KEY for the full AI mode
uv run python -m app                 # starts http://127.0.0.1:8000 and opens the browser
```

Click a sample dataset (customer churn, retail sales) or drop in your own file, then ask, for example:

- "Give me an overview and flag data quality issues"
- "Show the distribution of monthly_charges by contract type"
- "Which variables correlate most with churn? Show a heatmap"
- "Predict churn and tell me which factors matter"
- "Is the difference in spend between regions statistically significant?"
- "Forecast the trend of weekly sales" (AI mode)

Run the tests with `uv run pytest` (and `node tests/md.test.mjs` for the markdown renderer).

## Sessions start fresh

Every visit opens on a clean main page with no data and no chat. Reloading or closing the tab ends the session and deletes its uploads, charts and history from the server, and starting the server wipes any leftovers. Nothing is kept between sessions, so download anything you want to keep (tables and files offer a download button) before leaving. "New session" does the same without reloading.

## Modes

| | AI mode (`ANTHROPIC_API_KEY` set) | Offline mode |
|---|---|---|
| Understands | free-form questions | common intents matched by keywords and column names |
| Analysis | any Python the model writes, with self-repair | fixed, tested analysis routines |
| Data leaves your machine | summaries, code output and chart images go to the Anthropic API | never |

The UI shows which mode is active. Set `DS_SEND_FIGURES_TO_MODEL=0` to stop chart images being sent to the model.

## Security note

Generated code runs in a separate Python process with a timeout, a memory cap and a per-session working directory. This guards against runaway code, **not hostile code**. The server binds to `127.0.0.1` only. Do not expose it to a network.

## Docs

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): design, data flow, decisions, extension points.
- [AGENTS.md](AGENTS.md): conventions for AI coding assistants (Claude Code, Codex, Copilot) working on this repo.
