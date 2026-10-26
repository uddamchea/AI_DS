# What's changed

Newest first. Each entry says what changed in plain language and how to check it after you pull
the update (`git pull`, `uv sync`, `uv run python -m app`).

## 2026-10-26: Saved chats keep their charts; answer cards always highlighted

- Fixed: charts disappeared from old chats in Recent chats, because they lived in the browser session that is deleted when the tab closes. Charts and downloadable files are now copied into the saved chat, so you can prepare answers in advance and open them in a demo with their charts. (Chats saved before this update still lack charts; ask them again.)
- Fixed: some answers showed plain text instead of the highlighted boxes. Every answer with these parts now gets the same card: The senior analyst's read (orange), What to do next (blue), Keep in mind, Build the skill, and Ask next chips, even when the answer doesn't start with "Answer:". Offline answers get it too.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Cmd+Shift+R.
2. Load the churn sample and ask "how does churn differ by contract?". The answer shows a chart and the orange senior analyst's read box.
3. Close the browser tab, open the app again and click that chat under Recent chats: the chart is still there.
4. Before a demo, run your three prepared questions, close the tab, and check each chat under Recent chats shows its charts.

## 2026-10-25: Funnel charts in slide style

- Funnel charts now look like a presentation funnel: a numbered blue band per stage on the left (stage name, count, share of the top stage and of the previous stage) and a tapered funnel on the right that darkens from light to deep orange, with each stage's share of the top written inside.
- The funnel's shape is illustrative (evenly tapered so every stage stays readable); the numbers carry the data.

How to test (needs your API key):
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Cmd+Shift+R.
2. Upload your campaign file and ask "Show me the funnel".
3. The chart shows numbered blue bands with counts and percentages, and an orange funnel getting darker toward the bottom.

## 2026-10-25: Cleaner Senior analyst's read box

- Removed the small grey subtitle under "The senior analyst's read" in Command center.

How to test:
1. Run `git pull`, restart the app and reload with Cmd+Shift+R.
2. Open Command center: the box title has no subtitle under it.

## 2026-10-25: ⓘ explanations open reliably

- Fixed: hovering ⓘ showed nothing in Safari (or only after a long wait) and never worked on touch screens. ⓘ now opens Backstory's own pop-up instantly on hover, and stays open when clicked or tapped (click elsewhere or press Esc to close). It also works with the keyboard (Tab to it).
- The Average and Median pop-ups now explain the calculation fully: which rows count, how the 95% range is worked out, and how to read the two together.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Cmd+Shift+R (Safari: Cmd+Option+R).
2. Load a sample and open Command center. Hover ⓘ next to Average revenue: the explanation appears at once.
3. Click ⓘ next to Median revenue: it stays open; click elsewhere to close it.

## 2026-10-25: Simple view of the Architecture

- Architecture now opens on a **Simple view** for non-technical readers: five steps (you bring data → Backstory tidies it → it works out the key numbers → you ask, it analyses → you get answers you can use). Click a step for a plain explanation and a real example.
- Two boxes explain what stays on your computer and what goes over the internet.
- The full map is one click away under **Technical view** (unchanged).

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. Open Architecture: five steps appear. Click Step 4 to read its explanation and example.
3. Click Technical view: the detailed map appears. Click Simple view to go back.

## 2026-10-25: Backstory coaches like a senior analyst (no page changes)

- Ask now answers as a senior marketing analyst coaching a newer one:
  - Every claim names the group and its numbers, with business impact sized where possible.
  - It gives a verdict with how sure it is, and uses industry benchmarks only when a source backs them.
  - Filler phrases are banned.
- Two new parts in every answer card: **The senior analyst's read** (what to believe, the trap a newer analyst often falls into, what good looks like) and **Build the skill** (the concept and its formula, how to repeat the analysis yourself, when not to use it).
- Offline answers coach too, and yes/no comparisons are now specific: "Month-to-month: 42.8% churn (477 of 1,115) vs 6.6% for Two year: 6.5 times as high", with whether the gap beats the noise and its size.
- Command center has a **Senior analyst's read** box: the biggest lever with its size, whether the gap is real, what to check first, and how to read the trend, plus a "Coach me through this in Ask" button.
- Hovering ⓘ on any headline number now explains what it means and how experienced analysts read it, not just how it is calculated.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. Load the customer churn sample, open Command center and read "The senior analyst's read" box; hover ⓘ next to Churn rate.
3. In Ask type "how does churn differ by contract?": the answer gives each contract's churn with counts, says the gap is real, and ends with "The senior analyst's read" and "Build the skill".
4. With your API key, ask anything about your campaign file: the answer names groups and numbers, sizes the impact, and includes the two coaching parts.

## 2026-10-23: Architecture map shows what information flows where

- Every box now lists what it **outputs** (e.g. Facts layer: "Facts JSON: KPIs with 95% ranges, trend, segments, alerts") and two tables: what it **receives** and what it **sends**, from/to which part, and in what format (HTTP JSON, DataFrame, code string, HTTPS to the Claude API, files on disk).
- Every line is clickable: it shows what travels along it, the format, and what each end outputs.
- Flows now say at each step what is handed over (e.g. "receives from AI agent: Python code written by Claude · code string over a pipe").
- "Show data formats on highlighted lines" writes the format on the lines that are lit up.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. Open Architecture. Click "Facts layer": read Outputs, Receives and Sends.
3. Click the line between "AI agent" and "Claude API": it shows exactly what is sent to Claude (column summaries and a few sample rows, never whole files).
4. Tick "Show data formats on highlighted lines" and play "Upload a file": formats appear on each lit line and each step says what it receives.

