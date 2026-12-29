/**
 * Modular Chart 5: All-A Pareto Concentration & Index Cap/Board Share Charts (`concentration_chart.js`)
 * ====================================================================================================
 * Powers the 2nd row of the Top Liquidity Observatory:
 *   1. `renderParetoConcentrationChart` (`#pareto-conc-chart`):
 *      - Complete 100%-partition head-to-tail order: Top 5% → Top 10% → 10%-50% Mid-Tier → Bottom 50% Tail (+ 40D Corr ρ)
 *      - Conservation identity: `Top 10% + [10%..50%] + Bottom 50% == 100%` (with `Top 5%` nested inside `Top 10%`).
 *      - 2D nearest-curve hover snapping, polyline highlight/dimming, and single-curve focused tooltip.
 *   2. `renderIndexTierShareChart` (`#index-tier-chart`):
 *      - Strict head-to-tail cap & board selection order:
 *        SSE 50 → CSI 300 → CSI 500 → CSI 1000 → Micro-Cap Residual → ChiNext → STAR 50 → BSE 50
 *      - 2D nearest-curve hover snapping, polyline highlight/dimming, and single-curve focused tooltip (% + 亿元).
 */

import { mountInteractiveChart, nearestIndexOnX } from "../chart_engine.js";
import { el, fmtNum, fmtSigned, resolveSessionDate, svgEl } from "../dom.js";
import { findFirstValidIndex } from "./window_slice.js";
import { attachDragZoomBrush, sliceDateRange } from "./zoom_brush.js";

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
  return { runs, singles, yAtIdx, polyEls: [] };
}

function findRunPtsStrAt(runs, idx) {
  for (const run of runs) {
    if (idx >= run[0].idx && idx <= run[run.length - 1].idx) {
      return run.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
    }
  }
  if (runs.length) {
    const last = runs[runs.length - 1];
    return last.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
  }
  return "";
}

function resolveDateAt(idx, n, winDates, availableDates, selectedAsOf) {
  if (winDates && winDates.length === n) return winDates[idx];
  return resolveSessionDate(idx, n, availableDates, selectedAsOf);
}

function fmtYiAmt(pctVal, allATnVal, isEn) {
  if (!isValidNum(pctVal) || !isValidNum(allATnVal) || Number(allATnVal) <= 0) return null;
  const yi = Number(pctVal) * Number(allATnVal) * 100.0;
  return isEn ? `${fmtNum(yi / 10.0, 1)}B` : `${Math.round(yi).toLocaleString("en-US")}亿`;
}

function resolveNearestValidIdx(targets, rawIdx, n) {
  if (targets.some((g) => g.yAtIdx[rawIdx] !== null)) return rawIdx;
  let best = -1;
  let bestGap = Infinity;
  for (let i = 0; i < n; i += 1) {
    if (targets.some((g) => g.yAtIdx[i] !== null)) {
      const gap = Math.abs(i - rawIdx);
      if (gap < bestGap) {
        bestGap = gap;
        best = i;
      }
    }
  }
  return best;
}

