# Setup guide: run the AI_DS marketing workspace on your computer

For teammates who don't code. It takes about 15 minutes the first time and 1 minute after that.
Follow the steps in order; copy each command, paste it into the terminal, and press **Enter**.

**What you need:** a Mac or Windows laptop, an internet connection, and access to the GitHub
project `uddamchea/AI_DS` (ask the project owner to add you if the link below says "404").

---

## Part 1. One-time setup

### Step 1. Open a terminal

The terminal is a window where you type commands.

- **Mac:** press **Cmd+Space**, type `Terminal`, press Enter.
- **Windows:** press the **Windows key**, type `PowerShell`, press Enter.

Keep this window open for all the steps below.

### Step 2. Install `uv` (installs Python and everything the app needs)

Mac:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Windows:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

**Close the terminal and open a new one** (so it finds `uv`). Check it worked:

```bash
uv --version
```

You should see something like `uv 0.9.x`. If you see "command not found", see Troubleshooting.

### Step 3. Install `git` (downloads the project and its updates)

Check whether you already have it:

```bash
git --version
```

- If you see a version number, go to Step 4.
- **Mac:** if a window offers to install "command line developer tools", click **Install**, wait,
  then run `git --version` again.
- **Windows:** download and install from https://git-scm.com/download/win (click Next on every
  screen), then open a new PowerShell window.

### Step 4. Download the project

This puts an `AI_DS` folder in your home folder:

```bash
cd ~
git clone https://github.com/uddamchea/AI_DS.git
cd AI_DS
```

If GitHub asks you to sign in, use your GitHub account. If it says
"Could not resolve host: github.com", your internet or VPN is blocking GitHub (see Troubleshooting).

### Step 5. Install the app's parts

```bash
uv sync
```

The first time this downloads a few hundred MB and takes 1–3 minutes. It ends without an error.

### Step 6 (recommended). Add an API key for AI features

Without a key the app still works: all pages, numbers, charts, the contact planner and a
template briefing. With a key you also get AI-written briefings and free-form chat answers.

1. Get a key at https://platform.claude.com (API keys). Each person uses **their own key**; usage is
   billed to that account. Never share it or paste it in chat.
2. In the `AI_DS` folder, copy the example settings file:
   - Mac: `cp .env.example .env`
   - Windows: `copy .env.example .env`
3. Open it in a text editor:
   - Mac: `open -e .env`
   - Windows: `notepad .env`
4. Find the line `ANTHROPIC_API_KEY=` and paste your key right after the `=` (no spaces, no quotes).
   Save and close.

`.env` is never uploaded to GitHub; the project ignores it.

### Step 7 (once). Build the reference library

This downloads public IAB and ANA pages so the app can cite them. It takes a few minutes:

```bash
uv run python -m app.knowledge sync
```

Optional, for the free OpenStax marketing textbook:

1. In your browser, download
   https://assets.openstax.org/oscms-prodcms/media/documents/principles-marketing_-_WEB.pdf
2. Run (Mac; on Windows replace `~/Downloads/` with `$HOME\Downloads\`):

```bash
uv run python -m app.knowledge add-file ~/Downloads/principles-marketing_-_WEB.pdf
```

It should print `added ... to OpenStax: N passages`.

---

## Part 2. Start the app (every time)

```bash
cd ~/AI_DS
uv run python -m app
```

Your browser opens at **http://127.0.0.1:8000**. If it doesn't, open that address yourself.
The app runs only on your computer; your data files are not uploaded anywhere.

To **stop** the app: click the terminal window and press **Ctrl+C**.

---

## Part 3. A 5-minute tour

1. Click **Try sample: customer churn** (or **Choose a file** to load your own CSV/Excel file).
2. **Command center:** headline numbers, a trend chart and "What needs attention". Hover any **ⓘ**
   to see how a number was calculated.
3. **Segments:** pick "Split by" to compare customer groups; the whiskers show the likely range.
4. **Contact planner** (needs a customer file with a yes/no result, such as the bank marketing
   file): set the number of calls, move the sliders, then **Save draft** or **Export CSV**.
5. **AI briefing:** click **Generate briefing**. A green line means every number was checked
   against the data.
6. **Industry updates:** click **Fetch latest** for recent IAB, ANA and Marketing Dive headlines.
7. **Ask:** the chat. Type a question about your data.
8. **Presentation:** meeting slides; use the ← → keys.
9. Use **Manager / Analyst** at the top of the menu to switch views, and **◐** (top right) for a
   light or dark theme.

Closing the tab deletes your uploaded data from the app. Past chats, briefings and saved plans
stay under **History** in the menu.

---

## Part 4. Get the latest version

When the team says there's an update:

```bash
cd ~/AI_DS
git pull
uv sync
uv run python -m app
```

Then reload the browser page with **Cmd+Shift+R** (Mac) or **Ctrl+Shift+R** (Windows).

> **Until the workspace is merged into the main version**, it lives on a separate branch. Get it with:
> `git checkout claude/friendly-allen-k1tmfc` then `git pull origin claude/friendly-allen-k1tmfc`.
> Ask the project owner whether this is still needed.

---

## Troubleshooting

| What you see | What to do |
|---|---|
| `uv: command not found` / `uv is not recognized` | Close the terminal, open a new one, try again. Still failing: rerun Step 2. |
| `Could not resolve host: github.com` | No internet, or a work network/VPN blocks GitHub. Open https://github.com in your browser; try another network or turn the VPN on/off. |
| `Repository not found` or a 404 | You don't have access yet. Ask the project owner to add your GitHub account. |
| `address already in use` / port busy | The app picks another free port automatically and prints the address; open that one. |
| The page looks unstyled (plain links, black charts) | Reload with **Cmd+Shift+R** / **Ctrl+Shift+R**. |
| "Offline mode" in the sidebar | No API key found. Check Step 6, then stop (Ctrl+C) and start the app again. |
| AI error about the model not being found | Add `ANTHROPIC_MODEL=` with a model your account offers to `.env`. |
| `git pull` says "Your local changes would be overwritten" | You edited a project file. Run `git stash`, then `git pull` again. |
| Anything else | Copy the **last 20–30 lines** of the terminal (never the `.env` file) and send them to the team. |
