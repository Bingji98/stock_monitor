/**
 * Modular Chart 4: Synchronized All-A & Tech (TMT) Interactive Liquidity Charts (`turnover_chart.js`)
 * ===================================================================================================
 * Renders two window-synced (`lookbackWin`: 7D / 30D / 90D / 180D / 1Y / 3Y) SVG panels via `chart_engine.js`:
 *   1. `renderAllATurnoverChart`: All-A daily turnover bars (`万亿` / `Tn RMB`) + overlaid Tech (TMT)
 *      inner slice on the exact same scale + All-A 20D moving-average line + 1.0/1.5/2.0T guides.
 *   2. `renderTechTurnoverChart`: Two-pane synchronized SVG — (Top) TMT Share of All-A (%) with
 *      38.5% red crowding alert & 18.0% green ice-bottom lines; (Bottom) TMT daily turnover bars
 *      (`亿元` / `B RMB`) + 20D moving-average line.
 */

import { mountInteractiveChart, nearestIndexOnX } from "../chart_engine.js";
import { el, fmtNum, fmtSigned, resolveSessionDate, svgEl } from "../dom.js";

function sliceLiquidityWindow(turnoverSummary, lookbackWin) {
  const hist = (turnoverSummary && turnoverSummary.history) || {};
  const dates = hist.dates || [];
  if (dates.length < 2) return null;
  const n = Math.min(dates.length, Math.max(2, Number(lookbackWin) || 30));
  const cut = dates.length - n;
  return {
    n,
    isIntradayProjected: Boolean(turnoverSummary && turnoverSummary.is_intraday_projected),
    dates: dates.slice(cut),
    allATn: (hist.all_a_turnover_tn || []).slice(cut),
    allAMa20Tn: (hist.all_a_ma20_tn || []).slice(cut),
    techYi: (hist.tech_turnover_yi || []).slice(cut),
    techMa20Yi: (hist.tech_ma20_yi || []).slice(cut),
    tmtSharePct: (hist.tmt_share_pct || []).slice(cut),
    star50Yi: (hist.star50_turnover_yi || []).slice(cut),
    redLinePct: Number(hist.tmt_red_line_pct || 38.5),
    iceLinePct: Number(hist.tmt_ice_line_pct || 18.0),
  };
}

function resolveDateAt(idx, n, winDates, availableDates, selectedAsOf) {
  if (winDates && winDates.length === n) return winDates[idx];
  return resolveSessionDate(idx, n, availableDates, selectedAsOf);
}

function buildStaticLegend(items) {
  const legend = el("div", "rrg-legend chart-legend-static");
  items.forEach(([swatchBg, text]) => {
    const chip = el("span", "rrg-legend-item chart-legend-chip");
    const dot = el("span", "rrg-dot");
    dot.style.background = swatchBg;
    chip.appendChild(dot);
    chip.appendChild(el("span", "", text));
    legend.appendChild(chip);
  });
  return legend;
}

function fmtYiDisp(yiVal, isEn) {
  if (yiVal === null || yiVal === undefined || Number.isNaN(Number(yiVal))) return "--";
  return isEn ? `${fmtNum(Number(yiVal) / 10.0, 1)}B` : `${Math.round(Number(yiVal)).toLocaleString("en-US")}亿`;
}

function fmtSignedYiDisp(yiVal, isEn) {
  if (yiVal === null || yiVal === undefined || Number.isNaN(Number(yiVal))) return "--";
  if (isEn) return `${fmtSigned(Number(yiVal) / 10.0, 1)}B`;
  const r = Math.round(Number(yiVal));
  return `${r >= 0 ? "+" : "-"}${Math.abs(r).toLocaleString("en-US")}亿`;
}

