/**
 * Horizontal Drag-Box Zoom Brush Helper (`charts/zoom_brush.js`)
 * ==============================================================
 * Pure date-range slicing + lightweight SVG pointer brush overlay for expanded modal charts.
 * Zero external dependencies, zero innerHTML, never steals small clicks (`< 16px`).
 */

import { svgEl } from "../dom.js";

/**
 * Resolve a `{ startDate, endDate }` zoom window into inclusive `{ startIdx, endIdx }`.
 * Returns `null` when zoom is unset, reversed to fewer than 2 points, or invalid.
 */
export function sliceDateRange(dates, zoomRange) {
  if (!Array.isArray(dates) || dates.length < 2 || !zoomRange) return null;
  const rawA = String(zoomRange.startDate || "").slice(0, 10);
  const rawB = String(zoomRange.endDate || "").slice(0, 10);
  if (!rawA || !rawB) return null;
  const lo = rawA <= rawB ? rawA : rawB;
  const hi = rawA <= rawB ? rawB : rawA;
  let startIdx = -1;
  let endIdx = -1;
  for (let i = 0; i < dates.length; i += 1) {
    const d = String(dates[i] || "").slice(0, 10);
    if (!d) continue;
    if (d >= lo && d <= hi) {
      if (startIdx < 0) startIdx = i;
      endIdx = i;
    }
  }
  if (startIdx < 0 || endIdx - startIdx < 1) return null;
  return { startIdx, endIdx };
}

/**
 * Attach a horizontal drag-selection rectangle to an expanded modal SVG plot area.
 *
 * @param {SVGElement} svg - Mounted SVG element (`viewBox` coordinates `0..W, 0..H`).
 * @param {Object} opts
 * @param {number} opts.width - SVG viewBox width.
 * @param {number} opts.height - SVG viewBox height.
 * @param {number} opts.padL - Plot left padding.
 * @param {number} opts.padR - Plot right padding.
 * @param {number} opts.padT - Plot top padding.
 * @param {number} opts.padB - Plot bottom padding.
 * @param {string[]} opts.dates - Session dates aligned to X index `0..count-1`.
 * @param {function} opts.onZoom - `(zoomRange: { startDate, endDate }) => void`.
 * @param {number} [opts.minDragPx=16] - Minimum horizontal SVG drag width before zooming.
 */
export function attachDragZoomBrush(svg, opts) {
  if (!svg || !opts || !Array.isArray(opts.dates) || opts.dates.length < 3 || typeof opts.onZoom !== "function") {
    return;
  }
  const { width: W, height: H, padL, padR, padT, padB, dates, onZoom, minDragPx = 16 } = opts;
  const plotW = Math.max(1, W - padL - padR);
  const plotH = Math.max(1, H - padT - padB);
  const count = dates.length;

  const brushRect = svgEl("rect", {
    x: padL,
    y: padT,
    width: 0,
    height: plotH,
    fill: "rgba(56, 189, 248, 0.18)",
    stroke: "#38bdf8",
    "stroke-width": "1.2",
    "stroke-dasharray": "4,3",
    rx: "2",
    class: "zoom-brush-rect",
    style: "display:none; pointer-events:none;",
  });
  svg.appendChild(brushRect);

  let dragStartX = null;
  let dragCurX = null;
  let activePointerId = null;

  const toSvgX = (clientX) => {
    const rect = svg.getBoundingClientRect();
    const raw = ((clientX - rect.left) / Math.max(1, rect.width)) * W;
    return Math.max(padL, Math.min(W - padR, raw));
  };

  const xToIdx = (x) => {
    const ratio = (x - padL) / plotW;
    return Math.max(0, Math.min(count - 1, Math.round(ratio * (count - 1))));
  };

  const clearVisual = () => {
    brushRect.style.display = "none";
    dragStartX = null;
    dragCurX = null;
    activePointerId = null;
  };

  svg.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0 && ev.pointerType === "mouse") return;
    if (ev.clientX === undefined) return;
    const rect = svg.getBoundingClientRect();
    const rawX = ((ev.clientX - rect.left) / Math.max(1, rect.width)) * W;
    if (rawX < padL - 2 || rawX > W - padR + 2) return;
    const x = Math.max(padL, Math.min(W - padR, rawX));
    dragStartX = x;
    dragCurX = x;
    activePointerId = ev.pointerId;
    if (typeof svg.setPointerCapture === "function") {
      try { svg.setPointerCapture(ev.pointerId); } catch (_) { /* ignore */ }
    }
  });

  svg.addEventListener("pointermove", (ev) => {
    if (dragStartX === null || ev.pointerId !== activePointerId) return;
    dragCurX = toSvgX(ev.clientX);
    const dx = Math.abs(dragCurX - dragStartX);
    if (dx < 4) return;
    brushRect.setAttribute("x", Math.min(dragStartX, dragCurX).toFixed(1));
    brushRect.setAttribute("width", dx.toFixed(1));
    brushRect.style.display = "";
  });

  const finishDrag = (ev) => {
    if (dragStartX === null || (activePointerId !== null && ev.pointerId !== activePointerId)) return;
    const x0 = dragStartX;
    const x1 = dragCurX !== null ? dragCurX : x0;
    const dx = Math.abs(x1 - x0);
    if (typeof svg.releasePointerCapture === "function" && activePointerId !== null) {
      try { svg.releasePointerCapture(activePointerId); } catch (_) { /* ignore */ }
    }
    clearVisual();
    if (dx < minDragPx) return;
    const i0 = Math.min(xToIdx(x0), xToIdx(x1));
    const i1 = Math.max(xToIdx(x0), xToIdx(x1));
    if (i1 - i0 < 1) return;
    // Suppress the synthetic click event emitted immediately after mouseup on a real drag
    const cancelClick = (cev) => {
      cev.stopPropagation();
      cev.preventDefault();
    };
    svg.addEventListener("click", cancelClick, { capture: true, once: true });
    setTimeout(() => svg.removeEventListener("click", cancelClick, { capture: true }), 80);
    onZoom({ startDate: String(dates[i0]).slice(0, 10), endDate: String(dates[i1]).slice(0, 10) });
  };

  svg.addEventListener("pointerup", finishDrag);
  svg.addEventListener("pointercancel", clearVisual);
}
