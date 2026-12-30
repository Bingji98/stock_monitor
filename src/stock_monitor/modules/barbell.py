"""Module 5: Barbell Master Controller — Tech-vs-Dividend Scissors & 3D Cockpit (M5.31 - M5.35)."""

from __future__ import annotations

from typing import Any

import pandas as pd

from stock_monitor.config import AppConfig
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.domain.chart_spec import get_indicator_axis_spec
from stock_monitor.domain.enums import MarketRegime, SignalState
from stock_monitor.domain.signal_labels import resolve_signal_label
from stock_monitor.domain.signals import IndicatorReading, ScoreCard
from stock_monitor.factors.scoring import (
    build_indicator_reading,
    compute_series_stats,
    reconstruct_module_score_series,
)
from stock_monitor.operators.derivatives import (
    compute_annualized_basis_pct,
    compute_roll_adjusted_futures_close,
)
from stock_monitor.operators.microstructure import compute_realized_vol_ann
from stock_monitor.operators.normalization import latest_percentile_causal, safe_denom


def _compute_far_basis(df: pd.DataFrame) -> pd.Series:
    if df.empty or "far_price" not in df.columns or "far_dte" not in df.columns:
        return pd.Series(dtype=float)
    fallback = df["expected_div_pts"] if "expected_div_pts" in df.columns else pd.Series(0.0, index=df.index)
    far_div = df["far_expected_div_pts"].fillna(fallback) if "far_expected_div_pts" in df.columns else fallback
    return compute_annualized_basis_pct(df["far_price"], df["spot_price"], df["far_dte"], far_div)


