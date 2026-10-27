# Workspace design (phase A of PRODUCT_PLAN.md)

Status: design, 2026-10-18. **All figures in the sketches and the schema example are illustrative placeholders**, not computed from the bank file (except 45,211 rows and 11.7% yes, from HANDOFF section 12). Phases B–G build from this document. Change it here first if the design changes.

Users: **manager** (reads Command center, Alerts, Briefing) and **senior analyst** (works in Segments,
Contact planner, Ask). First data shape: one row per contacted customer with an outcome column
(the bank file). Campaign-level files (spend/clicks per week) get the same pages with different KPIs (section 4.3).

---

## 1. Layout (all pages)

```
┌──────────────────────┬───────────────────────────────────────────────────────────────────────┐
│ ◆ Backstory          │ Workspace › Command center      [Search ⌘K] [bank.csv · May 2008–Nov 2010] [☀] │
│   MARKETING WORKSPACE├───────────────────────────────────────────────────────────────────────┤
│ [Manager] [Analyst]  │ OVERVIEW                                                              │
│                      │ Command center                                       [Export] [Brief me] │
│ OVERVIEW             │ One-line description of the page.                                     │
│  ▣ Command center    │ ───────────────────────────────────────────────────────────────────── │
│  ◫ Segments          │                         page content                                  │
│ ANALYZE & PLAN       │                                                                       │
│  ⇄ Contact planner   │                                                                       │
│  ◎ Campaign planner  │                                                                       │
│ OPERATIONS           │                                                                       │
│  ⚠ Alerts        (3) │                                                                       │
│ INTELLIGENCE         │                                                                       │
│  ✦ AI briefing       │                                                                       │
│  ☰ Industry updates  │                                                                       │
│  ⌕ Knowledge library │                                                                       │
│  💬 Ask              │                                                                       │
│  ▭ Presentation      │                                                                       │
│ ──────────────────── │                                                                       │
│ ● Data: bank.csv     │                                                                       │
│   45,211 rows · y=yes│                                                                       │
│   [Change data]      │                                                                       │
│ HISTORY              │                                                                       │
│   Briefing 18 Oct    │                                                                       │
│   Chat: segments…    │                                                                       │
└──────────────────────┴───────────────────────────────────────────────────────────────────────┘
```

- **One menu for everyone** (2026-10-20: the Manager / Analyst toggle was removed because both views
  showed the same pages). The app opens on the Command center. The AI briefing keeps a
  "Written for: manager / analyst" choice, which changes the briefing's depth.
- **No data loaded:** every page shows one empty state: "Upload a file or pick a sample", with the
  three samples plus the bank file. The upload sets the data for all pages.
- **Data badge** = file name + date range (from facts `meta.period`), or row count if there are no dates.
- Dark theme by default, light toggle; style follows the FoodBridge look (cards with a coloured left
  edge, uppercase section labels, teal accent).
- Plain front end (current stack: one `index.html`, `app.js`, `style.css`), hash routing (`#/command`,
  `#/segments` …). No framework, to keep the build simple.

---

## 2. Pages

Every figure on every page carries a small `ⓘ` with its source: the fact id, and the column/formula
(e.g. "conversion_rate = rows where y = yes ÷ rows · bank.csv").

### 2.1 Command center (manager landing)

```
OVERVIEW · Command center
┌ CUSTOMERS CONTACTED ┐┌ CONVERSION RATE ┐┌ CONVERSIONS ┐┌ CONTACTS / CUSTOMER ┐┌ ALERTS ┐
│ 45,211              ││ 11.7%           ││ 5,289       ││ 2.8                 ││ 3      │
│ May 2008 – Nov 2010 ││ 95% CI 11.4–12.0││ y = yes     ││ median 2 · max 63   ││ 1 high │
└─────────────────────┘└─────────────────┘└─────────────┘└─────────────────────┘└────────┘
┌ Conversion over time (by month) ─────────────────┐┌ What needs attention ──────────────┐
│ line chart, with the number of contacts as bars  ││ ⚠ `duration` would leak into models │
│                                                  ││ ▲ students convert 2.4× average     │
└──────────────────────────────────────────────────┘│ ▼ conversion falls after 3 contacts │
┌ Best and worst segments (top 3 / bottom 3) ──────┐└──── [See all alerts] ──────────────┘
│ segment · size · conversion · lift · CI          │
└──────────────────────────────────────────────────┘
```

