/**
 * Core Two-Stage Interactive SVG Chart Engine (`chart_engine.js`)
 * ===============================================================
 * Architectural Contract for ALL cockpit charts (2D trajectories, 1D time-series, mini-sparklines):
 *   Stage 1 ("Draw Visuals"): Caller populates `bgLayer` & `dataLayer` (`pointer-events: none`).
 *   Stage 2 ("Bind Interaction"): Caller supplies pure-math `hitTest(svgX, svgY)` + `describeHit(hit)`.
 *
 * The engine automatically handles:
 *   - 60fps `requestAnimationFrame` coalesced pointer tracking (zero synchronous layout reflow)
 *   - Lazy tooltip DOM allocation (zero idle tooltip nodes until hovered; reused fixed spans thereafter)
 *   - Viewport-aware GPU `translate3d` positioning (auto-flips near right/bottom screen edges)
 *   - Unified state machine: Hover = preview | Mouseleave = instant reset | Click = pin/unpin in place
 */

import { el, svgEl } from "./dom.js";

export function createLinearScale(domainMin, domainMax, rangeMin, rangeMax) {
  const span = Math.max(1e-9, domainMax - domainMin);
  const outSpan = rangeMax - rangeMin;
  return (val) => rangeMin + ((val - domainMin) / span) * outSpan;
}

export function distToSegmentSq(px, py, x1, y1, x2, y2) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const lenSq = dx * dx + dy * dy;
  if (lenSq < 1e-6) return (px - x1) ** 2 + (py - y1) ** 2;
  const t = Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / lenSq));
  return (px - (x1 + t * dx)) ** 2 + (py - (y1 + t * dy)) ** 2;
}

export function nearestIndexOnX(svgX, padLeft, plotWidth, count) {
  if (count <= 1) return 0;
  const ratio = (svgX - padLeft) / Math.max(1, plotWidth);
  const clamped = Math.max(0, Math.min(1, ratio));
  return Math.round(clamped * (count - 1));
}

/**
 * Mount a two-stage interactive SVG chart inside `host`.
 *
 * @param {HTMLElement} host - Container element (automatically given `chart-interactive-host`).
 * @param {Object} spec
 * @param {number} spec.width - SVG viewBox width.
 * @param {number} spec.height - SVG viewBox height.
 * @param {string|number} [spec.cssHeight] - Explicit SVG height attribute (default = `spec.height`).
 * @param {HTMLElement} [spec.headerSlot] - Optional legend/toolbar inserted before `<svg>`.
 * @param {HTMLElement} [spec.footerSlot] - Optional hint/caption inserted after `<svg>`.
 * @param {boolean} [spec.showCrosshairV=false] - Show vertical dashed scanline on active hit.
 * @param {number} [spec.padTop=0] - Top bound for vertical crosshair.
 * @param {number} [spec.padBottom=0] - Bottom padding for vertical crosshair.
 * @param {function} spec.draw - `({ svg, bgLayer, dataLayer, overlayLayer }) => void` (Stage 1).
 * @param {function} spec.hitTest - `(svgX, svgY) => hit | null` (Stage 2 pure math).
 * @param {function} spec.hitKey - `(hit) => string` unique key for deduplicating DOM updates.
 * @param {function} spec.describeHit - `(hit, isPinned) => { color, title, rows, badgeText?, badgeColor?, pinText, svgX, svgY }`.
 * @param {function} [spec.onHighlight] - `(hit | null, overlay) => void` optional custom highlight hook.
 */
