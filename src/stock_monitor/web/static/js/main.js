/**
 * Quant Cockpit Main Application Controller (`js/main.js`)
 * Orchestrates API sync, state, i18n, and delegates all visual graphics to `js/charts/*`.
 */

import { renderRRGChart } from "./charts/rrg_chart.js?v=mod10";
import { renderInteractiveSparkline } from "./charts/sparkline_chart.js?v=mod10";
import { renderScissorsChart } from "./charts/time_series_chart.js?v=mod10";
import { el, fmtNum, fmtSigned, scoreColor } from "./dom.js?v=mod10";
import { I18N, WINDOW_VALUES } from "./i18n.js?v=mod10";
import { applyDocumentLang, bindLangSwitcher, getLang } from "./lang.js?v=mod10";

let currentPayload = null;
let availableDates = [];
let selectedAsOf = "";
let activeModuleKey = "broad_market";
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
  return item.ret_30d_pct !== undefined ? item.ret_30d_pct : item.ret_20d_pct;
}

function getReadingDelta(r) {
  const ex = r.extra || {};
  if (lookbackWin === 7) return ex.delta_7d;
  if (lookbackWin === 90) return ex.delta_90d !== undefined ? ex.delta_90d : null;
  if (lookbackWin === 180) return ex.delta_180d !== undefined ? ex.delta_180d : null;
  if (lookbackWin === 250) return ex.delta_250d !== undefined ? ex.delta_250d : null;
  if (lookbackWin === 750) return ex.delta_750d !== undefined ? ex.delta_750d : null;
  return ex.delta_30d !== undefined ? ex.delta_30d : r.delta_20d;
}

