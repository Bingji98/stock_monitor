/**
 * Modular Chart 4: Synchronized All-A & Tech (TMT) Interactive Liquidity Charts (`turnover_chart.js`)
 * ===================================================================================================
 * Absorbs promoted cards `M1.12` and `M3.17` with full multi-horizon moving averages (`5D / 20D / 60D`),
 * 2D nearest-curve / bar hover snapping, polyline highlight/dimming, and focused single-series tooltips.
 */

import { mountInteractiveChart, nearestIndexOnX } from "../chart_engine.js";
import { el, fmtNum, fmtSigned, resolveSessionDate, svgEl } from "../dom.js";
import {
  appendBars,
  BATCH_BAR_THRESHOLD,
  buildFinitePointsStr,
  findFirstValidIndex,
  findLastValidIndex,
  isFiniteVal,
  safeDiff,
  safeRatio,
} from "./window_slice.js";
import { attachDragZoomBrush, sliceDateRange } from "./zoom_brush.js";

const allALegendHidden = new Set();
const techLegendHidden = new Set();

function sliceLiquidityWindow(turnoverSummary, lookbackWin, requireTech = false, zoomRange = null) {
  const hist = (turnoverSummary && turnoverSummary.history) || {};
  const dates = hist.dates || [];
  if (dates.length < 2) return null;
  const rawN = Math.min(dates.length, Math.max(2, Number(lookbackWin) || 30));
  const rawCut = dates.length - rawN;
  const checkArrs = requireTech
    ? [(hist.tmt_share_pct || []).slice(rawCut), (hist.tech_turnover_yi || []).slice(rawCut)]
    : [(hist.all_a_turnover_tn || []).slice(rawCut)];
  const leadSkip = findFirstValidIndex(checkArrs, rawN);
  if (leadSkip < 0 || rawN - leadSkip < 2) return null;
  let cut = rawCut + leadSkip;
  let endExcl = dates.length;
  const baseDates = dates.slice(cut);
  const zRange = zoomRange ? sliceDateRange(baseDates, zoomRange) : null;
  if (zRange) {
    cut += zRange.startIdx;
    endExcl = cut + (zRange.endIdx - zRange.startIdx + 1);
  }
  const n = endExcl - cut;

  return {
    n,
    isIntradayProjected: Boolean(turnoverSummary && turnoverSummary.is_intraday_projected) && endExcl === dates.length,
    dates: dates.slice(cut, endExcl),
    allATn: (hist.all_a_turnover_tn || []).slice(cut, endExcl),
    allAMa5Tn: (hist.all_a_ma5_tn || []).slice(cut, endExcl),
    allAMa20Tn: (hist.all_a_ma20_tn || []).slice(cut, endExcl),
    allAMa60Tn: (hist.all_a_ma60_tn || []).slice(cut, endExcl),
    techYi: (hist.tech_turnover_yi || []).slice(cut, endExcl),
    techMa20Yi: (hist.tech_ma20_yi || []).slice(cut, endExcl),
    techMa60Yi: (hist.tech_ma60_yi || []).slice(cut, endExcl),
    tmtSharePct: (hist.tmt_share_pct || []).slice(cut, endExcl),
    tmtShareMa20Pct: (hist.tmt_share_ma20_pct || []).slice(cut, endExcl),
    tmtShareMa60Pct: (hist.tmt_share_ma60_pct || []).slice(cut, endExcl),
    star50Yi: (hist.star50_turnover_yi || []).slice(cut, endExcl),
    redLinePct: Number(hist.tmt_red_line_pct || 38.5),
    iceLinePct: Number(hist.tmt_ice_line_pct || 17.5),
  };
}

function resolveDateAt(idx, n, winDates, availableDates, selectedAsOf) {
  if (winDates && winDates.length === n) return winDates[idx];
  return resolveSessionDate(idx, n, availableDates, selectedAsOf);
}

function buildInteractiveLegend(items, hiddenSet, onToggle) {
  const legend = el("div", "rrg-legend");
  items.forEach(({ key, color, text, toggleable }) => {
    const isOff = toggleable && hiddenSet.has(key);
    const chip = el(toggleable ? "button" : "span", isOff ? "rrg-legend-item muted" : "rrg-legend-item active");
    if (toggleable) {
      chip.type = "button";
      chip.addEventListener("click", (ev) => {
        ev.stopPropagation();
        if (hiddenSet.has(key)) hiddenSet.delete(key);
        else hiddenSet.add(key);
        onToggle();
      });
    }
    const dot = el("span", "rrg-dot");
    dot.style.background = color;
    chip.appendChild(dot);
    chip.appendChild(el("span", "", text));
    legend.appendChild(chip);
  });
  return legend;
}

