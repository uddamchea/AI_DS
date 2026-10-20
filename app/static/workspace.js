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
    { group: "Intelligence", items: [["briefing", "AI briefing", "✦"], ["updates", "Industry updates", "☰"],
      ["library", "Knowledge library", "⌕"], ["ask", "Ask", "💬"], ["present", "Presentation", "▭"]] },
  ];
  const TITLES = Object.fromEntries(PAGES.flatMap((g) => g.items.map(([id, t]) => [id, [g.group, t]])));
  const ws = { facts: null, factsFor: null, plan: null, planParams: null, briefing: null, history: [] };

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
      head("Overview", "Command center", `${f.meta.dataset} · ${f.meta.period.label}. Every figure is computed from your data; hover ⓘ for its source.`,
        btn("Brief me", () => go("briefing"), "btn btn-primary")),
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
    const intro = head("Overview", "Data model", "How your files fit together. Files that share an ID are joined into one combined table, which every page, the briefing and Ask use by default. Computed from the data; no AI.");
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
      A.showNotice(`Saved: ${d.saved ? d.saved.title : "history is off"}`); loadHistory(); } catch (e) { A.showNotice(e.message); }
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
      f.fatigue && f.fatigue.drop_after ? `- Frequency: cap at ${f.fatigue.drop_after} contacts; results fall sharply after that.` : "",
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
      f.fatigue ? panel("How often to contact", "All customers", fatigueChart(f.fatigue.overall)) : null,
    ];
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

  /* ---- AI briefing ---- */
  function pageBriefing(f) {
    const type = el("select", { "aria-label": "Briefing type" }, [["weekly", "Weekly manager briefing"], ["segments", "Segment deep-dive"], ["plan", "Contact plan rationale"], ["quality", "Data quality report"]]
      .map(([v, l]) => el("option", { value: v, selected: ws.briefType === v }, l)));
    const aud = el("select", { "aria-label": "Audience" }, ["manager", "analyst"].map((v) => el("option", { value: v, selected: (ws.briefAud || "manager") === v }, cap(v))));
    const out = el("div", { class: "brief-out" });
    const gen = async () => {
      ws.briefType = type.value; ws.briefAud = aud.value;
      out.replaceChildren(el("p", { class: "muted" }, "Writing the briefing…"));
      try { ws.briefing = await api(`/api/sessions/${state.sid}/briefing`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ type: type.value, audience: aud.value, dataset: ws.factsFor }) });
        drawBriefing(out, ws.briefing); loadHistory(); } catch (e) { out.replaceChildren(el("p", { class: "error-line" }, e.message)); }
    };
    if (ws.briefing) drawBriefing(out, ws.briefing);
    else out.append(el("p", { class: "muted" }, "Pick a briefing type and click Generate. It takes a few seconds."));
    const follow = el("input", { type: "text", placeholder: "Ask a follow-up, e.g. Why do students convert better?", "aria-label": "Follow-up question" });
    return [
      head("Intelligence · Agentic briefing", "Marketing briefing", "The AI reads the computed facts, alerts, reference library and industry updates, then writes a cited briefing. It explains and retrieves; it never computes a number, and every figure names its source."),
      el("div", { class: "brief" },
        el("div", { class: "panel brief-ctl" }, el("h3", {}, "What do you need?"), el("label", {}, "Briefing type", type), el("label", {}, "Written for", aud),
          el("p", { class: "muted" }, `Uses: facts from ${f.meta.dataset}, ${f.alerts.length} alerts, the IAB/ANA/OpenStax library and industry updates. ${state.health && state.health.mode === "llm" ? "Model: " + state.health.model : "No API key: an offline briefing is built from the same facts."}`),
          btn("Generate briefing", gen, "btn btn-primary"),
          btn("Download .md", () => ws.briefing && download("briefing.md", ws.briefing.markdown.replace(/\[fact:([^\]]+)\]/g, "[$1]")))),
        el("div", {}, out, el("form", { class: "follow", onsubmit: (e) => { e.preventDefault(); if (follow.value.trim()) ask(`Follow-up on the latest briefing (${type.selectedOptions[0].text}): ${follow.value.trim()}`); } },
          follow, el("button", { type: "submit", class: "btn btn-quiet" }, "Ask")))),
    ];
  }

  function drawBriefing(out, b) {
    const f = ws.facts;
    const html = A.markdown(b.markdown).replace(/\[fact:([^\]]+)\]/g, (_, id) => {
      const src = describeFact(f, id);
      return `<span class="ws-i fact" tabindex="0" title="${esc(src)}">ⓘ</span>`;
    });
    out.replaceChildren(el("article", { class: "panel brief-doc" },
      el("div", { class: "brief-meta" }, el("div", {}, el("h3", {}, "Briefing"), el("p", { class: "muted" }, `${f.meta.dataset} · ${f.meta.period.label}`)),
        el("span", { class: "badge" }, b.offline ? "offline template" : b.model)),
      b.error ? el("p", { class: "error-line" }, b.error) : null,
      (b.unverified && b.unverified.length) || (b.bad_refs && b.bad_refs.length) ? el("div", { class: "warn-box" },
        el("b", {}, "Check before sharing: "), `${b.unverified.length} sentence(s) contain numbers not found in the facts`,
        b.bad_refs.length ? `, ${b.bad_refs.length} citation(s) point to nothing` : "", ".",
        el("ul", {}, b.unverified.map((s) => el("li", {}, s)))) : el("p", { class: "ok-line" }, "✓ Every number matches the computed facts."),
      el("div", { class: "prose", html })));
  }

  function describeFact(f, id) {
    const k = f && f.kpis.find((k) => "kpis." + k.id === id);
    if (k) return `${k.label}: ${fmt(k.value, k.format)} · ${k.source}`;
    const m = id.match(/^segments\.([^.]+)\.(.+)$/);
    if (m && f && f.segments[m[1]]) { const r = f.segments[m[1]].find((r) => r.id === m[2]); if (r) return `${r.id}: ${r.rate != null ? pct(r.rate) + " of " + nf.format(r.n) : "ROAS " + (r.roas || 0).toFixed(2)}`; }
    const a = f && f.alerts.find((a) => "alerts." + a.id === id);
    if (a) return `Alert: ${a.title.replace(/`/g, "")}`;
    return `fact: ${id}`;
  }

  /* ---- industry updates ---- */
  async function pageUpdates() {
    const q = new URLSearchParams();
    if (ws.updSource) q.set("source", ws.updSource);
    if (ws.updTopic) q.set("topic", ws.updTopic);
    const d = await api(`/api/updates?${q}`);
    const chips = (list, key) => el("div", { class: "chips" }, btn("All", () => { ws[key] = null; render(); }, ws[key] ? "chip" : "chip on"),
      list.map((v) => btn(v, () => { ws[key] = v; render(); }, ws[key] === v ? "chip on" : "chip")));
    const fetchBtn = btn("Fetch latest", async () => {
      fetchBtn.disabled = true; fetchBtn.textContent = "Fetching… (ANA asks for slow requests)";
      try { const st = await api("/api/updates/sync", { method: "POST" });
        A.showNotice(Object.entries(st).map(([k, v]) => `${k}: ${v.new != null ? v.new + " new" : v.skipped ? "skipped (site doesn't allow automated reading)" : "error"}`).join(" · ")); render(); }
      catch (e) { A.showNotice(e.message); fetchBtn.disabled = false; }
    }, "btn btn-primary");
    return [
      head("Intelligence", "Industry updates", "Dated headlines from IAB, ANA and Marketing Dive. Only the headline, date, link and a short summary are stored. The AI briefing uses the latest five.", fetchBtn),
      el("div", { class: "toolbar" }, el("span", {}, "Source"), chips(d.sources, "updSource")),
      el("div", { class: "toolbar" }, el("span", {}, "Topic"), chips(d.topics, "updTopic")),
      d.items.length ? el("ol", { class: "timeline" }, d.items.map((i) => el("li", {},
        el("time", {}, i.published || "undated"), el("span", { class: `org` }, i.source),
        el("div", {}, el("a", { href: i.url, target: "_blank", rel: "noopener" }, i.title), el("p", { class: "muted" }, i.summary),
          i.topics.length ? el("p", { class: "tags" }, i.topics.map((t) => el("span", { class: "tag" }, t))) : null))))
        : el("p", { class: "muted" }, "No updates yet. Click Fetch latest (needs internet)."),
    ];
  }

  /* ---- knowledge library ---- */
  async function pageLibrary() {
    const st = await api("/api/knowledge");
    const results = el("div", {});
    const qIn = el("input", { type: "search", placeholder: "Search definitions, e.g. viewable impression", "aria-label": "Search the library" });
    const search = async (e) => { e.preventDefault(); const hits = await api(`/api/knowledge/search?q=${encodeURIComponent(qIn.value)}`);
      results.replaceChildren(...(hits.length ? hits.map((h) => el("div", { class: "src" }, el("span", { class: `org org-${h.source_id}` }, h.org),
        el("a", { href: h.url, target: "_blank", rel: "noopener" }, h.title + (h.page ? `, p. ${h.page}` : "")), el("p", { class: "snip" }, h.snippet))) : [el("p", { class: "muted" }, "No matches.")])); };
    return [
      head("Intelligence", "Knowledge library", "The reference shelf the AI cites: IAB, ANA and the OpenStax Principles of Marketing textbook.",
        btn("Update sources", async () => { await api("/api/knowledge/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }); A.showNotice("Updating in the background."); })),
      el("div", { class: "kpis" }, st.sources.map((s) => card(s.short, nf.format(s.docs) + " docs", `${nf.format(s.passages || 0)} passages · last ${s.last_fetched ? s.last_fetched.slice(0, 10) : "never"}`, "t-teal"))),
      el("form", { class: "follow", onsubmit: search }, qIn, el("button", { type: "submit", class: "btn btn-quiet" }, "Search")), results,
      el("p", { class: "muted" }, "To add the OpenStax book: download its PDF in your browser, then run: uv run python -m app.knowledge add-file ~/Downloads/principles-marketing_-_WEB.pdf"),
    ];
  }

  /* ---- presentation ---- */
  function pagePresent(f) {
    const ov = overall(f);
    const segs = Object.entries(f.segments).flatMap(([col, rows]) => rows.filter((r) => !r.small && r.lift != null).map((r) => ({ ...r, col }))).sort((a, b) => b.lift - a.lift);
    const slides = [
      el("div", { class: "slide title" }, el("p", { class: "ws-eyebrow" }, "Marketing review"), el("h2", {}, f.meta.dataset), el("p", {}, f.meta.period.label)),
      el("div", { class: "slide" }, el("h2", {}, "Headline numbers"), kpiCards(f)),
      f.trend ? el("div", { class: "slide" }, el("h2", {}, "Trend"), trendChart(f.trend.points, f.meta.kind === "campaign_performance" ? "roas" : "rate")) : null,
      segs.length ? el("div", { class: "slide" }, el("h2", {}, "Best and worst groups"), rateBars([...segs.slice(0, 4), ...segs.slice(-3)].map((r) => ({ ...r, value: `${r.col}=${r.value}` })), ov)) : null,
      ws.plan ? el("div", { class: "slide" }, el("h2", {}, "Contact plan (draft)"), stacked(ws.plan.rows, ws.plan.pool, ws.plan.reserve),
        el("p", {}, `Expected ${word()}s: ${nf.format(Math.round(ws.plan.expected))} (${ws.plan.vs_even != null ? (ws.plan.vs_even >= 0 ? "+" : "") + pct(ws.plan.vs_even, 0) : ""} vs even split)`)) : null,
      ws.briefing ? el("div", { class: "slide prose", html: A.markdown(ws.briefing.markdown.split(/\n## /).find((s) => s.startsWith("Recommended")) ? "## " + ws.briefing.markdown.split(/\n## /).find((s) => s.startsWith("Recommended")) : "").replace(/\[fact:[^\]]+\]/g, "") }) : null,
      el("div", { class: "slide" }, el("h2", {}, "Alerts"), el("ul", { class: "attn" }, f.alerts.slice(0, 5).map((a) => el("li", {}, sevTag(a.severity), " ", a.title.replace(/`/g, ""))))),
    ].filter(Boolean);
    ws.slide = Math.min(ws.slide || 0, slides.length - 1);
    const holder = el("div", { class: "deck" }, slides[ws.slide]);
    const nav = (d) => { ws.slide = Math.max(0, Math.min(slides.length - 1, ws.slide + d)); holder.replaceChildren(slides[ws.slide]); count.textContent = `${ws.slide + 1} / ${slides.length}`; };
    const count = el("span", {}, `${ws.slide + 1} / ${slides.length}`);
    ws.keyNav = nav;
    return [head("Intelligence", "Presentation", "Slides for the weekly meeting, built from this workspace. Use ← → to move; Print saves a PDF.",
      btn("Print / PDF", () => window.print())), holder, el("div", { class: "deck-nav" }, btn("← Back", () => nav(-1)), count, btn("Next →", () => nav(1)))];
  }

  /* ---- history ---- */
  async function loadHistory() {
    try { const d = await api("/api/history"); ws.history = d.items; } catch (_) { ws.history = []; }
    const host = $("#ws-history");
    host.replaceChildren();
    if (!ws.history.length) return;
    host.append(el("p", { class: "nav-group" }, "History"), el("ul", { class: "hist" }, ws.history.slice(0, 12).map((h) =>
      el("li", {}, el("a", { href: `#/history/${h.id}`, title: `${h.title} · ${h.created}` }, el("span", { class: `hk hk-${h.kind}` }, h.kind), h.title)))));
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
        ws.active = e.target.value; ws.plan = ws.planParams = ws.briefing = null; render(); } },
        state.datasets.map((d) => el("option", { value: d.name, selected: d.name === activeDataset().name }, d.name)));
      b.replaceChildren(pick, ` · ${f.meta.period.label}`);
    } else if (f) b.textContent = `${f.meta.dataset} · ${f.meta.period.label}`;
    renderNav();
    const needsData = !["updates", "library", "history", "connections"].includes(id);
    if (needsData && !f) { page.replaceChildren(head(t[0], t[1], ""), emptyState()); return; }
    const builders = { command: pageCommand, segments: pageSegments, planner: pagePlanner, campaign: pageCampaign, alerts: pageAlerts,
      briefing: pageBriefing, updates: pageUpdates, connections: pageConnections, library: pageLibrary, present: pagePresent, history: () => pageHistory(arg) };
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
    onData: () => { ws.facts = null; ws.plan = null; ws.planParams = null; ws.briefing = null; render(); },
    onHistory: loadHistory,
  };
  loadHistory();
  render();
})();