export function renderAllATurnoverChart(host, turnoverSummary, ctx, opts = {}) {
  host.replaceChildren();
  const expanded = !!opts.expanded;
  const { L, lookbackWin, availableDates, selectedAsOf, lang } = ctx;
  const isEn = lang === "en";
  const win = sliceLiquidityWindow(turnoverSummary, lookbackWin);
  if (!win) {
    host.appendChild(el("p", "muted-meta", L.signals.warmup));
    return;
  }

  const mDims = opts.modalDims || null;
  const W = expanded ? (mDims ? mDims.width : 1320) : 640;
  const H = expanded ? (mDims ? mDims.height : 660) : 268;
  const padL = 56;
  const padR = 20;
  const padT = 18;
  const padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const n = win.n;
  const unitTn = isEn ? "T" : "万亿";

  const maxVal = Math.max(1.2, ...win.allATn, ...win.allAMa20Tn) * 1.1;
  const sx = (i) => (n === 1 ? padL + plotW / 2 : padL + (i / (n - 1)) * plotW);
  const sy = (v) => padT + (1 - Math.max(0, v) / maxVal) * plotH;
  const stepX = n > 1 ? plotW / (n - 1) : plotW;
  const barW = Math.max(1.15, Math.min(18, stepX * 0.68));

  const legend = buildStaticLegend([
    ["#38bdf8", L.liqLegAllA],
    ["#a78bfa", L.liqLegTechSlice],
    ["#f59e0b", L.liqLegMa20],
  ]);
  const hintNode = el("div", "rrg-guide-note", L.liqAllAHint);

  mountInteractiveChart(host, {
    width: W,
    height: H,
    cssHeight: H,
    headerSlot: legend,
    footerSlot: hintNode,
    showCrosshairV: true,
    padTop: padT,
    padBottom: padB,

    draw({ bgLayer, dataLayer }) {
      bgLayer.appendChild(
        svgEl("rect", { x: padL, y: padT, width: plotW, height: plotH, fill: "rgba(15, 23, 42, 0.45)", stroke: "#26334d", "stroke-width": "1" })
      );

      [0, 0.25, 0.5, 0.75, 1.0].map((f) => maxVal * f).forEach((yv) => {
        const y = sy(yv);
        bgLayer.appendChild(svgEl("line", { x1: padL, y1: y.toFixed(1), x2: W - padR, y2: y.toFixed(1), stroke: "#1e293b", "stroke-width": "1" }));
        const lbl = svgEl("text", { x: padL - 7, y: (y + 3.5).toFixed(1), fill: "#94a3b8", "font-size": "10", "text-anchor": "end" });
        lbl.textContent = `${yv.toFixed(2)}${unitTn}`;
        bgLayer.appendChild(lbl);
      });

      [1.0, 1.5, 2.0, 2.5].forEach((refTn) => {
        if (refTn > 0.15 * maxVal && refTn < 0.94 * maxVal) {
          const ry = sy(refTn);
          bgLayer.appendChild(
            svgEl("line", {
              x1: padL,
              y1: ry.toFixed(1),
              x2: W - padR,
              y2: ry.toFixed(1),
              stroke: refTn >= 2.0 ? "rgba(245, 158, 11, 0.28)" : "rgba(56, 189, 248, 0.2)",
              "stroke-width": "1",
              "stroke-dasharray": "4,4",
            })
          );
        }
      });

      const baseY = sy(0);
      for (let i = 0; i < n; i += 1) {
        const cx = sx(i);
        const x0 = cx - barW / 2;
        const vAll = win.allATn[i];
        const vMa = win.allAMa20Tn[i];
        const vTechTn = (win.techYi[i] || 0) / 10000.0;
        const yAll = sy(vAll);
        const yTech = sy(Math.min(vAll, vTechTn));
        const aboveMa = vAll >= vMa;
        const isProjLast = i === n - 1 && win.isIntradayProjected;

        dataLayer.appendChild(
          svgEl("rect", {
            x: x0.toFixed(2),
            y: yAll.toFixed(2),
            width: barW.toFixed(2),
            height: Math.max(1, baseY - yAll).toFixed(2),
            fill: aboveMa ? "rgba(56, 189, 248, 0.42)" : "rgba(100, 116, 139, 0.36)",
            stroke: isProjLast ? "#38bdf8" : "none",
            "stroke-dasharray": isProjLast ? "2,2" : "none",
          })
        );
        if (vTechTn > 0) {
          dataLayer.appendChild(
            svgEl("rect", {
              x: x0.toFixed(2),
              y: yTech.toFixed(2),
              width: barW.toFixed(2),
              height: Math.max(1, baseY - yTech).toFixed(2),
              fill: "rgba(167, 139, 250, 0.78)",
            })
          );
        }
      }

      const maPts = win.allAMa20Tn.map((v, i) => `${sx(i).toFixed(1)},${sy(v).toFixed(1)}`).join(" ");
      dataLayer.appendChild(svgEl("polyline", { points: maPts, fill: "none", stroke: "#f59e0b", "stroke-width": "2.0" }));
      dataLayer.appendChild(
        svgEl("circle", { cx: sx(n - 1).toFixed(1), cy: sy(win.allATn[n - 1]).toFixed(1), r: "4.6", fill: "#38bdf8", stroke: "#0b1120", "stroke-width": "1.6" })
      );

      const tickIndices = n >= 3 ? [0, Math.floor((n - 1) / 2), n - 1] : [0, n - 1];
      tickIndices.forEach((idx) => {
        const dt = resolveDateAt(idx, n, win.dates, availableDates, selectedAsOf);
        if (!dt) return;
        const anchor = idx === 0 ? "start" : idx === n - 1 ? "end" : "middle";
        const xt = svgEl("text", { x: sx(idx).toFixed(1), y: H - 10, fill: "#94a3b8", "font-size": "10", "text-anchor": anchor });
        xt.textContent = dt;
        bgLayer.appendChild(xt);
      });
    },

    hitTest(svgX, svgY) {
      if (svgX < padL - 10 || svgX > W - padR + 10 || svgY < padT - 8 || svgY > H - padB + 12) return null;
      const idx = nearestIndexOnX(svgX, padL, plotW, n);
      return { idx };
    },

    hitKey: (hit) => String(hit.idx),

    describeHit(hit, isPinned) {
      const i = hit.idx;
      const dt = resolveDateAt(i, n, win.dates, availableDates, selectedAsOf);
      const vAll = win.allATn[i];
      const vMa = win.allAMa20Tn[i] || 1;
      const vr20 = vMa > 0 ? vAll / vMa : 1;
      const dPrevYi = i > 0 ? (vAll - win.allATn[i - 1]) * 10000.0 : null;
      const projTag = i === n - 1 && win.isIntradayProjected ? ` [${L.liqIntraEstTag}]` : "";
      const posTag = i === n - 1 ? ` (${L.tipLatest})` : i === 0 ? ` (${L.tipStart})` : "";
      return {
        color: vAll >= vMa ? "#38bdf8" : "#94a3b8",
        title: `${L.liqTipAllATitle}${projTag}`,
        rows: [
          [L.tipDate, `${dt}${posTag}`],
          [
            L.liqTipAllAAmt,
            `${fmtNum(vAll, 2)}${unitTn}` + (dPrevYi !== null ? ` (${fmtSignedYiDisp(dPrevYi, isEn)})` : ""),
          ],
          [L.liqTipMa20Ratio, `${fmtNum(vMa, 2)}${unitTn} · ${fmtNum(vr20, 2)}x`],
          [L.liqTipTechSlice, `${fmtYiDisp(win.techYi[i], isEn)} (${fmtNum(win.tmtSharePct[i], 1)}%)`],
        ],
        badgeText: vr20 >= 1.15 ? L.liqVerdictExpand : vr20 <= 0.72 ? L.liqVerdictShrink : L.liqVerdictNormal,
        badgeColor: vr20 >= 1.15 ? "#10b981" : vr20 <= 0.72 ? "#f59e0b" : "#cbd5e1",
        pinText: isPinned ? L.pinnedNote : L.clickToPin,
        svgX: sx(i),
        svgY: sy(vAll),
      };
    },
  });
}