Data: `facts.kpis`, `facts.trend`, `facts.segments` (top/bottom), `facts.alerts` (top 3).

### 2.2 Segments (analyst landing)

```
OVERVIEW · Segments
[Split by: job ▾] [then by: none ▾]   [min size 200 ▾]          [Export CSV] [Ask about this]
┌ Conversion by job (bar with CI whiskers, sorted, average line) ───────────────────────────┐
└──────────────────────────────────────────────────────────────────────────────────────────┘
│ Segment   │ Customers │ Conversions │ Rate  │ 95% CI      │ Lift │ Share of conversions │
│ student   │ 938       │ 269         │ 28.7% │ 25.9–31.7   │ 2.45 │ 5.1%                 │
│ …                                                                                       │
Gains chart (deciles of the "who to contact" model, *without* leakage columns) + AUC
```

Data: `facts.segments` (one table per segmenting column, precomputed), `facts.model`.

### 2.3 Contact planner (FoodBridge "Supply allocation")

```
ANALYZE & PLAN · Contact planner                                   [Save draft] [Export CSV]
A draft for discussion; it doesn't make any calls.
┌ CONTACT POOL ┐┌ HELD FOR TESTS ┐┌ TO ALLOCATE ┐┌ EXPECTED CONVERSIONS ┐┌ VS. EVEN SPLIT ┐
│ 10,000       ││ 10% · 1,000    ││ 9,000       ││ 1,410 (1,320–1,500)  ││ +38%           │
└──────────────┘└────────────────┘└─────────────┘└──────────────────────┘└────────────────┘
┌ 1 · Pool ─────────────────────┐ ┌ How the pool is split (stacked bar + legend) ───────────┐
│ [10000] [5K][10K][25K][50K]   │ └─────────────────────────────────────────────────────────┘
│ Held for tests ──●──── 10%    │ ┌ Segments (tick to include) ─────────────────────────────┐
├ 2 · Policy ───────────────────┤ │ ☑ student  rate 28.7%  contacts 1,200  exp. conv. 344   │
│ [Follow performance][Blend]   │ │ ☑ retired  …                                            │
│ [Even split]                  │ │ ☐ blue-collar …                                         │
│ performance 70% · 30% even    │ └─────────────────────────────────────────────────────────┘
├ 3 · Limits ───────────────────┤
│ Max contacts per customer [3] │
│ Split by: [job ▾]             │
└───────────────────────────────┘
```

Maths (in the facts layer, so it is tested in Python, not in JavaScript):
- For each included segment *s*: rate *r_s* (from facts), size *n_s*, and a **fatigue curve**
  *r_s(k)* = conversion rate among customers in *s* with `campaign` = *k* (pooled across segments
  when a cell has under 100 rows).
- Policy weight *w_s* = α·(r_s / Σr) + (1−α)·(1/S), with α from the slider (1 = follow performance).
- Contacts *c_s* = round(w_s · to_allocate), capped at *n_s* × max-contacts-per-customer; the excess
  goes to the next best segments.
- Expected conversions = Σ over attempts *k* of customers reached × *r_s(k)*, with a 95% range from
  the rate CIs. "vs. even split" compares with α = 0.
- Clearly labelled as an estimate from past data (correlation, not proven uplift).

### 2.4 Campaign planner (phase G)

Pick one segment → card with: who (size, profile vs. average), best channel (`contact`), best month,
contact-fatigue curve for the segment, previous-campaign effect (`poutcome`), and a cited "how to
position the offer" note (OpenStax segmentation/positioning excerpts). Export as a one-page brief.

### 2.5 Alerts

List grouped by severity (high / medium / info). Each item: title, one-line why, evidence numbers,
"Ask about this" button (opens Ask with the alert as context). Rules in section 4.4.

