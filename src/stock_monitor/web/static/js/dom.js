/**
 * Lightweight, XSS-safe DOM & SVG helpers and number/date formatters.
 */

const SVG_NS = "http://www.w3.org/2000/svg";

export function el(tag, className = "", text = undefined) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

export function svgEl(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v !== undefined && v !== null) node.setAttribute(k, String(v));
  }
  return node;
}

export function fmtNum(val, digits = 2) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "N/A";
  return Number(val).toFixed(digits);
}

export function fmtSigned(val, digits = 2) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "N/A";
  const num = Number(val);
  return `${num >= 0 ? "+" : ""}${num.toFixed(digits)}`;
}

export function scoreColor(score) {
  if (score === null || score === undefined) return "#64748b";
  if (score >= 65) return "#10b981";
  if (score <= 35) return "#ef4444";
  return "#38bdf8";
}

export function signalColor(signal) {
  if (signal === "bullish_entry") return "#10b981";
  if (signal === "bearish_exit") return "#ef4444";
  if (signal === "warning") return "#f59e0b";
  return "#38bdf8";
}

/**
 * Filter out readings promoted to top-level Hero/Overview big charts so the bottom
 * indicator matrix never duplicates charts already displayed above.
 */
export function filterMatrixReadings(readings) {
  return (readings || []).filter((r) => !(r && r.extra && r.extra.promoted_to_panel));
}

/**
 * Resolve exact calendar trading date for point `ptIndex` out of `totalPts`
 * ending at `selectedAsOf` inside newest-first `availableDates`.
 */
export function resolveSessionDate(ptIndex, totalPts, availableDates, selectedAsOf) {
  if (!availableDates || !availableDates.length) return "";
  const baseIdx = Math.max(0, availableDates.indexOf(selectedAsOf));
  const offsetBack = (totalPts - 1) - ptIndex;
  return availableDates[baseIdx + offsetBack] || "";
}
