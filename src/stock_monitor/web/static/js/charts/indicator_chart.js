/**
 * Multi-Series, Additive-Toggle & Per-Curve Telemetry Indicator Chart (`indicator_chart.js`)
 * ==========================================================================================
 * Renders every indicator card (compact mode) and its full-page zoomed view (modal mode) with:
 *   1. Physical semantic Y-axis ticks & threshold/zero/pivot reference lines (`axis_scale.js`)
 *   2. Additive/subtractive multi-curve selector (`[全部]` + click curve A + click curve B -> overlay A+B;
 *      click active curve again -> remove; deselect last -> restore `[全部]`)
 *   3. Aligned tabular Per-Curve Readout Breakdown below the chart (Name, Reading, Window Δ, 3Y Pct, State)
 *   4. One-click `⛶ 放大 / Zoom` button + double-click shortcut opening `#chart-zoom-modal`
 */

import { computeSemanticAxis, formatAxisTick } from "../axis_scale.js";
import { mountInteractiveChart, nearestIndexOnX } from "../chart_engine.js";
import { openChartModal } from "../chart_modal.js";
import { el, fmtNum, fmtSigned, resolveSessionDate, signalColor, svgEl } from "../dom.js";

// Persist user-selected subset of curve keys per indicator (`Set<string>` when filtered; absent = ALL)
const selectedTracesByIndicator = new Map();

function refToneColor(tone) {
  if (tone === "bull") return "#10b981";
  if (tone === "bear") return "#ef4444";
  if (tone === "warn") return "#f59e0b";
  return "#475569";
}

function normAxisUnit(unit = "") {
  return unit === "pp" ? "%" : String(unit || "");
}

function fmtCurveMetric(val, unit = "") {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
  const num = Number(val);
  const absN = Math.abs(num);
  const dec = absN >= 1000 ? 0 : 2;
  const numStr = fmtNum(num, dec);
  if (!unit) return numStr;
  const tightUnits = new Set(["%", "pp", "x", "z", "σ", "倍", "分", "点", "万亿", "亿"]);
  return tightUnits.has(unit) ? `${numStr}${unit}` : `${numStr} ${unit}`;
}

function fmtSignedCurveMetric(val, unit = "") {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
  const num = Number(val);
  const dec = Math.abs(num) >= 1000 ? 0 : 2;
  const numStr = fmtSigned(num, dec);
  if (!unit) return numStr;
  const tightUnits = new Set(["%", "pp", "x", "z", "σ", "倍", "分", "点", "万亿", "亿"]);
  return tightUnits.has(unit) ? `${numStr}${unit}` : `${numStr} ${unit}`;
}

function fmtCurveDelta(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
  const num = Number(val);
  const dec = Math.abs(num) >= 1000 ? 0 : 2;
  return fmtSigned(num, dec);
}

function pickWindowDelta(summaryItem, slicedValues, effWin) {
  if (summaryItem) {
    const keyMap = {
      7: "delta_7d",
      30: "delta_30d",
      90: "delta_90d",
      180: "delta_180d",
      250: "delta_250d",
      750: "delta_750d",
    };
    const dk = keyMap[effWin] || "delta_30d";
    if (summaryItem[dk] !== undefined && summaryItem[dk] !== null) {
      return Number(summaryItem[dk]);
    }
  }
  if (Array.isArray(slicedValues)) {
    const finite = slicedValues.filter((v) => v !== null && v !== undefined && Number.isFinite(Number(v))).map(Number);
    if (finite.length >= 2) {
      return finite[finite.length - 1] - finite[0];
    }
  }
  return null;
}

function toggleTraceSelection(indicatorId, clickedKey, allKeys) {
  const cur = selectedTracesByIndicator.get(indicatorId);
  if (!cur || cur.size === 0) {
    selectedTracesByIndicator.set(indicatorId, new Set([clickedKey]));
    return;
  }
  const next = new Set(cur);
  if (next.has(clickedKey)) {
    next.delete(clickedKey);
  } else {
    next.add(clickedKey);
  }
  if (next.size === 0 || next.size >= allKeys.length) {
    selectedTracesByIndicator.delete(indicatorId);
  } else {
    selectedTracesByIndicator.set(indicatorId, next);
  }
}