## 2026-10-23: Interactive Architecture map

- New page **Analyst → Architecture**: a live map of how Backstory is built, in five lanes (browser pages, server, data layer, intelligence, execution & outside world).
- Click any box to see what it does, which files hold it, and what it receives from and sends to; hover to highlight its connections.
- "Play a flow" buttons (Upload a file, Ask a question with AI or offline, Open Command center, Industry updates) light up the path step by step with a numbered explanation.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. Open Architecture in the left menu (under Analyst).
3. Click "Facts layer": its links light up and the panel explains it.
4. Click "Ask a question (AI)": boxes light up in order with numbers 1-8 and the steps are listed below.
5. Switch light/dark with ◐: the map stays readable.

## 2026-10-23: Proper funnel charts and a marketer's playbook in Ask

- Funnel charts: bars start at the left, top to bottom, with labels beside each bar that never overlap. Each stage shows its count and its share of the TOP stage (e.g. "57.0M · 1.9% of impressions"); the step-to-step rate is shown smaller underneath. A by-channel version shows where each channel loses people, with below-average channels in orange.
- For every marketing dataset, Ask first states its **Assumptions** (what a row is, which columns are spend, revenue/ROI, funnel stages, date), then answers with a marketer's six questions in mind: what's working (and whether gaps beat noise), where people are lost, what's efficient, who to target, what to do next (budget moves with ranges), and whether the data can be trusted.
- "Try asking" suggestions for campaign files now follow those six questions.

How to test (needs your API key):
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. Upload tira_campaign_data.csv. The Try asking chips show the six marketer questions.
3. Ask "Show me the funnel": the chart is left-aligned, labels are readable, and each stage says "% of impressions".
4. Ask "Where do we lose people by channel?": a three-panel chart shows each channel's share of impressions at each stage.
5. Every first answer starts with an "Assumptions:" line.

## 2026-10-23: Missing cells filled at upload, and trends kept when some dates are blank

- Fixed: the "over time" chart and the date range picker disappeared when more than 10% of rows had no date. They now show whenever at least half the rows have a date; rows without one are left out of the trend only.
- Missing cells are now handled at upload, column by column:
  - Main result blank (yes/no outcome or revenue): the row is removed, because it cannot be counted.
  - Numbers: filled with the median (skewed or whole numbers) or the average (evenly spread numbers).
  - Categories: the most common value when under 5% is blank, otherwise "Unknown" as its own group.
  - Two-value columns: the most common value.
  - Left blank on purpose: dates, IDs, free text and columns more than 60% empty.
- Command center → What needs attention shows one "Missing data" line with a "What was changed" list per column. Ask knows about the changes too, and the data quality check shows what was done to each column.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. Upload your campaign file with missing cells and open Command center.
3. The "Average revenue over time" chart and the date range are back.
4. Under What needs attention, read the "Missing data" line and click "What was changed" to see each column's fix.
5. In Ask type "check data quality": the table shows what Backstory did to each column.

## 2026-10-23: Unsaved-changes warning and one-click runs from Analyst settings

- Leaving Analyst settings (another page, reload or closing the tab) with unsaved changes now asks "Leave without saving?". Cancel keeps you on the page with your edits.
- After saving, a "Next: run it in Ask" box offers one-click buttons: Build a predictive model, Explore the data, Find customer segments, Forecast the trend. Each opens Ask and sends the request. "Save and build a model" at the bottom does both in one step.
- You can also just type any request in Ask: saved settings apply to every new answer.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. Load the customer churn sample, open Analyst settings, change Cross-validation folds to 3 and click Command center: a warning appears. Click Cancel; you stay on the page.
3. Click Save settings: the "Next: run it in Ask" box appears. Click Build a predictive model.
4. Ask opens and answers; the Model report says "3-fold".

## 2026-10-23: Analyst settings fixes from review

- The baseline is always compared first, whatever order models are ticked in.
- Precision and recall for multi-class targets are scored correctly.
- "Pick the threshold that maximises F1" now chooses the threshold on validation (or training) rows, never on the test set, so test results stay honest.
- Bad saved values (e.g. "inf") fall back to defaults instead of erroring.
- The AI now receives only the settings you changed (plus a one-line summary of defaults), which saves usage.
- The page explains which settings work without an API key; "Saved" stays visible after saving.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. In Analyst settings tick Random forest first and Baseline last under classification models, tick "Pick the threshold that maximises F1", and Save.
3. Load the churn sample and ask "Build a model to predict churn": in the Model report the baseline is listed first, and Data preparation says the threshold was chosen on training rows.

## 2026-10-23: Analyst settings page