### 2.6 AI briefing (removed 2026-10-20: repeated the Command center, Alerts and Ask)

```
INTELLIGENCE · AI briefing
┌ What do you need? ────────────────┐ [Generate briefing] [Download .md]           model: sonnet / offline
│ Briefing type [Weekly manager ▾]  │ ┌ Briefing · bank.csv · May 2008–Nov 2010 ───────────────────┐
│  · Weekly manager briefing        │ │ Headline                                                   │
│  · Segment deep-dive              │ │ What the data shows   (every figure cites a fact id)       │
│  · Contact plan rationale         │ │ Who it affects                                             │
│  · Data quality report            │ │ Recommended actions this week (3–5, each with its reason)  │
│ Audience [Manager ▾ / Analyst]    │ │ Industry context (cited IAB/ANA/OpenStax/updates)          │
│ Tools used: facts, alerts,        │ │ Caveats                                                    │
│ library, industry updates. No     │ └────────────────────────────────────────────────────────────┘
│ numbers are computed by the AI.   │ ┌ Ask a follow-up ───────────────────────────────────────────┐
└───────────────────────────────────┘ │ [Why students? ] [What would change with 5 contacts max?]  │
                                      └────────────────────────────────────────────────────────────┘
```

Contract:
- Input = `facts.json` (trimmed to the briefing type) + up to 6 library excerpts + up to 5 industry
  updates. **No raw data, no code tool.** One model call; about 3–5k input tokens.
- Output = Markdown with the fixed headings. Every number must appear in the facts with a
  `[fact:kpis.conversion_rate]`-style citation; the front end turns these into `ⓘ` chips.
- **Validator** (Python, after the call): every number in the text must match a facts value
  (after rounding) or sit inside a citation; otherwise the sentence is flagged "unverified" in the
  UI. Phase D tests this with a fake model.
- **Offline / no key:** a template fills the same headings from the facts (top alerts, top/bottom
  segments, fatigue point), so the page always works.
- Follow-ups go to Ask with the briefing and facts as context, so the full analysis tools are
  available there.

### 2.7 Industry updates (FoodBridge "policy timeline")

Timeline list: date · source chip (IAB / ANA / Marketing Dive) · headline (link) · 1–2 line
summary · topic tags (privacy, measurement, retail media, AI, email/SMS rules). Filter by source
and topic. "Use in briefing" toggle per item. Stored in the knowledge index as `kind = "update"`
with a `published` date; only headline, date, link and a short summary are stored.

### 2.8 Knowledge library

Today's sources panel as a page: per-source doc counts, last sync, [Update sources], a search box
with results, and `add-file` instructions for OpenStax.

### 2.9 Ask

Today's chat, unchanged in behaviour, plus: a context chip when opened from another page ("About:
alert 'conversion falls after 3 contacts'"), which is sent as a short preface to the model.

### 2.10 Presentation (phase G)

Full-screen slide view: 1 title, 2 KPIs, 3 trend, 4 best/worst segments, 5 contact plan, 6 briefing
actions. Arrow keys to move; Print to PDF via the browser.

---

## 3. History (decision 3: simple, no accounts)

- Stored on the user's computer in `workspace/history/` (git-ignored), one JSON file per item:
  `{id, kind: "chat"|"briefing"|"plan", title, created, dataset: {name, rows, hash}, messages|markdown|plan}`.
- Sidebar "History" lists the latest 20; opening a chat restores its messages (read-only, with
  "Continue" if the same data is loaded, matched by hash). Delete per item and "Clear all".
- Uploaded data is not kept (it is deleted on tab close, as today). **As built:** charts are not
  copied into history; old chats show their text and tables with a note that charts are not kept.
- Config: `DS_HISTORY=on|off` (default on), `DS_HISTORY_MAX=200` items.

---

## 4. Facts layer

### 4.1 Where it runs

`app/facts.py` (as built: one module), pure pandas/numpy/scipy/scikit-learn, **no AI calls**. It is built once
per loaded dataset, right after profiling, in the session worker, and cached as
`sessions/<id>/facts.json`. Target is under 3 s on the 45k-row bank file. The front end only reads
it; the Contact planner calls `POST /api/sessions/{sid}/plan` to recompute with new slider values
(pure function `plan(facts, params)`).

