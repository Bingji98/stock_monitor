/**
 * Quant Cockpit Main Application Controller (`js/main.js`)
 * Orchestrates API sync, state, i18n, and delegates all visual graphics to `js/charts/*`.
 */

import { setNonTickUnits } from "./axis_scale.js";
import { renderParetoConcentrationChart, renderIndexTierShareChart } from "./charts/concentration_chart.js";
import { renderIndicatorCard } from "./charts/indicator_chart.js";
import { renderRRGChart } from "./charts/rrg_chart.js";
import { renderScissorsChart } from "./charts/scissors_chart.js";
import { renderAllATurnoverChart, renderTechTurnoverChart } from "./charts/turnover_chart.js";
import { ensureChartModal, openChartModal } from "./chart_modal.js";
import { el, filterMatrixReadings, fmtNum, fmtSigned, scoreColor } from "./dom.js";
import { renderHeroPanel } from "./hero_panel.js";
import { I18N, WINDOW_VALUES } from "./i18n.js";
import { applyDocumentLang, bindLangSwitcher, getLang } from "./lang.js";

const DEFAULT_EXPECTED_SCHEMA_VERSION = 19;

let currentPayload = null;
let availableDates = [];
let selectedAsOf = "";
let activeModuleKey = "broad_market";
let activeLearningTier = localStorage.getItem("stock_monitor_tier") || "L1";
if (activeLearningTier !== "L1" && activeLearningTier !== "ALL") activeLearningTier = "L1";
let currentLang = getLang();
let lookbackWin = Number(localStorage.getItem("stock_monitor_win") || "30");
if (!WINDOW_VALUES.includes(lookbackWin)) lookbackWin = 30;

function t() {
  return I18N[currentLang] || I18N.zh;
}

function sigText(sig) {
  const L = t();
  return (L.signals && L.signals[sig]) || String(sig || "").replace(/_/g, " ");
}

function getWinRet(item) {
  if (lookbackWin === 7) return item.ret_7d_pct;
  if (lookbackWin === 90) return item.ret_90d_pct !== undefined ? item.ret_90d_pct : null;
  if (lookbackWin === 180) return item.ret_180d_pct !== undefined ? item.ret_180d_pct : null;
  if (lookbackWin === 250) return item.ret_250d_pct !== undefined ? item.ret_250d_pct : null;
  if (lookbackWin === 750) return item.ret_750d_pct !== undefined ? item.ret_750d_pct : null;
  if (lookbackWin === 1250) return item.ret_1250d_pct !== undefined ? item.ret_1250d_pct : null;
  return item.ret_30d_pct !== undefined ? item.ret_30d_pct : item.ret_20d_pct;
}

function buildChartContext() {
  return {
    L: t(),
    lang: currentLang,
    lookbackWin,
    availableDates,
    selectedAsOf,
    getWinRet,
  };
}

function setSyncingState(isSyncing) {
  const btn = document.getElementById("sync-live-btn");
  const L = t();
  btn.disabled = isSyncing;
  btn.textContent = isSyncing ? L.syncingBtn : L.syncBtn;
}