- New menu section **Analyst → Analyst settings** for analysts and data scientists. Over 60 settings in 8 groups: General (seed, sampling, decimals), Data preparation (missing numbers/categories, dropping sparse columns, outliers, scaling, log transform, encoding, rare categories, duplicates, excluded columns), Data partition (test %, validation %, stratified/random/time-based split, k folds, repeats, shuffling), Predictive modeling (task, candidate models, winning metric, choose winner on CV/validation/test, class imbalance, threshold, tuning, feature importance), Exploratory analysis, Clustering, Time series and Visualization.
- Ask follows them: the AI gets them as instructions, and the built-in offline analyses (models, correlations, distributions) use them directly. The Model report lists the settings applied.
- Save, Reset to defaults, Export and Import (share a settings file with the team), and a search box. Changed settings are marked.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. Open Analyst settings in the left menu. Set Cross-validation folds to 3, Test set % to 30, Validation set % to 10, tick Random forest under candidate models, set Hyperparameter tuning to grid search, and click Save settings.
3. Load the customer churn sample and in Ask type "Build a model to predict churn".
4. In the Model report check: "3-fold", "validation", "test 600 (30%)", Random forest among the models, and a grid search under Tuning.
5. Click Reset to defaults to go back.

## 2026-10-22: Command center formatting for large and campaign-style files

- Big money figures are shortened ($27.98B, $4.20M) so headline cards never overflow.
- Labels read naturally mid-sentence ("the overall revenue", not "Revenue"); the spread figure moved into the ⓘ tooltip.
- For files without a yes/no column, revenue is no longer split by other result numbers (clicks, leads, conversions, ROI, cost, engagement score): that only said "bigger campaigns earn more". Splits and alerts now use traits you can act on: campaign type, channel, audience, duration.
- When groups differ by less than 10%, the chart says no group stands out instead of recommending one, and an empty "What needs attention" box says nothing unusual was found.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. Upload tira_campaign_data.csv and open Command center.
3. Total revenue shows in a short form (e.g. $28.45B) inside its card.
4. "What needs attention" and the chart under the trend mention Campaign Type, Channel Used or Target Audience, not Clicks or Conversions.

## 2026-10-22: Every model answer includes a full Model report

- When Ask builds any model (prediction, classification, regression, clustering, forecasting), Technical details now lists: 1 goal and target, 2 data preparation (rows used, columns excluded and why, missing values, encoding), 3 data partition (train/test sizes, stratification, cross-validation), 4 every model considered with its score, 5 the model selected and why, 6 tuning, 7 test-set performance, 8 drivers, 9 limits. A table compares all models.
- Works both with an API key (the AI is instructed to report these steps with real numbers) and in offline mode (the built-in model writes the report itself).

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. Load the customer churn sample and in Ask type: "Build a model to predict churn".
3. Open Technical details: check for the 9 numbered steps and the "Models considered" table (baseline, logistic regression, gradient boosting).
4. Load the retail sales sample and ask "Predict revenue": the same report appears with R2 instead of ROC AUC.

## 2026-10-22: Works without a yes/no column; Ask is the landing page

- Files without a yes/no result (sales, orders, survey scores...) now get a full workspace. Backstory picks the main number: a purchase amount or revenue first, otherwise the most telling number. Command center then shows the record count, average, total (for money) and median, the average over time, the group with the highest average, and alerts for groups well above or below average. Segments and Presentation use the same number.
- Number columns that are just parts of the main number (units, unit price, discount for revenue) are not shown as "drivers".
- The app now opens on Ask instead of Command center.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. The app opens on Ask (the "Hi, I'm Backstory" page).
3. Click "try the retail sales sample", then open Command center: Records 1,500, Average revenue about $941, Total revenue about $1.41M, a revenue-over-time chart and "Average revenue by category" with Hardware on top.
4. Open Segments and Presentation: numbers show in dollars, not percentages.
5. Load the customer churn sample: everything still shows churn rates as before.

## 2026-10-22: Contact planner and Predictions removed

- The Contact planner (with Group brief) and Predictions pages are gone from the menu and the app. Command center, Segments, Industry updates, Ask and Presentation stay. You can still ask Ask to build a prediction model.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. The left menu shows Overview (Command center, Segments) and Intelligence (Industry updates, Ask, Presentation) only.
3. Click through each page: all open without errors.

## 2026-10-22: Segments shows who brings the most valuable customers

- When your data has a purchase amount (revenue, sales, payment value, charges...), Segments now opens with a "Top spending groups" summary: which channel brings the most money overall, which brings the most valuable customers each, which customer trait (age, state, gender...) spends most, and the richest channel + trait combination. A table lists the top 5 groups.
- "Value by" lets you pick any trait: chart of value per customer against the average, plus a table of customers, total, share of total, value per customer and share who bought.
- A channel × trait grid shows value per customer for every combination (darker = more valuable; faded = few customers).
- The purchase amount is no longer offered as a way to split the conversion rate (only buyers have one, so it was circular).

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. Load a file with a channel column, a customer trait (age, state...) and a purchase amount, e.g. the retail sales sample or your Olist files.
3. Open Segments: read the "Top spending groups" sentences and table at the top.
4. Change "Value by" to another trait and check the chart and table update.
5. Scroll to the channel × trait grid and hover a cell to see its customer count and total.

## 2026-10-22: Data settings removed from Segments

- The "Data settings" box (outcome column and leakage choices) is gone from the Segments page. Backstory still picks the outcome and hides columns only known after the outcome automatically.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. Load any sample and open Segments. Scroll to the bottom: there is no Data settings box.

## 2026-10-22: Command center shows what drives your main result

