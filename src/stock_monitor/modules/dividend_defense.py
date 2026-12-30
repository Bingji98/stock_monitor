"""Module 4: Dividend Defense Radar & Explicit Entry/Exit Checklist Engine (M4.24 - M4.31)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from stock_monitor.config import AppConfig
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.signals import ChecklistRuleResult, ScoreCard
from stock_monitor.factors.scoring import (
    aggregate_weighted_scores,
    build_indicator_reading,
    compute_series_stats,
)
from stock_monitor.operators.derivatives import (
    compute_roll_adjusted_futures_close,
    compute_roll_safe_futures_returns,
)
from stock_monitor.operators.microstructure import compute_realized_vol_ann
from stock_monitor.operators.normalization import (
    rolling_percentile_causal,
    safe_denom,
    score_crowding_regime_0_100,
    to_polarity_score_0_100,
)
from stock_monitor.operators.trend import compute_drawdown_pct, compute_rsi, compute_sma


def evaluate_dividend_defense_module(
    provider: MarketDataProvider,
    cfg: AppConfig,
    *,
    tmt_overcrowded: bool = False,
    tl_bond_uptrend: bool = False,
    curve_regime: str = "Neutral",
) -> tuple[ScoreCard, dict[str, Any]]:
    """Evaluate all 8 Dividend Defense indicator groups (M4.24 - M4.31) + Entry/Exit Checklist."""
    win_pct = cfg.windows.get("percentile_lookback", 750)
    min_p = cfg.windows.get("min_percentile_periods", 60)
    th = cfg.thresholds["dividend"]

    div_sym = cfg.benchmarks.get("dividend", "000922.CSI")
    div_bars = provider.get_asset_bars(div_sym, price_mode="adj_bwd")
    all_a = provider.get_asset_bars(cfg.benchmarks.get("all_a", "000985.CSI"), price_mode="adj_bwd")
    cn10y = provider.get_macro_aligned("CN10Y", div_bars.index if not div_bars.empty else None)["value"]
    cn30y = provider.get_macro_aligned("CN30Y", div_bars.index if not div_bars.empty else None)["value"]

    # M4.24: CSI Dividend Yield minus CN10Y & CN30Y Dual Spreads + Absolute Yield Floor Gate
    dy_pct: float | None = None
    if not div_bars.empty and "div_yield_ttm" in div_bars.columns:
        dy_s = div_bars["div_yield_ttm"].astype(float)
        spread_10y = dy_s - cn10y.reindex(div_bars.index).ffill()
        spread_30y = dy_s - cn30y.reindex(div_bars.index).ffill()
        cur_s30 = float(spread_30y.dropna().iloc[-1]) if not spread_30y.dropna().empty else 2.5
        cur_dy = float(dy_s.dropna().iloc[-1]) if not dy_s.dropna().empty else 5.0
        dy_pct_s = rolling_percentile_causal(dy_s, window=win_pct, min_periods=min_p)
        if not dy_pct_s.dropna().empty:
            dy_pct = float(dy_pct_s.dropna().iloc[-1])
    else:
        spread_10y = pd.Series(dtype=float)
        cur_s30 = 2.5
        cur_dy = 5.0

    dy_floor = float(th.get("div_yield_abs_entry_floor", 4.5))
    _, sp_pct, _ = compute_series_stats(spread_10y, pct_window=win_pct, min_periods=min_p)
    sp_eff = 50.0 if sp_pct is None else float(sp_pct)
    if sp_pct is not None and sp_pct >= th["spread_10y_entry_percentile"] and cur_dy >= dy_floor:
        sp_sig = SignalState.BULLISH_ENTRY
        sp_txt = f"ENTRY ANCHOR: Realized DY-CN10Y spread at {sp_pct:.0f}th pct & DY {cur_dy:.2f}% (>={dy_floor:.1f}%, vs CN30Y {cur_s30:+.2f}%); attractive carry."
    elif sp_pct is not None and sp_pct >= th["spread_10y_entry_percentile"] and cur_dy < dy_floor:
        sp_sig = SignalState.NEUTRAL_HOLD
        sp_txt = f"Spread wide ({sp_pct:.0f}th pct) on low bond yields, but realized DY {cur_dy:.2f}% (<{dy_floor:.1f}% floor) is compressed; hold without chasing."
    elif sp_pct is not None and sp_pct <= th["spread_10y_exit_percentile"]:
        sp_sig = SignalState.BEARISH_EXIT
        sp_txt = f"EXIT WARNING: Realized DY-CN10Y spread compressed to {sp_pct:.0f}th pct (DY {cur_dy:.2f}%); safety cushion thin."
    else:
        sp_sig = SignalState.NEUTRAL_HOLD
        sp_txt = f"Realized dividend yield {cur_dy:.2f}%, spread vs CN10Y at {sp_eff:.0f}th pct (vs CN30Y {cur_s30:+.2f}%)."
    r_spread = build_indicator_reading(
        indicator_id="M4.24",
        name="CSI Dividend Yield minus CN10Y & CN30Y Spreads",
        module="dividend_defense",
        series=spread_10y,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=sp_sig,
        interpretation=sp_txt,
        extra={
            "dividend_yield_ttm_pct": round(cur_dy, 2),
            "dividend_yield_pct_3y": round(dy_pct, 1) if dy_pct is not None else None,
            "spread_vs_cn30y_pct": round(cur_s30, 2),
        },
        sub_series=[
            {"key": "spread10", "label_zh": "红利-10Y利差", "label_en": "DY-CN10Y", "unit": "%", "color": "#38bdf8", "series": spread_10y},
            {"key": "spread30", "label_zh": "红利-30Y利差", "label_en": "DY-CN30Y", "unit": "%", "color": "#10b981", "series": spread_30y if not div_bars.empty and "div_yield_ttm" in div_bars.columns else pd.Series(dtype=float)},
            {"key": "dy", "label_zh": "红利股息率", "label_en": "Div Yield", "unit": "%", "color": "#f59e0b", "series": dy_s if not div_bars.empty and "div_yield_ttm" in div_bars.columns else pd.Series(dtype=float)},
        ],
        cfg=cfg,
    )

    # M4.25: Dividend Turnover Share % of All-A & Relative Turnover
    if not div_bars.empty and not all_a.empty:
        div_share_s = 100.0 * div_bars["amount"].astype(float) / safe_denom(all_a["amount"].reindex(div_bars.index).ffill())
    else:
        div_share_s = pd.Series(dtype=float)
    cur_d_share = float(div_share_s.dropna().iloc[-1]) if not div_share_s.dropna().empty else 4.8
    div_crowded = cur_d_share >= th["turnover_share_crowded_exit"]
    div_cold = cur_d_share <= th["turnover_share_cold_entry"]
    if div_crowded:
        ds_sig = SignalState.BEARISH_EXIT
        ds_txt = f"CROWDED EXIT: Dividend turnover share surged to {cur_d_share:.2f}% (>={th['turnover_share_crowded_exit']}%); speculative huddling peak!"
    elif div_cold:
        ds_sig = SignalState.BULLISH_ENTRY
        ds_txt = f"COLD ENTRY: Dividend turnover neglected at {cur_d_share:.2f}% (<={th['turnover_share_cold_entry']}%); contrarian accumulation window."
    else:
        ds_sig = SignalState.NEUTRAL_HOLD
        ds_txt = f"Dividend turnover share calm at {cur_d_share:.2f}% of All-A market volume."
    r_turn = build_indicator_reading(
        indicator_id="M4.25",
        name="Dividend Turnover Share % of All-A Market",
        module="dividend_defense",
        series=div_share_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=ds_sig,
        interpretation=ds_txt,
        cfg=cfg,
    )

    # M4.26: 20D Realized Volatility Spike & RSI(14) Overbought Divergence
    rvol_w = int(cfg.windows.get("realized_vol_window", 20))
    rsi_w = int(cfg.windows.get("rsi_window", 14))
    if not div_bars.empty:
        rvol_s = compute_realized_vol_ann(div_bars["close"].pct_change(), rvol_w)
        rsi_s = compute_rsi(div_bars["close"], rsi_w)
    else:
        rvol_s = pd.Series(dtype=float)
        rsi_s = pd.Series(dtype=float)
    _, rvol_pct_raw, _ = compute_series_stats(rvol_s, pct_window=win_pct, min_periods=min_p)
    rvol_pct = 50.0 if rvol_pct_raw is None else float(rvol_pct_raw)
    cur_rsi = float(rsi_s.dropna().iloc[-1]) if not rsi_s.dropna().empty else 50.0
    # Detect either overbought RSI >= threshold OR price near 20D high while RSI falls vs 10D peak (bearish RSI divergence)
    near_20d_high = not div_bars.empty and len(div_bars) >= 20 and float(div_bars["close"].iloc[-1]) >= 0.985 * float(div_bars["close"].iloc[-20:].max())
    rsi_10d_max = float(rsi_s.dropna().iloc[-10:].max()) if len(rsi_s.dropna()) >= 10 else cur_rsi
    rsi_top_div = bool(near_20d_high and rsi_10d_max >= 70.0 and cur_rsi <= rsi_10d_max - 5.0)
    vol_spike = rvol_pct >= th["realized_vol_spike_percentile"] or cur_rsi >= th["rsi_overbought"] or rsi_top_div
    v_sig = SignalState.WARNING if vol_spike else SignalState.NEUTRAL_HOLD
    v_txt = (
        f"Volatility/RSI warning: 20D vol {rvol_pct:.0f}th pct, RSI(14)={cur_rsi:.1f} (top_div={rsi_top_div}); lock-up loosening."
        if vol_spike
        else f"Low-volatility profile intact (20D vol {rvol_pct:.0f}th pct, RSI {cur_rsi:.1f})."
    )
    rvol_tr_sig = (
        SignalState.WARMUP
        if rvol_s.empty or pd.isna(rvol_s.iloc[-1])
        else (SignalState.WARNING if rvol_pct >= th["realized_vol_spike_percentile"] else SignalState.NEUTRAL_HOLD)
    )
    rsi_tr_sig = (
        SignalState.WARMUP
        if rsi_s.empty or pd.isna(rsi_s.iloc[-1])
        else (
            SignalState.WARNING
            if (cur_rsi >= th["rsi_overbought"] or rsi_top_div)
            else SignalState.BULLISH_ENTRY
            if cur_rsi <= 32.0
            else SignalState.NEUTRAL_HOLD
        )
    )
    r_vol = build_indicator_reading(
        indicator_id="M4.26",
        name="Dividend 20D Realized Volatility & RSI(14)",
        module="dividend_defense",
        series=rvol_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=v_sig,
        interpretation=v_txt,
        extra={"rsi_14": round(cur_rsi, 1), "rsi_bearish_divergence": rsi_top_div},
        sub_series=[
            {"key": "rvol", "label_zh": "红利20日波动率", "label_en": "Div 20D Vol", "unit": "%", "color": "#38bdf8", "series": rvol_s, "signal": rvol_tr_sig},
            {"key": "rsi", "label_zh": "红利RSI(14)", "label_en": "Div RSI(14)", "unit": "pts", "color": "#f59e0b", "series": rsi_s, "axis_mode": "bounded_pct", "min_span": 25.0, "hard_min": 0.0, "hard_max": 100.0, "signal": rsi_tr_sig},
        ],
        cfg=cfg,
    )

    # M4.27: Dividend Internal MA20 Shrinkage & Stable-vs-Cyclical Sub-Bucket Split
    ma20_s = div_bars["ma20_breadth_pct"] if not div_bars.empty and "ma20_breadth_pct" in div_bars.columns else pd.Series(dtype=float)
    ma60_d_s = div_bars["ma60_breadth_pct"] if not div_bars.empty and "ma60_breadth_pct" in div_bars.columns else pd.Series(dtype=float)
    cur_d_ma20 = float(ma20_s.dropna().iloc[-1]) if not ma20_s.dropna().empty else 55.0
    buckets = provider.get_sub_bucket_closes(div_sym)
    if {"stable", "cyclical"} <= set(buckets.columns) and len(buckets) >= 21:
        split_diff_s = 100.0 * (buckets["stable"].astype(float).pct_change(20) - buckets["cyclical"].astype(float).pct_change(20))
        split_diff = float(split_diff_s.dropna().iloc[-1]) if not split_diff_s.dropna().empty else 0.0
    else:
        split_diff_s = pd.Series(dtype=float)
        split_diff = 0.0
    shrinkage_warn = cur_d_ma20 < th["internal_ma20_shrinkage_floor"] and split_diff > 4.0
    sh_sig = SignalState.WARNING if shrinkage_warn else SignalState.NEUTRAL_HOLD
    sh_txt = (
        f"Huddling shrinkage alert: internal MA20 breadth {cur_d_ma20:.1f}%, Stable outperforming Cyclical by {split_diff:+.1f}%."
        if shrinkage_warn
        else f"Dividend internal MA20 breadth {cur_d_ma20:.1f}%, Stable-minus-Cyclical 20D spread {split_diff:+.1f}%."
    )
    r_shrink = build_indicator_reading(
        indicator_id="M4.27",
        name="Dividend Internal MA20 Shrinkage & Stable/Cyclical Split",
        module="dividend_defense",
        series=ma20_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=sh_sig,
        interpretation=sh_txt,
        extra={"stable_minus_cyclical_20d_pct": round(split_diff, 2)},
        sub_series=[
            {"key": "ma20", "label_zh": "红利MA20", "label_en": "Div MA20", "unit": "%", "color": "#38bdf8", "series": ma20_s},
            {"key": "ma60", "label_zh": "红利MA60", "label_en": "Div MA60", "unit": "%", "color": "#f59e0b", "series": ma60_d_s},
            {"key": "stable_cyclical_spread", "label_zh": "稳定-周期20D差", "label_en": "Stable-Cyclical 20D", "unit": "pp", "color": "#a78bfa", "series": split_diff_s, "axis_mode": "zero_centered", "min_span": 8.0},
        ],
        cfg=cfg,
    )

    # M4.28: Cyclical Dividend Commodity Trap Guard (JM Coking Coal, J Coke, SC Crude — Roll-Adjusted)
    broken_comms: list[str] = []
    comm_series: dict[str, pd.Series] = {}
    comm_sigs: dict[str, SignalState] = {}
    ma_short_w = int(cfg.windows.get("ma_short", 20))
    min_comm_len = max(21, ma_short_w)
    for c_sym in ("JM", "J", "SC"):
        cdf = provider.get_futures(c_sym)
        if not cdf.empty:
            px_adj = compute_roll_adjusted_futures_close(cdf)
            comm_series[c_sym] = px_adj
            clean_px = px_adj.dropna()
            if len(clean_px) >= min_comm_len:
                ma20_c = compute_sma(clean_px, ma_short_w)
                last_px = float(clean_px.iloc[-1])
                last_ma20 = float(ma20_c.iloc[-1])
                prev20_px = float(clean_px.iloc[-21])
                if np.isfinite(last_px) and np.isfinite(last_ma20) and np.isfinite(prev20_px) and prev20_px > 0.0:
                    ret20_c = float(last_px / prev20_px - 1.0)
                    if last_px < last_ma20 and ret20_c < -0.06:
                        broken_comms.append(f"{c_sym} ({ret20_c * 100:+.1f}%)")
                        comm_sigs[c_sym] = SignalState.BEARISH_EXIT if ret20_c <= -0.12 else SignalState.WARNING
                    elif last_px >= last_ma20 and ret20_c >= 0.0:
                        comm_sigs[c_sym] = SignalState.BULLISH_ENTRY
                    else:
                        comm_sigs[c_sym] = SignalState.NEUTRAL_HOLD
                else:
                    comm_sigs[c_sym] = SignalState.WARMUP
            else:
                comm_sigs[c_sym] = SignalState.WARMUP
    jm_s = comm_series.get("JM", pd.Series(dtype=float))
    trap_triggered = len(broken_comms) >= 2
    cm_sig = SignalState.BEARISH_EXIT if trap_triggered else SignalState.WARNING if len(broken_comms) == 1 else SignalState.NEUTRAL_HOLD
    if trap_triggered:
        cm_txt = f"VALUE-TRAP ALERT: Cyclical commodities breaking down ({', '.join(broken_comms)}); coal/oil payout cut risk!"
    elif len(broken_comms) == 1:
        cm_txt = f"COMMODITY WARNING: Single cyclical anchor breaking down ({', '.join(broken_comms)}); watch coal/oil payout risk."
    else:
        cm_txt = "Coal & crude futures stable above breakdown thresholds; cyclical dividend payouts supported."
    r_trap = build_indicator_reading(
        indicator_id="M4.28",
        name="Cyclical Dividend Commodity Trap Guard (JM / J / SC)",
        module="dividend_defense",
        series=jm_s,
        unit="RMB/t",
        pct_window=win_pct,
        min_periods=min_p,
        signal=cm_sig,
        interpretation=cm_txt,
        extra={"broken_commodities": broken_comms},
        sub_series=[
            {"key": "jm", "label_zh": "焦煤JM", "label_en": "Coking Coal JM", "unit": "RMB/t", "color": "#38bdf8", "series": jm_s, "signal": comm_sigs.get("JM")},
            {"key": "j", "label_zh": "焦炭J", "label_en": "Coke J", "unit": "RMB/t", "color": "#f59e0b", "series": comm_series.get("J", pd.Series(dtype=float)), "min_span": 150.0, "signal": comm_sigs.get("J")},
            {"key": "sc", "label_zh": "原油SC", "label_en": "Crude SC", "unit": "RMB/bbl", "color": "#10b981", "series": comm_series.get("SC", pd.Series(dtype=float)), "min_span": 40.0, "signal": comm_sigs.get("SC")},
        ],
        cfg=cfg,
    )

    # M4.29: Hang Seng AH-Premium Index (HSAHP) & A-vs-HK Dividend Selection
    hsahp_s = provider.get_macro_aligned("HSAHP", div_bars.index if not div_bars.empty else None)["value"]
    cur_ah = float(hsahp_s.dropna().iloc[-1]) if not hsahp_s.dropna().empty else 140.0
    if cur_ah >= th["ah_premium_favor_hk"]:
        ah_sig = SignalState.BULLISH_ENTRY
        ah_txt = f"HSAHP high at {cur_ah:.1f} (>={th['ah_premium_favor_hk']}): prefer HK Connect High-Dividend ETF over A-share peers."
    elif cur_ah <= th["ah_premium_favor_a"]:
        ah_sig = SignalState.WARNING
        ah_txt = f"HSAHP compressed at {cur_ah:.1f} (<={th['ah_premium_favor_a']}): onshore A-share CSI Dividend attractive."
    else:
        ah_sig = SignalState.NEUTRAL_HOLD
        ah_txt = f"HSAHP balanced at {cur_ah:.1f}; balanced A/H dividend valuation gap."
    r_ah = build_indicator_reading(
        indicator_id="M4.29",
        name="Hang Seng AH-Premium Index (HSAHP)",
        module="dividend_defense",
        series=hsahp_s,
        unit="idx",
        pct_window=win_pct,
        min_periods=min_p,
        signal=ah_sig,
        interpretation=ah_txt,
        cfg=cfg,
    )

    # M4.30: Seasonal Dividend Calendar Window & Actionable Entry/Exit Checklist
    last_dt = pd.Timestamp(div_bars.index[-1]) if not div_bars.empty else pd.Timestamp("2026-11-30")
    mo = int(last_dt.month)
    in_accum_season = mo in {11, 12, 1, 2, 3, 4}
    in_exdiv_season = mo in {5, 6, 7}
    season_label = (
        "Accumulation & Pre-Announcement Tailwind (Nov-Apr)"
        if in_accum_season
        else "Ex-Dividend Profit-Taking Window (May-Jul)"
        if in_exdiv_season
        else "Neutral Interim Window (Aug-Oct)"
    )
    season_s = pd.Series(
        [1.0 if int(d.month) in {11, 12, 1, 2, 3, 4} else (-1.0 if int(d.month) in {5, 6, 7} else 0.0) for d in pd.to_datetime(div_bars.index)],
        index=div_bars.index,
    ) if not div_bars.empty else pd.Series(dtype=float)

    div_raw_bars = provider.get_asset_bars(div_sym, price_mode="raw")
    realized_div_60d_s = pd.Series(dtype=float)
    if not div_bars.empty and not div_raw_bars.empty and len(div_bars) >= 61:
        tr_c = div_bars["close"].astype(float)
        px_c = div_raw_bars["close"].astype(float).reindex(tr_c.index).ffill()
        has_distinct_tr = bool((tr_c - px_c).abs().max() > 1e-6)
        if has_distinct_tr:
            realized_div_60d_s = (
                100.0 * ((tr_c / safe_denom(tr_c.shift(60))) / safe_denom(px_c / safe_denom(px_c.shift(60))) - 1.0)
            ).clip(lower=0.0)
    if realized_div_60d_s.empty and not div_bars.empty and "div_yield_ttm" in div_bars.columns:
        realized_div_60d_s = (div_bars["div_yield_ttm"].astype(float) * (60.0 / 252.0)).clip(lower=0.0)

    r_season = build_indicator_reading(
        indicator_id="M4.30",
        name="Dividend Seasonal Calendar Window",
        module="dividend_defense",
        series=season_s,
        unit="flag",
        pct_window=win_pct,
        min_periods=min_p,
        signal=SignalState.BULLISH_ENTRY if in_accum_season else SignalState.WARNING if in_exdiv_season else SignalState.NEUTRAL_HOLD,
        interpretation=f"Calendar month {mo}: {season_label}.",
        extra={"season_label": season_label},
        allow_static_signal=True,
        sub_series=[
            {"key": "season_flag", "label_zh": "分红日历窗口", "label_en": "Dividend Season", "unit": "flag", "color": "#38bdf8", "series": season_s},
            {"key": "realized_div_60d", "label_zh": "60日实现分红率", "label_en": "60D Realized Div %", "unit": "%", "color": "#10b981", "series": realized_div_60d_s, "min_span": 1.2, "hard_min": 0.0},
        ],
        cfg=cfg,
    )

    # M4.31: Dividend 250D Drawdown ("Golden Pit" Dip Gauge) & 60D Bond Beta to 30Y TL
    tl_df = provider.get_futures("TL")
    if not div_bars.empty:
        dd_s = compute_drawdown_pct(div_bars["close"], window=250)
        cur_dd = float(dd_s.dropna().iloc[-1]) if not dd_s.dropna().empty else 0.0
        if not tl_df.empty and len(div_bars) >= 65:
            d_ret_all = div_bars["close"].pct_change()
            b_ret_all = compute_roll_safe_futures_returns(tl_df, max_abs_roll_jump=0.022).reindex(div_bars.index).fillna(0.0)
            roll_var_b = b_ret_all.rolling(60, min_periods=30).var(ddof=1)
            bond_beta_s = (d_ret_all.rolling(60, min_periods=30).cov(b_ret_all) / safe_denom(roll_var_b)).clip(-3.0, 3.0)
            d_ret = d_ret_all.iloc[-60:]
            b_ret = b_ret_all.iloc[-60:]
            var_b = float(b_ret.var(ddof=1))
            bond_beta = float(d_ret.cov(b_ret) / var_b) if var_b > 1e-12 else 0.0
        else:
            bond_beta_s = pd.Series(dtype=float)
            bond_beta = 0.0
    else:
        dd_s = pd.Series(dtype=float)
        bond_beta_s = pd.Series(dtype=float)
        cur_dd = 0.0
        bond_beta = 0.0

    golden_pit = bool(-14.0 <= cur_dd <= -7.0 and sp_eff >= 60.0 and not trap_triggered)
    dd_sig = (
        SignalState.BULLISH_ENTRY
        if golden_pit
        else SignalState.WARNING
        if cur_dd < -15.0
        else SignalState.NEUTRAL_HOLD
    )
    dd_txt = (
        f"GOLDEN PIT DIP ENTRY: Dividend pulled back {cur_dd:.1f}% with healthy spread ({sp_eff:.0f}th pct)!"
        if golden_pit
        else f"Drawdown from 250D peak {cur_dd:.1f}%, 60D beta to 30Y Treasury {bond_beta:+.2f}."
    )
    r_dd = build_indicator_reading(
        indicator_id="M4.31",
        name="Dividend 250D Drawdown (Golden Pit) & 30Y Bond Beta",
        module="dividend_defense",
        series=dd_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=dd_sig,
        interpretation=dd_txt,
        extra={"bond_beta_60d": round(bond_beta, 2), "golden_pit_dip": golden_pit},
        sub_series=[
            {"key": "dd_250d", "label_zh": "红利250日回撤", "label_en": "Div 250D Drawdown", "unit": "%", "color": "#38bdf8", "series": dd_s},
            {"key": "bond_beta", "label_zh": "红利60日长债Beta", "label_en": "Div 60D Bond Beta", "unit": "beta", "color": "#10b981", "series": bond_beta_s, "axis_mode": "zero_centered", "min_span": 0.6},
        ],
        cfg=cfg,
    )

    # Explicit 5-Rule Dividend Entry & Exit Checklist Engine (preserve explicit sp_pct == 0.0! Audit D4)
    c1_trig = bool(
        sp_pct is not None
        and sp_pct >= th["spread_10y_entry_percentile"]
        and cur_dy >= dy_floor
        and (div_cold or in_accum_season)
    )
    c2_trig = bool((tmt_overcrowded or tl_bond_uptrend) and not div_crowded and sp_eff >= 30.0)
    c_dip_trig = golden_pit
    c3_trig = bool(div_crowded and (vol_spike or cur_d_ma20 < th["internal_ma20_shrinkage_floor"]))
    c4_trig = bool(
        trap_triggered
        or (sp_pct is not None and (sp_pct <= th["spread_10y_exit_percentile"]) and (div_crowded or "Reflation" in curve_regime))
    )

    checklist = (
        ChecklistRuleResult(
            rule_id="DIV_ENTRY_STRATEGIC",
            title="Left-Side Strategic Value Entry",
            triggered=c1_trig,
            direction="entry",
            detail=f"Spread {sp_eff:.0f}th pct (>=80th) + cold turnover ({cur_d_share:.2f}%) or Nov-Apr window.",
        ),
        ChecklistRuleResult(
            rule_id="DIV_ENTRY_GOLDEN_PIT_DIP",
            title="Golden Pit Pullback Dip-Buy Entry (-7% to -14%)",
            triggered=c_dip_trig,
            direction="entry",
            detail=f"250D drawdown at {cur_dd:.1f}% while yield spread ({sp_eff:.0f}th pct) & commodities remain solid.",
        ),
        ChecklistRuleResult(
            rule_id="DIV_ENTRY_TECH_ROTATION",
            title="Tech-Overheat / Bond-Bull Defensive Haven Entry",
            triggered=c2_trig,
            direction="entry",
            detail=f"TMT overcrowded={tmt_overcrowded} / 30Y Bond uptrend={tl_bond_uptrend} while Dividend uncrowded ({cur_d_share:.2f}%).",
        ),
        ChecklistRuleResult(
            rule_id="DIV_EXIT_CROWDED_HUDDLE",
            title="Overcrowded Huddling & Shrinkage Exit",
            triggered=c3_trig,
            direction="exit",
            detail=f"Turnover share {cur_d_share:.2f}% (>={th['turnover_share_crowded_exit']}%) + vol spike or MA20 breadth {cur_d_ma20:.1f}%.",
        ),
        ChecklistRuleResult(
            rule_id="DIV_EXIT_VALUE_TRAP_OR_REFLATION",
            title="Valuation Exhaustion / Coal-Oil Value Trap Exit",
            triggered=c4_trig,
            direction="exit",
            detail=f"Spread {sp_eff:.0f}th pct (<=20th) or cyclical commodity breakdown ({len(broken_comms)} broken).",
        ),
    )

    readings = (r_spread, r_turn, r_vol, r_shrink, r_trap, r_ah, r_season, r_dd)
    exit_triggered = c3_trig or c4_trig
    trap_score = 15.0 if trap_triggered else 65.0
    div_trend_up = not div_bars.empty and len(div_bars) >= 60 and float(div_bars["close"].iloc[-1]) >= float(div_bars["close"].iloc[-60:].mean())
    sp_score = to_polarity_score_0_100(r_spread.percentile_3y, higher_is_bullish=True)
    dy_score = to_polarity_score_0_100(dy_pct, higher_is_bullish=True)
    yield_blend = (
        0.65 * sp_score + 0.35 * dy_score
        if (sp_score is not None and dy_score is not None)
        else sp_score
    )
    score, state = aggregate_weighted_scores(
        [
            (yield_blend, 2.5),
            (score_crowding_regime_0_100(r_turn.percentile_3y, trend_up=div_trend_up), 2.0),
            (to_polarity_score_0_100(r_vol.percentile_3y, higher_is_bullish=False), 1.2),
            (trap_score, 1.5),
            (82.0 if golden_pit else 55.0, 0.9),
            (75.0 if in_accum_season else 35.0 if in_exdiv_season else 50.0, 0.8),
        ],
        exit_override=exit_triggered,
    )

    summary = (
        f"Dividend Defense Score {score:.1f}/100 ({state.value}): "
        f"Realized DY {cur_dy:.2f}%, Spread {sp_eff:.0f}th pct, Turnover Share {cur_d_share:.2f}%."
        if score is not None
        else "Dividend indicators in warmup."
    )
    meta = {
        "div_share_pct": round(cur_d_share, 2),
        "div_share_series": div_share_s,
        "div_close": div_bars["close"] if not div_bars.empty else pd.Series(dtype=float),
        "div_exit_triggered": exit_triggered,
        "div_entry_triggered": (c1_trig or c2_trig or c_dip_trig) and not exit_triggered,
    }
    return (
        ScoreCard(
            card_id="dividend_defense",
            title="Module 4: Dividend Defense & Entry/Exit Decision Radar",
            score=score,
            state=state,
            summary=summary,
            readings=readings,
            checklist=checklist,
        ),
        meta,
    )
