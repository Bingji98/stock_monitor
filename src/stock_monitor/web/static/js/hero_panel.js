/**
 * Top Hero Cockpit Status, Objective Triggers & Liquidity Pulse Strip (`js/hero_panel.js`)
 * Keeps all Hero DOM rendering self-contained and 100% XSS-safe (`el()` + `replaceChildren()`).
 */

import { el, fmtNum, fmtSigned } from "./dom.js";

function fmtIntComma(val) {
  return Math.round(Number(val)).toLocaleString("en-US");
}

function fmtSignedIntComma(val) {
  const n = Math.round(Number(val));
  const absStr = Math.abs(n).toLocaleString("en-US");
  return n >= 0 ? `+${absStr}` : `-${absStr}`;
}

function fmtYiOrBn(yiVal, lang) {
  return lang === "en" ? fmtNum(Number(yiVal) / 10.0, 1) : fmtIntComma(yiVal);
}

function renderTurnoverPulse(snap, L, lang) {
  const bar = document.getElementById("turnover-pulse-bar");
  if (!bar) return;
  bar.replaceChildren();
  const ts = snap && snap.turnover_summary;
  if (!ts || ts.actual_turnover_tn === null || ts.actual_turnover_tn === undefined) {
    bar.hidden = true;
    return;
  }
  bar.hidden = false;

  const actStr = fmtNum(ts.actual_turnover_tn, 2);
  const projStr = fmtNum(ts.projected_turnover_tn ?? ts.actual_turnover_tn, 2);
  const primaryText = ts.is_intraday_projected
    ? L.turnPrimaryIntraFmt(actStr, projStr)
    : L.turnPrimaryClosedFmt(actStr);
  bar.appendChild(el("span", "tp-chip tp-primary", primaryText));

  if (ts.delta_prev_yi !== null && ts.delta_prev_yi !== undefined && !Number.isNaN(Number(ts.delta_prev_yi))) {
    const dyi = Number(ts.delta_prev_yi);
    const dpct = ts.delta_prev_pct !== null && ts.delta_prev_pct !== undefined ? fmtSigned(ts.delta_prev_pct, 1) : "0.0";
    const amtDisp = lang === "en" ? fmtSigned(dyi / 10.0, 1) : fmtSignedIntComma(dyi);
    const deltaText = ts.is_intraday_projected
      ? L.turnDeltaIntraFmt(amtDisp, dpct)
      : L.turnDeltaClosedFmt(amtDisp, dpct);
    bar.appendChild(el("span", dyi >= 0 ? "tp-chip tp-up" : "tp-chip tp-down", deltaText));
  }

  if (ts.adv_count !== null && ts.adv_count !== undefined && ts.dec_count !== null && ts.dec_count !== undefined) {
    const adv = Number(ts.adv_count);
    const dec = Number(ts.dec_count);
    const tot = Number(ts.total_count || (adv + dec) || 1);
    const advPct = fmtNum((100.0 * adv) / Math.max(tot, 1), 1);
    const adText = L.turnAdvDecFmt
      ? L.turnAdvDecFmt(fmtIntComma(adv), fmtIntComma(dec), advPct)
      : `Adv ${fmtIntComma(adv)} / Dec ${fmtIntComma(dec)} (${advPct}%)`;
    bar.appendChild(el("span", adv >= dec ? "tp-chip tp-up" : "tp-chip tp-down", adText));
  }

  if (ts.vol_ratio_20d !== null && ts.vol_ratio_20d !== undefined) {
    const vr20 = fmtNum(ts.vol_ratio_20d, 2);
    const vr5 = ts.vol_ratio_5d !== null && ts.vol_ratio_5d !== undefined ? fmtNum(ts.vol_ratio_5d, 2) : "--";
    const ma20 = ts.ma20_turnover_tn !== null && ts.ma20_turnover_tn !== undefined ? fmtNum(ts.ma20_turnover_tn, 2) : null;
    bar.appendChild(el("span", "tp-chip", L.turnVolRatioFmt(vr20, ma20, vr5)));
  }

  if (ts.percentile_3y !== null && ts.percentile_3y !== undefined) {
    bar.appendChild(el("span", "tp-chip tp-sub", `${L.pct3y} ${fmtNum(ts.percentile_3y, 0)}%`));
  }

  const docLink = el("a", "ind-doc-link", L.cardDocLink);
  docLink.href = "/guide#M1.12";
  bar.appendChild(docLink);
}