function fmtYiDisp(yiVal, isEn) {
  if (yiVal === null || yiVal === undefined || Number.isNaN(Number(yiVal))) return "--";
  return isEn ? `${fmtNum(Number(yiVal) / 10.0, 1)}B` : `${Math.round(Number(yiVal)).toLocaleString("en-US")}亿`;
}

function fmtSignedYiDisp(yiVal, isEn) {
  if (yiVal === null || yiVal === undefined || Number.isNaN(Number(yiVal))) return "--";
  if (isEn) return `${fmtSigned(Number(yiVal) / 10.0, 1)}B`;
  const r = Math.round(Number(yiVal));
  return `${r >= 0 ? "+" : "-"}${Math.abs(r).toLocaleString("en-US")}亿`;
}

function highlightPolylineSeries(lineEntries, activeKey, activePath, expanded) {
  const focusLine = activeKey ? lineEntries.find((ln) => ln.key === activeKey) : null;
  if (!focusLine || !focusLine.ptsStr) {
    activePath.style.display = "none";
    lineEntries.forEach((ln) => {
      if (ln.polyEl) ln.polyEl.setAttribute("opacity", "1");
    });
    return;
  }
  lineEntries.forEach((ln) => {
    if (ln.polyEl) ln.polyEl.setAttribute("opacity", ln.key === activeKey ? "1" : "0.28");
  });
  activePath.setAttribute("points", focusLine.ptsStr);
  activePath.setAttribute("stroke", focusLine.color);
  activePath.setAttribute("stroke-width", expanded ? "3.2" : "2.65");
  activePath.setAttribute("stroke-dasharray", focusLine.dash || "none");
  activePath.style.display = "";
}