### 4.2 Column roles (detection, editable)

`facts.meta.roles` maps roles to columns; the user can fix them in a small "Data settings" dialog
(phase C), which triggers a rebuild.

| Role | How it's guessed | Bank file |
|---|---|---|
| `outcome` | existing target guess (binary, yes/no-like) | `y` (positive = `yes`) |
| `date` | datetime column, or `month` (+`day`) with no year → period = month only | `month`, `day` |
| `contacts` | name matches contact/campaign/calls/touches and is a small positive int | `campaign` |
| `recency` | pdays/days_since/recency; sentinel −1/999 → "never" | `pdays` |
| `prior_outcome` | poutcome/previous_outcome | `poutcome` |
| `channel` | channel/contact/medium/source (categorical) | `contact` |
| `segment_candidates` | categoricals with 2–30 levels + binned numerics (age, balance in quantiles) | job, marital, education, housing, loan, default, age band, balance band |
| `leakage` | post-outcome names (duration, call_length, …) or single-feature AUC > 0.95 | `duration` |
| `id` | unique per row | none |
| `spend`, `revenue`, `impressions`, `clicks` | campaign-level files (4.3) | none |

### 4.3 Schema (`facts.json`, version 1)

```json
{
  "version": 1,
  "meta": {
    "dataset": "bank.csv", "rows": 45211, "hash": "sha256…",
    "kind": "customer_outcome",            // or "campaign_performance"
    "period": {"from": "May", "to": "Nov", "has_year": false, "label": "May–Nov (year not in data)"},
    "roles": {"outcome": {"column": "y", "positive": "yes"}, "contacts": "campaign", "...": "..."},
    "built_at": "2026-10-18T12:00:00Z", "build_ms": 1800
  },
  "kpis": [
    {"id": "customers", "label": "Customers contacted", "value": 45211, "format": "int",
     "source": "rows in bank.csv"},
    {"id": "conversion_rate", "label": "Conversion rate", "value": 0.117, "ci": [0.114, 0.120],
     "format": "pct", "source": "rows where y = yes ÷ rows",
     "definition_ref": null}                 // filled when the library has a matching definition
  ],
  "trend": {"by": "month", "points": [{"period": "may", "n": 13766, "rate": 0.067, "ci": [0.063, 0.071]}]},
  "segments": {
    "job": [{"id": "job=student", "value": "student", "n": 938, "conversions": 269,
             "rate": 0.287, "ci": [0.259, 0.317], "lift": 2.45, "share_conv": 0.051}]
  },
  "fatigue": {"column": "campaign",
              "overall": [{"k": 1, "n": 17544, "rate": 0.146, "ci": [0.141, 0.151]}],
              "by_segment": {"job=student": [{"k": 1, "rate": 0.33, "n": 410}]},
              "drop_after": 3},
  "prior": {"column": "poutcome", "table": [{"value": "success", "n": 1511, "rate": 0.647}]},
  "model": {"type": "gradient_boosting", "excluded": ["duration"], "auc": 0.79, "auc_ci": [0.78, 0.80],
            "gains": [{"decile": 1, "rate": 0.41, "cum_share_conv": 0.35}],
            "top_drivers": [{"feature": "poutcome", "importance": 0.21}]},
  "alerts": [
    {"id": "leakage:duration", "severity": "high", "kind": "data",
     "title": "`duration` would leak into a who-to-contact model",
     "why": "Call length is only known after the call; it alone separates outcomes (AUC 0.80).",
     "evidence": {"column": "duration", "auc": 0.80}, "fact_refs": ["meta.roles.leakage"]}
  ],
  "quality": {"missing": {}, "sentinels": {"pdays": -1}, "unknown_levels": {"poutcome": 0.82}}
}
```

Rules for every fact:
- Rates come with a **Wilson 95% CI**; segments under the minimum size (default 200 rows or 20
  conversions) are kept but marked `"small": true` and never ranked top/bottom.
