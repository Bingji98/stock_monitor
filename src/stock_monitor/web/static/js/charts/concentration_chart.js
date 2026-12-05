/**
 * Modular Chart 5: All-A Pareto Concentration & Index Cap/Board Share Charts (`concentration_chart.js`)
 * ====================================================================================================
 * Powers the 2nd row of the Top Liquidity Observatory (Plan A):
 *   1. `renderParetoConcentrationChart` (`#pareto-conc-chart`):
 *      - Top pane: Top 1% / Top 5% / Top 10% & Bottom 50% cumulative stock turnover shares (%) + 48% alert line
 *      - Bottom pane: 40D Mean Pairwise Stock Correlation (ρ) + 0.60 systemic lockstep line (absorbs M1.07)
 *   2. `renderIndexTierShareChart` (`#index-tier-chart`):
 *      - Mutually exclusive 4-tier market-cap partition (CSI 300 [w/ SSE 50], CSI 500, CSI 1000, Micro-Cap Residual)
 *      - Flagship 20cm/30cm growth boards (ChiNext, STAR 50, BSE 50) with 2D curve snapping & % + 亿元 tooltips.
 */

import { mountInteractiveChart, nearestIndexOnX } from "../chart_engine.js";
import { el, fmtNum, resolveSessionDate, svgEl } from "../dom.js";

let paretoSelectedKeys = null; // null === [ALL]
let tierSelectedKeys = null;   // null === [ALL]

function isValidNum(v) {
  return v !== null && v !== undefined && Number.isFinite(Number(v));
}

function lastFiniteVal(arr) {
  if (!Array.isArray(arr)) return null;
  for (let i = arr.length - 1; i >= 0; i -= 1) {
    if (isValidNum(arr[i])) return Number(arr[i]);
  }
  return null;
}

function sliceNullable(arr, cut, n) {
  if (!Array.isArray(arr) || !arr.length) return new Array(n).fill(null);
  const sliced = arr.slice(cut);
  const pad = Math.max(0, n - sliced.length);
  const out = pad > 0 ? [...new Array(pad).fill(null), ...sliced] : sliced;
  return out.map((v) => (isValidNum(v) ? Number(v) : null));
}

function buildContiguousRuns(values, sx, sy) {
  const runs = [];
  const singles = [];
  const yAtIdx = new Array(values.length).fill(null);
  let cur = [];
  values.forEach((v, idx) => {
    if (v !== null) {
      const pt = { idx, x: sx(idx), y: sy(v), val: v };
      yAtIdx[idx] = pt.y;
      cur.push(pt);
    } else if (cur.length) {
      if (cur.length >= 2) runs.push(cur);
      else singles.push(cur[0]);
      cur = [];
    }
  });
  if (cur.length) {
    if (cur.length >= 2) runs.push(cur);
    else singles.push(cur[0]);
  }
  return { runs, singles, yAtIdx };
}

function resolveDateAt(idx, n, winDates, availableDates, selectedAsOf) {
  if (winDates && winDates.length === n) return winDates[idx];
  return resolveSessionDate(idx, n, availableDates, selectedAsOf);
}

function fmtShareAndYi(pctVal, allATnVal, isEn) {
  if (!isValidNum(pctVal)) return "—";
  const pctStr = `${fmtNum(pctVal, 2)}%`;
  if (!isValidNum(allATnVal) || Number(allATnVal) <= 0) return pctStr;
  const yi = Number(pctVal) * Number(allATnVal) * 100.0;
  const amtStr = isEn ? `${fmtNum(yi / 10.0, 1)}B` : `${Math.round(yi).toLocaleString("en-US")}亿`;
  return `${pctStr} (${amtStr})`;
}