export function mountInteractiveChart(host, spec) {
  const {
    width: W,
    height: H,
    cssHeight = H,
    headerSlot = null,
    footerSlot = null,
    showCrosshairV = false,
    padTop = 4,
    padBottom = 4,
    pinMode = "point",
    seriesKey = null,
    initialLockedSeries = null,
    onLockChange = null,
    draw,
    hitTest,
    hitKey,
    describeHit,
    onHighlight = null,
  } = spec;

  host.classList.add("chart-interactive-host");
  if (headerSlot) host.appendChild(headerSlot);

  const svg = svgEl("svg", {
    viewBox: `0 0 ${W} ${H}`,
    width: "100%",
    height: String(cssHeight),
    class: "interactive-svg",
  });

  // Stage 1 layers (pointer-events: none so child shapes never steal or fragment mouseleave!)
  const bgLayer = svgEl("g", { style: "pointer-events:none;" });
  const dataLayer = svgEl("g", { style: "pointer-events:none;" });
  const overlayLayer = svgEl("g", { style: "pointer-events:none;" });

  const crosshairV = svgEl("line", {
    x1: 0,
    y1: padTop,
    x2: 0,
    y2: H - padBottom,
    stroke: "#94a3b8",
    "stroke-width": "1.1",
    "stroke-dasharray": "3,3",
    style: "display:none; pointer-events:none;",
  });
  const activePath = svgEl("polyline", {
    points: "",
    fill: "none",
    stroke: "#38bdf8",
    "stroke-width": "3.8",
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
    style: "display:none; pointer-events:none;",
  });
  const snapRing = svgEl("circle", {
    cx: 0,
    cy: 0,
    r: H <= 80 ? "4.5" : "7.0",
    fill: "#0b1120",
    stroke: "#ffffff",
    "stroke-width": H <= 80 ? "1.8" : "2.3",
    style: "display:none; pointer-events:none;",
  });

  overlayLayer.appendChild(crosshairV);
  overlayLayer.appendChild(activePath);
  overlayLayer.appendChild(snapRing);

  svg.appendChild(bgLayer);
  svg.appendChild(dataLayer);
  svg.appendChild(overlayLayer);

  const overlayHandles = { overlayLayer, crosshairV, activePath, snapRing };
  draw({ svg, bgLayer, dataLayer, overlayLayer, overlayHandles });

  host.appendChild(svg);
  if (footerSlot) host.appendChild(footerSlot);

  // Lazy-created reusable tooltip structure (created on first interaction, zero idle DOM bloat)
  let tipRefs = null;
  function ensureTooltip() {
    if (tipRefs) return tipRefs;
    const box = el("div", "chart-tooltip");
    box.style.display = "none";

    const titleRow = el("div", "chart-tooltip-title");
    const dot = el("span", "rrg-dot");
    const titleTxt = el("span", "");
    titleRow.appendChild(dot);
    titleRow.appendChild(titleTxt);

    const rowsHost = el("div", "chart-tooltip-rows");
    const rowPool = [];
    function appendPoolRow() {
      const r = el("div", "chart-tooltip-row");
      const kSpan = el("span", "");
      const vStrong = el("strong", "");
      r.appendChild(kSpan);
      r.appendChild(vStrong);
      r.style.display = "none";
      rowsHost.appendChild(r);
      rowPool.push({ row: r, kSpan, vStrong });
    }
    for (let i = 0; i < 8; i++) appendPoolRow();

    const badge = el("div", "chart-tooltip-action");
    badge.style.display = "none";
    const pin = el("div", "chart-tooltip-pin");

    box.appendChild(titleRow);
    box.appendChild(rowsHost);
    box.appendChild(badge);
    box.appendChild(pin);
    host.appendChild(box);

    tipRefs = { box, dot, titleTxt, rowsHost, rowPool, appendPoolRow, badge, pin };
    return tipRefs;
  }

  let cachedHostRect = null;
  let cachedSvgRect = null;
  let lastKey = "";
  let pinnedHit = null;
  let lockedSeries = initialLockedSeries;
  let rafId = 0;

  const isSeriesMode = pinMode === "series" && typeof seriesKey === "function";

  function updateLockedSeries(nextVal) {
    lockedSeries = nextVal;
    if (typeof onLockChange === "function") onLockChange(lockedSeries);
  }

  if (isSeriesMode && lockedSeries !== null && onHighlight) {
    onHighlight(null, overlayHandles, lockedSeries);
    svg.style.cursor = "crosshair";
  }

  function refreshRects() {
    cachedHostRect = host.getBoundingClientRect();
    cachedSvgRect = svg.getBoundingClientRect();
  }

  function renderActiveHit(hit, clientX, clientY, isPinned) {
    const key = `${hitKey(hit)}:${isPinned ? 1 : 0}:${lockedSeries ?? ""}`;
    const info = describeHit(hit, isPinned);

    if (key !== lastKey) {
      lastKey = key;
      if (onHighlight) onHighlight(hit, overlayHandles, lockedSeries);

      if (showCrosshairV) {
        crosshairV.setAttribute("x1", info.svgX.toFixed(1));
        crosshairV.setAttribute("x2", info.svgX.toFixed(1));
        crosshairV.style.display = "";
      }
      snapRing.setAttribute("cx", info.svgX.toFixed(1));
      snapRing.setAttribute("cy", info.svgY.toFixed(1));
      snapRing.setAttribute("stroke", info.color || "#38bdf8");
      snapRing.style.display = "";

      const refs = ensureTooltip();
      refs.box.style.borderColor = info.color || "#38bdf8";
      refs.dot.style.background = info.color || "#38bdf8";
      refs.titleTxt.textContent = info.title || "";

      const rows = info.rows || [];
      while (refs.rowPool.length < rows.length) {
        refs.appendPoolRow();
      }
      for (let i = 0; i < refs.rowPool.length; i++) {
        const slot = refs.rowPool[i];
        if (i < rows.length && rows[i]) {
          slot.kSpan.textContent = rows[i][0];
          slot.vStrong.textContent = rows[i][1];
          slot.row.style.display = "flex";
        } else {
          slot.row.style.display = "none";
        }
      }

      if (info.badgeText) {
        refs.badge.textContent = info.badgeText;
        refs.badge.style.color = info.badgeColor || info.color || "#f8fafc";
        refs.badge.style.display = "block";
      } else {
        refs.badge.style.display = "none";
      }
      refs.pin.textContent = info.pinText || "";
      refs.box.style.display = "block";
    }

    if (!cachedHostRect || !cachedSvgRect) refreshRects();
    const refs = ensureTooltip();
    const tipW = refs.box.offsetWidth || 265;
    const tipH = refs.box.offsetHeight || 148;
    const svgOffsetLeft = cachedSvgRect.left - cachedHostRect.left;
    const svgOffsetTop = cachedSvgRect.top - cachedHostRect.top;

    const anchorClientX = clientX !== null
      ? clientX
      : (cachedSvgRect.left + (info.svgX / W) * Math.max(1, cachedSvgRect.width));
    const anchorClientY = clientY !== null
      ? clientY
      : (cachedSvgRect.top + (info.svgY / H) * Math.max(1, cachedSvgRect.height));

    let leftPx = (anchorClientX - cachedHostRect.left) + 14;
    let topPx = (anchorClientY - cachedHostRect.top) - 18;

    // Flip horizontally if overflowing either container width or browser right viewport edge
    if (cachedHostRect.left + leftPx + tipW > window.innerWidth - 16) {
      leftPx = (anchorClientX - cachedHostRect.left) - tipW - 14;
    }
    if (cachedHostRect.left + leftPx < 8) {
      leftPx = 8 - cachedHostRect.left;
    }

    // Flip cleanly above card on compact sparklines, or right above cursor on tall fullscreen charts
    if (cachedHostRect.top + topPx + tipH > window.innerHeight - 14) {
      topPx = H <= 130
        ? (svgOffsetTop - tipH - 8)
        : Math.max(8, (anchorClientY - cachedHostRect.top) - tipH - 14);
    }

    refs.box.style.transform = `translate3d(${Math.round(leftPx)}px, ${Math.round(topPx)}px, 0)`;
  }

  function hideHoverIndicatorOnly() {
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = 0;
    }
    lastKey = "";
    crosshairV.style.display = "none";
    snapRing.style.display = "none";
    if (tipRefs) tipRefs.box.style.display = "none";
    svg.style.cursor = lockedSeries !== null ? "crosshair" : "default";
    if (onHighlight) onHighlight(null, overlayHandles, lockedSeries);
  }

  function reset() {
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = 0;
    }
    lastKey = "";
    if (onHighlight) onHighlight(null, overlayHandles, lockedSeries);
    crosshairV.style.display = "none";
    if (lockedSeries === null) {
      activePath.style.display = "none";
    }
    snapRing.style.display = "none";
    if (tipRefs) tipRefs.box.style.display = "none";
    svg.style.cursor = lockedSeries !== null ? "crosshair" : "default";
  }

  function toSvgCoords(clientX, clientY) {
    if (!cachedSvgRect) refreshRects();
    return [
      ((clientX - cachedSvgRect.left) / Math.max(1, cachedSvgRect.width)) * W,
      ((clientY - cachedSvgRect.top) / Math.max(1, cachedSvgRect.height)) * H,
    ];
  }

  svg.addEventListener("mouseenter", refreshRects);

  svg.addEventListener("mousemove", (ev) => {
    if (!isSeriesMode && pinnedHit !== null) return;
    const clientX = ev.clientX;
    const clientY = ev.clientY;
    if (rafId) return;
    rafId = requestAnimationFrame(() => {
      rafId = 0;
      if (!isSeriesMode && pinnedHit !== null) return;
      const [sxPt, syPt] = toSvgCoords(clientX, clientY);
      const hit = hitTest(sxPt, syPt, lockedSeries);
      if (!hit) {
        if (isSeriesMode && lockedSeries !== null) {
          hideHoverIndicatorOnly();
        } else {
          reset();
        }
        return;
      }
      svg.style.cursor = "pointer";
      renderActiveHit(hit, clientX, clientY, isSeriesMode && lockedSeries !== null);
    });
  });

  svg.addEventListener("mouseleave", () => {
    if (isSeriesMode && lockedSeries !== null) {
      hideHoverIndicatorOnly();
    } else if (pinnedHit === null) {
      reset();
    }
  });

  host.addEventListener("mouseleave", () => {
    if (isSeriesMode && lockedSeries !== null) {
      hideHoverIndicatorOnly();
    } else if (pinnedHit === null) {
      reset();
    }
  });

  svg.addEventListener("click", (ev) => {
    refreshRects();
    const [sxPt, syPt] = toSvgCoords(ev.clientX, ev.clientY);
    if (isSeriesMode) {
      if (lockedSeries !== null) {
        // Clicking anywhere on the canvas while locked unlocks back to full multi-series view
        updateLockedSeries(null);
        reset();
        return;
      }
      const hit = hitTest(sxPt, syPt, null);
      if (hit) {
        updateLockedSeries(seriesKey(hit));
        renderActiveHit(hit, ev.clientX, ev.clientY, true);
      }
      return;
    }

    const hit = hitTest(sxPt, syPt, null);
    if (!hit) {
      if (pinnedHit !== null) {
        pinnedHit = null;
        reset();
      }
      return;
    }
    if (pinnedHit !== null && hitKey(pinnedHit) === hitKey(hit)) {
      pinnedHit = null;
      reset();
    } else {
      pinnedHit = hit;
      renderActiveHit(hit, ev.clientX, ev.clientY, true);
    }
  });

  return {
    svg,
    previewHit(hit) {
      if (pinnedHit !== null || lockedSeries !== null) return;
      refreshRects();
      renderActiveHit(hit, null, null, false);
    },
    togglePinHit(hit) {
      refreshRects();
      if (isSeriesMode) {
        const targetSeries = seriesKey(hit);
        if (lockedSeries === targetSeries) {
          updateLockedSeries(null);
          reset();
        } else {
          updateLockedSeries(targetSeries);
          lastKey = "";
          renderActiveHit(hit, null, null, true);
        }
        return;
      }
      if (pinnedHit !== null && hitKey(pinnedHit) === hitKey(hit)) {
        pinnedHit = null;
        reset();
      } else {
        pinnedHit = hit;
        renderActiveHit(hit, null, null, true);
      }
    },
    getLockedSeries: () => lockedSeries,
    isPinned: () => pinnedHit !== null || lockedSeries !== null,
    resetIfUnpinned() {
      if (isSeriesMode && lockedSeries !== null) {
        hideHoverIndicatorOnly();
      } else if (pinnedHit === null) {
        reset();
      }
    },
  };
}