function sliceTraces(reading, win, fallbackValues, fallbackDates) {
  const ex = reading.extra || {};
  const allDates = ex.history_dates || fallbackDates || [];
  const allPrimary = ex.history_values || fallbackValues || [];
  const csFirst = Array.isArray(ex.curve_summaries) && ex.curve_summaries[0] ? ex.curve_summaries[0] : null;
  const rawTraces = Array.isArray(ex.series_list) && ex.series_list.length >= 2
    ? ex.series_list
    : [
        {
          key: csFirst ? csFirst.key : "primary",
          label: csFirst ? csFirst.label : reading.name,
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
    rawSource: t,
    axisSpec: t.axis_spec || ex.axis_spec || { mode: "level_band", unit: t.unit || "", min_span: 1.0 },
  }));
  return { dates, traces };
}

function buildCurveReadoutItems(reading, traces, effWin, L) {
  const ex = reading.extra || {};
  const csMap = new Map();
  if (Array.isArray(ex.curve_summaries)) {
    ex.curve_summaries.forEach((c) => {
      if (c && c.key) csMap.set(c.key, c);
    });
  }
  const sigHints = L.signalHints || {};
  const sigShorts = L.signals || {};

  return traces.map((tr, idx) => {
    const cs = csMap.get(tr.key) || (idx === 0 && ex.curve_summaries && ex.curve_summaries[0]) || tr.rawSource || {};
    const finiteVals = tr.values.filter((v) => v !== null && v !== undefined && Number.isFinite(Number(v))).map(Number);
    const fallbackLast = finiteVals.length ? finiteVals[finiteVals.length - 1] : (idx === 0 ? reading.raw_value : null);
    const rawVal = cs.raw_value !== undefined && cs.raw_value !== null ? cs.raw_value : fallbackLast;
    const pct3y = cs.percentile_3y !== undefined && cs.percentile_3y !== null
      ? cs.percentile_3y
      : (idx === 0 ? reading.percentile_3y : null);
    const sig = cs.signal || (idx === 0 ? reading.signal : "neutral_hold") || "neutral_hold";
    const sigText = cs.signal_text || sigHints[sig] || sigShorts[sig] || sig;
    const deltaVal = pickWindowDelta(cs, tr.values, effWin);

    return {
      key: tr.key,
      label: cs.label || tr.label,
      unit: cs.unit ?? tr.unit ?? "",
      color: tr.color,
      rawVal,
      deltaVal,
      pct3y,
      signal: sig,
      signalText: sigText,
    };
  });
}

