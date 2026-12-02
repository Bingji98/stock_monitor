/**
 * Modular Chart 3: Interactive Indicator Mini-Sparkline (`sparkline_chart.js`)
 * Powers all 40 indicator cards in Modules 1-5 with hover scanline, date/value tooltip & click-to-pin.
 */

import { mountInteractiveChart, nearestIndexOnX } from "../chart_engine.js?v=mod7";
import { el, fmtNum, fmtSigned, resolveSessionDate, signalColor, svgEl } from "../dom.js";

export function renderInteractiveSparkline(reading, values, ctx, seriesDates = []) {
  const { L, availableDates, selectedAsOf } = ctx;
  const wrap = el("div", "sparkline-host");
  if (!values || values.length < 2) return wrap;

  const W = 280, H = 52, PAD_X = 5, PAD_Y = 7;
  const plotW = W - 2 * PAD_X;
  const plotH = H - 2 * PAD_Y;

  const minV = Math.min(...values);
  const maxV = Math.max(...values);
  const meanV = values.reduce((acc, v) => acc + v, 0) / values.length;
  const latestV = values[values.length - 1];
  const span = Math.max(1e-6, maxV - minV);

  const sx = (i) => PAD_X + (i / (values.length - 1)) * plotW;
  const sy = (v) => H - PAD_Y - ((v - minV) / span) * plotH;
  const pxPts = values.map((v, i) => [sx(i), sy(v)]);
  const col = signalColor(reading.signal);
  const unit = reading.unit ? ` ${reading.unit}` : "";

  mountInteractiveChart(wrap, {
    width: W,
    height: H,
    cssHeight: 52,
    showCrosshairV: true,
    padTop: 2,
    padBottom: 2,

    // Stage 1: Sparkline area, mean dashed line, curve & latest dot
    draw({ bgLayer, dataLayer }) {
      const yMean = sy(meanV);
      bgLayer.appendChild(svgEl("line", {
        x1: PAD_X,
        y1: yMean.toFixed(1),
        x2: W - PAD_X,
        y2: yMean.toFixed(1),
        stroke: "#334155",
        "stroke-width": "1",
        "stroke-dasharray": "3,3",
      }));

      const areaPts = [
        `${pxPts[0][0].toFixed(1)},${(H - 2).toFixed(1)}`,
        ...pxPts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`),
        `${pxPts[pxPts.length - 1][0].toFixed(1)},${(H - 2).toFixed(1)}`,
      ].join(" ");
      dataLayer.appendChild(svgEl("polygon", { points: areaPts, fill: col, opacity: "0.12" }));

      const ptsStr = pxPts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
      dataLayer.appendChild(svgEl("polyline", {
        points: ptsStr,
        fill: "none",
        stroke: col,
        "stroke-width": values.length > 180 ? "1.3" : "1.9",
        "stroke-linecap": "round",
        "stroke-linejoin": "round",
      }));

      const [lx, ly] = pxPts[pxPts.length - 1];
      dataLayer.appendChild(svgEl("circle", { cx: lx.toFixed(1), cy: ly.toFixed(1), r: "3.0", fill: col }));
    },

    // Stage 2: Snap to nearest trading day on hover / click-to-pin
    hitTest(svgX, svgY) {
      if (svgX < 0 || svgX > W || svgY < 0 || svgY > H) return null;
      const ptIdx = nearestIndexOnX(svgX, PAD_X, plotW, values.length);
      return { ptIdx };
    },

    hitKey: (hit) => String(hit.ptIdx),

    describeHit(hit, isPinned) {
      const [px, py] = pxPts[hit.ptIdx];
      const val = values[hit.ptIdx];
      const diffLatest = latestV - val;
      const dtStr = (seriesDates && seriesDates.length === values.length)
        ? seriesDates[hit.ptIdx]
        : resolveSessionDate(hit.ptIdx, values.length, availableDates, selectedAsOf);
      const posTag = hit.ptIdx === values.length - 1 ? ` (${L.tipLatest})` : (hit.ptIdx === 0 ? ` (${L.tipStart})` : "");

      const rows = [];
      if (dtStr) rows.push([L.tipDate, `${dtStr}${posTag}`]);
      rows.push([L.sparkValueLbl, `${fmtNum(val, 2)}${unit}`]);
      if (hit.ptIdx !== values.length - 1) {
        rows.push([L.sparkVsLatestLbl, `${fmtSigned(diffLatest, 2)}${unit}`]);
      }
      rows.push([L.sparkRangeLbl, `${fmtNum(meanV, 2)}  (${fmtNum(minV, 2)} ~ ${fmtNum(maxV, 2)})`]);

      return {
        color: col,
        title: `[${reading.indicator_id}] ${reading.name}`,
        rows,
        pinText: isPinned ? L.pinnedNote : L.clickToPin,
        svgX: px,
        svgY: py,
      };
    },
  });

  return wrap;
}