export function renderTechTurnoverChart(host, turnoverSummary, ctx, opts = {}) {
  host.replaceChildren();
  const expanded = !!opts.expanded;
  const { L, lookbackWin, availableDates, selectedAsOf, lang } = ctx;
  const isEn = lang === "en";
  const win = sliceLiquidityWindow(turnoverSummary, lookbackWin);
  if (!win) {
    host.appendChild(el("p", "muted-meta", L.signals.warmup));
    return;
  }

  const mDims = opts.modalDims || null;
  const W = expanded ? (mDims ? mDims.width : 1320) : 640;
  const H = expanded ? (mDims ? mDims.height : 660) : 268;
  const padL = 56;
  const padR = 20;
  const topY0 = 16;
  const topY1 = expanded ? Math.round(H * 0.52) : 136;
  const botY0 = expanded ? Math.round(H * 0.58) : 154;
  const botY1 = expanded ? H - 38 : 234;
  const padB = H - botY1;
  const plotW = W - padL - padR;
  const n = win.n;

  const shMin = Math.min(14.0, ...win.tmtSharePct, win.iceLinePct - 2.0);
  const shMax = Math.max(42.0, ...win.tmtSharePct, win.redLinePct + 2.5);
  const shSpan = Math.max(5.0, shMax - shMin);
  const maxTechYi = Math.max(1500.0, ...win.techYi, ...win.techMa20Yi) * 1.12;

  const sx = (i) => (n === 1 ? padL + plotW / 2 : padL + (i / (n - 1)) * plotW);
  const syShare = (v) => topY0 + (1 - (v - shMin) / shSpan) * (topY1 - topY0);
  const syAmt = (v) => botY0 + (1 - Math.max(0, v) / maxTechYi) * (botY1 - botY0);
  const stepX = n > 1 ? plotW / (n - 1) : plotW;
  const barW = Math.max(1.15, Math.min(18, stepX * 0.68));

  const legend = buildStaticLegend([
    ["#a78bfa", L.liqLegTmtShare],
    ["#ef4444", `${L.liqLegRedLine} (${win.redLinePct}%)`],
    ["#f59e0b", L.liqLegTechAmtMa20],
  ]);
  const hintNode = el("div", "rrg-guide-note", L.liqTechHint);

  mountInteractiveChart(host, {
    width: W,
    height: H,
    cssHeight: H,
    headerSlot: legend,
    footerSlot: hintNode,
    showCrosshairV: true,
    padTop: topY0,
    padBottom: padB,

    draw({ bgLayer, dataLayer }) {
      bgLayer.appendChild(
        svgEl("rect", { x: padL, y: topY0, width: plotW, height: botY1 - topY0, fill: "rgba(15, 23, 42, 0.45)", stroke: "#26334d", "stroke-width": "1" })
      );

      const yRed = syShare(win.redLinePct);
      const yIce = syShare(win.iceLinePct);
      bgLayer.appendChild(
        svgEl("rect", { x: padL, y: topY0, width: plotW, height: Math.max(0, yRed - topY0), fill: "rgba(239, 68, 68, 0.09)" })
      );
      bgLayer.appendChild(
        svgEl("line", { x1: padL, y1: yRed.toFixed(1), x2: W - padR, y2: yRed.toFixed(1), stroke: "#ef4444", "stroke-width": "1.2", "stroke-dasharray": "4,3" })
      );
      bgLayer.appendChild(
        svgEl("line", { x1: padL, y1: yIce.toFixed(1), x2: W - padR, y2: yIce.toFixed(1), stroke: "#10b981", "stroke-width": "1.1", "stroke-dasharray": "4,3" })
      );

      [shMin, (shMin + shMax) / 2, win.redLinePct].forEach((sv) => {
        const y = syShare(sv);
        const lbl = svgEl("text", {
          x: padL - 7,
          y: (y + 3.5).toFixed(1),
          fill: Math.abs(sv - win.redLinePct) < 0.05 ? "#fca5a5" : "#94a3b8",
          "font-size": "10",
          "text-anchor": "end",
        });
        lbl.textContent = `${sv.toFixed(1)}%`;
        bgLayer.appendChild(lbl);
      });

      bgLayer.appendChild(svgEl("line", { x1: padL, y1: botY0 - 8, x2: W - padR, y2: botY0 - 8, stroke: "#26334d", "stroke-width": "1" }));
      [0, maxTechYi * 0.5, maxTechYi * 0.9].forEach((av) => {
        const y = syAmt(av);
        bgLayer.appendChild(svgEl("line", { x1: padL, y1: y.toFixed(1), x2: W - padR, y2: y.toFixed(1), stroke: "#1e293b", "stroke-width": "1" }));
        const lbl = svgEl("text", { x: padL - 7, y: (y + 3.5).toFixed(1), fill: "#94a3b8", "font-size": "9.5", "text-anchor": "end" });
        lbl.textContent = fmtYiDisp(av, isEn);
        bgLayer.appendChild(lbl);
      });

      const shPolyPts = win.tmtSharePct.map((v, i) => `${sx(i).toFixed(1)},${syShare(v).toFixed(1)}`).join(" ");
      const shAreaPts = `${sx(0).toFixed(1)},${topY1} ${shPolyPts} ${sx(n - 1).toFixed(1)},${topY1}`;
      dataLayer.appendChild(svgEl("polygon", { points: shAreaPts, fill: "rgba(167, 139, 250, 0.14)" }));
      dataLayer.appendChild(svgEl("polyline", { points: shPolyPts, fill: "none", stroke: "#a78bfa", "stroke-width": "2.2" }));
      dataLayer.appendChild(
        svgEl("circle", { cx: sx(n - 1).toFixed(1), cy: syShare(win.tmtSharePct[n - 1]).toFixed(1), r: "4.6", fill: "#a78bfa", stroke: "#0b1120", "stroke-width": "1.6" })
      );

      for (let i = 0; i < n; i += 1) {
        const cx = sx(i);
        const vYi = win.techYi[i];
        const yTop = syAmt(vYi);
        const hot = win.tmtSharePct[i] >= win.redLinePct;
        dataLayer.appendChild(
          svgEl("rect", {
            x: (cx - barW / 2).toFixed(2),
            y: yTop.toFixed(2),
            width: barW.toFixed(2),
            height: Math.max(1, botY1 - yTop).toFixed(2),
            fill: hot ? "rgba(239, 68, 68, 0.58)" : "rgba(167, 139, 250, 0.48)",
          })
        );
      }

      const techMaPts = win.techMa20Yi.map((v, i) => `${sx(i).toFixed(1)},${syAmt(v).toFixed(1)}`).join(" ");
      dataLayer.appendChild(svgEl("polyline", { points: techMaPts, fill: "none", stroke: "#f59e0b", "stroke-width": "1.8" }));

      const tickIndices = n >= 3 ? [0, Math.floor((n - 1) / 2), n - 1] : [0, n - 1];
      tickIndices.forEach((idx) => {
        const dt = resolveDateAt(idx, n, win.dates, availableDates, selectedAsOf);
        if (!dt) return;
        const anchor = idx === 0 ? "start" : idx === n - 1 ? "end" : "middle";
        const xt = svgEl("text", { x: sx(idx).toFixed(1), y: H - 10, fill: "#94a3b8", "font-size": "10", "text-anchor": anchor });
        xt.textContent = dt;
        bgLayer.appendChild(xt);
      });
    },

    hitTest(svgX, svgY) {
      if (svgX < padL - 10 || svgX > W - padR + 10 || svgY < topY0 - 8 || svgY > botY1 + 12) return null;
      const idx = nearestIndexOnX(svgX, padL, plotW, n);
      return { idx };
    },

    hitKey: (hit) => String(hit.idx),

    describeHit(hit, isPinned) {
      const i = hit.idx;
      const dt = resolveDateAt(i, n, win.dates, availableDates, selectedAsOf);
      const sh = win.tmtSharePct[i];
      const vYi = win.techYi[i];
      const vMaYi = win.techMa20Yi[i] || 1;
      const vr20 = vMaYi > 0 ? vYi / vMaYi : 1;
      const dPrevYi = i > 0 ? vYi - win.techYi[i - 1] : null;
      const hot = sh >= win.redLinePct;
      const ice = sh <= win.iceLinePct;
      const projTag = i === n - 1 && win.isIntradayProjected ? ` [${L.liqIntraEstTag}]` : "";
      const posTag = i === n - 1 ? ` (${L.tipLatest})` : i === 0 ? ` (${L.tipStart})` : "";

      return {
        color: hot ? "#ef4444" : ice ? "#10b981" : "#a78bfa",
        title: `${L.liqTipTechTitle}${projTag}`,
        rows: [
          [L.tipDate, `${dt}${posTag}`],
          [L.liqTipTechShare, `${fmtNum(sh, 2)}% (${L.liqLegRedLine} ${win.redLinePct}%)`],
          [
            L.liqTipTechAmt,
            `${fmtYiDisp(vYi, isEn)}` + (dPrevYi !== null ? ` (${fmtSignedYiDisp(dPrevYi, isEn)})` : ""),
          ],
          [L.liqTipMa20Ratio, `${fmtYiDisp(vMaYi, isEn)} · ${fmtNum(vr20, 2)}x`],
          [L.liqTipStar50, fmtYiDisp(win.star50Yi[i], isEn)],
        ],
        badgeText: hot ? L.liqVerdictCrowded : ice ? L.liqVerdictIce : L.liqVerdictSafe,
        badgeColor: hot ? "#ef4444" : ice ? "#10b981" : "#a78bfa",
        pinText: isPinned ? L.pinnedNote : L.clickToPin,
        svgX: sx(i),
        svgY: syShare(sh),
      };
    },
  });
}