function highlightFocusedTarget(targets, focusIdx, hitIdx, activePath, expanded) {
  if (focusIdx === null || focusIdx < 0 || targets.length < 2) {
    activePath.style.display = "none";
    targets.forEach((g) => g.polyEls.forEach((p) => p.setAttribute("opacity", "1")));
    return;
  }
  targets.forEach((g, idx) => {
    const op = idx === focusIdx ? "1" : "0.28";
    g.polyEls.forEach((p) => p.setAttribute("opacity", op));
  });
  const focusG = targets[focusIdx];
  const ptsStr = focusG ? findRunPtsStrAt(focusG.runs, hitIdx) : "";
  if (focusG && ptsStr) {
    activePath.setAttribute("points", ptsStr);
    activePath.setAttribute("stroke", focusG.tr.color);
    activePath.setAttribute("stroke-width", expanded ? "3.2" : "2.65");
    activePath.setAttribute("stroke-dasharray", focusG.tr.dash || "none");
    activePath.style.display = "";
  } else {
    activePath.style.display = "none";
  }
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

  let n = Math.min(allDates.length, Math.max(2, Number(lookbackWin) || 30));
  const cut = allDates.length - n;
  let dates = allDates.slice(cut);
  let allATn = sliceNullable(hist.all_a_turnover_tn, cut, n);
  const top5Red = Number(hist.top5_red_line_pct || 48.0);

  const expanded = !!opts.expanded;
  const modalState = opts.modalState || null;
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

  const rawTop10 = sliceNullable(hist.top10_conc_pct, cut, n);
  const rawBot50 = sliceNullable(hist.bottom50_conc_pct, cut, n);
  const rawMid = sliceNullable(hist.mid10_50_conc_pct, cut, n);
  const midValues = rawMid.map((v, idx) => {
    if (v !== null) return v;
    if (rawTop10[idx] !== null && rawBot50[idx] !== null) {
      return Number(Math.max(0.0, Math.min(100.0, 100.0 - rawTop10[idx] - rawBot50[idx])).toFixed(2));
    }
    return null;
  });

  // Strict head-to-tail 100%-partition order: Top 5% (nested) -> Top 10% -> 10%-50% Mid-Tier -> Bottom 50% Tail
  const topTraces = [
    { key: "top5", label: L.concLegTop5 || (isEn ? "Top 5% (~260)" : "前5%核心(~260只)"), color: "#38bdf8", dash: "none", width: "2.25", area: true, values: sliceNullable(hist.top5_conc_pct, cut, n) },
    { key: "top10", label: L.concLegTop10 || (isEn ? "Top 10% (~520)" : "前10%头部(~520只)"), color: "#a78bfa", dash: "none", width: "1.95", values: rawTop10 },
    { key: "mid10_50", label: L.concLegMid10_50 || (isEn ? "10%–50% Mid (~2080)" : "10%-50%中坚(~2080只)"), color: "#fb7185", dash: "4,3", width: "1.95", values: midValues },
    { key: "bot50", label: L.concLegBot50 || (isEn ? "Bottom 50% (~2600)" : "后50%长尾(~2600只)"), color: "#10b981", dash: "none", width: "1.9", values: rawBot50 },
  ];
  let corrValues = sliceNullable(hist.pairwise_corr, cut, n);
  const corrTrace = {
    key: "corr",
    label: L.concLegCorr || (isEn ? "40D Corr ρ" : "40D个股相关性ρ"),
    color: "#f59e0b",
    dash: "none",
    width: "1.85",
    isCorr: true,
    values: corrValues,
  };

  const anyData = topTraces.some((t) => t.values.some(isValidNum)) || corrValues.some(isValidNum);
  if (!anyData) {
    host.appendChild(el("p", "muted-meta", L.signals.warmup));
    return;
  }
  const pLead = findFirstValidIndex([...topTraces.map((t) => t.values), corrValues], n);
  if (pLead > 0 && n - pLead >= 2) {
    dates = dates.slice(pLead);
    allATn = allATn.slice(pLead);
    topTraces.forEach((t) => { t.values = t.values.slice(pLead); });
    corrValues = corrValues.slice(pLead);
    corrTrace.values = corrValues;
    n = dates.length;
  }
  const pZoom = expanded && modalState ? sliceDateRange(dates, modalState.zoomRange) : null;
  if (pZoom) {
    dates = dates.slice(pZoom.startIdx, pZoom.endIdx + 1);
    allATn = allATn.slice(pZoom.startIdx, pZoom.endIdx + 1);
    topTraces.forEach((t) => { t.values = t.values.slice(pZoom.startIdx, pZoom.endIdx + 1); });
    corrValues = corrValues.slice(pZoom.startIdx, pZoom.endIdx + 1);
    corrTrace.values = corrValues;
    n = dates.length;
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
  const corrGeom = { tr: corrTrace, ...buildContiguousRuns(corrValues, sx, syCorr) };
  const hoverTargets = [...topGeom, ...(corrPool.length ? [corrGeom] : [])];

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
  corrChip.appendChild(el("span", "", `${corrTrace.label}${lastCorr !== null ? ` ${fmtNum(lastCorr, 2)}` : ""}`));
  legend.appendChild(corrChip);

  const hintNode = el("div", "rrg-guide-note", L.concParetoHint || "");

  const paretoChart = mountInteractiveChart(host, {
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

      // Render translucent area fills before polylines so Top-1% line stays crisp above Top-5% area
      topGeom.forEach(({ tr, runs }) => {
        if (!tr.area) return;
        runs.forEach((run) => {
          const ptsStr = run.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
          const areaStr = `${run[0].x.toFixed(1)},${topY1} ${ptsStr} ${run[run.length - 1].x.toFixed(1)},${topY1}`;
          dataLayer.appendChild(svgEl("polygon", { points: areaStr, fill: "rgba(56, 189, 248, 0.11)" }));
        });
      });

      topGeom.forEach((g) => {
        const { tr, runs, singles } = g;
        runs.forEach((run) => {
          const ptsStr = run.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
          const polyEl = svgEl("polyline", { points: ptsStr, fill: "none", stroke: tr.color, "stroke-width": tr.width, "stroke-dasharray": tr.dash });
          g.polyEls.push(polyEl);
          dataLayer.appendChild(polyEl);
          const lastP = run[run.length - 1];
          dataLayer.appendChild(svgEl("circle", { cx: lastP.x.toFixed(1), cy: lastP.y.toFixed(1), r: tr.area ? "4.2" : "3.2", fill: tr.color, stroke: "#0b1120", "stroke-width": "1.3" }));
        });
        singles.forEach((pt) => {
          dataLayer.appendChild(svgEl("circle", { cx: pt.x.toFixed(1), cy: pt.y.toFixed(1), r: "4.0", fill: tr.color, stroke: "#0b1120", "stroke-width": "1.4" }));
        });
      });

      corrGeom.runs.forEach((run) => {
        const ptsStr = run.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
        const polyEl = svgEl("polyline", { points: ptsStr, fill: "none", stroke: "#f59e0b", "stroke-width": "1.85" });
        corrGeom.polyEls.push(polyEl);
        dataLayer.appendChild(polyEl);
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
      const rawIdx = nearestIndexOnX(svgX, padL, plotW, n);
      const idx = resolveNearestValidIdx(hoverTargets, rawIdx, n);
      if (idx < 0) return null;
      let focusIdx = 0;
      let bestDist = Infinity;
      hoverTargets.forEach((g, gIdx) => {
        const y = g.yAtIdx[idx];
        if (y !== null && Math.abs(y - svgY) < bestDist) {
          bestDist = Math.abs(y - svgY);
          focusIdx = gIdx;
        }
      });
      return { idx, focusIdx };
    },

    hitKey: (hit) => `${hit.idx}:${hit.focusIdx}`,

    onHighlight(hit, { activePath }) {
      highlightFocusedTarget(hoverTargets, hit ? hit.focusIdx : null, hit ? hit.idx : 0, activePath, expanded);
    },

    describeHit(hit, isPinned) {
      const i = hit.idx;
      const dt = resolveDateAt(i, n, dates, availableDates, selectedAsOf);
      const posTag = i === n - 1 ? ` (${L.tipLatest})` : i === 0 ? ` (${L.tipStart})` : "";
      const tn = allATn[i];
      const focusG = hoverTargets[hit.focusIdx] || hoverTargets[0];
      const tr = focusG.tr;
      const curVal = tr.values[i];
      const prevVal = i > 0 ? tr.values[i - 1] : null;
      const py = isValidNum(focusG.yAtIdx[i]) ? focusG.yAtIdx[i] : (topY0 + topY1) / 2;

      const rows = [[L.tipDate, `${dt}${posTag}`]];
      let badgeText = "";
      let badgeColor = tr.color;

      if (tr.isCorr) {
        if (isValidNum(curVal)) {
          rows.push([L.sparkValueLbl || (isEn ? "Reading" : "当前读数"), `${fmtNum(curVal, 3)} ρ`]);
          if (isValidNum(prevVal)) {
            rows.push([L.concTipDodLbl || (isEn ? "DoD Change" : "较前日变动"), `${fmtSigned(curVal - prevVal, 3)} ρ`]);
          }
          if (curVal >= 0.6) {
            badgeText = L.concVerdictLockstep || "⚠️ 系统性同跌踩踏预警";
            badgeColor = "#f59e0b";
          }
        }
      } else if (isValidNum(curVal)) {
        rows.push([L.concTipShareLbl || (isEn ? "Turnover Share" : "贡献成交占比"), `${fmtNum(curVal, 2)}%`]);
        const yiStr = fmtYiAmt(curVal, tn, isEn);
        if (yiStr) {
          rows.push([L.concTipAmtLbl || (isEn ? "Turnover" : "对应成交额"), yiStr]);
        }
        if (isValidNum(prevVal)) {
          rows.push([L.concTipDodLbl || (isEn ? "DoD Change" : "较前日变动"), `${fmtSigned(curVal - prevVal, 2)}pp`]);
        }
        if (tr.key === "top5") {
          badgeText = curVal >= top5Red ? (L.concVerdictSiphon || "⚠️ 头部极致虹吸预警") : (L.concVerdictHealthy || "🟢 筹码分布均衡健康");
          badgeColor = curVal >= top5Red ? "#ef4444" : "#10b981";
        }
      }

      return {
        color: tr.color,
        title: tr.label,
        rows,
        badgeText,
        badgeColor,
        pinText: isPinned ? L.pinnedNote : L.clickToPin,
        svgX: sx(i),
        svgY: py,
      };
    },
  });
  if (expanded && modalState && typeof modalState.onZoom === "function" && dates.length >= 3) {
    attachDragZoomBrush(paretoChart.svg, { width: W, height: H, padL, padR, padT: topY0, padB, dates, onZoom: modalState.onZoom });
  }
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

  let n = Math.min(allDates.length, Math.max(2, Number(lookbackWin) || 30));
  const cut = allDates.length - n;
  let dates = allDates.slice(cut);
  let allATn = sliceNullable(hist.all_a_turnover_tn, cut, n);
  const microRed = Number(hist.micro_red_line_pct || 48.0);

  const expanded = !!opts.expanded;
  const modalState = opts.modalState || null;
  const mDims = opts.modalDims || null;
  const W = expanded ? (mDims ? mDims.width : 1320) : 640;
  const H = expanded ? (mDims ? mDims.height : 660) : 292;
  const padL = 52;
  const padR = 20;
  const padT = 18;
  const padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  // Strict head-to-tail cap-tier & board order: SSE 50 -> CSI 300 -> CSI 500 -> CSI 1000 -> Micro-Cap -> ChiNext -> STAR 50 -> BSE 50
  const traces = [
    { key: "sse50", label: L.tierLeg50 || (isEn ? "SSE 50 (subset)" : "上证50(内嵌)"), color: "#f59e0b", dash: "4,3", width: "1.7", values: sliceNullable(hist.sse50_share_pct, cut, n) },
    { key: "csi300", label: L.tierLeg300 || (isEn ? "CSI 300" : "沪深300"), color: "#38bdf8", dash: "none", width: "2.15", values: sliceNullable(hist.csi300_share_pct, cut, n) },
    { key: "csi500", label: L.tierLeg500 || (isEn ? "CSI 500" : "中证500"), color: "#10b981", dash: "none", width: "1.85", values: sliceNullable(hist.csi500_share_pct, cut, n) },
    { key: "csi1000", label: L.tierLeg1000 || (isEn ? "CSI 1000" : "中证1000"), color: "#a78bfa", dash: "none", width: "1.9", values: sliceNullable(hist.csi1000_share_pct, cut, n) },
    { key: "micro", label: L.tierLegMicro || (isEn ? "Micro-Cap Residual" : "微盘及2000+残差"), color: "#fb7185", dash: "none", width: "2.15", values: sliceNullable(hist.micro_cap_share_pct, cut, n) },
    { key: "chinext", label: L.tierLegChiNext || (isEn ? "ChiNext" : "创业板指"), color: "#22d3ee", dash: "none", width: "1.75", values: sliceNullable(hist.chinext_share_pct, cut, n) },
    { key: "star50", label: L.tierLegStar50 || (isEn ? "STAR 50" : "科创50"), color: "#c084fc", dash: "3,2", width: "1.7", values: sliceNullable(hist.star50_share_pct, cut, n) },
    { key: "bse50", label: L.tierLegBse50 || (isEn ? "BSE 50 (30cm)" : "北证50(30cm)"), color: "#f97316", dash: "none", width: "1.7", decimals: 2, values: sliceNullable(hist.bse50_share_pct, cut, n) },
  ];

  const hasAnyTier = traces.some((t) => t.values.some(isValidNum));
  if (!hasAnyTier) {
    host.appendChild(el("p", "muted-meta", L.signals.warmup));
    return;
  }
  const tLead = findFirstValidIndex(traces.map((t) => t.values), n);
  if (tLead > 0 && n - tLead >= 2) {
    dates = dates.slice(tLead);
    allATn = allATn.slice(tLead);
    traces.forEach((t) => { t.values = t.values.slice(tLead); });
    n = dates.length;
  }
  const tZoom = expanded && modalState ? sliceDateRange(dates, modalState.zoomRange) : null;
  if (tZoom) {
    dates = dates.slice(tZoom.startIdx, tZoom.endIdx + 1);
    allATn = allATn.slice(tZoom.startIdx, tZoom.endIdx + 1);
    traces.forEach((t) => { t.values = t.values.slice(tZoom.startIdx, tZoom.endIdx + 1); });
    n = dates.length;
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

  const tierChart = mountInteractiveChart(host, {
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

      geomList.forEach((g) => {
        const { tr, runs, singles } = g;
        runs.forEach((run) => {
          const ptsStr = run.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
          const polyEl = svgEl("polyline", { points: ptsStr, fill: "none", stroke: tr.color, "stroke-width": tr.width, "stroke-dasharray": tr.dash });
          g.polyEls.push(polyEl);
          dataLayer.appendChild(polyEl);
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
      const rawIdx = nearestIndexOnX(svgX, padL, plotW, n);
      const idx = resolveNearestValidIdx(geomList, rawIdx, n);
      if (idx < 0) return null;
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

    onHighlight(hit, { activePath }) {
      highlightFocusedTarget(geomList, hit ? hit.curveIdx : null, hit ? hit.idx : 0, activePath, expanded);
    },

    describeHit(hit, isPinned) {
      const i = hit.idx;
      const dt = resolveDateAt(i, n, dates, availableDates, selectedAsOf);
      const posTag = i === n - 1 ? ` (${L.tipLatest})` : i === 0 ? ` (${L.tipStart})` : "";
      const tn = allATn[i];
      const focusG = geomList[hit.curveIdx] || geomList[0];
      const tr = focusG.tr;
      const curVal = tr.values[i];
      const prevVal = i > 0 ? tr.values[i - 1] : null;
      const py = isValidNum(focusG.yAtIdx[i]) ? focusG.yAtIdx[i] : padT + plotH / 2;

      const rows = [[L.tipDate, `${dt}${posTag}`]];
      if (isValidNum(curVal)) {
        rows.push([L.concTipTierTitle || (isEn ? "Share of All-A" : "占全A成交比重"), `${fmtNum(curVal, 2)}%`]);
        const yiStr = fmtYiAmt(curVal, tn, isEn);
        if (yiStr) {
          rows.push([L.concTipAmtLbl || (isEn ? "Turnover" : "对应成交额"), yiStr]);
        }
        if (isValidNum(prevVal)) {
          rows.push([L.concTipDodLbl || (isEn ? "DoD Change" : "较前日变动"), `${fmtSigned(curVal - prevVal, 2)}pp`]);
        }
      }

      let badgeText = "";
      let badgeColor = tr.color;
      if (tr.key === "micro" && isValidNum(curVal) && curVal >= microRed) {
        badgeText = L.tierVerdictMicroHot || "⚠️ 微盘投机过热拥挤";
        badgeColor = "#ef4444";
      } else if (tr.key === "bse50" && isValidNum(curVal) && curVal >= 2.5) {
        badgeText = L.tierVerdictBseHot || "🔥 北证30cm游资亢奋";
        badgeColor = "#f97316";
      } else if (tr.key === "csi300" && isValidNum(curVal) && curVal >= 32.0) {
        badgeText = L.tierVerdictMega || "🛡️ 大盘蓝筹权重虹吸";
        badgeColor = "#38bdf8";
      }

      return {
        color: tr.color,
        title: tr.label,
        rows,
        badgeText,
        badgeColor,
        pinText: isPinned ? L.pinnedNote : L.clickToPin,
        svgX: sx(i),
        svgY: py,
      };
    },
  });
  if (expanded && modalState && typeof modalState.onZoom === "function" && dates.length >= 3) {
    attachDragZoomBrush(tierChart.svg, { width: W, height: H, padL, padR, padT, padB, dates, onZoom: modalState.onZoom });
  }
}