function applyStaticLabels() {
  const L = t();
  applyDocumentLang(currentLang);

  const navGuide = document.getElementById("nav-guide-link");
  if (navGuide) navGuide.textContent = L.navGuide;
  document.querySelectorAll("[data-doc-link]").forEach((a) => {
    a.textContent = L.cardDocLink;
  });
  document.querySelectorAll("[data-zoom-btn]").forEach((b) => {
    b.textContent = L.zoomBtn || "⛶ 放大";
  });
  ensureChartModal(L);

  const winSel = document.getElementById("window-select");
  if (winSel) {
    Array.from(winSel.options).forEach((opt) => {
      const v = Number(opt.value);
      if (L.winOptions && L.winOptions[v]) opt.textContent = L.winOptions[v];
    });
    winSel.value = String(lookbackWin);
  }

  const syncBtn = document.getElementById("sync-live-btn");
  if (!syncBtn.disabled) syncBtn.textContent = L.syncBtn;
  const syncBadge = document.getElementById("live-sync-badge");
  const expectedSchemaVer =
    currentPayload && currentPayload.ui_meta && Number(currentPayload.ui_meta.expected_schema_version)
      ? Number(currentPayload.ui_meta.expected_schema_version)
      : DEFAULT_EXPECTED_SCHEMA_VERSION;
  if (currentPayload && currentPayload.ui_meta && Array.isArray(currentPayload.ui_meta.non_tick_units)) {
    setNonTickUnits(currentPayload.ui_meta.non_tick_units);
  }
  const snapVer = currentPayload && currentPayload.snapshot ? Number(currentPayload.snapshot.schema_version || 0) : expectedSchemaVer;
  if (currentPayload && snapVer < expectedSchemaVer && typeof L.schemaMismatchFmt === "function") {
    syncBadge.textContent = L.schemaMismatchFmt(snapVer, expectedSchemaVer);
  } else if (currentPayload && currentPayload.last_synced_at) {
    let tag = "";
    if (currentPayload.cache_hit) {
      tag = currentPayload.sync_reason === "intraday_ttl_hit" ? L.cacheTtlTag : L.cacheClosedTag;
    }
    syncBadge.textContent = `● ${L.syncedPrefix}: ${currentPayload.last_synced_at}${tag}`;
  }

  document.getElementById("ui-title").textContent = L.title;
  document.getElementById("ui-subtitle").textContent = L.subtitle;
  document.getElementById("lbl-asof").textContent = L.lblAsof;
  document.getElementById("lbl-window").textContent = L.lblWindow;

  document.getElementById("hdr-all-a-liq").textContent = L.hdrAllALiq;
  document.getElementById("sub-all-a-liq").textContent = L.subAllALiqFmt(lookbackWin);
  document.getElementById("hdr-tech-liq").textContent = L.hdrTechLiq;
  document.getElementById("sub-tech-liq").textContent = L.subTechLiqFmt(lookbackWin);
  const hdrPareto = document.getElementById("hdr-pareto-conc");
  if (hdrPareto) hdrPareto.textContent = L.hdrParetoConc;
  const subPareto = document.getElementById("sub-pareto-conc");
  if (subPareto) subPareto.textContent = L.subParetoConcFmt(lookbackWin);
  const hdrTier = document.getElementById("hdr-index-tier");
  if (hdrTier) hdrTier.textContent = L.hdrIndexTier;
  const subTier = document.getElementById("sub-index-tier");
  if (subTier) subTier.textContent = L.subIndexTierFmt(lookbackWin);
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

    box.appendChild(el("div", "ind-val", sc !== null ? `${fmtNum(sc, 1)} / 100` : sigText("warmup")));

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

function renderDividendChecklist(divMod) {
  const L = t();
  const host = document.getElementById("dividend-checklist");
  host.replaceChildren();
  (divMod.checklist || []).forEach((item) => {
    const cls = item.triggered ? `check-card triggered-${item.direction}` : "check-card";
    const card = el("div", cls);
    const badge = item.triggered ? (item.direction === "entry" ? L.trigEntry : L.trigExit) : L.inactive;
    const pillCls = item.triggered
      ? (item.direction === "entry" ? "pill pill-bullish_entry" : "pill pill-bearish_exit")
      : "pill pill-neutral_hold";
    const top = el("div", "ind-head");
    top.appendChild(el("strong", "ind-title", item.title));
    const rightMeta = el("div", "head-meta-group");
    const docLink = el("a", "ind-doc-link", L.cardDocLink);
    docLink.href = `/guide#${encodeURIComponent(item.rule_id)}`;
    rightMeta.appendChild(docLink);
    rightMeta.appendChild(el("span", pillCls, badge));
    top.appendChild(rightMeta);
    card.appendChild(top);
    card.appendChild(el("p", "ind-interp", item.detail));
    host.appendChild(card);
  });
}

function renderSectors(sectors) {
  const L = t();
  const tbody = document.querySelector("#sector-table tbody");
  tbody.replaceChildren();
  sectors.forEach((s) => {
    const tr = el("tr");
    tr.appendChild(el("td", "", `${s.name} (${s.symbol})`));
    const winRet = getWinRet(s);
    const hasRet = winRet !== null && winRet !== undefined && !Number.isNaN(Number(winRet));
    const tdRet = el("td", "", hasRet ? `${fmtSigned(winRet, 2)}%` : "N/A");
    tdRet.style.color = !hasRet ? "#94a3b8" : (Number(winRet) >= 0 ? "#10b981" : "#ef4444");
    tr.appendChild(tdRet);
    tr.appendChild(el("td", "", s.rrg_quadrant));
    tr.appendChild(el("td", "", `${fmtNum(s.crowding_percentile_3y, 0)}%`));
    const hasMrg = s.margin_cap_ratio_pct !== null && s.margin_cap_ratio_pct !== undefined;
    const mrgPctStr = s.margin_crowding_percentile_3y !== null && s.margin_crowding_percentile_3y !== undefined
      ? ` (${fmtNum(s.margin_crowding_percentile_3y, 0)}%)`
      : "";
    const tdMrg = el("td", "", hasMrg ? `${fmtNum(s.margin_cap_ratio_pct, 2)}%${mrgPctStr}` : "—");
    if (hasMrg && Number(s.margin_crowding_percentile_3y) >= 85) tdMrg.style.color = "#f59e0b";
    tr.appendChild(tdMrg);
    tr.appendChild(el("td", "", `${fmtNum(s.ma20_breadth_pct, 1)}%`));
    tr.appendChild(el("td", "", fmtNum(s.right_skewed_rsrs, 2)));
    tr.appendChild(el("td", "", s.sharpe_20d !== undefined && s.sharpe_20d !== null ? fmtSigned(s.sharpe_20d, 2) : "—"));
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
    const stkRet = getWinRet(st);
    const stkRetStr = stkRet !== null && stkRet !== undefined && !Number.isNaN(Number(stkRet)) ? `${fmtSigned(stkRet, 1)}%` : "N/A";
    metrics.appendChild(el("span", "", `${L.retFmt(lookbackWin)}: ${stkRetStr}`));
    metrics.appendChild(el("span", "", `${L.stop2atr}: ${fmtNum(st.stop_loss_2atr, 2)}`));
    metrics.appendChild(el("span", "", `${L.alpha20d}: ${fmtSigned(st.alpha_vs_sector_20d_pct, 1)}%`));
    if (st.margin_cap_ratio_pct !== null && st.margin_cap_ratio_pct !== undefined) {
      const m5 = st.margin_net_5d_yi !== null && st.margin_net_5d_yi !== undefined
        ? ` (5D ${fmtSigned(st.margin_net_5d_yi, 1)}${L.margin5dUnit})`
        : "";
      metrics.appendChild(el("span", "", `${L.marginCap}: ${fmtNum(st.margin_cap_ratio_pct, 2)}%${m5}`));
    }
    metrics.appendChild(el("span", "", `RSRS: ${fmtNum(st.right_skewed_rsrs, 2)}`));
    card.appendChild(metrics);
    card.appendChild(el("p", "ind-interp", st.verdict));
    host.appendChild(card);
  });
}

function filterReadingsByTier(readings) {
  const visible = filterMatrixReadings(readings || []);
  if (activeLearningTier === "ALL") return visible;
  const l1Only = visible.filter((r) => (r.learning_tier || "L2") === "L1");
  return l1Only.length > 0 ? l1Only : visible;
}

function renderModuleTabs(modules) {
  const L = t();
  const bar = document.getElementById("module-tabs");
  bar.replaceChildren();
  Object.keys(L.modules).forEach((key) => {
    if (!modules[key]) return;
    const visCount = filterReadingsByTier(modules[key].readings || []).length;
    const baseLabel = String(L.modules[key] || key).replace(/\s*[（(]\d+\s*(?:项)?[)）]\s*$/, "");
    const tabLabel = currentLang === "zh" ? `${baseLabel}（${visCount}项）` : `${baseLabel} (${visCount})`;
    const btn = el("button", key === activeModuleKey ? "tab-btn active" : "tab-btn", tabLabel);
    btn.type = "button";
    btn.addEventListener("click", () => {
      activeModuleKey = key;
      renderModuleTabs(modules);
      renderModuleIndicators(modules[key]);
    });
    bar.appendChild(btn);
  });

  const tierWrap = el("div", "tier-toggle-group");
  const tierDefs = [
    { id: "L1", zh: "L1 每日必看", en: "L1 Core" },
    { id: "ALL", zh: "L1+L2 全部", en: "All (L1+L2)" },
  ];
  tierDefs.forEach((td) => {
    const tBtn = el(
      "button",
      activeLearningTier === td.id ? "tier-btn active" : "tier-btn",
      currentLang === "zh" ? td.zh : td.en,
    );
    tBtn.type = "button";
    tBtn.dataset.tier = td.id;
    tBtn.addEventListener("click", () => {
      activeLearningTier = td.id;
      localStorage.setItem("stock_monitor_tier", td.id);
      renderModuleTabs(modules);
      renderModuleIndicators(modules[activeModuleKey]);
    });
    tierWrap.appendChild(tBtn);
  });
  bar.appendChild(tierWrap);
}

function renderModuleIndicators(mod) {
  const L = t();
  const host = document.getElementById("indicator-cards");
  host.replaceChildren();
  if (!mod) return;
  const chartCtx = buildChartContext();
  filterReadingsByTier(mod.readings || []).forEach((r) => {
    const card = el("div", "ind-card");
    const head = el("div", "ind-head");
    const tierTag = r.learning_tier || "L2";
    const titleWrap = el("span", "ind-title");
    titleWrap.appendChild(el("span", `tier-pill tier-${tierTag.toLowerCase()}`, tierTag));
    titleWrap.appendChild(document.createTextNode(` [${r.indicator_id}] ${r.name}`));
    head.appendChild(titleWrap);
    const rightMeta = el("div", "head-meta-group");
    const docLink = el("a", "ind-doc-link", L.cardDocLink);
    docLink.href = `/guide#${encodeURIComponent(r.indicator_id)}`;
    rightMeta.appendChild(docLink);
    const badgeLabel = (r.extra && r.extra.signal_short) || sigText(r.signal);
    const badgeEl = el("span", `pill pill-${r.signal}`, badgeLabel);
    if (r.extra && r.extra.signal_text) badgeEl.title = r.extra.signal_text;
    rightMeta.appendChild(badgeEl);
    head.appendChild(rightMeta);
    card.appendChild(head);
    card.appendChild(renderIndicatorCard(r, chartCtx));
    host.appendChild(card);
  });
}

function renderAll() {
  if (!currentPayload) return;
  applyStaticLabels();
  const snap = currentPayload.snapshot;
  const chartCtx = buildChartContext();
  renderHeroPanel(snap, t(), currentLang, sigText);
  renderAllATurnoverChart(document.getElementById("all-a-turnover-chart"), snap.turnover_summary, chartCtx);
  renderTechTurnoverChart(document.getElementById("tech-turnover-chart"), snap.turnover_summary, chartCtx);
  const paretoHost = document.getElementById("pareto-conc-chart");
  if (paretoHost) renderParetoConcentrationChart(paretoHost, snap.turnover_summary, chartCtx);
  const tierHost = document.getElementById("index-tier-chart");
  if (tierHost) renderIndexTierShareChart(tierHost, snap.turnover_summary, chartCtx);
  renderScoreGrid(snap);
  renderRRGChart(document.getElementById("rrg-chart"), snap.sector_rankings || [], chartCtx);
  renderScissorsChart(document.getElementById("scissors-chart"), snap.modules.barbell, chartCtx);
  renderDividendChecklist(snap.modules.dividend_defense);
  renderSectors(snap.sector_rankings || []);
  renderStocks(snap.stock_diagnostics || []);
  renderModuleTabs(snap.modules);
  renderModuleIndicators(snap.modules[activeModuleKey]);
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

async function switchLanguage(lang) {
  currentLang = lang;
  applyStaticLabels();
  await fetchCockpit(selectedAsOf, false);
}

async function deleteAsset(symbol) {
  await fetch(`/api/v1/universe/${encodeURIComponent(symbol)}`, { method: "DELETE" });
  await fetchCockpit(selectedAsOf, false);
}

function bindTopChartZoomHandlers() {
  const specs = [
    {
      btnId: "zoom-all-a-btn",
      hostId: "all-a-turnover-chart",
      docHref: "/guide#M1.12",
      getTitle: (L) => L.hdrAllALiq,
      getSub: (L, w) => L.subAllALiqFmt(w),
      render: (stage, snap, ctx, modalDims, modalState) => renderAllATurnoverChart(stage, snap.turnover_summary, ctx, { expanded: true, modalDims, modalState }),
    },
    {
      btnId: "zoom-tech-btn",
      hostId: "tech-turnover-chart",
      docHref: "/guide#M3.17",
      getTitle: (L) => L.hdrTechLiq,
      getSub: (L, w) => L.subTechLiqFmt(w),
      render: (stage, snap, ctx, modalDims, modalState) => renderTechTurnoverChart(stage, snap.turnover_summary, ctx, { expanded: true, modalDims, modalState }),
    },
    {
      btnId: "zoom-pareto-btn",
      hostId: "pareto-conc-chart",
      docHref: "/guide#M1.07",
      getTitle: (L) => L.hdrParetoConc,
      getSub: (L, w) => L.subParetoConcFmt(w),
      render: (stage, snap, ctx, modalDims, modalState) => renderParetoConcentrationChart(stage, snap.turnover_summary, ctx, { expanded: true, modalDims, modalState }),
    },
    {
      btnId: "zoom-tier-btn",
      hostId: "index-tier-chart",
      docHref: "/guide#M1.12",
      getTitle: (L) => L.hdrIndexTier,
      getSub: (L, w) => L.subIndexTierFmt(w),
      render: (stage, snap, ctx, modalDims, modalState) => renderIndexTierShareChart(stage, snap.turnover_summary, ctx, { expanded: true, modalDims, modalState }),
    },
    {
      btnId: "zoom-rrg-btn",
      hostId: "rrg-chart",
      docHref: "/guide#M6.A",
      supportsBrushZoom: false,
      getTitle: (L) => L.hdrRrg,
      getSub: (L, w) => L.subRrgFmt(w),
      render: (stage, snap, ctx, modalDims, modalState) => renderRRGChart(stage, snap.sector_rankings || [], ctx, { expanded: true, modalDims, modalState }),
    },
    {
      btnId: "zoom-scissors-btn",
      hostId: "scissors-chart",
      docHref: "/guide#M5.31",
      getTitle: (L) => L.hdrScissors,
      getSub: (L, w) => L.subScissorsFmt(w),
      render: (stage, snap, ctx, modalDims, modalState) => renderScissorsChart(stage, snap.modules.barbell, ctx, { expanded: true, modalDims, modalState }),
    },
  ];

  specs.forEach((sp) => {
    const openFn = () => {
      if (!currentPayload) return;
      const L = t();
      openChartModal({
        title: sp.getTitle(L),
        subtitle: sp.getSub(L, lookbackWin),
        getSubtitle: (mw) => sp.getSub(L, mw),
        docHref: sp.docHref,
        initialWin: lookbackWin,
        showWindowSelector: true,
        supportsBrushZoom: sp.supportsBrushZoom !== false,
        L,
        onClose() {
          if (currentPayload) renderAll();
        },
        renderBody(stageEl, modalWin, modalDims, modalState) {
          const snap = currentPayload.snapshot;
          const mCtx = { ...buildChartContext(), lookbackWin: modalWin };
          sp.render(stageEl, snap, mCtx, modalDims, modalState);
        },
      });
    };
    const btn = document.getElementById(sp.btnId);
    if (btn) btn.addEventListener("click", openFn);
    const host = document.getElementById(sp.hostId);
    if (host) host.addEventListener("dblclick", openFn);
  });
}

// --- Event Bindings ---
bindTopChartZoomHandlers();
document.getElementById("sync-live-btn").addEventListener("click", triggerManualLiveSync);
bindLangSwitcher(switchLanguage);

document.getElementById("window-select").addEventListener("change", (ev) => {
  const nextWin = Number(ev.target.value);
  if (WINDOW_VALUES.includes(nextWin)) {
    lookbackWin = nextWin;
    localStorage.setItem("stock_monitor_win", String(lookbackWin));
    renderAll();
  }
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

applyStaticLabels();
fetchCockpit("", true);
