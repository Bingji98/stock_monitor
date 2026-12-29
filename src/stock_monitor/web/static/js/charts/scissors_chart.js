/**
 * Multi-Horizon Barbell Return Scissors Chart (`charts/scissors_chart.js`)
 * ========================================================================
 * Renders `#scissors-chart` from `M5.31` canonical `extra.series_list`
 * (`Broad Tech 20D`, `Broad Tech 60D`, and `Pure A-Share Tech 20D` excess spreads vs CSI Dividend)
 * with additive/subtractive curve pills, 2D nearest-curve hover snapping, and modal zoom support.
 */

import { mountInteractiveChart, nearestIndexOnX } from "../chart_engine.js";
import { el, fmtNum, fmtSigned, resolveSessionDate, svgEl } from "../dom.js";
import { findFirstValidIndex } from "./window_slice.js";
import { attachDragZoomBrush, sliceDateRange } from "./zoom_brush.js";

let scissorsSelectedKeys = null; // null === [ALL]

export function renderScissorsChart(host, barbellMod, ctx, opts = {}) {
  host.replaceChildren();
  const { L, lookbackWin, availableDates, selectedAsOf } = ctx;
  const m31 = ((barbellMod && barbellMod.readings) || []).find((r) => r.indicator_id === "M5.31");
  if (!m31) {
    return;
  }

  const ex = m31.extra || {};
  const rawSeriesList = Array.isArray(ex.series_list) ? ex.series_list : [];
  const allDates = ex.history_dates || [];
  const totalLen = Math.max(0, ...rawSeriesList.map((s) => (s.values || []).length));
  if (!rawSeriesList.length || totalLen < 2) {
    host.appendChild(el("p", "muted-meta", (L.signals && L.signals.warmup) || "WARMUP"));
    return;
  }

  const expanded = !!opts.expanded;
  const modalState = opts.modalState || null;
  const mDims = opts.modalDims || null;
  const W = expanded ? (mDims ? mDims.width : 1320) : 640;
  const H = expanded ? (mDims ? mDims.height : 660) : 315;
  const PAD_L = 52;
  const PAD_R = 20;
  const PAD_T = 22;
  const PAD_B = 34;
  const plotW = W - PAD_L - PAD_R;
  const plotH = H - PAD_T - PAD_B;

  let effN = Math.min(totalLen, Math.max(2, Number(lookbackWin) || 30));
  let sDates = allDates.length >= effN ? allDates.slice(-effN) : [];

  const traces = rawSeriesList.map((s, idx) => {
    const rawV = s.values || [];
    const tail = rawV.slice(-effN);
    const padNulls = Math.max(0, effN - tail.length);
    return {
      key: s.key || `s${idx}`,
      label: s.label || s.label_zh || s.label_en || s.key,
      color: s.color || (idx === 0 ? "#f59e0b" : idx === 1 ? "#38bdf8" : "#10b981"),
      values: padNulls > 0 ? [...new Array(padNulls).fill(null), ...tail] : tail,
      pct3y: s.percentile_3y !== undefined ? s.percentile_3y : (idx === 0 ? m31.percentile_3y : null),
    };
  });
  const scLead = findFirstValidIndex(traces.map((t) => t.values), effN);
  if (scLead > 0 && effN - scLead >= 2) {
    if (sDates.length === effN) sDates = sDates.slice(scLead);
    traces.forEach((t) => { t.values = t.values.slice(scLead); });
    effN -= scLead;
  }
  const scZoom = expanded && modalState ? sliceDateRange(sDates, modalState.zoomRange) : null;
  if (scZoom) {
    sDates = sDates.slice(scZoom.startIdx, scZoom.endIdx + 1);
    traces.forEach((t) => { t.values = t.values.slice(scZoom.startIdx, scZoom.endIdx + 1); });
    effN = sDates.length;
  }

  const validKeys = new Set(traces.map((t) => t.key));
  if (scissorsSelectedKeys) {
    const kept = [...scissorsSelectedKeys].filter((k) => validKeys.has(k));
    scissorsSelectedKeys = kept.length && kept.length < traces.length ? new Set(kept) : null;
  }
  const activeTraces = scissorsSelectedKeys ? traces.filter((t) => scissorsSelectedKeys.has(t.key)) : traces;

  const legend = el("div", "rrg-legend");
  const allBtn = el(
    "button",
    scissorsSelectedKeys === null ? "rrg-legend-item active" : "rrg-legend-item muted",
    L.seriesAll || "全部"
  );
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

  const finitePool = activeTraces
    .flatMap((t) => t.values)
    .filter((v) => v !== null && v !== undefined && Number.isFinite(Number(v)))
    .map(Number);
  const rawMin = Math.min(0.0, ...(finitePool.length ? finitePool : [-8.0]));
  const rawMax = Math.max(0.0, ...(finitePool.length ? finitePool : [8.0]));
  const padV = Math.max(2.0, (rawMax - rawMin) * 0.14);
  const minV = rawMin - padV;
  const maxV = rawMax + padV;

  const sx = (i) => (effN === 1 ? PAD_L + plotW / 2 : PAD_L + (i / (effN - 1)) * plotW);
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
      polyEl: null,
    };
  });

  const hintNode = el("div", "rrg-guide-note", L.scissorsHint);

  const scissorsChart = mountInteractiveChart(host, {
    width: W,
    height: H,
    cssHeight: H,
    headerSlot: legend,
    footerSlot: hintNode,
    showCrosshairV: true,
    padTop: PAD_T,
    padBottom: PAD_B,

    draw({ bgLayer, dataLayer }) {
      bgLayer.appendChild(
        svgEl("rect", { x: PAD_L, y: PAD_T, width: plotW, height: plotH, fill: "rgba(15, 23, 42, 0.45)", stroke: "#26334d", "stroke-width": "1" })
      );

      for (let step = 0; step <= 4; step += 1) {
        const val = minV + ((maxV - minV) * step) / 4;
        const gy = sy(val);
        bgLayer.appendChild(svgEl("line", { x1: PAD_L, y1: gy.toFixed(1), x2: W - PAD_R, y2: gy.toFixed(1), stroke: "#1e293b", "stroke-width": "1" }));
        const yTxt = svgEl("text", { x: PAD_L - 6, y: (gy + 4).toFixed(1), fill: "#94a3b8", "font-size": "10", "text-anchor": "end" });
        yTxt.textContent = `${val.toFixed(1)}%`;
        bgLayer.appendChild(yTxt);
      }

      const yZero = sy(0.0);
      bgLayer.appendChild(
        svgEl("line", { x1: PAD_L, y1: yZero.toFixed(1), x2: W - PAD_R, y2: yZero.toFixed(1), stroke: "#64748b", "stroke-width": "1.3", "stroke-dasharray": "4,3" })
      );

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
        if (tc.pts.length === 0) return;
        if (tc.pts.length >= 2) {
          if (tc.tr.key === "scissors_20d" || tc.tr.key === "sp20") {
            const areaPts = `${tc.pts[0].x.toFixed(1)},${yZero.toFixed(1)} ${tc.ptsStr} ${tc.pts[tc.pts.length - 1].x.toFixed(1)},${yZero.toFixed(1)}`;
            dataLayer.appendChild(svgEl("polygon", { points: areaPts, fill: "rgba(245, 158, 11, 0.11)" }));
          }
          const polyEl = svgEl("polyline", {
            points: tc.ptsStr,
            fill: "none",
            stroke: tc.tr.color,
            "stroke-width": tIdx === 0 ? "2.2" : "1.75",
            "stroke-dasharray": tc.tr.key.includes("60d") ? "5,3" : "none",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
          });
          tc.polyEl = polyEl;
          dataLayer.appendChild(polyEl);
        }
        const lastP = tc.pts[tc.pts.length - 1];
        dataLayer.appendChild(
          svgEl("circle", { cx: lastP.x.toFixed(1), cy: lastP.y.toFixed(1), r: tIdx === 0 ? "4.4" : "3.4", fill: tc.tr.color, stroke: "#0b1120", "stroke-width": "1.4" })
        );
      });
    },

    hitTest(svgX, svgY) {
      if (svgX < PAD_L - 10 || svgX > W - PAD_R + 10 || svgY < PAD_T - 10 || svgY > H - PAD_B + 12) return null;
      let ptIdx = nearestIndexOnX(svgX, PAD_L, plotW, effN);
      if (!traceCoords.some((tc) => tc.yAtIdx[ptIdx] !== null)) {
        let nearIdx = -1;
        let nearGap = Infinity;
        for (let i = 0; i < effN; i += 1) {
          if (traceCoords.some((tc) => tc.yAtIdx[i] !== null)) {
            const g = Math.abs(i - ptIdx);
            if (g < nearGap) {
              nearGap = g;
              nearIdx = i;
            }
          }
        }
        if (nearIdx < 0) return null;
        ptIdx = nearIdx;
      }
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

    onHighlight(hit, { activePath }) {
      if (!hit || traceCoords.length < 2) {
        activePath.style.display = "none";
        traceCoords.forEach((tc) => {
          if (tc.polyEl) tc.polyEl.setAttribute("opacity", "1");
        });
        return;
      }
      traceCoords.forEach((tc, cIdx) => {
        if (tc.polyEl) tc.polyEl.setAttribute("opacity", cIdx === hit.curveIdx ? "1" : "0.3");
      });
      const focusTc = traceCoords[hit.curveIdx];
      if (focusTc && focusTc.pts.length >= 2) {
        activePath.setAttribute("points", focusTc.ptsStr);
        activePath.setAttribute("stroke", focusTc.tr.color);
        activePath.setAttribute("stroke-width", expanded ? "3.2" : "2.7");
        activePath.setAttribute("stroke-dasharray", focusTc.tr.key.includes("60d") ? "5,3" : "none");
        activePath.style.display = "";
      } else {
        activePath.style.display = "none";
      }
    },

    describeHit(hit, isPinned) {
      const idx = hit.ptIdx;
      const focusTc = traceCoords[hit.curveIdx] || traceCoords[0];
      const curVal = focusTc ? focusTc.tr.values[idx] : null;
      const hasVal = curVal !== null && curVal !== undefined && Number.isFinite(Number(curVal));
      const prevVal = focusTc && idx > 0 ? focusTc.tr.values[idx - 1] : null;
      const hasPrev = prevVal !== null && prevVal !== undefined && Number.isFinite(Number(prevVal));
      const py = focusTc && Number.isFinite(focusTc.yAtIdx[idx]) ? focusTc.yAtIdx[idx] : sy(0);
      const dtStr = sDates.length === effN ? sDates[idx] : resolveSessionDate(idx, effN, availableDates, selectedAsOf);
      const posTag = idx === effN - 1 ? ` (${L.tipLatest})` : idx === 0 ? ` (${L.tipStart})` : "";

      const rows = [];
      if (dtStr) rows.push([L.tipDate, `${dtStr}${posTag}`]);
      if (hasVal) {
        rows.push([L.sparkValueLbl || L.scissorsSpreadLbl, `${fmtSigned(curVal, 2)}%`]);
      }
      if (hasVal && hasPrev) {
        rows.push([L.concTipDodLbl || "DoD", `${fmtSigned(Number(curVal) - Number(prevVal), 2)}pp`]);
      }
      if (idx === effN - 1 && focusTc && focusTc.tr.pct3y !== null && focusTc.tr.pct3y !== undefined) {
        rows.push([L.pct3y, `${fmtNum(focusTc.tr.pct3y, 0)}%`]);
      }
      const techAhead = hasVal && Number(curVal) >= 0;
      return {
        color: focusTc ? focusTc.tr.color : "#f59e0b",
        title: focusTc ? focusTc.tr.label : L.scissorsSpreadLbl,
        rows,
        badgeText: !hasVal
          ? (L.signals && L.signals.warmup) || "WARMUP"
          : techAhead
            ? L.scissorsTechLead
            : L.scissorsDivLead,
        badgeColor: !hasVal ? "#94a3b8" : techAhead ? "#fbbf24" : "#34d399",
        pinText: isPinned ? L.pinnedNote : L.clickToPin,
        svgX: sx(idx),
        svgY: py,
      };
    },
  });
  if (expanded && modalState && typeof modalState.onZoom === "function" && sDates.length >= 3) {
    attachDragZoomBrush(scissorsChart.svg, { width: W, height: H, padL: PAD_L, padR: PAD_R, padT: PAD_T, padB: PAD_B, dates: sDates, onZoom: modalState.onZoom });
  }
}
