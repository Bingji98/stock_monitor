/**
 * Modular Chart 2: Reusable Interactive Time-Series & Multi-Horizon Scissors Chart (`time_series_chart.js`)
 * =========================================================================================================
 * Powers `#scissors-chart` (absorbing `M5.31` Broad Tech 20D, Broad Tech 60D, and Pure A-Share Tech 20D
 * Return Scissors with interactive pill switchers & 2D curve snapping) plus generic 1D time-series charts.
 */

import { mountInteractiveChart, nearestIndexOnX } from "../chart_engine.js";
import { el, fmtNum, fmtSigned, resolveSessionDate, svgEl } from "../dom.js";

let scissorsSelectedKeys = null; // null === [ALL]

/**
 * Generic interactive 1D time-series chart with baseline, area shading, Y/X ticks & vertical scanline.
 */
export function renderTimeSeriesChart(host, opts) {
  const {
    values,
    unit = "%",
    lineColor = "#f59e0b",
    fillColor = "rgba(245, 158, 11, 0.13)",
    baselineValue = 0,
    summaryText = "",
    hintText = "",
    seriesDates = [],
    availableDates = [],
    selectedAsOf = "",
    L,
    formatTooltip,
    expanded = false,
    modalDims = null,
  } = opts;

  host.replaceChildren();
  if (!values || !values.length) return;

  const W = expanded ? (modalDims ? modalDims.width : 1320) : 620;
  const H = expanded ? (modalDims ? modalDims.height : 660) : 315;
  const PAD_L = 46, PAD_R = 20, PAD_T = 28, PAD_B = 34;
  const plotW = W - PAD_L - PAD_R;
  const plotH = H - PAD_T - PAD_B;

  const rawMin = Math.min(baselineValue, ...values);
  const rawMax = Math.max(baselineValue, ...values);
  const padV = Math.max(1.5, (rawMax - rawMin) * 0.14);
  const minV = rawMin - padV;
  const maxV = rawMax + padV;

  const sx = (i) => PAD_L + (i / Math.max(1, values.length - 1)) * plotW;
  const sy = (v) => H - PAD_B - ((v - minV) / Math.max(1e-6, maxV - minV)) * plotH;
  const pxPts = values.map((v, i) => [sx(i), sy(v)]);

  const hintNode = hintText ? el("div", "rrg-guide-note", hintText) : null;

  mountInteractiveChart(host, {
    width: W,
    height: H,
    cssHeight: H,
    footerSlot: hintNode,
    showCrosshairV: true,
    padTop: PAD_T,
    padBottom: PAD_B,

    draw({ bgLayer, dataLayer }) {
      bgLayer.appendChild(svgEl("rect", { x: PAD_L, y: PAD_T, width: plotW, height: plotH, fill: "rgba(15, 23, 42, 0.45)", stroke: "#26334d", "stroke-width": "1" }));

      for (let step = 0; step <= 4; step++) {
        const val = minV + ((maxV - minV) * step) / 4;
        const gy = sy(val);
        bgLayer.appendChild(svgEl("line", { x1: PAD_L, y1: gy, x2: W - PAD_R, y2: gy, stroke: "#1e293b", "stroke-width": "1" }));
        const yTxt = svgEl("text", { x: PAD_L - 6, y: gy + 4, fill: "#94a3b8", "font-size": "10", "text-anchor": "end" });
        yTxt.textContent = `${val.toFixed(1)}${unit}`;
        bgLayer.appendChild(yTxt);
      }

      const yBase = sy(baselineValue);
      bgLayer.appendChild(svgEl("line", { x1: PAD_L, y1: yBase, x2: W - PAD_R, y2: yBase, stroke: "#64748b", "stroke-width": "1.2", "stroke-dasharray": "4,3" }));

      const xIdxs = [0, Math.floor((values.length - 1) / 2), values.length - 1];
      const seenIdx = new Set();
      xIdxs.forEach((xi) => {
        if (seenIdx.has(xi)) return;
        seenIdx.add(xi);
        const dtLbl = (seriesDates && seriesDates.length === values.length)
          ? seriesDates[xi]
          : resolveSessionDate(xi, values.length, availableDates, selectedAsOf);
        if (!dtLbl) return;
        const anchor = xi === 0 ? "start" : xi === values.length - 1 ? "end" : "middle";
        const xTxt = svgEl("text", { x: sx(xi), y: H - 10, fill: "#64748b", "font-size": "9.5", "text-anchor": anchor });
        xTxt.textContent = dtLbl;
        bgLayer.appendChild(xTxt);
      });

      const polyPts = pxPts.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
      const areaPts = `${sx(0).toFixed(1)},${yBase.toFixed(1)} ${polyPts} ${sx(values.length - 1).toFixed(1)},${yBase.toFixed(1)}`;
      dataLayer.appendChild(svgEl("polygon", { points: areaPts, fill: fillColor }));
      dataLayer.appendChild(svgEl("polyline", { points: polyPts, fill: "none", stroke: lineColor, "stroke-width": "2.2", "stroke-linecap": "round", "stroke-linejoin": "round" }));

      const [lx, ly] = pxPts[pxPts.length - 1];
      dataLayer.appendChild(svgEl("circle", { cx: lx, cy: ly, r: "4.6", fill: lineColor, stroke: "#0b1120", "stroke-width": "1.6" }));

      if (summaryText) {
        const topLbl = svgEl("text", { x: PAD_L + 6, y: PAD_T - 9, fill: "#cbd5e1", "font-size": "11" });
        topLbl.textContent = summaryText;
        dataLayer.appendChild(topLbl);
      }
    },

    hitTest(svgX, svgY) {
      if (svgX < PAD_L - 10 || svgX > W - PAD_R + 10 || svgY < PAD_T - 10 || svgY > H - PAD_B + 12) {
        return null;
      }
      const ptIdx = nearestIndexOnX(svgX, PAD_L, plotW, values.length);
      return { ptIdx };
    },

    hitKey: (hit) => String(hit.ptIdx),

    describeHit(hit, isPinned) {
      const idx = hit.ptIdx;
      const val = values[idx];
      const [px, py] = pxPts[idx];
      const dtStr = (seriesDates && seriesDates.length === values.length)
        ? seriesDates[idx]
        : resolveSessionDate(idx, values.length, availableDates, selectedAsOf);
      const posTag = idx === values.length - 1 ? ` (${L.tipLatest})` : (idx === 0 ? ` (${L.tipStart})` : "");

      return formatTooltip({
        idx,
        val,
        dateLabel: dtStr ? `${dtStr}${posTag}` : "",
        svgX: px,
        svgY: py,
        isPinned,
      });
    },
  });
}

