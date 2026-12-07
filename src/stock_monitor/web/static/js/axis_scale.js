/**
 * Semantic Physical Y-Axis Scaling Engine (`axis_scale.js`)
 * ==========================================================
 * Pure-math module computing physically meaningful Y-axis domains,
 * anti-distortion min-spans, equilibrium baselines, and tick labels.
 */

let NON_TICK_UNITS = new Set([
  "pts", "idx", "ratio", "corr", "sharpe", "flag", "beta", "z", "100M", "score",
  "USD", "RMB", "RMB/t", "RMB/bbl", "CNH", "%/100M", "RRG", "bool",
  "点", "分", "ρ", "夏普", "β", "档", "σ", "美元", "元", "元/吨", "元/桶", "汇率", "%/亿", "四象限", "布尔",
]);

export function setNonTickUnits(units) {
  if (Array.isArray(units) && units.length > 0) {
    NON_TICK_UNITS = new Set(units);
  }
}

export function formatAxisTick(val, unit = "") {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "";
  const n = Number(val);
  const abs = Math.abs(n);
  let numStr;
  if (abs === 0) numStr = "0";
  else if (abs >= 1000) numStr = n.toFixed(0);
  else if (abs >= 100) numStr = Number.isInteger(n) ? String(n) : n.toFixed(1);
  else if (abs >= 10) numStr = n.toFixed(1);
  else numStr = n.toFixed(2);
  const u = unit && !NON_TICK_UNITS.has(unit) ? unit : "";
  return `${numStr}${u}`;
}

/**
 * Compute a physically meaningful Y-axis domain & tick list for `values`.
 *
 * @param {Array<number|null>} values
 * @param {Object} spec - `{ mode, unit, min_span, pivot, hard_min, hard_max, ref_lines }`
 * @param {Object} [opts] - `{ tickCount = 3 }`
 */
export function computeSemanticAxis(values, spec = {}, opts = {}) {
  const tickCount = opts.tickCount || 3;
  const mode = spec.mode || "level_band";
  const unit = spec.unit || "";
  const minSpan = Math.max(1e-4, Number(spec.min_span ?? 1.0));
  const hardMin = spec.hard_min !== null && spec.hard_min !== undefined ? Number(spec.hard_min) : null;
  const hardMax = spec.hard_max !== null && spec.hard_max !== undefined ? Number(spec.hard_max) : null;
  const pivot = spec.pivot !== null && spec.pivot !== undefined ? Number(spec.pivot) : (mode === "zero_centered" ? 0.0 : null);

  const clean = (values || []).filter((v) => v !== null && v !== undefined && Number.isFinite(Number(v))).map(Number);
  let rawMin = clean.length ? Math.min(...clean) : (pivot ?? 0.0) - minSpan * 0.5;
  let rawMax = clean.length ? Math.max(...clean) : (pivot ?? 0.0) + minSpan * 0.5;

  if (mode === "zero_centered") {
    rawMin = Math.min(rawMin, 0.0);
    rawMax = Math.max(rawMax, 0.0);
  } else if (mode === "pivot_anchored" && pivot !== null) {
    rawMin = Math.min(rawMin, pivot);
    rawMax = Math.max(rawMax, pivot);
  }

  const rawSpan = Math.max(0.0, rawMax - rawMin);
  const pad = Math.max(rawSpan * 0.10, minSpan * 0.06);
  let lo = rawMin - pad;
  let hi = rawMax + pad;

  if (hi - lo < minSpan) {
    const mid = 0.5 * (lo + hi);
    lo = mid - minSpan * 0.5;
    hi = mid + minSpan * 0.5;
  }

  // Clamp against physical hard bounds without EVER clipping observed finite data extrema
  const effHardMin = hardMin !== null ? Math.min(hardMin, rawMin) : null;
  const effHardMax = hardMax !== null ? Math.max(hardMax, rawMax) : null;
  if (effHardMin !== null && lo < effHardMin) {
    const deficit = effHardMin - lo;
    lo = effHardMin;
    hi += deficit;
  }
  if (effHardMax !== null && hi > effHardMax) {
    const excess = hi - effHardMax;
    hi = effHardMax;
    lo = effHardMin !== null ? Math.max(effHardMin, lo - excess) : lo - excess;
  }
  if (rawMin < lo) lo = rawMin;
  if (rawMax > hi) hi = rawMax;
  if (hi - lo < 1e-6) {
    hi = lo + minSpan;
  }

  const ticks = [];
  if (tickCount <= 3) {
    const midTick = (pivot !== null && pivot > lo + (hi - lo) * 0.14 && pivot < hi - (hi - lo) * 0.14)
      ? pivot
      : 0.5 * (lo + hi);
    ticks.push(lo, midTick, hi);
  } else {
    for (let i = 0; i < tickCount; i += 1) {
      ticks.push(lo + ((hi - lo) * i) / (tickCount - 1));
    }
    if (pivot !== null && pivot >= lo && pivot <= hi && !ticks.some((t) => Math.abs(t - pivot) < (hi - lo) * 0.06)) {
      ticks.push(pivot);
      ticks.sort((a, b) => a - b);
    }
  }

  const refLines = [];
  for (const r of spec.ref_lines || []) {
    const rv = Number(r.value);
    if (Number.isFinite(rv) && rv >= lo - 1e-6 && rv <= hi + 1e-6) {
      refLines.push({
        value: rv,
        label: r.label || "",
        tone: r.tone || "neutral",
      });
    }
  }
  if (mode === "zero_centered" && 0.0 >= lo && 0.0 <= hi && !refLines.some((r) => Math.abs(r.value) < 1e-6)) {
    refLines.push({ value: 0.0, label: "0", tone: "neutral" });
  } else if (mode === "pivot_anchored" && pivot !== null && pivot >= lo && pivot <= hi && !refLines.some((r) => Math.abs(r.value - pivot) < 1e-6)) {
    refLines.push({ value: pivot, label: String(pivot), tone: "neutral" });
  }

  return {
    min: lo,
    max: hi,
    span: Math.max(1e-6, hi - lo),
    unit,
    mode,
    pivot,
    ticks,
    refLines,
  };
}
