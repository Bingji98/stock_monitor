/**
 * Modular Chart 1: JdK Relative Rotation Graph (`rrg_chart.js`)
 * Plugs 2D multi-sector rotation trajectories into `mountInteractiveChart`.
 */

import { createLinearScale, distToSegmentSq, mountInteractiveChart } from "../chart_engine.js";
import { el, fmtNum, fmtSigned, resolveSessionDate, svgEl } from "../dom.js";

const RRG_PALETTE = [
  "#38bdf8", "#10b981", "#f59e0b", "#f472b6", "#a78bfa",
  "#fb7185", "#22d3ee", "#84cc16", "#eab308", "#c084fc",
];
let persistedLockedSymbol = null;
let selectedSectorSymbols = null; // null = ALL sectors; Set<string> = custom multi-select overlay

function toggleRrgSymbol(symbol, allSymbols) {
  if (!selectedSectorSymbols || selectedSectorSymbols.size === 0) {
    selectedSectorSymbols = new Set([symbol]);
    return;
  }
  const next = new Set(selectedSectorSymbols);
  if (next.has(symbol)) {
    next.delete(symbol);
  } else {
    next.add(symbol);
  }
  if (next.size === 0 || next.size >= allSymbols.length) {
    selectedSectorSymbols = null;
  } else {
    selectedSectorSymbols = next;
  }
}

function classifyQuadrant(rx, ry, L) {
  if (rx >= 100 && ry >= 100) return { label: L.quads[0], color: "#10b981" };
  if (rx >= 100 && ry < 100) return { label: L.quads[1], color: "#f59e0b" };
  if (rx < 100 && ry < 100) return { label: L.quads[2], color: "#ef4444" };
  return { label: L.quads[3], color: "#38bdf8" };
}