- New chart under the trend: your main result (conversion, churn, or return on ad spend for campaign files) split by the customer trait where it differs most. Traits a marketer acts on are preferred: location, channel or origin, demographics, product or payment type. Postcodes, IDs and joined summary columns rank last.
- One plain sentence under the chart compares the best and worst group and says what to do. For churn it reads the right way round (high churn is bad).

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. Click the customer churn sample. Command center should show "Churn rate by contract": Month-to-month about 42.8% against Two year about 6.6%, with a sentence below.
3. Load the marketing campaigns sample: the chart becomes "Return on ad spend by channel", Email on top.
4. Upload the Olist files: the chart should split leads by a trait such as origin.

## 2026-10-22: Olist files always centre on marketing leads

- Fixed: with all Olist files, Backstory could still centre on orders (99,441 rows, 99% "conversion") because the order-items file has "order" in its name. Detail files like order items, payments and reviews no longer count as a sales result; only a file with one row per lead or customer, where only some of them convert (like closed deals), does.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. Upload all the Olist files (geolocation included) in any order.
3. Command center should show 8,000 customers contacted, 842 conversions, about 10.5%.
4. Close the tab, reopen, upload in a different order: identical numbers.

## 2026-10-22: Several files give the same Command center whatever the upload order

- When related files are uploaded, Backstory now picks the main table by what the data says, not by which file came first. It prefers the table with a real yes/no or sales result (for Olist: marketing leads, with "became a closed deal" as the outcome). This replaces the earlier rule "the first file you upload is the main table".
- A yes/no column where every row is "yes" (the 100% conversion you saw) is no longer used as the outcome.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. Upload all the Olist files in any order. The Command center should show 8,000 customers contacted and about 10.5% conversion.
3. Close the tab, open the app again, and upload the same files in a different order. The numbers should be identical.

## 2026-10-22: Chart titles always sit top-left

- Some AI charts placed their title as free text in the centre, so the stylist missed it. Those titles are now moved top-left in Backstory's heading style too.

How to test:
1. Stop the app (Ctrl+C), run `git pull`, then `uv run python -m app`, and reload with Ctrl+Shift+R.
2. In Ask, type: "Show a bar chart of what drives revenue most".
3. The chart title should sit at the top left in a medium-weight dark font, not centred and heavy bold.

## 2026-10-22: Charts in Ask look like Backstory, not default Python

- Smaller, lighter text; titles left-aligned and semibold; soft gray error bars instead of black.
- Charts sit in the answer without a box frame, on white with rounded corners, and are no longer stretched.
- The AI is told to label charts in plain English and to leave colors and fonts to Backstory.

How to test:
1. Run `git pull`, `uv sync`, then `uv run python -m app`; reload the browser with Ctrl+Shift+R (Cmd+Shift+R on Mac).
2. Load a sample, open Ask and type: "Show a bar chart of what drives the outcome most".
3. Check the chart: blue bars, small gray labels, title top-left, no black lines, no gray box around it.
4. Switch to dark mode (◐): the chart stays readable on a white card.

## 2026-10-21: Chart stylist: every chart in Backstory colors

**What changed**
- A dedicated **chart stylist** now restyles every chart the AI produces in Ask, just before you
  see it, even when the AI's code picked its own colors:
  - blue first, orange second, then their lighter and darker shades (each chart panel starts with blue);
  - heatmaps run blue ↔ orange; other color scales use a blue ramp;
  - titles on the left, clean axes, light gridlines, legends without boxes; grays stay gray.
  It runs on your computer: no extra AI calls, no extra cost.
- A matching helper for developers, `chart-stylist` (in `.claude/agents/`), keeps future chart work
  on the same scheme in the app pages, the presentation and the PDF.

**How to test** (needs your API key)
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. In Ask, request a chart in other colors, e.g. "Plot conversions by channel as red and green bars
   and a viridis heatmap of the correlations".
3. The chart comes back in blue and orange, titled on the left, with a blue-to-orange heatmap.

## 2026-10-21: Every answer is a card; fewer cut-off answers

**What changed**
- Answers that don't follow the usual structure (for example one that was cut off, or a short
  correction) are now shown in the same card layout, full width, with charts, tables, code and
  sources folded under **Technical details**. Before, they appeared as narrow, plain text.
- Answers are cut off less often: the AI may write a bit more per reply (balanced setting: 4,096
  instead of 3,072 tokens), and it is told to keep answers under ~350 words with at most five
  short technical bullets and no separate long sources list.

**How to test** (needs your API key)
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Ask a broad question (e.g. "Analyse coupon redemption"). The answer appears in a card.
3. If it says it was cut off, type "Continue": the follow-up is also a card.

## 2026-10-21: Sidebar logo matches the Ask title

**What changed**
- "Backstory" in the top-left corner now uses the same serif type and blue-to-orange gradient as
  "Hi, I'm Backstory." on the Ask page, in light and dark mode.

**How to test**
1. Pull the update and reload with Cmd+Shift+R.
2. Compare the top-left "Backstory" with the Ask greeting: same typeface and colors.

## 2026-10-21: Fixed: the page slid away when scrolling

**What changed**
- When the sidebar got long (menu, recent chats, files, usage), scrolling moved the whole page and
  left a blank screen with the question box at the top. Now the page stays fixed: the sidebar and
  the main area each scroll on their own.

**How to test**
1. Pull the update, reload with Cmd+Shift+R.
2. Load two files so the sidebar is long. Scroll in the sidebar and in Ask: the question box stays
   at the bottom and the page never slides off screen.

