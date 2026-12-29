/**
 * Shared partial-history clamping, strict finite checks, null-safe delta math,
 * and high-density SVG bar-path batching helpers.
 */

export const BATCH_BAR_THRESHOLD = 400;

export function isFiniteVal(v) {
  if (v === null || v === undefined || typeof v === "boolean" || typeof v === "object") {
    return false;
  }
  if (typeof v === "string" && v.trim() === "") {
    return false;
  }
  return Number.isFinite(Number(v));
}

export function safeDiff(cur, prev) {
  return isFiniteVal(cur) && isFiniteVal(prev) ? Number(cur) - Number(prev) : null;
}

export function safeRatio(num, den) {
  return isFiniteVal(num) && isFiniteVal(den) && Number(den) > 0 ? Number(num) / Number(den) : null;
}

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

export function findLastValidIndex(values) {
  if (!Array.isArray(values)) return -1;
  for (let i = values.length - 1; i >= 0; i -= 1) {
    if (isFiniteVal(values[i])) return i;
  }
  return -1;
}

export function buildBatchedBarPath(segments) {
  if (!segments || !segments.length) return "";
  const parts = new Array(segments.length);
  for (let i = 0; i < segments.length; i += 1) {
    const seg = segments[i];
    parts[i] = `M${seg[0].toFixed(2)},${seg[1].toFixed(2)}V${seg[2].toFixed(2)}`;
  }
  return parts.join(" ");
}

export function appendBars(layer, svgElFn, items, barW, useBatch, opts = {}) {
  const { opacity = null, rx = null, cls = null } = opts;
  if (!items || !items.length) return;
  const drawSingleRect = (it) => {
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
  };
  if (useBatch) {
    const byColor = new Map();
    const overlays = [];
    for (let i = 0; i < items.length; i += 1) {
      const it = items[i];
      if (it.stroke || it.dash) {
        overlays.push(it);
        continue;
      }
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
    overlays.forEach(drawSingleRect);
    return;
  }
  items.forEach(drawSingleRect);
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
 * Build SVG path `d` string that cleanly breaks subpaths (`M`/`L`) across interior null gaps.
 */
export function buildFinitePathStr(values, sx, sy) {
  const cmds = [];
  let inRun = false;
  for (let i = 0; i < values.length; i += 1) {
    if (isFiniteVal(values[i])) {
      cmds.push(`${inRun ? "L" : "M"}${sx(i).toFixed(1)},${sy(Number(values[i])).toFixed(1)}`);
      inRun = true;
    } else {
      inRun = false;
    }
  }
  return cmds.join(" ");
}