- `lift` = segment rate ÷ overall rate.
- Every object has a stable `id`, so briefings can cite it (`[fact:segments.job.job=student]`).
- Numbers are stored unrounded; formatting is done by the front end and the briefing renderer.

`campaign_performance` files (e.g. `marketing_campaigns.csv`) use the same structure with KPIs from
IAB definitions (CTR, CPM, CPC, CPA, ROAS, viewability rate) by channel/campaign, `trend` by week,
`segments` by channel and campaign, and alerts on CPA jumps and invalid-traffic share. Built in
phase C after the customer-outcome path.

### 4.4 Alert rules (v1)

| Id | Fires when | Severity |
|---|---|---|
| `leakage:<col>` | column has the `leakage` role | high |
| `fatigue` | rate at k = `drop_after`+1 is below half the k=1 rate, with n ≥ 200 | medium |
| `segment_high:<id>` / `segment_low:<id>` | lift ≥ 1.5 or ≤ 0.6, CI excludes the overall rate, not small | info / medium |
| `trend_drop` | last period's rate is below the previous period's CI | medium |
| `sentinel:<col>` | sentinel values (−1, 999) present and over 50% of rows | info |
| `unknown_share:<col>` | "unknown" level over 30% in a role column | info |
| `imbalance` | positive share under 5% (models need care) | info |

### 4.5 API (new endpoints)

| Method + path | Returns |
|---|---|
| `GET /api/sessions/{sid}/facts` | facts.json (builds it if missing; 409 if no data) |
| `POST /api/sessions/{sid}/facts/roles` | update roles → rebuild → facts |
| `POST /api/sessions/{sid}/plan` | `{pool, reserve_pct, alpha, max_per_customer, split_by, include[]}` → plan rows + totals |
| `POST /api/sessions/{sid}/briefing` | `{type, audience}` → streamed Markdown + `{model, offline, unverified[]}` |
| `GET /api/updates?source=&topic=` | industry update items |
| `GET/DELETE /api/history[/{id}]` | history list / item / delete |

---

## 5. Build tickets

| Phase | Ticket | Files (expected) | Tests |
|---|---|---|---|
| B | App shell: sidebar, header, hash routes, empty state, Ask = current chat | `static/index.html`, `app.js`, `style.css` | md/UI tests; Playwright smoke |
| B | History store + sidebar list | `app/history.py`, `main.py`, `app.js` | save/list/delete, max items, no data kept |
| C | Role detection + facts builder (customer_outcome) | `app/facts/{roles,build,stats}.py` | bank-like fixture: roles, CIs, lift, fatigue, leakage, < 3 s |
| C | Command center + Segments pages | `app.js`, `style.css` | renders from a facts fixture |
| D | Briefing: prompt, call, validator, offline template, page | `app/briefing.py`, `prompts.py`, `app.js` | fake model; validator flags an invented number; offline output has all headings |
| E | Planner maths + page | `app/facts/plan.py`, `app.js` | caps respected, α=0 is even, totals add up |
| F | Alerts page; updates crawler (IAB/ANA/Marketing Dive), timeline page | `app/knowledge/updates.py`, `sources.py`, `app.js` | fixture feed; robots-blocked source skipped; summary-only storage |
| G | Campaign planner, presentation, campaign_performance facts | various | per page |

Done means: tests green, CHANGELOG entry with "How to test", README "What's new" row for
user-visible phases.

---

## 6. Several related files (added 2026-10-20)

`app/links.py`. On every upload, `build_model()` looks for shared ID columns between the raw files
(same values, unique on at least one side, at least 30% overlap). It picks a main table (has a yes/no
outcome, then is one row per ID, then the largest) and left-joins every reachable file onto it:
unique-key files add columns; many-rows-per-key files are aggregated per key (`<file>_count`,
`_total_<col>`, `_avg_<col>`, `_top_<col>`, `_last_<col>`); `in_<file>` = yes/no. The result is
registered as the dataset `combined` (also `df` in the Python session), which pages use by default
and which the system prompt describes. `find_links()` still lists shared IDs, shared categories and
date overlap for the Data model page.
