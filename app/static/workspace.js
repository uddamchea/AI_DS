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
    { group: "Overview", items: [["command", "Command center", "▣"], ["segments", "Segments", "◫"], ["connections", "Data model", "⛓"]] },
    { group: "Analyze & plan", items: [["planner", "Contact planner", "⇄"], ["campaign", "Campaign planner", "◎"]] },
    { group: "Operations", items: [["alerts", "Alerts", "⚠"]] },
    { group: "Intelligence", items: [["updates", "Industry updates", "☰"], ["ask", "Ask", "💬"], ["present", "Presentation", "▭"]] },
  ];
  const TITLES = Object.fromEntries(PAGES.flatMap((g) => g.items.map(([id, t]) => [id, [g.group, t]])));
  const ws = { facts: null, factsFor: null, plan: null, planParams: null, history: [] };

  /* ---------- formatting ---------- */
  const pct = (x, d = 1) => (x == null ? "–" : (x * 100).toFixed(d) + "%");
  function fmt(v, f) {
    if (v == null) return "–";
    if (f === "pct") return pct(v);
    if (f === "money") return v >= 1000 ? "$" + nf.format(Math.round(v)) : "$" + v.toFixed(2);
    if (f === "x") return v.toFixed(2) + "×";
    if (f === "num1") return v.toFixed(1);
    if (f === "int") return nf.format(Math.round(v));
    return typeof v === "number" ? nf.format(v) : String(v);
  }
  const ci = (c) => (c ? `95% range ${pct(c[0])}–${pct(c[1])}` : "");
  const word = () => (ws.facts && ws.facts.meta.outcome_word) || "conversion";
  const info = (text) => el("span", { class: "ws-i", title: text, tabindex: "0", "aria-label": `Source: ${text}` }, "ⓘ");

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
  function rateBars(rows, overall) {
    const W = 640, rowH = 26, pad = 150, H = rows.length * rowH + 24;
    const max = Math.max(...rows.map((r) => (r.ci ? r.ci[1] : r.rate)), overall || 0) * 1.1 || 1;
    const x = (v) => pad + (v / max) * (W - pad - 60);
    const parts = rows.map((r, i) => {
      const y = i * rowH + 6;
      const lo = r.ci ? x(r.ci[0]) : x(r.rate), hi = r.ci ? x(r.ci[1]) : x(r.rate);
      return `<g class="${r.small ? "small" : ""}"><text x="${pad - 8}" y="${y + 14}" text-anchor="end" class="lbl">${esc(r.value)}</text>
        <rect x="${pad}" y="${y + 3}" width="${Math.max(1, x(r.rate) - pad)}" height="14" rx="3" class="bar"/>
        <line x1="${lo}" x2="${hi}" y1="${y + 10}" y2="${y + 10}" class="whisker"/>
        <text x="${hi + 6}" y="${y + 14}" class="val">${pct(r.rate)}</text></g>`;
    }).join("");
    const avg = overall != null ? `<line x1="${x(overall)}" x2="${x(overall)}" y1="0" y2="${H - 18}" class="avg"/><text x="${x(overall)}" y="${H - 4}" text-anchor="middle" class="val">average ${pct(overall)}</text>` : "";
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
    const dots = vals.map((v, i) => `<circle cx="${x(i)}" cy="${y(v)}" r="3" class="dot"><title>${esc(points[i].period)}: ${key === "rate" ? pct(v) : v.toFixed(2)}</title></circle>`).join("");
    const step = Math.ceil(n / 8);
    const labels = points.map((p, i) => (i % step ? "" : `<text x="${x(i)}" y="${H - 8}" text-anchor="middle" class="lbl">${esc(p.period)}</text>`)).join("");
    const ytop = key === "rate" ? pct(vmax / 1.15, 0) : (vmax / 1.15).toFixed(1);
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
      el("p", {}, "Upload a customer file with a yes/no outcome (for example the bank marketing file), or a campaign file with spend and conversions. Every page fills in automatically."),
      el("div", { class: "empty-actions" }, btn("Choose a file", A.chooseFile, "btn btn-primary"),
        (state.samples || []).map((s) => btn(`Try sample: ${s.label}`, () => A.loadSample(s.name)))));
  }

  /* ---------- pages ---------- */
  function kpiCards(f) {
    const tones = ["t-teal", "t-blue", "t-green", "t-amber", "t-pink", "t-violet"];
    const cards = f.kpis.map((k, i) => card(k.label, fmt(k.value, k.format),
      k.ci ? ci(k.ci) : k.detail || (k.id === "customers" ? f.meta.period.label : ""), tones[i % tones.length], k.source));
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

  function pageCommand(f) {
    const segs = Object.entries(f.segments);
    const ranked = segs.flatMap(([col, rows]) => rows.filter((r) => !r.small && r.lift != null).map((r) => ({ ...r, col })));
    ranked.sort((a, b) => b.lift - a.lift);
    const best = ranked.slice(0, 3), worst = ranked.slice(-3).reverse();
    const segTable = (rows) => el("div", { class: "tbl-wrap" }, el("table", { class: "tbl ws-tbl" }, el("thead", {}, el("tr", {}, ["Segment", "Customers", "Rate", "Lift"].map((h) => el("th", {}, h)))),
      el("tbody", {}, rows.map((r) => el("tr", {}, el("td", {}, `${r.col} = ${r.value}`), el("td", { class: "num" }, nf.format(r.n)),
        el("td", { class: "num" }, pct(r.rate)), el("td", { class: "num" }, r.lift.toFixed(2) + "×"))))));
    const attention = el("ul", { class: "attn" }, f.alerts.slice(0, 4).map((a) => el("li", {}, sevTag(a.severity), " ", a.title.replace(/`/g, ""))));
    const tr = f.trend ? trendChart(f.trend.points, f.meta.kind === "campaign_performance" ? "roas" : "rate") : el("p", { class: "muted" }, "No date column, so no trend.");
    return [
      head("Overview", "Command center", `${f.meta.dataset} · ${f.meta.period.label}${f.meta.date_range ? ` · ${nf.format(f.meta.rows)} of ${nf.format(f.meta.rows_total)} rows in the chosen range` : ""}. Every figure is computed from your data; hover ⓘ for its source.`,
        rangePicker(f), btn("Ask about this data", () => go("ask"), "btn btn-primary")),
      kpiCards(f),
      el("div", { class: f.trend ? "grid2" : "" },
        f.trend ? panel(f.meta.kind === "campaign_performance" ? "Return on ad spend over time" : `${cap(word())} rate over time`, "Line: rate · bars: volume", tr) : null,
        panel("What needs attention", "", attention, btn("See all alerts", () => go("alerts"), "link"))),
      ranked.length ? el("div", { class: "grid2" }, panel("Strongest segments", "Highest lift, large enough to trust", segTable(best)),
        panel("Weakest segments", "Lowest lift", segTable(worst))) : null,
    ];
  }

  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

  function pageSegments(f) {
    const cols = Object.keys(f.segments);
    if (!cols.length) return [head("Overview", "Segments", "No segment columns were found."), settingsPanel(f)];
    const spread = (c) => { const r = f.segments[c].filter((x) => !x.small && x.lift != null).map((x) => x.lift); return r.length > 1 ? Math.max(...r) - Math.min(...r) : 0; };
    ws.segCol = cols.includes(ws.segCol) ? ws.segCol : [...cols].sort((a, b) => spread(b) - spread(a))[0];
    const rows = f.segments[ws.segCol];
    const pick = el("select", { "aria-label": "Split by", onchange: (e) => { ws.segCol = e.target.value; render(); } },
      cols.map((c) => el("option", { value: c, selected: c === ws.segCol }, c)));
    const isCamp = f.meta.kind === "campaign_performance";
    const headers = isCamp ? ["Segment", "Spend", "Conversions", "CPA", "ROAS", "CTR"] : ["Segment", "Customers", "Conversions", "Rate", "95% range", "Lift", "Share of conversions"];
    const body = rows.map((r) => isCamp
      ? [r.value, fmt(r.spend, "money"), fmt(r.conversions, "int"), fmt(r.cpa, "money"), r.roas != null ? r.roas.toFixed(2) : "–", pct(r.ctr, 2)]
      : [r.value + (r.small ? " (small)" : ""), nf.format(r.n), nf.format(r.conversions), pct(r.rate), `${pct(r.ci[0])}–${pct(r.ci[1])}`, r.lift != null ? r.lift.toFixed(2) + "×" : "–", pct(r.share_conv)]);
    const table = el("div", { class: "tbl-wrap" }, el("table", { class: "tbl ws-tbl" }, el("thead", {}, el("tr", {}, headers.map((h) => el("th", {}, h)))),
      el("tbody", {}, body.map((r) => el("tr", {}, r.map((v, i) => el("td", { class: i ? "num" : "" }, v)))))));
    const out = [
      head("Overview", "Segments", isCamp ? "Spend and results by group, best return first." : `${cap(word())} rate by customer group with 95% ranges. Faded bars are small groups; don't rank them.`,
        btn("Export CSV", () => download(`segments_${ws.segCol}.csv`, csv([headers, ...body]), "text/csv")),
        btn("Ask about this", () => ask(`Explain the ${word()} differences by ${ws.segCol} and what we should do about them.`))),
      el("div", { class: "toolbar" }, el("label", {}, "Split by ", pick)),
      isCamp ? null : panel(`${cap(word())} rate by ${ws.segCol}`, "Bar = rate, whisker = 95% range, line = average", rateBars(rows, overall(f))),
      table,
    ];
    const m = f.model;
    if (m && m.gains) {
      out.push(panel("Who to contact first", `A model ranks customers by likelihood (AUC ${m.auc.toFixed(2)}, ${m.excluded.length ? "excluding " + m.excluded.join(", ") : "all columns"}).`,
        el("p", {}, `The top 10% of customers it ranks hold ${pct(m.gains[0].cum_share_conv, 0)} of all ${word()}s; the top 30% hold ${pct(m.gains[2].cum_share_conv, 0)}.`),
        el("p", { class: "muted" }, "Strongest drivers: " + m.top_drivers.map((d) => d.feature).join(", "))));
    }
    if (f.fatigue) out.push(panel("Contact fatigue", `${cap(word())} rate by number of contacts (${f.fatigue.column})`, fatigueChart(f.fatigue.overall)));
    out.push(settingsPanel(f));
    return out;
  }

  function settingsPanel(f) {
    const r = f.meta.roles;
    if (f.meta.kind === "campaign_performance") return null;
    const cols = activeDataset().columns.map((c) => c.name);
    const outSel = el("select", { "aria-label": "Outcome column" }, el("option", { value: "" }, "(none)"),
      cols.map((c) => el("option", { value: c, selected: r.outcome && r.outcome.column === c }, c)));
    const posIn = el("input", { type: "text", value: (r.outcome && r.outcome.positive) ?? "", "aria-label": "Value meaning yes", size: 8 });
    const apply = async () => {
      try {
        const roles = outSel.value ? { outcome: { column: outSel.value, positive: posIn.value } } : { outcome: null };
        ws.facts = await api(`/api/sessions/${state.sid}/facts/roles`, { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ dataset: ws.factsFor, roles }) });
        render();
      } catch (e) { A.showNotice(e.message); }
    };
    return el("details", { class: "panel settings" }, el("summary", {}, "Data settings: outcome column and leakage"),
      el("p", { class: "muted" }, `Detected: outcome ${r.outcome ? `${r.outcome.column} = ${r.outcome.positive}` : "none"}; contacts ${r.contacts || "none"}; left out as leakage: ${(r.leakage || []).join(", ") || "none"}.`),
      el("div", { class: "toolbar" }, el("label", {}, "Outcome ", outSel), el("label", {}, "means yes when = ", posIn), btn("Rebuild", apply, "btn btn-primary")));
  }

  /* ---- connections between datasets ---- */
  async function pageConnections() {
    const intro = head("Overview", "Data model", "How your files fit together. Files that share an ID are joined into one combined table, which every page and Ask use by default. Computed from the data; no AI.");
    if (state.datasets.length < 2) {
      return [intro, el("div", { class: "ws-empty" }, el("h2", {}, "Load a second file to find connections"),
        el("p", {}, "For example: the churn file plus a customer survey that shares customer IDs. Try the two samples below."),
        el("div", { class: "empty-actions" }, btn("Add a file", A.chooseFile, "btn btn-primary"),
          (state.samples || []).filter((s) => !state.datasets.some((d) => d.filename === s.name + ".csv")).map((s) => btn(`Add sample: ${s.label}`, () => A.loadSample(s.name)))))];
    }
    const d = await api(`/api/sessions/${state.sid}/links`);
    const icon = { key: "⛓", dimension: "◫", period: "◷" };
    const label = { key: "Shared ID", dimension: "Shared category", period: "Dates" };
    const linkList = d.links.length ? el("ul", { class: "links" }, d.links.map((l) => el("li", {},
      el("span", { class: `link-kind lk-${l.type}` }, `${icon[l.type]} ${label[l.type]}`), el("span", {}, l.text)))) :
      el("p", { class: "muted" }, "No shared IDs, categories or dates found between these files. The Ask page can still analyse them side by side.");
    const cellFor = (m) => {
      const [k, v] = Object.entries(m)[0];
      return k === "rate" ? pct(v) : k === "roas" ? `ROAS ${v.toFixed(2)}` : fmt(v, "money");
    };
    const sideBySide = (i) => {
      const headRow = el("tr", {}, el("th", {}, i.column), i.datasets.map((n) => el("th", {}, n)));
      const bodyRows = i.rows.map((r) => el("tr", {}, el("td", {}, r.value), i.datasets.map((n) => el("td", { class: "num" }, cellFor(r[n])))));
      return el("div", { class: "tbl-wrap" }, el("table", { class: "tbl ws-tbl" }, el("thead", {}, headRow), el("tbody", {}, bodyRows)));
    };
    const insightCard = (i) => {
      const ov = i.overall;
      return el("section", { class: "panel" },
        el("div", { class: "panel-head" }, el("h3", {}, i.title), el("p", {}, i.text)),
        i.rows && i.rows[0] && i.rows[0].rate != null ? rateBars(i.rows, ov) : sideBySide(i),
        el("div", { class: "toolbar" }, btn("Explore in Ask", () => ask(`Combine ${i.datasets.join(" and ")} and explain this finding: ${i.text} What should we do about it?`))));
    };
    const comb = state.datasets.find((x) => x.combined);
    const m = comb && comb.model;
    const modelPanel = m ? panel("Combined table", `${nf.format(comb.rows)} rows · ${comb.cols} columns · one row per row of ${m.base}`,
      el("div", { class: "model" },
        el("div", { class: "model-base" }, el("b", {}, m.base), el("span", { class: "muted" }, "main table")),
        el("ol", { class: "model-steps" }, m.steps.map((st) => el("li", {},
          el("div", {}, el("b", {}, st.table), " ", el("span", { class: "link-kind lk-key" }, st.relation)),
          el("p", { class: "muted" }, `joined on ${st.on} · ${st.how} · ${nf.format(st.matched)} matched (${pct(st.matched_share, 0)})`),
          el("p", { class: "cols-added" }, "adds: " + st.columns.slice(0, 8).join(", ") + (st.columns.length > 8 ? ` +${st.columns.length - 8} more` : ""))))),
        m.unlinked.length ? el("p", { class: "muted" }, `Not linked (no shared ID): ${m.unlinked.join(", ")}. Analysed on their own; pick them at the top right.`) : null),
      el("div", { class: "toolbar" }, btn("Open Command center", () => { ws.active = "combined"; go("command"); }, "btn btn-primary"),
        btn("Ask about the combined data", () => ask("Using the combined table, what are the most important drivers of the outcome across all the joined files?"))))
      : panel("Combined table", "", el("p", { class: "muted" }, "No shared ID found, so the files are analysed one by one. Shared categories and dates are listed below."));
    return [intro, modelPanel,
      el("div", { class: "kpis" }, d.datasets.filter((x) => x.name !== "combined").map((x, k) => card(x.name, nf.format(x.rows) + " rows", `${x.cols} columns`, ["t-teal", "t-blue", "t-green", "t-amber"][k % 4]))),
      panel("How the files connect", "", linkList),
      d.insights.length ? el("h3", { class: "section-title" }, "What the joined files show") : null,
      ...d.insights.map(insightCard),
      el("p", { class: "muted" }, "Rates come from matched rows only. Combined findings are associations, not proof of cause."),
    ];
  }

  /* ---- contact planner ---- */
  function pagePlanner(f) {
    if (f.meta.kind !== "customer_outcome" || !Object.keys(f.segments).length) {
      return [head("Analyze & plan", "Contact planner", "The planner needs customer-level data with a yes/no outcome (for example the bank marketing file)."), emptyHint()];
    }
    const cols = Object.keys(f.segments);
    const p = ws.planParams = ws.planParams && cols.includes(ws.planParams.split_by) ? ws.planParams
      : { pool: 10000, reserve_pct: 0.1, alpha: 0.7, max_per_customer: (f.fatigue && f.fatigue.drop_after) || 3, split_by: cols.includes("job") ? "job" : cols[0], include: null };
    const out = el("div", { class: "planner-out" }, el("p", { class: "muted" }, "Calculating…"));
    const recalc = debounce(async () => {
      try { ws.plan = await api(`/api/sessions/${state.sid}/plan`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(p) }); drawPlan(out); }
      catch (e) { out.replaceChildren(el("p", { class: "error-line" }, e.message)); }
    }, 200);
    const poolIn = el("input", { type: "number", min: 0, step: 500, value: p.pool, "aria-label": "Contact pool", oninput: (e) => { p.pool = +e.target.value || 0; recalc(); } });
    const presets = el("div", { class: "chips" }, [5000, 10000, 25000, 50000].map((v) => btn(nf.format(v), () => { p.pool = v; poolIn.value = v; recalc(); }, "chip")));
    const resLbl = el("span", {}, `Held for tests ${Math.round(p.reserve_pct * 100)}%`);
    const res = el("input", { type: "range", min: 0, max: 50, value: Math.round(p.reserve_pct * 100), "aria-label": "Held for tests",
      oninput: (e) => { p.reserve_pct = e.target.value / 100; resLbl.textContent = `Held for tests ${e.target.value}%`; recalc(); } });
    const aLbl = el("span", {}, `${Math.round(p.alpha * 100)}% performance · ${100 - Math.round(p.alpha * 100)}% even`);
    const alpha = el("input", { type: "range", min: 0, max: 100, value: Math.round(p.alpha * 100), "aria-label": "Policy blend",
      oninput: (e) => { p.alpha = e.target.value / 100; aLbl.textContent = `${e.target.value}% performance · ${100 - e.target.value}% even`; setPol(); recalc(); } });
    const pol = el("div", { class: "seg-ctl" });
    const setPol = () => pol.replaceChildren(...[["Follow performance", 1], ["Blend", 0.7], ["Even split", 0]].map(([l, v]) =>
      btn(l, () => { p.alpha = v; alpha.value = v * 100; aLbl.textContent = `${v * 100}% performance · ${100 - v * 100}% even`; setPol(); recalc(); }, Math.abs(p.alpha - v) < 0.01 ? "on" : "")));
    setPol();
    const maxIn = el("input", { type: "number", min: 1, max: 10, value: p.max_per_customer, "aria-label": "Max contacts per customer", oninput: (e) => { p.max_per_customer = +e.target.value || 1; recalc(); } });
    const split = el("select", { "aria-label": "Split by", onchange: (e) => { p.split_by = e.target.value; p.include = null; recalc(); } },
      cols.map((c) => el("option", { value: c, selected: c === p.split_by }, c)));
    recalc();
    return [
      head("Analyze & plan", "Contact planner", "Draft how a pool of calls is split between customer groups: by past performance, evenly, or a blend. A draft for discussion; it makes no calls.",
        btn("Save draft", savePlan), btn("Export CSV", exportPlan, "btn btn-primary")),
      el("p", { class: "muted" }, `Based on ${f.meta.dataset} (${f.meta.period.label}). Expected results use past ${word()} rates and the contact-fatigue curve.`),
      el("div", { class: "planner" },
        el("div", { class: "planner-ctl" },
          panel("1 · Pool size", "", poolIn, presets, el("div", { class: "slider" }, resLbl, res)),
          panel("2 · Allocation policy", "Follow past performance, spread evenly, or blend", pol, el("div", { class: "slider" }, aLbl, alpha)),
          panel("3 · Limits", "", el("label", {}, "Max contacts per customer ", maxIn), el("label", {}, "Split by ", split),
            f.fatigue && f.fatigue.drop_after ? el("p", { class: "muted" }, `Past data: results fall sharply after ${f.fatigue.drop_after} contacts.`) : null)),
        out),
    ];
  }

  function drawPlan(out) {
    const r = ws.plan, p = ws.planParams;
    const rows = el("tbody", {}, r.rows.map((x) => el("tr", { class: x.included ? "" : "off" },
      el("td", {}, el("input", { type: "checkbox", checked: x.included, "aria-label": `Include ${x.value}`, onchange: (e) => {
        const inc = new Set(p.include || r.rows.filter((y) => y.included).map((y) => y.id));
        if (e.target.checked) inc.add(x.id); else inc.delete(x.id);
        p.include = [...inc];
        api(`/api/sessions/${state.sid}/plan`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(p) }).then((d) => { ws.plan = d; drawPlan(out); });
      } })),
      el("td", {}, x.value + (x.small ? " (small)" : "")), el("td", { class: "num" }, pct(x.rate)), el("td", { class: "num" }, nf.format(x.n)),
      el("td", { class: "num" }, nf.format(x.contacts)), el("td", { class: "num" }, nf.format(Math.round(x.expected))))));
    out.replaceChildren(
      el("div", { class: "kpis" },
        card("Contact pool", nf.format(r.pool), "calls this cycle", "t-teal"),
        card("Held for tests", nf.format(r.reserve), `${Math.round(r.reserve / (r.pool || 1) * 100)}% held back`, "t-blue"),
        card("To allocate", nf.format(r.allocated), r.unallocated ? `${nf.format(r.unallocated)} can't be placed (limits)` : `${r.rows.filter((x) => x.contacts).length} groups`, "t-green"),
        card(`Expected ${word()}s`, nf.format(Math.round(r.expected)), `range ${nf.format(Math.round(r.expected_ci[0]))}–${nf.format(Math.round(r.expected_ci[1]))}`, "t-amber"),
        card("Vs. even split", r.vs_even == null ? "–" : (r.vs_even >= 0 ? "+" : "") + pct(r.vs_even, 0), `even split: ${nf.format(Math.round(r.even_expected))}`, "t-pink")),
      panel("How the pool is split", `${nf.format(r.pool)} contacts · ${nf.format(r.allocated)} allocated · ${nf.format(r.reserve)} held for tests`, stacked(r.rows, r.pool, r.reserve)),
      panel("Groups", "Untick a group to leave it out", el("div", { class: "tbl-wrap" }, el("table", { class: "tbl ws-tbl" },
        el("thead", {}, el("tr", {}, ["", "Group", "Past rate", "Customers", "Contacts", `Expected ${word()}s`].map((h) => el("th", {}, h)))), rows))),
      el("p", { class: "muted" }, r.note));
  }

  async function savePlan() {
    try { const d = await api(`/api/sessions/${state.sid}/plan`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...ws.planParams, save: true }) });
      A.showNotice(`Saved: ${d.saved ? d.saved.title : "history is off"}`, "info"); loadHistory(); } catch (e) { A.showNotice(e.message); }
  }
  function exportPlan() {
    const r = ws.plan; if (!r) return;
    download(`contact_plan_${r.split_by}.csv`, csv([["group", "included", "past_rate", "customers", "contacts", "expected"],
      ...r.rows.map((x) => [x.value, x.included, x.rate.toFixed(4), x.n, x.contacts, x.expected.toFixed(1)])]), "text/csv");
  }

  function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }
  const emptyHint = () => el("p", { class: "muted" }, "Load the bank marketing file (or another file with one row per customer and a yes/no result).");

  /* ---- campaign planner ---- */
  function pageCampaign(f) {
    const segs = Object.entries(f.segments).flatMap(([col, rows]) => rows.filter((r) => !r.small && r.lift != null).map((r) => ({ ...r, col })));
    if (!segs.length || f.meta.kind !== "customer_outcome") return [head("Analyze & plan", "Campaign planner", "Needs customer-level data with a yes/no outcome."), emptyHint()];
    segs.sort((a, b) => (b.lift || 0) - (a.lift || 0));
    ws.campSeg = segs.find((s) => s.id === ws.campSeg) ? ws.campSeg : segs[0].id;
    const s = segs.find((x) => x.id === ws.campSeg);
    const pick = el("select", { "aria-label": "Segment", onchange: (e) => { ws.campSeg = e.target.value; render(); } },
      segs.map((x) => el("option", { value: x.id, selected: x.id === ws.campSeg }, `${x.col} = ${x.value} (${pct(x.rate)})`)));
    const ov = overall(f);
    const ch = f.meta.roles.channel && f.segments[f.meta.roles.channel];
    const bestCh = ch ? ch.filter((r) => !r.small)[0] : null;
    const month = f.trend ? [...f.trend.points].filter((p) => p.n >= 200).sort((a, b) => b.rate - a.rate)[0] : null;
    const prior = f.prior ? f.prior.table.filter((r) => r.n >= 100).sort((a, b) => b.rate - a.rate)[0] : null;
    const brief = [
      `# Campaign brief: ${s.col} = ${s.value}`, "",
      `- Who: ${nf.format(s.n)} customers, ${word()} rate ${pct(s.rate)} (${ci(s.ci)}) vs ${pct(ov)} overall (lift ${s.lift.toFixed(2)}×).`,
      bestCh ? `- Channel: ${bestCh.value} has the best ${word()} rate overall (${pct(bestCh.rate)}).` : "",
      month ? `- Timing: ${month.period} had the best rate (${pct(month.rate)}).` : "",
      frequencyLine(f, s),
      prior ? `- Previous campaign: customers with outcome "${prior.value}" convert at ${pct(prior.rate)}; prioritise them.` : "",
      "", "Figures describe past results (correlation, not proven uplift).",
    ].filter((l) => l !== "").join("\n");
    return [
      head("Analyze & plan", "Campaign planner", "Pick a customer group and get a one-page brief: who, which channel, when, how often.",
        btn("Download brief", () => download(`brief_${s.value}.md`, brief)),
        btn("Draft positioning (AI)", () => ask(`Draft a short positioning and offer idea for the segment ${s.col} = ${s.value} (rate ${pct(s.rate)} vs ${pct(ov)} overall). Use segmentation, targeting and positioning principles and cite OpenStax where it applies.`), "btn btn-primary")),
      el("div", { class: "toolbar" }, el("label", {}, "Segment ", pick)),
      el("div", { class: "kpis" }, card("Customers", nf.format(s.n), `${s.col} = ${s.value}`, "t-teal"),
        card(`${cap(word())} rate`, pct(s.rate), ci(s.ci), "t-blue"), card("Lift", s.lift.toFixed(2) + "×", `vs ${pct(ov)} overall`, "t-green"),
        card("Share of all " + word() + "s", pct(s.share_conv), "", "t-amber")),
      el("div", { class: "panel prose", html: A.markdown(brief) }),
      groupFatigue(f, s),
    ];
  }

  // The group's own fatigue point when its curve is reliable, otherwise the all-customer one.
  function groupDrop(f, s) {
    const curve = f.fatigue && f.fatigue.by_segment && f.fatigue.by_segment[s.id];
    if (!curve || curve.length < 2) return null;
    const drop = curve.find((p) => p.k > 1 && p.n >= 100 && p.rate < curve[0].rate / 2);
    return { curve, drop, maxK: curve[curve.length - 1].k };
  }

  function frequencyLine(f, s) {
    const g = groupDrop(f, s);
    if (g && g.drop) return `- Frequency: for this group, cap at ${g.drop.k - 1} contact${g.drop.k - 1 > 1 ? "s" : ""}; results fall sharply after that.`;
    if (g) return `- Frequency: this group still converts at contact ${g.maxK} about as well as at its first, so extra calls pay off better here than for most customers.`;
    return f.fatigue && f.fatigue.drop_after ? `- Frequency: cap at ${f.fatigue.drop_after} contacts (all customers; too few in this group for its own curve).` : "";
  }

  // Contact fatigue for the chosen group, next to all customers at the same contact number.
  function groupFatigue(f, s) {
    const curve = f.fatigue && f.fatigue.by_segment && f.fatigue.by_segment[s.id];
    if (!curve || curve.length < 2) {
      return f.fatigue ? panel(`How often to contact: ${s.col} = ${s.value}`, "", el("p", { class: "muted" }, "Too few customers in this group at each contact number to show a reliable curve.")) : null;
    }
    const all = Object.fromEntries(f.fatigue.overall.map((p) => [p.k, p.rate]));
    const rows = curve.map((p) => ({ value: `contact ${p.k}${p.k === 10 ? "+" : ""} (all: ${pct(all[p.k])})`, rate: p.rate, ci: p.ci, small: p.n < 100 }));
    const drop = groupDrop(f, s).drop;
    const note = drop ? `For this group, results fall below half the first-contact rate at contact ${drop.k}: cap at ${drop.k - 1}.`
      : "This group keeps responding at a similar rate across the contact numbers shown.";
    return panel(`How often to contact: ${s.col} = ${s.value}`, `${cap(word())} rate by contact number for this group only; in brackets: all customers at the same contact. Line = this group's average.`,
      rateBars(rows, s.rate), el("p", {}, note));
  }

  /* ---- alerts ---- */
  function pageAlerts(f) {
    const groups = ["high", "medium", "info"].map((sev) => [sev, f.alerts.filter((a) => a.severity === sev)]).filter(([, a]) => a.length);
    return [
      head("Operations", "Alerts", "Automatic checks on the loaded data: risks, opportunities and data problems."),
      groups.length ? groups.map(([sev, list]) => el("section", { class: "alert-group" }, el("h3", {}, sevTag(sev), ` ${list.length}`),
        list.map((a) => el("article", { class: `alert-card sev-b-${sev}` },
          el("div", {}, el("p", { class: "alert-title" }, a.title.replace(/`/g, "")), el("p", { class: "muted" }, a.why), el("span", { class: `kind kind-${a.kind}` }, a.kind)),
          btn("Ask about this", () => ask(`About the alert "${a.title.replace(/`/g, "")}" (${a.why}): what does it mean for us and what should we do?`)))))) : el("p", {}, "No alerts. Nothing unusual found."),
    ];
  }

  /* ---- industry updates ---- */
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
      const separated = hi.ci[0] > lo.ci[1];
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
        const t = churn ? `${c.col} = ${c.hi.value} churns ${c.hi.lift.toFixed(1)}× the average; ${c.lo.value} only ${pct(c.lo.rate)}`
          : `${c.col} = ${c.hi.value} converts ${c.hi.lift.toFixed(1)}× the average; ${c.lo.value} only ${pct(c.lo.rate)}`;
        findings.push(churn ? `${c.col} = ${c.hi.value} churns most (${pct(c.hi.rate)} vs ${pct(ov)}).` : `${c.col} = ${c.hi.value} converts best (${pct(c.hi.rate)} vs ${pct(ov)}).`);
        const act = churn ? `Put retention offers in front of ${c.col} = ${c.hi.value} first (${nf.format(c.hi.n)} customers).`
          : `Prioritise ${c.col} = ${top.value} in the next campaign; deprioritise ${bot.value}.`;
        if (n < 2) actions.push(act);
        deck.push(slide(`Finding ${n + 1}`, t, two(rateBars(c.rows.slice(0, 8), ov),
          sowhat(`${Wc} ranges from ${pct(c.lo.rate)} to ${pct(c.hi.rate)} across ${c.col} groups; the ranges don't overlap, so the gap is unlikely to be noise.`, act))));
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
        const v = (p) => (camp ? p[key].toFixed(2) : pct(p[key]));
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
        el("h2", {}, camp ? `What drives return on ad spend` : churn ? `Who churns, and what to do about it` : `Who converts, and where to put the next calls`),
        el("p", {}, `${f.meta.dataset} · ${f.meta.period.label} · ${nf.format(f.meta.rows)} rows`),
        findings[0] ? el("p", { class: "takeaway" }, findings[0]) : null),
      slide("Executive summary", "Three findings, three actions", el("div", { class: "exec" },
        el("div", {}, el("h3", {}, "What we found"), el("ol", {}, findings.slice(0, 3).map((t) => el("li", {}, t)))),
        el("div", {}, el("h3", {}, "What to do"), el("ol", {}, actions.slice(0, 3).map((t) => el("li", {}, t)))))),
      slide("Where we stand", k.conversion_rate ? `${pct(k.conversion_rate.value)} of ${nf.format(k.customers.value)} customers ${churn ? "churned" : "converted"} (${f.meta.period.label})`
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
    const del = btn("Delete", async () => { if (!confirm("Delete this item?")) return; await api(`/api/history/${id}`, { method: "DELETE" }); loadHistory(); go("command"); });
    const meta = `${h.created.replace("T", " ")} · ${h.dataset && h.dataset.name ? `${h.dataset.name} (${nf.format(h.dataset.rows)} rows)` : "no data"}`;
    let body;
    if (h.kind === "briefing") body = el("div", { class: "panel prose", html: A.markdown(h.markdown).replace(/\[fact:([^\]]+)\]/g, (_, id) => `<span class="ws-i" title="${esc(id)}">ⓘ</span>`) });
    else if (h.kind === "plan") body = el("div", { class: "tbl-wrap" }, el("table", { class: "tbl ws-tbl" }, el("thead", {}, el("tr", {}, ["Group", "Contacts", "Expected"].map((x) => el("th", {}, x)))),
      el("tbody", {}, h.plan.rows.map((r) => el("tr", {}, el("td", {}, r.value), el("td", { class: "num" }, nf.format(r.contacts)), el("td", { class: "num" }, nf.format(Math.round(r.expected))))))));
    else {
      body = el("div", { class: "thread hist-thread" });
      for (const t of h.transcript || []) {
        if (t.role === "user") body.append(A.askNode(t.text));
        else if (t.role === "system") body.append(A.sysNode(t.text));
        else if (t.role === "assistant") {
          const turn = el("section", { class: "turn" }, ...(t.events || []).filter((e) => e.type !== "usage" && e.type !== "figure").flatMap(A.nodesFor),
            (t.events || []).some((e) => e.type === "figure") ? el("p", { class: "muted" }, "(Charts from past sessions are not kept.)") : null);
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
  function current() { const m = location.hash.match(/^#\/([\w-]+)(?:\/(\w+))?/); return m ? [m[1], m[2]] : ["command"]; }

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
    const seq = ++renderSeq;
    const [id, arg] = current();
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
    const needsData = !["updates", "history", "connections"].includes(id);
    if (needsData && !f) { page.replaceChildren(head(t[0], t[1], ""), emptyState()); return; }
    const builders = { command: pageCommand, segments: pageSegments, planner: pagePlanner, campaign: pageCampaign, alerts: pageAlerts,
      updates: pageUpdates, connections: pageConnections, present: pagePresent, history: () => pageHistory(arg) };
    try {
      const nodes = await (builders[id] || pageCommand)(f);
      if (seq !== renderSeq) return;   // a newer page was requested meanwhile
      page.replaceChildren(...[nodes].flat(3).filter(Boolean));
      page.scrollTop = 0;
    } catch (e) { page.replaceChildren(el("p", { class: "error-line" }, e.message)); }
  }

  window.addEventListener("hashchange", render);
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
    onData: () => { ws.facts = null; ws.plan = null; ws.planParams = null; render(); },
    onHistory: loadHistory,
  };
  loadHistory();
  render();
})();