function renderTechTurnoverBar(snap, L, lang) {
  const bar = document.getElementById("tech-turnover-bar");
  if (!bar) return;
  bar.replaceChildren();
  const tech = snap && snap.turnover_summary && snap.turnover_summary.tech;
  if (!tech || tech.actual_turnover_yi === null || tech.actual_turnover_yi === undefined) {
    bar.hidden = true;
    return;
  }
  bar.hidden = false;

  const actDisp = fmtYiOrBn(tech.actual_turnover_yi, lang);
  const projDisp = fmtYiOrBn(tech.projected_turnover_yi ?? tech.actual_turnover_yi, lang);
  const pText = tech.is_intraday_projected
    ? L.techPrimaryIntraFmt(actDisp, projDisp)
    : L.techPrimaryClosedFmt(actDisp);
  bar.appendChild(el("span", "tp-chip tp-tech-primary", pText));

  if (tech.share_of_all_a_pct !== null && tech.share_of_all_a_pct !== undefined) {
    const shStr = fmtNum(tech.share_of_all_a_pct, 1);
    const dSh =
      tech.share_delta_prev_pct !== null && tech.share_delta_prev_pct !== undefined
        ? fmtSigned(tech.share_delta_prev_pct, 2)
        : null;
    const redLine = Number(tech.crowding_red_line_pct || 38.5);
    const shCls =
      Number(tech.share_of_all_a_pct) >= redLine
        ? "tp-chip tp-alert"
        : Number(tech.share_delta_prev_pct || 0) >= 0
          ? "tp-chip tp-up"
          : "tp-chip tp-down";
    bar.appendChild(el("span", shCls, L.techShareFmt(shStr, dSh)));
  }

  if (tech.delta_prev_yi !== null && tech.delta_prev_yi !== undefined && !Number.isNaN(Number(tech.delta_prev_yi))) {
    const dyi = Number(tech.delta_prev_yi);
    const dpct = tech.delta_prev_pct !== null && tech.delta_prev_pct !== undefined ? fmtSigned(tech.delta_prev_pct, 1) : "0.0";
    const amtDisp = lang === "en" ? fmtSigned(dyi / 10.0, 1) : fmtSignedIntComma(dyi);
    const deltaText = tech.is_intraday_projected
      ? L.turnDeltaIntraFmt(amtDisp, dpct)
      : L.turnDeltaClosedFmt(amtDisp, dpct);
    bar.appendChild(el("span", dyi >= 0 ? "tp-chip tp-up" : "tp-chip tp-down", deltaText));
  }

  const subs = tech.sub_turnover_yi || {};
  if (subs.Electronics !== undefined && subs.Computers !== undefined && subs.Communications !== undefined) {
    const starRaw = tech.is_intraday_projected
      ? (tech.star50_actual_yi ?? tech.star50_turnover_yi)
      : tech.star50_turnover_yi;
    const starDisp = starRaw !== null && starRaw !== undefined ? fmtYiOrBn(starRaw, lang) : null;
    const neDisp = subs.NewEnergy !== undefined && subs.NewEnergy !== null ? fmtYiOrBn(subs.NewEnergy, lang) : null;
    bar.appendChild(
      el(
        "span",
        "tp-chip tp-sub",
        L.techSubFmt(
          fmtYiOrBn(subs.Electronics, lang),
          fmtYiOrBn(subs.Computers, lang),
          fmtYiOrBn(subs.Communications, lang),
          starDisp,
          neDisp
        )
      )
    );
  }

  const docLink = el("a", "ind-doc-link", L.cardDocLink);
  docLink.href = "/guide#M3.17";
  bar.appendChild(docLink);
}

function renderHeroTriggers(snap, L) {
  const host = document.getElementById("hero-triggers");
  if (!host) return;
  host.replaceChildren();
  const trig = (snap && snap.trigger_summary) || {};

  const dk = Boolean(trig.is_double_kill);
  host.appendChild(el("span", dk ? "pill pill-bearish_exit" : "pill pill-neutral_hold", L.trigDoubleKillFmt(dk)));

  const tmtRed = Boolean(trig.tmt_overcrowded);
  const tmtIce = Boolean(trig.tmt_ice_cold);
  const tmtCls = tmtRed ? "pill pill-bearish_exit" : tmtIce ? "pill pill-bullish_entry" : "pill pill-neutral_hold";
  host.appendChild(el("span", tmtCls, L.trigTmtRedFmt(tmtRed, tmtIce)));

  const enCnt = Number(trig.div_entry_triggered_count || 0);
  const enTot = Number(trig.div_entry_total_count || 3);
  host.appendChild(el("span", enCnt > 0 ? "pill pill-bullish_entry" : "pill pill-neutral_hold", L.trigDivEntryFmt(enCnt, enTot)));

  const exCnt = Number(trig.div_exit_triggered_count || 0);
  const exTot = Number(trig.div_exit_total_count || 2);
  host.appendChild(el("span", exCnt > 0 ? "pill pill-bearish_exit" : "pill pill-neutral_hold", L.trigDivExitFmt(exCnt, exTot)));
}

export function renderHeroPanel(snap, L, lang, sigText) {
  const pill = document.getElementById("regime-pill");
  const regKey = String(snap.recommended_regime || "");
  const mState = snap.modules.barbell.state;
  const regLabel = (L.regimes && L.regimes[regKey]) || regKey.replace(/_/g, " ").toUpperCase();
  pill.textContent = `${sigText(mState)} · ${regLabel}`;
  pill.className = `pill pill-${mState}`;

  const mScore = snap.modules.barbell.score;
  const scorePart = mScore !== null && mScore !== undefined ? ` | ${L.masterScorePrefix}: ${fmtNum(mScore, 1)} / 100` : "";
  document.getElementById("asof-label").textContent = `${L.asOfPrefix}: ${snap.as_of_date}${scorePart}`;

  renderHeroTriggers(snap, L);
  renderTurnoverPulse(snap, L, lang);
  renderTechTurnoverBar(snap, L, lang);
}
