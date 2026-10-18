# What's changed

Newest first. Each entry says what changed in plain language and how to check it after you pull
the update (`git pull`, `uv sync`, `uv run python -m app`).

## 2026-10-18: Workspace design (phase A)

**What changed**
- New [docs/WORKSPACE_DESIGN.md](docs/WORKSPACE_DESIGN.md): sketches of every page (Command center,
  Segments, Contact planner, Alerts, AI briefing, Industry updates, Ask, History), and how the app
  will calculate the figures behind them. Nothing in the app changes yet.

**How to test**
1. Open docs/WORKSPACE_DESIGN.md on GitHub and look at the page sketches in section 2.
2. Tell Claude anything you'd change before building starts (phase B).

## 2026-10-18: Product plan, from chatbot to marketing workspace

**What changed**
- New [docs/PRODUCT_PLAN.md](docs/PRODUCT_PLAN.md): a plan to grow the app into a full marketing
  workspace (command center, segments, budget allocation, alerts, industry updates, a cited AI
  briefing). Nothing in the app changes yet.

**How to test**
1. Open docs/PRODUCT_PLAN.md on GitHub and read "The pages" table.
2. Check the "Decisions" section matches what was agreed.

## 2026-10-18: OpenStax marketing textbook added as a source

**What changed**
- The reference library now has a third source: the free textbook *Principles of Marketing* from
  OpenStax (Rice University). Its licence (CC BY 4.0) allows reuse with credit. Answers cite it as
  "OpenStax", next to IAB and ANA.

- OpenStax asks automated tools not to download its files, so the app doesn't. Instead you download
  the PDF once in your browser and add it with a new command, `add-file`.

**How to test**
1. Pull the update, then run `uv sync`.
2. In your browser, download
   https://assets.openstax.org/oscms-prodcms/media/documents/principles-marketing_-_WEB.pdf
3. Run `uv run python -m app.knowledge add-file ~/Downloads/principles-marketing_-_WEB.pdf`:
   it should say "added ... to OpenStax: N passages".
4. Run `uv run python -m app.knowledge search "market segmentation"`: results should include OpenStax.
5. Start the app, open the marketing campaigns sample and ask "How should I segment these customers?
   Cite sources." Look for "OpenStax" under "Sources consulted".

## 2026-10-18: Project setup guide

**What changed**
- docs/MODEL_PLAYBOOK.md now has one-time steps for setting up the claude.ai Project (what to paste,
  which file to add). The README's "How we build it" row summarises which model to pick.

**How to test**
1. Open docs/MODEL_PLAYBOOK.md on GitHub and follow "Setting up the claude.ai Project".
2. Start a new chat in the Project with Sonnet selected and ask "summarise the backlog".

## 2026-10-18: Build process and easier README

**What changed**
- The README was rewritten for people who don't code: what the app does, how to install it, and
  how to get updates.
- New [docs/MODEL_PLAYBOOK.md](docs/MODEL_PLAYBOOK.md): how we ask Claude for work, which model to
  pick for which request, and how to report problems.
- Claude now uses cheaper helper models for routine parts of the work (running tests, reviewing,
  updating docs). The app itself works exactly as before.

**How to test**
1. Pull the update and start the app as usual. It should look and behave the same as before.
2. Open README.md on GitHub and check it makes sense to someone new to the project.