function buildChartContext() {
  return {
    L: t(),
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

function fmtIntComma(val) {
  return Math.round(Number(val)).toLocaleString("en-US");
}

function fmtSignedIntComma(val) {
  const n = Math.round(Number(val));
  const absStr = Math.abs(n).toLocaleString("en-US");
  return n >= 0 ? `+${absStr}` : `-${absStr}`;
}

function fmtYiOrBn(yiVal) {
  return currentLang === "en" ? fmtNum(Number(yiVal) / 10.0, 1) : fmtIntComma(yiVal);
}

function renderTurnoverPulse(snap) {
  const bar = document.getElementById("turnover-pulse-bar");
  if (!bar) return;
  bar.replaceChildren();
  const ts = snap && snap.turnover_summary;
  if (!ts || ts.actual_turnover_tn === null || ts.actual_turnover_tn === undefined) {
    bar.hidden = true;
    return;
  }
  const L = t();
  bar.hidden = false;

  const actStr = fmtNum(ts.actual_turnover_tn, 2);
  const projStr = fmtNum(ts.projected_turnover_tn ?? ts.actual_turnover_tn, 2);
  const primaryText = ts.is_intraday_projected
    ? L.turnPrimaryIntraFmt(actStr, projStr)
    : L.turnPrimaryClosedFmt(actStr);
  bar.appendChild(el("span", "tp-chip tp-primary", primaryText));

  if (ts.delta_prev_yi !== null && ts.delta_prev_yi !== undefined && !Number.isNaN(Number(ts.delta_prev_yi))) {
    const dyi = Number(ts.delta_prev_yi);
    const dpct = ts.delta_prev_pct !== null && ts.delta_prev_pct !== undefined ? fmtSigned(ts.delta_prev_pct, 1) : "0.0";
    const amtDisp = currentLang === "en" ? fmtSigned(dyi / 10.0, 1) : fmtSignedIntComma(dyi);
    const deltaText = ts.is_intraday_projected
      ? L.turnDeltaIntraFmt(amtDisp, dpct)
      : L.turnDeltaClosedFmt(amtDisp, dpct);
    const dirCls = dyi >= 0 ? "tp-chip tp-up" : "tp-chip tp-down";
    bar.appendChild(el("span", dirCls, deltaText));
  }

  if (ts.vol_ratio_20d !== null && ts.vol_ratio_20d !== undefined) {
    const vr20 = fmtNum(ts.vol_ratio_20d, 2);
    const vr5 = ts.vol_ratio_5d !== null && ts.vol_ratio_5d !== undefined ? fmtNum(ts.vol_ratio_5d, 2) : "--";
    const ma20 = ts.ma20_turnover_tn !== null && ts.ma20_turnover_tn !== undefined ? fmtNum(ts.ma20_turnover_tn, 2) : null;
    bar.appendChild(el("span", "tp-chip", L.turnVolRatioFmt(vr20, ma20, vr5)));
  }

  if (ts.percentile_3y !== null && ts.percentile_3y !== undefined) {
    bar.appendChild(el("span", "tp-chip tp-sub", `${L.pct3y} ${fmtNum(ts.percentile_3y, 0)}%`));
  }

  const docLink = el("a", "ind-doc-link", L.cardDocLink);
  docLink.href = "/guide#M1.12";
  bar.appendChild(docLink);
}

function renderTechTurnoverBar(snap) {
  const bar = document.getElementById("tech-turnover-bar");
  if (!bar) return;
  bar.replaceChildren();
  const tech = snap && snap.turnover_summary && snap.turnover_summary.tech;
  if (!tech || tech.actual_turnover_yi === null || tech.actual_turnover_yi === undefined) {
    bar.hidden = true;
    return;
  }
  const L = t();
  bar.hidden = false;

  const actDisp = fmtYiOrBn(tech.actual_turnover_yi);
  const projDisp = fmtYiOrBn(tech.projected_turnover_yi ?? tech.actual_turnover_yi);
  const pText = tech.is_intraday_projected
    ? L.techPrimaryIntraFmt(actDisp, projDisp)
    : L.techPrimaryClosedFmt(actDisp);
  bar.appendChild(el("span", "tp-chip tp-tech-primary", pText));

  if (tech.share_of_all_a_pct !== null && tech.share_of_all_a_pct !== undefined) {
    const shStr = fmtNum(tech.share_of_all_a_pct, 1);
    const dSh =
      tech.share_delta_prev_pct !== null && tech.share_delta_prev_pct !== undefined
        ? fmtSigned(tech.share_delta_prev_pct, 2)
        : null;
    const redLine = Number(tech.crowding_red_line_pct || 38.5);
    const shCls =
      Number(tech.share_of_all_a_pct) >= redLine
        ? "tp-chip tp-alert"
        : Number(tech.share_delta_prev_pct || 0) >= 0
          ? "tp-chip tp-up"
          : "tp-chip tp-down";
    bar.appendChild(el("span", shCls, L.techShareFmt(shStr, dSh)));
  }

  if (tech.delta_prev_yi !== null && tech.delta_prev_yi !== undefined && !Number.isNaN(Number(tech.delta_prev_yi))) {
    const dyi = Number(tech.delta_prev_yi);
    const dpct = tech.delta_prev_pct !== null && tech.delta_prev_pct !== undefined ? fmtSigned(tech.delta_prev_pct, 1) : "0.0";
    const amtDisp = currentLang === "en" ? fmtSigned(dyi / 10.0, 1) : fmtSignedIntComma(dyi);
    const deltaText = tech.is_intraday_projected
      ? L.turnDeltaIntraFmt(amtDisp, dpct)
      : L.turnDeltaClosedFmt(amtDisp, dpct);
    bar.appendChild(el("span", dyi >= 0 ? "tp-chip tp-up" : "tp-chip tp-down", deltaText));
  }

  if (tech.vol_ratio_20d !== null && tech.vol_ratio_20d !== undefined) {
    const vr20 = fmtNum(tech.vol_ratio_20d, 2);
    const vr5 = tech.vol_ratio_5d !== null && tech.vol_ratio_5d !== undefined ? fmtNum(tech.vol_ratio_5d, 2) : "--";
    const ma20 = tech.ma20_turnover_yi !== null && tech.ma20_turnover_yi !== undefined ? fmtYiOrBn(tech.ma20_turnover_yi) : null;
    bar.appendChild(el("span", "tp-chip", L.techVolRatioFmt(vr20, ma20, vr5)));
  }

  const subs = tech.sub_turnover_yi || {};
  if (subs.Electronics !== undefined && subs.Computers !== undefined && subs.Communications !== undefined) {
    const starRaw = tech.is_intraday_projected
      ? (tech.star50_actual_yi ?? tech.star50_turnover_yi)
      : tech.star50_turnover_yi;
    const starDisp = starRaw !== null && starRaw !== undefined ? fmtYiOrBn(starRaw) : null;
    bar.appendChild(
      el(
        "span",
        "tp-chip tp-sub",
        L.techSubFmt(fmtYiOrBn(subs.Electronics), fmtYiOrBn(subs.Computers), fmtYiOrBn(subs.Communications), starDisp)
      )
    );
  }

  const docLink = el("a", "ind-doc-link", L.cardDocLink);
  docLink.href = "/guide#M3.17";
  bar.appendChild(docLink);
}

function renderHeroTriggers(snap) {
  const host = document.getElementById("hero-triggers");
  if (!host) return;
  host.replaceChildren();
  const trig = (snap && snap.trigger_summary) || {};
  const L = t();

  const dk = Boolean(trig.is_double_kill);
  host.appendChild(el("span", dk ? "pill pill-bearish_exit" : "pill pill-neutral_hold", L.trigDoubleKillFmt(dk)));

  const tmtRed = Boolean(trig.tmt_overcrowded);
  const tmtIce = Boolean(trig.tmt_ice_cold);
  const tmtCls = tmtRed ? "pill pill-bearish_exit" : tmtIce ? "pill pill-bullish_entry" : "pill pill-neutral_hold";
  host.appendChild(el("span", tmtCls, L.trigTmtRedFmt(tmtRed, tmtIce)));

  const enCnt = Number(trig.div_entry_triggered_count || 0);
  const enTot = Number(trig.div_entry_total_count || 3);
  host.appendChild(el("span", enCnt > 0 ? "pill pill-bullish_entry" : "pill pill-neutral_hold", L.trigDivEntryFmt(enCnt, enTot)));

  const exCnt = Number(trig.div_exit_triggered_count || 0);
  const exTot = Number(trig.div_exit_total_count || 2);
  host.appendChild(el("span", exCnt > 0 ? "pill pill-bearish_exit" : "pill pill-neutral_hold", L.trigDivExitFmt(exCnt, exTot)));
}

function renderHero(snap) {
  const L = t();
  const pill = document.getElementById("regime-pill");
  const regKey = String(snap.recommended_regime || "");
  const mState = snap.modules.barbell.state;
  const regLabel = (L.regimes && L.regimes[regKey]) || regKey.replace(/_/g, " ").toUpperCase();
  pill.textContent = `${sigText(mState)} · ${regLabel}`;
  pill.className = `pill pill-${mState}`;
  const mScore = snap.modules.barbell.score;
  const scorePart = mScore !== null && mScore !== undefined ? ` | ${L.masterScorePrefix}: ${fmtNum(mScore, 1)} / 100` : "";
  document.getElementById("asof-label").textContent = `${L.asOfPrefix}: ${snap.as_of_date}${scorePart}`;
  renderHeroTriggers(snap);
  renderTurnoverPulse(snap);
  renderTechTurnoverBar(snap);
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

function renderModuleIndicators(mod) {
  const L = t();
  const host = document.getElementById("indicator-cards");
  host.replaceChildren();
  if (!mod) return;
  const chartCtx = buildChartContext();
  (mod.readings || []).forEach((r) => {
    const card = el("div", "ind-card");
    const head = el("div", "ind-head");
    head.appendChild(el("span", "ind-title", `[${r.indicator_id}] ${r.name}`));
    const rightMeta = el("div", "head-meta-group");
    const docLink = el("a", "ind-doc-link", L.cardDocLink);
    docLink.href = `/guide#${encodeURIComponent(r.indicator_id)}`;
    rightMeta.appendChild(docLink);
    rightMeta.appendChild(el("span", `pill pill-${r.signal}`, sigText(r.signal)));
    head.appendChild(rightMeta);
    card.appendChild(head);

    const dVal = getReadingDelta(r);
    const hasPct = r.percentile_3y !== null && r.percentile_3y !== undefined && !Number.isNaN(Number(r.percentile_3y));
    const pctDisp = hasPct ? `${fmtNum(r.percentile_3y, 0)}%` : "—";
    const valRow = el("div", "ind-val-row");
    valRow.appendChild(el("span", "ind-val", `${fmtNum(r.raw_value, 2)} ${r.unit} ${r.trend_arrow}`));
    valRow.appendChild(
      el("span", "muted-meta", `${L.deltaFmt(lookbackWin)}: ${dVal !== null && dVal !== undefined ? fmtSigned(dVal, 2) : "—"} | ${L.pct3y}: ${pctDisp}`)
    );
    card.appendChild(valRow);

    const allHist = (r.extra && r.extra.history_values) || [];
    const allDates = (r.extra && r.extra.history_dates) || [];
    const hist = allHist.slice(-lookbackWin);
    const sDates = allDates.length === allHist.length ? allDates.slice(-lookbackWin) : [];
    card.appendChild(renderInteractiveSparkline(r, hist, chartCtx, sDates));
    card.appendChild(el("p", "ind-interp", r.interpretation));
    host.appendChild(card);
  });
}

function renderAll() {
  if (!currentPayload) return;
  applyStaticLabels();
  const snap = currentPayload.snapshot;
  const chartCtx = buildChartContext();
  renderHero(snap);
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

// --- Event Bindings ---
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
