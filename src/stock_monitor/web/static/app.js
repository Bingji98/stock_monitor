(function () {
  "use strict";

  let currentPayload = null;
  let availableDates = [];
  let selectedAsOf = "";
  let activeModuleKey = "broad_market";
  let currentLang = localStorage.getItem("stock_monitor_lang") || "zh";
  let lookbackWin = Number(localStorage.getItem("stock_monitor_win") || "30");
  if (![7, 30, 60].includes(lookbackWin)) lookbackWin = 30;

  const I18N = {
    en: {
      title: "A-Share Live Quant Regime & Barbell Cockpit",
      subtitle: "Live All-A Breadth • CFFEX/Option Smart Money • Hard Tech (AI/Computing/Semi) • Dividend Defense",
      syncBtn: "↻ Refresh Live Data",
      syncingBtn: "Syncing Live...",
      syncedPrefix: "Live Synced",
      cacheTtlTag: " (30s Cache)",
      cacheClosedTag: " (Closed • Instant SQLite)",
      lblAsof: "Trading Date",
      lblWindow: "Window",
      latestTag: "Latest",
      q7d: "-7D",
      q30d: "-30D",
      q60d: "-60D",
      w7d: "Last 7D",
      w30d: "Last 30D",
      w60d: "Last 60D",
      allocTech: "Hard Tech Offense",
      allocDiv: "Dividend Defense",
      allocCash: "Treasury / Cash Buffer",
      scoreBroad: "Broad Market Odds",
      scoreSmart: "Futures & Option Smart Money",
      scoreTech: "Hard Tech Offense (AI/Comp/Semi)",
      scoreDiv: "Dividend Low-Vol Defense",
      hdrRrg: "Sector Relative Rotation Graph (JdK RRG vs CSI 300)",
      subRrgFmt: (n) => `Last ${n}-Session Causal Trail`,
      hdrScissors: "Barbell 20D Return Scissors (Hard Tech minus Dividend %)",
      subScissorsFmt: (n) => `Last ${n}-Session Curve`,
      hdrDivChk: "Dividend Low-Vol Explicit Entry & Exit Decision Checklist",
      subDivChk: "Spread vs CN10Y/30Y • Golden Pit Dip • Huddling & Coal/Crude Guard",
      hdrSectors: "Tracked Sectors & Thematic Baskets (Module 6A)",
      subSectors: "Live Auto-Synthesized Breadth, Crowding & RRG",
      secHeadersFmt: (n) => ["Sector", `${n}D Return`, "RRG Quadrant", "Crowding Pct", "MA20 Breadth", "RSRS", "Score", "Signal", "Action"],
      hdrAddSec: "+ Add Custom Sector Basket (Live EastMoney Sync)",
      phSecSym: "Symbol (e.g. SECTOR:ROBOTICS)",
      phSecName: "Display Name (e.g. Humanoid Robotics)",
      phSecMem: "Tickers CSV (e.g. 002050.SZ,603728.SH)",
      btnAddSec: "Add Sector",
      hdrStocks: "Individual Stock Watchlist Diagnostics (Module 6B)",
      subStocks: "3-Level Resonance (Broad × Sector × Stock) + 2×ATR Stop",
      hdrAddStk: "+ Add Watchlist Stock (Live EastMoney Sync)",
      phStkSym: "Ticker (e.g. 600519.SH)",
      phStkName: "Company Name (e.g. Moutai)",
      phStkSec: "Parent Sector (e.g. SECTOR:COMPUTING)",
      btnAddStk: "Add Stock",
      hdrMatrixFmt: (n) => `Full Quantitative Indicator Matrix (Modules 1 – 5 • 40 Live Indicators • Last ${n}D Sparkline)`,
      modules: {
        broad_market: "1. Broad Market (10)",
        smart_money: "2. Futures & Options (9)",
        tech_offense: "3. Hard Tech Offense (8)",
        dividend_defense: "4. Dividend Defense (8)",
        barbell: "5. Barbell & Risk-Parity (5)",
      },
      signals: {
        bullish_entry: "BULLISH ENTRY",
        neutral_hold: "NEUTRAL HOLD",
        warning: "WARNING",
        bearish_exit: "BEARISH EXIT",
        warmup: "WARMUP",
      },
      regimes: {
        tech_offense: "TECH OFFENSE TILT",
        dividend_defense: "DIVIDEND DEFENSE TILT",
        balanced_barbell: "BALANCED BARBELL",
        cash_defense: "SYSTEMIC CASH DEFENSE",
      },
      quads: [
        "↗ LEADING · Main Uptrend (Hold)",
        "↘ WEAKENING · Slowing Down (Trim)",
        "↙ LAGGING · Underperforming (Avoid)",
        "↖ IMPROVING · Early Turn (Accumulate)",
      ],
      rrgAxisX: "← Lagging CSI 300   |   Relative Strength (100 = Equal)   |   Beating CSI 300 →",
      rrgAxisY: "← Losing Momentum | Acceleration | Gaining →",
      rrgCenter: "CSI 300 (100,100)",
      rrgHint: "Tip: Hover any line/tag to preview; click to pin in place, click blank area to unpin.",
      rrgPinnedNote: "📌 Pinned — click blank area or click again to unpin",
      rrgClickToPin: "Click to pin at this point",
      rrgTipDate: "Session",
      rrgTipLatest: "Latest",
      rrgTipStart: "Trail Start",
      rrgTipRs: "Relative Strength (X)",
      rrgTipMom: "Momentum Accel (Y)",
      rrgTipBeat: "Beating CSI 300",
      rrgTipLag: "Behind CSI 300",
      rrgTipUp: "Accelerating ↑",
      rrgTipDn: "Decelerating ↓",
      rrgTipScore: "Sector Score",
      trigEntry: "TRIGGERED [ENTRY]",
      trigExit: "TRIGGERED [EXIT]",
      inactive: "INACTIVE",
      remove: "Remove",
      core: "Core",
      asOfPrefix: "Trading Date",
      eqCapPrefix: "Suggested Equity Cap",
      pct3y: "3Y Pct",
      deltaFmt: (n) => `Δ${n}D`,
      retFmt: (n) => `${n}D Ret`,
      scissorsNote: "Latest 20D Tech - Dividend Spread",
      close: "Close",
      stop2atr: "2xATR Stop",
      alpha20d: "20D Alpha vs Sector",
    },
    zh: {
      title: "A股实盘全景量化状态与科技-红利哑铃驾驶舱",
      subtitle: "全A实时宽度 • 中金所期指/国债/期权聪明钱 • 硬科技进攻（AI/算力/半导体）• 红利低波进退雷达",
      syncBtn: "↻ 刷新实时行情",
      syncingBtn: "正在同步实时数据...",
      syncedPrefix: "实时已同步",
      cacheTtlTag: " (30s内秒开缓存)",
      cacheClosedTag: " (休市秒开本地库)",
      lblAsof: "基准交易日",
      lblWindow: "最近区间",
      latestTag: "最新",
      q7d: "-7日",
      q30d: "-30日",
      q60d: "-60日",
      w7d: "近7日",
      w30d: "近30日",
      w60d: "近60日",
      allocTech: "硬科技进攻仓位",
      allocDiv: "红利低波防守仓位",
      allocCash: "国债/短融现金垫",
      scoreBroad: "大盘内部宽度与赔率",
      scoreSmart: "期货与期权聪明钱",
      scoreTech: "硬科技进攻端（AI/算力/芯片）",
      scoreDiv: "红利低波防守端",
      hdrRrg: "行业相对旋转四象限图（JdK RRG 对标沪深300）",
      subRrgFmt: (n) => `最近 ${n} 个交易日因果旋转轨迹`,
      hdrScissors: "科技 - 红利 20日超额收益剪刀差（%）",
      subScissorsFmt: (n) => `最近 ${n} 个交易日走势区间`,
      hdrDivChk: "红利低波“入场 vs 出场”五维量化决策清单",
      subDivChk: "股息国债双利差 • 黄金坑低吸 • 放量抱团缩圈 & 煤油期货排雷",
      hdrSectors: "跟踪板块与主题篮子（模块 6A）",
      subSectors: "实盘自动合成宽度、拥挤度与 RRG 象限",
      secHeadersFmt: (n) => ["板块名称", `近${n}日涨跌`, "RRG象限", "拥挤度分位", "MA20宽度", "右偏RSRS", "得分", "信号", "操作"],
      hdrAddSec: "+ 动态添加新关注板块（直连实时行情源）",
      phSecSym: "板块代码 (如 SECTOR:ROBOTICS)",
      phSecName: "板块名称 (如 人形机器人)",
      phSecMem: "成分股逗号分隔 (如 002050.SZ,603728.SH)",
      btnAddSec: "添加板块",
      hdrStocks: "自选个股三级共振与风控诊断（模块 6B）",
      subStocks: "大盘 × 所属板块拥挤度 × 个股相对超额 + 2倍ATR止损位",
      hdrAddStk: "+ 添加观察个股（直连实时行情源）",
      phStkSym: "股票代码 (如 600519.SH)",
      phStkName: "股票名称 (如 贵州茅台)",
      phStkSec: "所属板块代码 (可选，如 SECTOR:COMPUTING)",
      btnAddStk: "添加个股",
      hdrMatrixFmt: (n) => `实盘全景量化指标矩阵（模块 1 – 5 • 共 40 项核心指标 • 近 ${n} 日走势）`,
      modules: {
        broad_market: "1. 大盘总量与宽度 (10项)",
        smart_money: "2. 期货与期权聪明钱 (9项)",
        tech_offense: "3. 硬科技进攻雷达 (8项)",
        dividend_defense: "4. 红利防守进退 (8项)",
        barbell: "5. 哑铃剪刀差与风险平价 (5项)",
      },
      signals: {
        bullish_entry: "积极入场",
        neutral_hold: "中性持有",
        warning: "风险预警",
        bearish_exit: "风控出场",
        warmup: "预热期",
      },
      regimes: {
        tech_offense: "进攻超配硬科技",
        dividend_defense: "防守超配红利低波",
        balanced_barbell: "标准哑铃均衡配置",
        cash_defense: "系统避险退守现金",
      },
      quads: [
        "↗ 领涨区 · 主升浪（顺势持有）",
        "↘ 转弱区 · 高位降速（分批止盈）",
        "↙ 落后区 · 弱势磨底（观望回避）",
        "↖ 转强区 · 底部启动（潜伏加仓）",
      ],
      rrgAxisX: "← 跑输沪深300   ｜   横轴：相对大盘强弱（100 = 持平大盘）   ｜   跑赢沪深300 →",
      rrgAxisY: "← 动能衰减 ｜ 纵轴：超额加速度 ｜ 动能加速 →",
      rrgCenter: "沪深300基准 (100,100)",
      rrgHint: "提示：鼠标碰线即预览（移开自动恢复）；点击线条或上方图例可固定停留，点空白处取消固定。",
      rrgPinnedNote: "📌 已固定在此位置（点击空白处或再次点击取消）",
      rrgClickToPin: "点击可固定在此位置",
      rrgTipDate: "轨迹日期",
      rrgTipLatest: "最新位置",
      rrgTipStart: "轨迹起点",
      rrgTipRs: "相对大盘强弱 (X)",
      rrgTipMom: "超额加速度 (Y)",
      rrgTipBeat: "跑赢沪深300",
      rrgTipLag: "跑输沪深300",
      rrgTipUp: "动能加速 ↑",
      rrgTipDn: "动能减速 ↓",
      rrgTipScore: "综合得分",
      trigEntry: "已触发【入场】",
      trigExit: "已触发【出场】",
      inactive: "未触发",
      remove: "移除",
      core: "核心池",
      asOfPrefix: "实盘交易日",
      eqCapPrefix: "建议权益上限",
      pct3y: "3年分位",
      deltaFmt: (n) => `近${n}日变动`,
      retFmt: (n) => `近${n}日涨跌`,
      scissorsNote: "最新20日 科技 - 红利 收益差",
      close: "最新价",
      stop2atr: "2倍ATR止损",
      alpha20d: "20日板块超额",
    },
  };

  function t() {
    return I18N[currentLang] || I18N.en;
  }

  function sigText(sig) {
    return (t().signals && t().signals[sig]) || String(sig || "").replace(/_/g, " ");
  }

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

  function fmtSigned(val, digits = 2) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "N/A";
    const num = Number(val);
    return `${num >= 0 ? "+" : ""}${num.toFixed(digits)}`;
  }

  function scoreColor(score) {
    if (score === null || score === undefined) return "#64748b";
    if (score >= 65) return "#10b981";
    if (score <= 35) return "#ef4444";
    return "#38bdf8";
  }

  function setSyncingState(isSyncing) {
    const btn = document.getElementById("sync-live-btn");
    const L = t();
    btn.disabled = isSyncing;
    btn.textContent = isSyncing ? L.syncingBtn : L.syncBtn;
  }

  function applyStaticLabels() {
    const L = t();
    document.documentElement.lang = currentLang === "zh" ? "zh-CN" : "en";
    document.getElementById("lang-zh-btn").classList.toggle("active", currentLang === "zh");
    document.getElementById("lang-en-btn").classList.toggle("active", currentLang === "en");

    document.querySelectorAll("#window-bar .lang-btn").forEach((b) => {
      b.classList.toggle("active", Number(b.getAttribute("data-win")) === lookbackWin);
    });

    const syncBtn = document.getElementById("sync-live-btn");
    if (!syncBtn.disabled) syncBtn.textContent = L.syncBtn;
    if (currentPayload && currentPayload.last_synced_at) {
      let tag = "";
      if (currentPayload.cache_hit) {
        tag = currentPayload.sync_reason === "intraday_ttl_hit" ? L.cacheTtlTag : L.cacheClosedTag;
      }
      document.getElementById("live-sync-badge").textContent = `● ${L.syncedPrefix}: ${currentPayload.last_synced_at}${tag}`;
    }

    document.getElementById("ui-title").textContent = L.title;
    document.getElementById("ui-subtitle").textContent = L.subtitle;
    document.getElementById("lbl-asof").textContent = L.lblAsof;
    document.getElementById("lbl-window").textContent = L.lblWindow;
    document.getElementById("win-7d").textContent = L.w7d;
    document.getElementById("win-30d").textContent = L.w30d;
    document.getElementById("win-60d").textContent = L.w60d;

    document.getElementById("lbl-alloc-tech").textContent = L.allocTech;
    document.getElementById("lbl-alloc-div").textContent = L.allocDiv;
    document.getElementById("lbl-alloc-cash").textContent = L.allocCash;

    document.getElementById("hdr-rrg").textContent = L.hdrRrg;
    document.getElementById("sub-rrg").textContent = L.subRrgFmt(lookbackWin);
    document.getElementById("hdr-scissors").textContent = L.hdrScissors;
    document.getElementById("sub-scissors").textContent = L.subScissorsFmt(lookbackWin);
    document.getElementById("hdr-div-chk").textContent = L.hdrDivChk;
    document.getElementById("sub-div-chk").textContent = L.subDivChk;
    document.getElementById("hdr-sectors").textContent = L.hdrSectors;
    document.getElementById("sub-sectors").textContent = L.subSectors;

    const headRow = document.getElementById("sector-thead-row");
    headRow.replaceChildren();
    L.secHeadersFmt(lookbackWin).forEach((h) => headRow.appendChild(el("th", "", h)));

    document.getElementById("hdr-add-sec").textContent = L.hdrAddSec;
    document.getElementById("inp-sec-sym").placeholder = L.phSecSym;
    document.getElementById("inp-sec-name").placeholder = L.phSecName;
    document.getElementById("inp-sec-mem").placeholder = L.phSecMem;
    document.getElementById("btn-add-sec").textContent = L.btnAddSec;

    document.getElementById("hdr-stocks").textContent = L.hdrStocks;
    document.getElementById("sub-stocks").textContent = L.subStocks;
    document.getElementById("hdr-add-stk").textContent = L.hdrAddStk;
    document.getElementById("inp-stk-sym").placeholder = L.phStkSym;
    document.getElementById("inp-stk-name").placeholder = L.phStkName;
    document.getElementById("inp-stk-sec").placeholder = L.phStkSec;
    document.getElementById("btn-add-stk").textContent = L.btnAddStk;
    document.getElementById("hdr-matrix").textContent = L.hdrMatrixFmt(lookbackWin);
  }

  function populateDateSelect(dates, activeDate) {
    availableDates = dates || [];
    selectedAsOf = activeDate || (availableDates[0] || "");
    const sel = document.getElementById("asof-select");
    sel.replaceChildren();
    const L = t();
    availableDates.forEach((dt, idx) => {
      const label = idx === 0 ? `${dt} (${L.latestTag})` : dt;
      const opt = el("option", "", label);
      opt.value = dt;
      if (dt === selectedAsOf) opt.selected = true;
      sel.appendChild(opt);
    });
  }

  async function fetchCockpit(overrideAsOf, forceLiveRefresh = false) {
    setSyncingState(forceLiveRefresh);
    try {
      const qs = new URLSearchParams({ lang: currentLang });
      if (forceLiveRefresh) qs.set("refresh", "1");
      const targetDate = overrideAsOf !== undefined ? overrideAsOf : selectedAsOf;
      if (targetDate && availableDates.length && targetDate !== availableDates[0]) {
        qs.set("as_of", targetDate);
      }
      const res = await fetch(`/api/v1/cockpit?${qs.toString()}`);
      if (!res.ok) return;
      currentPayload = await res.json();
      populateDateSelect(currentPayload.available_dates || [], currentPayload.active_as_of);
      renderAll();
    } finally {
      setSyncingState(false);
    }
  }

  async function triggerManualLiveSync() {
    setSyncingState(true);
    try {
      selectedAsOf = "";
      const res = await fetch(`/api/v1/sync?lang=${currentLang}`, { method: "POST" });
      if (!res.ok) return;
      currentPayload = await res.json();
      populateDateSelect(currentPayload.available_dates || [], currentPayload.active_as_of);
      renderAll();
    } finally {
      setSyncingState(false);
    }
  }

  function renderAll() {
    if (!currentPayload) return;
    applyStaticLabels();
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
    const L = t();
    const pill = document.getElementById("regime-pill");
    const regKey = String(snap.recommended_regime || "");
    pill.textContent = (L.regimes && L.regimes[regKey]) || regKey.replace(/_/g, " ").toUpperCase();
    pill.className = `pill pill-${snap.modules.barbell.state}`;
    document.getElementById("asof-label").textContent = `${L.asOfPrefix}: ${snap.as_of_date} | ${L.eqCapPrefix}: ${snap.suggested_equity_cap_pct}%`;
    document.getElementById("hero-headline").textContent = snap.headline;
    document.getElementById("w-tech").textContent = `${snap.suggested_tech_weight_pct}%`;
    document.getElementById("w-div").textContent = `${snap.suggested_dividend_weight_pct}%`;
    document.getElementById("w-cash").textContent = `${snap.suggested_cash_bond_pct}%`;

    const ul = document.getElementById("action-notes");
    ul.replaceChildren();
    (snap.action_notes || []).forEach((note) => ul.appendChild(el("li", "", note)));
  }

  function renderScoreGrid(snap) {
    const L = t();
    const host = document.getElementById("score-grid");
    host.replaceChildren();
    const cards = [
      [L.scoreBroad, snap.broad_score, snap.modules.broad_market],
      [L.scoreSmart, snap.smart_money_score, snap.modules.smart_money],
      [L.scoreTech, snap.tech_offense_score, snap.modules.tech_offense],
      [L.scoreDiv, snap.dividend_defense_score, snap.modules.dividend_defense],
    ];
    cards.forEach(([label, sc, mod]) => {
      const box = el("div", "panel");
      const top = el("div", "panel-head");
      top.appendChild(el("h3", "", label));
      top.appendChild(el("span", `pill pill-${mod.state}`, sigText(mod.state)));
      box.appendChild(top);

      const num = el("div", "ind-val", sc !== null ? `${fmtNum(sc, 1)} / 100` : sigText("warmup"));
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

  function classifyPointQuadrant(rx, ry, L) {
    if (rx >= 100 && ry >= 100) return { label: L.quads[0], color: "#10b981" };
    if (rx >= 100 && ry < 100) return { label: L.quads[1], color: "#f59e0b" };
    if (rx < 100 && ry < 100) return { label: L.quads[2], color: "#ef4444" };
    return { label: L.quads[3], color: "#38bdf8" };
  }

  function resolveTrailDate(ptIndex, totalPts) {
    if (!availableDates || !availableDates.length) return "";
    const baseIdx = Math.max(0, availableDates.indexOf(selectedAsOf));
    const offsetBack = (totalPts - 1) - ptIndex;
    const targetIdx = baseIdx + offsetBack;
    return availableDates[targetIdx] || "";
  }

  function distToSegmentSq(px, py, x1, y1, x2, y2) {
    const dx = x2 - x1;
    const dy = y2 - y1;
    const lenSq = dx * dx + dy * dy;
    if (lenSq < 1e-6) return (px - x1) ** 2 + (py - y1) ** 2;
    const tProj = Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / lenSq));
    const projX = x1 + tProj * dx;
    const projY = y1 + tProj * dy;
    return (px - projX) ** 2 + (py - projY) ** 2;
  }

  function renderRRGChart(sectors) {
    const L = t();
    const host = document.getElementById("rrg-chart");
    host.replaceChildren();

    const colors = ["#38bdf8", "#10b981", "#f59e0b", "#f472b6", "#a78bfa", "#fb7185", "#22d3ee"];
    const legendBar = el("div", "rrg-legend");
    host.appendChild(legendBar);

    const W = 620, H = 315, PAD_L = 44, PAD_R = 26, PAD_T = 26, PAD_B = 38;
    const svg = svgEl("svg", {
      viewBox: `0 0 ${W} ${H}`,
      width: "100%",
      height: "315",
      style: "display:block; user-select:none;",
    });

    let allX = [94, 106], allY = [94, 106];
    sectors.forEach((s) => {
      (s.rrg_trail_ratio || []).slice(-lookbackWin).forEach((x) => allX.push(x));
      (s.rrg_trail_momentum || []).slice(-lookbackWin).forEach((y) => allY.push(y));
    });
    const minX = Math.min(...allX) - 2.8, maxX = Math.max(...allX) + 2.8;
    const minY = Math.min(...allY) - 2.8, maxY = Math.max(...allY) + 2.8;
    const plotW = W - PAD_L - PAD_R;
    const plotH = H - PAD_T - PAD_B;
    const sx = (v) => PAD_L + ((v - minX) / Math.max(1e-6, maxX - minX)) * plotW;
    const sy = (v) => H - PAD_B - ((v - minY) / Math.max(1e-6, maxY - minY)) * plotH;

    const cx = Math.max(PAD_L, Math.min(W - PAD_R, sx(100)));
    const cy = Math.max(PAD_T, Math.min(H - PAD_B, sy(100)));

    // 1. Static background quadrants & crosshair (pointer-events: none for zero hit-test cost)
    const bgLayer = svgEl("g", { style: "pointer-events:none;" });
    bgLayer.appendChild(svgEl("rect", { x: cx, y: PAD_T, width: Math.max(0, W - PAD_R - cx), height: Math.max(0, cy - PAD_T), fill: "rgba(16, 185, 129, 0.06)" }));
    bgLayer.appendChild(svgEl("rect", { x: cx, y: cy, width: Math.max(0, W - PAD_R - cx), height: Math.max(0, H - PAD_B - cy), fill: "rgba(245, 158, 11, 0.06)" }));
    bgLayer.appendChild(svgEl("rect", { x: PAD_L, y: cy, width: Math.max(0, cx - PAD_L), height: Math.max(0, H - PAD_B - cy), fill: "rgba(239, 68, 68, 0.06)" }));
    bgLayer.appendChild(svgEl("rect", { x: PAD_L, y: PAD_T, width: Math.max(0, cx - PAD_L), height: Math.max(0, cy - PAD_T), fill: "rgba(56, 189, 248, 0.07)" }));
    bgLayer.appendChild(svgEl("rect", { x: PAD_L, y: PAD_T, width: plotW, height: plotH, fill: "none", stroke: "#26334d", "stroke-width": "1" }));
    bgLayer.appendChild(svgEl("line", { x1: cx, y1: PAD_T, x2: cx, y2: H - PAD_B, stroke: "#64748b", "stroke-width": "1.2", "stroke-dasharray": "4,4" }));
    bgLayer.appendChild(svgEl("line", { x1: PAD_L, y1: cy, x2: W - PAD_R, y2: cy, stroke: "#64748b", "stroke-width": "1.2", "stroke-dasharray": "4,4" }));

    const centerLbl = svgEl("text", { x: cx + 5, y: cy - 5, fill: "#94a3b8", "font-size": "9.5" });
    centerLbl.textContent = L.rrgCenter;
    bgLayer.appendChild(centerLbl);

    const qLabels = [
      [W - PAD_R - 8, PAD_T + 15, L.quads[0], "#10b981", "end"],
      [W - PAD_R - 8, H - PAD_B - 8, L.quads[1], "#f59e0b", "end"],
      [PAD_L + 8, H - PAD_B - 8, L.quads[2], "#ef4444", "start"],
      [PAD_L + 8, PAD_T + 15, L.quads[3], "#38bdf8", "start"],
    ];
    qLabels.forEach(([x, y, txt, col, anchor]) => {
      const textNode = svgEl("text", { x, y, fill: col, "font-size": "11", "font-weight": "700", "text-anchor": anchor });
      textNode.textContent = txt;
      bgLayer.appendChild(textNode);
    });

    const xAxisLbl = svgEl("text", { x: PAD_L + plotW / 2, y: H - 10, fill: "#94a3b8", "font-size": "10.5", "text-anchor": "middle" });
    xAxisLbl.textContent = L.rrgAxisX;
    bgLayer.appendChild(xAxisLbl);

    const yAxisLbl = svgEl("text", {
      x: 14,
      y: PAD_T + plotH / 2,
      fill: "#94a3b8",
      "font-size": "10.5",
      "text-anchor": "middle",
      transform: `rotate(-90 14 ${PAD_T + plotH / 2})`,
    });
    yAxisLbl.textContent = L.rrgAxisY;
    bgLayer.appendChild(yAxisLbl);
    svg.appendChild(bgLayer);

    // 2. Lightweight sector layers (ONLY 4 SVG nodes per sector; NEVER re-inserted in DOM!)
    const linesLayer = svgEl("g", { style: "pointer-events:none;" });
    svg.appendChild(linesLayer);

    // Dedicated top-layer overlay polyline + snap ring (brings active curve on top with ZERO DOM reflow!)
    const activeOverlayLine = svgEl("polyline", {
      points: "",
      fill: "none",
      stroke: "#38bdf8",
      "stroke-width": "3.8",
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
      style: "display:none; pointer-events:none;",
    });
    const snapRing = svgEl("circle", {
      cx: 0,
      cy: 0,
      r: "7.5",
      fill: "#0b1120",
      stroke: "#ffffff",
      "stroke-width": "2.4",
      style: "display:none; pointer-events:none;",
    });
    svg.appendChild(activeOverlayLine);
    svg.appendChild(snapRing);

    // 3. Pre-allocated tooltip DOM nodes (updated via textContent + GPU translate3d; zero node creation on hover!)
    const tooltip = el("div", "chart-tooltip");
    tooltip.style.display = "none";
    const tipTitleRow = el("div", "chart-tooltip-title");
    const tipDot = el("span", "rrg-dot");
    const tipTitleTxt = el("span", "");
    tipTitleRow.appendChild(tipDot);
    tipTitleRow.appendChild(tipTitleTxt);

    const tipDateRow = el("div", "chart-tooltip-row");
    tipDateRow.appendChild(el("span", "", L.rrgTipDate));
    const tipDateVal = el("strong", "");
    tipDateRow.appendChild(tipDateVal);

    const tipRsRow = el("div", "chart-tooltip-row");
    tipRsRow.appendChild(el("span", "", L.rrgTipRs));
    const tipRsVal = el("strong", "");
    tipRsRow.appendChild(tipRsVal);

    const tipMomRow = el("div", "chart-tooltip-row");
    tipMomRow.appendChild(el("span", "", L.rrgTipMom));
    const tipMomVal = el("strong", "");
    tipMomRow.appendChild(tipMomVal);

    const tipScoreRow = el("div", "chart-tooltip-row");
    tipScoreRow.appendChild(el("span", "", `${L.retFmt(lookbackWin)} / ${L.rrgTipScore}`));
    const tipScoreVal = el("strong", "");
    tipScoreRow.appendChild(tipScoreVal);

    const tipAction = el("div", "chart-tooltip-action");
    const tipPinNote = el("div", "chart-tooltip-pin");

    tooltip.appendChild(tipTitleRow);
    tooltip.appendChild(tipDateRow);
    tooltip.appendChild(tipRsRow);
    tooltip.appendChild(tipMomRow);
    tooltip.appendChild(tipScoreRow);
    tooltip.appendChild(tipAction);
    tooltip.appendChild(tipPinNote);

    const sectorEntries = [];
    let activeEntryIdx = null;
    let lastRenderedKey = "";
    let pinnedState = null; // null | { entryIdx, ptIdx }
    let cachedHostRect = null;
    let cachedSvgRect = null;
    let rafId = 0;

    function refreshRects() {
      cachedHostRect = host.getBoundingClientRect();
      cachedSvgRect = svg.getBoundingClientRect();
    }

    sectors.forEach((sec, idx) => {
      const tx = (sec.rrg_trail_ratio || []).slice(-lookbackWin);
      const ty = (sec.rrg_trail_momentum || []).slice(-lookbackWin);
      if (!tx.length) return;
      const col = colors[idx % colors.length];
      const pxPts = tx.map((x, i) => [sx(x), sy(ty[i])]);
      const ptsStr = pxPts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");

      const g = svgEl("g", {});
      g.appendChild(svgEl("polyline", {
        points: ptsStr,
        fill: "none",
        stroke: col,
        "stroke-width": "2.4",
        "stroke-linecap": "round",
        "stroke-linejoin": "round",
      }));

      const [sx0, sy0] = pxPts[0];
      g.appendChild(svgEl("circle", { cx: sx0.toFixed(1), cy: sy0.toFixed(1), r: "3.2", fill: "#0b1120", stroke: col, "stroke-width": "1.6" }));

      const [lx, ly] = pxPts[pxPts.length - 1];
      g.appendChild(svgEl("circle", { cx: lx.toFixed(1), cy: ly.toFixed(1), r: "6.2", fill: col, stroke: "#0b1120", "stroke-width": "1.8" }));

      const nearRight = lx > W - 155;
      const lbl = svgEl("text", {
        x: (nearRight ? lx - 10 : lx + 10).toFixed(1),
        y: (ly + 4).toFixed(1),
        fill: "#f1f5f9",
        "font-size": "11",
        "font-weight": "600",
        "text-anchor": nearRight ? "end" : "start",
      });
      lbl.textContent = sec.name;
      g.appendChild(lbl);
      linesLayer.appendChild(g);

      const chip = el("div", "rrg-legend-item");
      const chipDot = el("span", "rrg-dot");
      chipDot.style.background = col;
      chip.appendChild(chipDot);
      chip.appendChild(el("span", "", `${sec.name} · ${sec.rrg_quadrant}`));
      legendBar.appendChild(chip);

      const entryIdx = sectorEntries.length;
      sectorEntries.push({ sec, col, tx, ty, pxPts, ptsStr, group: g, chip });

      chip.addEventListener("mouseenter", () => {
        if (pinnedState) return;
        refreshRects();
        applyActivePoint(entryIdx, pxPts.length - 1, null, null, false);
      });
      chip.addEventListener("mouseleave", () => {
        if (!pinnedState) resetToInitial();
      });
      chip.addEventListener("click", (ev) => {
        ev.stopPropagation();
        refreshRects();
        const lastPt = pxPts.length - 1;
        if (pinnedState && pinnedState.entryIdx === entryIdx) {
          pinnedState = null;
          resetToInitial();
        } else {
          pinnedState = { entryIdx, ptIdx: lastPt };
          applyActivePoint(entryIdx, lastPt, null, null, true);
        }
      });
    });

    function setVisualHighlight(entryIdx) {
      if (activeEntryIdx === entryIdx) return;
      activeEntryIdx = entryIdx;
      sectorEntries.forEach((entry, i) => {
        if (entryIdx === null) {
          entry.group.setAttribute("opacity", "1");
          entry.chip.classList.remove("active", "dimmed");
        } else if (i === entryIdx) {
          entry.group.setAttribute("opacity", "1");
          entry.chip.classList.add("active");
          entry.chip.classList.remove("dimmed");
        } else {
          entry.group.setAttribute("opacity", "0.15");
          entry.chip.classList.remove("active");
          entry.chip.classList.add("dimmed");
        }
      });
      if (entryIdx === null) {
        activeOverlayLine.style.display = "none";
      } else {
        const chosen = sectorEntries[entryIdx];
        activeOverlayLine.setAttribute("points", chosen.ptsStr);
        activeOverlayLine.setAttribute("stroke", chosen.col);
        activeOverlayLine.style.display = "";
      }
    }

    function applyActivePoint(entryIdx, ptIdx, clientX, clientY, isPinned) {
      setVisualHighlight(entryIdx);
      const entry = sectorEntries[entryIdx];
      const [px, py] = entry.pxPts[ptIdx];

      const key = `${entryIdx}:${ptIdx}:${isPinned ? 1 : 0}`;
      if (key !== lastRenderedKey) {
        lastRenderedKey = key;
        const rx = entry.tx[ptIdx];
        const ry = entry.ty[ptIdx];
        snapRing.setAttribute("cx", px.toFixed(1));
        snapRing.setAttribute("cy", py.toFixed(1));
        snapRing.setAttribute("stroke", entry.col);
        snapRing.style.display = "";

        const qInfo = classifyPointQuadrant(rx, ry, L);
        const dtStr = resolveTrailDate(ptIdx, entry.tx.length);
        const posTag = ptIdx === entry.tx.length - 1 ? ` (${L.rrgTipLatest})` : (ptIdx === 0 ? ` (${L.rrgTipStart})` : "");
        const winRet = getWinRet(entry.sec);

        tooltip.style.borderColor = entry.col;
        tipDot.style.background = entry.col;
        tipTitleTxt.textContent = `${entry.sec.name} (${entry.sec.symbol})`;
        tipDateRow.style.display = dtStr ? "flex" : "none";
        tipDateVal.textContent = `${dtStr}${posTag}`;
        tipRsVal.textContent = `${fmtNum(rx, 2)} · ${rx >= 100 ? L.rrgTipBeat : L.rrgTipLag}`;
        tipMomVal.textContent = `${fmtNum(ry, 2)} · ${ry >= 100 ? L.rrgTipUp : L.rrgTipDn}`;
        tipScoreVal.textContent = `${fmtSigned(winRet, 2)}%  |  ${fmtNum(entry.sec.score, 1)}`;
        tipAction.textContent = qInfo.label;
        tipAction.style.color = qInfo.color;
        tipPinNote.textContent = isPinned ? L.rrgPinnedNote : L.rrgClickToPin;
        tooltip.style.display = "block";
      }

      if (!cachedHostRect) refreshRects();
      const hostW = cachedHostRect.width || 580;
      const hostH = cachedHostRect.height || 340;
      const svgTopInHost = cachedSvgRect ? (cachedSvgRect.top - cachedHostRect.top) : 36;
      const svgH = (cachedSvgRect && cachedSvgRect.height) || 315;
      let leftPx = clientX !== null ? (clientX - cachedHostRect.left + 14) : ((px / W) * hostW + 14);
      let topPx = clientY !== null ? (clientY - cachedHostRect.top - 16) : (svgTopInHost + (py / H) * svgH - 16);
      if (leftPx + 275 > hostW) leftPx = Math.max(8, leftPx - 290);
      if (topPx + 175 > hostH) topPx = Math.max(8, hostH - 180);
      tooltip.style.transform = `translate3d(${Math.round(Math.max(8, leftPx))}px, ${Math.round(Math.max(8, topPx))}px, 0)`;
    }

    function resetToInitial() {
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
      }
      setVisualHighlight(null);
      lastRenderedKey = "";
      snapRing.style.display = "none";
      tooltip.style.display = "none";
      svg.style.cursor = "default";
    }

    function hitTestSvgPoint(mouseSvgX, mouseSvgY) {
      let bestEntryIdx = -1;
      let bestSegDistSq = Infinity;
      sectorEntries.forEach((entry, eIdx) => {
        const pts = entry.pxPts;
        if (pts.length === 1) {
          const d2 = (mouseSvgX - pts[0][0]) ** 2 + (mouseSvgY - pts[0][1]) ** 2;
          if (d2 < bestSegDistSq) {
            bestSegDistSq = d2;
            bestEntryIdx = eIdx;
          }
          return;
        }
        for (let i = 0; i < pts.length - 1; i++) {
          const d2 = distToSegmentSq(mouseSvgX, mouseSvgY, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]);
          if (d2 < bestSegDistSq) {
            bestSegDistSq = d2;
            bestEntryIdx = eIdx;
          }
        }
      });

      // Within 16 SVG units (~16px) of a line counts as touching that line
      if (bestEntryIdx < 0 || bestSegDistSq > 256) return null;

      const pts = sectorEntries[bestEntryIdx].pxPts;
      let bestPtIdx = pts.length - 1;
      let bestNodeDistSq = Infinity;
      for (let i = 0; i < pts.length; i++) {
        const d2 = (mouseSvgX - pts[i][0]) ** 2 + (mouseSvgY - pts[i][1]) ** 2;
        if (d2 < bestNodeDistSq) {
          bestNodeDistSq = d2;
          bestPtIdx = i;
        }
      }
      return { entryIdx: bestEntryIdx, ptIdx: bestPtIdx };
    }

    svg.addEventListener("mouseenter", refreshRects);

    svg.addEventListener("mousemove", (ev) => {
      if (pinnedState) return;
      const clientX = ev.clientX;
      const clientY = ev.clientY;
      if (rafId) return;
      rafId = requestAnimationFrame(() => {
        rafId = 0;
        if (pinnedState) return;
        if (!cachedSvgRect) refreshRects();
        const mouseSvgX = ((clientX - cachedSvgRect.left) / Math.max(1, cachedSvgRect.width)) * W;
        const mouseSvgY = ((clientY - cachedSvgRect.top) / Math.max(1, cachedSvgRect.height)) * H;
        const hit = hitTestSvgPoint(mouseSvgX, mouseSvgY);
        if (!hit) {
          resetToInitial();
          return;
        }
        svg.style.cursor = "pointer";
        applyActivePoint(hit.entryIdx, hit.ptIdx, clientX, clientY, false);
      });
    });

    svg.addEventListener("mouseleave", () => {
      if (!pinnedState) resetToInitial();
    });

    host.addEventListener("mouseleave", () => {
      if (!pinnedState) resetToInitial();
    });

    svg.addEventListener("click", (ev) => {
      refreshRects();
      const mouseSvgX = ((ev.clientX - cachedSvgRect.left) / Math.max(1, cachedSvgRect.width)) * W;
      const mouseSvgY = ((ev.clientY - cachedSvgRect.top) / Math.max(1, cachedSvgRect.height)) * H;
      const hit = hitTestSvgPoint(mouseSvgX, mouseSvgY);
      if (!hit) {
        if (pinnedState) {
          pinnedState = null;
          resetToInitial();
        }
        return;
      }
      if (pinnedState && pinnedState.entryIdx === hit.entryIdx && pinnedState.ptIdx === hit.ptIdx) {
        pinnedState = null;
        resetToInitial();
      } else {
        pinnedState = { entryIdx: hit.entryIdx, ptIdx: hit.ptIdx };
        applyActivePoint(hit.entryIdx, hit.ptIdx, ev.clientX, ev.clientY, true);
      }
    });

    host.appendChild(svg);
    host.appendChild(el("div", "rrg-guide-note", L.rrgHint));
    host.appendChild(tooltip);
  }

  function renderScissorsChart(barbellMod) {
    const L = t();
    const host = document.getElementById("scissors-chart");
    host.replaceChildren();
    const m31 = (barbellMod.readings || []).find((r) => r.indicator_id === "M5.31");
    const vals = ((m31 && m31.extra && m31.extra.history_values) || []).slice(-lookbackWin);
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
    note.textContent = `${L.scissorsNote}: ${fmtNum(vals[vals.length - 1], 2)}% (${L.pct3y}: ${fmtNum(m31.percentile_3y, 0)}%)`;
    svg.appendChild(note);
    host.appendChild(svg);
  }

  function renderDividendChecklist(divMod) {
    const L = t();
    const host = document.getElementById("dividend-checklist");
    host.replaceChildren();
    (divMod.checklist || []).forEach((item) => {
      const cls = item.triggered ? `check-card triggered-${item.direction}` : "check-card";
      const card = el("div", cls);
      const badge = item.triggered
        ? (item.direction === "entry" ? L.trigEntry : L.trigExit)
        : L.inactive;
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

  function getWinRet(item) {
    if (lookbackWin === 7) return item.ret_7d_pct;
    if (lookbackWin === 60) return item.ret_60d_pct;
    return item.ret_30d_pct !== undefined ? item.ret_30d_pct : item.ret_20d_pct;
  }

  function renderSectors(sectors) {
    const L = t();
    const tbody = document.querySelector("#sector-table tbody");
    tbody.replaceChildren();
    sectors.forEach((s) => {
      const tr = el("tr");
      tr.appendChild(el("td", "", `${s.name} (${s.symbol})`));
      const winRet = getWinRet(s);
      const tdRet = el("td", "", `${fmtSigned(winRet, 2)}%`);
      tdRet.style.color = Number(winRet) >= 0 ? "#10b981" : "#ef4444";
      tr.appendChild(tdRet);
      tr.appendChild(el("td", "", s.rrg_quadrant));
      tr.appendChild(el("td", "", `${fmtNum(s.crowding_percentile_3y, 0)}%`));
      tr.appendChild(el("td", "", `${fmtNum(s.ma20_breadth_pct, 1)}%`));
      tr.appendChild(el("td", "", fmtNum(s.right_skewed_rsrs, 2)));
      tr.appendChild(el("td", "", fmtNum(s.score, 1)));
      const tdSig = el("td");
      tdSig.appendChild(el("span", `pill pill-${s.signal}`, sigText(s.signal)));
      tr.appendChild(tdSig);

      const tdAct = el("td");
      if (!s.include_in_barbell) {
        const delBtn = el("button", "btn-danger-sm", L.remove);
        delBtn.type = "button";
        delBtn.addEventListener("click", () => deleteAsset(s.symbol));
        tdAct.appendChild(delBtn);
      } else {
        tdAct.textContent = L.core;
      }
      tr.appendChild(tdAct);
      tbody.appendChild(tr);
    });
  }

  function renderStocks(stocks) {
    const L = t();
    const host = document.getElementById("stock-cards");
    host.replaceChildren();
    stocks.forEach((st) => {
      const card = el("div", "stock-card");
      const top = el("div", "stock-card-top");
      top.appendChild(el("strong", "", `${st.name} (${st.symbol})`));
      const right = el("div", "controls");
      right.appendChild(el("span", `pill pill-${st.signal}`, st.resonance_state));
      const delBtn = el("button", "btn-danger-sm", L.remove);
      delBtn.type = "button";
      delBtn.addEventListener("click", () => deleteAsset(st.symbol));
      right.appendChild(delBtn);
      top.appendChild(right);
      card.appendChild(top);

      const metrics = el("div", "stock-metrics");
      metrics.appendChild(el("span", "", `${L.close}: ${fmtNum(st.close, 2)}`));
      metrics.appendChild(el("span", "", `${L.retFmt(lookbackWin)}: ${fmtSigned(getWinRet(st), 1)}%`));
      metrics.appendChild(el("span", "", `${L.stop2atr}: ${fmtNum(st.stop_loss_2atr, 2)}`));
      metrics.appendChild(el("span", "", `${L.alpha20d}: ${fmtSigned(st.alpha_vs_sector_20d_pct, 1)}%`));
      metrics.appendChild(el("span", "", `RSRS: ${fmtNum(st.right_skewed_rsrs, 2)}`));
      card.appendChild(metrics);
      card.appendChild(el("p", "ind-interp", st.verdict));
      host.appendChild(card);
    });
  }

  function renderModuleTabs(modules) {
    const L = t();
    const bar = document.getElementById("module-tabs");
    bar.replaceChildren();
    Object.keys(L.modules).forEach((key) => {
      if (!modules[key]) return;
      const btn = el("button", key === activeModuleKey ? "tab-btn active" : "tab-btn", L.modules[key]);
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

  function getReadingDelta(r) {
    const ex = r.extra || {};
    if (lookbackWin === 7) return ex.delta_7d;
    if (lookbackWin === 60) return ex.delta_60d;
    return ex.delta_30d !== undefined ? ex.delta_30d : r.delta_20d;
  }

  function renderModuleIndicators(mod) {
    const L = t();
    const host = document.getElementById("indicator-cards");
    host.replaceChildren();
    if (!mod) return;
    (mod.readings || []).forEach((r) => {
      const card = el("div", "ind-card");
      const head = el("div", "ind-head");
      head.appendChild(el("span", "ind-title", `[${r.indicator_id}] ${r.name}`));
      head.appendChild(el("span", `pill pill-${r.signal}`, sigText(r.signal)));
      card.appendChild(head);

      const dVal = getReadingDelta(r);
      const valRow = el("div", "ind-val-row");
      valRow.appendChild(el("span", "ind-val", `${fmtNum(r.raw_value, 2)} ${r.unit} ${r.trend_arrow}`));
      valRow.appendChild(
        el("span", "muted-meta", `${L.deltaFmt(lookbackWin)}: ${fmtSigned(dVal, 2)} | ${L.pct3y}: ${fmtNum(r.percentile_3y, 0)}%`)
      );
      card.appendChild(valRow);

      const hist = ((r.extra && r.extra.history_values) || []).slice(-lookbackWin);
      card.appendChild(renderSparkline(hist, r.signal));
      card.appendChild(el("p", "ind-interp", r.interpretation));
      host.appendChild(card);
    });
  }

  async function switchLanguage(lang) {
    currentLang = lang;
    localStorage.setItem("stock_monitor_lang", lang);
    applyStaticLabels();
    await fetchCockpit(selectedAsOf, false);
  }

  async function deleteAsset(symbol) {
    await fetch(`/api/v1/universe/${encodeURIComponent(symbol)}`, { method: "DELETE" });
    await fetchCockpit(selectedAsOf, false);
  }

  document.getElementById("sync-live-btn").addEventListener("click", triggerManualLiveSync);
  document.getElementById("lang-zh-btn").addEventListener("click", () => switchLanguage("zh"));
  document.getElementById("lang-en-btn").addEventListener("click", () => switchLanguage("en"));

  document.querySelectorAll("#window-bar .lang-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      lookbackWin = Number(btn.getAttribute("data-win"));
      localStorage.setItem("stock_monitor_win", String(lookbackWin));
      renderAll();
    });
  });

  document.getElementById("asof-select").addEventListener("change", (ev) => {
    selectedAsOf = ev.target.value;
    fetchCockpit(selectedAsOf, false);
  });

  document.getElementById("add-sector-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    const msg = document.getElementById("sector-form-msg");
    const members = String(fd.get("members") || "").split(",").map((s) => s.trim()).filter(Boolean);
    setSyncingState(true);
    try {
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
      msg.textContent = `${out.asset.symbol} synced!`;
      ev.target.reset();
      await fetchCockpit(selectedAsOf, false);
    } finally {
      setSyncingState(false);
    }
  });

  document.getElementById("add-stock-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    const msg = document.getElementById("stock-form-msg");
    setSyncingState(true);
    try {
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
      msg.textContent = `${out.asset.symbol} synced!`;
      ev.target.reset();
      await fetchCockpit(selectedAsOf, false);
    } finally {
      setSyncingState(false);
    }
  });

  // Page load / browser F5 refresh automatically triggers fresh live sync!
  applyStaticLabels();
  fetchCockpit("", true);
})();