export function renderRRGChart(host, sectors, ctx, opts = {}) {
  const expanded = !!opts.expanded;
  const { L, lookbackWin, availableDates, selectedAsOf, getWinRet } = ctx;
  host.replaceChildren();

  const mDims = opts.modalDims || null;
  const W = expanded ? (mDims ? mDims.width : 1320) : 620;
  const H = expanded ? (mDims ? mDims.height : 660) : 315;
  const PAD_L = 44, PAD_R = 26, PAD_T = 26, PAD_B = 38;
  const plotW = W - PAD_L - PAD_R;
  const plotH = H - PAD_T - PAD_B;

  const drawableSectors = sectors.filter((s) => (s.rrg_trail_ratio || []).slice(-lookbackWin).length > 0);
  const allSymbols = drawableSectors.map((s) => s.symbol);
  if (selectedSectorSymbols) {
    const validSyms = Array.from(selectedSectorSymbols).filter((sym) => allSymbols.includes(sym));
    selectedSectorSymbols = validSyms.length > 0 && validSyms.length < allSymbols.length ? new Set(validSyms) : null;
  }
  const visibleSectors = selectedSectorSymbols
    ? drawableSectors.filter((s) => selectedSectorSymbols.has(s.symbol))
    : drawableSectors;

  const allX = [94, 106], allY = [94, 106];
  visibleSectors.forEach((s) => {
    (s.rrg_trail_ratio || []).slice(-lookbackWin).forEach((x) => allX.push(x));
    (s.rrg_trail_momentum || []).slice(-lookbackWin).forEach((y) => allY.push(y));
  });
  const minX = Math.min(...allX) - 2.8, maxX = Math.max(...allX) + 2.8;
  const minY = Math.min(...allY) - 2.8, maxY = Math.max(...allY) + 2.8;
  const sx = createLinearScale(minX, maxX, PAD_L, W - PAD_R);
  const sy = (v) => H - PAD_B - ((v - minY) / Math.max(1e-6, maxY - minY)) * plotH;

  const cx = Math.max(PAD_L, Math.min(W - PAD_R, sx(100)));
  const cy = Math.max(PAD_T, Math.min(H - PAD_B, sy(100)));

  const legendBar = el("div", "rrg-legend");
  const allChip = el("button", !selectedSectorSymbols ? "series-pill active" : "series-pill", L.seriesAll || "全部");
  allChip.type = "button";
  allChip.addEventListener("click", (ev) => {
    ev.stopPropagation();
    selectedSectorSymbols = null;
    persistedLockedSymbol = null;
    renderRRGChart(host, sectors, ctx, opts);
  });
  legendBar.appendChild(allChip);

  const hintNode = el("div", "rrg-guide-note", L.seriesMultiHint || L.rrgHint);
  const sectorEntries = [];
  let activeFocusState = "";
  const initIdx = persistedLockedSymbol
    ? visibleSectors.findIndex((s) => s.symbol === persistedLockedSymbol)
    : -1;

  const controller = mountInteractiveChart(host, {
    width: W,
    height: H,
    cssHeight: H,
    headerSlot: legendBar,
    footerSlot: hintNode,
    pinMode: "series",
    seriesKey: (hit) => hit.entryIdx,
    initialLockedSeries: initIdx >= 0 ? initIdx : null,
    onLockChange: (lockedIdx) => {
      persistedLockedSymbol =
        lockedIdx !== null && sectorEntries[lockedIdx] ? sectorEntries[lockedIdx].sec.symbol : null;
    },

    // Stage 1: Fill visual layers
    draw({ bgLayer, dataLayer }) {
      bgLayer.appendChild(svgEl("rect", { x: cx, y: PAD_T, width: Math.max(0, W - PAD_R - cx), height: Math.max(0, cy - PAD_T), fill: "rgba(16, 185, 129, 0.06)" }));
      bgLayer.appendChild(svgEl("rect", { x: cx, y: cy, width: Math.max(0, W - PAD_R - cx), height: Math.max(0, H - PAD_B - cy), fill: "rgba(245, 158, 11, 0.06)" }));
      bgLayer.appendChild(svgEl("rect", { x: PAD_L, y: cy, width: Math.max(0, cx - PAD_L), height: Math.max(0, H - PAD_B - cy), fill: "rgba(239, 68, 68, 0.06)" }));
      bgLayer.appendChild(svgEl("rect", { x: PAD_L, y: PAD_T, width: Math.max(0, cx - PAD_L), height: Math.max(0, cy - PAD_T), fill: "rgba(56, 189, 248, 0.07)" }));
      bgLayer.appendChild(svgEl("rect", { x: PAD_L, y: PAD_T, width: plotW, height: plotH, fill: "none", stroke: "#26334d", "stroke-width": "1" }));

      bgLayer.appendChild(svgEl("line", { x1: cx, y1: PAD_T, x2: cx, y2: H - PAD_B, stroke: "#64748b", "stroke-width": "1.2", "stroke-dasharray": "4,4" }));
      bgLayer.appendChild(svgEl("line", { x1: PAD_L, y1: cy, x2: W - PAD_R, y2: cy, stroke: "#64748b", "stroke-width": "1.2", "stroke-dasharray": "4,4" }));

      const cText = svgEl("text", { x: cx + 5, y: cy - 5, fill: "#94a3b8", "font-size": "9.5" });
      cText.textContent = L.rrgCenter;
      bgLayer.appendChild(cText);

      const qSpecs = [
        [W - PAD_R - 8, PAD_T + 15, L.quads[0], "#10b981", "end"],
        [W - PAD_R - 8, H - PAD_B - 8, L.quads[1], "#f59e0b", "end"],
        [PAD_L + 8, H - PAD_B - 8, L.quads[2], "#ef4444", "start"],
        [PAD_L + 8, PAD_T + 15, L.quads[3], "#38bdf8", "start"],
      ];
      qSpecs.forEach(([x, y, txt, col, anchor]) => {
        const tNode = svgEl("text", { x, y, fill: col, "font-size": "11", "font-weight": "700", "text-anchor": anchor });
        tNode.textContent = txt;
        bgLayer.appendChild(tNode);
      });

      const xLbl = svgEl("text", { x: PAD_L + plotW / 2, y: H - 10, fill: "#94a3b8", "font-size": "10.5", "text-anchor": "middle" });
      xLbl.textContent = L.rrgAxisX;
      bgLayer.appendChild(xLbl);

      const yLbl = svgEl("text", {
        x: 14,
        y: PAD_T + plotH / 2,
        fill: "#94a3b8",
        "font-size": "10.5",
        "text-anchor": "middle",
        transform: `rotate(-90 14 ${PAD_T + plotH / 2})`,
      });
      yLbl.textContent = L.rrgAxisY;
      bgLayer.appendChild(yLbl);

      sectors.forEach((sec, idx) => {
        const tx = (sec.rrg_trail_ratio || []).slice(-lookbackWin);
        const ty = (sec.rrg_trail_momentum || []).slice(-lookbackWin);
        const td = (sec.rrg_trail_dates || []).slice(-lookbackWin);
        if (!tx.length) return;
        const col = RRG_PALETTE[idx % RRG_PALETTE.length];
        const isVisible = !selectedSectorSymbols || selectedSectorSymbols.has(sec.symbol);

        const chip = el("div", isVisible ? (selectedSectorSymbols ? "rrg-legend-item active" : "rrg-legend-item") : "rrg-legend-item dimmed");
        chip.setAttribute("title", L.seriesMultiHint || "");
        const chipPin = el("span", "rrg-lock-icon", "📌 ");
        chipPin.style.display = "none";
        const chipDot = el("span", "rrg-dot");
        chipDot.style.background = col;
        chip.appendChild(chipPin);
        chip.appendChild(chipDot);
        chip.appendChild(el("span", "", `${sec.name} · ${sec.rrg_quadrant}`));
        chip.addEventListener("click", (ev) => {
          ev.stopPropagation();
          persistedLockedSymbol = null;
          toggleRrgSymbol(sec.symbol, allSymbols);
          renderRRGChart(host, sectors, ctx, opts);
        });
        legendBar.appendChild(chip);

        if (!isVisible) return;
        const pxPts = tx.map((x, i) => [sx(x), sy(ty[i])]);
        const ptsStr = pxPts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");

        const g = svgEl("g", { class: "rrg-sector-trail" });
        const isLongTrail = pxPts.length > 90;
        const isUltraLong = pxPts.length > 500;
        g.appendChild(svgEl("polyline", {
          points: ptsStr,
          fill: "none",
          stroke: col,
          "stroke-width": isUltraLong ? "1.0" : (isLongTrail ? "1.35" : "2.4"),
          "stroke-opacity": isUltraLong ? "0.18" : (isLongTrail ? "0.32" : "0.92"),
          "stroke-linecap": "round",
          "stroke-linejoin": "round",
        }));
        if (isLongTrail) {
          const headStr = pxPts
            .slice(-25)
            .map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`)
            .join(" ");
          g.appendChild(svgEl("polyline", {
            points: headStr,
            fill: "none",
            stroke: col,
            "stroke-width": "2.6",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
          }));
        }

        const [sx0, sy0] = pxPts[0];
        g.appendChild(svgEl("circle", { cx: sx0.toFixed(1), cy: sy0.toFixed(1), r: "3.2", fill: "#0b1120", stroke: col, "stroke-width": "1.6" }));

        const [lx, ly] = pxPts[pxPts.length - 1];
        g.appendChild(svgEl("circle", { cx: lx.toFixed(1), cy: ly.toFixed(1), r: "6.2", fill: col, stroke: "#0b1120", "stroke-width": "1.8" }));

        const nearRight = lx > W - 155;
        const lbl = svgEl("text", {
          x: (nearRight ? lx - 10 : lx + 10).toFixed(1),
          y: (ly + 4).toFixed(1),
          fill: "#f1f5f9",
          "font-size": "11",
          "font-weight": "600",
          "text-anchor": nearRight ? "end" : "start",
        });
        lbl.textContent = sec.name;
        g.appendChild(lbl);
        dataLayer.appendChild(g);
        sectorEntries.push({ sec, col, tx, ty, td, pxPts, ptsStr, group: g, chip, chipPin });
      });
    },

    // Stage 2: Pure-math hit testing (isolated strictly to `lockedSeries` when solo-locked!)
    hitTest(svgX, svgY, lockedSeries = null) {
      if (lockedSeries !== null && sectorEntries[lockedSeries]) {
        if (svgX < PAD_L - 18 || svgX > W - PAD_R + 18 || svgY < PAD_T - 18 || svgY > H - PAD_B + 18) {
          return null;
        }
        const pts = sectorEntries[lockedSeries].pxPts;
        let minSegSq = Infinity;
        if (pts.length === 1) {
          minSegSq = (svgX - pts[0][0]) ** 2 + (svgY - pts[0][1]) ** 2;
        } else {
          for (let i = 0; i < pts.length - 1; i++) {
            const d2 = distToSegmentSq(svgX, svgY, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]);
            if (d2 < minSegSq) minSegSq = d2;
          }
        }
        if (minSegSq > 6400) return null;

        let bestPtIdx = pts.length - 1;
        let bestNodeDistSq = Infinity;
        for (let i = 0; i < pts.length; i++) {
          const d2 = (svgX - pts[i][0]) ** 2 + (svgY - pts[i][1]) ** 2;
          if (d2 < bestNodeDistSq) {
            bestNodeDistSq = d2;
            bestPtIdx = i;
          }
        }
        return { entryIdx: lockedSeries, ptIdx: bestPtIdx };
      }

      let bestEntryIdx = -1;
      let bestSegDistSq = Infinity;
      sectorEntries.forEach((entry, eIdx) => {
        const pts = entry.pxPts;
        if (pts.length === 1) {
          const d2 = (svgX - pts[0][0]) ** 2 + (svgY - pts[0][1]) ** 2;
          if (d2 < bestSegDistSq) {
            bestSegDistSq = d2;
            bestEntryIdx = eIdx;
          }
          return;
        }
        for (let i = 0; i < pts.length - 1; i++) {
          const d2 = distToSegmentSq(svgX, svgY, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]);
          if (d2 < bestSegDistSq) {
            bestSegDistSq = d2;
            bestEntryIdx = eIdx;
          }
        }
      });
      if (bestEntryIdx < 0 || bestSegDistSq > 256) return null;

      const pts = sectorEntries[bestEntryIdx].pxPts;
      let bestPtIdx = pts.length - 1;
      let bestNodeDistSq = Infinity;
      for (let i = 0; i < pts.length; i++) {
        const d2 = (svgX - pts[i][0]) ** 2 + (svgY - pts[i][1]) ** 2;
        if (d2 < bestNodeDistSq) {
          bestNodeDistSq = d2;
          bestPtIdx = i;
        }
      }
      return { entryIdx: bestEntryIdx, ptIdx: bestPtIdx };
    },

    hitKey: (hit) => `${hit.entryIdx}:${hit.ptIdx}`,

    onHighlight(hit, { activePath }, lockedSeries = null) {
      const focusIdx = lockedSeries !== null ? lockedSeries : (hit ? hit.entryIdx : null);
      const stateKey = `${focusIdx ?? "none"}:${lockedSeries !== null ? 1 : 0}`;
      if (stateKey === activeFocusState) return;
      activeFocusState = stateKey;

      sectorEntries.forEach((entry, i) => {
        const isLockedThis = lockedSeries === i;
        entry.chipPin.style.display = isLockedThis ? "inline" : "none";
        entry.chip.classList.toggle("locked", isLockedThis);

        if (focusIdx === null) {
          entry.group.setAttribute("opacity", "1");
          entry.chip.classList.toggle("active", Boolean(selectedSectorSymbols));
          entry.chip.classList.remove("dimmed");
        } else if (i === focusIdx) {
          entry.group.setAttribute("opacity", "1");
          entry.chip.classList.add("active");
          entry.chip.classList.remove("dimmed");
        } else {
          entry.group.setAttribute("opacity", lockedSeries !== null ? "0.08" : "0.15");
          entry.chip.classList.remove("active");
          entry.chip.classList.add("dimmed");
        }
      });
      if (focusIdx !== null && sectorEntries[focusIdx]) {
        const chosen = sectorEntries[focusIdx];
        activePath.setAttribute("points", chosen.ptsStr);
        activePath.setAttribute("stroke", chosen.col);
        activePath.style.display = "";
      } else {
        activePath.style.display = "none";
      }
    },

    describeHit(hit, isSeriesLocked) {
      const entry = sectorEntries[hit.entryIdx];
      const rx = entry.tx[hit.ptIdx];
      const ry = entry.ty[hit.ptIdx];
      const [px, py] = entry.pxPts[hit.ptIdx];
      const qInfo = classifyQuadrant(rx, ry, L);
      const dtStr = (entry.td && entry.td.length === entry.tx.length)
        ? entry.td[hit.ptIdx]
        : resolveSessionDate(hit.ptIdx, entry.tx.length, availableDates, selectedAsOf);
      const posTag = hit.ptIdx === entry.tx.length - 1 ? ` (${L.tipLatest})` : (hit.ptIdx === 0 ? ` (${L.tipStart})` : "");
      const winRet = getWinRet(entry.sec);

      const rows = [];
      if (dtStr) rows.push([L.tipDate, `${dtStr}${posTag}`]);
      rows.push([L.rrgTipRs, `${fmtNum(rx, 2)} · ${rx >= 100 ? L.rrgTipBeat : L.rrgTipLag}`]);
      rows.push([L.rrgTipMom, `${fmtNum(ry, 2)} · ${ry >= 100 ? L.rrgTipUp : L.rrgTipDn}`]);
      if (entry.sec.sharpe_20d !== undefined && entry.sec.sharpe_20d !== null) {
        rows.push([L.rrgTipSharpe || "20D Sharpe", fmtSigned(entry.sec.sharpe_20d, 2)]);
      }
      rows.push([`${L.retFmt(lookbackWin)} / ${L.rrgTipScore}`, `${fmtSigned(winRet, 2)}%  |  ${fmtNum(entry.sec.score, 1)}`]);

      return {
        color: entry.col,
        title: `${entry.sec.name} (${entry.sec.symbol})`,
        rows,
        badgeText: qInfo.label,
        badgeColor: qInfo.color,
        pinText: isSeriesLocked ? L.rrgLockedNote : L.rrgClickToLock,
        svgX: px,
        svgY: py,
      };
    },
  });

  // Bind hover preview onto visible sector chips (clicks handled by additive/subtractive toggle above)
  sectorEntries.forEach((entry, entryIdx) => {
    const latestHit = { entryIdx, ptIdx: entry.pxPts.length - 1 };
    entry.chip.addEventListener("mouseenter", () => controller.previewHit(latestHit));
    entry.chip.addEventListener("mouseleave", () => controller.resetIfUnpinned());
  });
}