function renderCurveBreakdownPanel(reading, traces, activeSet, effWin, L, onToggleCurve, prebuiltItems = null) {
  const wrap = el("div", "ind-curve-breakdown");
  const table = el("div", "ind-curve-table");

  const thead = el("div", "ind-curve-thead");
  thead.appendChild(el("span", "ind-ch-name", L.curveColName || "曲线"));
  thead.appendChild(el("span", "ind-ch-num", L.curveColVal || "当前读数"));
  thead.appendChild(el("span", "ind-ch-num", L.curveColDeltaFmt ? L.curveColDeltaFmt(effWin) : `${effWin}D变动`));
  thead.appendChild(el("span", "ind-ch-pct", L.curveColPct || "3年分位"));
  thead.appendChild(el("span", "ind-ch-state", L.curveColState || "状态判定"));
  table.appendChild(thead);

  const tbody = el("div", "ind-curve-body");
  const items = prebuiltItems || buildCurveReadoutItems(reading, traces, effWin, L);
  const hasMulti = traces.length >= 2;

  items.forEach((item) => {
    const isSelected = !activeSet || activeSet.has(item.key);
    let rowCls = "ind-curve-row";
    if (activeSet) {
      rowCls += isSelected ? " is-selected" : " is-dimmed";
    }
    const row = el("div", rowCls);
    if (hasMulti && typeof onToggleCurve === "function") {
      row.classList.add("is-interactive");
      row.setAttribute("title", L.seriesMultiHint || "");
      row.addEventListener("click", (ev) => {
        ev.stopPropagation();
        onToggleCurve(item.key);
      });
    }

    // 1. Curve Color Dot + Name
    const nameCell = el("span", "ind-c-name");
    const dot = el("span", "series-pill-dot");
    dot.style.backgroundColor = item.color;
    nameCell.appendChild(dot);
    const nameTxt = el("span", "ind-c-label", item.label);
    nameTxt.setAttribute("title", item.label);
    nameCell.appendChild(nameTxt);
    row.appendChild(nameCell);

    // 2. Current Reading
    row.appendChild(el("span", "ind-c-val", fmtCurveMetric(item.rawVal, item.unit)));

    // 3. Window Delta
    const dStr = fmtCurveDelta(item.deltaVal);
    const dCell = el("span", "ind-c-delta", dStr);
    if (item.deltaVal !== null && item.deltaVal !== undefined && !Number.isNaN(Number(item.deltaVal)) && Number(item.deltaVal) !== 0) {
      dCell.classList.add(Number(item.deltaVal) > 0 ? "delta-pos" : "delta-neg");
    }
    row.appendChild(dCell);

    // 4. 3Y Percentile + Mini Bar
    const pctCell = el("span", "ind-c-pct");
    const hasPct = item.pct3y !== null && item.pct3y !== undefined && !Number.isNaN(Number(item.pct3y));
    if (hasPct) {
      const pNum = Math.max(0, Math.min(100, Number(item.pct3y)));
      const bar = el("span", "pct-mini-bar");
      const fill = el("span", "pct-mini-fill");
      fill.style.width = `${Math.max(4, Math.round(pNum))}%`;
      fill.style.backgroundColor = item.color;
      bar.appendChild(fill);
      pctCell.appendChild(bar);
      pctCell.appendChild(el("span", "pct-mini-txt", `${fmtNum(pNum, 0)}%`));
    } else {
      pctCell.appendChild(el("span", "pct-mini-txt", "—"));
    }
    row.appendChild(pctCell);

    // 5. State Judgment Badge
    const stateCell = el("span", "ind-c-state");
    const badge = el("span", `curve-state-pill pill-${item.signal}`, item.signalText);
    badge.setAttribute("title", item.signalText);
    stateCell.appendChild(badge);
    row.appendChild(stateCell);

    tbody.appendChild(row);
  });

  table.appendChild(tbody);
  wrap.appendChild(table);

  const note = (reading.extra && reading.extra.context_note) ? String(reading.extra.context_note).trim() : "";
  if (note) {
    wrap.appendChild(el("div", "ind-context-note", note));
  }
  return wrap;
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
    stageHost.appendChild(renderCurveBreakdownPanel(reading, traces, null, effWin, L, null));
    return;
  }

  const allKeys = traces.map((t) => t.key);
  const hasMulti = traces.length >= 2;
  let activeSet = null;
  if (hasMulti && selectedTracesByIndicator.has(reading.indicator_id)) {
    const stored = selectedTracesByIndicator.get(reading.indicator_id);
    const valid = Array.from(stored).filter((k) => allKeys.includes(k));
    if (valid.length > 0 && valid.length < allKeys.length) {
      activeSet = new Set(valid);
    } else {
      selectedTracesByIndicator.delete(reading.indicator_id);
    }
  }

  const handleToggleKey = (key) => {
    toggleTraceSelection(reading.indicator_id, key, allKeys);
    renderIndicatorStage(stageHost, reading, ctx, opts);
  };

  // Toolbar: additive/subtractive curve pills (left) + Zoom button (right, when not already in modal)
  const toolbar = el("div", "ind-chart-toolbar");
  const pillGroup = el("div", "ind-series-pills");
  if (hasMulti) {
    const allBtn = el("button", !activeSet ? "series-pill active" : "series-pill", L.seriesAll || "全部");
    allBtn.type = "button";
    allBtn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      selectedTracesByIndicator.delete(reading.indicator_id);
      renderIndicatorStage(stageHost, reading, ctx, opts);
    });
    pillGroup.appendChild(allBtn);

    traces.forEach((tr) => {
      const isOn = activeSet ? activeSet.has(tr.key) : false;
      const cls = activeSet
        ? (isOn ? "series-pill active" : "series-pill is-muted")
        : "series-pill";
      const btn = el("button", cls);
      btn.type = "button";
      btn.setAttribute("title", L.seriesMultiHint || "");
      const dot = el("span", "series-pill-dot");
      dot.style.backgroundColor = tr.color;
      btn.appendChild(dot);
      btn.appendChild(el("span", "", tr.label));
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        handleToggleKey(tr.key);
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
      openIndicatorZoomModal(reading, ctx, () => renderIndicatorStage(stageHost, reading, ctx, opts));
    });
    toolbar.appendChild(zoomBtn);
  }
  stageHost.appendChild(toolbar);

  const visibleTraces = activeSet ? traces.filter((t) => activeSet.has(t.key)) : traces;
  const unitOrder = [];
  visibleTraces.forEach((t) => {
    const gu = normAxisUnit(t.unit);
    if (!unitOrder.includes(gu)) unitOrder.push(gu);
  });
  const primaryGroupUnit = unitOrder[0] ?? "";
  const rightGroupUnit = unitOrder.length >= 2 ? unitOrder[1] : null;
  const hasRightAxis = rightGroupUnit !== null;

  const mDims = opts.modalDims || null;
  const footerReserve = expanded && mDims && mDims.stageMeasured
    ? Math.min(132, 36 + traces.length * 24)
    : 0;
  const W = expanded ? (mDims ? mDims.width : 1320) : 380;
  const H = expanded ? Math.max(420, (mDims ? mDims.height : 660) - footerReserve) : 96;
  const PAD_L = expanded ? 64 : 42;
  const PAD_R = hasRightAxis ? (expanded ? 64 : 38) : (expanded ? 28 : 8);
  const PAD_T = expanded ? 20 : 8;
  const PAD_B = expanded ? 34 : 10;
  const plotW = W - PAD_L - PAD_R;
  const plotH = H - PAD_T - PAD_B;

  const axisByGroup = new Map();
  unitOrder.forEach((gu, gIdx) => {
    const grpTraces = visibleTraces.filter((t) => normAxisUnit(t.unit) === gu);
    const grpVals = grpTraces.flatMap((t) => t.values);
    const baseTr = grpTraces[0] || visibleTraces[0];
    const spec = (gIdx === 0 && visibleTraces.length > 1 && baseTr === traces[0] && ex.axis_spec)
      ? ex.axis_spec
      : ((baseTr && baseTr.axisSpec) || ex.axis_spec || { mode: "level_band", unit: baseTr ? baseTr.unit : "", min_span: 1.0 });
    axisByGroup.set(gu, computeSemanticAxis(grpVals, spec, { tickCount: expanded ? 5 : 3 }));
  });

  const leftAxis = axisByGroup.get(primaryGroupUnit);
  const rightTraces = hasRightAxis ? visibleTraces.filter((t) => normAxisUnit(t.unit) === rightGroupUnit) : [];
  const rightAxis = hasRightAxis ? axisByGroup.get(rightGroupUnit) : null;

  const sx = (i) => PAD_L + (i / Math.max(1, count - 1)) * plotW;
  const syLeft = (v) => PAD_T + (1.0 - (v - leftAxis.min) / leftAxis.span) * plotH;
  const syRight = (v) => (rightAxis ? PAD_T + (1.0 - (v - rightAxis.min) / rightAxis.span) * plotH : syLeft(v));
  const syForGroup = (gu) => {
    const ax = axisByGroup.get(gu) || leftAxis;
    return (v) => PAD_T + (1.0 - (v - ax.min) / ax.span) * plotH;
  };

  const svgContainer = el("div", expanded ? "ind-svg-expanded" : "ind-svg-compact");
  if (!expanded) {
    svgContainer.addEventListener("dblclick", () =>
      openIndicatorZoomModal(reading, ctx, () => renderIndicatorStage(stageHost, reading, ctx, opts))
    );
  }
  stageHost.appendChild(svgContainer);

  const readoutItems = buildCurveReadoutItems(reading, traces, effWin, L);
  const readoutByKey = new Map(readoutItems.map((it) => [it.key, it]));

  const traceCoords = visibleTraces.map((tr) => {
    const gu = normAxisUnit(tr.unit);
    const axisRole = gu === primaryGroupUnit ? "left" : (gu === rightGroupUnit ? "right" : "extra");
    const mapY = syForGroup(gu);
    const renderedColor = visibleTraces.length === 1 && !activeSet ? signalColor(reading.signal) : tr.color;
    const pts = [];
    const yAtIdx = new Array(count).fill(null);
    tr.values.forEach((v, idx) => {
      if (v !== null && v !== undefined && Number.isFinite(Number(v))) {
        const y = mapY(Number(v));
        pts.push({ idx, x: sx(idx), y, val: Number(v) });
        yAtIdx[idx] = y;
      }
    });
    const ptsStr = pts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
    return {
      tr,
      renderedColor,
      useRight: axisRole === "right",
      useExtra: axisRole === "extra",
      pts,
      ptsStr,
      yAtIdx,
      polyEl: null,
    };
  });

  const activeSelectionKey = activeSet ? Array.from(activeSet).sort().join("+") : "all";

  mountInteractiveChart(svgContainer, {
    width: W,
    height: H,
    cssHeight: H,
    showCrosshairV: true,
    padTop: PAD_T,
    padBottom: PAD_B,

    draw({ bgLayer, dataLayer }) {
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

      traceCoords.forEach((tc, tIdx) => {
        const { renderedColor: col, useRight, useExtra, pts, ptsStr } = tc;
        if (pts.length < 2) return;
        if (visibleTraces.length === 1) {
          const baseLineY = leftAxis.pivot !== null && leftAxis.pivot >= leftAxis.min && leftAxis.pivot <= leftAxis.max
            ? syLeft(leftAxis.pivot)
            : (H - PAD_B);
          const areaStr = [
            `${pts[0].x.toFixed(1)},${baseLineY.toFixed(1)}`,
            ptsStr,
            `${pts[pts.length - 1].x.toFixed(1)},${baseLineY.toFixed(1)}`,
          ].join(" ");
          dataLayer.appendChild(svgEl("polygon", { points: areaStr, fill: col, opacity: "0.12" }));
        }

        const polyAttrs = {
          points: ptsStr,
          fill: "none",
          stroke: col,
          "stroke-width": expanded ? (tIdx === 0 ? "2.4" : "1.8") : (count > 180 ? "1.35" : (tIdx === 0 ? "1.85" : "1.4")),
          "stroke-linecap": "round",
          "stroke-linejoin": "round",
          opacity: "1",
          class: "series-curve",
        };
        if (useRight) {
          polyAttrs["stroke-dasharray"] = "4,2.5";
        } else if (useExtra) {
          polyAttrs["stroke-dasharray"] = "2,2.5";
        }
        const polyEl = svgEl("polyline", polyAttrs);
        tc.polyEl = polyEl;
        dataLayer.appendChild(polyEl);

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
      let ptIdx = nearestIndexOnX(svgX, PAD_L, plotW, count);
      if (!traceCoords.some((tc) => tc.yAtIdx[ptIdx] !== null)) {
        let nearIdx = -1;
        let nearGap = Infinity;
        for (let i = 0; i < count; i += 1) {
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
      let bestTraceIdx = 0;
      let bestDist = Infinity;
      traceCoords.forEach((tc, tIdx) => {
        const y = tc.yAtIdx[ptIdx];
        if (y !== null) {
          const d = Math.abs(svgY - y);
          if (d < bestDist) {
            bestDist = d;
            bestTraceIdx = tIdx;
          }
        }
      });
      return { ptIdx, traceIdx: bestTraceIdx };
    },

    hitKey: (hit) => `${activeSelectionKey}:${hit.traceIdx}:${hit.ptIdx}`,

    onHighlight(hit, { activePath }) {
      if (!hit || traceCoords.length < 2) {
        activePath.style.display = "none";
        traceCoords.forEach((tc) => {
          if (tc.polyEl) tc.polyEl.setAttribute("opacity", "1");
        });
        return;
      }
      const focusIdx = hit.traceIdx;
      traceCoords.forEach((tc, tIdx) => {
        if (tc.polyEl) {
          tc.polyEl.setAttribute("opacity", tIdx === focusIdx ? "1" : "0.35");
        }
      });
      const focusTc = traceCoords[focusIdx];
      if (focusTc && focusTc.pts.length >= 2) {
        activePath.setAttribute("points", focusTc.ptsStr);
        activePath.setAttribute("stroke", focusTc.renderedColor);
        activePath.setAttribute("stroke-width", expanded ? "3.0" : "2.3");
        if (focusTc.useRight) {
          activePath.setAttribute("stroke-dasharray", "4,2.5");
        } else if (focusTc.useExtra) {
          activePath.setAttribute("stroke-dasharray", "2,2.5");
        } else {
          activePath.setAttribute("stroke-dasharray", "none");
        }
        activePath.style.display = "";
      } else {
        activePath.style.display = "none";
      }
    },

    describeHit(hit, isPinned) {
      const idx = hit.ptIdx;
      const px = sx(idx);
      const focusTc = traceCoords[hit.traceIdx] || traceCoords[0];
      const focusItem = focusTc ? readoutByKey.get(focusTc.tr.key) : null;
      const curveLabel = (focusItem && focusItem.label) || (focusTc ? focusTc.tr.label : reading.name);
      const curveCol = focusTc ? focusTc.renderedColor : signalColor(reading.signal);
      const py = focusTc && focusTc.yAtIdx[idx] !== null
        ? focusTc.yAtIdx[idx]
        : (focusTc && focusTc.pts.length ? focusTc.pts[focusTc.pts.length - 1].y : (PAD_T + plotH * 0.5));
      const dtStr = (dates && dates.length === count)
        ? dates[idx]
        : resolveSessionDate(idx, count, availableDates, selectedAsOf);
      const posTag = idx === count - 1 ? ` (${L.tipLatest})` : (idx === 0 ? ` (${L.tipStart})` : "");

      const rows = [];
      if (dtStr) rows.push([L.tipDate, `${dtStr}${posTag}`]);

      if (focusTc) {
        const curRaw = focusTc.tr.values[idx];
        const hasCur = curRaw !== null && curRaw !== undefined && Number.isFinite(Number(curRaw));
        if (hasCur) {
          rows.push([L.sparkValueLbl, fmtCurveMetric(curRaw, focusTc.tr.unit)]);
        }
        const finiteVals = focusTc.tr.values.filter((v) => v !== null && v !== undefined && Number.isFinite(Number(v)));
        if (finiteVals.length && idx !== count - 1 && hasCur) {
          const diff = Number(finiteVals[finiteVals.length - 1]) - Number(curRaw);
          rows.push([L.sparkVsLatestLbl, fmtSignedCurveMetric(diff, focusTc.tr.unit)]);
        }
      }

      if (traceCoords.length >= 2) {
        traceCoords.forEach((tc, tIdx) => {
          if (tIdx === hit.traceIdx) return;
          const v = tc.tr.values[idx];
          if (v !== null && v !== undefined && Number.isFinite(Number(v))) {
            const peerItem = readoutByKey.get(tc.tr.key);
            const peerLbl = (peerItem && peerItem.label) || tc.tr.label;
            rows.push([peerLbl, fmtCurveMetric(v, tc.tr.unit)]);
          }
        });
      }

      const showStateBadge = idx === count - 1 && focusItem && focusItem.signalText;
      return {
        color: curveCol,
        title: curveLabel,
        rows,
        badgeText: showStateBadge ? focusItem.signalText : "",
        badgeColor: showStateBadge ? signalColor(focusItem.signal) : curveCol,
        pinText: isPinned ? L.pinnedNote : L.clickToPin,
        svgX: px,
        svgY: py,
      };
    },
  });

  // Render structured Per-Curve Readout Breakdown directly below the chart
  stageHost.appendChild(renderCurveBreakdownPanel(reading, traces, activeSet, effWin, L, handleToggleKey, readoutItems));
}

export function openIndicatorZoomModal(reading, ctx, onSyncCard = null) {
  const { L } = ctx;
  const note = (reading.extra && reading.extra.context_note) ? String(reading.extra.context_note) : (L.seriesMultiHint || "");
  openChartModal({
    title: `[${reading.indicator_id}] ${reading.name}`,
    subtitle: note,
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
      if (typeof onSyncCard === "function") {
        onSyncCard();
      }
    },
  });
}
