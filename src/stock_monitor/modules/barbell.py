"""Module 5: Barbell Master Controller — Tech-vs-Dividend Scissors & 3D Cockpit (M5.31 - M5.34)."""

from __future__ import annotations

from typing import Any

import pandas as pd

from stock_monitor.config import AppConfig
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.domain.enums import RegimeAllocation, SignalState
from stock_monitor.domain.signals import IndicatorReading, ScoreCard
from stock_monitor.factors.scoring import build_indicator_reading
from stock_monitor.operators.microstructure import compute_realized_vol_ann
from stock_monitor.operators.normalization import safe_denom


def evaluate_barbell_module(
    provider: MarketDataProvider,
    cfg: AppConfig,
    *,
    broad_card: ScoreCard,
    smart_card: ScoreCard,
    tech_card: ScoreCard,
    div_card: ScoreCard,
    smart_meta: dict[str, Any],
    tech_meta: dict[str, Any],
    div_meta: dict[str, Any],
) -> tuple[ScoreCard, dict[str, Any]]:
    """Synthesize Tech-vs-Dividend scissors (M5.31 - M5.34) and compute Barbell regime weights."""
    win_pct = cfg.windows.get("percentile_lookback", 750)
    min_p = cfg.windows.get("min_percentile_periods", 60)
    th = cfg.thresholds["barbell"]

    tech_close: pd.Series = tech_meta.get("tech_composite_close", pd.Series(dtype=float))
    div_close: pd.Series = div_meta.get("div_close", pd.Series(dtype=float))

    # M5.31: Tech minus Dividend 20D & 60D Return Scissors
    if not tech_close.empty and not div_close.empty:
        aligned_div = div_close.reindex(tech_close.index).ffill()
        ret20_diff = 100.0 * (tech_close.pct_change(20) - aligned_div.pct_change(20))
        ret60_diff = 100.0 * (tech_close.pct_change(60) - aligned_div.pct_change(60))
        cur_60_diff = float(ret60_diff.dropna().iloc[-1]) if not ret60_diff.dropna().empty else 0.0
    else:
        ret20_diff = pd.Series(dtype=float)
        cur_60_diff = 0.0

    r_sc_tmp = build_indicator_reading(
        indicator_id="M5.31", name="Scissors", module="barbell", series=ret20_diff, unit="%", pct_window=win_pct, min_periods=min_p
    )
    sc_pct = 50.0 if r_sc_tmp.percentile_3y is None else float(r_sc_tmp.percentile_3y)
    if sc_pct >= th["scissors_extreme_percentile"]:
        sc_sig = SignalState.WARNING
        sc_txt = f"Tech outpaced Dividend to {sc_pct:.0f}th pct extreme; elevated mean-reversion rotation odds toward Dividend."
    elif sc_pct <= (100.0 - th["scissors_extreme_percentile"]):
        sc_sig = SignalState.BULLISH_ENTRY
        sc_txt = f"Tech deeply lagged Dividend ({sc_pct:.0f}th pct); contrarian rebalance window toward Hard Tech."
    else:
        sc_sig = SignalState.NEUTRAL_HOLD
        sc_txt = f"20D Tech-Dividend total-return scissors at {sc_pct:.0f}th pct (60D spread {cur_60_diff:+.1f}%)."
    r_scissors = build_indicator_reading(
        indicator_id="M5.31",
        name="Tech minus Dividend 20D / 60D Return Scissors",
        module="barbell",
        series=ret20_diff,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=sc_sig,
        interpretation=sc_txt,
        extra={"scissors_60d_pct": round(cur_60_diff, 2)},
    )

    # M5.32: TMT / Dividend Turnover Crowding Ratio
    tmt_s: pd.Series = tech_meta.get("tmt_share_series", pd.Series(dtype=float))
    div_s: pd.Series = div_meta.get("div_share_series", pd.Series(dtype=float))
    if not tmt_s.empty and not div_s.empty:
        crowd_ratio = tmt_s / safe_denom(div_s.reindex(tmt_s.index).ffill())
    else:
        crowd_ratio = pd.Series(dtype=float)
    cur_cr = float(crowd_ratio.dropna().iloc[-1]) if not crowd_ratio.dropna().empty else 5.5
    cr_sig = SignalState.WARNING if cur_cr > 10.5 or cur_cr < 2.4 else SignalState.NEUTRAL_HOLD
    r_cr = build_indicator_reading(
        indicator_id="M5.32",
        name="TMT / Dividend Turnover Crowding Ratio",
        module="barbell",
        series=crowd_ratio,
        unit="x",
        pct_window=win_pct,
        min_periods=min_p,
        signal=cr_sig,
        interpretation=f"TMT trades {cur_cr:.2f}x the turnover of CSI Dividend.",
    )

    # M5.33: Derivatives Style & Duration Compass (IM/IH Price Ratio + IH-IM Basis + 30Y TL)
    im_df = provider.get_futures("IM")
    ih_df = provider.get_futures("IH")
    if not im_df.empty and not ih_df.empty:
        im_ih_ratio = im_df["front_price"] / safe_denom(ih_df["front_price"].reindex(im_df.index).ffill())
    else:
        im_ih_ratio = pd.Series(dtype=float)
    ih_im_b_diff = float(smart_meta.get("ih_im_basis_spread", 0.0))
    tl_up = bool(smart_meta.get("tl_10d_up", False))
    im_ih_up = len(im_ih_ratio.dropna()) >= 20 and float(im_ih_ratio.iloc[-1]) > float(im_ih_ratio.iloc[-20:].mean())
    # 3-factor derivatives vote incorporating IM/IH relative trend, IH-IM annualized basis spread, and 30Y TL bond trend (Audit D5)
    growth_votes = int(im_ih_up) + int(not tl_up) + int(ih_im_b_diff < 2.5)
    def_votes = int(not im_ih_up) + int(tl_up) + int(ih_im_b_diff >= 5.0)
    compass_vote = (
        "Growth / Small-Cap Tech"
        if growth_votes >= 2 and def_votes <= 1 and im_ih_up
        else "Defensive / Large-Cap Dividend"
        if def_votes >= 2
        else "Balanced"
    )
    r_compass = build_indicator_reading(
        indicator_id="M5.33",
        name="Futures Style Compass (IM/IH Ratio + Basis + 30Y TL)",
        module="barbell",
        series=im_ih_ratio,
        unit="ratio",
        pct_window=win_pct,
        min_periods=min_p,
        signal=SignalState.BULLISH_ENTRY if compass_vote.startswith("Growth") else SignalState.NEUTRAL_HOLD,
        interpretation=f"Derivatives vote: {compass_vote} (IH-IM basis spread {ih_im_b_diff:+.2f}%, 30Y TL rising={tl_up}).",
        extra={"compass_vote": compass_vote, "ih_im_basis_spread": ih_im_b_diff},
    )

    # M5.34: Master 3D Cockpit & Barbell Regime Allocation Decision
    missing_mods = [
        cid for cid, sc_obj in [("broad", broad_card), ("smart_money", smart_card), ("tech", tech_card), ("dividend", div_card)]
        if sc_obj.score is None
    ]
    b_sc = 50.0 if broad_card.score is None else float(broad_card.score)
    sm_sc = 50.0 if smart_card.score is None else float(smart_card.score)
    t_sc = 50.0 if tech_card.score is None else float(tech_card.score)
    d_sc = 50.0 if div_card.score is None else float(div_card.score)
    sys_env = 0.55 * b_sc + 0.45 * sm_sc

    is_double_kill = bool(smart_meta.get("is_double_kill", False))
    tmt_overcrowded = bool(tech_meta.get("tmt_overcrowded", False))
    div_exit = bool(div_meta.get("div_exit_triggered", False))

    notes: list[str] = []
    if is_double_kill or sys_env <= th["systemic_cash_floor_score"]:
        regime = RegimeAllocation.SYSTEMIC_CASH_DEFENSE
        eq_cap = 25.0
        w_tech = 5.0
        w_div = 20.0
        w_cash = 75.0
        headline = "SYSTEMIC RISK-OFF: Stock-Bond Co-Drawdown / Liquidity Stress — Prioritize Cash & Short Bonds"
        notes.append("Cut overall equity exposure cap to 25%; park 75% in short-duration money/treasury ETFs.")
        notes.append("Wait for IM futures panic short-build to subside and stock-bond correlation to normalize.")
        m_state = SignalState.BEARISH_EXIT
    elif tmt_overcrowded and div_exit:
        regime = RegimeAllocation.DUAL_OVERHEAT_DEFENSE
        eq_cap = 40.0
        w_tech = 15.0
        w_div = 25.0
        w_cash = 60.0
        headline = "DUAL-LEG CAUTION: Both TMT Crowding & Dividend Exit Triggered — Raise Cash/Bond Buffer to 60%"
        notes.append("Both Hard Tech (TMT crowding alert) and CSI Dividend (exit checklist triggered) face elevated risk; avoid rotating into an overextended leg.")
        notes.append("Park 60% in short-duration Treasury/money-market buffer until crowding or valuation spreads reset.")
        m_state = SignalState.WARNING
    elif tmt_overcrowded or (d_sc >= th["defense_tilt_score"] and (d_sc - t_sc >= 10.0) and not div_exit):
        regime = RegimeAllocation.DIVIDEND_DEFENSE
        eq_cap = 70.0
        w_tech = 15.0
        w_div = 55.0
        w_cash = 30.0
        headline = "DEFENSIVE BARBELL TILT: Trim Overcrowded Tech & Overweight CSI Dividend"
        notes.append("Trim Hard Tech exposure while TMT crowding sits in the red zone; tilt proceeds toward CSI Dividend.")
        notes.append("Cross-check dual-listed A/H premium (HSAHP) when splitting onshore CSI Dividend vs HK High-Dividend ETF.")
        m_state = SignalState.WARNING if tmt_overcrowded else SignalState.BULLISH_ENTRY
    elif div_exit or (t_sc >= th["offense_tilt_score"] and (t_sc - d_sc >= 10.0) and not tmt_overcrowded):
        regime = RegimeAllocation.TECH_OFFENSE
        eq_cap = 80.0
        w_tech = 55.0
        w_div = 25.0
        w_cash = 20.0
        headline = "OFFENSIVE BARBELL TILT: Overweight Hard Tech Leaders (Computing / CN Sub / Semiconductors)"
        notes.append("Focus offensive capital on top RRG Leading/Improving tech baskets while TMT crowding stays below 38.5%.")
        if div_exit:
            notes.append("Dividend exit checklist triggered (crowding/tight spread/commodity breakdown); trim Dividend back to core floor.")
        m_state = SignalState.BULLISH_ENTRY
    else:
        regime = RegimeAllocation.BALANCED_BARBELL
        eq_cap = 75.0
        w_tech = 37.5
        w_div = 37.5
        w_cash = 25.0
        headline = "BALANCED BARBELL REGIME: Equal Core Weight Across Hard Tech Offense & CSI Dividend Defense"
        notes.append("Maintain 37.5% Hard Tech ETFs + 37.5% CSI Dividend ETFs + 25% Treasury/Cash buffer.")
        notes.append("Rebalance counter-cyclically when return scissors or sector crowding reaches 90th+ percentile extremes.")
        m_state = SignalState.NEUTRAL_HOLD

    cockpit_score = round(0.35 * sys_env + 0.35 * t_sc + 0.30 * d_sc, 2)
    r_master = _make_master_reading(
        indicator_id="M5.34",
        name="Master 3D Cockpit Score & Barbell Regime",
        module="barbell",
        raw_value=cockpit_score,
        unit="pts",
        signal=m_state,
        interpretation=headline,
        extra={
            "regime": regime.value,
            "systemic_env_score": round(sys_env, 2),
            "weights": {"tech": w_tech, "dividend": w_div, "cash_bond": w_cash},
            "triggers": {
                "is_double_kill": is_double_kill,
                "tmt_overcrowded": tmt_overcrowded,
                "div_exit_triggered": div_exit,
                "missing_modules": missing_mods,
            },
        },
    )

    # M5.35: Barbell Inverse-Volatility Risk-Parity Benchmark & Exact Covariance-Aware Risk Contribution (Audit D6)
    rho_20 = 0.0
    if not tech_close.empty and not div_close.empty:
        t_rets = tech_close.pct_change()
        d_rets = div_close.reindex(tech_close.index).ffill().pct_change()
        vol_t_s = compute_realized_vol_ann(t_rets, 20)
        vol_d_s = compute_realized_vol_ann(d_rets, 20)
        rp_tech_s = 100.0 * vol_d_s / safe_denom(vol_t_s + vol_d_s)
        cur_vt = float(vol_t_s.dropna().iloc[-1]) if not vol_t_s.dropna().empty else 30.0
        cur_vd = float(vol_d_s.dropna().iloc[-1]) if not vol_d_s.dropna().empty else 13.0
        aligned_rets = pd.DataFrame({"t": t_rets, "d": d_rets}).dropna().iloc[-20:]
        if len(aligned_rets) >= 10:
            corr_val = float(aligned_rets["t"].corr(aligned_rets["d"]))
            if not pd.isna(corr_val):
                rho_20 = float(min(0.99, max(-0.99, corr_val)))
    else:
        rp_tech_s = pd.Series(dtype=float)
        cur_vt = 30.0
        cur_vd = 13.0

    rp_tech_pct = 100.0 * cur_vd / max(1e-6, cur_vt + cur_vd)
    rp_div_pct = 100.0 - rp_tech_pct
    # Exact Euler variance risk contribution on the equity risk sub-portfolio: RC_i = w_i * (Sigma w)_i / (w^T Sigma w)
    cov_td = rho_20 * cur_vt * cur_vd
    mrc_t = w_tech * (w_tech * (cur_vt ** 2) + w_div * cov_td)
    mrc_d = w_div * (w_div * (cur_vd ** 2) + w_tech * cov_td)
    port_var = max(1e-9, mrc_t + mrc_d)
    tech_risk_contrib = float(min(100.0, max(0.0, 100.0 * mrc_t / port_var)))
    r_rp = build_indicator_reading(
        indicator_id="M5.35",
        name="Barbell Inverse-Vol Risk-Parity & Risk Budget Share",
        module="barbell",
        series=rp_tech_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=SignalState.WARNING if tech_risk_contrib >= 82.0 else SignalState.NEUTRAL_HOLD,
        interpretation=(
            f"Equal-risk equity split is {rp_tech_pct:.1f}% Tech / {rp_div_pct:.1f}% Dividend "
            f"(Tech 20D vol {cur_vt:.1f}% vs Div {cur_vd:.1f}%, corr {rho_20:+.2f}; active Tech variance share={tech_risk_contrib:.1f}%)."
        ),
        extra={
            "tech_vol_20d_pct": round(cur_vt, 2),
            "dividend_vol_20d_pct": round(cur_vd, 2),
            "equity_corr_20d": round(rho_20, 3),
            "risk_parity_tech_pct": round(rp_tech_pct, 2),
            "risk_parity_dividend_pct": round(rp_div_pct, 2),
            "active_tech_risk_contrib_pct": round(tech_risk_contrib, 2),
        },
    )

    readings = (r_scissors, r_cr, r_compass, r_master, r_rp)
    card = ScoreCard(
        card_id="barbell",
        title="Module 5: Barbell Rotation Scissors & Master Cockpit",
        score=cockpit_score,
        state=m_state,
        summary=headline,
        readings=readings,
    )
    alloc = {
        "recommended_regime": regime,
        "suggested_equity_cap_pct": eq_cap,
        "suggested_tech_weight_pct": w_tech,
        "suggested_dividend_weight_pct": w_div,
        "suggested_cash_bond_pct": w_cash,
        "headline": headline,
        "action_notes": tuple(notes),
    }
    return card, alloc


def _make_master_reading(
    *,
    indicator_id: str,
    name: str,
    module: str,
    raw_value: float,
    unit: str,
    signal: SignalState,
    interpretation: str,
    extra: dict[str, Any],
) -> IndicatorReading:
    # Point-in-time synthesis score: never fabricate fake 3Y percentiles, Z-scores, or 0.0 deltas (Audit D5)
    return IndicatorReading(
        indicator_id=indicator_id,
        name=name,
        module=module,
        raw_value=raw_value,
        unit=unit,
        percentile_3y=None,
        zscore_3y=None,
        delta_5d=None,
        delta_20d=None,
        signal=signal,
        interpretation=interpretation,
        extra=extra,
    )