def evaluate_futures_style_compass(
    *,
    im_df: pd.DataFrame,
    ih_df: pd.DataFrame,
    tl_df: pd.DataFrame,
    t10_df: pd.DataFrame | None = None,
    im_ih_far_basis: pd.Series | None = None,
    mkt_far_basis: pd.Series | None = None,
) -> dict[str, Any]:
    """Dual-layer first-principles M5.33 compass: 3 orthogonal style votes + 1Y far-basis stress gate."""
    # F1: IM/IH spot price ratio (eliminates monthly front-contract roll gaps; falls back to front_price)
    if not im_df.empty and not ih_df.empty:
        use_spot = (
            "spot_price" in im_df.columns
            and "spot_price" in ih_df.columns
            and (im_df["spot_price"] > 0.0).any()
            and (ih_df["spot_price"] > 0.0).any()
        )
        col = "spot_price" if use_spot else "front_price"
        im_ih_ratio = (
            im_df[col].where(im_df[col] > 0.0)
            / safe_denom(ih_df[col].where(ih_df[col] > 0.0).reindex(im_df.index))
        ).dropna()
    else:
        im_ih_ratio = pd.Series(dtype=float)

    f1_valid = len(im_ih_ratio) >= 20
    im_ih_above_ma20 = f1_valid and float(im_ih_ratio.iloc[-1]) > float(im_ih_ratio.iloc[-20:].mean())

    # F2 & Layer 2: Far-quarter relative basis momentum (IM_far - IH_far) & market-wide far basis health
    if im_ih_far_basis is not None and not im_ih_far_basis.dropna().empty and mkt_far_basis is not None and not mkt_far_basis.dropna().empty:
        rel_far_s = im_ih_far_basis.dropna().sort_index()
        mkt_far_s = mkt_far_basis.dropna().sort_index()
    else:
        im_fb = _compute_far_basis(im_df)
        ih_fb = _compute_far_basis(ih_df)
        if not im_fb.dropna().empty and not ih_fb.dropna().empty:
            ih_al = ih_fb.reindex(im_fb.index)
            rel_far_s = (im_fb - ih_al).dropna()
            mkt_far_s = (0.5 * (im_fb + ih_al)).dropna()
        else:
            rel_far_s = pd.Series(dtype=float)
            mkt_far_s = pd.Series(dtype=float)

    rel_5d_s = rel_far_s.rolling(5, min_periods=1).mean() if not rel_far_s.empty else pd.Series(dtype=float)
    rel_20d_s = rel_far_s.rolling(20, min_periods=20).mean() if not rel_far_s.empty else pd.Series(dtype=float)
    mkt_5d_s = mkt_far_s.rolling(5, min_periods=1).mean() if not mkt_far_s.empty else pd.Series(dtype=float)
    mkt_20d_s = mkt_far_s.rolling(20, min_periods=20).mean() if not mkt_far_s.empty else pd.Series(dtype=float)

    cur_rel_5d = float(rel_5d_s.iloc[-1]) if not rel_5d_s.dropna().empty else None
    cur_rel_20d = float(rel_20d_s.dropna().iloc[-1]) if not rel_20d_s.dropna().empty else None
    cur_mkt_5d = float(mkt_5d_s.iloc[-1]) if not mkt_5d_s.dropna().empty else None
    cur_mkt_20d = float(mkt_20d_s.dropna().iloc[-1]) if not mkt_20d_s.dropna().empty else None
    mkt_pct_1y = latest_percentile_causal(mkt_5d_s, window=250, min_periods=60) if not mkt_5d_s.empty else None

    hedge_stress_gate = bool(
        mkt_pct_1y is not None
        and (
            mkt_pct_1y <= 20.0
            or (mkt_pct_1y <= 25.0 and cur_mkt_5d is not None and cur_mkt_20d is not None and cur_mkt_5d < cur_mkt_20d)
        )
    )
    f2_valid = len(rel_far_s) >= 20 and cur_rel_5d is not None and cur_rel_20d is not None
    f2_growth = bool(f2_valid and cur_rel_5d > cur_rel_20d and not hedge_stress_gate)
    f2_def = bool(f2_valid and not f2_growth)

    # F3: Long-bond duration trend (30Y TL with seamless fallback to 10Y T before TL listing)
    tl_adj_s = compute_roll_adjusted_futures_close(tl_df, max_abs_roll_jump=0.022) if not tl_df.empty else pd.Series(dtype=float)
    bond_s = tl_adj_s.dropna()
    bond_proxy = "TL"
    if len(bond_s) < 60 and t10_df is not None and not t10_df.empty:
        t10_adj = compute_roll_adjusted_futures_close(t10_df, max_abs_roll_jump=0.022).dropna()
        if len(t10_adj) > len(bond_s):
            bond_s = t10_adj
            bond_proxy = "T"
    bond_valid = len(bond_s) >= 20
    tl_bond_bull = False
    tl_bond_weak = False
    if bond_valid:
        b_cur = float(bond_s.iloc[-1])
        b_ma20 = float(bond_s.iloc[-20:].mean())
        b_ma60 = float(bond_s.iloc[-60:].mean()) if len(bond_s) >= 60 else b_ma20
        tl_bond_bull = b_cur > b_ma20 and b_cur > b_ma60
        tl_bond_weak = b_cur < b_ma20

    growth_votes = int(im_ih_above_ma20) + int(f2_growth) + int(tl_bond_weak)
    def_votes = int(f1_valid and not im_ih_above_ma20) + int(f2_def) + int(tl_bond_bull)

    if not f1_valid and not f2_valid:
        compass_vote = "Balanced"
        sig = SignalState.WARMUP
    elif hedge_stress_gate:
        if (f1_valid and not im_ih_above_ma20) or def_votes >= 2:
            compass_vote = "Defensive / Systemic Hedge Stress"
            sig = SignalState.WARNING
        else:
            compass_vote = "Balanced"
            sig = SignalState.NEUTRAL_HOLD
    elif mkt_pct_1y is not None and growth_votes >= 2 and def_votes <= 1 and im_ih_above_ma20:
        compass_vote = "Growth / Small-Cap Tech"
        sig = SignalState.BULLISH_ENTRY
    elif def_votes >= 2:
        compass_vote = "Defensive / Large-Cap Dividend"
        sig = SignalState.NEUTRAL_HOLD
    else:
        compass_vote = "Balanced"
        sig = SignalState.NEUTRAL_HOLD

    return {
        "compass_vote": compass_vote,
        "signal": sig,
        "im_ih_ratio": im_ih_ratio,
        "rel_basis_5d_s": rel_5d_s,
        "mkt_basis_5d_s": mkt_5d_s,
        "tl_adj_s": tl_adj_s,
        "bond_proxy_symbol": bond_proxy,
        "f1_valid": f1_valid,
        "f2_valid": f2_valid,
        "bond_valid": bond_valid,
        "hedge_stress_gate": hedge_stress_gate,
        "mkt_basis_pct_1y": round(float(mkt_pct_1y), 1) if mkt_pct_1y is not None else None,
        "mkt_basis_5d_pct": round(cur_mkt_5d, 2) if cur_mkt_5d is not None else None,
        "rel_basis_5d_pp": round(cur_rel_5d, 2) if cur_rel_5d is not None else None,
        "rel_basis_20d_pp": round(cur_rel_20d, 2) if cur_rel_20d is not None else None,
        "growth_votes": growth_votes,
        "def_votes": def_votes,
        "im_ih_above_ma20": im_ih_above_ma20,
        "f2_growth": f2_growth,
        "tl_bond_bull": tl_bond_bull,
        "tl_bond_weak": tl_bond_weak,
    }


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
    """Synthesize Tech-vs-Dividend scissors, volatility parity & Master regime state (M5.31 - M5.35)."""
    win_pct = cfg.windows.get("percentile_lookback", 750)
    min_p = cfg.windows.get("min_percentile_periods", 60)
    th = cfg.thresholds["barbell"]

    tech_close: pd.Series = tech_meta.get("tech_composite_close", pd.Series(dtype=float))
    ashare_tech_close: pd.Series = tech_meta.get("ashare_tech_close", pd.Series(dtype=float))
    div_close: pd.Series = div_meta.get("div_close", pd.Series(dtype=float))

    # M5.31: Broad Tech & Pure A-Share Tech minus Dividend 20D & 60D Return Scissors
    if not tech_close.empty and not div_close.empty:
        aligned_div = div_close.reindex(tech_close.index).ffill()
        ret20_diff = 100.0 * (tech_close.pct_change(20) - aligned_div.pct_change(20))
        ret60_diff = 100.0 * (tech_close.pct_change(60) - aligned_div.pct_change(60))
        ashare_ret20_diff = (
            100.0 * (ashare_tech_close.pct_change(20) - div_close.reindex(ashare_tech_close.index).ffill().pct_change(20))
            if not ashare_tech_close.empty
            else ret20_diff
        )
        cur_60_diff = float(ret60_diff.dropna().iloc[-1]) if not ret60_diff.dropna().empty else 0.0
    else:
        ret20_diff = pd.Series(dtype=float)
        ret60_diff = pd.Series(dtype=float)
        ashare_ret20_diff = pd.Series(dtype=float)
        cur_60_diff = 0.0

    _, sc_pct_raw, _ = compute_series_stats(ret20_diff, pct_window=win_pct, min_periods=min_p)
    sc_pct = 50.0 if sc_pct_raw is None else float(sc_pct_raw)
    if sc_pct >= th["scissors_extreme_percentile"]:
        sc_sig = SignalState.WARNING
        sc_txt = f"Broad Tech outpaced Dividend to {sc_pct:.0f}th pct extreme; elevated mean-reversion rotation odds toward Dividend."
    elif sc_pct <= (100.0 - th["scissors_extreme_percentile"]):
        sc_sig = SignalState.BULLISH_ENTRY
        sc_txt = f"Broad Tech deeply lagged Dividend ({sc_pct:.0f}th pct); contrarian rebalance window toward Tech."
    else:
        sc_sig = SignalState.NEUTRAL_HOLD
        sc_txt = f"20D Broad Tech-Dividend total-return scissors at {sc_pct:.0f}th pct (60D spread {cur_60_diff:+.1f}%)."
    r_scissors = build_indicator_reading(
        indicator_id="M5.31",
        name="Broad Tech / A-Share Tech minus Dividend Return Scissors",
        module="barbell",
        series=ret20_diff,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=sc_sig,
        interpretation=sc_txt,
        extra={"scissors_60d_pct": round(cur_60_diff, 2)},
        sub_series=[
            {"key": "scissors_20d", "label_zh": "泛科技20D剪刀差", "label_en": "Broad 20D Scissors", "unit": "%", "color": "#f59e0b", "series": ret20_diff},
            {"key": "scissors_60d", "label_zh": "泛科技60D剪刀差", "label_en": "Broad 60D Scissors", "unit": "%", "color": "#38bdf8", "series": ret60_diff},
            {"key": "ashare_scissors_20d", "label_zh": "A股科技20D剪刀差", "label_en": "A-Tech 20D Scissors", "unit": "%", "color": "#10b981", "series": ashare_ret20_diff},
        ],
        cfg=cfg,
    )

    # M5.32: TMT / Dividend & Broad-Tech / Dividend Turnover Crowding Ratio
    tmt_s: pd.Series = tech_meta.get("tmt_share_series", pd.Series(dtype=float))
    broad_t_s: pd.Series = tech_meta.get("broad_tech_share_series", pd.Series(dtype=float))
    div_s: pd.Series = div_meta.get("div_share_series", pd.Series(dtype=float))
    if not tmt_s.empty and not div_s.empty:
        crowd_ratio = tmt_s / safe_denom(div_s.reindex(tmt_s.index).ffill())
        broad_crowd_ratio = (
            broad_t_s / safe_denom(div_s.reindex(broad_t_s.index).ffill())
            if not broad_t_s.empty
            else crowd_ratio
        )
    else:
        crowd_ratio = pd.Series(dtype=float)
        broad_crowd_ratio = pd.Series(dtype=float)
    cur_cr = float(crowd_ratio.dropna().iloc[-1]) if not crowd_ratio.dropna().empty else 5.5
    cur_bcr = float(broad_crowd_ratio.dropna().iloc[-1]) if not broad_crowd_ratio.dropna().empty else cur_cr
    cr_sig = (
        SignalState.BULLISH_ENTRY
        if cur_cr <= 2.8
        else SignalState.WARNING
        if cur_cr >= 10.5
        else SignalState.NEUTRAL_HOLD
    )
    r_cr = build_indicator_reading(
        indicator_id="M5.32",
        name="TMT & Broad-Tech / Dividend Turnover Crowding Ratio",
        module="barbell",
        series=crowd_ratio,
        unit="x",
        pct_window=win_pct,
        min_periods=min_p,
        signal=cr_sig,
        interpretation=f"TMT trades {cur_cr:.2f}x (Broad Tech {cur_bcr:.2f}x) the turnover of CSI Dividend.",
        extra={"broad_tech_div_ratio": round(cur_bcr, 2)},
        sub_series=[
            {"key": "tmt_div", "label_zh": "TMT/红利成交比", "label_en": "TMT/Div Ratio", "unit": "x", "color": "#38bdf8", "series": crowd_ratio},
            {"key": "broad_tech_div", "label_zh": "泛科技/红利成交比", "label_en": "BroadTech/Div Ratio", "unit": "x", "color": "#a78bfa", "series": broad_crowd_ratio},
        ],
        cfg=cfg,
    )

    # M5.33: Dual-Layer Derivatives Style & Duration Compass (IM/IH Spot + Far Basis Momentum + Stress Gate + 30Y TL)
    im_df = provider.get_futures("IM")
    ih_df = provider.get_futures("IH")
    tl_fut_df = provider.get_futures("TL")
    t10_fut_df = provider.get_futures("T")
    c_res = evaluate_futures_style_compass(
        im_df=im_df,
        ih_df=ih_df,
        tl_df=tl_fut_df,
        t10_df=t10_fut_df,
        im_ih_far_basis=smart_meta.get("im_ih_far_basis_series"),
        mkt_far_basis=smart_meta.get("mkt_far_basis_series"),
    )
    compass_vote = str(c_res["compass_vote"])
    rel5_v = c_res["rel_basis_5d_pp"]
    rel20_v = c_res["rel_basis_20d_pp"]
    mkt5_v = c_res["mkt_basis_5d_pct"]
    mkt_pct1y = c_res["mkt_basis_pct_1y"]
    im_ih_tr_sig = (
        SignalState.WARMUP
        if not c_res["f1_valid"]
        else (SignalState.BULLISH_ENTRY if c_res["im_ih_above_ma20"] else SignalState.NEUTRAL_HOLD)
    )
    tl_tr_sig = (
        SignalState.WARMUP
        if not c_res["bond_valid"]
        else (
            SignalState.WARNING
            if c_res["tl_bond_bull"]
            else (SignalState.BULLISH_ENTRY if c_res["tl_bond_weak"] else SignalState.NEUTRAL_HOLD)
        )
    )
    rel_tr_sig = (
        SignalState.WARMUP
        if not c_res["f2_valid"]
        else (
            SignalState.BULLISH_ENTRY
            if c_res["f2_growth"]
            else (SignalState.WARNING if c_res["hedge_stress_gate"] else SignalState.NEUTRAL_HOLD)
        )
    )
    mkt_tr_sig = (
        SignalState.WARMUP
        if mkt_pct1y is None
        else (
            SignalState.WARNING
            if c_res["hedge_stress_gate"]
            else (SignalState.BULLISH_ENTRY if mkt_pct1y >= 70.0 else SignalState.NEUTRAL_HOLD)
        )
    )
    bond_lbl_zh = "10Y国债T" if c_res["bond_proxy_symbol"] == "T" else "30Y国债TL"
    bond_lbl_en = "10Y T" if c_res["bond_proxy_symbol"] == "T" else "30Y TL"
    rel_txt = f"{rel5_v:+.2f}pp vs 20D {rel20_v:+.2f}pp" if (rel5_v is not None and rel20_v is not None) else "warmup"
    mkt_txt = f"{mkt5_v:+.2f}% ({mkt_pct1y:.0f}th 1Y pct)" if (mkt5_v is not None and mkt_pct1y is not None) else "warmup"
    r_compass = build_indicator_reading(
        indicator_id="M5.33",
        name="Futures Style Compass (IM/IH Spot + Far Basis + Stress Gate + 30Y TL)",
        module="barbell",
        series=c_res["im_ih_ratio"],
        unit="x",
        pct_window=win_pct,
        min_periods=min_p,
        signal=c_res["signal"],
        interpretation=(
            f"Derivatives vote: {compass_vote} "
            f"(IM-IH far basis 5D {rel_txt}; Mkt far basis {mkt_txt}; "
            f"StressGate={c_res['hedge_stress_gate']}; BondBull({c_res['bond_proxy_symbol']})={c_res['tl_bond_bull']})."
        ),
        extra={
            "compass_vote": compass_vote,
            "hedge_stress_gate": c_res["hedge_stress_gate"],
            "mkt_basis_pct_1y": mkt_pct1y,
            "mkt_basis_5d_pct": mkt5_v,
            "rel_basis_5d_pp": rel5_v,
            "rel_basis_20d_pp": rel20_v,
            "growth_votes": c_res["growth_votes"],
            "def_votes": c_res["def_votes"],
            "im_ih_above_ma20": c_res["im_ih_above_ma20"],
            "tl_bond_bull": c_res["tl_bond_bull"],
            "tl_bond_weak": c_res["tl_bond_weak"],
            "bond_proxy_symbol": c_res["bond_proxy_symbol"],
            "ih_im_basis_spread": float(smart_meta.get("ih_im_basis_spread", 0.0)),
        },
        sub_series=[
            {"key": "im_ih", "label_zh": "IM/IH比价", "label_en": "IM/IH Ratio", "unit": "x", "color": "#38bdf8", "series": c_res["im_ih_ratio"], "signal": im_ih_tr_sig},
            {"key": "im_ih_far_basis", "label_zh": "IM-IH远季基差差(5D)", "label_en": "IM-IH Far Basis (5D)", "unit": "pp", "color": "#f59e0b", "series": c_res["rel_basis_5d_s"], "axis_mode": "zero_centered", "min_span": 4.0, "signal": rel_tr_sig},
            {"key": "mkt_far_basis", "label_zh": "全市场远季基差(5D)", "label_en": "Market Far Basis (5D)", "unit": "%", "color": "#a78bfa", "series": c_res["mkt_basis_5d_s"], "axis_mode": "zero_centered", "min_span": 5.0, "signal": mkt_tr_sig},
            {"key": "tl30", "label_zh": bond_lbl_zh, "label_en": bond_lbl_en, "unit": "RMB", "color": "#10b981", "series": c_res["tl_adj_s"], "min_span": 2.5, "signal": tl_tr_sig},
        ],
        cfg=cfg,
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
    tmt_ice = bool(tech_meta.get("tmt_ice", False))
    div_exit = bool(div_meta.get("div_exit_triggered", False))

    div_entries = [c for c in div_card.checklist if c.direction == "entry"]
    div_exits = [c for c in div_card.checklist if c.direction == "exit"]
    trig_entry_cnt = sum(1 for c in div_entries if c.triggered)
    trig_exit_cnt = sum(1 for c in div_exits if c.triggered)
    trig_ids = [c.rule_id for c in div_card.checklist if c.triggered]

    if is_double_kill or sys_env <= th["systemic_cash_floor_score"]:
        regime = MarketRegime.SYSTEMIC_CASH_DEFENSE
        headline = (
            f"Systemic Stress Triggered: Stock-Bond Double-Kill={is_double_kill}, "
            f"Macro/Smart-Money Env Score={sys_env:.1f}"
        )
        m_state = SignalState.BEARISH_EXIT
    elif tmt_overcrowded and div_exit:
        regime = MarketRegime.DUAL_OVERHEAT_DEFENSE
        headline = (
            "Dual-Leg Alert Triggered: Both TMT Crowding Red Alert and Dividend Exit Checklist Active"
        )
        m_state = SignalState.WARNING
    elif (tmt_overcrowded and not div_exit) or (d_sc >= th["defense_tilt_score"] and (d_sc - t_sc >= 10.0) and not div_exit):
        regime = MarketRegime.DIVIDEND_DEFENSE
        headline = (
            f"Dividend Relative Strength State: Dividend Score {d_sc:.1f} vs Tech {t_sc:.1f} "
            f"(TMT Crowded={tmt_overcrowded})"
        )
        m_state = SignalState.WARNING if tmt_overcrowded else SignalState.BULLISH_ENTRY
    elif (div_exit and not tmt_overcrowded) or (t_sc >= th["offense_tilt_score"] and (t_sc - d_sc >= 10.0) and not tmt_overcrowded):
        regime = MarketRegime.TECH_OFFENSE
        headline = (
            f"Hard Tech Relative Strength State: Tech Score {t_sc:.1f} vs Dividend {d_sc:.1f} "
            f"(Div Exit Triggered={div_exit})"
        )
        m_state = SignalState.BULLISH_ENTRY
    else:
        regime = MarketRegime.BALANCED_BARBELL
        headline = (
            f"Neutral Equilibrium State: Tech {t_sc:.1f} vs Dividend {d_sc:.1f} "
            f"(Macro/Smart Env {sys_env:.1f}; No Extreme Exit Alerts)"
        )
        m_state = SignalState.NEUTRAL_HOLD

    cockpit_score = round(0.35 * sys_env + 0.35 * t_sc + 0.30 * d_sc, 2)
    trigger_summary: dict[str, Any] = {
        "master_signal": m_state.value,
        "master_score": cockpit_score,
        "systemic_env_score": round(sys_env, 2),
        "is_double_kill": is_double_kill,
        "tmt_overcrowded": tmt_overcrowded,
        "tmt_ice_cold": tmt_ice,
        "div_exit_triggered": div_exit,
        "div_entry_triggered_count": trig_entry_cnt,
        "div_entry_total_count": len(div_entries),
        "div_exit_triggered_count": trig_exit_cnt,
        "div_exit_total_count": len(div_exits),
        "div_triggered_rule_ids": trig_ids,
    }

    broad_hist = reconstruct_module_score_series(broad_card, pct_window=win_pct)
    smart_hist = reconstruct_module_score_series(smart_card, pct_window=win_pct)
    tech_hist = reconstruct_module_score_series(tech_card, pct_window=win_pct)
    div_hist = reconstruct_module_score_series(div_card, pct_window=win_pct)

    master_extra = {
        "regime": regime.value,
        "systemic_env_score": round(sys_env, 2),
        "triggers": {
            "is_double_kill": is_double_kill,
            "tmt_overcrowded": tmt_overcrowded,
            "div_exit_triggered": div_exit,
            "missing_modules": missing_mods,
        },
    }
    if not broad_hist.empty and not smart_hist.empty and not tech_hist.empty and not div_hist.empty:
        score_panel = pd.DataFrame(
            {"broad": broad_hist, "smart": smart_hist, "tech": tech_hist, "div": div_hist}
        ).sort_index().ffill().dropna()
        if len(score_panel) >= 5:
            sys_s = 0.55 * score_panel["broad"] + 0.45 * score_panel["smart"]
            master_s = (0.35 * sys_s + 0.35 * score_panel["tech"] + 0.30 * score_panel["div"]).round(2)
            master_s.iloc[-1] = cockpit_score
            r_master = build_indicator_reading(
                indicator_id="M5.34",
                name="Master 3D Composite Score & Regime State",
                module="barbell",
                series=master_s,
                unit="score",
                pct_window=win_pct,
                min_periods=min_p,
                signal=m_state,
                interpretation=headline,
                extra=master_extra,
                allow_static_signal=True,
                sub_series=[
                    {"key": "master", "label_zh": "总控综合分", "label_en": "Master Score", "unit": "score", "color": "#38bdf8", "series": master_s},
                    {"key": "broad", "label_zh": "大盘分", "label_en": "Broad", "unit": "score", "color": "#94a3b8", "series": score_panel["broad"]},
                    {"key": "smart", "label_zh": "聪明钱分", "label_en": "Smart Money", "unit": "score", "color": "#a78bfa", "series": score_panel["smart"]},
                    {"key": "tech", "label_zh": "硬科技分", "label_en": "Hard Tech", "unit": "score", "color": "#f59e0b", "series": score_panel["tech"]},
                    {"key": "div", "label_zh": "红利分", "label_en": "Dividend", "unit": "score", "color": "#10b981", "series": score_panel["div"]},
                ],
                cfg=cfg,
            )
        else:
            r_master = _make_master_reading(
                indicator_id="M5.34",
                name="Master 3D Composite Score & Regime State",
                module="barbell",
                raw_value=cockpit_score,
                unit="score",
                signal=m_state,
                interpretation=headline,
                extra=master_extra,
                cfg=cfg,
            )
    else:
        r_master = _make_master_reading(
            indicator_id="M5.34",
            name="Master 3D Composite Score & Regime State",
            module="barbell",
            raw_value=cockpit_score,
            unit="score",
            signal=m_state,
            interpretation=headline,
            extra=master_extra,
            cfg=cfg,
        )

    # M5.35: Tech vs Dividend 20D Volatility Comparison & 1:1 Equal-Capital Euler Variance Share (Primary Curve)
    rvol_w = int(cfg.windows.get("realized_vol_window", 20))
    rho_20 = 0.0
    if not tech_close.empty and not div_close.empty:
        t_rets = tech_close.pct_change()
        d_rets = div_close.reindex(tech_close.index).ffill().pct_change()
        vol_t_s = compute_realized_vol_ann(t_rets, rvol_w)
        vol_d_s = compute_realized_vol_ann(d_rets, rvol_w)
        rp_tech_s = 100.0 * vol_d_s / safe_denom(vol_t_s + vol_d_s)
        corr_20_s = t_rets.rolling(rvol_w, min_periods=10).corr(d_rets).clip(-0.99, 0.99).fillna(0.0)
        cov_td_s = corr_20_s * vol_t_s * vol_d_s
        mrc_t_s = (vol_t_s ** 2) + cov_td_s
        mrc_d_s = (vol_d_s ** 2) + cov_td_s
        # Display winsorization guard; |rho| <= 0.99 already bounds denominator away from zero.
        tech_var_share_s = (100.0 * mrc_t_s / safe_denom(mrc_t_s + mrc_d_s)).clip(-50.0, 150.0)
        cur_vt = float(vol_t_s.dropna().iloc[-1]) if not vol_t_s.dropna().empty else 30.0
        cur_vd = float(vol_d_s.dropna().iloc[-1]) if not vol_d_s.dropna().empty else 13.0
        aligned_rets = pd.DataFrame({"t": t_rets, "d": d_rets}).dropna().iloc[-rvol_w:]
        if len(aligned_rets) >= 10:
            corr_val = float(aligned_rets["t"].corr(aligned_rets["d"]))
            if not pd.isna(corr_val):
                rho_20 = float(min(0.99, max(-0.99, corr_val)))
    else:
        vol_t_s = pd.Series(dtype=float)
        vol_d_s = pd.Series(dtype=float)
        rp_tech_s = pd.Series(dtype=float)
        tech_var_share_s = pd.Series(dtype=float)
        cur_vt = 30.0
        cur_vd = 13.0

    rp_tech_pct = 100.0 * cur_vd / max(1e-6, cur_vt + cur_vd)
    rp_div_pct = 100.0 - rp_tech_pct
    cov_td = rho_20 * cur_vt * cur_vd
    mrc_t = (cur_vt ** 2) + cov_td
    mrc_d = (cur_vd ** 2) + cov_td
    port_var = max(1e-9, mrc_t + mrc_d)
    tech_risk_contrib = float(min(150.0, max(-50.0, 100.0 * mrc_t / port_var)))
    tech_rc_rounded = round(tech_risk_contrib, 2)
    div_rc_rounded = round(100.0 - tech_rc_rounded, 2)
    offset_note = f"; Dividend hedge offset {div_rc_rounded:+.2f}%" if tech_rc_rounded > 100.0 else ""
    r_rp = build_indicator_reading(
        indicator_id="M5.35",
        name="Tech vs Dividend Volatility & 1:1 Variance Share",
        module="barbell",
        series=tech_var_share_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=SignalState.WARNING if tech_risk_contrib >= 82.0 else SignalState.NEUTRAL_HOLD,
        interpretation=(
            f"Tech 20D vol {cur_vt:.1f}% vs Dividend {cur_vd:.1f}% (corr {rho_20:+.2f}); "
            f"1:1 equal-capital Tech variance share={tech_risk_contrib:.1f}%{offset_note} "
            f"(inverse-vol ratio {rp_tech_pct:.1f}:{rp_div_pct:.1f})."
        ),
        extra={
            "tech_vol_20d_pct": round(cur_vt, 2),
            "dividend_vol_20d_pct": round(cur_vd, 2),
            "equity_corr_20d": round(rho_20, 3),
            "risk_parity_tech_pct": round(rp_tech_pct, 2),
            "risk_parity_dividend_pct": round(rp_div_pct, 2),
            "active_tech_risk_contrib_pct": tech_rc_rounded,
            "active_dividend_risk_contrib_pct": div_rc_rounded,
        },
        allow_static_signal=True,
        sub_series=[
            {"key": "euler_tech", "label_zh": "1:1科技方差占比", "label_en": "1:1 Tech Var %", "unit": "%", "color": "#38bdf8", "series": tech_var_share_s},
            {"key": "rp_tech", "label_zh": "等波科技占比", "label_en": "Inv-Vol Tech %", "unit": "%", "color": "#a78bfa", "series": rp_tech_s},
            {"key": "vol_tech", "label_zh": "科技20D波动率", "label_en": "Tech Vol %", "unit": "%", "color": "#f59e0b", "series": vol_t_s},
            {"key": "vol_div", "label_zh": "红利20D波动率", "label_en": "Div Vol %", "unit": "%", "color": "#10b981", "series": vol_d_s},
        ],
        cfg=cfg,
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
        "headline": headline,
        "trigger_summary": trigger_summary,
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
    cfg: AppConfig | None = None,
) -> IndicatorReading:
    # Point-in-time synthesis score: never fabricate fake 3Y percentiles, Z-scores, or 0.0 deltas (Audit D5)
    ex_out = dict(extra)
    ex_out["axis_spec"] = get_indicator_axis_spec(indicator_id, unit, cfg=cfg).to_dict(lang="en")
    ex_out["signal_short"], ex_out["signal_text"] = resolve_signal_label(indicator_id, signal.value, lang="en")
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
        extra=ex_out,
    )
