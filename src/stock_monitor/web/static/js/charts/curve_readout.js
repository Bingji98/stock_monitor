/**
 * Per-Curve Telemetry Formatting & Tabular Breakdown Panel (`charts/curve_readout.js`)
 * ====================================================================================
 * Renders the structured 5-column readout table (`Curve | Reading | Window Δ | 3Y Pct | State`)
 * beneath every indicator card and zoomed modal stage.
 */

import { el, fmtNum, fmtSigned } from "../dom.js";

const TIGHT_UNITS = new Set(["%", "pp", "x", "z", "σ", "倍", "分", "点", "万亿", "亿"]);

export function fmtCurveMetric(val, unit = "") {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
  const num = Number(val);
  const absN = Math.abs(num);
  const dec = absN >= 1000 ? 0 : 2;
  const numStr = fmtNum(num, dec);
  if (!unit) return numStr;
  return TIGHT_UNITS.has(unit) ? `${numStr}${unit}` : `${numStr} ${unit}`;
}

export function fmtSignedCurveMetric(val, unit = "") {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
  const num = Number(val);
  const dec = Math.abs(num) >= 1000 ? 0 : 2;
  const numStr = fmtSigned(num, dec);
  if (!unit) return numStr;
  return TIGHT_UNITS.has(unit) ? `${numStr}${unit}` : `${numStr} ${unit}`;
}

export function fmtCurveDelta(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
  const num = Number(val);
  const dec = Math.abs(num) >= 1000 ? 0 : 2;
  return fmtSigned(num, dec);
}

export function pickWindowDelta(summaryItem, slicedValues, effWin) {
  if (summaryItem) {
    const keyMap = {
      7: "delta_7d",
      30: "delta_30d",
      90: "delta_90d",
      180: "delta_180d",
      250: "delta_250d",
      750: "delta_750d",
      1250: "delta_1250d",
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

export function buildCurveReadoutItems(reading, traces, effWin, L) {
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

export function renderCurveBreakdownPanel(reading, traces, activeSet, effWin, L, onToggleCurve, prebuiltItems = null) {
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

    const nameCell = el("span", "ind-c-name");
    const dot = el("span", "series-pill-dot");
    dot.style.backgroundColor = item.color;
    nameCell.appendChild(dot);
    const nameTxt = el("span", "ind-c-label", item.label);
    nameTxt.setAttribute("title", item.label);
    nameCell.appendChild(nameTxt);
    row.appendChild(nameCell);

    row.appendChild(el("span", "ind-c-val", fmtCurveMetric(item.rawVal, item.unit)));

    const dStr = fmtCurveDelta(item.deltaVal);
    const dCell = el("span", "ind-c-delta", dStr);
    if (item.deltaVal !== null && item.deltaVal !== undefined && !Number.isNaN(Number(item.deltaVal)) && Number(item.deltaVal) !== 0) {
      dCell.classList.add(Number(item.deltaVal) > 0 ? "delta-pos" : "delta-neg");
    }
    row.appendChild(dCell);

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
