# Backstory: the marketing workspace

*Every number has a backstory.* (Formerly "AI Data Scientist" / AI_DS. The GitHub repository and folder are still called `AI_DS`.)

A chat app that works like a junior data analyst who specialises in marketing. You give it a
spreadsheet of data, ask questions in plain English, and it answers with tables, charts,
statistics and predictions, plus a written explanation of what it found.

It runs **on your own computer**. Your data files stay on your machine; see
[Your data and privacy](#your-data-and-privacy) for exactly what is sent where.

---

## What's new (October 2026)

| Change | What it means for you |
|---|---|
| **Marketing workspace (new)** | The app opens on **Ask**. Load any marketing file (customers with a yes/no result, sales or orders with an amount, or campaigns with spend) and the app builds ready-made pages in the left menu: **Command center** (headline numbers and what needs attention), **Segments** (which channels and customer types bring the most purchase value, and which groups convert best, with honest ranges), **Industry updates** (news with pictures for your industry, detected from your data or typed by you), **Ask** (the chat), **Presentation** (meeting slides) and **Analyst settings** (for analysts: data preparation, train/validation/test split, cross-validation folds, models, metrics and chart options that Ask follows). |
| **Related files become one dataset (new)** | Load several files that share an ID (for example customers, a survey and support tickets). The app joins them into one **combined** table: one-row-per-customer files add their columns; files with many rows per customer are summarised (count, totals, averages, most common value, latest date). Every page and Ask use the combined table, so findings draw on all files at once. Try the samples *customer churn* + *customer survey*. |
| **History** | Past chats and saved contact plans are listed under *History* in the menu and kept on your computer. Data files still need re-uploading each visit. |
| **Third source: OpenStax** | The free textbook *Principles of Marketing* (OpenStax) can be added to the reference library next to IAB and ANA. See [Getting the textbook](#getting-the-textbook). |
| **Marketing specialist** | For marketing questions (CTR, ROAS, campaigns, attribution, viewability, churn...) the assistant first looks up definitions and formulas from two industry bodies, the **IAB** and the **ANA**, and shows you which pages it used. If those sources do not cover something, it says so and labels the answer *general knowledge*. |
| **Every visit starts fresh** | Opening the app gives you a clean page with no loaded data. Closing or reloading the tab deletes your uploads and charts (chat text stays in *History*). **Download charts you want to keep before you leave.** |
| **Cost controls** | The app uses fewer AI "tokens" (the unit AI usage is billed in) by default, shows a live usage meter, and has three settings: *saver*, *balanced*, *full*. |
| **Easier start-up** | If the usual address is busy, the app opens the copy that is already running or picks another free one, instead of crashing with "address already in use". |
| **Fixes found on real bank-marketing data** | It now picks the right column to predict (`y`), treats month names like "may" as categories rather than dates, and its accuracy check no longer gives misleading results on files sorted by date. |
| **How we build it** | The team describes changes in plain English and Claude writes, tests and publishes the code. Work is split across Claude models to make usage limits last. Work happens in a claude.ai Project, one chat per task: Sonnet for most requests, Opus only for big new features, Haiku for quick questions. Setup and tips: [docs/MODEL_PLAYBOOK.md](docs/MODEL_PLAYBOOK.md). |

---

## What you can do with it

1. Open the app in your web browser.
2. Drag in a data file (CSV, Excel, JSON or Parquet), or click one of the built-in samples:
   **customer churn**, **retail sales**, or **marketing campaigns**.
3. Type a question. For example:
   - "Give me an overview and flag data quality issues"
   - "Which customer groups have the highest conversion rate?"
   - "What are CTR, CPM, CPC and ROAS by channel? Cite the standard definitions." *(marketing campaigns sample)*
   - "Which variables are most related to churn? Show a heatmap"
   - "Predict who will subscribe and tell me which factors matter"
   - "Is the difference in spend between regions statistically significant?"
4. Read the answer. Each result can show:
   - **Sources consulted**: the IAB/ANA passages used, with links.
   - **Show code**: the exact analysis the assistant ran (you can ignore this if you don't code).
   - **Download** buttons for tables and charts.

---

## How to install and run it

> **New to this?** Using VS Code with the project already cloned? Follow the [Setup guide](docs/SETUP_GUIDE.md): installing, adding
> your API key, starting the app, a 5-minute tour, updating and troubleshooting.

You need a Mac, Linux or Windows computer and about 10 minutes. You will type a few commands into
a **terminal** (on Mac: open the *Terminal* app; on Windows: open *PowerShell*). Copy each line,
paste it, and press Enter.

**Step 1. Install `uv`** (a free tool that installs Python and everything the app needs):

```bash
# Mac or Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

```powershell
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Close and reopen the terminal afterwards.

**Step 2. Get the app.** Either download it from GitHub (green **Code** button → **Download ZIP**,
then unzip it) or, if you have git:

```bash
git clone https://github.com/uddamchea/AI_DS.git
```

Then move into the folder (adjust the name if you unzipped it somewhere else):

```bash
cd AI_DS
```

**Step 3. Install and start:**

```bash
uv sync
uv run python -m app
```

Your browser opens at `http://127.0.0.1:8000`. To stop the app, go back to the terminal and press
**Ctrl+C**.

**Step 4 (optional but recommended): turn on AI mode.** Without an API key the app still works in
*offline mode* (see below). For the full assistant, get an API key from
[platform.claude.com](https://platform.claude.com), then:

1. Make a copy of the file `.env.example` in the app folder and name the copy `.env`.
2. Open `.env` in a text editor and put your key after `ANTHROPIC_API_KEY=` (no spaces, no quotes).
3. Stop and start the app again.

> **Never share or upload your `.env` file.** It contains your key, which is linked to your billing.
> The project is set up so git ignores it.

**Step 5 (once, for marketing questions): build the reference library.** This downloads public
IAB and ANA pages into a local search index. It takes a few minutes (the ANA asks visitors to wait
15 seconds between pages) and needs an internet connection:

```bash
uv run python -m app.knowledge sync
```

The app also refreshes this quietly in the background each time it starts.

---

## Getting the textbook

The OpenStax textbook is free (licence CC BY 4.0), but its website asks automated tools not to
download it, so you add it once by hand:

1. In your browser, download
   https://assets.openstax.org/oscms-prodcms/media/documents/principles-marketing_-_WEB.pdf
2. In a terminal in the `AI_DS` folder run
   `uv run python -m app.knowledge add-file ~/Downloads/principles-marketing_-_WEB.pdf`

To fetch industry news, open *Industry updates* (it detects your industry from the data, or asks), then click
**Fetch latest news**. From a terminal: `uv run python -m app.knowledge updates --industry banking` (any text works).

## The marketing specialist, in plain terms

Think of a health app that checks the Mayo Clinic before answering. This assistant does the same
for marketing, using:

- **IAB**, the Interactive Advertising Bureau (`iab.com`): digital advertising standards and glossaries.
- **ANA**, the Association of National Advertisers (`ana.net`). Note: `ana.com` is an unrelated
  company, so the app deliberately uses `ana.net`.

What it promises:

- It **cites** every definition or formula it takes from these sources, with a link (and a page
  number for PDFs).
- It **labels** anything the sources don't cover as *general knowledge, not from IAB/ANA*, rather
  than passing it off as an industry standard.
- It **tells you** when its library is empty or has nothing relevant.
- It only reads the two allowed websites, respects their rules for automated visitors, and skips
  members-only pages.

What to expect: IAB and ANA focus on advertising and media. Many everyday direct-marketing measures
(conversion rate, response rate, customer acquisition cost) are **not** defined in their public
material, so those answers will usually carry the *general knowledge* label. That is the assistant
being honest, not a fault.

The library updates itself in the background when the app starts; to refresh it by hand run `uv run python -m app.knowledge sync`.

### Example: bank marketing data

The app has been tested on the public UCI *Bank Marketing* dataset (phone campaigns by a
Portuguese bank; did the client sign up for a term deposit?). Things worth knowing when analysing
data like this:

- The file has **no cost or revenue columns**, so ROI, ROAS and cost per acquisition cannot be
  calculated from it. Rates, segments and lift can.
- The `duration` column (length of the call) is only known after the call, so a model that uses it
  looks better than it would be for deciding who to call. Ask the assistant to leave it out for
  that purpose.
- `pdays = -1` means "never contacted before", not a real number of days.

---

## Two modes

| | **AI mode** (API key set) | **Offline mode** (no key) |
|---|---|---|
| Questions it understands | Anything in plain English | Common requests: overview, data quality, distributions, correlations, comparisons, trends, predictions |
| Marketing specialist with IAB/ANA sources | Yes | No (generic analysis only) |
| Cost | Uses API tokens (billed to your key) | Free |

The sidebar shows which mode is on.

## Your data and privacy

- Uploaded files, charts and results are stored only in a temporary folder on your computer and
  are **deleted** when you close or reload the tab, and when the app restarts.
- In **offline mode** nothing leaves your computer.
- In **AI mode**, a summary of your data (column names, a few sample rows, statistics), the results
  of each analysis step, and chart images are sent to Anthropic's API so the assistant can reason
  about them. Your full file is not uploaded. To stop chart images being sent, add
  `DS_SEND_FIGURES_TO_MODEL=0` to `.env`.
- The app only accepts connections from your own computer.

## Keeping AI costs down

Each question can take several AI steps, and each step re-sends the conversation, so costs add up.
The sidebar shows usage after each answer. Choose a setting by adding one line to `.env`:

| Setting | Line in `.env` | Good for |
|---|---|---|
| **Saver** | `DS_BUDGET=saver` | Tight budgets. Simple requests ("overview", "show correlations") are answered free by the built-in engine; charts aren't sent to the AI; each visit is capped. |
| **Balanced** (default) | `DS_BUDGET=balanced` | Most use. |
| **Full** | `DS_BUDGET=full` | Detailed work where cost matters less. No cap. |

Choosing a smaller, cheaper model (`ANTHROPIC_MODEL=...` in `.env`) is usually the biggest single
saving. The meter's numbers are estimates; your exact spend is in the Anthropic console.

## Getting the latest version

The app is updated often. In a terminal, inside the `AI_DS` folder:

```bash
git pull
uv sync
uv run python -m app
```

If you downloaded a ZIP, download a fresh one and copy your `.env` file into the new folder.
[CHANGELOG.md](CHANGELOG.md) lists what changed in each update and how to check it.

## Reporting a problem

Tell us (or Claude, in the project chat):

1. what you did (which sample or file, what you typed);
2. what you expected, and what happened instead;
3. a screenshot, or the last 20–30 lines of the terminal if there was an error.

Never share the contents of your `.env` file.

## Troubleshooting

| Problem | What to do |
|---|---|
| "address already in use" | The app now handles this itself. If it persists, start it on another port: `uv run python -m app --port 8010`. |
| Sidebar says **offline mode** but you added a key | Check that `.env` is in the same folder as `pyproject.toml`, that the line reads `ANTHROPIC_API_KEY=...` with no spaces, and restart the app. |
| Marketing answers say "not grounded in IAB/ANA" | The reference library hasn't been built, or nothing matched. Run `uv run python -m app.knowledge sync`. |
| An analysis "timed out" | The data is large or the method is slow. Ask for a sample ("use 10,000 rows") or a simpler model. |
| Error mentioning the model name | Set `ANTHROPIC_MODEL` in `.env` to a model your account can use. |

## Good to know

- This is a personal, local tool. The safety measures stop runaway analyses, not deliberately
  harmful code, so **don't put it on a shared network or the internet**.
- The reference library copies IAB and ANA pages for your own use. Check their terms before sharing
  that material.
- Charts are images (not interactive yet).

---

## For developers

- **Docs:** [docs/HANDOFF.md](docs/HANDOFF.md) (status, decisions, backlog),
  [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (design and data flow),
  [AGENTS.md](AGENTS.md) (rules for AI coding assistants),
  [docs/MODEL_PLAYBOOK.md](docs/MODEL_PLAYBOOK.md) (which Claude model does which part of the build).
- **Stack:** Python 3.12 with `uv`, FastAPI, pandas/scikit-learn/statsmodels, plain-JS front-end
  (no build step), SQLite FTS5 for the reference library, Anthropic API.
- **Tests:** `uv run pytest` (89 tests, about 80 s, no network) and `node tests/md.test.mjs`.
- **Reference library CLI:** `uv run python -m app.knowledge sync [--full] | status | search "text" | clear`.
- **Domain switch:** `DS_DOMAIN=general` turns off the marketing specialist.
- **All settings:** see `.env.example` and HANDOFF section 9. Any individual `DS_*` value overrides the preset.
- **Claude Code setup:** `.claude/settings.json` defaults to Sonnet at medium effort;
  `.claude/agents/` has `test-runner` (Haiku), `reviewer` and `doc-writer` (Sonnet).
- Add dependencies with `uv add <package>` (never `pip`) and commit `uv.lock`. Never commit `.env`.