## 2026-10-21: The app is now called Backstory

**What changed**
- New name: **Backstory** (tagline: *every number has a backstory*). It appears in the browser tab,
  the sidebar title, the Ask greeting ("Hi, I'm Backstory."), the answer cards, the start-up message,
  the README and the guides.
- The GitHub repository and the folder on your computer are still called `AI_DS`, so `git pull`,
  `cd AI_DS` and the other commands are unchanged.

**How to test**
1. Pull the update, run `uv sync`, restart the app, reload with Cmd+Shift+R.
2. The browser tab says "Backstory · Marketing workspace", the sidebar says "Backstory", and Ask
   says "Hi, I'm Backstory."

## 2026-10-21: Remove or replace uploaded files

**What changed**
- Each file in the sidebar has two small buttons:
  - **×** removes the file (after asking). Pages, the chat and the combined table stop using it.
  - **↻** replaces it: pick a new file, and it takes the old one's place.
- Uploading a file with the **same name** as one already loaded asks whether to replace it
  (Cancel keeps both).
- The old file is only removed once the new one has arrived intact; a rejected upload keeps it.
- The combined table cannot be removed by itself; remove one of the files it is built from.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Load two files. Hover a file in the sidebar: click **×** and confirm; it disappears, and the
   Command center updates.
3. Click **↻** on a file and choose another file: it is replaced.
4. Upload a file with the same name again: the app asks to replace it.

## 2026-10-21: Predictions page; simpler menu

**What changed**
- New **Predictions** page (Analyze & plan): pick the yes/no result to predict and click
  **Build the model**. You get, in plain words, how reliable the model is and what drives it; how
  many positives the top-scored customers hold; the 25 customers most likely to say yes (or churn),
  with a download of every customer and their score; and a **What if…** calculator for one profile.
  Columns known only after the result are left out automatically. Technical details are folded.
- The **Campaign planner** is now the **Group brief** at the bottom of the **Contact planner**.
- Removed the **Data model** and **Alerts** pages. Related files are still joined automatically,
  and the Command center's "What needs attention" still lists the alerts.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. The menu shows: Command center, Segments, Contact planner, Predictions, Industry updates, Ask, Presentation.
3. Load your bank file, open **Predictions**, click **Build the model** (a few seconds). Check the
   plain-words summary, the drivers, and download the scored CSV.
4. In **What if…**, set poutcome = success and click **Predict**: the chance goes up.
5. Open **Contact planner** and scroll down to **Group brief**.

## 2026-10-21: Ask answers in plain language first

**What changed**
- Every answer now leads with plain language for a busy manager: the answer in everyday words,
  key numbers with plain labels, **What this means for you**, a highlighted **What to do next** box
  with concrete actions for the next campaigns, and **Keep in mind** cautions.
- The technical side (tables, statistics, method, model accuracy, the code and the sources) is
  folded into one **Technical details** section at the bottom of the answer; click to open it.
- The AI is told to avoid jargon (no p-values, AUC, "statistically significant"…) in the main
  answer and to explain any unavoidable term the first time (e.g. "ROAS (revenue per $1 spent)").

**How to test** (needs your API key)
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Load the marketing campaigns sample and ask "Which channels are most efficient?".
3. The answer reads in plain English with a blue "What to do next" box; tables, numbers behind it
   and the code are under "Technical details".

## 2026-10-21: New Ask home screen; delete chat history

**What changed**
- **Ask** has a new home screen: "Hi, I'm AI_DS." with five cards (Upload data, Explore data,
  Visualize data, Predict trends, Get AI insights; each one starts that task), a "Try asking…" grid
  of six questions with **Refresh**, and a large question box with **Upload file**, the model in use,
  and a round send button.
- The sidebar has a **New chat** button at the top and a **Recent chats** list under the menu.
- **Delete chats:** hover a chat in Recent chats and click **×**, or use **Clear all**. Both ask
  before deleting.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Open **Ask**: the greeting, five cards and "Try asking…" grid appear. Click **Refresh** for other questions.
3. Click **Upload file** in the question box to add data; click a card such as **Explore data**.
4. Hover a chat under **Recent chats** and click **×**: it asks, then removes it. **Clear all** removes them all.
5. Click **New chat**: the conversation starts over (the old one stays in Recent chats).

## 2026-10-21: Ad-platform data (sqlshed Marketing Campaigns) works end to end

**What changed**
- Parquet files with exact decimals (money) and plain dates are now read as numbers and dates.
- For ad-platform data, the daily performance table (spend, clicks, impressions) is the main
  table of the combined data, so dates and trends are kept.
- Small lookup tables (e.g. 9 channels) are joined by their ID.
- A file with many rows per ID is never summarised onto another table that also has many rows per
  ID (that would double count); it stays separate and can still be analysed in Ask.
- `conversion_value` (and similar names) counts as revenue, so ROAS is calculated.

**How to test**
1. Download the five Parquet files from https://sqlshed.com/practice-datasets/marketing-campaigns/
2. Upload them (channels, campaigns, ad_groups, daily_performance, conversions) with **+** in Ask.
3. **Data model**: daily_performance is the main table, joined to ad_groups → campaigns → channels;
   conversions is listed as not linked.
4. **Command center**: Jan 2024 – Dec 2025, spend about $3.24M, ROAS about 0.78, CTR 0.40%.

