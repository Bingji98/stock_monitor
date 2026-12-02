/**
 * Modular Chart 2: Reusable Interactive Time-Series & Spread Chart (`time_series_chart.js`)
 * Powers `#scissors-chart` (Hard Tech minus Dividend 20D Spread) and any future 1D series chart.
 */

import { mountInteractiveChart, nearestIndexOnX } from "../chart_engine.js";
import { el, fmtNum, fmtSigned, resolveSessionDate, svgEl } from "../dom.js";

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

    // Stage 1: Visual canvas
    draw({ bgLayer, dataLayer }) {
      bgLayer.appendChild(svgEl("rect", { x: PAD_L, y: PAD_T, width: plotW, height: plotH, fill: "rgba(15, 23, 42, 0.45)", stroke: "#26334d", "stroke-width": "1" }));

      // Horizontal Y-grid ticks
      for (let step = 0; step <= 4; step++) {
        const val = minV + ((maxV - minV) * step) / 4;
        const py = sy(val);
        bgLayer.appendChild(svgEl("line", { x1: PAD_L, y1: py.toFixed(1), x2: W - PAD_R, y2: py.toFixed(1), stroke: "#1e293b", "stroke-width": "1" }));
        const yTxt = svgEl("text", { x: PAD_L - 6, y: (py + 3.5).toFixed(1), fill: "#64748b", "font-size": "9.5", "text-anchor": "end" });
        yTxt.textContent = `${val.toFixed(1)}${unit}`;
        bgLayer.appendChild(yTxt);
      }

      // Baseline (e.g. 0% neutral line)
      const yBase = sy(baselineValue);
      bgLayer.appendChild(svgEl("line", { x1: PAD_L, y1: yBase.toFixed(1), x2: W - PAD_R, y2: yBase.toFixed(1), stroke: "#64748b", "stroke-width": "1.3", "stroke-dasharray": "4,4" }));

      // Start / Mid / End X-axis session date labels
      const tickIndices = values.length >= 3 ? [0, Math.floor((values.length - 1) / 2), values.length - 1] : [0];
      tickIndices.forEach((idx) => {
        const dt = (seriesDates && seriesDates.length === values.length)
          ? seriesDates[idx]
          : resolveSessionDate(idx, values.length, availableDates, selectedAsOf);
        if (!dt) return;
        const anchor = idx === 0 ? "start" : (idx === values.length - 1 ? "end" : "middle");
        const dTxt = svgEl("text", { x: sx(idx).toFixed(1), y: H - 10, fill: "#94a3b8", "font-size": "10", "text-anchor": anchor });
        dTxt.textContent = dt;
        bgLayer.appendChild(dTxt);
      });

      // Area polygon between curve and baseline
      const polyPts = [
        `${pxPts[0][0].toFixed(1)},${yBase.toFixed(1)}`,
        ...pxPts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`),
        `${pxPts[pxPts.length - 1][0].toFixed(1)},${yBase.toFixed(1)}`,
      ].join(" ");
      dataLayer.appendChild(svgEl("polygon", { points: polyPts, fill: fillColor }));

      // Main curve + latest beacon dot
      const lineStr = pxPts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
      dataLayer.appendChild(svgEl("polyline", {
        points: lineStr,
        fill: "none",
        stroke: lineColor,
        "stroke-width": "2.5",
        "stroke-linecap": "round",
        "stroke-linejoin": "round",
      }));
      const [lx, ly] = pxPts[pxPts.length - 1];
      dataLayer.appendChild(svgEl("circle", { cx: lx.toFixed(1), cy: ly.toFixed(1), r: "5.2", fill: lineColor, stroke: "#0b1120", "stroke-width": "1.8" }));

      if (summaryText) {
        const note = svgEl("text", { x: PAD_L + 8, y: PAD_T + 16, fill: lineColor, "font-size": "11", "font-weight": "600" });
        note.textContent = summaryText;
        dataLayer.appendChild(note);
      }
    },

    // Stage 2: Snap to nearest X session anywhere inside plot bounds
    hitTest(svgX, svgY) {
      if (svgX < PAD_L - 8 || svgX > W - PAD_R + 8 || svgY < PAD_T - 8 || svgY > H - PAD_B + 12) {
        return null;
      }
      const ptIdx = nearestIndexOnX(svgX, PAD_L, plotW, values.length);
      return { ptIdx };
    },

    hitKey: (hit) => String(hit.ptIdx),

    describeHit(hit, isPinned) {
      const [px, py] = pxPts[hit.ptIdx];
      const dtStr = (seriesDates && seriesDates.length === values.length)
        ? seriesDates[hit.ptIdx]
        : resolveSessionDate(hit.ptIdx, values.length, availableDates, selectedAsOf);
      const posTag = hit.ptIdx === values.length - 1 ? ` (${L.tipLatest})` : (hit.ptIdx === 0 ? ` (${L.tipStart})` : "");
      return formatTooltip({
        ptIdx: hit.ptIdx,
        val: values[hit.ptIdx],
        dateLabel: dtStr ? `${dtStr}${posTag}` : posTag,
        svgX: px,
        svgY: py,
        isPinned,
      });
    },
  });
}

/**
 * Specialization for `#scissors-chart` (Module 5 M5.31 Hard Tech minus Dividend 20D Spread).
 */
export function renderScissorsChart(host, barbellMod, ctx, opts = {}) {
  const { L, lookbackWin, availableDates, selectedAsOf } = ctx;
  const m31 = (barbellMod.readings || []).find((r) => r.indicator_id === "M5.31");
  const allVals = (m31 && m31.extra && m31.extra.history_values) || [];
  const allDates = (m31 && m31.extra && m31.extra.history_dates) || [];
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
        title: `[M5.31] ${m31.name}`,
        rows,
        badgeText: techAhead ? L.scissorsTechLead : L.scissorsDivLead,
        badgeColor: techAhead ? "#fbbf24" : "#34d399",
        pinText: isPinned ? L.pinnedNote : L.clickToPin,
        svgX,
        svgY,
      };
    },
  });
}
