# Setup guide: run Backstory in VS Code

For teammates who already have the project (repository folder `AI_DS`) cloned and open in **VS Code**. About
10 minutes the first time, 1 minute after that. Copy each command, paste it into VS Code's
terminal, and press **Enter**.

---

## Part 1. One-time setup

### Step 1. Open the project and its terminal in VS Code

1. In VS Code: **File → Open Folder…** and pick your `AI_DS` folder (skip if it's already open; the
   Explorer on the left should show `app`, `docs`, `README.md`).
2. Open the terminal: menu **Terminal → New Terminal** (or press **Ctrl+`**, the key above Tab).
   A panel opens at the bottom, already inside the `AI_DS` folder. Use it for every command below.

### Step 2. Get the latest version of the project

In the VS Code terminal:

```bash
git checkout claude/friendly-allen-k1tmfc
git pull origin claude/friendly-allen-k1tmfc
```

> The new workspace lives on this branch until it's merged into `main`. After the merge you'll use
> `git checkout main` and `git pull` instead; the team will tell you.

If git says "Your local changes would be overwritten", run `git stash` and repeat.
(No-terminal alternative: click the branch name at the bottom-left of VS Code, pick
`origin/claude/friendly-allen-k1tmfc`, then click the ⟳ sync icon next to it.)

### Step 3. Install `uv` (installs Python and everything the app needs)

Check first; if you see a version number, skip to Step 4:

```bash
uv --version
```

Otherwise install it. Mac:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Windows:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Then **close the terminal panel (trash-can icon) and open a new one** (Terminal → New Terminal), and
run `uv --version` again.

### Step 4. Install the app's parts

```bash
uv sync
```

The first time this downloads a few hundred MB (1–3 minutes). If VS Code asks "We noticed a new
environment… select it for the workspace?", click **Yes**.

### Step 5 (recommended). Add an API key for AI features

Without a key the app still works: all pages, numbers, charts, the contact planner and a
built-in analyses. With a key you also get free-form AI answers in Ask.

1. Get a key at https://platform.claude.com (API keys). Each person uses **their own key**; usage is
   billed to that account. Never share it or paste it in chat.
2. In VS Code's Explorer, right-click `.env.example` → **Copy**, then right-click the empty area →
   **Paste**, and rename the copy to `.env` (or run `cp .env.example .env` on Mac,
   `copy .env.example .env` on Windows).
3. Click `.env` to open it, find the line `ANTHROPIC_API_KEY=` and paste your key right after the
   `=` (no spaces, no quotes). Save with **Cmd+S** / **Ctrl+S**.

`.env` is never uploaded to GitHub; the project ignores it.

### Step 6. Build the reference library

This downloads public IAB and ANA pages so the app can cite them. It takes a few minutes:

```bash
uv run python -m app.knowledge sync
```

Optional, for the free OpenStax marketing textbook:

1. In your browser, download
   https://assets.openstax.org/oscms-prodcms/media/documents/principles-marketing_-_WEB.pdf
2. In the VS Code terminal run (Mac; on Windows replace `~/Downloads/` with `$HOME\Downloads\`):

```bash
uv run python -m app.knowledge add-file ~/Downloads/principles-marketing_-_WEB.pdf
```

It should print `added ... to OpenStax: N passages`.

---

## Part 2. Start the app (every time)

In VS Code's terminal:

```bash
uv run python -m app
```

Your browser opens at **http://127.0.0.1:8000**. If it doesn't, open that address yourself.
The app runs only on your computer; your data files are not uploaded anywhere.

To **stop** the app: click into the terminal panel and press **Ctrl+C**.
Tip: keep the app running in one terminal and open a second one (the **+** in the terminal panel)
for other commands.

---

## Part 3. A 5-minute tour

1. Click **Try sample: customer churn** (or **Choose a file** to load your own CSV/Excel file).
2. **Command center:** use **Date range** (top right) to analyse one period only. Headline numbers, a trend chart and "What needs attention". Hover any **ⓘ**
   to see how a number was calculated.
3. **Segments:** pick "Split by" to compare customer groups; the whiskers show the likely range.
4. **Contact planner** (needs a customer file with a yes/no result, such as the bank marketing
   file): set the number of calls, move the sliders, then **Save draft** or **Export CSV**. Scroll down for a **Group brief** on any one group.
5. **Predictions:** click **Build the model** to see how well the outcome can be predicted, what drives it, a ranked customer list to download, and a **What if…** calculator.
6. **Industry updates:** the app guesses your industry from the data (or asks you), then
   **Fetch latest news** shows recent articles with pictures.
7. **Ask:** the chat. Type a question about your data.
8. **Presentation:** a ready-made storyline deck (findings, evidence, actions); use the ← → keys. **Download all slides (PDF)** saves the
   whole deck (choose "Save as PDF" in the print window).
9. Use **◐** (top right) for a light or dark theme.

Closing the tab deletes your uploaded data from the app. Past chats and saved plans
stay under **History** in the menu.

---

## Part 4. Get the latest version

When the team says there's an update:

Stop the app (Ctrl+C), then in VS Code's terminal:

```bash
git pull
uv sync
uv run python -m app
```

Then reload the browser page with **Cmd+Shift+R** (Mac) or **Ctrl+Shift+R** (Windows).

---

## Troubleshooting

| What you see | What to do |
|---|---|
| `uv: command not found` / `uv is not recognized` | Close the terminal, open a new one, try again. Still failing: rerun Step 2. |
| `Could not resolve host: github.com` | No internet, or a work network/VPN blocks GitHub. Open https://github.com in your browser; try another network or turn the VPN on/off. |
| `pathspec 'claude/friendly-allen-k1tmfc' did not match` | Run `git fetch origin` first, then Step 2 again. |
| VS Code's terminal opens in the wrong folder | File → Open Folder… → `AI_DS`, then open a new terminal. |
| `address already in use` / port busy | The app picks another free port automatically and prints the address; open that one. |
| The page looks unstyled (plain links, black charts) | Reload with **Cmd+Shift+R** / **Ctrl+Shift+R**. |
| "Offline mode" in the sidebar | No API key found. Check Step 6, then stop (Ctrl+C) and start the app again. |
| AI error about the model not being found | Add `ANTHROPIC_MODEL=` with a model your account offers to `.env`. |
| `git pull` says "Your local changes would be overwritten" | You edited a project file. Run `git stash`, then `git pull` again. |
| Anything else | Copy the **last 20–30 lines** of the terminal (never the `.env` file) and send them to the team. |
