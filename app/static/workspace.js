/* Marketing workspace: manager pages built from the facts layer (docs/WORKSPACE_DESIGN.md).
   The chat in app.js is the "Ask" page; everything else is rendered here. No dependencies. */
(() => {
  "use strict";
  const A = window.DSApp;
  const { el, api, state } = A;
  const $ = (s) => document.querySelector(s);
  const page = $("#page");
  const nf = new Intl.NumberFormat();

  const PAGES = [
    { group: "Overview", items: [["command", "Command center", "▣"], ["segments", "Segments", "◫"]] },
    { group: "Intelligence", items: [["updates", "Industry updates", "☰"], ["ask", "Ask", "💬"], ["present", "Presentation", "▭"]] },
    { group: "Analyst", items: [["analyst", "Analyst settings", "⚙"], ["arch", "Architecture", "⌗"]] },
  ];
  const TITLES = Object.fromEntries(PAGES.flatMap((g) => g.items.map(([id, t]) => [id, [g.group, t]])));
  const ws = { facts: null, factsFor: null, plan: null, planParams: null, history: [] };

  /* ---------- formatting ---------- */
  const pct = (x, d = 1) => (x == null ? "–" : (x * 100).toFixed(d) + "%");
  function fmt(v, f) {
    if (v == null) return "–";
    if (f === "pct") return pct(v);
    if (f === "money") {   // compact above a million so headline cards never overflow
      const a = Math.abs(v), sign = v < 0 ? "-" : "";
      if (a >= 1e9) return `${sign}$${(a / 1e9).toFixed(2)}B`;
      if (a >= 1e6) return `${sign}$${(a / 1e6).toFixed(2)}M`;
      return a >= 1000 ? sign + "$" + nf.format(Math.round(a)) : sign + "$" + a.toFixed(2);
    }
    if (f === "x") return v.toFixed(2) + "×";
    if (f === "num1") return v.toFixed(1);
    if (f === "int") return nf.format(Math.round(v));
    return typeof v === "number" ? nf.format(v) : String(v);
  }
  const ci = (c) => (c ? `95% range ${R(c[0])}–${R(c[1])}` : "");
  // the main result as text: a rate (pct) for yes/no data, the main number's own format otherwise
  const R = (v, d) => (ws.facts && ws.facts.meta.metric ? fmt(v, ws.facts.meta.metric.format) : pct(v, d));
  const word = () => (ws.facts && ws.facts.meta.outcome_word) || "conversion";
  // ⓘ explanations: our own pop-up (instant on hover, click/tap or keyboard focus); the browser's title tooltip
  // is slow in Safari and never shows on touch screens
  const info = (text) => el("button", { type: "button", class: "ws-i", "data-tip": text, "aria-label": `Explain: ${text}` }, "ⓘ");
  const tipBox = el("div", { class: "ws-tip", role: "tooltip", hidden: true });
  document.body.append(tipBox);
  let tipFor = null, tipPinned = false;
  function showTip(t, pin = false) {
    tipFor = t; tipPinned = pin;
    tipBox.textContent = t.dataset.tip; tipBox.hidden = false;
    const r = t.getBoundingClientRect(), w = Math.min(340, window.innerWidth - 24);
    tipBox.style.maxWidth = w + "px";
    const left = Math.max(12, Math.min(r.left + r.width / 2 - w / 2, window.innerWidth - w - 12));
    tipBox.style.left = left + "px";
    const below = r.bottom + 8, h = tipBox.offsetHeight;
    tipBox.style.top = (below + h > window.innerHeight - 8 ? r.top - h - 8 : below) + "px";
  }
  const hideTip = () => { tipBox.hidden = true; tipFor = null; tipPinned = false; };
  document.addEventListener("mouseover", (e) => { const t = e.target.closest && e.target.closest("[data-tip]"); if (t && !tipPinned) showTip(t); });
  document.addEventListener("mouseout", (e) => { const t = e.target.closest && e.target.closest("[data-tip]"); if (t && t === tipFor && !tipPinned) hideTip(); });
  document.addEventListener("focusin", (e) => { const t = e.target.closest && e.target.closest("[data-tip]"); if (t) showTip(t); });
  document.addEventListener("focusout", (e) => { if (e.target === tipFor && !tipPinned) hideTip(); });
  document.addEventListener("click", (e) => {
    const t = e.target.closest && e.target.closest("[data-tip]");
    if (t) { e.preventDefault(); if (tipFor === t && tipPinned) hideTip(); else showTip(t, true); }
    else if (tipPinned) hideTip();
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") hideTip(); });
  window.addEventListener("scroll", () => { if (!tipBox.hidden) hideTip(); }, true);

  /* ---------- small building blocks ---------- */
  const head = (eyebrow, title, desc, ...actions) => el("header", { class: "ws-head" },
    el("div", {}, el("p", { class: "ws-eyebrow" }, eyebrow), el("h2", {}, title), desc ? el("p", { class: "ws-desc" }, desc) : null),
    actions.length ? el("div", { class: "ws-actions" }, actions) : null);
  const btn = (label, onclick, cls = "btn btn-quiet") => el("button", { type: "button", class: cls, onclick }, label);
  const card = (label, value, sub, tone = "", src = "") => el("div", { class: `kpi ${tone}` },
    el("p", { class: "kpi-label" }, label, src ? info(src) : null), el("p", { class: "kpi-value" }, value), sub ? el("p", { class: "kpi-sub" }, sub) : null);
  const panel = (title, sub, ...kids) => el("section", { class: "panel" },
    el("div", { class: "panel-head" }, el("h3", {}, title), sub ? el("p", {}, sub) : null), ...kids);
  const sevTag = (s) => el("span", { class: `sev sev-${s}` }, s);

  function download(name, text, type = "text/plain") {
    const a = el("a", { href: URL.createObjectURL(new Blob([text], { type })), download: name });
    document.body.append(a); a.click(); a.remove();
  }
  const cell = (v) => { let t = String(v ?? ""); if (/^[=+\-@]/.test(t) && !/^-?\d/.test(t)) t = "'" + t;   // no spreadsheet formulas
    return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t; };
  const csv = (rows) => rows.map((r) => r.map(cell).join(",")).join("\n");

  /* ---------- SVG charts (inline, theme-aware through currentColor and CSS classes) ---------- */
  function rateBars(rows, overall, show = R) {
    const W = 640, rowH = 26, pad = 150, H = rows.length * rowH + 24;
    const max = Math.max(...rows.map((r) => (r.ci ? r.ci[1] : r.rate)), overall || 0) * 1.1 || 1;
    const x = (v) => pad + (v / max) * (W - pad - 60);
    const parts = rows.map((r, i) => {
      const y = i * rowH + 6;
      const lo = r.ci ? x(r.ci[0]) : x(r.rate), hi = r.ci ? x(r.ci[1]) : x(r.rate);
      return `<g class="${r.small ? "small" : ""}"><text x="${pad - 8}" y="${y + 14}" text-anchor="end" class="lbl">${esc(r.value)}</text>
        <rect x="${pad}" y="${y + 3}" width="${Math.max(1, x(r.rate) - pad)}" height="14" rx="3" class="bar"/>
        <line x1="${lo}" x2="${hi}" y1="${y + 10}" y2="${y + 10}" class="whisker"/>
        <text x="${hi + 6}" y="${y + 14}" class="val">${show(r.rate)}</text></g>`;
    }).join("");
    const avg = overall != null ? `<line x1="${x(overall)}" x2="${x(overall)}" y1="0" y2="${H - 18}" class="avg"/><text x="${x(overall)}" y="${H - 4}" text-anchor="middle" class="val">average ${show(overall)}</text>` : "";
    return el("div", { class: "chart", html: `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Rate by segment with 95% ranges">${parts}${avg}</svg>` });
  }

  function trendChart(points, key = "rate") {
    if (!points || points.length < 2) return el("p", { class: "muted" }, "Not enough periods for a trend.");
    const W = 640, H = 200, L = 44, B = 28, n = points.length;
    const vals = points.map((p) => p[key] ?? 0), counts = points.map((p) => p.n ?? p.spend ?? 0);
    const vmax = Math.max(...vals) * 1.15 || 1, cmax = Math.max(...counts) || 1;
    const x = (i) => L + (i + 0.5) * ((W - L - 10) / n), bw = Math.max(3, (W - L - 10) / n * 0.6);
    const y = (v) => H - B - (v / vmax) * (H - B - 10);
    const bars = counts.map((c, i) => `<rect x="${x(i) - bw / 2}" y="${H - B - (c / cmax) * (H - B - 10) * 0.5}" width="${bw}" height="${(c / cmax) * (H - B - 10) * 0.5}" class="vol"/>`).join("");
    const line = vals.map((v, i) => `${i ? "L" : "M"}${x(i)},${y(v)}`).join(" ");
    const dots = vals.map((v, i) => `<circle cx="${x(i)}" cy="${y(v)}" r="3" class="dot"><title>${esc(points[i].period)}: ${key === "rate" ? R(v) : v.toFixed(2)}</title></circle>`).join("");
    const step = Math.ceil(n / 8);
    const labels = points.map((p, i) => (i % step ? "" : `<text x="${x(i)}" y="${H - 8}" text-anchor="middle" class="lbl">${esc(p.period)}</text>`)).join("");
    const ytop = key === "rate" ? R(vmax / 1.15, 0) : (vmax / 1.15).toFixed(1);
    return el("div", { class: "chart", html: `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Trend over time">${bars}<path d="${line}" class="line"/>${dots}${labels}<text x="4" y="${y(vmax / 1.15) + 4}" class="lbl">${ytop}</text></svg>` });
  }

  function fatigueChart(curve) {
    return rateBars(curve.map((p) => ({ value: `contact ${p.k}${p.k === 10 ? "+" : ""}`, rate: p.rate, ci: p.ci, small: p.n < 200 })), null);
  }

  const PALETTE = ["#2563eb", "#ea7a1a", "#5b8cff", "#f4a259", "#1e40af", "#c2560f"];   // blue/orange complementary tints
  function stacked(rows, total, reserve) {
    const bar = el("div", { class: "stack" });
    const legend = el("div", { class: "legend" });
    const top = rows.filter((r) => r.contacts > 0).slice(0, 6);
    const rest = rows.filter((r) => r.contacts > 0).slice(6).reduce((a, r) => a + r.contacts, 0);
    top.forEach((r, i) => {
      bar.append(el("span", { style: `flex:${r.contacts};background:${PALETTE[i]}`, title: `${r.value}: ${nf.format(r.contacts)}` }));
      legend.append(el("span", {}, el("i", { style: `background:${PALETTE[i]}` }), `${r.value} `, el("b", {}, nf.format(r.contacts))));
    });
    if (rest) { bar.append(el("span", { class: "rest", style: `flex:${rest}` })); legend.append(el("span", {}, el("i", { class: "rest" }), `others `, el("b", {}, nf.format(rest)))); }
    if (reserve) { bar.append(el("span", { class: "reserve", style: `flex:${reserve}` })); legend.append(el("span", {}, el("i", { class: "reserve" }), "held for tests ", el("b", {}, nf.format(reserve)))); }
    return el("div", {}, bar, legend);
  }

  function esc(s) { return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

  /* ---------- data ---------- */
  function activeDataset() {
    return state.datasets.find((d) => d.name === ws.active) || state.datasets.find((d) => d.combined)
      || state.datasets[state.datasets.length - 1];
  }

  async function getFacts(force = false) {
    if (!state.datasets.length) { ws.facts = null; return null; }
    const name = activeDataset().name;
    if (!force && ws.facts && ws.factsFor === name) return ws.facts;
    ws.facts = await api(`/api/sessions/${state.sid}/facts?dataset=${encodeURIComponent(name)}`);
    ws.factsFor = name;
    return ws.facts;
  }

  function emptyState() {
    return el("div", { class: "ws-empty" },
      el("h2", {}, "Load data to build your workspace"),
      el("p", {}, "Upload any marketing file: customers with a yes/no result, sales or orders with an amount, or campaigns with spend. Backstory finds the main number and every page fills in automatically."),
      el("div", { class: "empty-actions" }, btn("Choose a file", A.chooseFile, "btn btn-primary"),
        (state.samples || []).map((s) => btn(`Try sample: ${s.label}`, () => A.loadSample(s.name)))));
  }

  /* ---------- pages ---------- */
  // What each headline metric means and why an experienced analyst watches it (shown in the ⓘ tooltip)
  const GLOSSARY = [
    [/conversion rate|churn rate/i, "Share of customers who did the thing (bought, signed up, left). Pool it as total yes ÷ total customers; never average group rates. Compare groups only when their 95% ranges don't overlap."],
    [/return on ad spend|roas/i, "Revenue ÷ ad spend. Above 1× pays back the media; check margin before calling it profitable, and watch for last-click credit inflating search and retargeting."],
    [/cost per acquisition|cpa/i, "Spend ÷ conversions. Lower is better only if those conversions are worth as much; cheap conversions that don't buy again aren't cheap."],
    [/click-through|ctr/i, "Clicks ÷ impressions: how well the ad earns attention. High CTR with low conversion points at the landing page or offer, not the ad."],
    [/viewab/i, "Share of impressions that had a real chance to be seen (MRC standard: 50% of pixels for 1 second on display, 2 seconds on video). Unviewable impressions inflate reach and deflate CTR."],
    [/^spend$/i, "Total media cost in the period. Read every result per dollar, not in totals: big spenders naturally get big totals."],
    [/^conversions$|churned customers/i, "The count behind the rate. Small counts make rates jumpy; below ~20 per group, treat differences as unproven."],
    [/^customers|^records/i, "Rows analysed after cleaning and the chosen date range. Check it matches what you expect before trusting anything else."],
    [/^average /i, "The total of every record (after cleaning and your date range) divided by the number of records, so Average × Records = Total. The 95% range shows how precise the average is: a similar set of records would very likely average inside it (average ± 1.96 × standard deviation ÷ √records). Money data is skewed: a few big records pull the average up, so compare it with the median."],
    [/^median /i, "Sort all records from lowest to highest and take the middle one: half are below, half above (with an even count, the average of the two middle values). It is what a typical record looks like. When it sits well below the average, a few large records drive the total: look at them separately."],
    [/^total /i, "Sum over the period. Useful for scale; for decisions, use per-record or per-dollar figures."],
  ];
  const explain = (label) => (GLOSSARY.find(([rx]) => rx.test(label)) || [null, ""])[1];

  function kpiCards(f) {
    const tones = ["t-teal", "t-blue", "t-green", "t-amber", "t-pink", "t-violet"];
    const cards = f.kpis.map((k, i) => card(k.label, fmt(k.value, k.format),
      k.ci ? ci(k.ci) : k.detail || (k.id === "customers" ? f.meta.period.label : ""), tones[i % tones.length],
      [explain(k.label), k.source ? `How it is calculated here: ${k.source}.` : ""].filter(Boolean).join(" ")));
    const high = f.alerts.filter((a) => a.severity === "high").length;
    cards.push(card("Alerts", String(f.alerts.length), high ? `${high} high` : "none high", "t-red"));
    return el("div", { class: "kpis" }, cards);
  }

  /* date range: applies to every page, the planner, the presentation and Ask */
  function rangePicker(f) {
    const b = f.meta.date_bounds;
    if (!b) return null;
    const cur = f.meta.date_range || {};
    const apply = async (start, end) => {
      try {
        await api(`/api/sessions/${state.sid}/range`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ dataset: ws.factsFor, start, end }) });
        ws.facts = null; ws.plan = ws.planParams = null; render();
      } catch (e) { A.showNotice(e.message); }
    };
    let from, to;
    if (b.kind === "month") {
      const opt = (sel) => b.options.map((m) => el("option", { value: m, selected: m === sel }, m.charAt(0).toUpperCase() + m.slice(1)));
      from = el("select", { "aria-label": "From month" }, opt(cur.from || b.min));
      to = el("select", { "aria-label": "To month" }, opt(cur.to || b.max));
    } else {
      from = el("input", { type: "date", min: b.min, max: b.max, value: cur.from || b.min, "aria-label": "From date" });
      to = el("input", { type: "date", min: b.min, max: b.max, value: cur.to || b.max, "aria-label": "To date" });
    }
    const onChange = () => apply(from.value === b.min ? null : from.value, to.value === b.max ? null : to.value);
    from.addEventListener("change", onChange);
    to.addEventListener("change", onChange);
    return el("div", { class: "range", title: `Analyse only this period (${b.column})` },
      el("span", { class: "range-label" }, "Date range"), from, el("span", {}, "to"), to,
      f.meta.date_range ? btn("All dates", () => apply(null, null), "link") : null);
  }

  function overall(f) { const k = f.kpis.find((k) => k.id === "conversion_rate"); return k ? k.value : null; }

  // The one split a marketer cares about most: who/where/what (place, channel, demographic, product),
  // ranked by how much the result differs between its groups. Codes, IDs and joined summaries rank last.
  const INTEREST = /state|region|city|country|location|geo|channel|origin|source|medium|campaign|segment|gender|age|income|education|job|marital|tier|plan|category|product|payment|device|type/i;
  const NOISE = /zip|postal|prefix|code|_id$|^id$|_total_|_avg_|_count$|_share_|_last_/i;
  function keyDriver(f) {
    const camp = f.meta.kind === "campaign_performance";
    const val = (r) => (camp ? r.roas : r.rate);
    let best = null;
    for (const [col, rows] of Object.entries(f.segments || {})) {
      const ok = rows.filter((r) => !r.small && val(r) != null);
      if (ok.length < 2) continue;
      const vs = ok.map(val), avg = vs.reduce((a, b) => a + b, 0) / vs.length || 1;
      const spread = (Math.max(...vs) - Math.min(...vs)) / avg;
      const score = spread * (INTEREST.test(col) ? 2 : 1) * (NOISE.test(col) ? 0.2 : 1);
      if (!best || score > best.score) best = { col, rows: [...ok].sort((a, b) => val(b) - val(a)).slice(0, 10), score };
    }
    if (!best) return null;
    const rows = best.rows.map((r) => ({ ...r, rate: val(r), ci: camp ? null : r.ci }));
    const top = rows[0], low = rows[rows.length - 1], avg = camp ? null : overall(f);
    const show = camp ? (v) => (v == null ? "–" : v.toFixed(2) + "×") : R;
    const name = best.col.replace(/_/g, " ");
    const ratio = low.rate > 0 ? ` (${(top.rate / low.rate).toFixed(1)} times as much)` : "";
    const title = camp ? `Return on ad spend by ${name}` : f.meta.metric ? `Average ${word()} by ${name}` : `${cap(word())} rate by ${name}`;
    const bad = !camp && /churn|cancel|default|lapse|attrit|complain|return/i.test(word());   // a higher rate is worse
    const verb = camp ? "returns" : f.meta.metric ? `averages` : `has a ${word()} rate of`;
    const advice = camp ? "Shift budget toward the top groups." : bad ? `Put retention effort on ${top.value} first; learn from ${low.value}.`
      : `Focus effort on groups like ${top.value}; rethink the approach for ${low.value}.`;
    const flat = low.rate > 0 && top.rate / low.rate < 1.1;   // under 10% apart: nothing to act on
    const note = flat ? `${cap(camp ? "return on ad spend" : word())} is about the same in every ${name} group (${show(low.rate)} to ${show(top.rate)}); no group stands out, so ${name} is not a lever here.`
      : `${top.value} ${verb} ${show(top.rate)}, against ${show(low.rate)} for ${low.value}${ratio}. ${advice}`;
    return panel(title, `The split where results differ most · ${camp ? "bar = return per $1 spent" : f.meta.metric ? "bar = group average, whisker = 95% range, line = overall average" : "bar = rate, whisker = 95% range, line = average"}`,
      el("div", { class: "driver" }, rateBars(rows, avg, show), el("p", { class: "muted" }, note)));
  }

  // What an experienced analyst would say first about this data: the biggest lever sized, how far to trust it,
  // and the first check to run. Built from the facts only (no AI), so every number is traceable.
  function seniorRead(f) {
    const camp = f.meta.kind === "campaign_performance", met = !!f.meta.metric;
    const val = (r) => (camp ? r.roas : r.rate);
    const show = camp ? (v) => (v == null ? "–" : v.toFixed(2) + "×") : R;
    const rows = Object.entries(f.segments || {}).flatMap(([col, rs]) => rs.filter((r) => !r.small && val(r) != null).map((r) => ({ ...r, col })));
    const items = [];
    const ov = camp ? (f.kpis.find((k) => /roas/i.test(k.id + k.label)) || {}).value : overall(f);
    if (rows.length >= 2 && ov) {
      const lo = rows.reduce((a, b) => (val(b) < val(a) ? b : a)), hi = rows.reduce((a, b) => (val(b) > val(a) ? b : a));
      const bad = !camp && !met && /churn|cancel|default|lapse|attrit/i.test(word());
      const weak = bad ? hi : lo, strong = bad ? lo : hi;
      if (!camp && !met) {
        const gain = Math.abs(ov - val(weak)) * weak.n;
        items.push(`Biggest lever: ${weak.col} = ${weak.value} (${nf.format(weak.n)} ${bad ? "customers" : "contacted"}) ${bad ? "churns" : "converts"} at ${R(val(weak))} vs ${R(ov)} overall. Bringing just this group to average would mean about ${nf.format(Math.round(gain))} ${bad ? "fewer churned customers" : "more conversions"}.`);
      } else if (met) {
        const gain = (ov - val(weak)) * weak.n;
        items.push(`Biggest lever: ${weak.col} = ${weak.value} averages ${R(val(weak))} vs ${R(ov)} overall across ${nf.format(weak.n)} records; at average it would add about ${fmt(gain, f.meta.metric.format)}. ${strong.col} = ${strong.value} leads at ${R(val(strong))}: find out what it does differently.`);
      } else {
        items.push(`Biggest lever: ${strong.col} = ${strong.value} returns ${show(val(strong))} per $1 vs ${show(val(weak))} for ${weak.col} = ${weak.value}. Test shifting a slice of budget from the second to the first before moving it all; returns usually fall as spend rises.`);
      }
      const separated = strong.ci && weak.ci && (bad ? weak.ci[0] > strong.ci[1] : strong.ci[0] > weak.ci[1]);
      if (!camp) items.push(separated ? `Trust: the gap between ${strong.col} = ${strong.value} and ${weak.col} = ${weak.value} is larger than the noise (their 95% ranges don't overlap), so it is worth acting on.`
        : `Trust: the 95% ranges of ${strong.col} = ${strong.value} and ${weak.col} = ${weak.value} overlap, so treat the gap as a lead to test, not a proven difference.`);
    }
    const small = Object.values(f.segments || {}).flat().filter((r) => r.small).length;
    if (small) items.push(`${small} group${small > 1 ? "s are" : " is"} too small to rank (faded in Segments). A newer analyst's classic trap is to celebrate a tiny group with a great rate; wait for more data.`);
    const leak = f.alerts.find((a) => /leak|only known after/i.test(a.title + (a.id || "")));
    const clean = f.alerts.find((a) => a.id === "data:cleaning");
    if (leak) items.push(`Check first: ${leak.title.replace(/`/g, "")}. Columns filled in after the outcome make any model look brilliant and useless; they are kept out of predictions.`);
    else if (clean) items.push(`Check first: ${clean.title}. Filled cells are reasonable guesses, not facts; re-run key results without them if a decision hinges on that column.`);
    if (f.trend && f.trend.points.length >= 6) {
      const pts = f.trend.points.filter((p) => p.rate != null), vals = pts.map((p) => p.rate);
      const mean = vals.reduce((a, b) => a + b, 0) / vals.length, spread = Math.max(...vals) - Math.min(...vals);
      items.push(spread / (Math.abs(mean) || 1) < 0.05 ? `Time: the trend is essentially flat (within ±${(50 * spread / (Math.abs(mean) || 1)).toFixed(1)}% of average). Dates may be random or the business is steady; don't read stories into small wiggles.`
        : `Time: results move from ${show(Math.min(...vals))} to ${show(Math.max(...vals))} across periods. Before comparing groups, check they cover the same months; otherwise season looks like performance.`);
    }
    if (!items.length) return null;
    return panel("The senior analyst's read", "",
      el("ul", { class: "senior-list" }, items.map((t) => el("li", {}, t))),
      btn("Coach me through this in Ask", () => ask("Walk me through this data like a senior marketing analyst coaching a new one: what to check first, the biggest lever with its size, what not to conclude yet, and how to present it to a manager.")));
  }

  function pageCommand(f) {
    const segs = Object.entries(f.segments);
    const ranked = segs.flatMap(([col, rows]) => rows.filter((r) => !r.small && r.lift != null).map((r) => ({ ...r, col })));
    ranked.sort((a, b) => b.lift - a.lift);
    const best = ranked.slice(0, 3), worst = ranked.slice(-3).reverse();
    const segTable = (rows) => el("div", { class: "tbl-wrap" }, el("table", { class: "tbl ws-tbl" }, el("thead", {}, el("tr", {}, ["Segment", f.meta.metric ? "Records" : "Customers", f.meta.metric ? "Average" : "Rate", "Lift"].map((h) => el("th", {}, h)))),
      el("tbody", {}, rows.map((r) => el("tr", {}, el("td", {}, `${r.col} = ${r.value}`), el("td", { class: "num" }, nf.format(r.n)),
        el("td", { class: "num" }, R(r.rate)), el("td", { class: "num" }, r.lift.toFixed(2) + "×"))))));
    const attention = f.alerts.length ? el("ul", { class: "attn" }, f.alerts.slice(0, 6).map((a) => el("li", {}, sevTag(a.severity), " ", a.title.replace(/`/g, ""),
      a.details ? el("details", { class: "attn-more" }, el("summary", {}, "What was changed"), el("ul", {}, a.details.map((t) => el("li", { class: "muted" }, t)))) : null)))
      : el("p", { class: "muted" }, "Nothing unusual: no group is far above or below average, and no recent drop.");
    const tr = f.trend ? trendChart(f.trend.points, f.meta.kind === "campaign_performance" ? "roas" : "rate") : el("p", { class: "muted" }, "No date column, so no trend.");
    return [
      head("Overview", "Command center", `${f.meta.dataset} · ${f.meta.period.label}${f.meta.date_range ? ` · ${nf.format(f.meta.rows)} of ${nf.format(f.meta.rows_total)} rows in the chosen range` : ""}. Every figure is computed from your data; hover or tap ⓘ for what it means and how it is calculated.`,
        rangePicker(f), btn("Ask about this data", () => go("ask"), "btn btn-primary")),
      kpiCards(f),
      seniorRead(f),
      el("div", { class: f.trend ? "grid2" : "" },
        f.trend ? panel(f.meta.kind === "campaign_performance" ? "Return on ad spend over time" : f.meta.metric ? `Average ${word()} over time` : `${cap(word())} rate over time`, f.meta.metric ? "Line: average · bars: number of records" : "Line: rate · bars: volume", tr) : null,
        panel("What needs attention", "", attention)),
      keyDriver(f),
      ranked.length ? el("div", { class: "grid2" }, panel("Strongest segments", "Highest lift, large enough to trust", segTable(best)),
        panel("Weakest segments", "Lowest lift", segTable(worst))) : null,
    ];
  }

  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

  // Customer value: which channel and which kind of customer bring the most purchase value.
  function valueSection(f) {
    const v = f.value;
    if (!v) return [];
    const money = (x) => fmt(x, "money");
    const nice = (c) => c.replace(/_/g, " ");
    const dims = v.order;
    ws.valCol = dims.includes(ws.valCol) ? ws.valCol : (v.channel || dims[0]);
    const rows = v.dims[ws.valCol];
    const pick = el("select", { "aria-label": "Value by", onchange: (e) => { ws.valCol = e.target.value; render(); } },
      dims.map((c) => el("option", { value: c, selected: c === ws.valCol }, nice(c) + (c === v.channel ? " (channel)" : c === v.demo ? " (customer trait)" : ""))));
    const vsAvg = (x) => (v.per_customer ? (x / v.per_customer).toFixed(1) + "×" : "–");
    const topTable = el("div", { class: "tbl-wrap" }, el("table", { class: "tbl ws-tbl" },
      el("thead", {}, el("tr", {}, ["Group", "Customers", `${cap(v.label)} per customer`, "vs average", "Share of total"].map((h) => el("th", {}, h)))),
      el("tbody", {}, v.top.map((r) => el("tr", {}, el("td", {}, r.value, el("span", { class: "muted" }, ` · ${nice(r.dim)}`)), el("td", { class: "num" }, nf.format(r.n)),
        el("td", { class: "num" }, money(r.avg)), el("td", { class: "num" }, vsAvg(r.avg)), el("td", { class: "num" }, pct(r.share)))))));
    const dimTable = el("div", { class: "tbl-wrap" }, el("table", { class: "tbl ws-tbl" },
      el("thead", {}, el("tr", {}, [nice(ws.valCol), "Customers", `Total ${v.label}`, "Share of total", "Per customer", "Who bought"].map((h) => el("th", {}, h)))),
      el("tbody", {}, rows.map((r) => el("tr", {}, el("td", {}, r.value + (r.small ? " (small)" : "")), el("td", { class: "num" }, nf.format(r.n)),
        el("td", { class: "num" }, money(r.total)), el("td", { class: "num" }, pct(r.share)), el("td", { class: "num" }, money(r.avg)), el("td", { class: "num" }, pct(r.buyers)))))));
    const out = [
      panel("Top spending groups", `Ranked by ${v.label} per customer · ${nf.format(v.customers)} customers, ${money(v.total)} in total, ${money(v.per_customer)} each on average`,
        el("ul", { class: "attn" }, v.summary.map((t) => el("li", {}, t))), topTable,
        btn("Ask about these groups", () => ask(`Review our top spending groups by ${v.label}: who they are, which channel brings them, and how to win more customers like them.`))),
      el("div", { class: "toolbar" }, el("label", {}, "Value by ", pick)),
      panel(`${cap(v.label)} per customer by ${nice(ws.valCol)}`, "Bar = value per customer, line = average; table also shows each group's total and share",
        el("div", { class: "driver" }, rateBars(rows.filter((r) => !r.small).sort((a, b) => b.avg - a.avg).slice(0, 12).map((r) => ({ ...r, rate: r.avg, ci: null })), v.per_customer, money)), dimTable),
    ];
    if (v.cross && v.cross.length) {
      const chans = [...new Set(v.cross.map((r) => r.channel))], demos = [...new Set(v.cross.map((r) => r.demo))].slice(0, 8);
      const cell = Object.fromEntries(v.cross.map((r) => [r.channel + "|" + r.demo, r]));
      const hi = Math.max(...v.cross.filter((r) => !r.small).map((r) => r.avg), 1);
      out.push(panel(`${nice(v.channel)} × ${nice(v.demo)}`, `${cap(v.label)} per customer for each combination; darker = more valuable, faded = fewer customers`,
        el("div", { class: "tbl-wrap" }, el("table", { class: "tbl ws-tbl heat" },
          el("thead", {}, el("tr", {}, el("th", {}, nice(v.channel)), demos.map((d) => el("th", { class: "num" }, d)))),
          el("tbody", {}, chans.map((c) => el("tr", {}, el("td", {}, c), demos.map((d) => {
            const r = cell[c + "|" + d];
            if (!r) return el("td", { class: "num muted" }, "–");
            const a = r.small ? 0.08 : 0.12 + 0.6 * (r.avg / hi);
            return el("td", { class: "num" + (r.small ? " muted" : ""), title: `${nf.format(r.n)} customers · ${money(r.total)} total`,
              style: `background: color-mix(in srgb, var(--c1) ${Math.round(a * 100)}%, transparent)` }, money(r.avg));
          }))))))));
    }
    return out;
  }

  function pageSegments(f) {
    const cols = Object.keys(f.segments);
    if (!cols.length) return [head("Overview", "Segments", f.value ? "Purchase value by customer group." : "No segment columns were found."), ...valueSection(f)];
    const spread = (c) => { const r = f.segments[c].filter((x) => !x.small && x.lift != null).map((x) => x.lift); return r.length > 1 ? Math.max(...r) - Math.min(...r) : 0; };
    ws.segCol = cols.includes(ws.segCol) ? ws.segCol : [...cols].sort((a, b) => spread(b) - spread(a))[0];
    const rows = f.segments[ws.segCol];
    const pick = el("select", { "aria-label": "Split by", onchange: (e) => { ws.segCol = e.target.value; render(); } },
      cols.map((c) => el("option", { value: c, selected: c === ws.segCol }, c)));
    const isCamp = f.meta.kind === "campaign_performance", met = !!f.meta.metric;
    const headers = met ? ["Segment", "Records", `Total ${word()}`, `Average ${word()}`, "95% range", "vs average", "Share of total"] : isCamp ? ["Segment", "Spend", "Conversions", "CPA", "ROAS", "CTR"] : ["Segment", "Customers", "Conversions", "Rate", "95% range", "Lift", "Share of conversions"];
    const body = rows.map((r) => isCamp
      ? [r.value, fmt(r.spend, "money"), fmt(r.conversions, "int"), fmt(r.cpa, "money"), r.roas != null ? r.roas.toFixed(2) : "–", pct(r.ctr, 2)]
      : [r.value + (r.small ? " (small)" : ""), nf.format(r.n), (met ? R(r.conversions) : nf.format(r.conversions)), R(r.rate), r.ci ? `${R(r.ci[0])}–${R(r.ci[1])}` : "–", r.lift != null ? r.lift.toFixed(2) + "×" : "–", pct(r.share_conv)]);
    const table = el("div", { class: "tbl-wrap" }, el("table", { class: "tbl ws-tbl" }, el("thead", {}, el("tr", {}, headers.map((h) => el("th", {}, h)))),
      el("tbody", {}, body.map((r) => el("tr", {}, r.map((v, i) => el("td", { class: i ? "num" : "" }, v)))))));
    const out = [
      head("Overview", "Segments", isCamp ? "Spend and results by group, best return first." : `${f.value ? `Who brings the most ${f.value.label}, then ` : ""}${met ? `average ${word()}` : `${word()} rate`} by customer group with 95% ranges. Faded bars are small groups; don't rank them.`,
        btn("Export CSV", () => download(`segments_${ws.segCol}.csv`, csv([headers, ...body]), "text/csv")),
        btn("Ask about this", () => ask(`Explain the ${word()} differences by ${ws.segCol} and what we should do about them.`))),
      ...valueSection(f),
      el("div", { class: "toolbar" }, el("label", {}, "Split by ", pick)),
      isCamp ? null : panel(met ? `Average ${word()} by ${ws.segCol}` : `${cap(word())} rate by ${ws.segCol}`, met ? "Bar = average, whisker = 95% range, line = overall average" : "Bar = rate, whisker = 95% range, line = average", rateBars(rows, overall(f))),
      table,
    ];
    const m = f.model;
    if (m && m.gains) {
      out.push(panel("Who to contact first", `A model ranks customers by likelihood (AUC ${m.auc.toFixed(2)}, ${m.excluded.length ? "excluding " + m.excluded.join(", ") : "all columns"}).`,
        el("p", {}, `The top 10% of customers it ranks hold ${pct(m.gains[0].cum_share_conv, 0)} of all ${word()}s; the top 30% hold ${pct(m.gains[2].cum_share_conv, 0)}.`),
        el("p", { class: "muted" }, "Strongest drivers: " + m.top_drivers.map((d) => d.feature).join(", "))));
    }
    if (f.fatigue) out.push(panel("Contact fatigue", `${cap(word())} rate by number of contacts (${f.fatigue.column})`, fatigueChart(f.fatigue.overall)));
    return out;
  }

  /* ---- industry updates ---- */
  /* ---- architecture: an interactive map of how Backstory is built ---- */
  const ARCH = {
    lanes: [["Browser (what people see)", 20], ["Server (FastAPI)", 250], ["Data layer", 470], ["Intelligence", 690], ["Execution & outside world", 910]],
    nodes: {
      ui_ask: [20, 70, "Ask (chat)", "app/static/app.js, md.js", "The chat: home page, upload button, answer cards (plain-language first, Technical details folded), figures and tables streamed live."],
      ui_cmd: [20, 150, "Command center & Segments", "app/static/workspace.js", "Headline numbers, trend, key-driver chart, alerts, segment tables, customer value. Inline SVG charts drawn in the browser from the facts."],
      ui_upd: [20, 230, "Industry updates", "app/static/workspace.js", "News for the industry detected from the data, with pictures."],
      ui_pres: [20, 310, "Presentation", "app/static/workspace.js", "A slide storyline built from the facts (no AI); downloads as PDF via the print dialog."],
      ui_an: [20, 390, "Analyst settings & Architecture", "app/static/workspace.js", "Settings form built from the server's schema; this map."],
      api: [250, 230, "API endpoints", "app/main.py", "One FastAPI app. Sessions, upload/samples, chat (streamed), facts, range, links, model, analyst settings, updates, history, files. Serves the static front end."],
      load: [470, 40, "Loaders", "app/loaders.py", "Reads CSV, Excel, JSON, Parquet; fixes decimals and dates; one table per sheet."],
      clean: [470, 110, "Missing-data cleaning", "app/cleaning.py", "At upload: fills numbers (median/average), categories (most common or 'Unknown'), removes rows with no result, leaves IDs/dates/free text blank. Every change becomes an alert."],
      prof: [470, 180, "Profiler", "app/profiler.py", "Column types, missing cells, examples, suggested questions; the compact text the AI sees instead of raw data."],
      sess: [470, 250, "Sessions", "app/sessions.py", "Per-browser-tab workspace: uploaded tables (pickles), chat transcript, token usage, date ranges. Deleted when the tab closes."],
      links: [470, 320, "Combined data model", "app/links.py", "Finds shared IDs between files and joins them around the main table (the one with a real yes/no or sales outcome), whatever the upload order."],
      facts: [470, 390, "Facts layer", "app/facts.py", "Every number on the pages: roles (outcome, metric, date, channel), KPIs with ranges, trend, segments, customer value, alerts, leakage checks. No AI."],
      agent: [690, 60, "AI agent", "app/agent.py, prompts.py, budget.py, domain.py", "Builds the system prompt (data profiles, date ranges, marketer playbook, model-report rules, analyst settings), calls Claude with a code-running tool, streams results, tracks tokens."],
      fall: [690, 150, "Offline analyses", "app/fallback.py", "Without an API key: routes the question to a built-in recipe (overview, quality, distributions, correlations, trend, compare, model) that follows the analyst settings."],
      settings: [690, 240, "Analyst settings", "app/analyst.py", "Schema of 60+ options (split, folds, missing data, models, metrics, charts), validation, saved to workspace/analyst_settings.json; fed to the AI and the offline recipes."],
      model: [690, 320, "Prediction engine", "app/modeling.py", "Trains and scores models for the workspace API: permutation importance, gains, what-if."],
      hist: [690, 400, "History", "app/history.py", "Saved chats and plans on disk; list, open, delete, clear."],
      worker: [910, 40, "Python worker (sandbox)", "app/executor.py, worker.py, events.py", "A separate Python process per session with a timeout and memory cap. Runs the AI's or the recipe's code on the data; captures output, tables, files and charts."],
      style: [910, 120, "Chart stylist", "app/plotstyle.py", "Restyles every chart to Backstory's colors and type; funnel_chart / funnel_by helpers."],
      claude: [910, 210, "Claude API", "Anthropic (internet)", "Only with ANTHROPIC_API_KEY in .env. Receives column summaries, a few sample rows and results, never whole files."],
      news: [910, 300, "News & sources", "app/knowledge/ (updates.py, sync.py, …)", "Industry RSS feeds and Google News with pictures; the IAB/ANA reference library for citations."],
      disk: [910, 390, "Local disk", "workspace/ (git-ignored)", "Sessions, uploads, history, analyst settings, knowledge index. Nothing is uploaded to GitHub."],
    },
    edges: [["ui_ask", "api"], ["ui_cmd", "api"], ["ui_upd", "api"], ["ui_pres", "api"], ["ui_an", "api"],
      ["api", "load"], ["load", "clean"], ["clean", "prof"], ["prof", "sess"], ["api", "sess"], ["sess", "links"], ["links", "facts"], ["api", "facts"],
      ["api", "agent"], ["api", "fall"], ["api", "settings"], ["api", "model"], ["api", "hist"], ["settings", "agent"], ["settings", "fall"],
      ["agent", "claude"], ["agent", "worker"], ["fall", "worker"], ["worker", "style"], ["model", "worker"], ["api", "news"], ["hist", "disk"], ["sess", "disk"], ["settings", "disk"]],
    // what each part hands on (type of information it outputs)
    outputs: {
      ui_ask: "HTTP requests: your question (text), uploaded files (multipart), sample choice; renders streamed events as cards",
      ui_cmd: "HTTP requests: dataset name and date range; renders facts JSON as SVG charts and tables",
      ui_upd: "HTTP requests: chosen or typed industry",
      ui_pres: "Printable slides (HTML → PDF via the browser's print dialog)",
      ui_an: "Settings JSON (PUT), exported settings file",
      api: "JSON responses and a Server-Sent Events stream (status, step, text, figure, table, file events)",
      load: "pandas DataFrames, one per sheet, with dates and decimals typed",
      clean: "Cleaned DataFrame + list of changes {column, action, cells, value, reason}",
      prof: "Profile JSON: rows, columns, type, missing %, examples, stats, suggested questions; compact text for the AI",
      sess: "Pickled tables on disk, session state JSON (datasets, transcript, usage, date ranges)",
      links: "'combined' DataFrame + model description (main table, join steps, match rates, unlinked files)",
      facts: "Facts JSON: meta (roles, kind, period), KPIs with 95% ranges, trend points, segments, customer value, alerts",
      agent: "Claude API request (system prompt, messages, tool definitions); Python code to run; streamed answer text",
      fall: "Python recipe code with parameters (P) and settings (cfg)",
      settings: "Validated settings dict; prompt text with changed settings; cfg for recipes",
      model: "Trained model bundle, scores per row, drivers, gains table, what-if probability",
      hist: "History items JSON (chat transcripts, plans) with title, dataset and date",
      worker: "stdout text, tables (rows/columns), PNG charts, export files, errors",
      style: "The same figure restyled (colors, fonts, titles) before it is saved as PNG",
      claude: "Model reply: text and tool calls (Python code to run)",
      news: "Headlines JSON: title, source, date, link, picture URL, topics",
      disk: "Files: session folders, pickles, PNGs, history JSON, analyst_settings.json, knowledge index",
    },
    // what travels along each connection: [what, format]
    payloads: {
      "ui_ask>api": ["Question text, uploaded file, sample name, delete/replace requests", "HTTP POST (JSON / multipart)"],
      "ui_cmd>api": ["Which dataset and date range to show", "HTTP GET / POST (JSON)"],
      "ui_upd>api": ["Industry (detected or typed) and refresh requests", "HTTP GET / POST"],
      "ui_pres>api": ["Request for the facts the slides are built from", "HTTP GET"],
      "ui_an>api": ["Settings values to save, reset or read; nothing for the map", "HTTP GET / PUT / DELETE (JSON)"],
      "api>load": ["The uploaded file saved to the session's uploads folder", "file path"],
      "load>clean": ["Each sheet as a typed table", "pandas DataFrame"],
      "clean>prof": ["Table with missing cells filled + list of changes", "DataFrame + list of dicts"],
      "prof>sess": ["Profile (columns, types, stats, suggestions) + cleaning summary", "dict / JSON"],
      "api>sess": ["Create/close session, remove or replace a table, set date range", "Python calls"],
      "sess>links": ["All uploaded tables of the session", "dict of DataFrames"],
      "links>facts": ["The combined table and how it was joined", "DataFrame + model dict"],
      "api>facts": ["Active table, saved roles, date range; returns facts", "DataFrame in → facts JSON out (cached on disk)"],
      "api>agent": ["The question, session (tables' profiles, transcript, date ranges)", "Python call; answer streamed back as events"],
      "api>fall": ["The question and the chosen table's profile (offline mode)", "Python call; events streamed back"],
      "api>settings": ["Settings to read, save or reset", "dict (JSON)"],
      "api>model": ["Table, target, exclusions; what-if values", "DataFrame + JSON"],
      "api>hist": ["Chat transcript or plan to save; ids to open or delete", "JSON"],
      "settings>agent": ["Only the settings you changed, as instructions", "text in the system prompt"],
      "settings>fall": ["All settings as parameters for the recipe", "dict (P['cfg'])"],
      "agent>claude": ["System prompt (column summaries, a few sample rows, playbook, settings), chat so far, tool results; never whole files", "HTTPS JSON (Anthropic Messages API)"],
      "agent>worker": ["Python code written by Claude", "code string over a pipe"],
      "fall>worker": ["Built-in recipe code + parameters", "code string over a pipe"],
      "worker>style": ["Each finished chart", "matplotlib Figure"],
      "model>worker": ["Training and scoring jobs on the session's tables", "Python objects"],
      "api>news": ["Industry and keywords; returns headlines with pictures", "HTTPS RSS/HTML in → JSON out"],
      "hist>disk": ["History items", "JSON files in workspace/history"],
      "sess>disk": ["Uploads, tables, state, charts", "pickles, JSON, PNG in workspace/sessions"],
      "settings>disk": ["Saved settings", "workspace/analyst_settings.json"],
    },
    flows: {
      "Upload a file": [["ui_ask", "You drop a file (or click Upload)."], ["api", "POST /upload saves it."], ["load", "The loader reads every sheet and fixes types."], ["clean", "Missing cells are filled or rows removed; changes recorded."], ["prof", "Each table is profiled."], ["sess", "Stored in your session and loaded into the Python worker."], ["links", "Related files are joined into 'combined'."], ["facts", "Facts are built for the pages."]],
      "Ask a question (AI)": [["ui_ask", "You type a question."], ["api", "POST /chat streams the answer."], ["agent", "The prompt is built: profiles, playbook, settings."], ["settings", "Your analyst settings are included."], ["claude", "Claude plans and writes Python."], ["worker", "The code runs on your data, on this computer."], ["style", "Charts are restyled."], ["ui_ask", "Answer cards, charts and the Model report appear."]],
      "Ask a question (offline)": [["ui_ask", "You type a question (no API key)."], ["api", "POST /chat."], ["fall", "The question is routed to a built-in recipe."], ["settings", "The recipe reads your analyst settings."], ["worker", "It runs locally."], ["style", "Charts are restyled."], ["ui_ask", "Insights and charts appear."]],
      "Open Command center": [["ui_cmd", "You open Command center or Segments."], ["api", "GET /facts (with your date range)."], ["sess", "The active table is read."], ["facts", "KPIs, trend, segments, value and alerts are computed (cached)."], ["ui_cmd", "Charts are drawn in the browser."]],
      "Industry updates": [["ui_upd", "You open Industry updates."], ["api", "GET /industry, then /updates."], ["news", "Feeds for your industry are fetched in parallel with pictures."], ["ui_upd", "Dated headlines appear."]],
    },
  };

  // Simple view: the same system told as five everyday steps, for people who don't code
  const SIMPLE = [
    ["📥", "You bring your data", "Upload a spreadsheet (CSV or Excel) or pick a sample. You can add several related files, like leads and deals.",
      "Example: a file with one row per campaign: channel, audience, spend, clicks, revenue."],
    ["🧹", "Backstory tidies it up", "It reads every sheet, fills in blank cells where a sensible guess exists (and tells you what it filled), and links related files together by their shared IDs.",
      "Example: 8% of 'Region' was blank, so those rows became 'Unknown' and this is listed under What needs attention."],
    ["🔢", "It works out the key numbers", "Without any AI, it calculates the headline results, trends, best and worst groups and warnings. These fill Command center, Segments and Presentation.",
      "Example: 'Month-to-month customers churn at 42.8% vs 6.6% on two-year contracts.'"],
    ["💬", "You ask, it analyses", "In Ask, you type a question in plain English. With an AI key, Claude writes a small analysis program; the program runs on your computer, on your data. Without a key, built-in analyses answer common questions.",
      "Example: 'Which channel gives the best return, and is the gap real?'"],
    ["📊", "You get answers you can use", "A short answer, key numbers, a chart, what to do next, a senior analyst's read and a 'build the skill' tip, plus slides you can download.",
      "Example: 'Move 10% of Display budget to Email: about +$40k-$65k a month (medium confidence).'"],
  ];

  function archSimple() {
    const detail = el("div", { class: "simple-detail" }, el("p", { class: "muted" }, "Click a step to see an example."));
    const cards = SIMPLE.map(([icon, title, text, example], i) => {
      const c = el("button", { type: "button", class: "simple-step", onclick: () => {
        cards.forEach((x) => x.classList.toggle("active", x === c));
        detail.replaceChildren(el("h3", {}, `Step ${i + 1}: ${title}`), el("p", {}, text), el("p", { class: "simple-ex" }, example));
      } }, el("span", { class: "simple-icon", "aria-hidden": "true" }, icon), el("span", { class: "simple-num" }, `Step ${i + 1}`),
        el("strong", {}, title), el("span", { class: "simple-text" }, text));
      return c;
    });
    const row = el("div", { class: "simple-row" });
    cards.forEach((c, i) => { row.append(c); if (i < cards.length - 1) row.append(el("span", { class: "simple-arrow", "aria-hidden": "true" }, "→")); });
    return [row, detail,
      el("div", { class: "grid2" },
        panel("What stays on your computer", "",
          el("ul", { class: "senior-list" }, el("li", {}, "Your files, the cleaned tables and every calculation."),
            el("li", {}, "Saved chats, history and analyst settings."), el("li", {}, "Closing the browser tab deletes the uploaded data from the app."))),
        panel("What goes over the internet", "",
          el("ul", { class: "senior-list" }, el("li", {}, "Only with an AI key: a summary of your columns, a few example rows and results go to Claude to plan the analysis; never whole files."),
            el("li", {}, "Industry updates fetch public news headlines."), el("li", {}, "Nothing is uploaded to GitHub.")))),
    ];
  }

  function pageArch() {
    ws.archView = ws.archView || "simple";
    const toggle = el("div", { class: "seg-toggle", role: "tablist" },
      [["simple", "Simple view"], ["technical", "Technical view"]].map(([k, t]) => el("button", { type: "button", role: "tab", "aria-selected": String(ws.archView === k),
        class: ws.archView === k ? "active" : "", onclick: () => { ws.archView = k; render(); } }, t)));
    if (ws.archView === "simple") return [head("Analyst", "Architecture", "How Backstory works, in five steps. Switch to Technical view for the full map of parts, files and data formats."), toggle, ...archSimple()];
    const tech = pageArchTech();
    return [tech[0], toggle, ...tech.slice(1)];
  }

  function pageArchTech() {
    const W = 1130, H = 470, NW = 190, NH = 52;
    const N = ARCH.nodes;
    const center = (id) => [N[id][0] + NW / 2, N[id][1] + NH / 2];
    const svgNS = "http://www.w3.org/2000/svg";
    const mk = (tag, attrs, text) => { const n = document.createElementNS(svgNS, tag); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); if (text != null) n.textContent = text; return n; };
    const svg = mk("svg", { viewBox: `0 0 ${W} ${H}`, class: "arch-svg", role: "img", "aria-label": "Backstory architecture" });
    ARCH.lanes.forEach(([t, x]) => { svg.append(mk("rect", { x: x - 10, y: 0, width: NW + 20, height: H, rx: 12, class: "arch-lane" }), mk("text", { x: x, y: 18, class: "arch-lane-t" }, t.toUpperCase())); });
    const edgeEls = ARCH.edges.map(([a, b]) => {
      const [x1, y1] = center(a), [x2, y2] = center(b);
      const sx = x1 < x2 ? x1 + NW / 2 : x1 === x2 ? x1 : x1 - NW / 2, ex = x1 < x2 ? x2 - NW / 2 : x1 === x2 ? x2 : x2 + NW / 2;
      const sy = x1 === x2 ? y1 + (y2 > y1 ? NH / 2 : -NH / 2) : y1, ey = x1 === x2 ? y2 - (y2 > y1 ? NH / 2 : -NH / 2) : y2;
      const mx = (sx + ex) / 2;
      const p = mk("path", { d: x1 === x2 ? `M${sx},${sy} L${ex},${ey}` : `M${sx},${sy} C${mx},${sy} ${mx},${ey} ${ex},${ey}`, class: "arch-edge" });
      p.dataset.a = a; p.dataset.b = b; svg.append(p);
      const hit = mk("path", { d: p.getAttribute("d"), class: "arch-hit" });   // wide invisible line: easy to click
      const pay = ARCH.payloads[`${a}>${b}`];
      if (pay) hit.append(mk("title", {}, `${N[a][2]} → ${N[b][2]}: ${pay[0]} (${pay[1]})`));
      hit.addEventListener("click", () => selectEdge(a, b, p));
      svg.append(hit);
      return p;
    });
    const nodeEls = {};
    for (const [id, [x, y, label]] of Object.entries(N)) {
      const g = mk("g", { class: "arch-node", tabindex: "0", transform: `translate(${x},${y})` });
      g.append(mk("rect", { width: NW, height: NH, rx: 10 }), mk("text", { x: 12, y: 22, class: "arch-n-t" }, label),
        mk("text", { x: 12, y: 40, class: "arch-n-f" }, N[id][3].length > 32 ? N[id][3].slice(0, 31) + "…" : N[id][3]));
      const step = mk("text", { x: NW - 10, y: 20, "text-anchor": "end", class: "arch-step" }, ""); g.append(step);
      g.addEventListener("click", () => select(id)); g.addEventListener("keydown", (e) => { if (e.key === "Enter") select(id); });
      g.addEventListener("mouseenter", () => hover(id)); g.addEventListener("mouseleave", () => hover(null));
      svg.append(g); nodeEls[id] = { g, step };
    }
    const info = el("div", { class: "arch-info" });
    const showInfo = (id) => {
      const [, , label, files, text] = N[id];
      const ins = ARCH.edges.filter((e) => e[1] === id).map((e) => N[e[0]][2]), outs = ARCH.edges.filter((e) => e[0] === id).map((e) => N[e[1]][2]);
      const io = (dir) => ARCH.edges.filter((e) => (dir === "in" ? e[1] : e[0]) === id).map(([a, b]) => {
        const pay = ARCH.payloads[`${a}>${b}`] || ["–", ""];
        return el("tr", {}, el("td", {}, N[dir === "in" ? a : b][2]), el("td", {}, pay[0]), el("td", { class: "muted" }, pay[1]));
      });
      const tbl = (title, rows) => rows.length ? [el("h4", {}, title), el("table", { class: "tbl ws-tbl arch-io" },
        el("thead", {}, el("tr", {}, ["Part", "Information", "Format"].map((h) => el("th", {}, h)))), el("tbody", {}, rows))] : [];
      info.replaceChildren(...[el("h3", {}, label), el("p", { class: "muted" }, files), el("p", {}, text),
        el("p", { class: "arch-out" }, el("b", {}, "Outputs: "), ARCH.outputs[id] || "–"),
        ...tbl("Receives", io("in")), ...tbl("Sends", io("out"))].filter(Boolean));
    };
    const syncLabels = () => svg.querySelectorAll(".arch-lbl").forEach((t) => {
      const e = edgeEls.find((p) => `${p.dataset.a}>${p.dataset.b}` === t.dataset.k);
      t.classList.toggle("show", !!e && e.classList.contains("on"));
    });
    const clear = () => { Object.values(nodeEls).forEach(({ g, step }) => { g.classList.remove("on", "dim", "sel"); step.textContent = ""; }); edgeEls.forEach((p) => p.classList.remove("on", "dim")); syncLabels(); };
    let selected = null;
    function hover(id) {
      if (ws.archFlow) return;
      clear(); const focus = id || selected; if (!focus) return;
      const near = new Set([focus]);
      edgeEls.forEach((p) => { const hit = p.dataset.a === focus || p.dataset.b === focus; p.classList.toggle("on", hit); p.classList.toggle("dim", !hit); if (hit) { near.add(p.dataset.a); near.add(p.dataset.b); } });
      Object.entries(nodeEls).forEach(([k, { g }]) => { g.classList.toggle("dim", !near.has(k)); g.classList.toggle("sel", k === focus); });
      syncLabels();
    }
    function selectEdge(a, b, p) {
      ws.archFlow = null; flowBtns.forEach((x) => x.classList.remove("active")); clear(); selected = null;
      Object.entries(nodeEls).forEach(([k, { g }]) => { g.classList.toggle("dim", k !== a && k !== b); g.classList.toggle("sel", k === a || k === b); });
      edgeEls.forEach((e) => { e.classList.toggle("on", e === p); e.classList.toggle("dim", e !== p); });
      syncLabels();
      const pay = ARCH.payloads[`${a}>${b}`] || ["–", "–"];
      info.replaceChildren(el("h3", {}, `${N[a][2]} → ${N[b][2]}`),
        el("p", {}, el("b", {}, "What is sent: "), pay[0]), el("p", {}, el("b", {}, "Format: "), pay[1]),
        el("p", {}, el("b", {}, `${N[a][2]} outputs: `), ARCH.outputs[a] || "–"),
        el("p", {}, el("b", {}, `${N[b][2]} outputs: `), ARCH.outputs[b] || "–"));
    }
    function select(id) { ws.archFlow = null; flowBtns.forEach((b) => b.classList.remove("active")); selected = id; hover(id); showInfo(id); }
    const steps = el("ol", { class: "arch-steps" });
    function playFlow(name, btnEl) {
      ws.archFlow = name; selected = null; clear();
      flowBtns.forEach((b) => b.classList.toggle("active", b === btnEl));
      const seq = ARCH.flows[name];
      Object.values(nodeEls).forEach(({ g }) => g.classList.add("dim")); edgeEls.forEach((p) => p.classList.add("dim"));
      steps.replaceChildren(); info.replaceChildren(el("h3", {}, name), steps);
      seq.forEach(([id, text], i) => setTimeout(() => {
        if (ws.archFlow !== name) return;
        const { g, step } = nodeEls[id]; g.classList.remove("dim"); g.classList.add("on"); step.textContent = step.textContent ? step.textContent + "," + (i + 1) : String(i + 1);
        // the nearest earlier step this one is wired to (the step just before may sit elsewhere)
        let prevId = null;
        for (let j = i - 1; j >= 0 && !prevId; j--) { const c = seq[j][0]; if (ARCH.payloads[`${c}>${id}`] || ARCH.payloads[`${id}>${c}`]) prevId = c; }
        if (prevId) edgeEls.forEach((p) => { if ((p.dataset.a === prevId && p.dataset.b === id) || (p.dataset.b === prevId && p.dataset.a === id)) { p.classList.remove("dim"); p.classList.add("on"); } });
        syncLabels();
        const back = prevId && !ARCH.payloads[`${prevId}>${id}`];   // the line runs the other way: results coming back
        const pay = prevId && (ARCH.payloads[`${prevId}>${id}`] || ARCH.payloads[`${id}>${prevId}`]);
        steps.append(el("li", {}, el("b", {}, N[id][2] + ": "), text,
          pay ? el("div", { class: "arch-pay" }, back ? (id.startsWith("ui_") ? `↳ receives from ${N[prevId][2]}: ${ARCH.outputs[prevId]}` : `↳ sends to ${N[prevId][2]}: ${pay[0]} · ${pay[1]}`) : `↳ receives from ${N[prevId][2]}: ${pay[0]} · ${pay[1]}`) : null));
      }, i * 650));
    }
    const flowBtns = Object.keys(ARCH.flows).map((name) => { const b = btn(name, () => playFlow(name, b)); return b; });
    const labelLayer = mk("g", { class: "arch-labels" });
    ARCH.edges.forEach(([a, b]) => {
      const pay = ARCH.payloads[`${a}>${b}`]; if (!pay) return;
      const [x1, y1] = center(a), [x2, y2] = center(b);
      const short = pay[1].split(/[ (/;]/)[0] === "HTTP" ? pay[1].split(" (")[0] : pay[1].split(" (")[0].split(";")[0];
      const t = mk("text", { x: (x1 + x2) / 2, y: (y1 + y2) / 2 - 3, "text-anchor": "middle", class: "arch-lbl" }, short.length > 26 ? short.slice(0, 25) + "…" : short);
      t.dataset.k = `${a}>${b}`;
      labelLayer.append(t);
    });
    svg.append(labelLayer);
    const showLabels = el("label", { class: "arch-toggle" }, el("input", { type: "checkbox", onchange: (e) => svg.classList.toggle("labels-on", e.target.checked) }), " Show data formats on highlighted lines");
    ws.archFlow = null;
    info.append(el("h3", {}, "How to use this map"), el("p", {}, "Click any box to see what it does, what it outputs, and exactly what information it receives and sends (and in what format). Click any line to see what travels along it. Hover to highlight connections. Or pick a flow above to watch a request travel through the system, with what is handed over at each step."));
    return [head("Analyst", "Architecture", "How Backstory is built: the pages you use, the server, the data layer, the intelligence (AI and offline) and where code runs. Everything except the Claude API and news feeds runs on this computer."),
      el("div", { class: "toolbar arch-flows" }, el("span", { class: "muted" }, "Play a flow:"), flowBtns, btn("Clear", () => { ws.archFlow = null; selected = null; clear(); flowBtns.forEach((b) => b.classList.remove("active")); }), showLabels),
      el("div", { class: "arch-wrap" }, el("div", { class: "arch-canvas" }, svg), info)];
  }

  /* ---- analyst settings: how analyses, charts and models run (Ask and the built-in analyses follow them) ---- */
  async function pageAnalyst() {
    const { schema, values, defaults } = await api("/api/analyst");
    const cur = { ...values };
    const nice = (o) => String(o).replace(/_/g, " ");
    const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
    const status = el("span", { class: "muted" }, "");
    ws.anDirty = false;
    const dirty = () => { ws.anDirty = true; status.textContent = "Unsaved changes"; };
    const input = (f) => {
      const v = cur[f.key];
      if (f.type === "bool") return el("input", { type: "checkbox", checked: !!v, onchange: (e) => { cur[f.key] = e.target.checked; dirty(); } });
      if (f.type === "select") return el("select", { onchange: (e) => { cur[f.key] = e.target.value; dirty(); } },
        f.options.map((o) => el("option", { value: o, selected: o === v }, nice(o))));
      if (f.type === "multi") return el("div", { class: "an-multi" }, f.options.map((o) => el("label", {},
        el("input", { type: "checkbox", checked: v.includes(o), onchange: (e) => {
          cur[f.key] = e.target.checked ? [...new Set([...cur[f.key], o])] : cur[f.key].filter((x) => x !== o); dirty(); } }), " ", nice(o))));
      if (f.type === "text") return el("input", { type: "text", value: v, placeholder: f.help || "", oninput: (e) => { cur[f.key] = e.target.value; dirty(); } });
      return el("input", { type: "number", value: v, min: f.min, max: f.max, step: f.type === "float" ? "any" : 1,
        oninput: (e) => { cur[f.key] = f.type === "int" ? parseInt(e.target.value, 10) : parseFloat(e.target.value); dirty(); } });
    };
    const filter = el("input", { type: "search", placeholder: "Find a setting…", "aria-label": "Find a setting",
      oninput: (e) => { const q = e.target.value.toLowerCase();
        groups.forEach((g) => { let any = false; g.querySelectorAll(".an-row").forEach((r) => { const hit = r.dataset.text.includes(q); r.hidden = !hit; any ||= hit; }); g.hidden = !any; }); } });
    const groups = schema.map((g) => panel(g.group, g.group === "Data partition" ? "Train / validation / test split and cross-validation" : "",
      el("div", { class: "an-grid" }, g.fields.map((f) => el("label", { class: "an-row", "data-text": `${g.group} ${f.label} ${f.help || ""}`.toLowerCase() },
        el("span", { class: "an-label" }, f.label, same(values[f.key], defaults[f.key]) ? null : el("span", { class: "an-changed", title: `Default: ${defaults[f.key]}` }, " • changed"),
          f.help && f.type !== "text" ? el("small", { class: "muted" }, f.help) : null),
        input(f))))));
    const save = async () => { try { await api("/api/analyst", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cur) }); ws.anDirty = false; status.textContent = "Saved. New answers in Ask use these settings."; next.hidden = false; } catch (e) { status.textContent = e.message; } };
    // after saving: one click runs the analysis in Ask with these settings
    const hasData = !!(state.datasets && state.datasets.length);
    const next = panel("Next: run it in Ask", hasData ? "Each button opens Ask and sends the request; the answer's Technical details list the settings applied." : "Load a data file first (Add a data file, left), then come back or type your request in Ask.",
      hasData ? el("div", { class: "toolbar" },
        btn("Build a predictive model", () => ask("Build a predictive model for the main outcome using my Analyst settings, and include the full Model report."), "btn btn-primary"),
        btn("Explore the data", () => ask("Run an exploratory analysis of this data (distributions, missing values, correlations) using my Analyst settings.")),
        btn("Find customer segments", () => ask("Cluster the customers into segments using my Analyst settings and profile each segment.")),
        btn("Forecast the trend", () => ask("Forecast the main metric over time using my Analyst settings."))) : null);
    next.hidden = true;
    const reset = async () => { if (!confirm("Reset every setting to its default?")) return; await api("/api/analyst", { method: "DELETE" }); render(); };
    const importFile = el("input", { type: "file", accept: ".json,application/json", hidden: true, onchange: async (e) => {
      try { const v = JSON.parse(await e.target.files[0].text()); await api("/api/analyst", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(v) }); render(); }
      catch (err) { status.textContent = "Could not read that file: " + err.message; } } });
    return [
      head("Analyst", "Analyst settings", "For analysts and data scientists: choose how Backstory prepares data, splits it, builds and picks models, tests and draws charts. With an API key, Ask follows every setting and lists the ones it applied in Technical details. Without a key, the built-in model, correlation, distribution and chart analyses use the data preparation, partition, modeling and chart settings.",
        btn("Save settings", save, "btn btn-primary"), btn("Reset to defaults", reset),
        btn("Export", () => download("backstory_analyst_settings.json", JSON.stringify(cur, null, 2), "application/json")),
        btn("Import", () => importFile.click()), importFile),
      el("div", { class: "toolbar" }, filter, status),
      next,
      ...groups,
      el("div", { class: "toolbar" }, btn("Save settings", save, "btn btn-primary"), btn("Save and build a model", async () => {
        await save(); if (hasData) ask("Build a predictive model for the main outcome using my Analyst settings, and include the full Model report.");
        else status.textContent = "Saved. Load a data file first, then ask for a model in Ask."; })),
    ];
  }

  async function pageUpdates() {
    let saved = null;
    try { saved = localStorage.getItem("ws_industry"); } catch (_) {}
    let det = null;
    if (state.datasets.length) {
      try { det = await api(`/api/sessions/${state.sid}/industry?dataset=${encodeURIComponent(activeDataset().name)}`); } catch (_) {}
    }
    const industry = saved || (det && det.confident ? det.id : null);
    const setIndustry = (v) => { try { v ? localStorage.setItem("ws_industry", v) : localStorage.removeItem("ws_industry"); } catch (_) {} render(); };
    const q = new URLSearchParams();
    if (industry) q.set("industry", industry);
    if (ws.updTopic) q.set("topic", ws.updTopic);
    let d = await api(`/api/updates?${q}`);
    if (ws.updTopic && !d.topics.some((t) => t.topic === ws.updTopic)) {   // topic gone after a new fetch
      ws.updTopic = null; q.delete("topic"); d = await api(`/api/updates?${q}`);
    }
    const label = (d.industries.find((x) => x.id === industry) || {}).label || industry;

    const other = el("input", { type: "text", placeholder: "Type any industry, e.g. luxury fashion", "aria-label": "Your industry" });
    const picker = el("div", { class: "industry-pick" },
      el("div", { class: "chips" }, d.industries.map((x) => btn(x.label, () => setIndustry(x.id), x.id === industry ? "chip on" : "chip"))),
      el("form", { class: "follow", onsubmit: (e) => { e.preventDefault(); if (other.value.trim()) setIndustry(other.value.trim()); } },
        other, el("button", { type: "submit", class: "btn btn-quiet" }, "Use this industry")));

    const fetchBtn = btn("Fetch latest news", async () => {
      fetchBtn.disabled = true; fetchBtn.textContent = `Fetching… (up to ${Math.round(d.time_limit || 20)} s)`;
      try {
        const st = await api("/api/updates/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ industry: industry || "marketing" }) });
        A.showNotice(Object.entries(st.feeds).map(([k, v]) => `${k}: ${v.new != null ? v.new + " new"
          : v.skipped && v.skipped.startsWith("no answer") ? "too slow, skipped" : v.skipped ? "skipped (site doesn't allow automated reading)" : "unreachable"}`).join(" · "), "info");
        render();
      } catch (e) { A.showNotice(e.message); fetchBtn.disabled = false; fetchBtn.textContent = "Fetch latest news"; }
    }, "btn btn-primary");

    let banner;
    if (!industry) {
      banner = panel("Which industry is this data from?",
        det && det.alternatives.length ? `The data could fit ${det.alternatives.map((a) => a.label).join(" or ")}. Pick one, or type your own.` : "We couldn't tell from the data. Pick one, or type your own.",
        picker);
    } else {
      const why = !saved && det && det.confident ? `Detected from your data (${det.evidence.slice(0, 4).join(", ")}).` : saved ? "Chosen by you." : "";
      banner = el("details", { class: "panel industry-now" }, el("summary", {}, el("span", {}, "Industry: ", el("b", {}, label)), el("span", { class: "muted" }, ` ${why} Change`)),
        picker, saved ? btn("Go back to the detected industry", () => setIndustry(null), "link") : null);
    }

    const topicChips = el("div", { class: "chips" }, btn("All topics", () => { ws.updTopic = null; render(); }, ws.updTopic ? "chip" : "chip on"),
      d.topics.map((t) => btn(`${t.topic} · ${t.count}`, () => { ws.updTopic = t.topic; render(); }, ws.updTopic === t.topic ? "chip on" : "chip")));
    const initial = (n) => (n || "?").trim().charAt(0).toUpperCase();
    const ago = (iso) => {
      const days = Math.floor((Date.now() - new Date(iso + (iso.length === 10 ? "T00:00:00Z" : "")).getTime()) / 864e5);
      return days <= 0 ? "today" : days === 1 ? "yesterday" : days < 30 ? `${days} days ago` : days < 365 ? `${Math.floor(days / 30)} months ago` : `${Math.floor(days / 365)} years ago`;
    };
    const longDate = (iso) => new Date(iso + "T00:00:00Z").toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric", timeZone: "UTC" });
    const cardFor = (i) => el("article", { class: "news" },
      el("a", { href: i.url, target: "_blank", rel: "noopener", class: "news-img", "aria-label": i.title },
        i.published ? el("time", { class: "news-date", datetime: i.published }, `${longDate(i.published)} · ${ago(i.published)}`) : null,
        i.image ? el("img", { src: i.image, alt: "", loading: "lazy", referrerpolicy: "no-referrer",
          onerror: (e) => { e.target.replaceWith(el("span", { class: "news-ph" }, initial(i.source))); } })
          : el("span", { class: "news-ph" }, initial(i.source))),
      el("div", { class: "news-body" },
        el("p", { class: "news-meta" }, el("span", { class: "news-src" }, i.source), i.published ? "" : " · undated"),
        el("a", { href: i.url, target: "_blank", rel: "noopener", class: "news-title" }, i.title),
        i.summary ? el("p", { class: "muted news-sum" }, i.summary) : null));
    return [
      head("Intelligence", "Industry updates", "Recent news for your industry, chosen from trade publications that match your data (or a news search for any industry you type). Only headlines, dates, links, short summaries and picture links are stored.", industry ? fetchBtn : null),
      banner,
      industry ? el("div", { class: "toolbar" }, topicChips,
        el("span", { class: "muted fetched" }, d.last_fetched ? `Last fetched ${ago(d.last_fetched.slice(0, 10))} (${longDate(d.last_fetched.slice(0, 10))}) · newest first` : "Not fetched yet")) : null,
      industry ? (d.items.length ? el("div", { class: "news-grid" }, d.items.map(cardFor))
        : el("p", { class: "muted" }, `No ${label} news yet. Click "Fetch latest news" (needs internet).`)) : null,
    ];
  }

  /* ---- presentation ---- */
  /* ---- presentation: a storyline built from the findings (no AI; every number from the facts) ---- */
  function storyFacts(f) {
    const ov = overall(f);
    const churn = word() === "churn";
    const good = (r) => (churn ? -1 : 1) * (r.lift || 0);   // for churn, low is good
    const cols = Object.entries(f.segments).map(([col, rows]) => {
      const ok = rows.filter((r) => !r.small && r.lift != null);
      if (ok.length < 2) return null;
      const hi = ok.reduce((a, b) => (b.rate > a.rate ? b : a)), lo = ok.reduce((a, b) => (b.rate < a.rate ? b : a));
      const separated = !!(hi.ci && lo.ci) && hi.ci[0] > lo.ci[1];
      return { col, rows: ok, hi, lo, spread: separated ? hi.rate - lo.rate : 0 };
    }).filter((c) => c && c.spread > 0).sort((a, b) => b.spread - a.spread);
    return { ov, churn, good, cols };
  }

  const slide = (eyebrow, title, ...body) => el("div", { class: "slide story" },
    el("p", { class: "ws-eyebrow" }, eyebrow), el("h2", { class: "slide-title" }, title), ...body);
  const sowhat = (text, action) => el("aside", { class: "sowhat" }, el("p", { class: "sowhat-k" }, "So what"), el("p", {}, text),
    action ? el("p", { class: "sowhat-act" }, "→ ", action) : null);
  const two = (left, right) => el("div", { class: "slide-2col" }, el("div", {}, left), right);

  async function buildDeck(f) {
    const { ov, churn, cols } = storyFacts(f);
    const W = word(), Wc = cap(W);
    const k = Object.fromEntries(f.kpis.map((x) => [x.id, x]));
    const deck = [], findings = [], actions = [];
    const camp = f.meta.kind === "campaign_performance";

    if (camp) {
      const ch = Object.entries(f.segments)[0];
      const rows = ch ? ch[1].filter((r) => r.roas != null) : [];
      if (rows.length >= 2) {
        const best = rows[0], worst = rows[rows.length - 1];
        findings.push(`${best.value} returns ${best.roas.toFixed(1)}× its cost; ${worst.value} returns ${worst.roas.toFixed(2)}×.`);
        actions.push(`Move budget from ${worst.value} toward ${best.value}, testing in steps.`);
        deck.push(slide("Finding", `${best.value} is the most efficient ${ch[0]}; ${worst.value} the least`,
          two(el("div", { class: "tbl-wrap" }, el("table", { class: "tbl ws-tbl" }, el("thead", {}, el("tr", {}, ["", "Spend", "ROAS", "CPA"].map((h) => el("th", {}, h)))),
            el("tbody", {}, rows.map((r) => el("tr", {}, el("td", {}, r.value), el("td", { class: "num" }, fmt(r.spend, "money")), el("td", { class: "num" }, r.roas.toFixed(2)), el("td", { class: "num" }, fmt(r.cpa, "money"))))))),
          sowhat(`Every dollar in ${best.value} returned ${best.roas.toFixed(1)} in revenue vs ${worst.roas.toFixed(2)} in ${worst.value}.`, `Shift a test budget from ${worst.value} to ${best.value} and measure the change.`))));
      }
    } else {
      cols.slice(0, 3).forEach((c, n) => {
        const top = churn ? c.lo : c.hi, bot = churn ? c.hi : c.lo;
        const t = churn ? `${c.col} = ${c.hi.value} churns ${c.hi.lift.toFixed(1)}× the average; ${c.lo.value} only ${R(c.lo.rate)}`
          : `${c.col} = ${c.hi.value} ${f.meta.metric ? "averages" : "converts"} ${c.hi.lift.toFixed(1)}× the average; ${c.lo.value} only ${R(c.lo.rate)}`;
        findings.push(churn ? `${c.col} = ${c.hi.value} churns most (${R(c.hi.rate)} vs ${R(ov)}).` : `${c.col} = ${c.hi.value} ${f.meta.metric ? `has the highest ${word()}` : "converts best"} (${R(c.hi.rate)} vs ${R(ov)}).`);
        const act = churn ? `Put retention offers in front of ${c.col} = ${c.hi.value} first (${nf.format(c.hi.n)} customers).`
          : `Prioritise ${c.col} = ${top.value} in the next campaign; deprioritise ${bot.value}.`;
        if (n < 2) actions.push(act);
        deck.push(slide(`Finding ${n + 1}`, t, two(rateBars(c.rows.slice(0, 8), ov),
          sowhat(`${Wc} ranges from ${R(c.lo.rate)} to ${R(c.hi.rate)} across ${c.col} groups; the ranges don't overlap, so the gap is unlikely to be noise.`, act))));
      });
      const fat = f.fatigue;
      if (fat && fat.drop_after && !churn) {
        const first = fat.overall[0], after = fat.overall.find((p) => p.k === fat.drop_after + 1);
        findings.push(`Calls after the ${fat.drop_after}${fat.drop_after === 1 ? "st" : fat.drop_after === 2 ? "nd" : fat.drop_after === 3 ? "rd" : "th"} rarely pay off (${pct(after.rate)} vs ${pct(first.rate)} on the first).`);
        actions.push(`Cap contacts at ${fat.drop_after} per customer and re-use the freed calls.`);
        deck.push(slide("Finding", `Calls after the ${fat.drop_after}${fat.drop_after === 1 ? "st" : fat.drop_after === 2 ? "nd" : fat.drop_after === 3 ? "rd" : "th"} contact rarely pay off`,
          two(fatigueChart(fat.overall), sowhat(`${pct(first.rate)} convert on the first contact, ${pct(after.rate)} at contact ${after.k}.`, `Cap at ${fat.drop_after} contacts per customer.`))));
      }
      const m = f.model;
      if (m && m.gains) {
        deck.push(slide("Targeting", `The top 10% of customers by score hold ${pct(m.gains[0].cum_share_conv, 0)} of all ${W}s`,
          two(el("div", { class: "gains" }, m.gains.slice(0, 5).map((g) => el("div", { class: "gain-row" }, el("span", {}, `Top ${g.decile * 10}%`),
            el("span", { class: "gain-bar" }, el("i", { style: `width:${Math.round(g.cum_share_conv * 100)}%` })), el("b", {}, pct(g.cum_share_conv, 0))))),
          sowhat(`A model using ${m.top_drivers.slice(0, 3).map((d) => d.feature).join(", ")} ranks customers (AUC ${m.auc.toFixed(2)}${m.excluded.length ? `; ${m.excluded.join(", ")} left out as leakage` : ""}).`,
            churn ? "Contact the highest-risk 10–30% first with retention offers." : "Call the top-scored 30% first; they hold most of the expected conversions."))));
      }
    }
    if (f.trend && f.trend.points.length >= 3) {
      const key = camp ? "roas" : "rate";
      const pts = f.trend.points.filter((p) => (p.n ?? 999) >= 30 && p[key] != null);
      if (pts.length >= 3) {
        const best = pts.reduce((a, b) => (b[key] > a[key] ? b : a)), worst = pts.reduce((a, b) => (b[key] < a[key] ? b : a));
        const v = (p) => (camp ? p[key].toFixed(2) : R(p[key]));
        deck.push(slide("Timing", `${camp ? "ROAS" : Wc} peaked in ${best.period} (${v(best)}) and was lowest in ${worst.period} (${v(worst)})`,
          two(trendChart(f.trend.points, key), sowhat(`Results vary by period; timing is a lever as well as targeting.`, `Plan the heaviest pushes for periods like ${best.period}; investigate what changed in ${worst.period}.`))));
      }
    }
    // the recommended plan: performance-led vs an even split
    let planSlide = null;
    if (!camp && !churn && cols.length) {
      try {
        const split_by = cols[0].col;
        const p = ws.plan || await api(`/api/sessions/${state.sid}/plan`, { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ pool: 10000, reserve_pct: 0.1, alpha: 1, split_by, max_per_customer: (f.fatigue && f.fatigue.drop_after) || 3, dataset: ws.factsFor }) });
        if (p.vs_even != null) {
          actions.unshift(`Allocate calls by past performance: about ${p.vs_even >= 0 ? "+" : ""}${pct(p.vs_even, 0)} expected ${W}s vs an even split.`);
          planSlide = slide("Recommendation", `Allocating ${nf.format(p.pool)} calls by performance yields ~${nf.format(Math.round(p.expected))} ${W}s, ${p.vs_even >= 0 ? "+" : ""}${pct(p.vs_even, 0)} vs an even split`,
            two(stacked(p.rows, p.pool, p.reserve), sowhat(`Expected range ${nf.format(Math.round(p.expected_ci[0]))}–${nf.format(Math.round(p.expected_ci[1]))} ${W}s, from past rates and the fatigue curve; ${nf.format(p.reserve)} calls held back to test.`,
              "Run this split for one cycle against a hold-out group to confirm the uplift.")));
        }
      } catch (_) { /* plan not available for this data */ }
    }
    const risks = f.alerts.filter((a) => a.kind === "data" || a.severity === "high").slice(0, 4);
    const intro = [
      el("div", { class: "slide title" }, el("p", { class: "ws-eyebrow" }, "Marketing review"),
        el("h2", {}, camp ? `What drives return on ad spend` : f.meta.metric ? `What drives ${word()}` : churn ? `Who churns, and what to do about it` : `Who converts, and where to put the next calls`),
        el("p", {}, `${f.meta.dataset} · ${f.meta.period.label} · ${nf.format(f.meta.rows)} rows`),
        findings[0] ? el("p", { class: "takeaway" }, findings[0]) : null),
      slide("Executive summary", "Three findings, three actions", el("div", { class: "exec" },
        el("div", {}, el("h3", {}, "What we found"), el("ol", {}, findings.slice(0, 3).map((t) => el("li", {}, t)))),
        el("div", {}, el("h3", {}, "What to do"), el("ol", {}, actions.slice(0, 3).map((t) => el("li", {}, t)))))),
      slide("Where we stand", f.meta.metric ? `Average ${word()} is ${R(k.conversion_rate.value)} across ${nf.format(k.customers.value)} records (${f.meta.period.label})` : k.conversion_rate ? `${pct(k.conversion_rate.value)} of ${nf.format(k.customers.value)} customers ${churn ? "churned" : "converted"} (${f.meta.period.label})`
        : `${f.meta.dataset}: ${f.meta.period.label}`, kpiCards(f)),
    ];
    const outro = [
      risks.length ? slide("Risks & caveats", "Read these before acting on the numbers", el("ul", { class: "attn" },
        risks.map((a) => el("li", {}, sevTag(a.severity), " ", el("b", {}, a.title.replace(/`/g, "")), el("span", { class: "muted" }, ` ${a.why}`))),
        el("li", {}, sevTag("info"), " ", el("b", {}, "Associations, not proof of cause."), el("span", { class: "muted" }, " Confirm big changes with a test against a hold-out group.")))) : null,
      slide("Next steps", "Proposed next steps", el("ol", { class: "steps" },
        [...actions.slice(0, 3), "Run the change for one cycle with a hold-out group and compare results.", "Review this deck again with the next month of data."].map((t) => el("li", {}, t)))),
    ];
    return [...intro, ...deck, planSlide, ...outro].filter(Boolean);
  }

  async function pagePresent(f) {
    const slides = await buildDeck(f);
    ws.slide = Math.min(ws.slide || 0, slides.length - 1);
    const holder = el("div", { class: "deck" }, slides[ws.slide]);
    const count = el("span", {}, `${ws.slide + 1} / ${slides.length}`);
    const nav = (d) => { ws.slide = Math.max(0, Math.min(slides.length - 1, ws.slide + d)); holder.replaceChildren(slides[ws.slide]); count.textContent = `${ws.slide + 1} / ${slides.length}`; };
    ws.keyNav = nav;
    const dots = el("div", { class: "deck-dots" }, slides.map((_, n) => el("button", { type: "button", "aria-label": `Slide ${n + 1}`, onclick: () => nav(n - ws.slide) })));
    return [head("Intelligence", "Presentation", "A storyline built from your data: each slide states one finding, shows the evidence and says what to do. Use ← → to move. Download saves every slide as a PDF (choose \"Save as PDF\" in the print dialog).",
      btn("Download all slides (PDF)", async () => printDeck(await buildDeck(f), f))), holder, el("div", { class: "deck-nav" }, btn("← Back", () => nav(-1)), count, btn("Next →", () => nav(1))), dots];
  }

  // Print every slide, one per page: the browser's print dialog offers "Save as PDF".
  function printDeck(slides, f) {
    const deck = el("div", { class: "print-deck" }, slides.map((sl, k) => el("section", { class: "print-page" }, sl,
      el("p", { class: "print-foot" }, `${f.meta.dataset} · ${f.meta.period.label} · ${k + 1} / ${slides.length}`))));
    document.body.append(deck);
    document.documentElement.classList.add("printing-deck");
    const done = () => { deck.remove(); document.documentElement.classList.remove("printing-deck"); window.removeEventListener("afterprint", done); };
    window.addEventListener("afterprint", done);
    setTimeout(() => window.print(), 50);   // let the charts lay out first
  }

  /* ---- history ---- */
  async function loadHistory() {
    try { const d = await api("/api/history"); ws.history = d.items; } catch (_) { ws.history = []; }
    const host = $("#ws-history");
    host.replaceChildren();
    if (!ws.history.length) return;
    const del = async (h) => {
      if (!confirm(`Delete "${h.title}"? This can't be undone.`)) return;
      try { await api(`/api/history/${h.id}`, { method: "DELETE" }); } catch (e) { A.showNotice(e.message); }
      if (location.hash === `#/history/${h.id}`) go("ask");
      loadHistory();
    };
    const clearAll = async () => {
      if (!confirm(`Delete all ${ws.history.length} saved chats and plans? This can't be undone.`)) return;
      try { await api("/api/history", { method: "DELETE" }); } catch (e) { A.showNotice(e.message); }
      if (location.hash.startsWith("#/history/")) go("ask");
      loadHistory();
    };
    host.append(el("div", { class: "hist-head" }, el("p", { class: "nav-group" }, "Recent chats"), btn("Clear all", clearAll, "link hist-clear")),
      el("ul", { class: "hist" }, ws.history.slice(0, 30).map((h) => el("li", {},
        el("a", { href: `#/history/${h.id}`, title: `${h.title} · ${h.created}` }, h.kind !== "chat" ? el("span", { class: `hk hk-${h.kind}` }, h.kind) : null, h.title),
        el("button", { type: "button", class: "hist-del", title: "Delete", "aria-label": `Delete ${h.title}`, onclick: () => del(h) }, "×")))));
  }

  async function pageHistory(id) {
    const h = await api(`/api/history/${id}`);
    const del = btn("Delete", async () => { if (!confirm("Delete this item?")) return; await api(`/api/history/${id}`, { method: "DELETE" }); loadHistory(); go("ask"); });
    const meta = `${h.created.replace("T", " ")} · ${h.dataset && h.dataset.name ? `${h.dataset.name} (${nf.format(h.dataset.rows)} rows)` : "no data"}`;
    let body;
    if (h.kind === "briefing") body = el("div", { class: "panel prose", html: A.markdown(h.markdown).replace(/\[fact:([^\]]+)\]/g, (_, id) => `<button type="button" class="ws-i" data-tip="${esc(id)}">ⓘ</button>`) });
    else if (h.kind === "plan") body = el("div", { class: "tbl-wrap" }, el("table", { class: "tbl ws-tbl" }, el("thead", {}, el("tr", {}, ["Group", "Contacts", "Expected"].map((x) => el("th", {}, x)))),
      el("tbody", {}, h.plan.rows.map((r) => el("tr", {}, el("td", {}, r.value), el("td", { class: "num" }, nf.format(r.contacts)), el("td", { class: "num" }, nf.format(Math.round(r.expected))))))));
    else {
      body = el("div", { class: "thread hist-thread" });
      for (const t of h.transcript || []) {
        if (t.role === "user") body.append(A.askNode(t.text));
        else if (t.role === "system") body.append(A.sysNode(t.text));
        else if (t.role === "assistant") {
          // charts are kept with the saved chat (/api/history/<id>/files/...); chats saved before that point to a
          // session that is gone, so those figures are left out with a note
          const kept = (e) => e.type !== "figure" || String(e.url || "").startsWith("/api/history/");
          const evs = (t.events || []).filter((e) => e.type !== "usage" && kept(e));
          const lost = (t.events || []).some((e) => !kept(e));
          const turn = el("section", { class: "turn" }, ...evs.flatMap(A.nodesFor),
            lost ? el("p", { class: "muted" }, "(This chat was saved before charts were kept; ask it again to get them back.)") : null);
          body.append(turn);
          A.formatTurn(turn);
        }
      }
    }
    const dl = h.kind === "briefing" ? btn("Download .md", () => download("briefing.md", h.markdown)) : null;
    return [head("History", h.title, meta, dl, del), body];
  }

  /* ---------- routing ---------- */
  function ask(text) { go("ask"); setTimeout(() => A.send(text), 0); }
  function go(id) { location.hash = `#/${id}`; }
  function current() { const m = location.hash.match(/^#\/([\w-]+)(?:\/(\w+))?/); return m ? [m[1], m[2]] : ["ask"]; }

  function renderNav() {
    const nav = $("#ws-nav");
    const [cur] = current();
    nav.replaceChildren(
      el("button", { type: "button", class: "btn btn-primary new-chat", onclick: () => { go("ask"); A.newChat(); } }, "+  New chat"),
      ...PAGES.map((g) => el("div", {}, el("p", { class: "nav-group" }, g.group), g.items.map(([id, label, ico]) => {
        const count = id === "alerts" && ws.facts ? ws.facts.alerts.filter((a) => a.severity !== "info").length : 0;
        return el("a", { href: `#/${id}`, class: id === cur ? "on" : "", "aria-current": id === cur ? "page" : null },
          el("span", { class: "ico", "aria-hidden": "true" }, ico), label, count ? el("span", { class: "count" }, String(count)) : null);
      }))));
  }

  let renderSeq = 0;
  async function render() {
    const [id, arg] = current();
    if (ws.anDirty && id !== "analyst") {   // leaving the settings page with unsaved edits
      if (!confirm("You have unsaved Analyst settings changes. Leave without saving?")) { history.replaceState(null, "", "#/analyst"); return; }
      ws.anDirty = false;
    }
    const seq = ++renderSeq;
    renderNav();
    const t = TITLES[id] || ["Workspace", id === "history" ? "History" : id];
    $("#crumbs").textContent = `${t[0]} › ${t[1]}`;
    const isAsk = id === "ask";
    $("#scroller").hidden = !isAsk;
    $("#composer").hidden = !isAsk;
    page.hidden = isAsk;
    ws.keyNav = null;
    if (isAsk) return;
    let f = null;
    try { f = await getFacts(); if (seq !== renderSeq) return; } catch (e) { page.replaceChildren(el("p", { class: "error-line" }, `Could not analyse the data: ${e.message}`)); return; }
    const b = $("#data-badge");
    b.hidden = !f;
    if (f && state.datasets.length > 1) {
      const pick = el("select", { "aria-label": "Dataset shown on the pages", onchange: (e) => {
        ws.active = e.target.value; ws.plan = ws.planParams = null; render(); } },
        state.datasets.map((d) => el("option", { value: d.name, selected: d.name === activeDataset().name }, d.name)));
      b.replaceChildren(pick, ` · ${f.meta.period.label}`);
    } else if (f) b.textContent = `${f.meta.dataset} · ${f.meta.period.label}`;
    if (f && f.meta.date_range) b.append(el("span", { class: "range-flag" }, " · filtered"));
    renderNav();
    const needsData = !["updates", "history", "analyst", "arch"].includes(id);
    if (needsData && !f) { page.replaceChildren(head(t[0], t[1], ""), emptyState()); return; }
    const builders = { command: pageCommand, segments: pageSegments,
      updates: pageUpdates, present: pagePresent, analyst: pageAnalyst, arch: pageArch, history: () => pageHistory(arg) };
    try {
      const nodes = await (builders[id] || pageCommand)(f);
      if (seq !== renderSeq) return;   // a newer page was requested meanwhile
      page.replaceChildren(...[nodes].flat(3).filter(Boolean));
      page.scrollTop = 0;
    } catch (e) { page.replaceChildren(el("p", { class: "error-line" }, e.message)); }
  }

  window.addEventListener("hashchange", render);
  window.addEventListener("beforeunload", (e) => { if (ws.anDirty) { e.preventDefault(); e.returnValue = ""; } });   // reload/close with unsaved settings
  document.addEventListener("keydown", (e) => {
    if (ws.keyNav && !e.target.closest("input,textarea,select")) { if (e.key === "ArrowRight") ws.keyNav(1); if (e.key === "ArrowLeft") ws.keyNav(-1); }
  });

  /* theme */
  function setTheme(t) { document.documentElement.dataset.theme = t; try { localStorage.setItem("ws_theme", t); } catch (_) {} }
  let theme = "dark";
  try { theme = localStorage.getItem("ws_theme") || "dark"; } catch (_) {}
  setTheme(theme);
  $("#theme").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));

  window.DSWorkspace = {
    onData: () => { ws.facts = null; ws.plan = null; ws.model = null; ws.planParams = null; render(); },
    onHistory: loadHistory,
  };
  loadHistory();
  render();
})();