export function renderAllATurnoverChart(host, turnoverSummary, ctx, opts = {}) {
  host.replaceChildren();
  const expanded = !!opts.expanded;
  const modalState = opts.modalState || null;
  const { L, lookbackWin, availableDates, selectedAsOf, lang } = ctx;
  const isEn = lang === "en";
  const win = sliceLiquidityWindow(turnoverSummary, lookbackWin, false, expanded && modalState ? modalState.zoomRange : null);
  if (!win) {
    host.appendChild(el("p", "muted-meta", L.signals.warmup));
    return;
  }

  const mDims = opts.modalDims || null;
  const W = expanded ? (mDims ? mDims.width : 1320) : 640;
  const H = expanded ? (mDims ? mDims.height : 660) : 268;
  const padL = 56;
  const padR = 20;
  const padT = 18;
  const padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const n = win.n;
  const unitTn = isEn ? "T" : "万亿";

  const maxVal = Math.max(
    1.2,
    ...[...win.allATn, ...win.allAMa5Tn, ...win.allAMa20Tn, ...win.allAMa60Tn].filter(isFiniteVal).map(Number)
  ) * 1.1;
  const sx = (i) => (n === 1 ? padL + plotW / 2 : padL + (i / (n - 1)) * plotW);
  const sy = (v) => padT + (1 - Math.max(0, v) / maxVal) * plotH;
  const stepX = n > 1 ? plotW / (n - 1) : plotW;
  const barW = Math.max(n > BATCH_BAR_THRESHOLD ? 0.9 : 1.15, Math.min(18, stepX * 0.68));

  const maSpecs = [
    { key: "ma5", label: L.liqLegMa5 || (isEn ? "All-A 5D MA" : "全A 5日均量线"), color: "#10b981", width: "1.65", dash: "3,2", values: win.allAMa5Tn },
    { key: "ma20", label: L.liqLegMa20 || (isEn ? "All-A 20D MA" : "全A 20日均量线"), color: "#f59e0b", width: "2.1", dash: "none", values: win.allAMa20Tn },
    { key: "ma60", label: L.liqLegMa60 || (isEn ? "All-A 60D MA" : "全A 60日均量线"), color: "#fb7185", width: "1.65", dash: "5,3", values: win.allAMa60Tn },
  ];
  const visibleMaLines = maSpecs
    .filter((sp) => !allALegendHidden.has(sp.key) && sp.values.length === n)
    .map((sp) => ({
      ...sp,
      yAtIdx: sp.values.map((v) => (isFiniteVal(v) ? sy(Number(v)) : null)),
      ptsStr: buildFinitePointsStr(sp.values, sx, sy),
      polyEl: null,
    }));

  const legend = buildInteractiveLegend(
    [
      { key: "bars", color: "#38bdf8", text: L.liqLegAllA, toggleable: false },
      { key: "tmt", color: "#a78bfa", text: L.liqLegTechSlice, toggleable: false },
      { key: "ma5", color: "#10b981", text: maSpecs[0].label, toggleable: true },
      { key: "ma20", color: "#f59e0b", text: maSpecs[1].label, toggleable: true },
      { key: "ma60", color: "#fb7185", text: maSpecs[2].label, toggleable: true },
    ],
    allALegendHidden,
    () => renderAllATurnoverChart(host, turnoverSummary, ctx, opts)
  );
  const hintNode = el("div", "rrg-guide-note", L.liqAllAHint);

  const allAChart = mountInteractiveChart(host, {
    width: W,
    height: H,
    cssHeight: H,
    headerSlot: legend,
    footerSlot: hintNode,
    showCrosshairV: true,
    padTop: padT,
    padBottom: padB,

    draw({ bgLayer, dataLayer }) {
      bgLayer.appendChild(
        svgEl("rect", { x: padL, y: padT, width: plotW, height: plotH, fill: "rgba(15, 23, 42, 0.45)", stroke: "#26334d", "stroke-width": "1" })
      );

      [0, 0.25, 0.5, 0.75, 1.0].map((f) => maxVal * f).forEach((yv) => {
        const y = sy(yv);
        bgLayer.appendChild(svgEl("line", { x1: padL, y1: y.toFixed(1), x2: W - padR, y2: y.toFixed(1), stroke: "#1e293b", "stroke-width": "1" }));
        const lbl = svgEl("text", { x: padL - 7, y: (y + 3.5).toFixed(1), fill: "#94a3b8", "font-size": "10", "text-anchor": "end" });
        lbl.textContent = `${yv.toFixed(2)}${unitTn}`;
        bgLayer.appendChild(lbl);
      });

      [1.0, 1.5, 2.0, 2.5].forEach((refTn) => {
        if (refTn > 0.15 * maxVal && refTn < 0.94 * maxVal) {
          const ry = sy(refTn);
          bgLayer.appendChild(
            svgEl("line", {
              x1: padL,
              y1: ry.toFixed(1),
              x2: W - padR,
              y2: ry.toFixed(1),
              stroke: refTn >= 2.0 ? "rgba(245, 158, 11, 0.28)" : "rgba(56, 189, 248, 0.2)",
              "stroke-width": "1",
              "stroke-dasharray": "4,4",
            })
          );
        }
      });

      const baseY = sy(0);
      const useBatch = n > BATCH_BAR_THRESHOLD;
      const allABars = [];
      const tmtBars = [];
      for (let i = 0; i < n; i += 1) {
        if (!isFiniteVal(win.allATn[i])) continue;
        const cx = sx(i);
        const vAll = Number(win.allATn[i]);
        const vMa = isFiniteVal(win.allAMa20Tn[i]) ? Number(win.allAMa20Tn[i]) : vAll;
        const yAll = sy(vAll);
        const isProjLast = i === n - 1 && win.isIntradayProjected;
        allABars.push({
          cx,
          y0: baseY,
          y1: yAll,
          color: vAll >= vMa ? "rgba(56, 189, 248, 0.42)" : "rgba(100, 116, 139, 0.36)",
          stroke: isProjLast ? "#38bdf8" : null,
          dash: isProjLast ? "2,2" : null,
        });
        if (isFiniteVal(win.techYi[i]) && Number(win.techYi[i]) > 0) {
          const yTech = sy(Math.min(vAll, Number(win.techYi[i]) / 10000.0));
          tmtBars.push({ cx, y0: baseY, y1: yTech, color: "rgba(167, 139, 250, 0.78)" });
        }
      }
      appendBars(dataLayer, svgEl, allABars, barW, useBatch);
      appendBars(dataLayer, svgEl, tmtBars, barW, useBatch);

      // Draw 60D -> 20D -> 5D so shorter MAs sit crisply above slower MAs
      [...visibleMaLines].reverse().forEach((ln) => {
        const polyEl = svgEl("polyline", {
          points: ln.ptsStr,
          fill: "none",
          stroke: ln.color,
          "stroke-width": ln.width,
          "stroke-dasharray": ln.dash,
        });
        ln.polyEl = polyEl;
        dataLayer.appendChild(polyEl);
      });

      const lastAllIdx = findLastValidIndex(win.allATn);
      if (lastAllIdx >= 0) {
        dataLayer.appendChild(
          svgEl("circle", { cx: sx(lastAllIdx).toFixed(1), cy: sy(Number(win.allATn[lastAllIdx])).toFixed(1), r: "4.6", fill: "#38bdf8", stroke: "#0b1120", "stroke-width": "1.6" })
        );
      }

      const tickIndices = n >= 3 ? [0, Math.floor((n - 1) / 2), n - 1] : [0, n - 1];
      tickIndices.forEach((idx) => {
        const dt = resolveDateAt(idx, n, win.dates, availableDates, selectedAsOf);
        if (!dt) return;
        const anchor = idx === 0 ? "start" : idx === n - 1 ? "end" : "middle";
        const xt = svgEl("text", { x: sx(idx).toFixed(1), y: H - 10, fill: "#94a3b8", "font-size": "10", "text-anchor": anchor });
        xt.textContent = dt;
        bgLayer.appendChild(xt);
      });
    },

    hitTest(svgX, svgY) {
      if (svgX < padL - 10 || svgX > W - padR + 10 || svgY < padT - 8 || svgY > H - padB + 12) return null;
      const idx = nearestIndexOnX(svgX, padL, plotW, n);
      let bestMa = null;
      let bestMaDist = Infinity;
      visibleMaLines.forEach((ln) => {
        const y = ln.yAtIdx[idx];
        if (y !== null && Math.abs(svgY - y) < bestMaDist) {
          bestMaDist = Math.abs(svgY - y);
          bestMa = ln;
        }
      });
      if (bestMa && bestMaDist <= 14) {
        return { idx, targetKey: bestMa.key };
      }
      const vAll = isFiniteVal(win.allATn[idx]) ? Number(win.allATn[idx]) : null;
      const vTechTn = isFiniteVal(win.techYi[idx]) ? Number(win.techYi[idx]) / 10000.0 : null;
      if (vAll !== null && vTechTn !== null && vTechTn > 0) {
        const yAll = sy(vAll);
        const yTech = sy(Math.min(vAll, vTechTn));
        if (svgY >= yTech - 4 && (yTech - yAll > 6 || Math.abs(svgY - yTech) < Math.abs(svgY - yAll))) {
          return { idx, targetKey: "tmt" };
        }
      }
      return vAll !== null ? { idx, targetKey: "bars" } : null;
    },

    hitKey: (hit) => `${hit.idx}:${hit.targetKey}`,

    onHighlight(hit, { activePath }) {
      const maKey = hit && (hit.targetKey === "ma5" || hit.targetKey === "ma20" || hit.targetKey === "ma60") ? hit.targetKey : null;
      highlightPolylineSeries(visibleMaLines, maKey, activePath, expanded);
    },

    describeHit(hit, isPinned) {
      const i = hit.idx;
      const dt = resolveDateAt(i, n, win.dates, availableDates, selectedAsOf);
      const posTag = i === n - 1 ? ` (${L.tipLatest})` : i === 0 ? ` (${L.tipStart})` : "";
      const vAll = isFiniteVal(win.allATn[i]) ? Number(win.allATn[i]) : null;
      const vMa20 = isFiniteVal(win.allAMa20Tn[i]) ? Number(win.allAMa20Tn[i]) : vAll;
      const vr20 = safeRatio(vAll, vMa20);

      const maLine = visibleMaLines.find((ln) => ln.key === hit.targetKey);
      if (maLine && isFiniteVal(maLine.values[i])) {
        const mv = Number(maLine.values[i]);
        const ratio = safeRatio(vAll, mv);
        const dRaw = i > 0 ? safeDiff(mv, maLine.values[i - 1]) : null;
        const dPrev = dRaw !== null ? dRaw * 10000.0 : null;
        return {
          color: maLine.color,
          title: maLine.label,
          rows: [
            [L.tipDate, `${dt}${posTag}`],
            [L.sparkValueLbl || (isEn ? "Reading" : "当前读数"), `${fmtNum(mv, 2)}${unitTn}` + (dPrev !== null ? ` (${fmtSignedYiDisp(dPrev, isEn)})` : "")],
            [isEn ? "Spot / MA Ratio" : "当日量 / 均量比", `${vAll !== null ? `${fmtNum(vAll, 2)}${unitTn}` : "—"} · ${ratio !== null ? `${fmtNum(ratio, 2)}x` : "—"}`],
          ],
          badgeText: "",
          badgeColor: maLine.color,
          pinText: isPinned ? L.pinnedNote : L.clickToPin,
          svgX: sx(i),
          svgY: sy(mv),
        };
      }

      if (hit.targetKey === "tmt" && isFiniteVal(win.techYi[i])) {
        const vTechYi = Number(win.techYi[i]);
        const dTechYi = i > 0 ? safeDiff(vTechYi, win.techYi[i - 1]) : null;
        const vTechTn = vTechYi / 10000.0;
        const shStr = isFiniteVal(win.tmtSharePct[i]) ? `${fmtNum(win.tmtSharePct[i], 2)}%` : "—";
        return {
          color: "#a78bfa",
          title: L.liqLegTechSlice,
          rows: [
            [L.tipDate, `${dt}${posTag}`],
            [L.liqTipTechAmt, `${fmtYiDisp(vTechYi, isEn)}` + (dTechYi !== null ? ` (${fmtSignedYiDisp(dTechYi, isEn)})` : "")],
            [L.liqTipTechShare, shStr],
          ],
          badgeText: "",
          badgeColor: "#a78bfa",
          pinText: isPinned ? L.pinnedNote : L.clickToPin,
          svgX: sx(i),
          svgY: sy(vAll !== null ? Math.min(vAll, vTechTn) : vTechTn),
        };
      }

      const dAll = i > 0 ? safeDiff(vAll, win.allATn[i - 1]) : null;
      const dPrevYi = dAll !== null ? dAll * 10000.0 : null;
      const projTag = i === n - 1 && win.isIntradayProjected ? ` [${L.liqIntraEstTag}]` : "";
      return {
        color: vAll !== null && vMa20 !== null && vAll >= vMa20 ? "#38bdf8" : "#94a3b8",
        title: `${L.liqLegAllA}${projTag}`,
        rows: [
          [L.tipDate, `${dt}${posTag}`],
          [L.liqTipAllAAmt, vAll !== null ? `${fmtNum(vAll, 2)}${unitTn}` + (dPrevYi !== null ? ` (${fmtSignedYiDisp(dPrevYi, isEn)})` : "") : "—"],
          [L.liqTipMa20Ratio, `${vMa20 !== null ? `${fmtNum(vMa20, 2)}${unitTn}` : "—"} · ${vr20 !== null ? `${fmtNum(vr20, 2)}x` : "—"}`],
        ],
        badgeText: vr20 === null ? "" : vr20 >= 1.15 ? L.liqVerdictExpand : vr20 <= 0.72 ? L.liqVerdictShrink : L.liqVerdictNormal,
        badgeColor: vr20 !== null && vr20 >= 1.15 ? "#10b981" : vr20 !== null && vr20 <= 0.72 ? "#f59e0b" : "#cbd5e1",
        pinText: isPinned ? L.pinnedNote : L.clickToPin,
        svgX: sx(i),
        svgY: sy(vAll || 0),
      };
    },
  });
  if (expanded && modalState && typeof modalState.onZoom === "function" && win.dates.length >= 3) {
    attachDragZoomBrush(allAChart.svg, { width: W, height: H, padL, padR, padT, padB, dates: win.dates, onZoom: modalState.onZoom });
  }
}

