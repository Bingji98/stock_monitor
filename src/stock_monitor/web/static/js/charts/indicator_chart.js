/**
 * Multi-Series & Semantic-Y Interactive Indicator Chart (`indicator_chart.js`)
 * =============================================================================
 * Renders every indicator card (compact mode) and its full-page zoomed view (modal mode) with:
 *   1. Physical semantic Y-axis ticks & threshold/zero/pivot reference lines (`axis_scale.js`)
 *   2. Multi-series overlay (`[全部 / All]` shared-Y or dual Left/Right Y-axes) + clickable switcher pills
 *   3. One-click `⛶ 放大 / Zoom` button + double-click shortcut opening `#chart-zoom-modal`
 */

import { computeSemanticAxis, formatAxisTick } from "../axis_scale.js";
import { mountInteractiveChart, nearestIndexOnX } from "../chart_engine.js";
import { openChartModal } from "../chart_modal.js";
import { el, fmtNum, fmtSigned, resolveSessionDate, signalColor, svgEl } from "../dom.js";

// Persist user-selected sub-series pill per indicator across lookback / lang switches
const selectedTraceByIndicator = new Map();

function refToneColor(tone) {
  if (tone === "bull") return "#10b981";
  if (tone === "bear") return "#ef4444";
  if (tone === "warn") return "#f59e0b";
  return "#475569";
}

function sliceTraces(reading, win, fallbackValues, fallbackDates) {
  const ex = reading.extra || {};
  const allDates = ex.history_dates || fallbackDates || [];
  const allPrimary = ex.history_values || fallbackValues || [];
  const rawTraces = Array.isArray(ex.series_list) && ex.series_list.length >= 2
    ? ex.series_list
    : [
        {
          key: "primary",
          label: reading.name,
          unit: reading.unit || "",
          color: signalColor(reading.signal),
          values: allPrimary,
          axis_spec: ex.axis_spec || { mode: "level_band", unit: reading.unit || "", min_span: 1.0 },
        },
      ];

  const totalLen = allPrimary.length;
  const startIdx = Math.max(0, totalLen - win);
  const dates = allDates.length === totalLen ? allDates.slice(startIdx) : (fallbackDates || []).slice(-win);
  const traces = rawTraces.map((t, idx) => ({
    key: t.key || `s${idx}`,
    label: t.label || t.key || `S${idx + 1}`,
    unit: t.unit ?? reading.unit ?? "",
    color: idx === 0 && rawTraces.length === 1 ? signalColor(reading.signal) : (t.color || "#38bdf8"),
    values: (t.values || []).slice(startIdx),
    axisSpec: t.axis_spec || ex.axis_spec || { mode: "level_band", unit: t.unit || "", min_span: 1.0 },
  }));
  return { dates, traces };
}

