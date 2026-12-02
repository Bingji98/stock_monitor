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

export function renderAllATurnoverChart(host, turnoverSummary, ctx) {
  host.replaceChildren();
  const { L, lookbackWin, availableDates, selectedAsOf, lang } = ctx;
  const isEn = lang === "en";
  const win = sliceLiquidityWindow(turnoverSummary, lookbackWin);
  if (!win) {
    host.appendChild(el("p", "muted-meta", L.signals.warmup));
    return;
  }

  const W = 640;
  const H = 268;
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

  const legend = el("div", "chart-legend");
  const addLeg = (swatchBg, text) => {
    const chip = el("span", "legend-chip");
    const dot = el("span", "legend-dot");
    dot.style.background = swatchBg;
    chip.appendChild(dot);
    chip.appendChild(el("span", "", text));
    legend.appendChild(chip);
  };
  addLeg("#38bdf8", L.liqLegAllA);
  addLeg("#a78bfa", L.liqLegTechSlice);
  addLeg("#f59e0b", L.liqLegMa20);
  host.appendChild(legend);

  const canvasHost = el("div", "");
  host.appendChild(canvasHost);
  host.appendChild(el("p", "chart-hint", L.liqAllAHint));

  mountInteractiveChart(canvasHost, {
    width: W,
    height: H,
    draw({ bgLayer, dataLayer }) {
      const ySteps = [0, 0.25, 0.5, 0.75, 1.0].map((f) => maxVal * f);
      ySteps.forEach((yv) => {
        const y = sy(yv);
        bgLayer.appendChild(svgEl("line", { x1: padL, y1: y, x2: W - padR, y2: y, stroke: "#1e293b", "stroke-width": "1" }));
        const lbl = svgEl("text", { x: padL - 7, y: y + 4, fill: "#94a3b8", "font-size": "10", "text-anchor": "end" });
        lbl.textContent = `${yv.toFixed(2)}${unitTn}`;
        bgLayer.appendChild(lbl);
      });

      [1.0, 1.5, 2.0, 2.5].forEach((refTn) => {
        if (refTn > 0.15 * maxVal && refTn < 0.94 * maxVal) {
          const ry = sy(refTn);
          bgLayer.appendChild(
            svgEl("line", {
              x1: padL,
              y1: ry,
              x2: W - padR,
              y2: ry,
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
      dataLayer.appendChild(
        svgEl("polyline", { points: maPts, fill: "none", stroke: "#f59e0b", "stroke-width": "1.9" })
      );

      [0, Math.floor((n - 1) / 2), n - 1].forEach((idx) => {
        const anchor = idx === 0 ? "start" : idx === n - 1 ? "end" : "middle";
        const xt = svgEl("text", { x: sx(idx), y: H - 10, fill: "#64748b", "font-size": "10", "text-anchor": anchor });
        xt.textContent = resolveSessionDate(idx, n, availableDates, selectedAsOf, win.dates);
        bgLayer.appendChild(xt);
      });
    },
    hitTest(svgX) {
      if (svgX < padL - 10 || svgX > W - padR + 10) return null;
      const idx = nearestIndexOnX(svgX, n, padL, W - padR);
      return {
        key: String(idx),
        idx,
        scanline: { x: sx(idx), y1: padT, y2: padT + plotH, stroke: "#94a3b8" },
        dots: [
          { x: sx(idx), y: sy(win.allATn[idx]), r: 5, fill: "#38bdf8" },
          { x: sx(idx), y: sy(win.allAMa20Tn[idx]), r: 4, fill: "#f59e0b" },
        ],
      };
    },
    describeHit(hit, pinned) {
      const i = hit.idx;
      const dt = resolveSessionDate(i, n, availableDates, selectedAsOf, win.dates);
      const vAll = win.allATn[i];
      const vMa = win.allAMa20Tn[i] || 1;
      const vr20 = vMa > 0 ? vAll / vMa : 1;
      const dPrevYi = i > 0 ? (vAll - win.allATn[i - 1]) * 10000.0 : null;
      const projTag = i === n - 1 && win.isIntradayProjected ? ` [${L.liqIntraEstTag}]` : "";
      return {
        accentColor: vAll >= vMa ? "#38bdf8" : "#94a3b8",
        title: `${L.liqTipAllATitle}${projTag}`,
        rows: [
          [L.tipDate, `${dt}${i === n - 1 ? ` (${L.tipLatest})` : ""}`],
          [
            L.liqTipAllAAmt,
            `${fmtNum(vAll, 2)}${unitTn}` + (dPrevYi !== null ? ` (${fmtSignedYiDisp(dPrevYi, isEn)})` : ""),
          ],
          [L.liqTipMa20Ratio, `${fmtNum(vMa, 2)}${unitTn} · ${fmtNum(vr20, 2)}x`],
          [L.liqTipTechSlice, `${fmtYiDisp(win.techYi[i], isEn)} (${fmtNum(win.tmtSharePct[i], 1)}%)`],
        ],
        verdict: vr20 >= 1.15 ? L.liqVerdictExpand : vr20 <= 0.72 ? L.liqVerdictShrink : L.liqVerdictNormal,
        verdictColor: vr20 >= 1.15 ? "#10b981" : vr20 <= 0.72 ? "#f59e0b" : "#cbd5e1",
        pinText: pinned ? L.pinnedNote : L.clickToPin,
      };
    },
  });
}

export function renderTechTurnoverChart(host, turnoverSummary, ctx) {
  host.replaceChildren();
  const { L, lookbackWin, availableDates, selectedAsOf, lang } = ctx;
  const isEn = lang === "en";
  const win = sliceLiquidityWindow(turnoverSummary, lookbackWin);
  if (!win) {
    host.appendChild(el("p", "muted-meta", L.signals.warmup));
    return;
  }

  const W = 640;
  const H = 268;
  const padL = 56;
  const padR = 20;
  const topY0 = 16;
  const topY1 = 136;
  const botY0 = 154;
  const botY1 = 234;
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

  const legend = el("div", "chart-legend");
  const addLeg = (swatchBg, text) => {
    const chip = el("span", "legend-chip");
    const dot = el("span", "legend-dot");
    dot.style.background = swatchBg;
    chip.appendChild(dot);
    chip.appendChild(el("span", "", text));
    legend.appendChild(chip);
  };
  addLeg("#a78bfa", L.liqLegTmtShare);
  addLeg("#ef4444", `${L.liqLegRedLine} (${win.redLinePct}%)`);
  addLeg("#f59e0b", L.liqLegTechAmtMa20);
  host.appendChild(legend);

  const canvasHost = el("div", "");
  host.appendChild(canvasHost);
  host.appendChild(el("p", "chart-hint", L.liqTechHint));

  mountInteractiveChart(canvasHost, {
    width: W,
    height: H,
    draw({ bgLayer, dataLayer }) {
      const yRed = syShare(win.redLinePct);
      const yIce = syShare(win.iceLinePct);

      bgLayer.appendChild(
        svgEl("rect", {
          x: padL,
          y: topY0,
          width: plotW,
          height: Math.max(0, yRed - topY0),
          fill: "rgba(239, 68, 68, 0.09)",
        })
      );
      bgLayer.appendChild(
        svgEl("line", { x1: padL, y1: yRed, x2: W - padR, y2: yRed, stroke: "#ef4444", "stroke-width": "1.2", "stroke-dasharray": "4,3" })
      );
      bgLayer.appendChild(
        svgEl("line", { x1: padL, y1: yIce, x2: W - padR, y2: yIce, stroke: "#10b981", "stroke-width": "1.1", "stroke-dasharray": "4,3" })
      );

      [shMin, (shMin + shMax) / 2, win.redLinePct].forEach((sv) => {
        const y = syShare(sv);
        const lbl = svgEl("text", {
          x: padL - 7,
          y: y + 4,
          fill: Math.abs(sv - win.redLinePct) < 0.05 ? "#fca5a5" : "#94a3b8",
          "font-size": "10",
          "text-anchor": "end",
        });
        lbl.textContent = `${sv.toFixed(1)}%`;
        bgLayer.appendChild(lbl);
      });

      bgLayer.appendChild(svgEl("line", { x1: padL, y1: botY0 - 8, x2: W - padR, y2: botY0 - 8, stroke: "#1e293b", "stroke-width": "1" }));
      [0, maxTechYi * 0.5, maxTechYi * 0.9].forEach((av) => {
        const y = syAmt(av);
        bgLayer.appendChild(svgEl("line", { x1: padL, y1: y, x2: W - padR, y2: y, stroke: "#1e293b", "stroke-width": "1" }));
        const lbl = svgEl("text", { x: padL - 7, y: y + 4, fill: "#94a3b8", "font-size": "9.5", "text-anchor": "end" });
        lbl.textContent = fmtYiDisp(av, isEn);
        bgLayer.appendChild(lbl);
      });

      const shPolyPts = win.tmtSharePct.map((v, i) => `${sx(i).toFixed(1)},${syShare(v).toFixed(1)}`).join(" ");
      const shAreaPts = `${sx(0).toFixed(1)},${topY1} ${shPolyPts} ${sx(n - 1).toFixed(1)},${topY1}`;
      dataLayer.appendChild(svgEl("polygon", { points: shAreaPts, fill: "rgba(167, 139, 250, 0.14)" }));
      dataLayer.appendChild(svgEl("polyline", { points: shPolyPts, fill: "none", stroke: "#a78bfa", "stroke-width": "2.1" }));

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
      dataLayer.appendChild(svgEl("polyline", { points: techMaPts, fill: "none", stroke: "#f59e0b", "stroke-width": "1.7" }));

      [0, Math.floor((n - 1) / 2), n - 1].forEach((idx) => {
        const anchor = idx === 0 ? "start" : idx === n - 1 ? "end" : "middle";
        const xt = svgEl("text", { x: sx(idx), y: H - 10, fill: "#64748b", "font-size": "10", "text-anchor": anchor });
        xt.textContent = resolveSessionDate(idx, n, availableDates, selectedAsOf, win.dates);
        bgLayer.appendChild(xt);
      });
    },
    hitTest(svgX) {
      if (svgX < padL - 10 || svgX > W - padR + 10) return null;
      const idx = nearestIndexOnX(svgX, n, padL, W - padR);
      const hot = win.tmtSharePct[idx] >= win.redLinePct;
      return {
        key: String(idx),
        idx,
        scanline: { x: sx(idx), y1: topY0, y2: botY1, stroke: "#94a3b8" },
        dots: [
          { x: sx(idx), y: syShare(win.tmtSharePct[idx]), r: 5, fill: hot ? "#ef4444" : "#a78bfa" },
          { x: sx(idx), y: syAmt(win.techYi[idx]), r: 4, fill: "#f59e0b" },
        ],
      };
    },
    describeHit(hit, pinned) {
      const i = hit.idx;
      const dt = resolveSessionDate(i, n, availableDates, selectedAsOf, win.dates);
      const sh = win.tmtSharePct[i];
      const vYi = win.techYi[i];
      const vMaYi = win.techMa20Yi[i] || 1;
      const vr20 = vMaYi > 0 ? vYi / vMaYi : 1;
      const dPrevYi = i > 0 ? vYi - win.techYi[i - 1] : null;
      const hot = sh >= win.redLinePct;
      const ice = sh <= win.iceLinePct;
      const projTag = i === n - 1 && win.isIntradayProjected ? ` [${L.liqIntraEstTag}]` : "";

      return {
        accentColor: hot ? "#ef4444" : ice ? "#10b981" : "#a78bfa",
        title: `${L.liqTipTechTitle}${projTag}`,
        rows: [
          [L.tipDate, `${dt}${i === n - 1 ? ` (${L.tipLatest})` : ""}`],
          [L.liqTipTechShare, `${fmtNum(sh, 2)}% (${L.liqLegRedLine} ${win.redLinePct}%)`],
          [
            L.liqTipTechAmt,
            `${fmtYiDisp(vYi, isEn)}` + (dPrevYi !== null ? ` (${fmtSignedYiDisp(dPrevYi, isEn)})` : ""),
          ],
          [L.liqTipMa20Ratio, `${fmtYiDisp(vMaYi, isEn)} · ${fmtNum(vr20, 2)}x`],
          [L.liqTipStar50, fmtYiDisp(win.star50Yi[i], isEn)],
        ],
        verdict: hot ? L.liqVerdictCrowded : ice ? L.liqVerdictIce : L.liqVerdictSafe,
        verdictColor: hot ? "#ef4444" : ice ? "#10b981" : "#a78bfa",
        pinText: pinned ? L.pinnedNote : L.clickToPin,
      };
    },
  });
}
