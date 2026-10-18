# Product plan: from chatbot to marketing workspace

Status: proposed 2026-10-18, waiting for the team's go-ahead. Inspired by the FoodBridge "network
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

## Decisions needed from the team

1. **Who is the user?** E.g. a marketing manager at a bank, an agency analyst, or a small business.
   This decides the KPIs on the command center.
2. **Allocate what?** Budget across channels (needs a cost column) or contacts across segments
   (works with the bank data now).
3. **Sign-in and saving:** keep "every visit starts fresh" (simplest, private), or add saved
   workspaces (needs accounts and a database, like FoodBridge's "Sign in to live workspace")?
4. **Industry updates:** which sites to follow (e.g. IAB news, ANA news, Google Ads / Meta policy
   pages)?
