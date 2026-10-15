# AI Data Scientist: marketing edition

A local chat app that works like a junior data scientist. Upload a CSV, Excel, JSON or Parquet file, ask questions in plain English, and get tables, charts, statistics and predictive models back, with a written explanation of the findings.

- **Front-end:** chat UI (drag-and-drop upload, streaming results, inline charts and tables, collapsible "show code").
- **Back-end:** FastAPI + a persistent per-session Python worker (pandas, scikit-learn, statsmodels, scipy, matplotlib/seaborn).
- **Brain:** Claude writes and runs the analysis code via tool use, reads the output, fixes its own errors, then explains the results. **No API key?** An offline rule-based engine still handles overviews, distributions, correlations, group comparisons, trends and auto-modeling.

## Marketing specialist, grounded in IAB and ANA

For marketing questions the agent consults two authoritative bodies **before** the model starts analysing: the **IAB** (Interactive Advertising Bureau, `iab.com`) and the **ANA** (Association of National Advertisers, `ana.net`).

> **Note:** the ANA's domain is `ana.net`. `ana.com` is an unrelated IT company (checked October 2026), so it is deliberately not on the list.

How it works:
1. A crawler builds a local, searchable library from those two domains only (PDF guidelines and glossaries, plus HTML pages). It obeys `robots.txt` and crawl delays (ANA asks for 15 s), never leaves the allowlisted domains (redirects included), and skips members-only pages.
2. When a question contains marketing language (CTR, ROAS, attribution, viewability, campaign, ...), the best matching passages from **both** sources are placed in front of the model, and the UI shows them under "Sources consulted". The model can also call a `consult_sources` tool (limited per question) for further lookups.
3. The model must cite what it takes from them (`[IAB: Title](url)`, with page numbers for PDFs), and must label anything the sources do not cover as *general knowledge, not from IAB/ANA*. If the library is empty or nothing matches, it says so plainly. Web text is treated as reference data, never as instructions.

Build the library once (the app also does a quick sync in the background on startup):

```bash
uv run python -m app.knowledge sync          # quick: key guideline and glossary pages (a few minutes, ANA is slow by design)
uv run python -m app.knowledge sync --full   # also walk sitemaps/feeds for more pages
uv run python -m app.knowledge status        # what is indexed
uv run python -m app.knowledge search "viewable impression"   # try the retrieval without the AI
```

The sidebar shows the library size and an **Update sources** button. The library lives in `workspace/knowledge/` (git-ignored, kept between sessions). It is for your own local use: check IAB and ANA terms before redistributing any of their material. Try the **marketing campaigns** sample and ask "What are CTR, CPM, CPC and ROAS by channel? Cite the standard definitions."

Limits to know about: coverage is whatever the two sites publish publicly, and much of the ANA's Marketing Knowledge Center is members-only. Not every formula (ROAS, CAC, LTV) is defined by IAB or ANA; when they are not, the answer says it is general knowledge. Offline mode (no API key) does generic analysis only; the marketing specialist needs the AI mode. Set `DS_DOMAIN=general` for the plain data-science assistant.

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

## Troubleshooting

- **"address already in use" on port 8000.** Another program, or an earlier copy of this app, holds the port. The launcher now handles it: if it is this app it just opens it, otherwise it picks the next free port. To free the port yourself: `lsof -nP -iTCP:8000 -sTCP:LISTEN`, then `kill <PID>`. To choose a port: `uv run python -m app --port 8010` (or `DS_PORT=8010`).
- **Sidebar says offline mode.** The API key was not read; see "Modes" below and check `.env` sits next to `pyproject.toml`.

## Modes

| | AI mode (`ANTHROPIC_API_KEY` set) | Offline mode |
|---|---|---|
| Understands | free-form questions | common intents matched by keywords and column names |
| Analysis | any Python the model writes, with self-repair | fixed, tested analysis routines |
| Data leaves your machine | summaries, code output and chart images go to the Anthropic API | never |

The UI shows which mode is active. Set `DS_SEND_FIGURES_TO_MODEL=0` to stop chart images being sent to the model.

## Token budget

Every model call re-sends the conversation, so cost grows quickly. The app limits that in several ways, and the sidebar shows live usage (and how much was read from cache) after each answer.

| Saving | How it works |
|---|---|
| Prompt caching | The system prompt and the conversation so far are marked cacheable, so repeat steps in a question and follow-up questions read them at about 10% of the normal input price. It only starts once the prompt passes the model's minimum cacheable size, so watch "read from cache" in the sidebar to confirm it is working. |
| History collapsing | Older questions are reduced to your question plus the final answer; their code and tool output are dropped (the Python variables still exist). In a measured 6-question session this cut the history from about 25k to 13k tokens (`balanced`) or 5k (`saver`). |
| Fewer, smaller charts | At most `DS_FIGURES_PER_RESULT` charts per step go to the model, shrunk to `DS_FIGURE_MAX_PX`. `saver` sends none. |
| Capped excerpts | The IAB/ANA excerpts added to a marketing question are limited by `DS_KNOWLEDGE_PASSAGES` and `DS_KNOWLEDGE_MAX_CHARS` (3 passages / 2,400 characters in `saver`, 4 / 3,600 in `balanced`). Retrieval itself is local and free. |
| Trimmed prompts | Fewer sample rows and columns in the dataset summary, shorter tool output and table previews. This matters most for wide datasets. |
| Offline-first (`saver`) | Short, generic requests ("show correlations", "overview", "predict churn") are answered by the built-in analysis for 0 tokens. Anything with "why", "explain", "should", or longer than 12 words goes to the model. |
| Session cap | `DS_SESSION_TOKEN_BUDGET` stops the model mid-question and then switches to the free built-in analysis. |

Presets set all of the above at once with `DS_BUDGET`:

| Preset | Steps/question | Charts to model | Recent turns kept | Offline-first | Session cap |
|---|---|---|---|---|---|
| `saver` | 5 | 0 | 1 | on | 150k |
| `balanced` (default) | 8 | 1 | 3 | off | 500k |
| `full` | 8 | 3 | all | off | none |

Usage is counted in input-token equivalents: fresh input 1x, cache writes 1.25x, cache reads 0.1x, output 5x. These are approximate price ratios, not an invoice, so check your Anthropic console for exact spend. Choosing a smaller model with `ANTHROPIC_MODEL` is usually the biggest saving of all. Individual `DS_*` variables in `.env.example` override a preset.

## Security note

Generated code runs in a separate Python process with a timeout, a memory cap and a per-session working directory. This guards against runaway code, **not hostile code**. The server binds to `127.0.0.1` only. Do not expose it to a network.

## Docs

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): design, data flow, decisions, extension points.
- [AGENTS.md](AGENTS.md): conventions for AI coding assistants (Claude Code, Codex, Copilot) working on this repo.
