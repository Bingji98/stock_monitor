/**
 * Shared partial-history clamping & high-density SVG bar-path batching helpers.
 * Ensures any chart with < lookbackWin sessions (or leading null slots) starts
 * cleanly at its earliest finite observation and renders >400 bars in O(1) DOM paths.
 */

export const BATCH_BAR_THRESHOLD = 400;

export function isFiniteVal(v) {
  return v !== null && v !== undefined && Number.isFinite(Number(v));
}

/**
 * Find the earliest index where at least one series in `seriesArrays` has a finite numeric value.
 * Returns -1 when every slot across all arrays is empty/non-finite.
 */
export function findFirstValidIndex(seriesArrays, totalLen) {
  for (let i = 0; i < totalLen; i += 1) {
    for (let s = 0; s < seriesArrays.length; s += 1) {
      const arr = seriesArrays[s];
      if (arr && i < arr.length && isFiniteVal(arr[i])) {
        return i;
      }
    }
  }
  return -1;
}

/**
 * Build an SVG path `d` string drawing vertical segments `(x, y0) -> (x, y1)` in one path node.
 */
export function buildBatchedBarPath(segments) {
  if (!segments || !segments.length) return "";
  const parts = new Array(segments.length);
  for (let i = 0; i < segments.length; i += 1) {
    const seg = segments[i];
    parts[i] = `M${seg[0].toFixed(2)},${seg[1].toFixed(2)}V${seg[2].toFixed(2)}`;
  }
  return parts.join(" ");
}

/**
 * Append vertical bars to `layer`: uses crisp `<rect>` elements for <= 400 points and
 * groups segments by color into O(1) `<path>` strokes for high-density (>400) windows.
 */
export function appendBars(layer, svgElFn, items, barW, useBatch, opts = {}) {
  const { opacity = null, rx = null, cls = null } = opts;
  if (!items || !items.length) return;
  if (useBatch) {
    const byColor = new Map();
    for (let i = 0; i < items.length; i += 1) {
      const it = items[i];
      let list = byColor.get(it.color);
      if (!list) {
        list = [];
        byColor.set(it.color, list);
      }
      list.push([it.cx, it.y0, it.y1]);
    }
    const sw = Math.max(0.85, barW).toFixed(2);
    byColor.forEach((segs, col) => {
      const attrs = { d: buildBatchedBarPath(segs), fill: "none", stroke: col, "stroke-width": sw };
      if (opacity !== null) attrs.opacity = String(opacity);
      if (cls) attrs.class = cls;
      layer.appendChild(svgElFn("path", attrs));
    });
    return;
  }
  for (let i = 0; i < items.length; i += 1) {
    const it = items[i];
    const topY = Math.min(it.y0, it.y1);
    const h = Math.max(1.0, Math.abs(it.y1 - it.y0));
    const attrs = {
      x: (it.cx - barW / 2).toFixed(2),
      y: topY.toFixed(2),
      width: barW.toFixed(2),
      height: h.toFixed(2),
      fill: it.color,
    };
    if (it.stroke) attrs.stroke = it.stroke;
    if (it.dash) attrs["stroke-dasharray"] = it.dash;
    if (opacity !== null) attrs.opacity = String(opacity);
    if (rx !== null) attrs.rx = String(rx);
    if (cls) attrs.class = cls;
    layer.appendChild(svgElFn("rect", attrs));
  }
}

/**
 * Build polyline `points` string skipping null/non-finite values safely.
 */
export function buildFinitePointsStr(values, sx, sy) {
  const pts = [];
  for (let i = 0; i < values.length; i += 1) {
    if (isFiniteVal(values[i])) {
      pts.push(`${sx(i).toFixed(1)},${sy(Number(values[i])).toFixed(1)}`);
    }
  }
  return pts.join(" ");
}

/**
 * Find the last index with a finite value in `values`, or -1 if none.
 */
export function findLastValidIndex(values) {
  if (!Array.isArray(values)) return -1;
  for (let i = values.length - 1; i >= 0; i -= 1) {
    if (isFiniteVal(values[i])) return i;
  }
  return -1;
}