export function renderIndicatorStage(stageHost, reading, ctx, opts = {}) {
  const { expanded = false, winOverride = null } = opts;
  const { L, availableDates, selectedAsOf } = ctx;
  const effWin = winOverride || ctx.lookbackWin || 30;
  const ex = reading.extra || {};
  const { dates, traces } = sliceTraces(reading, effWin, opts.fallbackValues, opts.fallbackDates);

  stageHost.replaceChildren();
  const count = traces[0] ? traces[0].values.length : 0;
  if (count < 2) {
    const col = signalColor(reading.signal);
    const svg = svgEl("svg", { viewBox: "0 0 320 64", width: "100%", height: "64" });
    svg.appendChild(svgEl("line", { x1: "14", y1: "32", x2: "306", y2: "32", stroke: "#334155", "stroke-width": "1", "stroke-dasharray": "3,3" }));
    svg.appendChild(svgEl("circle", { cx: "288", cy: "32", r: "4.5", fill: col, stroke: "#0b1120", "stroke-width": "1.5" }));
    const lbl = svgEl("text", { x: "16", y: "24", fill: "#94a3b8", "font-size": "10" });
    lbl.textContent = L.livePointSnap || "● Live point-in-time feed";
    svg.appendChild(lbl);
    stageHost.appendChild(svg);
    return;
  }

  const hasMulti = traces.length >= 2;
  let activeKey = selectedTraceByIndicator.get(reading.indicator_id) || "all";
  if (activeKey !== "all" && !traces.some((t) => t.key === activeKey)) {
    activeKey = "all";
  }

  // Toolbar: sub-series switcher pills (left) + Zoom button (right, when not already in modal)
  const toolbar = el("div", "ind-chart-toolbar");
  const pillGroup = el("div", "ind-series-pills");
  if (hasMulti) {
    const allBtn = el("button", activeKey === "all" ? "series-pill active" : "series-pill", L.seriesAll || "全部");
    allBtn.type = "button";
    allBtn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      selectedTraceByIndicator.set(reading.indicator_id, "all");
      renderIndicatorStage(stageHost, reading, ctx, opts);
    });
    pillGroup.appendChild(allBtn);

    traces.forEach((tr) => {
      const btn = el("button", activeKey === tr.key ? "series-pill active" : "series-pill");
      btn.type = "button";
      const dot = el("span", "series-pill-dot");
      dot.style.backgroundColor = tr.color;
      btn.appendChild(dot);
      btn.appendChild(el("span", "", tr.label));
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        selectedTraceByIndicator.set(reading.indicator_id, tr.key);
        renderIndicatorStage(stageHost, reading, ctx, opts);
      });
      pillGroup.appendChild(btn);
    });
  } else {
    const axisTag = el("span", "ind-axis-tag", reading.unit ? `Y: ${reading.unit}` : "");
    pillGroup.appendChild(axisTag);
  }
  toolbar.appendChild(pillGroup);

  if (!expanded) {
    const zoomBtn = el("button", "btn-chart-zoom", L.zoomBtn || "⛶ 放大");
    zoomBtn.type = "button";
    zoomBtn.setAttribute("title", L.zoomHint || "全屏放大查看完整刻度与多线细节");
    zoomBtn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      openIndicatorZoomModal(reading, ctx);
    });
    toolbar.appendChild(zoomBtn);
  }
  stageHost.appendChild(toolbar);

  const visibleTraces = activeKey === "all" ? traces : traces.filter((t) => t.key === activeKey);
  const primaryUnit = visibleTraces[0].unit;
  const hasRightAxis = visibleTraces.length > 1 && visibleTraces.some((t) => t.unit !== primaryUnit);

  const mDims = opts.modalDims || null;
  const W = expanded ? (mDims ? mDims.width : 1320) : 336;
  const H = expanded ? (mDims ? mDims.height : 660) : 96;
  const PAD_L = expanded ? 64 : 40;
  const PAD_R = hasRightAxis ? (expanded ? 64 : 38) : (expanded ? 28 : 8);
  const PAD_T = expanded ? 20 : 8;
  const PAD_B = expanded ? 34 : 10;
  const plotW = W - PAD_L - PAD_R;
  const plotH = H - PAD_T - PAD_B;

  const leftTraces = hasRightAxis ? visibleTraces.filter((t) => t.unit === primaryUnit) : visibleTraces;
  const rightTraces = hasRightAxis ? visibleTraces.filter((t) => t.unit !== primaryUnit) : [];

  const leftValues = leftTraces.flatMap((t) => t.values);
  const leftSpec = visibleTraces.length === 1 ? visibleTraces[0].axisSpec : (ex.axis_spec || visibleTraces[0].axisSpec);
  const leftAxis = computeSemanticAxis(leftValues, leftSpec, { tickCount: expanded ? 5 : 3 });

  const rightAxis = rightTraces.length
    ? computeSemanticAxis(
        rightTraces.flatMap((t) => t.values),
        rightTraces[0].axisSpec,
        { tickCount: expanded ? 5 : 3 }
      )
    : null;

  const sx = (i) => PAD_L + (i / Math.max(1, count - 1)) * plotW;
  const syLeft = (v) => PAD_T + (1.0 - (v - leftAxis.min) / leftAxis.span) * plotH;
  const syRight = (v) => (rightAxis ? PAD_T + (1.0 - (v - rightAxis.min) / rightAxis.span) * plotH : syLeft(v));

  const svgContainer = el("div", expanded ? "ind-svg-expanded" : "ind-svg-compact");
  if (!expanded) {
    svgContainer.addEventListener("dblclick", () => openIndicatorZoomModal(reading, ctx));
  }
  stageHost.appendChild(svgContainer);

  const traceCoords = visibleTraces.map((tr) => {
    const useRight = hasRightAxis && tr.unit !== primaryUnit;
    const mapY = useRight ? syRight : syLeft;
    const pts = [];
    tr.values.forEach((v, idx) => {
      if (v !== null && v !== undefined && Number.isFinite(Number(v))) {
        pts.push({ idx, x: sx(idx), y: mapY(Number(v)), val: Number(v) });
      }
    });
    return { tr, useRight, pts };
  });

  mountInteractiveChart(svgContainer, {
    width: W,
    height: H,
    cssHeight: H,
    showCrosshairV: true,
    padTop: PAD_T,
    padBottom: PAD_B,

    draw({ bgLayer, dataLayer }) {
      // 1. Horizontal grid & Left Y-axis tick labels
      leftAxis.ticks.forEach((tv) => {
        const y = syLeft(tv);
        bgLayer.appendChild(svgEl("line", {
          x1: PAD_L,
          y1: y.toFixed(1),
          x2: W - PAD_R,
          y2: y.toFixed(1),
          stroke: "#1e293b",
          "stroke-width": "0.9",
        }));
        const lbl = svgEl("text", {
          x: (PAD_L - 4).toFixed(1),
          y: (y + 3).toFixed(1),
          fill: "#94a3b8",
          "font-size": expanded ? "11" : "8.6",
          "text-anchor": "end",
          class: "axis-tick-label",
        });
        lbl.textContent = formatAxisTick(tv, leftAxis.unit);
        bgLayer.appendChild(lbl);
      });

      // 2. Optional Right Y-axis tick labels (when mixed-unit [All] mode is active)
      if (rightAxis && rightTraces.length) {
        rightAxis.ticks.forEach((tv) => {
          const y = syRight(tv);
          const rLbl = svgEl("text", {
            x: (W - PAD_R + 4).toFixed(1),
            y: (y + 3).toFixed(1),
            fill: rightTraces[0].color,
            "font-size": expanded ? "11" : "8.4",
            "text-anchor": "start",
            class: "axis-tick-label axis-tick-right",
          });
          rLbl.textContent = formatAxisTick(tv, rightAxis.unit);
          bgLayer.appendChild(rLbl);
        });
      }

      // 3. Semantic reference / equilibrium / threshold lines
      leftAxis.refLines.forEach((rl) => {
        const ry = syLeft(rl.value);
        const rCol = refToneColor(rl.tone);
        bgLayer.appendChild(svgEl("line", {
          x1: PAD_L,
          y1: ry.toFixed(1),
          x2: W - PAD_R,
          y2: ry.toFixed(1),
          stroke: rCol,
          "stroke-width": rl.tone === "neutral" ? "1.1" : "1.0",
          "stroke-dasharray": rl.tone === "neutral" ? "4,3" : "2,3",
          opacity: "0.78",
        }));
        if (expanded && rl.label) {
          const rt = svgEl("text", {
            x: (PAD_L + 6).toFixed(1),
            y: Math.max(PAD_T + 10, ry - 4).toFixed(1),
            fill: rCol,
            "font-size": "10.5",
          });
          rt.textContent = rl.label;
          bgLayer.appendChild(rt);
        }
      });

      // 4. X-axis date ticks in expanded fullscreen mode
      if (expanded && dates.length >= 2) {
        const xTicks = [0, Math.floor((dates.length - 1) * 0.25), Math.floor((dates.length - 1) * 0.5), Math.floor((dates.length - 1) * 0.75), dates.length - 1];
        Array.from(new Set(xTicks)).forEach((ti) => {
          const tx = sx(ti);
          const dtLbl = svgEl("text", {
            x: tx.toFixed(1),
            y: (H - 8).toFixed(1),
            fill: "#94a3b8",
            "font-size": "11",
            "text-anchor": ti === 0 ? "start" : (ti === dates.length - 1 ? "end" : "middle"),
          });
          dtLbl.textContent = dates[ti] || "";
          bgLayer.appendChild(dtLbl);
        });
      }

      // 5. Series curves (area fill when solo; crisp multi-line overlay when multi)
      traceCoords.forEach(({ tr, useRight, pts }, tIdx) => {
        if (pts.length < 2) return;
        const col = visibleTraces.length === 1 && activeKey === "all" ? signalColor(reading.signal) : tr.color;
        if (visibleTraces.length === 1) {
          const baseLineY = leftAxis.pivot !== null && leftAxis.pivot >= leftAxis.min && leftAxis.pivot <= leftAxis.max
            ? syLeft(leftAxis.pivot)
            : (H - PAD_B);
          const areaStr = [
            `${pts[0].x.toFixed(1)},${baseLineY.toFixed(1)}`,
            ...pts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`),
            `${pts[pts.length - 1].x.toFixed(1)},${baseLineY.toFixed(1)}`,
          ].join(" ");
          dataLayer.appendChild(svgEl("polygon", { points: areaStr, fill: col, opacity: "0.12" }));
        }

        const polyAttrs = {
          points: pts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" "),
          fill: "none",
          stroke: col,
          "stroke-width": expanded ? (tIdx === 0 ? "2.4" : "1.8") : (count > 180 ? "1.35" : (tIdx === 0 ? "1.85" : "1.4")),
          "stroke-linecap": "round",
          "stroke-linejoin": "round",
          class: "series-curve",
        };
        if (useRight) {
          polyAttrs["stroke-dasharray"] = "4,2.5";
        }
        dataLayer.appendChild(svgEl("polyline", polyAttrs));

        const lastPt = pts[pts.length - 1];
        dataLayer.appendChild(svgEl("circle", {
          cx: lastPt.x.toFixed(1),
          cy: lastPt.y.toFixed(1),
          r: expanded ? "4.0" : "2.7",
          fill: col,
        }));
      });
    },

    hitTest(svgX, svgY) {
      if (svgX < PAD_L - 6 || svgX > W - PAD_R + 6 || svgY < 0 || svgY > H) return null;
      const ptIdx = nearestIndexOnX(svgX, PAD_L, plotW, count);
      return { ptIdx };
    },

    hitKey: (hit) => `${activeKey}:${hit.ptIdx}`,

    describeHit(hit, isPinned) {
      const idx = hit.ptIdx;
      const px = sx(idx);
      const firstValid = traceCoords[0] && traceCoords[0].pts.find((p) => p.idx === idx);
      const py = firstValid ? firstValid.y : (PAD_T + plotH * 0.5);
      const dtStr = (dates && dates.length === count)
        ? dates[idx]
        : resolveSessionDate(idx, count, availableDates, selectedAsOf);
      const posTag = idx === count - 1 ? ` (${L.tipLatest})` : (idx === 0 ? ` (${L.tipStart})` : "");

      const rows = [];
      if (dtStr) rows.push([L.tipDate, `${dtStr}${posTag}`]);
      traceCoords.forEach(({ tr }) => {
        const v = tr.values[idx];
        if (v !== null && v !== undefined && Number.isFinite(Number(v))) {
          const u = tr.unit ? ` ${tr.unit}` : "";
          rows.push([tr.label, `${fmtNum(v, 2)}${u}`]);
        }
      });
      if (traceCoords.length === 1) {
        const curRaw = traceCoords[0].tr.values[idx];
        const vals = traceCoords[0].tr.values.filter((v) => v !== null && v !== undefined && Number.isFinite(Number(v)));
        if (vals.length && idx !== count - 1 && curRaw !== null && curRaw !== undefined && Number.isFinite(Number(curRaw))) {
          const diff = vals[vals.length - 1] - Number(curRaw);
          const u = traceCoords[0].tr.unit ? ` ${traceCoords[0].tr.unit}` : "";
          rows.push([L.sparkVsLatestLbl, `${fmtSigned(diff, 2)}${u}`]);
        }
      }

      return {
        color: signalColor(reading.signal),
        title: `[${reading.indicator_id}] ${reading.name}`,
        rows,
        pinText: isPinned ? L.pinnedNote : L.clickToPin,
        svgX: px,
        svgY: py,
      };
    },
  });
}

export function openIndicatorZoomModal(reading, ctx) {
  const { L } = ctx;
  const valTxt = reading.raw_value !== null && reading.raw_value !== undefined
    ? `${fmtNum(reading.raw_value, 2)} ${reading.unit || ""}`
    : "";
  openChartModal({
    title: `[${reading.indicator_id}] ${reading.name}`,
    subtitle: valTxt ? `${L.sparkValueLbl || "Value"}: ${valTxt}  |  ${reading.interpretation || ""}` : (reading.interpretation || ""),
    docHref: `/guide#${encodeURIComponent(reading.indicator_id)}`,
    initialWin: ctx.lookbackWin || 30,
    showWindowSelector: true,
    L,
    renderBody(stageEl, modalWin, modalDims) {
      renderIndicatorStage(
        stageEl,
        reading,
        { ...ctx, lookbackWin: modalWin },
        { expanded: true, winOverride: modalWin, modalDims }
      );
    },
  });
}