export function renderTechTurnoverChart(host, turnoverSummary, ctx, opts = {}) {
  host.replaceChildren();
  const expanded = !!opts.expanded;
  const modalState = opts.modalState || null;
  const { L, lookbackWin, availableDates, selectedAsOf, lang } = ctx;
  const isEn = lang === "en";
  const win = sliceLiquidityWindow(turnoverSummary, lookbackWin, true, expanded && modalState ? modalState.zoomRange : null);
  if (!win) {
    host.appendChild(el("p", "muted-meta", L.signals.warmup));
    return;
  }

  const mDims = opts.modalDims || null;
  const W = expanded ? (mDims ? mDims.width : 1320) : 640;
  const H = expanded ? (mDims ? mDims.height : 660) : 268;
  const padL = 56;
  const padR = 20;
  const topY0 = 16;
  const topY1 = expanded ? Math.round(H * 0.52) : 136;
  const botY0 = expanded ? Math.round(H * 0.58) : 154;
  const botY1 = expanded ? H - 38 : 234;
  const padB = H - botY1;
  const plotW = W - padL - padR;
  const n = win.n;
  const paneSplitY = (topY1 + botY0) / 2;

  const shPool = [
    ...win.tmtSharePct,
    ...(techLegendHidden.has("sh_ma20") ? [] : win.tmtShareMa20Pct),
    ...(techLegendHidden.has("sh_ma60") ? [] : win.tmtShareMa60Pct),
    win.iceLinePct - 2.0,
    win.redLinePct + 2.5,
  ].filter(isFiniteVal).map(Number);
  const shMin = Math.min(14.0, ...shPool);
  const shMax = Math.max(42.0, ...shPool);
  const shSpan = Math.max(5.0, shMax - shMin);
  const maxTechYi = Math.max(
    1500.0,
    ...[...win.techYi, ...win.techMa20Yi, ...win.techMa60Yi].filter(isFiniteVal).map(Number)
  ) * 1.12;

  const sx = (i) => (n === 1 ? padL + plotW / 2 : padL + (i / (n - 1)) * plotW);
  const syShare = (v) => topY0 + (1 - (v - shMin) / shSpan) * (topY1 - topY0);
  const syAmt = (v) => botY0 + (1 - Math.max(0, v) / maxTechYi) * (botY1 - botY0);
  const stepX = n > 1 ? plotW / (n - 1) : plotW;
  const barW = Math.max(n > BATCH_BAR_THRESHOLD ? 0.9 : 1.15, Math.min(18, stepX * 0.68));

  const topLineSpecs = [
    { key: "tmt_sh", label: L.liqLegTmtShare, color: "#a78bfa", width: "2.2", dash: "none", values: win.tmtSharePct },
    { key: "sh_ma20", label: L.liqLegShareMa20 || (isEn ? "TMT Share 20D Mean" : "TMT占比 20D均值"), color: "#f59e0b", width: "1.6", dash: "3,2", values: win.tmtShareMa20Pct },
    { key: "sh_ma60", label: L.liqLegShareMa60 || (isEn ? "TMT Share 60D Mean" : "TMT占比 60D均值"), color: "#fb7185", width: "1.45", dash: "5,3", values: win.tmtShareMa60Pct },
  ];
  const visibleTopLines = topLineSpecs
    .filter((sp) => !techLegendHidden.has(sp.key) && sp.values.length === n)
    .map((sp) => ({
      ...sp,
      yAtIdx: sp.values.map((v) => (isFiniteVal(v) ? syShare(Number(v)) : null)),
      ptsStr: buildFinitePointsStr(sp.values, sx, syShare),
      polyEl: null,
    }));

  const botLineSpecs = [
    { key: "amt_ma20", label: isEn ? "TMT 20D Volume MA" : "科技TMT 20日均量", color: "#f59e0b", width: "1.8", dash: "none", values: win.techMa20Yi },
    { key: "amt_ma60", label: isEn ? "TMT 60D Volume MA" : "科技TMT 60日均量", color: "#fb7185", width: "1.45", dash: "5,3", values: win.techMa60Yi },
  ];
  const visibleBotLines = botLineSpecs
    .filter((sp) => sp.values.length === n)
    .map((sp) => ({
      ...sp,
      yAtIdx: sp.values.map((v) => (isFiniteVal(v) ? syAmt(Number(v)) : null)),
      ptsStr: buildFinitePointsStr(sp.values, sx, syAmt),
      polyEl: null,
    }));
  const allPolylines = [...visibleTopLines, ...visibleBotLines];

  const legend = buildInteractiveLegend(
    [
      { key: "tmt_sh", color: "#a78bfa", text: topLineSpecs[0].label, toggleable: true },
      { key: "sh_ma20", color: "#f59e0b", text: topLineSpecs[1].label, toggleable: true },
      { key: "sh_ma60", color: "#fb7185", text: topLineSpecs[2].label, toggleable: true },
      { key: "red", color: "#ef4444", text: `${L.liqLegRedLine} (${win.redLinePct}%)`, toggleable: false },
    ],
    techLegendHidden,
    () => renderTechTurnoverChart(host, turnoverSummary, ctx, opts)
  );
  const hintNode = el("div", "rrg-guide-note", L.liqTechHint);

  const techChart = mountInteractiveChart(host, {
    width: W,
    height: H,
    cssHeight: H,
    headerSlot: legend,
    footerSlot: hintNode,
    showCrosshairV: true,
    padTop: topY0,
    padBottom: padB,

    draw({ bgLayer, dataLayer }) {
      bgLayer.appendChild(
        svgEl("rect", { x: padL, y: topY0, width: plotW, height: botY1 - topY0, fill: "rgba(15, 23, 42, 0.45)", stroke: "#26334d", "stroke-width": "1" })
      );

      const yRed = syShare(win.redLinePct);
      const yIce = syShare(win.iceLinePct);
      bgLayer.appendChild(
        svgEl("rect", { x: padL, y: topY0, width: plotW, height: Math.max(0, yRed - topY0), fill: "rgba(239, 68, 68, 0.09)" })
      );
      bgLayer.appendChild(
        svgEl("line", { x1: padL, y1: yRed.toFixed(1), x2: W - padR, y2: yRed.toFixed(1), stroke: "#ef4444", "stroke-width": "1.2", "stroke-dasharray": "4,3" })
      );
      bgLayer.appendChild(
        svgEl("line", { x1: padL, y1: yIce.toFixed(1), x2: W - padR, y2: yIce.toFixed(1), stroke: "#10b981", "stroke-width": "1.1", "stroke-dasharray": "4,3" })
      );

      [shMin, (shMin + shMax) / 2, win.redLinePct].forEach((sv) => {
        const y = syShare(sv);
        const lbl = svgEl("text", {
          x: padL - 7,
          y: (y + 3.5).toFixed(1),
          fill: Math.abs(sv - win.redLinePct) < 0.05 ? "#fca5a5" : "#94a3b8",
          "font-size": "10",
          "text-anchor": "end",
        });
        lbl.textContent = `${sv.toFixed(1)}%`;
        bgLayer.appendChild(lbl);
      });

      bgLayer.appendChild(svgEl("line", { x1: padL, y1: botY0 - 8, x2: W - padR, y2: botY0 - 8, stroke: "#26334d", "stroke-width": "1" }));
      [0, maxTechYi * 0.5, maxTechYi * 0.9].forEach((av) => {
        const y = syAmt(av);
        bgLayer.appendChild(svgEl("line", { x1: padL, y1: y.toFixed(1), x2: W - padR, y2: y.toFixed(1), stroke: "#1e293b", "stroke-width": "1" }));
        const lbl = svgEl("text", { x: padL - 7, y: (y + 3.5).toFixed(1), fill: "#94a3b8", "font-size": "9.5", "text-anchor": "end" });
        lbl.textContent = fmtYiDisp(av, isEn);
        bgLayer.appendChild(lbl);
      });

      const tmtShLine = visibleTopLines.find((ln) => ln.key === "tmt_sh");
      const firstShIdx = findFirstValidIndex([win.tmtSharePct], n);
      const lastShIdx = findLastValidIndex(win.tmtSharePct);
      if (tmtShLine && tmtShLine.ptsStr && firstShIdx >= 0 && lastShIdx >= firstShIdx) {
        const shAreaPts = `${sx(firstShIdx).toFixed(1)},${topY1} ${tmtShLine.ptsStr} ${sx(lastShIdx).toFixed(1)},${topY1}`;
        dataLayer.appendChild(svgEl("polygon", { points: shAreaPts, fill: "rgba(167, 139, 250, 0.14)" }));
      }
      [...visibleTopLines].reverse().forEach((ln) => {
        const polyEl = svgEl("polyline", {
          points: ln.ptsStr,
          fill: "none",
          stroke: ln.color,
          "stroke-width": ln.width,
          "stroke-dasharray": ln.dash,
        });
        ln.polyEl = polyEl;
        dataLayer.appendChild(polyEl);
      });
      if (tmtShLine && lastShIdx >= 0) {
        dataLayer.appendChild(
          svgEl("circle", { cx: sx(lastShIdx).toFixed(1), cy: syShare(Number(win.tmtSharePct[lastShIdx])).toFixed(1), r: "4.6", fill: "#a78bfa", stroke: "#0b1120", "stroke-width": "1.6" })
        );
      }

      const techBars = [];
      for (let i = 0; i < n; i += 1) {
        if (!isFiniteVal(win.techYi[i])) continue;
        const hot = isFiniteVal(win.tmtSharePct[i]) && Number(win.tmtSharePct[i]) >= win.redLinePct;
        techBars.push({
          cx: sx(i),
          y0: botY1,
          y1: syAmt(Number(win.techYi[i])),
          color: hot ? "rgba(239, 68, 68, 0.58)" : "rgba(167, 139, 250, 0.48)",
        });
      }
      appendBars(dataLayer, svgEl, techBars, barW, n > BATCH_BAR_THRESHOLD);

      [...visibleBotLines].reverse().forEach((ln) => {
        const polyEl = svgEl("polyline", {
          points: ln.ptsStr,
          fill: "none",
          stroke: ln.color,
          "stroke-width": ln.width,
          "stroke-dasharray": ln.dash,
        });
        ln.polyEl = polyEl;
        dataLayer.appendChild(polyEl);
      });

      const tickIndices = n >= 3 ? [0, Math.floor((n - 1) / 2), n - 1] : [0, n - 1];
      tickIndices.forEach((idx) => {
        const dt = resolveDateAt(idx, n, win.dates, availableDates, selectedAsOf);
        if (!dt) return;
        const anchor = idx === 0 ? "start" : idx === n - 1 ? "end" : "middle";
        const xt = svgEl("text", { x: sx(idx).toFixed(1), y: H - 10, fill: "#94a3b8", "font-size": "10", "text-anchor": anchor });
        xt.textContent = dt;
        bgLayer.appendChild(xt);
      });
    },

    hitTest(svgX, svgY) {
      if (svgX < padL - 10 || svgX > W - padR + 10 || svgY < topY0 - 8 || svgY > botY1 + 12) return null;
      const idx = nearestIndexOnX(svgX, padL, plotW, n);

      if (svgY <= paneSplitY && visibleTopLines.length > 0) {
        let bestTop = null;
        let bestDist = Infinity;
        visibleTopLines.forEach((ln) => {
          const y = ln.yAtIdx[idx];
          if (y !== null && Math.abs(svgY - y) < bestDist) {
            bestDist = Math.abs(svgY - y);
            bestTop = ln;
          }
        });
        if (bestTop) return { idx, targetKey: bestTop.key };
      }
      let bestBot = null;
      let bestBotDist = Infinity;
      visibleBotLines.forEach((ln) => {
        const y = ln.yAtIdx[idx];
        if (y !== null && Math.abs(svgY - y) < bestBotDist) {
          bestBotDist = Math.abs(svgY - y);
          bestBot = ln;
        }
      });
      if (bestBot && bestBotDist <= 14) return { idx, targetKey: bestBot.key };
      return isFiniteVal(win.techYi[idx]) ? { idx, targetKey: "amt_bar" } : null;
    },

    hitKey: (hit) => `${hit.idx}:${hit.targetKey}`,

    onHighlight(hit, { activePath }) {
      const lineKey = hit && hit.targetKey !== "amt_bar" ? hit.targetKey : null;
      highlightPolylineSeries(allPolylines, lineKey, activePath, expanded);
    },

    describeHit(hit, isPinned) {
      const i = hit.idx;
      const dt = resolveDateAt(i, n, win.dates, availableDates, selectedAsOf);
      const posTag = i === n - 1 ? ` (${L.tipLatest})` : i === 0 ? ` (${L.tipStart})` : "";
      const sh = isFiniteVal(win.tmtSharePct[i]) ? Number(win.tmtSharePct[i]) : null;
      const vYi = isFiniteVal(win.techYi[i]) ? Number(win.techYi[i]) : null;
      const hot = sh !== null && sh >= win.redLinePct;
      const ice = sh !== null && sh <= win.iceLinePct;
      const projTag = i === n - 1 && win.isIntradayProjected ? ` [${L.liqIntraEstTag}]` : "";

      if (hit.targetKey === "tmt_sh" && sh !== null) {
        const dSh = i > 0 ? safeDiff(sh, win.tmtSharePct[i - 1]) : null;
        const rows = [[L.tipDate, `${dt}${posTag}`], [L.liqTipTechShare, `${fmtNum(sh, 2)}%`]];
        if (dSh !== null) rows.push([L.concTipDodLbl || (isEn ? "DoD Change" : "较前日变动"), `${fmtSigned(dSh, 2)}pp`]);
        rows.push([L.liqTipTechAmt, vYi !== null ? fmtYiDisp(vYi, isEn) : "—"]);
        return { color: hot ? "#ef4444" : ice ? "#10b981" : "#a78bfa", title: `${topLineSpecs[0].label}${projTag}`, rows, badgeText: hot ? L.liqVerdictCrowded : ice ? L.liqVerdictIce : L.liqVerdictSafe, badgeColor: hot ? "#ef4444" : ice ? "#10b981" : "#a78bfa", pinText: isPinned ? L.pinnedNote : L.clickToPin, svgX: sx(i), svgY: syShare(sh) };
      }

      const topMa = visibleTopLines.find((ln) => ln.key === hit.targetKey);
      if (topMa && isFiniteVal(topMa.values[i])) {
        const mv = Number(topMa.values[i]);
        const spread = safeDiff(sh, mv);
        return { color: topMa.color, title: topMa.label, rows: [[L.tipDate, `${dt}${posTag}`], [L.sparkValueLbl || (isEn ? "Reading" : "当前均值"), `${fmtNum(mv, 2)}%`], [isEn ? "Spot vs Mean" : "当日偏离均值", spread !== null ? `${fmtSigned(spread, 2)}pp` : "—"]], badgeText: "", badgeColor: topMa.color, pinText: isPinned ? L.pinnedNote : L.clickToPin, svgX: sx(i), svgY: syShare(mv) };
      }

      const botMa = visibleBotLines.find((ln) => ln.key === hit.targetKey);
      if (botMa && isFiniteVal(botMa.values[i])) {
        const mv = Number(botMa.values[i]);
        const ratio = safeRatio(vYi, mv);
        return { color: botMa.color, title: botMa.label, rows: [[L.tipDate, `${dt}${posTag}`], [L.sparkValueLbl || (isEn ? "Reading" : "均量数值"), fmtYiDisp(mv, isEn)], [isEn ? "Spot / MA Ratio" : "当日量 / 均量比", `${vYi !== null ? fmtYiDisp(vYi, isEn) : "—"} · ${ratio !== null ? `${fmtNum(ratio, 2)}x` : "—"}`]], badgeText: "", badgeColor: botMa.color, pinText: isPinned ? L.pinnedNote : L.clickToPin, svgX: sx(i), svgY: syAmt(mv) };
      }

      const vMaYi = isFiniteVal(win.techMa20Yi[i]) ? Number(win.techMa20Yi[i]) : vYi;
      const vr20 = safeRatio(vYi, vMaYi);
      const dPrevYi = i > 0 ? safeDiff(vYi, win.techYi[i - 1]) : null;
      return { color: hot ? "#ef4444" : "#a78bfa", title: `${isEn ? "Tech (TMT) Turnover" : "科技TMT日成交额"}${projTag}`, rows: [[L.tipDate, `${dt}${posTag}`], [L.liqTipTechAmt, vYi !== null ? `${fmtYiDisp(vYi, isEn)}` + (dPrevYi !== null ? ` (${fmtSignedYiDisp(dPrevYi, isEn)})` : "") : "—"], [L.liqTipMa20Ratio, `${vMaYi !== null ? fmtYiDisp(vMaYi, isEn) : "—"} · ${vr20 !== null ? `${fmtNum(vr20, 2)}x` : "—"}`]], badgeText: "", badgeColor: hot ? "#ef4444" : "#a78bfa", pinText: isPinned ? L.pinnedNote : L.clickToPin, svgX: sx(i), svgY: syAmt(vYi || 0) };
    },
  });
  if (expanded && modalState && typeof modalState.onZoom === "function" && win.dates.length >= 3) {
    attachDragZoomBrush(techChart.svg, { width: W, height: H, padL, padR, padT: topY0, padB, dates: win.dates, onZoom: modalState.onZoom });
  }
}