/**
 * Multi-Horizon Barbell Return Scissors (`#scissors-chart`), absorbing all curves from `M5.31`
 * (`Broad 20D`, `Broad 60D`, `A-Share Tech 20D`) while keeping 1D fallback for legacy fixtures.
 */
export function renderScissorsChart(host, barbellMod, ctx, opts = {}) {
  const { L, lookbackWin, availableDates, selectedAsOf } = ctx;
  const m31 = (barbellMod && barbellMod.readings || []).find((r) => r.indicator_id === "M5.31");
  if (!m31) {
    host.replaceChildren();
    return;
  }

  const ex = m31.extra || {};
  const rawSeriesList = ex.series_list || [];
  const allDates = ex.history_dates || [];

  // Fallback for minimal single-series test fixtures without `series_list`
  if (rawSeriesList.length < 2) {
    const allVals = ex.history_values || [];
    const vals = allVals.slice(-lookbackWin);
    const sDates = allDates.length === allVals.length ? allDates.slice(-lookbackWin) : [];
    if (!vals.length) {
      host.replaceChildren();
      return;
    }
    const winMin = Math.min(...vals);
    const winMax = Math.max(...vals);
    const latestVal = vals[vals.length - 1];
    const summaryText = `${L.scissorsNote}: ${fmtSigned(latestVal, 2)}% (${L.pct3y}: ${fmtNum(m31.percentile_3y, 0)}%)`;

    renderTimeSeriesChart(host, {
      values: vals,
      seriesDates: sDates,
      unit: "%",
      lineColor: "#f59e0b",
      fillColor: "rgba(245, 158, 11, 0.12)",
      baselineValue: 0,
      summaryText,
      hintText: L.scissorsHint,
      availableDates,
      selectedAsOf,
      L,
      expanded: !!opts.expanded,
      modalDims: opts.modalDims || null,
      formatTooltip({ val, dateLabel, svgX, svgY, isPinned }) {
        const rows = [];
        if (dateLabel) rows.push([L.tipDate, dateLabel]);
        rows.push([L.scissorsSpreadLbl, `${fmtSigned(val, 2)}%`]);
        rows.push([L.scissorsRangeLbl, `${fmtSigned(winMin, 2)}% ~ ${fmtSigned(winMax, 2)}%`]);
        rows.push([L.pct3y, `${fmtNum(m31.percentile_3y, 0)}%`]);
        const techAhead = val >= 0;
        return {
          color: techAhead ? "#f59e0b" : "#10b981",
          title: L.scissorsSpreadLbl,
          rows,
          badgeText: techAhead ? L.scissorsTechLead : L.scissorsDivLead,
          badgeColor: techAhead ? "#fbbf24" : "#34d399",
          pinText: isPinned ? L.pinnedNote : L.clickToPin,
          svgX,
          svgY,
        };
      },
    });
    return;
  }

  host.replaceChildren();
  const expanded = !!opts.expanded;
  const mDims = opts.modalDims || null;
  const W = expanded ? (mDims ? mDims.width : 1320) : 640;
  const H = expanded ? (mDims ? mDims.height : 660) : 315;
  const PAD_L = 52, PAD_R = 20, PAD_T = 22, PAD_B = 34;
  const plotW = W - PAD_L - PAD_R;
  const plotH = H - PAD_T - PAD_B;

  const totalLen = Math.max(0, ...rawSeriesList.map((s) => (s.values || []).length));
  if (totalLen === 0) {
    host.replaceChildren();
    return;
  }
  const effN = Math.min(totalLen, Math.max(2, Number(lookbackWin) || 30));
  const sDates = allDates.length >= effN ? allDates.slice(-effN) : [];

  const traces = rawSeriesList.map((s, idx) => {
    const rawV = s.values || [];
    const tail = rawV.slice(-effN);
    const padNulls = Math.max(0, effN - tail.length);
    return {
      key: s.key || `s${idx}`,
      label: s.label || s.label_zh || s.label_en || s.key,
      color: s.color || (idx === 0 ? "#f59e0b" : idx === 1 ? "#38bdf8" : "#10b981"),
      values: padNulls > 0 ? [...new Array(padNulls).fill(null), ...tail] : tail,
      pct3y: s.percentile_3y,
    };
  });

  const validKeys = new Set(traces.map((t) => t.key));
  if (scissorsSelectedKeys) {
    const kept = [...scissorsSelectedKeys].filter((k) => validKeys.has(k));
    scissorsSelectedKeys = kept.length && kept.length < traces.length ? new Set(kept) : null;
  }
  const activeTraces = scissorsSelectedKeys ? traces.filter((t) => scissorsSelectedKeys.has(t.key)) : traces;

  const legend = el("div", "rrg-legend");
  const allBtn = el("button", scissorsSelectedKeys === null ? "rrg-legend-item active" : "rrg-legend-item muted", L.seriesAll || "全部");
  allBtn.type = "button";
  allBtn.addEventListener("click", () => {
    scissorsSelectedKeys = null;
    renderScissorsChart(host, barbellMod, ctx, opts);
  });
  legend.appendChild(allBtn);

  traces.forEach((tr) => {
    const isSel = scissorsSelectedKeys === null || scissorsSelectedKeys.has(tr.key);
    const btn = el("button", isSel ? "rrg-legend-item active" : "rrg-legend-item muted");
    btn.type = "button";
    const dot = el("span", "rrg-dot");
    dot.style.background = tr.color;
    btn.appendChild(dot);
    const lastFinite = [...tr.values].reverse().find((v) => v !== null && v !== undefined && Number.isFinite(Number(v)));
    const valSuffix = lastFinite !== undefined ? ` ${fmtSigned(lastFinite, 1)}%` : "";
    btn.appendChild(el("span", "", `${tr.label}${valSuffix}`));
    btn.addEventListener("click", () => {
      if (scissorsSelectedKeys === null) {
        scissorsSelectedKeys = new Set([tr.key]);
      } else if (scissorsSelectedKeys.has(tr.key)) {
        scissorsSelectedKeys.delete(tr.key);
        if (scissorsSelectedKeys.size === 0) scissorsSelectedKeys = null;
      } else {
        scissorsSelectedKeys.add(tr.key);
        if (scissorsSelectedKeys.size === traces.length) scissorsSelectedKeys = null;
      }
      renderScissorsChart(host, barbellMod, ctx, opts);
    });
    legend.appendChild(btn);
  });

  const finitePool = activeTraces.flatMap((t) => t.values).filter((v) => v !== null && v !== undefined && Number.isFinite(Number(v))).map(Number);
  const rawMin = Math.min(0.0, ...(finitePool.length ? finitePool : [-8.0]));
  const rawMax = Math.max(0.0, ...(finitePool.length ? finitePool : [8.0]));
  const padV = Math.max(2.0, (rawMax - rawMin) * 0.14);
  const minV = rawMin - padV;
  const maxV = rawMax + padV;

  const sx = (i) => PAD_L + (i / Math.max(1, effN - 1)) * plotW;
  const sy = (v) => PAD_T + (1.0 - (v - minV) / Math.max(1e-6, maxV - minV)) * plotH;

  const traceCoords = activeTraces.map((tr) => {
    const pts = [];
    const yAtIdx = new Array(effN).fill(null);
    tr.values.forEach((v, i) => {
      if (v !== null && v !== undefined && Number.isFinite(Number(v))) {
        const y = sy(Number(v));
        pts.push({ idx: i, x: sx(i), y, val: Number(v) });
        yAtIdx[i] = y;
      }
    });
    return {
      tr,
      pts,
      yAtIdx,
      ptsStr: pts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" "),
    };
  });

  const hintNode = el("div", "rrg-guide-note", L.scissorsHint);

  mountInteractiveChart(host, {
    width: W,
    height: H,
    cssHeight: H,
    headerSlot: legend,
    footerSlot: hintNode,
    showCrosshairV: true,
    padTop: PAD_T,
    padBottom: PAD_B,

    draw({ bgLayer, dataLayer }) {
      bgLayer.appendChild(svgEl("rect", { x: PAD_L, y: PAD_T, width: plotW, height: plotH, fill: "rgba(15, 23, 42, 0.45)", stroke: "#26334d", "stroke-width": "1" }));

      for (let step = 0; step <= 4; step++) {
        const val = minV + ((maxV - minV) * step) / 4;
        const gy = sy(val);
        bgLayer.appendChild(svgEl("line", { x1: PAD_L, y1: gy.toFixed(1), x2: W - PAD_R, y2: gy.toFixed(1), stroke: "#1e293b", "stroke-width": "1" }));
        const yTxt = svgEl("text", { x: PAD_L - 6, y: (gy + 4).toFixed(1), fill: "#94a3b8", "font-size": "10", "text-anchor": "end" });
        yTxt.textContent = `${val.toFixed(1)}%`;
        bgLayer.appendChild(yTxt);
      }

      const yZero = sy(0.0);
      bgLayer.appendChild(svgEl("line", { x1: PAD_L, y1: yZero.toFixed(1), x2: W - PAD_R, y2: yZero.toFixed(1), stroke: "#64748b", "stroke-width": "1.3", "stroke-dasharray": "4,3" }));

      [0, Math.floor((effN - 1) / 2), effN - 1].forEach((xi, posIdx, arr) => {
        if (posIdx > 0 && xi === arr[posIdx - 1]) return;
        const dtLbl = sDates.length === effN ? sDates[xi] : resolveSessionDate(xi, effN, availableDates, selectedAsOf);
        if (!dtLbl) return;
        const anchor = xi === 0 ? "start" : xi === effN - 1 ? "end" : "middle";
        const xTxt = svgEl("text", { x: sx(xi).toFixed(1), y: H - 10, fill: "#64748b", "font-size": "9.5", "text-anchor": anchor });
        xTxt.textContent = dtLbl;
        bgLayer.appendChild(xTxt);
      });

      traceCoords.forEach((tc, tIdx) => {
        if (tc.pts.length < 2) return;
        if (tIdx === 0) {
          const areaPts = `${tc.pts[0].x.toFixed(1)},${yZero.toFixed(1)} ${tc.ptsStr} ${tc.pts[tc.pts.length - 1].x.toFixed(1)},${yZero.toFixed(1)}`;
          dataLayer.appendChild(svgEl("polygon", { points: areaPts, fill: "rgba(245, 158, 11, 0.11)" }));
        }
        dataLayer.appendChild(
          svgEl("polyline", {
            points: tc.ptsStr,
            fill: "none",
            stroke: tc.tr.color,
            "stroke-width": tIdx === 0 ? "2.2" : "1.75",
            "stroke-dasharray": tc.tr.key.includes("60d") ? "5,3" : "none",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
          })
        );
        const lastP = tc.pts[tc.pts.length - 1];
        dataLayer.appendChild(svgEl("circle", { cx: lastP.x.toFixed(1), cy: lastP.y.toFixed(1), r: tIdx === 0 ? "4.4" : "3.4", fill: tc.tr.color, stroke: "#0b1120", "stroke-width": "1.4" }));
      });
    },

    hitTest(svgX, svgY) {
      if (svgX < PAD_L - 10 || svgX > W - PAD_R + 10 || svgY < PAD_T - 10 || svgY > H - PAD_B + 12) return null;
      const ptIdx = nearestIndexOnX(svgX, PAD_L, plotW, effN);
      let bestIdx = 0;
      let bestDist = Infinity;
      traceCoords.forEach((tc, cIdx) => {
        const y = tc.yAtIdx[ptIdx];
        if (y !== null && Math.abs(y - svgY) < bestDist) {
          bestDist = Math.abs(y - svgY);
          bestIdx = cIdx;
        }
      });
      return { ptIdx, curveIdx: bestIdx };
    },

    hitKey: (hit) => `${hit.ptIdx}:${hit.curveIdx}`,

    describeHit(hit, isPinned) {
      const idx = hit.ptIdx;
      const focusTc = traceCoords[hit.curveIdx] || traceCoords[0];
      const curVal = focusTc ? focusTc.tr.values[idx] : 0;
      const py = focusTc && Number.isFinite(focusTc.yAtIdx[idx]) ? focusTc.yAtIdx[idx] : sy(0);
      const dtStr = sDates.length === effN ? sDates[idx] : resolveSessionDate(idx, effN, availableDates, selectedAsOf);
      const posTag = idx === effN - 1 ? ` (${L.tipLatest})` : idx === 0 ? ` (${L.tipStart})` : "";

      const rows = [];
      if (dtStr) rows.push([L.tipDate, `${dtStr}${posTag}`]);
      traceCoords.forEach((tc) => {
        const v = tc.tr.values[idx];
        if (v !== null && v !== undefined && Number.isFinite(Number(v))) {
          rows.push([tc.tr.label, `${fmtSigned(v, 2)}%`]);
        }
      });
      if (focusTc && focusTc.tr.pct3y !== null && focusTc.tr.pct3y !== undefined) {
        rows.push([L.pct3y, `${fmtNum(focusTc.tr.pct3y, 0)}%`]);
      }
      const techAhead = Number(curVal || 0) >= 0;
      return {
        color: focusTc ? focusTc.tr.color : "#f59e0b",
        title: focusTc ? focusTc.tr.label : L.scissorsSpreadLbl,
        rows,
        badgeText: techAhead ? L.scissorsTechLead : L.scissorsDivLead,
        badgeColor: techAhead ? "#fbbf24" : "#34d399",
        pinText: isPinned ? L.pinnedNote : L.clickToPin,
        svgX: sx(idx),
        svgY: py,
      };
    },
  });
}