function buildMultiSelectLegend(traces, selectedSet, setSelected, L, rerender) {
  const legend = el("div", "rrg-legend");
  const allBtn = el("button", selectedSet === null ? "rrg-legend-item active" : "rrg-legend-item muted", L.seriesAll || "全部");
  allBtn.type = "button";
  allBtn.addEventListener("click", (ev) => {
    ev.stopPropagation();
    setSelected(null);
    rerender();
  });
  legend.appendChild(allBtn);

  traces.forEach((tr) => {
    const isSel = selectedSet === null || selectedSet.has(tr.key);
    const btn = el("button", isSel ? "rrg-legend-item active" : "rrg-legend-item muted");
    btn.type = "button";
    const dot = el("span", "rrg-dot");
    dot.style.background = tr.color;
    btn.appendChild(dot);
    const lastV = lastFiniteVal(tr.values);
    const valTag = lastV !== null ? ` ${fmtNum(lastV, tr.decimals || 1)}${tr.unitSuffix || "%"}` : "";
    btn.appendChild(el("span", "", `${tr.label}${valTag}`));
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      let next = selectedSet ? new Set(selectedSet) : null;
      if (next === null) {
        next = new Set([tr.key]);
      } else if (next.has(tr.key)) {
        next.delete(tr.key);
        if (next.size === 0) next = null;
      } else {
        next.add(tr.key);
        if (next.size === traces.length) next = null;
      }
      setSelected(next);
      rerender();
    });
    legend.appendChild(btn);
  });
  return legend;
}

