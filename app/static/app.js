/* Backstory front-end: no build step, no dependencies. */
(() => {
  "use strict";
  const { markdown, highlight } = window.DSText;

  const $ = (sel) => document.querySelector(sel);
  const thread = $("#thread");
  const scroller = $("#scroller");
  const input = $("#input");
  const sendBtn = $("#send");
  const fileInput = $("#file-input");
  const addFileBtn = $("#add-file");
  const rail = $("#rail");
  const nf = new Intl.NumberFormat(undefined, { maximumFractionDigits: 4 });

  const state = { usage: null, sid: null, datasets: [], samples: [], health: null, busy: false, stick: true };

  /* ---------- tiny DOM helper ---------- */
  function el(tag, props = {}, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (v == null || v === false) continue;
      if (k === "class") n.className = v;
      else if (k === "html") n.innerHTML = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) if (kid != null && kid !== false) n.append(kid);
    return n;
  }

  /* ---------- API ---------- */
  async function api(path, opts) {
    const res = await fetch(path, opts);
    let data = null;
    try { data = await res.json(); } catch (_) { /* non-JSON body */ }
    if (!res.ok) throw new Error((data && data.detail) || `${res.status} ${res.statusText}`);
    return data;
  }

  let noticeTimer = null;
  function showNotice(message, kind = "error") {
    const box = $("#notice");
    box.textContent = message;
    box.classList.toggle("info", kind === "info");
    box.hidden = false;
    clearTimeout(noticeTimer);
    noticeTimer = setTimeout(() => { box.hidden = true; }, 9000);
  }

  /* ---------- scrolling ---------- */
  function nearBottom() {
    return scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 180;
  }
  function toBottom() {
    scroller.scrollTo({ top: scroller.scrollHeight, behavior: "instant" });
  }

  /* ---------- node builders ---------- */
  const proseNode = (text) => el("div", { class: "prose", html: markdown(text) });
  const askNode = (text) => el("div", { class: "ask-row" }, el("div", { class: "ask" }, el("span", { class: "who" }, "You"), el("div", {}, text)));
  const sysNode = (text) => el("p", { class: "sysline" }, text.replace(" x ", " × "));
  const errorNode = (text) => el("div", { class: "error-line", role: "alert" }, text);

  function statusNode(text) {
    return el("div", { class: "status" }, el("span", { class: "dot", "aria-hidden": "true" }),
      el("span", { class: "status-text" }, text));
  }

  function stepNode(ev) {
    const secs = ev.duration != null ? ` · ${Number(ev.duration).toFixed(1)} s` : "";
    const copy = el("button", { type: "button", class: "link" }, "Copy code");
    copy.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(ev.code); copy.textContent = "Copied"; }
      catch (_) { copy.textContent = "Copy failed"; }
      setTimeout(() => { copy.textContent = "Copy code"; }, 1500);
    });
    const body = el("div", { class: "step-body" },
      el("div", { class: "step-head" }, el("span", {}, "Python code"), copy),
      el("pre", { class: "codeblock", html: `<code>${highlight(ev.code || "")}</code>` }),
      ev.note ? el("p", { class: "step-note" }, ev.note) : null,
      ev.stdout && ev.stdout.trim() ? el("pre", { class: "out" }, ev.stdout) : null,
      ev.error ? el("pre", { class: "err" }, ev.error) : null);
    return el("details", { class: "step" + (ev.ok ? "" : " failed") },
      el("summary", {}, ev.ok ? `Analysis step${secs}` : "This step hit an error"), body);
  }

  function cellNode(v) {
    if (v === null || v === undefined) return el("td", { class: "null" }, "–");
    if (typeof v === "number") return el("td", { class: "num" }, nf.format(v));
    if (typeof v === "boolean") return el("td", {}, v ? "true" : "false");
    return el("td", {}, String(v).replace(/T00:00:00(\.0+)?Z?$/, ""));
  }

  function tableNode(t) {
    const head = el("thead", {}, el("tr", {}, t.columns.map((c) => el("th", { scope: "col" }, c))));
    const body = el("tbody", {}, t.rows.map((r) => el("tr", {}, r.map(cellNode))));
    const wrap = el("div", {
      class: "tbl-wrap", tabindex: "0", role: "region", "aria-label": t.title || "Table",
    }, el("table", { class: "tbl" }, head, body));
    const note = t.total_rows > t.rows.length
      ? el("p", { class: "tbl-note" }, `Showing the first ${nf.format(t.rows.length)} of ${nf.format(t.total_rows)} rows.`)
      : null;
    return el("div", { class: "table-block" },
      t.title ? el("p", { class: "tbl-title" }, t.title) : null, wrap, note);
  }

  function figureNode(ev) {
    const img = el("img", {
      src: ev.url, alt: `Figure ${ev.n}: chart from the analysis`, loading: "lazy",
    });
    img.addEventListener("load", () => { if (state.stick) toBottom(); });
    return el("figure", { class: "figure", id: `fig-${ev.n}` },
      el("a", { href: ev.url, target: "_blank", rel: "noopener" }, img),
      el("figcaption", {}, el("span", { class: "fig-n" }, `Fig. ${ev.n}`),
        el("a", { class: "link", href: `${ev.url}?download=1` }, "Save image")));
  }

  function sourcesNode(ev) {
    const hits = ev.results || [];
    if (!hits.length) {
      return el("p", { class: "sources-empty" }, ev.library_docs
        ? "No matching IAB, ANA or OpenStax passage was found. Definitions in this answer come from general knowledge."
        : "The IAB/ANA/OpenStax reference library is empty, so this answer is not grounded in their material. Click \u201cUpdate sources\u201d in the sidebar.");
    }
    const orgs = [...new Set(hits.map((r) => r.org))].join(" and ");
    const n = `${hits.length} passage${hits.length > 1 ? "s" : ""}`;
    return el("details", { class: "sources" },
      el("summary", {}, ev.auto ? `Sources consulted: ${orgs} (${n})` : `Looked up in ${orgs}: \u201c${ev.query}\u201d (${n})`),
      el("div", { class: "sources-body" }, hits.map((r) => el("div", { class: "src" },
        el("span", { class: `org org-${r.source_id}` }, r.org),
        el("a", { href: r.url, target: "_blank", rel: "noopener" }, r.title + (r.page ? `, p. ${r.page}` : "")),
        el("p", { class: "snip" }, r.snippet)))));
  }

  const fileNode = (ev) =>
    el("div", { class: "files" }, el("a", { class: "file-link", href: ev.url, download: ev.name }, `Download ${ev.name}`));

  function nodesFor(ev) {
    switch (ev.type) {
      case "text": return [proseNode(ev.text)];
      case "step": return [stepNode(ev)];
      case "table": return [tableNode(ev)];
      case "figure": return [figureNode(ev)];
      case "file": return [fileNode(ev)];
      case "sources": return [sourcesNode(ev)];
      case "usage": renderUsage(ev); return [];
      case "error": return [errorNode(ev.text)];
      default: return [];
    }
  }


  /* ---------- insight card: answer, key numbers, evidence, caveats, next questions ----------
     Restructures a finished turn whose final text follows the prompt's answer format
     (Amplitude-style: concise answer, supporting evidence, follow-ups). Older answers are left as they are. */
  function sectionsOf(prose) {
    const out = { _rest: [] };
    let cur = "_rest";
    for (const n of [...prose.children]) {
      if (/^H[2-4]$/.test(n.tagName)) { cur = n.textContent.trim().toLowerCase().replace(/[’‘]/g, "'"); out[cur] = []; continue; }
      out[cur].push(n);
    }
    return out;
  }

  // "Label: value (comparison)". The value shown big is the first figure only; any extra words become a caption.
  const FIGURE = /(?:\b[A-Z]{2,5}\s)?[-+]?[$€£]?\d(?:[\d,.]*\d)?\s*(?:%|[kKmMbB]\b|x\b|×)?/;
  function tileNode(text) {
    const m = text.match(/^(.+?):\s*(.+?)(?:\s*\(([^()]*)\))?\s*$/);
    if (!m || !FIGURE.test(m[2])) return null;
    const fig = m[2].match(FIGURE)[0].trim();
    const rest = m[2].replace(fig, "").replace(/^[\s,;:–-]+|[\s,;:–-]+$/g, "").replace(/^(and|with|on)\s+/i, "");
    const cmp = [rest, m[3] || ""].filter(Boolean).join(" · ");
    const dir = /\b(up|higher|more|above|increase|\+)/i.test(cmp) ? "up" : /\b(down|lower|less|below|decrease|-\d)/i.test(cmp) ? "down" : "";
    return el("div", { class: "tile" }, el("p", { class: "tile-label" }, m[1]), el("p", { class: "tile-value" }, fig),
      cmp ? el("p", { class: `tile-cmp ${dir}` }, (dir === "up" ? "▲ " : dir === "down" ? "▼ " : "") + cmp) : null);
  }

  // Answers that don't follow the structure (cut off, older chats): still a card, technical bits folded.
  function plainCard(turn, prose) {
    if (!prose) return;
    turn.dataset.formatted = "1";
    const card = el("article", { class: "insight" }, el("span", { class: "who" }, "Backstory"));
    const figs = [...turn.querySelectorAll(":scope > .figure")];
    if (figs.length) card.append(el("div", { class: "evidence" }, figs[0]));
    const sec = sectionsOf(prose);
    card.append(el("div", { class: "prose" }, sec._rest));
    for (const [k, v] of Object.entries(sec)) {
      if (k === "_rest" || !v.length) continue;
      card.append(el("div", { class: "prose" }, el("h4", {}, k.charAt(0).toUpperCase() + k.slice(1)), v));
    }
    const tech = el("details", { class: "tech" }, el("summary", {}, "Technical details"), ...figs.slice(1),
      ...turn.querySelectorAll(":scope > .table-block"));
    const how = turn.querySelector(":scope > .how");
    if (how) tech.append(how);
    tech.append(...turn.querySelectorAll(":scope > .sources, :scope > .sources-empty"));
    prose.replaceWith(card);
    const extras = [...turn.querySelectorAll(":scope > .prose")];   // earlier text parts, in order, after the label
    if (extras.length) card.firstChild.after(...extras);
    if (tech.children.length > 1) card.append(tech);
  }

  function formatTurn(turn) {
    if (turn.dataset.formatted) return;
    const steps = [...turn.querySelectorAll(":scope > .step")];
    if (steps.length) {
      const how = el("details", { class: "how" }, el("summary", {}, `How this was calculated (${steps.length} step${steps.length > 1 ? "s" : ""})`));
      steps[0].before(how);
      how.append(...steps);
    }
    const proses = [...turn.querySelectorAll(":scope > .prose")];
    const prose = proses[proses.length - 1];
    const first = prose && prose.firstElementChild;
    const label = first && first.tagName === "P" && first.firstElementChild && first.firstElementChild.tagName === "STRONG"
      && /^answer:?$/i.test(first.firstElementChild.textContent.trim()) ? first.firstElementChild : null;
    // The same card for every structured answer: the "Answer:" label is optional, so an answer that skips it
    // still gets its highlighted parts (senior read, what to do next, keep in mind, build the skill).
    const STRUCTURED = ["key numbers", "what this means for you", "what to do next", "keep in mind", "the senior analyst's read",
      "senior analyst's read", "build the skill", "next questions", "recommendations", "caveats"];
    const peek = prose ? sectionsOf(prose) : null;
    if (!label && !(peek && STRUCTURED.some((k) => k in peek))) { plainCard(turn, prose); return; }
    turn.dataset.formatted = "1";
    const card = el("article", { class: "insight" }, el("span", { class: "who" }, "Backstory"));
    if (label) {
      label.remove();
      card.append(el("div", { class: "insight-answer" }, ...first.childNodes));
      first.remove();
    } else if (first && first.tagName === "P") {   // no label: the opening paragraph is the answer
      card.append(el("div", { class: "insight-answer" }, ...first.childNodes));
      first.remove();
    }
    const sec = sectionsOf(prose);
    const nums = (sec["key numbers"] || []).flatMap((n) => [...n.querySelectorAll("li")]);
    const tiles = [], loose = [];
    for (const li of nums) { const t = tiles.length < 4 && tileNode(li.textContent.trim()); if (t) tiles.push(t); else loose.push(li); }
    if (tiles.length) card.append(el("div", { class: "tiles" }, tiles));
    if (loose.length) card.append(el("ul", { class: "prose loose" }, loose));
    // Plain view first: one chart as evidence, meaning, actions, cautions. Tables, stats and method go in "Technical details".
    const figs = [...turn.querySelectorAll(":scope > .figure")];
    const tables = [...turn.querySelectorAll(":scope > .table-block")];
    const files = [...turn.querySelectorAll(":scope > .files")];
    if (figs.length) card.append(el("div", { class: "evidence" }, figs[0]));
    const meaning = [...(sec["what this means for you"] || []), ...(sec["what it means"] || []), ...sec._rest];
    if (meaning.length) card.append(el("div", { class: "prose" }, el("h4", {}, "What this means for you"), meaning));
    const read = [...(sec["the senior analyst's read"] || []), ...(sec["senior analyst's read"] || [])];
    if (read.length) card.append(el("div", { class: "senior-read" }, el("span", { class: "senior-label" }, "The senior analyst's read"), read));
    const todo = [...(sec["what to do next"] || []), ...(sec["recommendations"] || [])];
    if (todo.length) card.append(el("div", { class: "todo" }, el("span", { class: "todo-label" }, "What to do next"), todo));
    const known = ["_rest", "key numbers", "what this means for you", "what it means", "what to do next", "recommendations",
      "keep in mind", "caveats", "next questions", "technical details", "the senior analyst's read", "senior analyst's read", "build the skill"];
    const extra = Object.entries(sec).filter(([k, v]) => !known.includes(k) && v.length);
    const careful = [...(sec["keep in mind"] || []), ...(sec.caveats || [])];
    if (careful.length) card.append(el("div", { class: "caveats" }, el("span", { class: "caveats-label" }, "Keep in mind"), careful));
    if (files.length) card.append(...files);
    const skill = sec["build the skill"] || [];
    if (skill.length) card.append(el("details", { class: "skill" }, el("summary", {}, "Build the skill: how to do this yourself"), el("div", { class: "prose" }, skill)));
    const tech = [...(sec["technical details"] || []), ...extra.flatMap(([k, v]) => [el("h4", {}, k.charAt(0).toUpperCase() + k.slice(1)), ...v])];
    const techBox = el("details", { class: "tech" }, el("summary", {}, "Technical details"),
      tech.length ? el("div", { class: "prose" }, tech) : null, ...figs.slice(1), ...tables);
    const qs = (sec["next questions"] || []).flatMap((n) => [...n.querySelectorAll("li")].map((li) => li.textContent.trim())).filter(Boolean);
    prose.replaceWith(card);
    if (qs.length) turn.append(el("div", { class: "next-qs" }, el("span", {}, "Ask next"),
      qs.slice(0, 3).map((q) => el("button", { type: "button", class: "chip", onclick: () => send(q) }, q))));
    const how = turn.querySelector(":scope > .how");
    if (how) techBox.append(how);   // the code steps
    techBox.append(...turn.querySelectorAll(":scope > .sources, :scope > .sources-empty"));
    if (techBox.children.length > 1) card.append(techBox);
  }

  /* ---------- rail (data dictionary) ---------- */
  const KIND_GLYPH = { numeric: "#", categorical: "Aa", datetime: "dt", boolean: "T/F", id: "id", text: "¶", empty: "–" };

  function insertText(text) {
    const start = input.selectionStart ?? input.value.length;
    const end = input.selectionEnd ?? input.value.length;
    const pad = start > 0 && !/\s$/.test(input.value.slice(0, start)) ? " " : "";
    input.setRangeText(pad + text, start, end, "end");
    input.focus();
    autosize();
    closeRail();
  }

  function renderRail() {
    const host = $("#datasets");
    host.replaceChildren();
    if (!state.datasets.length) {
      host.append(el("p", { class: "rail-empty" }, "No data yet. Add a file, or drop one anywhere on the page."));
      return;
    }
    state.datasets.forEach((d, i) => {
      const bits = [`${nf.format(d.rows)} rows × ${d.cols} columns`];
      if (d.missing_cells) bits.push(`${nf.format(d.missing_cells)} missing cells`);
      if (d.duplicates) bits.push(`${nf.format(d.duplicates)} duplicate rows`);
      const list = el("ul", { class: "cols" }, d.columns.map((c) => {
        const detail = `${c.kind}, ${nf.format(c.unique)} unique` + (c.missing ? `, ${c.missing_pct}% missing` : "");
        return el("li", {}, el("button", {
          type: "button", class: "col", title: detail, "aria-label": `Add column ${c.name} (${detail})`,
          onclick: () => insertText(c.name),
        }, el("span", { class: "col-kind", "aria-hidden": "true" }, KIND_GLYPH[c.kind] || "?"),
          el("span", { class: "col-name" }, c.name),
          c.missing ? el("span", { class: "col-miss" }, c.missing_pct < 1 ? "<1%" : `${Math.round(c.missing_pct)}%`) : null));
      }));
      const tools = d.combined ? el("span", { class: "ds-tools muted", title: "Built from your related files" }, "auto")
        : el("span", { class: "ds-tools" },
          el("button", { type: "button", class: "ds-btn", title: `Replace ${d.filename} with another file`, "aria-label": `Replace ${d.name}`,
            onclick: (e) => { e.preventDefault(); state.replaceTarget = d.name; fileInput.click(); } }, "↻"),
          el("button", { type: "button", class: "ds-btn", title: `Remove ${d.filename}`, "aria-label": `Remove ${d.name}`,
            onclick: (e) => { e.preventDefault(); removeDataset(d); } }, "×"));
      host.append(el("details", { class: "ds", open: i === state.datasets.length - 1 }, el("summary", {},
        el("span", { class: "ds-name" }, d.name, tools), el("span", { class: "ds-meta" }, bits.join(" · "))), list));
    });
  }

  function renderMode() {
    const h = state.health;
    if (!h) return;
    $("#model-pill").textContent = h.mode === "llm" ? (h.model || "AI").replace(/^claude-/, "Claude ").replace(/-(\d+)-(\d+)$/, " $1.$2") : "Offline mode";
    $("#mode").textContent = h.mode === "llm"
      ? `Model: ${h.model} (${h.budget.preset} budget). Code runs on this computer; the model receives column summaries, a few sample rows and your results.`
      : "Offline mode: built-in analyses only, and nothing leaves this computer. Add ANTHROPIC_API_KEY to .env for free-form questions.";
  }

  /* ---------- reference library (IAB / ANA) ---------- */
  let libraryTimer = null;

  function renderLibrary(st) {
    const box = $("#library");
    if (!st || st.domain !== "marketing" || box.dataset.ui === "off") { box.hidden = true; return; }   // library runs in the background only
    const parts = st.sources.map((s) => `${s.short} ${nf.format(s.docs)}`).join(" · ");
    const sync = st.sync || {};
    $("#library-text").textContent = sync.running
      ? `Reference library: updating… (${parts} documents)`
      : st.docs ? `Reference library: ${parts} documents` : "Reference library: empty";
    $("#library-sync").disabled = !!sync.running;
    $("#library-sync").title = st.sources.map((s) => `${s.name}: ${s.domains.join(", ")}`).join("\n");
    box.hidden = false;
    clearTimeout(libraryTimer);
    if (sync.running) libraryTimer = setTimeout(refreshLibrary, 3000);
  }

  async function refreshLibrary() {
    try { renderLibrary(await api("/api/knowledge")); } catch (_) { /* optional panel */ }
  }

  $("#library-sync").addEventListener("click", async () => {
    try { renderLibrary(await api("/api/knowledge/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })); }
    catch (e) { showNotice(e.message); }
  });

  /* ---------- token usage ---------- */
  const compact = (n) => (n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e3 ? (n / 1e3).toFixed(n >= 1e4 ? 0 : 1) + "k" : String(n));

  function renderUsage(ev) {
    const box = $("#usage");
    if (!ev || !state.health || state.health.mode !== "llm") { box.hidden = true; return; }
    state.usage = ev;
    const used = ev.session_tokens, cap = ev.budget;
    const saved = ev.session.cache_read || 0;
    let text = `AI usage: ${compact(used)}${cap ? ` of ${compact(cap)}` : ""} tokens`;
    if (saved) text += `, ${compact(saved)} read from cache`;
    if (ev.session.offline_turns) text += `, ${ev.session.offline_turns} free answer${ev.session.offline_turns > 1 ? "s" : ""}`;
    $("#usage-text").textContent = text;
    const meter = $("#usage-meter");
    meter.hidden = !cap;
    $("#usage-bar").style.width = cap ? Math.min(100, (used / cap) * 100) + "%" : "0";
    meter.classList.toggle("warn", !!cap && used / cap > 0.8);
    box.hidden = false;
  }

  /* ---------- empty state ---------- */
  function removeEmpty() {
    const e = $("#empty");
    if (e) e.remove();
  }

  const CAPS = [
    ["upload", "Upload data", "CSV, Excel, JSON or Parquet files to get started.", "M12 16V4M6 10l6-6 6 6M4 20h16"],
    ["explore", "Explore data", "Find key patterns and customer insights.", "M5 20V10M12 20V4M19 20v-7"],
    ["visualize", "Visualize data", "Create charts of the trends and groups that matter.", "M12 3v9h9A9 9 0 1112 3z"],
    ["predict", "Predict trends", "Build models to forecast and spot opportunities.", "M3 17l6-6 4 4 8-8M15 7h6v6"],
    ["insights", "Get AI insights", "Turn the analysis into marketing recommendations.", "M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8zM19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"],
  ];
  const CAP_PROMPTS = {
    explore: "Give me an overview of this data: key patterns, data quality issues and the most interesting customer groups.",
    visualize: "Create the 3 most useful charts for a marketing manager from this data and explain each in one line.",
    predict: "Build a model to predict the main outcome in this data, show which factors matter most and how accurate it is.",
    insights: "Give me 3 concrete marketing recommendations based on this data, each with the evidence behind it.",
  };
  const GENERIC_QS = ["What are the key trends in this dataset?", "Which marketing channels perform best?", "Which customer segments spend the most?",
    "Build a model to predict customer churn", "Create a chart of results by channel", "Give me 3 recommendations based on this data",
    "Where are we wasting budget?", "Which customers should we contact first?", "How has performance changed over time?",
    "What is our cost per acquisition by channel?", "Which groups respond best to campaigns?", "Are there data quality issues I should know about?"];
  let qOffset = 0;

  function renderEmpty() {
    removeEmpty();
    const has = state.datasets.length > 0;
    const d = has ? (state.datasets.find((x) => x.combined) || state.datasets[state.datasets.length - 1]) : null;
    const ask = (q) => (has ? send(q) : (input.value = q, autosize(), input.focus()));
    const icon = (path) => el("span", { class: "cap-ico", html: `<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="${path}"/></svg>` });
    const cards = el("div", { class: "caps" }, CAPS.map(([id, title, text, path]) => el("button", { type: "button", class: "cap",
      onclick: () => (id === "upload" || !has ? fileInput.click() : send(CAP_PROMPTS[id])) }, icon(path), el("b", {}, title), el("span", {}, text))));
    const pool = [...(d ? d.suggestions : []), ...GENERIC_QS].filter((q, k, a) => a.indexOf(q) === k);
    const grid = el("div", { class: "try-grid" });
    const fill = () => grid.replaceChildren(...Array.from({ length: 6 }, (_, k) => pool[(qOffset + k) % pool.length]).map((q) =>
      el("button", { type: "button", class: "try", onclick: () => ask(q) }, el("span", {}, q), el("span", { class: "chev", "aria-hidden": "true" }, "›"))));
    fill();
    const wrap = el("div", { class: "hero", id: "empty" },
      el("h2", { class: "hero-title" }, "Hi, I'm ", el("span", { class: "hero-name" }, "Backstory"), "."),
      el("p", { class: "hero-sub" }, has ? `${d.name}: ${nf.format(d.rows)} rows and ${d.cols} columns loaded. Ask a question, or start from a card below.`
        : "Upload your data, ask a question, and get marketing insights: from exploring and charting the data to predictive models and recommendations."),
      cards,
      el("div", { class: "try-head" }, el("h3", {}, "Try asking…"),
        el("button", { type: "button", class: "link refresh", onclick: () => { qOffset = (qOffset + 6) % pool.length; fill(); } }, "↻ Refresh")),
      grid,
      has ? null : el("div", { class: "empty-actions samples" }, el("span", { class: "muted" }, "No data handy? "),
        state.samples.map((s) => el("button", { type: "button", class: "link", onclick: () => loadSample(s.name) }, `try the ${s.label} sample`))));
    thread.append(wrap);
  }

  // New chat: the current one is already saved under History.
  async function newChat() {
    if (!state.sid || state.busy) return;
    try { await api(`/api/sessions/${state.sid}/chat`, { method: "DELETE" }); renderTranscript([]); input.focus(); }
    catch (e) { showNotice(e.message); }
  }

  function addSystemLine(text) {
    const node = sysNode(text);
    const empty = $("#empty");
    if (empty) thread.insertBefore(node, empty); else thread.append(node);
  }

  function renderTranscript(items) {
    thread.replaceChildren();
    for (const t of items) {
      if (t.role === "user") thread.append(askNode(t.text));
      else if (t.role === "system") thread.append(sysNode(t.text));
      else if (t.role === "assistant") {
        const turn = el("section", { class: "turn" });
        for (const ev of t.events || []) turn.append(...nodesFor(ev));
        thread.append(turn);
        formatTurn(turn);
      }
    }
    if (!items.some((t) => t.role === "user")) renderEmpty();
    state.stick = true;
    toBottom();
  }

  /* ---------- uploads ---------- */
  function applyDatasets(data) {
    const before = new Set(state.datasets.map((d) => d.name));
    state.datasets = data.datasets;
    renderRail();
    removeEmpty();
    for (const d of state.datasets) {
      if (!before.has(d.name)) addSystemLine(`Loaded ${d.name}: ${nf.format(d.rows)} rows x ${d.cols} columns from ${d.filename}`);
    }
    if (!thread.querySelector(".ask")) renderEmpty();
    for (const msg of data.errors || []) showNotice(msg);
    state.stick = true;
    toBottom();
    if (window.DSWorkspace) window.DSWorkspace.onData();
  }

  async function removeDataset(d) {
    if (!confirm(`Remove ${d.filename} from this session? Pages and the chat stop using it.`)) return;
    try {
      const r = await api(`/api/sessions/${state.sid}/datasets/${encodeURIComponent(d.name)}`, { method: "DELETE" });
      state.datasets = r.datasets;
      renderRail();
      addSystemLine(`Removed ${d.name} (${d.filename})`);
      if (!state.datasets.length) renderTranscript([]);
      else if (!thread.querySelector(".ask")) renderEmpty();   // refresh the greeting's "what is loaded"
      showNotice(`Removed ${d.filename}.`, "info");
      if (window.DSWorkspace) window.DSWorkspace.onData();
    } catch (e) { showNotice(e.message); }
  }

  async function uploadFiles(files) {
    if (!files.length || !state.sid) return;
    let replace = state.replaceTarget || null;
    state.replaceTarget = null;
    if (!replace) {   // same file name as one already loaded: replace it, or keep both?
      const clash = files.filter((f) => state.datasets.some((d) => !d.combined && d.filename === f.name)).map((f) => f.name);
      if (clash.length && confirm(`${clash.join(", ")} is already loaded. Replace it with the new upload?\n(Cancel keeps both.)`)) replace = "same";
    }
    const form = new FormData();
    for (const f of files) form.append("files", f);
    addFileBtn.disabled = true;
    $("#composer-add").disabled = true;
    addFileBtn.textContent = "Uploading and linking…";
    showNotice(`Uploading ${files.length > 1 ? files.length + " files" : files[0].name} and linking it to your other files… large files can take up to a minute.`, "info");
    try {
      const data = await api(`/api/sessions/${state.sid}/upload${replace ? `?replace=${encodeURIComponent(replace)}` : ""}`, { method: "POST", body: form });
      applyDatasets(data);
      if (replace) addSystemLine(`Replaced ${replace === "same" ? files.map((f) => f.name).join(", ") : replace} with ${files.map((f) => f.name).join(", ")}`);
      const comb = data.datasets.find((d) => d.combined);
      showNotice(`Loaded ${files.map((f) => f.name).join(", ")}.` + (comb ? ` Related files are joined into "combined" (${nf.format(comb.rows)} rows).` : ""), "info");
    } catch (e) {
      showNotice(`Upload failed: ${e.message}`);
    } finally {
      addFileBtn.disabled = false;
      $("#composer-add").disabled = false;
      addFileBtn.textContent = "Add a data file";
      fileInput.value = "";
    }
  }

  async function loadSample(name) {
    try {
      applyDatasets(await api(`/api/sessions/${state.sid}/samples/${name}`, { method: "POST" }));
    } catch (e) {
      showNotice(`Could not load the sample: ${e.message}`);
    }
  }

  /* ---------- chat ---------- */
  function setBusy(b) {
    state.busy = b;
    sendBtn.disabled = b;
    sendBtn.classList.toggle("busy", b);
  }

  async function send(text) {
    text = (text || "").trim();
    if (!text || state.busy || !state.sid) return;
    setBusy(true);
    removeEmpty();
    thread.append(askNode(text));
    const turn = el("section", { class: "turn" });
    const status = statusNode("Thinking…");
    turn.append(status);
    thread.append(turn);
    state.stick = true;
    toBottom();

    const handle = (ev) => {
      if (ev.type === "status") { status.querySelector(".status-text").textContent = ev.text; return; }
      if (ev.type === "done") return;
      state.stick = nearBottom();
      for (const n of nodesFor(ev)) turn.insertBefore(n, status);
      if (state.stick) toBottom();
    };

    try {
      const res = await fetch(`/api/sessions/${state.sid}/chat`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message: text }),
      });
      if (!res.ok) {
        let detail = res.statusText;
        try { detail = (await res.json()).detail || detail; } catch (_) { /* ignore */ }
        throw new Error(detail);
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        let nl;
        while ((nl = buf.indexOf("\n")) >= 0) {
          const line = buf.slice(0, nl).trim();
          buf = buf.slice(nl + 1);
          if (line) handle(JSON.parse(line));
        }
      }
    } catch (e) {
      turn.insertBefore(errorNode(`Something went wrong: ${e.message}`), status);
    } finally {
      status.remove();
      formatTurn(turn);
      setBusy(false);
      input.focus();
      if (window.DSWorkspace) window.DSWorkspace.onHistory();
    }
  }

  /* ---------- composer ---------- */
  function autosize() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 200) + "px";
  }
  input.addEventListener("input", autosize);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      $("#composer").requestSubmit();
    }
  });
  $("#composer").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = input.value;
    if (!text.trim() || state.busy) return;
    input.value = "";
    autosize();
    send(text);
  });

  /* ---------- rail, drag and drop ---------- */
  function closeRail() {
    rail.classList.remove("open");
    $("#toggle-rail").setAttribute("aria-expanded", "false");
  }
  $("#toggle-rail").addEventListener("click", () => {
    const open = rail.classList.toggle("open");
    $("#toggle-rail").setAttribute("aria-expanded", String(open));
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeRail(); });
  $(".stage").addEventListener("click", (e) => {
    if (rail.classList.contains("open") && !e.target.closest("#toggle-rail")) closeRail();
  });

  addFileBtn.addEventListener("click", () => fileInput.click());
  $("#composer-add").addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", () => uploadFiles([...fileInput.files]));
  fileInput.addEventListener("cancel", () => { state.replaceTarget = null; });   // picker closed without a file

  const veil = $("#dropveil");
  let depth = 0;
  const hasFiles = (e) => [...((e.dataTransfer && e.dataTransfer.types) || [])].includes("Files");
  window.addEventListener("dragenter", (e) => { if (hasFiles(e)) { e.preventDefault(); depth++; veil.hidden = false; } });
  window.addEventListener("dragover", (e) => { if (hasFiles(e)) e.preventDefault(); });
  window.addEventListener("dragleave", (e) => {
    if (!hasFiles(e)) return;
    depth = Math.max(0, depth - 1);
    if (!depth) veil.hidden = true;
  });
  window.addEventListener("drop", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    depth = 0;
    veil.hidden = true;
    uploadFiles([...e.dataTransfer.files]);
  });

  $("#clear-chat").addEventListener("click", async () => {
    if (!state.sid || !confirm("Clear this conversation? Your loaded data stays.")) return;
    try {
      await api(`/api/sessions/${state.sid}/chat`, { method: "DELETE" });
      renderTranscript([]);
    } catch (e) { showNotice(e.message); }
  });

  $("#new-session").addEventListener("click", async () => {
    if (!confirm("Start a new session? The current data and conversation will be closed.")) return;
    try { await startSession(); } catch (e) { showNotice(e.message); }
  });

  /* ---------- boot ---------- */
  async function closeSession(sid) {
    if (!sid) return;
    try { await fetch(`/api/sessions/${sid}`, { method: "DELETE", keepalive: true }); } catch (_) {}
  }

  async function startSession() {
    const previous = state.sid;
    const { session_id } = await api("/api/sessions", { method: "POST" });
    state.sid = session_id;
    state.datasets = [];
    state.usage = null;
    $("#usage").hidden = true;
    renderRail();
    renderTranscript([]);
    closeSession(previous);  // the old session's data is deleted from the server
    if (window.DSWorkspace) window.DSWorkspace.onData();
  }

  async function boot() {
    try { localStorage.removeItem("ds_session"); } catch (_) {}  // older versions remembered it
    try {
      [state.health, state.samples] = await Promise.all([api("/api/health"), api("/api/samples")]);
    } catch (e) { showNotice(`Could not reach the server: ${e.message}`); return; }
    renderMode();
    if (state.health.domain === "marketing") {
      $("#tagline").textContent = "Marketing workspace";
      refreshLibrary();
    }
    await startSession();  // every visit starts on a clean main page: no data, no chat
    input.focus();
  }

  // Closing or reloading the tab ends the session and deletes its data.
  window.addEventListener("pagehide", (e) => {
    if (!e.persisted && state.sid) navigator.sendBeacon(`/api/sessions/${state.sid}/close`);
  });
  // A page restored from the back/forward cache has a deleted session: start over.
  window.addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); });

  // Bridge for workspace.js (the manager pages); the chat above is the "Ask" page.
  window.DSApp = { state, el, api, send, nodesFor, formatTurn, newChat, askNode, sysNode, loadSample, showNotice, renderUsage,
                   chooseFile: () => fileInput.click(), markdown };

  boot();
})();