## 2026-10-21: "+" button in Ask to add files

**What changed**
- **Ask** has a round **+** button to the left of the question box. Click it to add one or more
  data files at any time; they are linked to your other files automatically.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Open **Ask**, click **+**, choose a file. Click **+** again and add a second file.
3. Both appear in the sidebar, and a blue message confirms each upload.

## 2026-10-21: Uploading several related files (Olist fix)

**What changed**
- **Faster linking:** each column is read once when files are compared (3–4× faster with large
  files), so a third, fourth or fifth file uploads in seconds instead of stalling.
- **You can see what's happening:** a blue message says the file is uploading and linking, then
  confirms it and whether it was joined into "combined". The sidebar now scrolls as a whole, so
  every uploaded file stays visible.
- **The right main table:** the first file you upload (e.g. the leads) is the main table of the
  combined data, not simply the largest file.
- **Conversion found automatically:** when a lead appears in a joined deals / orders file, that is
  used as the yes/no result (e.g. Olist: "appears in closed deals").
- **No misleading columns:** columns that exist only for converted rows (e.g. a won deal's
  business segment or the seller's sales) are left out of segments, the model and the planner,
  with one alert explaining why.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Upload the Olist leads file, then the closed deals file, then `olist_order_items_dataset.csv`.
3. Each upload shows a blue message; all files appear in the sidebar.
4. The Command center shows ~8,000 leads, the conversion rate to closed deals, dates June 2017 to
   2018, and segments by `origin` (lead source). Data model shows leads → closed deals → items.

## 2026-10-21: Presentation tells the story of your data

**What changed**
- **Presentation** is now a storyline deck built from the findings, not a set of charts:
  1. title with the main takeaway;
  2. executive summary: three findings and three actions;
  3. where we stand (headline numbers);
  4. one slide per key finding (the strongest customer groups, contact fatigue, who to target,
     timing), each titled with the finding as a sentence, the evidence chart, and a "So what" box
     with the recommended action;
  5. the recommended contact plan and its expected gain over an even split;
  6. risks & caveats (data issues, leakage, correlation vs cause);
  7. next steps.
- Churn files are told as a churn story (who is at risk, retention offers); campaign files compare
  channels by return on ad spend. Everything is calculated from the data; no AI is needed.
- The date range and saved contact plan are used when set. **Download all slides (PDF)** saves the deck.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Load your bank file, open **Presentation**, and step through with ← →: every slide title should
   state a finding, with a "So what" box on the right.
3. Load the customer churn sample and check the deck talks about churn risk and retention.

## 2026-10-21: Meaningful news topics; clearer Ask layout

**What changed**
- **Industry updates topics** are now themes by meaning, not single headline words. Each industry
  has its own themes (digital advertising: Measurement & attribution, Retail & commerce media,
  CTV & streaming, Social platforms, Search, Agencies, Creative & brand) plus general ones
  (AI & automation, Privacy & data, Regulation & legal, Deals & funding, Earnings & budgets,
  Customer experience). Only themes found in at least two fetched articles are shown, with counts.
- **Ask:**
  - your question is a right-aligned blue bubble labelled "You"; answers are cards labelled "AI_DS";
  - the conversation uses more of the screen width;
  - number tiles show one figure (e.g. "ROAS 31.3") with a short caption, instead of whole sentences;
    lines without a figure move into the text;
  - "Looked up in…" and "How this was calculated" sit below the answer.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. **Industry updates:** fetch news; the buttons show themes like "AI & automation · 5".
3. **Ask** (needs your API key): ask "Which channels are most efficient?" on the marketing
   campaigns sample. Your question appears on the right in blue; the answer card has short
   number tiles.

## 2026-10-21: Industry update topics come from the news itself

**What changed**
- The topic buttons on **Industry updates** are no longer a fixed list (privacy, measurement, AI…).
  They are built from the articles fetched for your industry: the publishers' own categories and
  recurring phrases in the headlines (e.g. "fiber churn", "junk fees", "customer loyalty").
- Only topics found in at least two articles are shown, most common first, with the number of
  articles on each button. They change every time you fetch news or switch industry.

**How to test** (needs internet)
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Open **Industry updates** and click **Fetch latest news**.
3. The buttons under the industry line show topics from the fetched articles, each with a count;
   click one to see only those articles. Switch industry and fetch: the topics change.

## 2026-10-20: Contact fatigue for the chosen group

**What changed**
- The **Campaign planner** has a "How often to contact" chart for **the chosen group only**: its
  conversion rate at contact 1, 2, 3…, with all customers' rate at the same contact in brackets.
- The brief's "Frequency" line now follows the group's own curve (where to cap, or that the group
  keeps responding), and falls back to all customers only when the group is too small.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Load your bank file, open **Campaign planner** and pick different segments: the chart and the
   brief's "Frequency" line change with the group.

## 2026-10-20: Campaign planner without the duplicate fatigue chart

**What changed**
- Removed the "How often to contact" chart from the **Campaign planner**. It showed all customers,
  not the chosen group, so it was the same chart as the one on **Segments**. The brief still says
  how many contacts to cap at.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Load your bank file and open **Campaign planner**: the page ends with the brief; the contact
   fatigue chart is only on **Segments**.

## 2026-10-20: Choose the date range to analyse

**What changed**
- When a file has dates, the **Command center** shows a **Date range** picker at the top right:
  a from/to calendar for real dates, or a from/to month list for files with month names only (like
  the bank file). **All dates** resets it.
- The range applies to every page (cards, charts, segments, alerts, contact planner, campaign
  planner, presentation), and Ask is told to analyse the same period. Each file keeps its own range.
- The header shows how many rows fall in the range (e.g. "997 of 2,000 rows"), and the data badge
  says "filtered". Ranges with fewer than 30 rows are refused with a message to widen them.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Load the customer churn sample. On the Command center set "Date range" from 01/01/2023:
   the customer count drops to 997 of 2,000 and the trend chart starts in 2023.
3. Load your bank file: its picker shows months (May … Nov). Pick Jun to Aug and check the numbers change.
4. Open Segments or the Contact planner: they use the same range. Click "All dates" to reset.

## 2026-10-20: Download the whole presentation

**What changed**
- On **Presentation**, the button is now **Download all slides (PDF)**. It puts every slide on its
  own landscape page (with a small footer: file, period, page number) instead of only the slide on
  screen. The PDF always uses light, print-friendly colors, even in dark mode.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Load a sample, open **Presentation**, click **Download all slides (PDF)**.
3. In the print window choose **Save as PDF** (Mac: "PDF" → "Save as PDF") and open the file:
   one page per slide.

## 2026-10-20: Faster "Fetch latest news", dates on every article

**What changed**
- **Fetch latest news** now takes at most about 20 seconds: all sources are fetched at the same time,
  each request gives up after 8 seconds, and any source that hasn't answered by then is reported as
  "too slow, skipped". The ANA feed is no longer used for news (it asks for 15 seconds between
  requests); ANA stays in the reference library behind Ask.
- Each article card shows its date on the picture, e.g. "Oct 18, 2026 · 2 days ago", and the page
  shows when news was last fetched. Newest articles come first.

**How to test** (needs internet)
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Open **Industry updates** and click **Fetch latest news**: the button says "Fetching… (up to 20 s)"
   and finishes within about 20 seconds.
3. Each card shows a date badge; the line above the cards says "Last fetched today".

## 2026-10-20: Industry updates follow your data, with pictures

**What changed**
- The app now guesses your **industry from the data** (column names, values and file name), for
  example banking, telecom, retail, digital advertising, healthcare, insurance, travel, software,
  education or food. It shows what it based the guess on.
- If it can't tell, the page asks **"Which industry is this data from?"**: pick one, or type any
  industry (e.g. "luxury fashion"). You can change it at any time.
- News comes from **trade publications for that industry** (for example Banking Dive and The
  Financial Brand for banking), plus a Google News search for any industry you type. Only that
  industry's news is shown.
- Each article is shown as a **card with its picture** (from the feed, or the article's own preview
  image), source, date, headline and summary. Articles without a picture get a simple placeholder.
- Sites that don't allow automated reading are skipped automatically.

**How to test** (needs internet)
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Load the churn sample and open **Industry updates**: it should say "Industry: Telecom &
   subscriptions — detected from your data".
3. Click **Fetch latest news**. Paste the message that pops up back to Claude (it lists each source).
4. Load only the customer survey sample: the page should ask which industry it is. Type
   "luxury fashion" and fetch again.

## 2026-10-20: Knowledge library hidden from the screen

**What changed**
- The **Knowledge library** page and the sidebar's "Reference library … Update sources" line are
  gone. The library itself still works in the background: answers still look up IAB, ANA and
  OpenStax and show "Sources consulted". To refresh it by hand: `uv run python -m app.knowledge sync`.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. The menu has no Knowledge library and the sidebar has no "Reference library" line.
3. With your API key, ask a marketing question in Ask (e.g. "What is CTR?"): "Sources consulted"
   still appears under the answer.

## 2026-10-20: AI briefing removed

**What changed**
- Removed the **AI briefing** page: it repeated what the Command center, Alerts and Ask already
  show. The Command center's "Brief me" button is now **Ask about this data**. Briefings you saved
  earlier can still be opened from *History*.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. The menu's Intelligence group starts with **Industry updates**; there is no AI briefing.
3. On the Command center, click **Ask about this data**: it opens Ask.

## 2026-10-20: Complementary blue and orange color scheme

**What changed**
- The app now uses two complementary colors: **blue** for buttons, links, charts and highlights,
  and **orange** only for things that need attention (alerts, averages, caveats, falling numbers).
  The many card colors are gone. Light and dark mode both use the same pair (◐ switches).
- Charts in Ask start with the same blue and orange.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Open the Command center: blue cards, an orange-edged Alerts card, orange "HIGH/MEDIUM" tags.
3. Click ◐ (top right) and check light mode uses the same blue and orange.

## 2026-10-20: Related files are joined into one combined dataset

**What changed**
- When files share an ID (such as customer_id), the app now joins them into one **combined** table
  around the main file (the one with the yes/no result):
  - files with one row per customer add their columns;
  - files with many rows per customer (tickets, transactions) are summarised per customer: count,
    totals, averages, most common value, latest date;
  - an `in_<file>` column says whether each customer appears in that file.
- The combined table is the default for every page (Command center, Segments, Contact planner,
  Alerts, AI briefing, Presentation), and the AI in Ask is told how the files connect and uses it.
- The Connections page is now **Data model**: it shows the main table, each joined file, the key,
  how many rows matched, and the columns added. Files with no shared ID are listed separately.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Open **Data model**, click "Add sample: customer churn", then "Add sample: customer survey".
3. You should see "telco_churn (main table)" with "customer_survey · one row each · 1,500 matched (75%)".
4. Click **Open Command center**: the strongest segments now include survey columns
   (acquisition_channel, satisfaction) next to churn-file columns (contract, tenure).
5. With your API key, open Ask and ask "Which acquisition channels bring customers who churn?";
   the answer should use the combined table.

## 2026-10-20: Several datasets and the Connections page

**What changed**
- Load more than one file: a picker at the top right chooses which file the pages show.
- New **Connections** page (under Overview): finds shared customer IDs, shared categories and
  overlapping dates between your files, and shows findings that only appear when they are combined
  (for example churn by acquisition channel or by satisfaction score). Each finding has an
  **Explore in Ask** button.
- New sample: *customer survey (pairs with churn)*, which shares customer IDs with the churn sample.
- The AI in Ask is told to join files on shared columns when a question spans them.
- Fixed: a campaign file without a revenue column made the pages fail.

**How to test**
1. Pull the update, restart the app, reload with Cmd+Shift+R.
2. Open **Connections** and click "Add sample: customer churn", then "Add sample: customer survey".
3. You should see "Shared ID: telco_churn.customer_id matches customer_survey.customer_id" and three
   charts under "What the files show together".
4. Use the picker at the top right to switch to customer_survey; the Command center changes to that file.

## 2026-10-20: One menu for everyone

**What changed**
- Removed the Manager / Analyst switch at the top of the menu: both showed the same pages. The app
  always opens on the Command center. (The AI briefing still lets you choose who it's written for.)

**How to test**
1. Pull the update, restart the app, reload the page (Cmd+Shift+R).
2. The menu starts directly with "Overview"; there are no Manager / Analyst buttons.

## 2026-10-20: "Ask" answers as insight cards (Amplitude-style)

**What changed**
- Modelled on Amplitude's AI assistant (amplitude.com/docs, "Global Agent" response structure:
  concise answer, supporting evidence, follow-up suggestions). Each AI answer in **Ask** is now a card:
  1. **Answer** in 2–5 sentences at the top;
  2. **Key number tiles** with ▲/▼ comparisons;
  3. **Evidence**: the charts and tables;
  4. what it means, and **Caveats** in a highlighted box;
  5. **Ask next**: 2–3 clickable follow-up questions.
- "How this was calculated" (the code steps) and "Sources consulted" are folded away below the card.
- Older answers, and offline-mode answers, still display as before.

**How to test** (needs your API key in `.env`)
1. Pull the update, restart the app, reload the page (Cmd+Shift+R).
2. Load your bank file, open **Ask**, and ask "Which customer groups convert best?".
3. The answer should appear as a card with number tiles at the top and "Ask next" buttons below.
   Click one: it asks that question for you.

## 2026-10-18: Step-by-step setup guide for teammates

**What changed**
- New [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md): install, API key, first start, a short tour,
  updating and a troubleshooting table, for people who don't code. Linked from the README.

**How to test**
1. Give the guide to a teammate and ask them to follow it on a fresh computer.
2. Note any step where they got stuck and tell Claude.

## 2026-10-18: Pages always load their latest look

**What changed**
- After an update, browsers sometimes kept an old copy of the app's style file, so the new pages
  looked unstyled. The app now tells the browser when its files have changed.

**How to test**
1. Pull the update and restart the app (`uv run python -m app`).
2. Reload the page once. The menu should show grouped links with icons, and the pages should have
   dark cards and charts.

## 2026-10-18: Marketing workspace (phases B–G)

**What changed**
- The app is now a workspace with a menu of pages: Command center, Segments, Contact planner,
  Campaign planner, Alerts, AI briefing, Industry updates, Knowledge library, Ask (the chat) and
  Presentation. A Manager / Analyst switch changes the starting page and the menu order.
- All numbers are calculated from your data without AI, with 95% ranges. The AI briefing only
  explains them, cites each one, and a built-in check warns about any number it can't match.
  Without an API key the briefing is filled in from a template.
- Contact planner: split a pool of calls between customer groups (by past results, evenly, or a
  blend), cap contacts per customer, hold some back for tests, save the draft or export a CSV.
- Industry updates: headlines from IAB, ANA and Marketing Dive (skipped automatically if a site
  doesn't allow automated reading).
- History: past chats, briefings and saved plans appear in the menu and are kept on your computer.
- Dark theme by default (◐ button switches to light).

**How to test**
1. Pull the update, run `uv sync`, then `uv run python -m app`.
2. Click "Try sample: customer churn". The Command center fills with cards, a trend chart and
   "What needs attention".
3. Open **Segments**: change "Split by" and check the bars and table change.
4. Load your bank file (bank.csv). Open **Contact planner**: move the sliders; the expected
   conversions and the coloured bar should update. Click **Save draft**; it appears under History.
5. Open **AI briefing** and click **Generate briefing**. You should see the six sections and a
   green line "Every number matches the computed facts" (or a yellow box listing what to check).
6. Open **Industry updates** and click **Fetch latest** (needs internet; ANA is slow). Paste the
   message that appears back to Claude.
7. Open **Presentation** and use the arrow keys to move between slides.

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