export function renderParetoConcentrationChart(host, turnoverSummary, ctx, opts = {}) {
  host.replaceChildren();
  const { L, lookbackWin, availableDates, selectedAsOf, lang } = ctx;
  const isEn = lang === "en";
  const hist = (turnoverSummary && turnoverSummary.history) || {};
  const allDates = hist.dates || [];
  if (allDates.length < 2) {
    host.appendChild(el("p", "muted-meta", L.signals.warmup));
    return;
  }

  const n = Math.min(allDates.length, Math.max(2, Number(lookbackWin) || 30));
  const cut = allDates.length - n;
  const dates = allDates.slice(cut);
  const allATn = sliceNullable(hist.all_a_turnover_tn, cut, n);
  const top5Red = Number(hist.top5_red_line_pct || 48.0);

  const expanded = !!opts.expanded;
  const mDims = opts.modalDims || null;
  const W = expanded ? (mDims ? mDims.width : 1320) : 640;
  const H = expanded ? (mDims ? mDims.height : 660) : 292;
  const padL = 52;
  const padR = 20;
  const topY0 = 16;
  const topY1 = expanded ? Math.round(H * 0.62) : 168;
  const botY0 = expanded ? Math.round(H * 0.68) : 188;
  const botY1 = expanded ? H - 38 : 258;
  const padB = H - botY1;
  const plotW = W - padL - padR;

  const topTraces = [
    { key: "top10", label: L.concLegTop10 || (isEn ? "Top 10%" : "前10%占比"), color: "#a78bfa", dash: "4,3", width: "1.65", values: sliceNullable(hist.top10_conc_pct, cut, n) },
    { key: "top5", label: L.concLegTop5 || (isEn ? "Top 5%" : "前5%集中度"), color: "#38bdf8", dash: "none", width: "2.25", area: true, values: sliceNullable(hist.top5_conc_pct, cut, n) },
    { key: "top1", label: L.concLegTop1 || (isEn ? "Top 1%" : "前1%龙头"), color: "#f43f5e", dash: "none", width: "1.85", values: sliceNullable(hist.top1_conc_pct, cut, n) },
    { key: "bot50", label: L.concLegBot50 || (isEn ? "Bottom 50%" : "后50%长尾"), color: "#10b981", dash: "none", width: "1.8", values: sliceNullable(hist.bottom50_conc_pct, cut, n) },
  ];
  let corrValues = sliceNullable(hist.pairwise_corr, cut, n);

  // Fallback extraction from M1.07 reading when backend server is still running an older (<v13) in-memory snapshot
  if (!topTraces[1].values.some(isValidNum) && opts.m107Reading && opts.m107Reading.extra) {
    const mEx = opts.m107Reading.extra;
    const mDates = mEx.history_dates || [];
    const sList = mEx.series_list || [];
    const mapTrace = (keyName) => {
      const tr = sList.find((s) => s.key === keyName);
      if (!tr || !Array.isArray(tr.values) || mDates.length !== tr.values.length) return null;
      const byDt = new Map(mDates.map((d, i) => [d, tr.values[i]]));
      return dates.map((d) => (isValidNum(byDt.get(d)) ? Number(byDt.get(d)) : null));
    };
    const fbTop5 = mapTrace("top5");
    const fbCorr = mapTrace("corr");
    if (fbTop5) topTraces[1].values = fbTop5;
    if (fbCorr) corrValues = fbCorr;
  }

  const anyData = topTraces.some((t) => t.values.some(isValidNum)) || corrValues.some(isValidNum);
  if (!anyData) {
    host.appendChild(el("p", "muted-meta", L.staleServerNote || L.signals.warmup));
    return;
  }

  const activeTop = paretoSelectedKeys ? topTraces.filter((t) => paretoSelectedKeys.has(t.key)) : topTraces;
  const topPool = activeTop.flatMap((t) => t.values).filter(isValidNum);
  if (paretoSelectedKeys === null || paretoSelectedKeys.has("top5")) topPool.push(top5Red + 2.0);
  const pMin = Math.max(0.0, Math.min(...(topPool.length ? topPool : [5.0])) - 3.0);
  const pMax = Math.min(100.0, Math.max(...(topPool.length ? topPool : [65.0])) + 3.5);
  const pSpan = Math.max(8.0, pMax - pMin);

  const corrPool = corrValues.filter(isValidNum);
  const cMax = Math.min(1.0, Math.max(0.66, ...(corrPool.length ? corrPool : [0.45])) * 1.08);

  const sx = (i) => (n === 1 ? padL + plotW / 2 : padL + (i / (n - 1)) * plotW);
  const syTop = (v) => topY0 + (1.0 - (v - pMin) / pSpan) * (topY1 - topY0);
  const syCorr = (v) => botY0 + (1.0 - Math.max(0.0, v) / Math.max(0.2, cMax)) * (botY1 - botY0);

  const topGeom = activeTop.map((tr) => ({ tr, ...buildContiguousRuns(tr.values, sx, syTop) }));
  const corrGeom = buildContiguousRuns(corrValues, sx, syCorr);

  const legend = buildMultiSelectLegend(
    topTraces,
    paretoSelectedKeys,
    (next) => { paretoSelectedKeys = next; },
    L,
    () => renderParetoConcentrationChart(host, turnoverSummary, ctx, opts)
  );
  const corrChip = el("span", "rrg-legend-item active");
  const corrDot = el("span", "rrg-dot");
  corrDot.style.background = "#f59e0b";
  corrChip.appendChild(corrDot);
  const lastCorr = lastFiniteVal(corrValues);
  corrChip.appendChild(el("span", "", `${L.concLegCorr || (isEn ? "40D Corr ρ" : "40D相关性ρ")}${lastCorr !== null ? ` ${fmtNum(lastCorr, 2)}` : ""}`));
  legend.appendChild(corrChip);

  const hintNode = el("div", "rrg-guide-note", L.concParetoHint || "");

  mountInteractiveChart(host, {
    width: W,
    height: H,
    cssHeight: H,
    headerSlot: legend,
    footerSlot: hintNode,
    showCrosshairV: true,
    padTop: topY0,
    padBottom: padB,

    draw({ bgLayer, dataLayer }) {
      bgLayer.appendChild(svgEl("rect", { x: padL, y: topY0, width: plotW, height: botY1 - topY0, fill: "rgba(15, 23, 42, 0.45)", stroke: "#26334d", "stroke-width": "1" }));

      if (top5Red >= pMin && top5Red <= pMax) {
        const yRed = syTop(top5Red);
        bgLayer.appendChild(svgEl("line", { x1: padL, y1: yRed.toFixed(1), x2: W - padR, y2: yRed.toFixed(1), stroke: "#ef4444", "stroke-width": "1.15", "stroke-dasharray": "4,3" }));
      }
      [pMin, (pMin + pMax) / 2, pMax].forEach((yv) => {
        const y = syTop(yv);
        bgLayer.appendChild(svgEl("line", { x1: padL, y1: y.toFixed(1), x2: W - padR, y2: y.toFixed(1), stroke: "#1e293b", "stroke-width": "1" }));
        const lbl = svgEl("text", { x: padL - 7, y: (y + 3.5).toFixed(1), fill: "#94a3b8", "font-size": "10", "text-anchor": "end" });
        lbl.textContent = `${yv.toFixed(0)}%`;
        bgLayer.appendChild(lbl);
      });

      bgLayer.appendChild(svgEl("line", { x1: padL, y1: botY0 - 8, x2: W - padR, y2: botY0 - 8, stroke: "#26334d", "stroke-width": "1" }));
      const yPanic = syCorr(0.6);
      bgLayer.appendChild(svgEl("line", { x1: padL, y1: yPanic.toFixed(1), x2: W - padR, y2: yPanic.toFixed(1), stroke: "rgba(245, 158, 11, 0.45)", "stroke-width": "1.1", "stroke-dasharray": "4,3" }));
      [0.0, 0.3, 0.6].forEach((cv) => {
        const y = syCorr(cv);
        const lbl = svgEl("text", { x: padL - 7, y: (y + 3.5).toFixed(1), fill: "#94a3b8", "font-size": "9.5", "text-anchor": "end" });
        lbl.textContent = `${cv.toFixed(2)}ρ`;
        bgLayer.appendChild(lbl);
      });

      topGeom.forEach(({ tr, runs, singles }) => {
        runs.forEach((run) => {
          const ptsStr = run.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
          if (tr.area) {
            const areaStr = `${run[0].x.toFixed(1)},${topY1} ${ptsStr} ${run[run.length - 1].x.toFixed(1)},${topY1}`;
            dataLayer.appendChild(svgEl("polygon", { points: areaStr, fill: "rgba(56, 189, 248, 0.11)" }));
          }
          dataLayer.appendChild(svgEl("polyline", { points: ptsStr, fill: "none", stroke: tr.color, "stroke-width": tr.width, "stroke-dasharray": tr.dash }));
          const lastP = run[run.length - 1];
          dataLayer.appendChild(svgEl("circle", { cx: lastP.x.toFixed(1), cy: lastP.y.toFixed(1), r: tr.area ? "4.2" : "3.2", fill: tr.color, stroke: "#0b1120", "stroke-width": "1.3" }));
        });
        singles.forEach((pt) => {
          dataLayer.appendChild(svgEl("circle", { cx: pt.x.toFixed(1), cy: pt.y.toFixed(1), r: "4.0", fill: tr.color, stroke: "#0b1120", "stroke-width": "1.4" }));
        });
      });

      corrGeom.runs.forEach((run) => {
        const ptsStr = run.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
        dataLayer.appendChild(svgEl("polyline", { points: ptsStr, fill: "none", stroke: "#f59e0b", "stroke-width": "1.85" }));
        const lastP = run[run.length - 1];
        dataLayer.appendChild(svgEl("circle", { cx: lastP.x.toFixed(1), cy: lastP.y.toFixed(1), r: "3.4", fill: "#f59e0b", stroke: "#0b1120", "stroke-width": "1.2" }));
      });
      corrGeom.singles.forEach((pt) => {
        dataLayer.appendChild(svgEl("circle", { cx: pt.x.toFixed(1), cy: pt.y.toFixed(1), r: "3.6", fill: "#f59e0b", stroke: "#0b1120", "stroke-width": "1.2" }));
      });

      const tickIndices = n >= 3 ? [0, Math.floor((n - 1) / 2), n - 1] : [0, n - 1];
      tickIndices.forEach((idx) => {
        const dt = resolveDateAt(idx, n, dates, availableDates, selectedAsOf);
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
      let focusIdx = 0;
      let bestDist = Infinity;
      topGeom.forEach((g, gIdx) => {
        const y = g.yAtIdx[idx];
        if (y !== null && Math.abs(y - svgY) < bestDist) {
          bestDist = Math.abs(y - svgY);
          focusIdx = gIdx;
        }
      });
      return { idx, focusIdx };
    },

    hitKey: (hit) => `${hit.idx}:${hit.focusIdx}`,

    describeHit(hit, isPinned) {
      const i = hit.idx;
      const dt = resolveDateAt(i, n, dates, availableDates, selectedAsOf);
      const posTag = i === n - 1 ? ` (${L.tipLatest})` : i === 0 ? ` (${L.tipStart})` : "";
      const tn = allATn[i];
      const byKey = Object.fromEntries(topTraces.map((t) => [t.key, t.values[i]]));
      const corrV = corrValues[i];
      const focusG = topGeom[hit.focusIdx] || topGeom[0];
      const py = focusG && isValidNum(focusG.yAtIdx[i]) ? focusG.yAtIdx[i] : (topY0 + topY1) / 2;

      const rows = [[L.tipDate, `${dt}${posTag}`]];
      topTraces.forEach((t) => {
        if (isValidNum(t.values[i])) {
          rows.push([t.label, fmtShareAndYi(t.values[i], tn, isEn)]);
        }
      });
      if (isValidNum(corrV)) {
        rows.push([L.concLegCorr || (isEn ? "40D Pairwise Corr" : "40D个股相关性"), `${fmtNum(corrV, 3)} ρ`]);
      }

      const v5 = byKey.top5;
      const hasParetoObs = isValidNum(v5) || isValidNum(corrV);
      const crowded = isValidNum(v5) && v5 >= top5Red;
      const lockstep = isValidNum(corrV) && corrV >= 0.6;
      const badgeText = !hasParetoObs
        ? (L.signals && L.signals.warmup) || "WARMUP"
        : crowded
          ? (L.concVerdictSiphon || "⚠️ 头部极致虹吸预警")
          : lockstep
            ? (L.concVerdictLockstep || "⚠️ 系统性同跌踩踏预警")
            : (L.concVerdictHealthy || "🟢 筹码分布均衡健康");
      const badgeColor = !hasParetoObs ? "#94a3b8" : crowded ? "#ef4444" : lockstep ? "#f59e0b" : "#10b981";

      return {
        color: focusG ? focusG.tr.color : "#38bdf8",
        title: L.concTipParetoTitle || (isEn ? "All-A Pareto Turnover Concentration" : "全A帕累托成交集中度明细"),
        rows,
        badgeText,
        badgeColor,
        pinText: isPinned ? L.pinnedNote : L.clickToPin,
        svgX: sx(i),
        svgY: py,
      };
    },
  });
}

export function renderIndexTierShareChart(host, turnoverSummary, ctx, opts = {}) {
  host.replaceChildren();
  const { L, lookbackWin, availableDates, selectedAsOf, lang } = ctx;
  const isEn = lang === "en";
  const hist = (turnoverSummary && turnoverSummary.history) || {};
  const allDates = hist.dates || [];
  if (allDates.length < 2) {
    host.appendChild(el("p", "muted-meta", L.signals.warmup));
    return;
  }

  const n = Math.min(allDates.length, Math.max(2, Number(lookbackWin) || 30));
  const cut = allDates.length - n;
  const dates = allDates.slice(cut);
  const allATn = sliceNullable(hist.all_a_turnover_tn, cut, n);
  const microRed = Number(hist.micro_red_line_pct || 48.0);
  const divShare = sliceNullable(hist.div_share_pct, cut, n);

  const expanded = !!opts.expanded;
  const mDims = opts.modalDims || null;
  const W = expanded ? (mDims ? mDims.width : 1320) : 640;
  const H = expanded ? (mDims ? mDims.height : 660) : 292;
  const padL = 52;
  const padR = 20;
  const padT = 18;
  const padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  let starShareVals = sliceNullable(hist.star50_share_pct, cut, n);
  if (!starShareVals.some(isValidNum) && Array.isArray(hist.star50_turnover_yi)) {
    const starYi = sliceNullable(hist.star50_turnover_yi, cut, n);
    starShareVals = starYi.map((v, idx) => (isValidNum(v) && isValidNum(allATn[idx]) && allATn[idx] > 0 ? Number((v / (allATn[idx] * 100.0)).toFixed(2)) : null));
  }

  const traces = [
    { key: "micro", label: L.tierLegMicro || (isEn ? "Micro-Cap" : "微盘及2000+"), color: "#fb7185", dash: "none", width: "2.2", values: sliceNullable(hist.micro_cap_share_pct, cut, n) },
    { key: "csi300", label: L.tierLeg300 || (isEn ? "CSI 300" : "沪深300"), color: "#38bdf8", dash: "none", width: "2.15", values: sliceNullable(hist.csi300_share_pct, cut, n) },
    { key: "csi1000", label: L.tierLeg1000 || (isEn ? "CSI 1000" : "中证1000"), color: "#a78bfa", dash: "none", width: "1.9", values: sliceNullable(hist.csi1000_share_pct, cut, n) },
    { key: "csi500", label: L.tierLeg500 || (isEn ? "CSI 500" : "中证500"), color: "#10b981", dash: "none", width: "1.8", values: sliceNullable(hist.csi500_share_pct, cut, n) },
    { key: "sse50", label: L.tierLeg50 || (isEn ? "SSE 50" : "上证50"), color: "#f59e0b", dash: "4,3", width: "1.6", values: sliceNullable(hist.sse50_share_pct, cut, n) },
    { key: "chinext", label: L.tierLegChiNext || (isEn ? "ChiNext" : "创业板指"), color: "#22d3ee", dash: "none", width: "1.7", values: sliceNullable(hist.chinext_share_pct, cut, n) },
    { key: "star50", label: L.tierLegStar50 || (isEn ? "STAR 50" : "科创50"), color: "#c084fc", dash: "3,2", width: "1.65", values: starShareVals },
    { key: "bse50", label: L.tierLegBse50 || (isEn ? "BSE 50" : "北证50"), color: "#f97316", dash: "none", width: "1.65", decimals: 2, values: sliceNullable(hist.bse50_share_pct, cut, n) },
  ];

  const hasAnyTier = traces.some((t) => t.values.some(isValidNum));
  if (!hasAnyTier || (opts.schemaVersion && opts.schemaVersion < 13 && !traces[1].values.some(isValidNum))) {
    host.appendChild(el("p", "muted-meta", L.staleServerNote || L.signals.warmup));
    return;
  }

  const activeTraces = tierSelectedKeys ? traces.filter((t) => tierSelectedKeys.has(t.key)) : traces;
  const valPool = activeTraces.flatMap((t) => t.values).filter(isValidNum);
  if ((tierSelectedKeys === null || tierSelectedKeys.has("micro")) && activeTraces.some((t) => t.key === "micro" && t.values.some(isValidNum))) {
    valPool.push(microRed + 2.0);
  }
  const yMin = Math.max(0.0, Math.min(...(valPool.length ? valPool : [0.0])) - 1.5);
  const yMax = Math.min(100.0, Math.max(...(valPool.length ? valPool : [45.0])) + 3.0);
  const ySpan = Math.max(4.0, yMax - yMin);

  const sx = (i) => (n === 1 ? padL + plotW / 2 : padL + (i / (n - 1)) * plotW);
  const sy = (v) => padT + (1.0 - (v - yMin) / ySpan) * plotH;
  const geomList = activeTraces.map((tr) => ({ tr, ...buildContiguousRuns(tr.values, sx, sy) }));

  const legend = buildMultiSelectLegend(
    traces,
    tierSelectedKeys,
    (next) => { tierSelectedKeys = next; },
    L,
    () => renderIndexTierShareChart(host, turnoverSummary, ctx, opts)
  );
  const hintNode = el("div", "rrg-guide-note", L.concTierHint || "");

  mountInteractiveChart(host, {
    width: W,
    height: H,
    cssHeight: H,
    headerSlot: legend,
    footerSlot: hintNode,
    showCrosshairV: true,
    padTop: padT,
    padBottom: padB,

    draw({ bgLayer, dataLayer }) {
      bgLayer.appendChild(svgEl("rect", { x: padL, y: padT, width: plotW, height: plotH, fill: "rgba(15, 23, 42, 0.45)", stroke: "#26334d", "stroke-width": "1" }));

      if (microRed >= yMin && microRed <= yMax) {
        const yRed = sy(microRed);
        bgLayer.appendChild(svgEl("line", { x1: padL, y1: yRed.toFixed(1), x2: W - padR, y2: yRed.toFixed(1), stroke: "#ef4444", "stroke-width": "1.15", "stroke-dasharray": "4,3" }));
      }

      [0, 0.25, 0.5, 0.75, 1.0].map((f) => yMin + ySpan * f).forEach((yv) => {
        const y = sy(yv);
        bgLayer.appendChild(svgEl("line", { x1: padL, y1: y.toFixed(1), x2: W - padR, y2: y.toFixed(1), stroke: "#1e293b", "stroke-width": "1" }));
        const lbl = svgEl("text", { x: padL - 7, y: (y + 3.5).toFixed(1), fill: "#94a3b8", "font-size": "10", "text-anchor": "end" });
        lbl.textContent = `${yv.toFixed(ySpan < 10 ? 1 : 0)}%`;
        bgLayer.appendChild(lbl);
      });

      geomList.forEach(({ tr, runs, singles }) => {
        runs.forEach((run) => {
          const ptsStr = run.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
          dataLayer.appendChild(svgEl("polyline", { points: ptsStr, fill: "none", stroke: tr.color, "stroke-width": tr.width, "stroke-dasharray": tr.dash }));
          const lastP = run[run.length - 1];
          dataLayer.appendChild(svgEl("circle", { cx: lastP.x.toFixed(1), cy: lastP.y.toFixed(1), r: "3.5", fill: tr.color, stroke: "#0b1120", "stroke-width": "1.3" }));
        });
        singles.forEach((pt) => {
          dataLayer.appendChild(svgEl("circle", { cx: pt.x.toFixed(1), cy: pt.y.toFixed(1), r: "3.9", fill: tr.color, stroke: "#0b1120", "stroke-width": "1.3" }));
        });
      });

      const tickIndices = n >= 3 ? [0, Math.floor((n - 1) / 2), n - 1] : [0, n - 1];
      tickIndices.forEach((idx) => {
        const dt = resolveDateAt(idx, n, dates, availableDates, selectedAsOf);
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
      let curveIdx = 0;
      let bestDist = Infinity;
      geomList.forEach((g, gIdx) => {
        const y = g.yAtIdx[idx];
        if (y !== null && Math.abs(y - svgY) < bestDist) {
          bestDist = Math.abs(y - svgY);
          curveIdx = gIdx;
        }
      });
      return { idx, curveIdx };
    },

    hitKey: (hit) => `${hit.idx}:${hit.curveIdx}`,

    describeHit(hit, isPinned) {
      const i = hit.idx;
      const dt = resolveDateAt(i, n, dates, availableDates, selectedAsOf);
      const posTag = i === n - 1 ? ` (${L.tipLatest})` : i === 0 ? ` (${L.tipStart})` : "";
      const tn = allATn[i];
      const focusG = geomList[hit.curveIdx] || geomList[0];
      const py = focusG && isValidNum(focusG.yAtIdx[i]) ? focusG.yAtIdx[i] : padT + plotH / 2;

      const rows = [[L.tipDate, `${dt}${posTag}`]];
      activeTraces.forEach((t) => {
        if (isValidNum(t.values[i])) {
          rows.push([t.label, fmtShareAndYi(t.values[i], tn, isEn)]);
        }
      });
      if (isValidNum(divShare[i])) {
        rows.push([L.tierLegDiv || (isEn ? "CSI Dividend" : "中证红利"), fmtShareAndYi(divShare[i], tn, isEn)]);
      }

      const byKey = Object.fromEntries(traces.map((t) => [t.key, t.values[i]]));
      const hasTierObs = isValidNum(byKey.micro) || isValidNum(byKey.csi300) || isValidNum(byKey.bse50);
      const microHot = isValidNum(byKey.micro) && byKey.micro >= microRed;
      const megaSupport = isValidNum(byKey.csi300) && byKey.csi300 >= 32.0;
      const bseMania = isValidNum(byKey.bse50) && byKey.bse50 >= 2.5;
      const badgeText = !hasTierObs
        ? (L.signals && L.signals.warmup) || "WARMUP"
        : microHot
          ? (L.tierVerdictMicroHot || "⚠️ 微盘过热拥挤 (>=48%)")
          : bseMania
            ? (L.tierVerdictBseHot || "🔥 北证30cm游资亢奋 (>=2.5%)")
            : megaSupport
              ? (L.tierVerdictMega || "🛡️ 大盘权重虹吸 (>=32%)")
              : (L.tierVerdictBalanced || "⚖️ 大小盘分层轮动均衡");
      const badgeColor = !hasTierObs ? "#94a3b8" : microHot ? "#ef4444" : bseMania ? "#f97316" : megaSupport ? "#38bdf8" : "#10b981";

      return {
        color: focusG ? focusG.tr.color : "#38bdf8",
        title: focusG ? `${focusG.tr.label} · ${L.concTipTierTitle || (isEn ? "Turnover Share" : "占全A成交去向")}` : (L.concTipTierTitle || "成交去向"),
        rows,
        badgeText,
        badgeColor,
        pinText: isPinned ? L.pinnedNote : L.clickToPin,
        svgX: sx(i),
        svgY: py,
      };
    },
  });
}
