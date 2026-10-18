# Product plan: from chatbot to marketing workspace

Status: approved 2026-10-18 with the decisions below. Phases A–G are built (first version, 2026-10-18): see [WORKSPACE_DESIGN.md](WORKSPACE_DESIGN.md) and CHANGELOG.md. Inspired by the FoodBridge "network
intelligence" app (manager workspace, policy crawler, cited AI briefing, allocation planner).

## The problem

Today the app is a chat box that returns tables, charts and text. That's useful, but a generic
chatbot can do the same. Users have to know what to ask, and every answer disappears when the tab
closes.

## The idea

Turn it into a **marketing workspace for a manager**. You upload your data once. The app then builds
a set of ready-made pages that answer the standing questions a marketing manager has every week,
with every number traceable to the data and every definition traceable to a source. Chat stays, but
as one tool among several, not the whole product.

Three principles carried over from FoodBridge:

1. **The AI explains and retrieves; it never makes up a number.** Every figure on screen comes from
   code that ran on your data, and names its source (the file and column, or IAB/ANA/OpenStax).
2. **Drafts, not decisions.** Plans are labelled "a draft for discussion; it doesn't spend money".
3. **Always show "as of".** Each page shows the date range of the data and what is a forecast.

## The pages (sidebar)

| Group | Page | What the manager gets | FoodBridge equivalent |
|---|---|---|---|
| Overview | **Command center** | 4–6 headline cards (conversion rate, cost per acquisition, revenue, ROAS, contacts), with change vs. last period and "what needs attention" | Command center |
| Overview | **Segments** | Auto-built customer segments (age, job, channel, recency…) ranked by conversion, with confidence ranges and size | Equity index |
| Analyze & plan | **Budget allocation** | Pool + reserve, a "follow past performance ↔ explore new segments" slider, stacked bar, expected conversions and CPA, Save draft / Export CSV | Supply allocation |
| Analyze & plan | **Campaign planner** | Pick a segment, see who to contact, how often (contact-fatigue curve) and the expected uplift | Site planner |
| Operations | **Alerts** | Automatic flags: a segment's conversion dropped, a channel's CPA jumped, data-quality issues, leakage risks (e.g. `duration`) | Alerts |
| Intelligence | **Knowledge library** | IAB / ANA / OpenStax, plus a dated **industry-updates feed** (crawled news and guidelines, e.g. privacy and cookie changes, new IAB standards) | Policy crawler / timeline |
| Intelligence | **AI briefing** | One click: a cited weekly briefing (Headline, What changed, Who it affects, Recommended actions this week, Caveats). Ask follow-up questions next to it. Download as .md or PDF | AI briefing |
| Intelligence | **Ask (chat)** | Today's chat, now able to open any page above as context | – |
| – | **Presentation** | The briefing and key charts as a slide-style view for meetings | Presentation |

Header: search (Ctrl K), a data badge ("Bank marketing · as of May 2010"), a light/dark toggle.

## How it stays honest and cheap

- **Numbers come from a "facts" layer** that is computed once per upload and saved as JSON:
  KPIs, segments, alerts and forecasts. Every page reads from it. The AI briefing gets only these
  facts plus source excerpts, and must cite them, like FoodBridge's `[outputs/tables/...]` citations.
- **Works offline.** Without an API key, the briefing is a template filled from the same facts
  (FoodBridge does the same).
- **Cost:** one briefing ≈ one AI call over a short facts file, so a few cents. Pages need no AI calls.
- **The industry-updates crawler** reuses the polite crawler (allowlist, robots.txt), storing dated
  items (title, date, source, summary) so the briefing can say "since last week, IAB published …".

## Build order (each phase is one or more backlog items, each tested and pushed separately)

| Phase | What | Model to pick | Rough size |
|---|---|---|---|
| A | **Plan & design:** confirm this plan, page wireframes, facts schema | **Opus** | 1 chat |
| B | **App shell:** sidebar layout, header, data badge, routing; chat moves to "Ask" | Sonnet | 1–2 chats |
| C | **Facts layer + Command center + Segments** (computed from the upload) | **Opus** to design, Sonnet to build | 2 chats |
| D | **AI briefing** with citations, follow-up questions, offline template, download | **Opus** | 1–2 chats |
| E | **Budget allocation** planner | Sonnet | 1–2 chats |
| F | **Alerts** + **industry-updates crawler** | Sonnet | 1–2 chats |
| G | Campaign planner, presentation view, PDF export | Sonnet | 2 chats |

Phases B → C → D give the biggest jump: a real workspace with a cited briefing. E–G add depth.

## Decisions (team, 2026-10-18)

1. **Users:** a marketing manager, and a senior analyst who reports to them. The analyst works in the
   app (segments, planner, Ask). The manager reads the command center, alerts and AI briefing.
   Briefings are written for the manager: short and action-first.
2. **Allocate contacts, not budget, to start.** The bank data has contacts per customer
   (`campaign`), not spend. The allocation page splits a pool of calls/contacts across segments by
   expected conversion, with a contact-fatigue cap. Budget allocation follows when a file has a cost column.
3. **Saving: simple.** No accounts. Chat history (and the briefings made in it) is kept on the user's
   computer and listed in a sidebar, so you can reopen a past conversation. Uploaded data still
   needs re-uploading. This replaces "every visit starts fresh" for chats only.
4. **Industry updates sources:**
   - **IAB** news and guidelines (iab.com, already allowed).
   - **ANA** news/RSS (ana.net, already allowed; 15 s crawl delay).
   - **Marketing Dive** (marketingdive.com): a free daily trade publication with an RSS feed.
     Its robots.txt is checked on first sync, and it is skipped automatically if crawling isn't allowed.
   The feed stores headline, date, source link and a 1–2 line summary only, never full articles.
