(function () {
  "use strict";

  let currentPayload = null;
  let activeModuleKey = "broad_market";

  const MODULE_LABELS = {
    broad_market: "1. Broad Market (10 Groups)",
    smart_money: "2. Futures & Options (9 Groups)",
    tech_offense: "3. Hard Tech Offense (8 Groups)",
    dividend_defense: "4. Dividend Defense (8 Groups)",
    barbell: "5. Barbell & Risk-Parity (5 Groups)",
  };

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function svgEl(tag, attrs) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.entries(attrs || {}).forEach(([k, v]) => node.setAttribute(k, String(v)));
    return node;
  }

  function fmtNum(val, digits = 2) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "N/A";
    return Number(val).toFixed(digits);
  }

  function scoreColor(score) {
    if (score === null || score === undefined) return "#64748b";
    if (score >= 65) return "#10b981";
    if (score <= 35) return "#ef4444";
    return "#38bdf8";
  }

  async function loadScenarios() {
    const res = await fetch("/api/v1/scenarios");
    const data = await res.json();
    const sel = document.getElementById("scenario-select");
    sel.replaceChildren();
    Object.entries(data.scenarios || {}).forEach(([key, desc]) => {
      const opt = el("option", "", `${key} — ${desc}`);
      opt.value = key;
      if (key === data.active) opt.selected = true;
      sel.appendChild(opt);
    });
  }

  async function fetchCockpit() {
    const scen = document.getElementById("scenario-select").value || "balanced";
    const asOf = document.getElementById("asof-input").value;
    const qs = new URLSearchParams({ scenario: scen });
    if (asOf) qs.set("as_of", asOf);
    const res = await fetch(`/api/v1/cockpit?${qs.toString()}`);
    if (!res.ok) return;
    currentPayload = await res.json();
    renderAll();
  }

  function renderAll() {
    if (!currentPayload) return;
    const snap = currentPayload.snapshot;
    renderHero(snap);
    renderScoreGrid(snap);
    renderRRGChart(snap.sector_rankings || []);
    renderScissorsChart(snap.modules.barbell);
    renderDividendChecklist(snap.modules.dividend_defense);
    renderSectors(snap.sector_rankings || []);
    renderStocks(snap.stock_diagnostics || []);
    renderModuleTabs(snap.modules);
    renderModuleIndicators(snap.modules[activeModuleKey]);
  }

  function renderHero(snap) {
    const pill = document.getElementById("regime-pill");
    pill.textContent = String(snap.recommended_regime || "").replace(/_/g, " ").toUpperCase();
    pill.className = `pill pill-${snap.modules.barbell.state}`;
    document.getElementById("asof-label").textContent = `As of ${snap.as_of_date} | Equity Cap: ${snap.suggested_equity_cap_pct}%`;
    document.getElementById("hero-headline").textContent = snap.headline;
    document.getElementById("w-tech").textContent = `${snap.suggested_tech_weight_pct}%`;
    document.getElementById("w-div").textContent = `${snap.suggested_dividend_weight_pct}%`;
    document.getElementById("w-cash").textContent = `${snap.suggested_cash_bond_pct}%`;

    const ul = document.getElementById("action-notes");
    ul.replaceChildren();
    (snap.action_notes || []).forEach((note) => ul.appendChild(el("li", "", note)));
  }

  function renderScoreGrid(snap) {
    const host = document.getElementById("score-grid");
    host.replaceChildren();
    const cards = [
      ["Broad Market Odds", snap.broad_score, snap.modules.broad_market],
      ["Futures & Option Smart Money", snap.smart_money_score, snap.modules.smart_money],
      ["Hard Tech Offense (AI/Comp/Semi)", snap.tech_offense_score, snap.modules.tech_offense],
      ["Dividend Low-Vol Defense", snap.dividend_defense_score, snap.modules.dividend_defense],
    ];
    cards.forEach(([label, sc, mod]) => {
      const box = el("div", "panel");
      const top = el("div", "panel-head");
      top.appendChild(el("h3", "", label));
      top.appendChild(el("span", `pill pill-${mod.state}`, mod.state.replace(/_/g, " ")));
      box.appendChild(top);

      const num = el("div", "ind-val", sc !== null ? `${fmtNum(sc, 1)} / 100` : "WARMUP");
      box.appendChild(num);

      const meter = el("div", "score-meter");
      const fill = el("div", "score-meter-fill");
      fill.style.width = `${Math.max(4, Math.min(100, sc || 0))}%`;
      fill.style.background = scoreColor(sc);
      meter.appendChild(fill);
      box.appendChild(meter);

      box.appendChild(el("p", "ind-interp", mod.summary));
      host.appendChild(box);
    });
  }

  function renderRRGChart(sectors) {
    const host = document.getElementById("rrg-chart");
    host.replaceChildren();
    const W = 580, H = 280, PAD = 38;
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", height: "280" });

    let allX = [90, 110], allY = [90, 110];
    sectors.forEach((s) => {
      (s.rrg_trail_ratio || []).forEach((x) => allX.push(x));
      (s.rrg_trail_momentum || []).forEach((y) => allY.push(y));
    });
    const minX = Math.min(...allX) - 3, maxX = Math.max(...allX) + 3;
    const minY = Math.min(...allY) - 3, maxY = Math.max(...allY) + 3;
    const sx = (v) => PAD + ((v - minX) / Math.max(1e-6, maxX - minX)) * (W - 2 * PAD);
    const sy = (v) => H - PAD - ((v - minY) / Math.max(1e-6, maxY - minY)) * (H - 2 * PAD);

    const cx = sx(100), cy = sy(100);
    svg.appendChild(svgEl("line", { x1: cx, y1: PAD, x2: cx, y2: H - PAD, stroke: "#475569", "stroke-dasharray": "4,4" }));
    svg.appendChild(svgEl("line", { x1: PAD, y1: cy, x2: W - PAD, y2: cy, stroke: "#475569", "stroke-dasharray": "4,4" }));

    const qLabels = [
      [W - PAD - 65, PAD + 14, "LEADING", "#10b981"],
      [W - PAD - 75, H - PAD - 8, "WEAKENING", "#f59e0b"],
      [PAD + 8, H - PAD - 8, "LAGGING", "#ef4444"],
      [PAD + 8, PAD + 14, "IMPROVING", "#38bdf8"],
    ];
    qLabels.forEach(([x, y, txt, col]) => {
      const t = svgEl("text", { x, y, fill: col, "font-size": "10", "font-weight": "700" });
      t.textContent = txt;
      svg.appendChild(t);
    });

    const colors = ["#38bdf8", "#34d399", "#fbbf24", "#f472b6", "#a78bfa", "#fb7185"];
    sectors.forEach((sec, idx) => {
      const tx = sec.rrg_trail_ratio || [];
      const ty = sec.rrg_trail_momentum || [];
      if (!tx.length) return;
      const col = colors[idx % colors.length];
      const pts = tx.map((x, i) => `${sx(x).toFixed(1)},${sy(ty[i]).toFixed(1)}`).join(" ");
      svg.appendChild(svgEl("polyline", { points: pts, fill: "none", stroke: col, "stroke-width": "2" }));
      const lx = sx(tx[tx.length - 1]), ly = sy(ty[ty.length - 1]);
      svg.appendChild(svgEl("circle", { cx: lx, cy: ly, r: "5.5", fill: col }));
      const lbl = svgEl("text", { x: lx + 8, y: ly + 4, fill: "#e2e8f0", "font-size": "11" });
      lbl.textContent = sec.name;
      svg.appendChild(lbl);
    });
    host.appendChild(svg);
  }

  function renderScissorsChart(barbellMod) {
    const host = document.getElementById("scissors-chart");
    host.replaceChildren();
    const m31 = (barbellMod.readings || []).find((r) => r.indicator_id === "M5.31");
    const vals = (m31 && m31.extra && m31.extra.history_values) || [];
    if (!vals.length) return;

    const W = 580, H = 280, PAD = 38;
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", height: "280" });
    const minV = Math.min(0, ...vals) - 2, maxV = Math.max(0, ...vals) + 2;
    const sx = (i) => PAD + (i / Math.max(1, vals.length - 1)) * (W - 2 * PAD);
    const sy = (v) => H - PAD - ((v - minV) / Math.max(1e-6, maxV - minV)) * (H - 2 * PAD);

    const y0 = sy(0);
    svg.appendChild(svgEl("line", { x1: PAD, y1: y0, x2: W - PAD, y2: y0, stroke: "#475569", "stroke-dasharray": "4,4" }));
    const pts = vals.map((v, i) => `${sx(i).toFixed(1)},${sy(v).toFixed(1)}`).join(" ");
    svg.appendChild(svgEl("polyline", { points: pts, fill: "none", stroke: "#f59e0b", "stroke-width": "2.2" }));

    const note = svgEl("text", { x: PAD + 6, y: PAD + 14, fill: "#f59e0b", "font-size": "11" });
    note.textContent = `Latest 20D Tech - Dividend Spread: ${fmtNum(vals[vals.length - 1], 2)}% (3Y Pct: ${fmtNum(m31.percentile_3y, 0)}%)`;
    svg.appendChild(note);
    host.appendChild(svg);
  }

  function renderDividendChecklist(divMod) {
    const host = document.getElementById("dividend-checklist");
    host.replaceChildren();
    (divMod.checklist || []).forEach((item) => {
      const cls = item.triggered ? `check-card triggered-${item.direction}` : "check-card";
      const card = el("div", cls);
      const badge = item.triggered
        ? (item.direction === "entry" ? "TRIGGERED [ENTRY]" : "TRIGGERED [EXIT]")
        : "INACTIVE";
      const pillCls = item.triggered
        ? (item.direction === "entry" ? "pill pill-bullish_entry" : "pill pill-bearish_exit")
        : "pill pill-neutral_hold";
      const top = el("div", "ind-head");
      top.appendChild(el("strong", "ind-title", item.title));
      top.appendChild(el("span", pillCls, badge));
      card.appendChild(top);
      card.appendChild(el("p", "ind-interp", item.detail));
      host.appendChild(card);
    });
  }

  function renderSectors(sectors) {
    const tbody = document.querySelector("#sector-table tbody");
    tbody.replaceChildren();
    sectors.forEach((s) => {
      const tr = el("tr");
      tr.appendChild(el("td", "", `${s.name} (${s.symbol})`));
      tr.appendChild(el("td", "", s.barbell_role));
      tr.appendChild(el("td", "", s.rrg_quadrant));
      tr.appendChild(el("td", "", `${fmtNum(s.crowding_percentile_3y, 0)}%`));
      tr.appendChild(el("td", "", `${fmtNum(s.ma20_breadth_pct, 1)}%`));
      tr.appendChild(el("td", "", fmtNum(s.right_skewed_rsrs, 2)));
      tr.appendChild(el("td", "", fmtNum(s.score, 1)));
      const tdSig = el("td");
      tdSig.appendChild(el("span", `pill pill-${s.signal}`, s.signal.replace(/_/g, " ")));
      tr.appendChild(tdSig);

      const tdAct = el("td");
      if (!s.include_in_barbell) {
        const delBtn = el("button", "btn-danger-sm", "Remove");
        delBtn.type = "button";
        delBtn.addEventListener("click", () => deleteAsset(s.symbol));
        tdAct.appendChild(delBtn);
      } else {
        tdAct.textContent = "Core";
      }
      tr.appendChild(tdAct);
      tbody.appendChild(tr);
    });
  }

  function renderStocks(stocks) {
    const host = document.getElementById("stock-cards");
    host.replaceChildren();
    stocks.forEach((st) => {
      const card = el("div", "stock-card");
      const top = el("div", "stock-card-top");
      top.appendChild(el("strong", "", `${st.name} (${st.symbol})`));
      const right = el("div", "controls");
      right.appendChild(el("span", `pill pill-${st.signal}`, st.resonance_state));
      const delBtn = el("button", "btn-danger-sm", "Remove");
      delBtn.type = "button";
      delBtn.addEventListener("click", () => deleteAsset(st.symbol));
      right.appendChild(delBtn);
      top.appendChild(right);
      card.appendChild(top);

      const metrics = el("div", "stock-metrics");
      metrics.appendChild(el("span", "", `Close: ${fmtNum(st.close, 2)}`));
      metrics.appendChild(el("span", "", `2xATR Stop: ${fmtNum(st.stop_loss_2atr, 2)}`));
      metrics.appendChild(el("span", "", `20D Alpha vs Sector: ${fmtNum(st.alpha_vs_sector_20d_pct, 1)}%`));
      metrics.appendChild(el("span", "", `RSRS: ${fmtNum(st.right_skewed_rsrs, 2)}`));
      metrics.appendChild(el("span", "", `RSI(14): ${fmtNum(st.rsi_14, 1)}`));
      card.appendChild(metrics);
      card.appendChild(el("p", "ind-interp", st.verdict));
      host.appendChild(card);
    });
  }

  function renderModuleTabs(modules) {
    const bar = document.getElementById("module-tabs");
    bar.replaceChildren();
    Object.keys(MODULE_LABELS).forEach((key) => {
      if (!modules[key]) return;
      const btn = el("button", key === activeModuleKey ? "tab-btn active" : "tab-btn", MODULE_LABELS[key]);
      btn.type = "button";
      btn.addEventListener("click", () => {
        activeModuleKey = key;
        renderModuleTabs(modules);
        renderModuleIndicators(modules[key]);
      });
      bar.appendChild(btn);
    });
  }

  function renderSparkline(values, signal) {
    const W = 280, H = 44;
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", height: "44" });
    if (!values || values.length < 2) return svg;
    const minV = Math.min(...values), maxV = Math.max(...values);
    const span = Math.max(1e-6, maxV - minV);
    const pts = values
      .map((v, i) => `${((i / (values.length - 1)) * (W - 8) + 4).toFixed(1)},${(H - 6 - ((v - minV) / span) * (H - 12)).toFixed(1)}`)
      .join(" ");
    const col = signal === "bullish_entry" ? "#10b981" : signal === "bearish_exit" ? "#ef4444" : signal === "warning" ? "#f59e0b" : "#38bdf8";
    svg.appendChild(svgEl("polyline", { points: pts, fill: "none", stroke: col, "stroke-width": "1.8" }));
    return svg;
  }

  function renderModuleIndicators(mod) {
    const host = document.getElementById("indicator-cards");
    host.replaceChildren();
    if (!mod) return;
    (mod.readings || []).forEach((r) => {
      const card = el("div", "ind-card");
      const head = el("div", "ind-head");
      head.appendChild(el("span", "ind-title", `[${r.indicator_id}] ${r.name}`));
      head.appendChild(el("span", `pill pill-${r.signal}`, r.signal.replace(/_/g, " ")));
      card.appendChild(head);

      const valRow = el("div", "ind-val-row");
      valRow.appendChild(el("span", "ind-val", `${fmtNum(r.raw_value, 2)} ${r.unit} ${r.trend_arrow}`));
      valRow.appendChild(el("span", "muted-meta", `3Y Pct: ${fmtNum(r.percentile_3y, 0)}% | Z: ${fmtNum(r.zscore_3y, 2)}`));
      card.appendChild(valRow);

      const hist = (r.extra && r.extra.history_values) || [];
      card.appendChild(renderSparkline(hist, r.signal));
      card.appendChild(el("p", "ind-interp", r.interpretation));
      host.appendChild(card);
    });
  }

  async function deleteAsset(symbol) {
    await fetch(`/api/v1/universe/${encodeURIComponent(symbol)}`, { method: "DELETE" });
    await fetchCockpit();
  }

  document.getElementById("refresh-btn").addEventListener("click", fetchCockpit);
  document.getElementById("scenario-select").addEventListener("change", fetchCockpit);

  document.getElementById("add-sector-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    const msg = document.getElementById("sector-form-msg");
    const members = String(fd.get("members") || "").split(",").map((s) => s.trim()).filter(Boolean);
    const res = await fetch("/api/v1/universe/sector", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ symbol: fd.get("symbol"), name: fd.get("name"), members }),
    });
    const out = await res.json();
    if (!res.ok) {
      msg.textContent = `Error: ${out.error}`;
      return;
    }
    msg.textContent = `Added ${out.asset.symbol} successfully.`;
    ev.target.reset();
    await fetchCockpit();
  });

  document.getElementById("add-stock-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    const msg = document.getElementById("stock-form-msg");
    const res = await fetch("/api/v1/universe/stock", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        symbol: fd.get("symbol"),
        name: fd.get("name"),
        parent_sector: fd.get("parent_sector") || null,
      }),
    });
    const out = await res.json();
    if (!res.ok) {
      msg.textContent = `Error: ${out.error}`;
      return;
    }
    msg.textContent = `Added ${out.asset.symbol} successfully.`;
    ev.target.reset();
    await fetchCockpit();
  });

  loadScenarios().then(fetchCockpit);
})();
