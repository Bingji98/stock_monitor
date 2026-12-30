"""Module 1: Broad Market Internals & Macro Valuation Anchor (M1.01 - M1.12)."""

from __future__ import annotations

from datetime import datetime

import pandas as pd

from stock_monitor.config import AppConfig
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.signals import ScoreCard
from stock_monitor.factors.scoring import (
    aggregate_weighted_scores,
    build_indicator_reading,
    compute_series_stats,
)
from stock_monitor.operators.breadth import (
    compute_mcclellan_summation_index,
    compute_normalized_mcclellan,
    compute_zweig_breadth_thrust,
)
from stock_monitor.operators.microstructure import (
    compute_bull_bear_vol_turnover_ratio,
    compute_turnover_volume_profile,
    estimate_intraday_turnover_fraction,
)
from stock_monitor.operators.normalization import (
    rolling_percentile_causal,
    safe_denom,
    score_crowding_regime_0_100,
    to_polarity_score_0_100,
)


def evaluate_broad_market_module(
    provider: MarketDataProvider,
    cfg: AppConfig,
    *,
    now_cst: datetime | None = None,
) -> ScoreCard:
    """Evaluate all 12 Broad Market quantitative indicator groups (M1.01 - M1.12)."""
    mb = provider.get_broad_internals()
    all_a = provider.get_asset_bars(cfg.benchmarks.get("all_a", "000985.CSI"), price_mode="adj_bwd")
    cn10y = provider.get_macro_aligned("CN10Y", mb.index if not mb.empty else None)["value"]

    win_pct = cfg.windows.get("percentile_lookback", 750)
    min_p = cfg.windows.get("min_percentile_periods", 60)
    th = cfg.thresholds["broad"]

    # M1.01: Equity Risk Premium (ERP = 100 / PE_TTM - CN10Y) with Dual Absolute PE_TTM Gate + SSE Composite PE
    pe_pct: float | None = None
    cur_pe: float | None = None
    if not all_a.empty and "pe_ttm" in all_a.columns:
        pe_s = all_a["pe_ttm"].astype(float).reindex(mb.index).ffill()
        erp_s = (100.0 / safe_denom(pe_s)) - cn10y.reindex(mb.index).ffill()
        if not pe_s.dropna().empty:
            cur_pe = float(pe_s.dropna().iloc[-1])
            pe_pct_s = rolling_percentile_causal(pe_s, window=win_pct, min_periods=min_p)
            if not pe_pct_s.dropna().empty:
                pe_pct = float(pe_pct_s.dropna().iloc[-1])
    else:
        erp_s = pd.Series(dtype=float)

    sse_comp = provider.get_asset_bars("000001.SH")
    sse_pe_s = (
        sse_comp["pe_ttm"].astype(float).reindex(mb.index).ffill()
        if (not sse_comp.empty and "pe_ttm" in sse_comp.columns and not mb.empty)
        else (sse_comp["pe_ttm"].astype(float) if (not sse_comp.empty and "pe_ttm" in sse_comp.columns) else pd.Series(dtype=float))
    )
    cur_sse_pe, sse_pe_pct, _ = compute_series_stats(sse_pe_s, pct_window=win_pct, min_periods=min_p)

    _, erp_pct, _ = compute_series_stats(erp_s, pct_window=win_pct, min_periods=min_p)
    pe_max_bull = float(th.get("pe_bullish_max_pct", 45.0))
    erp_sig = SignalState.NEUTRAL_HOLD
    erp_txt = ""
    if erp_pct is not None:
        pe_disp = 0.0 if cur_pe is None else cur_pe
        if erp_pct >= th["erp_bullish_pct"] and (pe_pct is None or pe_pct <= pe_max_bull):
            erp_sig = SignalState.BULLISH_ENTRY
            erp_txt = (
                f"Dual valuation cheap: Earnings-Yield Spread (ERP) at {erp_pct:.0f}th pct & All-A PE {pe_disp:.2f}x "
                f"({pe_pct if pe_pct is not None else 0.0:.0f}th pct <= {pe_max_bull:.0f}%); favorable medium-term odds."
            )
        elif erp_pct >= th["erp_bullish_pct"] and pe_pct is not None and pe_pct > pe_max_bull:
            erp_sig = SignalState.NEUTRAL_HOLD
            erp_txt = (
                f"ERP wide ({erp_pct:.0f}th pct) on low CN10Y yields, but All-A PE {pe_disp:.2f}x sits at "
                f"{pe_pct:.0f}th pct (>{pe_max_bull:.0f}%); hold rather than bottom-fish."
            )
        elif erp_pct <= th["erp_bearish_pct"]:
            erp_sig = SignalState.BEARISH_EXIT
            erp_txt = f"ERP compressed ({erp_pct:.0f}th pct, PE {pe_disp:.2f}x); thin equity valuation cushion vs bonds."
        else:
            erp_sig = SignalState.NEUTRAL_HOLD
            pe_note = f", All-A PE {cur_pe:.2f}x ({pe_pct:.0f}th pct)" if (cur_pe is not None and pe_pct is not None) else ""
            erp_txt = f"ERP at {erp_pct:.0f}th 3Y percentile{pe_note}; balanced medium-term valuation anchor."
    r_erp = build_indicator_reading(
        indicator_id="M1.01",
        name="All-A Equity Risk Premium (ERP)",
        module="broad_market",
        series=erp_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=erp_sig,
        interpretation=erp_txt,
        extra={
            "pe_ttm": round(cur_pe, 2) if cur_pe is not None else None,
            "pe_percentile_3y": round(pe_pct, 1) if pe_pct is not None else None,
            "sse_pe_ttm": round(cur_sse_pe, 2) if cur_sse_pe is not None else None,
            "sse_pe_percentile_3y": round(sse_pe_pct, 1) if sse_pe_pct is not None else None,
        },
        sub_series=[
            {"key": "erp", "label_zh": "ERP利差", "label_en": "ERP Spread", "unit": "%", "color": "#38bdf8", "series": erp_s},
            {"key": "pe", "label_zh": "全A PE", "label_en": "All-A PE", "unit": "x", "color": "#f59e0b", "series": pe_s if not all_a.empty and "pe_ttm" in all_a.columns else pd.Series(dtype=float), "min_span": 2.5},
            {"key": "sse_pe", "label_zh": "上证指数PE", "label_en": "SSE Composite PE", "unit": "x", "color": "#10b981", "series": sse_pe_s, "min_span": 2.0},
            {"key": "cn10y", "label_zh": "10Y国债", "label_en": "CN10Y", "unit": "%", "color": "#a78bfa", "series": cn10y.reindex(mb.index).ffill() if not mb.empty else cn10y, "min_span": 0.4},
        ],
        cfg=cfg,
    )

    # M1.02: A-Share Adjusted Log-TRIN & 10D TRIN MA (Contrarian Capitulation Gauge)
    trin_ma10 = mb["trin_ma10"] if "trin_ma10" in mb.columns else pd.Series(dtype=float)
    cur_trin10 = float(trin_ma10.dropna().iloc[-1]) if not trin_ma10.dropna().empty else 1.0
    cur_log_trin = float(mb["log_trin"].dropna().iloc[-1]) if not mb.empty and not mb["log_trin"].dropna().empty else 0.0
    if cur_trin10 >= th["trin_ma10_oversold"]:
        trin_sig = SignalState.BULLISH_ENTRY
        trin_txt = f"10D TRIN at {cur_trin10:.2f} (Log-TRIN {cur_log_trin:+.2f}): panic selling exhausted, contrarian bottom."
    elif cur_trin10 <= th["trin_ma10_overbought"]:
        trin_sig = SignalState.WARNING
        trin_txt = f"10D TRIN low at {cur_trin10:.2f}: short-term buying power stretched, guard against pullback."
    else:
        trin_sig = SignalState.NEUTRAL_HOLD
        trin_txt = f"10D TRIN balanced at {cur_trin10:.2f} (ex-limit-locked turnover basis)."
    r_trin = build_indicator_reading(
        indicator_id="M1.02",
        name="Adjusted A-Share TRIN (10D MA & Log-TRIN)",
        module="broad_market",
        series=trin_ma10,
        unit="x",
        pct_window=win_pct,
        min_periods=min_p,
        signal=trin_sig,
        interpretation=trin_txt,
        extra={"latest_log_trin": round(cur_log_trin, 3)},
        sub_series=[
            {"key": "trin10", "label_zh": "10日几何TRIN", "label_en": "10D Geo-TRIN", "unit": "x", "color": "#38bdf8", "series": trin_ma10},
            {"key": "trin1", "label_zh": "单日TRIN", "label_en": "Daily TRIN", "unit": "x", "color": "#94a3b8", "series": mb["trin"] if "trin" in mb.columns else pd.Series(dtype=float)},
        ],
        cfg=cfg,
    )

    # M1.03: Multi-Horizon MA Breadth Matrix (MA20 / MA60 / MA200 %)
    ma20_s = mb["ma20_pct"] if not mb.empty else pd.Series(dtype=float)
    ma60_s = mb["ma60_pct"] if not mb.empty else pd.Series(dtype=float)
    ma200_s = mb["ma200_pct"] if not mb.empty else pd.Series(dtype=float)
    cur_ma20 = float(ma20_s.iloc[-1]) if not ma20_s.empty else 50.0
    cur_ma60 = float(ma60_s.iloc[-1]) if not ma60_s.empty else 50.0
    cur_ma200 = float(ma200_s.iloc[-1]) if not ma200_s.empty else 50.0
    if cur_ma20 <= th["ma20_breadth_ice"]:
        b_sig = SignalState.BULLISH_ENTRY
        b_txt = f"All-A MA20 breadth washed out at {cur_ma20:.1f}% (<{th['ma20_breadth_ice']}% ice point); high-odds rebound window."
    elif cur_ma20 >= th["ma20_breadth_overheat"]:
        b_sig = SignalState.WARNING
        b_txt = f"All-A MA20 breadth overheated at {cur_ma20:.1f}%; broad rally prone to rotation/consolidation."
    else:
        b_sig = SignalState.NEUTRAL_HOLD
        b_txt = f"Breadth matrix MA20={cur_ma20:.1f}%, MA60={cur_ma60:.1f}%, MA200={cur_ma200:.1f}%."
    r_breadth = build_indicator_reading(
        indicator_id="M1.03",
        name="All-A MA Breadth Matrix (MA20 / MA60 / MA200)",
        module="broad_market",
        series=ma20_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=b_sig,
        interpretation=b_txt,
        extra={"ma60_pct": round(cur_ma60, 1), "ma200_pct": round(cur_ma200, 1)},
        sub_series=[
            {"key": "ma20", "label_zh": "MA20", "label_en": "MA20", "unit": "%", "color": "#38bdf8", "series": ma20_s},
            {"key": "ma60", "label_zh": "MA60", "label_en": "MA60", "unit": "%", "color": "#f59e0b", "series": ma60_s},
            {"key": "ma200", "label_zh": "MA200", "label_en": "MA200", "unit": "%", "color": "#a78bfa", "series": ma200_s},
        ],
        cfg=cfg,
    )

    # M1.04: Size-Normalized McClellan Oscillator (with 5D slope divergence check)
    mcc_s = (
        compute_normalized_mcclellan(mb["adv_count"], mb["dec_count"], mb["total_count"])
        if not mb.empty
        else pd.Series(dtype=float)
    )
    idx_up_5d = (not all_a.empty and len(all_a) >= 6 and float(all_a["close"].iloc[-1]) > float(all_a["close"].iloc[-6]))
    mcc_falling_5d = (len(mcc_s.dropna()) >= 6 and float(mcc_s.dropna().iloc[-1]) < float(mcc_s.dropna().iloc[-6]))
    cur_mcc = float(mcc_s.dropna().iloc[-1]) if not mcc_s.dropna().empty else 0.0
    if idx_up_5d and cur_mcc < -10.0 and mcc_falling_5d:
        mcc_sig = SignalState.WARNING
        mcc_txt = f"Bearish breadth divergence: index rising 5D while McClellan ({cur_mcc:.1f}) falls deeper negative."
    elif cur_mcc > 20.0:
        mcc_sig = SignalState.BULLISH_ENTRY
        mcc_txt = f"Positive breadth thrust (McClellan {cur_mcc:+.1f}); broad participation expanding."
    else:
        mcc_sig = SignalState.NEUTRAL_HOLD
        mcc_txt = f"Normalized McClellan at {cur_mcc:+.1f}; breadth momentum neutral."
    r_mcc = build_indicator_reading(
        indicator_id="M1.04",
        name="Size-Normalized McClellan Oscillator",
        module="broad_market",
        series=mcc_s,
        unit="pts",
        pct_window=win_pct,
        min_periods=min_p,
        signal=mcc_sig,
        interpretation=mcc_txt,
        cfg=cfg,
    )

    # M1.05: Net New Highs minus New Lows (60D & 250D NH-NL %)
    nh_s = mb["nh60_nl60_pct"] if not mb.empty else pd.Series(dtype=float)
    cur_nh60 = float(nh_s.iloc[-1]) if not nh_s.empty else 0.0
    cur_nh250 = float(mb["nh250_nl250_pct"].iloc[-1]) if not mb.empty else 0.0
    nh_sig = SignalState.BULLISH_ENTRY if cur_nh60 > 8.0 else SignalState.WARNING if cur_nh60 < -12.0 else SignalState.NEUTRAL_HOLD
    r_nh = build_indicator_reading(
        indicator_id="M1.05",
        name="Net New Highs minus New Lows (60D / 250D)",
        module="broad_market",
        series=nh_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=nh_sig,
        interpretation=f"60D NH-NL={cur_nh60:+.1f}%, 250D NH-NL={cur_nh250:+.1f}%.",
        extra={"nh250_nl250_pct": round(cur_nh250, 2)},
        sub_series=[
            {"key": "nh60", "label_zh": "60日NH-NL", "label_en": "60D NH-NL", "unit": "%", "color": "#38bdf8", "series": nh_s},
            {"key": "nh250", "label_zh": "250日NH-NL", "label_en": "250D NH-NL", "unit": "%", "color": "#f59e0b", "series": mb["nh250_nl250_pct"] if not mb.empty else pd.Series(dtype=float)},
        ],
        cfg=cfg,
    )

    # M1.06: Total Float Turnover % (with U-curve intraday full-day projection) & Amihud Illiquidity Fragility
    turn_s = mb["free_float_turnover_pct"].astype(float).copy() if not mb.empty else pd.Series(dtype=float)
    if now_cst is not None and not turn_s.dropna().empty and pd.notna(turn_s.iloc[-1]):
        last_dt_iso = pd.Timestamp(turn_s.index[-1]).strftime("%Y-%m-%d")
        cum_f, is_intra_turn = estimate_intraday_turnover_fraction(now_cst, last_dt_iso)
        if is_intra_turn and 0.05 <= cum_f < 0.995:
            turn_s.iloc[-1] = float(turn_s.iloc[-1]) / cum_f
    illiq_s = mb["amihud_illiq"] if not mb.empty else pd.Series(dtype=float)
    _, illiq_pct_raw, _ = compute_series_stats(illiq_s, pct_window=win_pct, min_periods=min_p)
    cur_turn = float(turn_s.dropna().iloc[-1]) if not turn_s.dropna().empty else 1.45
    illiq_pct = 50.0 if illiq_pct_raw is None else float(illiq_pct_raw)
    if illiq_pct >= 92.0:
        liq_sig = SignalState.BEARISH_EXIT
        liq_txt = f"Amihud illiquidity spiked to {illiq_pct:.0f}th pct; thin order-book flash-crash fragility!"
    elif cur_turn <= th["turnover_ice"]:
        liq_sig = SignalState.BULLISH_ENTRY
        liq_txt = f"Total float turnover at dry-volume floor ({cur_turn:.2f}%); seller exhaustion zone."
    elif cur_turn >= th["turnover_overheat"]:
        liq_sig = SignalState.WARNING
        liq_txt = f"Total float turnover elevated at {cur_turn:.2f}%; high churn distribution risk."
    else:
        liq_sig = SignalState.NEUTRAL_HOLD
        liq_txt = f"Total float turnover {cur_turn:.2f}% with normal order-book depth (ILLIQ {illiq_pct:.0f}th pct)."
    turn_tr_sig = (
        SignalState.WARMUP
        if turn_s.empty or pd.isna(turn_s.iloc[-1])
        else (
            SignalState.BULLISH_ENTRY
            if cur_turn <= th["turnover_ice"]
            else SignalState.WARNING
            if cur_turn >= th["turnover_overheat"]
            else SignalState.NEUTRAL_HOLD
        )
    )
    r_liq = build_indicator_reading(
        indicator_id="M1.06",
        name="All-A Total Float Turnover & Amihud Illiquidity",
        module="broad_market",
        series=turn_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=liq_sig,
        interpretation=liq_txt,
        extra={"amihud_illiq_percentile": round(illiq_pct, 1)},
        sub_series=[
            {"key": "turnover", "label_zh": "全A流通换手率", "label_en": "All-A Float Turnover", "unit": "%", "color": "#38bdf8", "series": turn_s, "signal": turn_tr_sig},
            {"key": "illiq", "label_zh": "非流动性冲击", "label_en": "Amihud ILLIQ", "unit": "%/100M", "color": "#f43f5e", "series": illiq_s * 100.0 if not illiq_s.empty else pd.Series(dtype=float), "min_span": 1.5, "hard_min": 0.0},
        ],
        cfg=cfg,
    )

    # M1.07: Complete 100%-Partition Pareto Turnover Concentration (Top 5% / Top 10% / 10%-50% / Bottom 50%) & Pairwise Corr
    conc_s = mb["top5_conc_pct"] if not mb.empty and "top5_conc_pct" in mb.columns else pd.Series(dtype=float)
    top10_s = mb["top10_conc_pct"] if not mb.empty and "top10_conc_pct" in mb.columns else pd.Series(dtype=float)
    bot50_s = mb["bottom50_conc_pct"] if not mb.empty and "bottom50_conc_pct" in mb.columns else pd.Series(dtype=float)
    if not top10_s.empty and not bot50_s.empty:
        derived_mid_s = (100.0 - top10_s - bot50_s).clip(lower=0.0, upper=100.0)
        derived_mid_s = derived_mid_s.where(top10_s.notna() & bot50_s.notna(), float("nan"))
        mid10_50_s = (
            derived_mid_s.combine_first(mb["mid10_50_conc_pct"])
            if (not mb.empty and "mid10_50_conc_pct" in mb.columns)
            else derived_mid_s
        )
    else:
        mid10_50_s = mb["mid10_50_conc_pct"] if (not mb.empty and "mid10_50_conc_pct" in mb.columns) else pd.Series(dtype=float)
    pcorr_col = mb["pairwise_corr"] if not mb.empty and "pairwise_corr" in mb.columns else pd.Series(dtype=float)
    cur_conc = float(conc_s.dropna().iloc[-1]) if not conc_s.dropna().empty else None
    cur_top10 = float(top10_s.dropna().iloc[-1]) if not top10_s.dropna().empty else None
    cur_mid10_50 = float(mid10_50_s.dropna().iloc[-1]) if not mid10_50_s.dropna().empty else None
    cur_bot50 = float(bot50_s.dropna().iloc[-1]) if not bot50_s.dropna().empty else None
    cur_corr = float(pcorr_col.dropna().iloc[-1]) if not pcorr_col.dropna().empty else 0.3
    if (cur_conc is not None and cur_conc >= th["top5_conc_crowded"]) or cur_corr >= 0.60:
        c_sig = SignalState.WARNING
        c_txt = f"Concentration/herding alert: Top 5% turnover {cur_conc or 0:.1f}%, 40D pairwise corr {cur_corr:.2f}."
    elif cur_conc is not None:
        c_sig = SignalState.NEUTRAL_HOLD
        c_txt = f"Top 5% turnover concentration {cur_conc:.1f}%, 40D pairwise stock correlation {cur_corr:.2f}."
    else:
        c_sig = SignalState.WARMUP
        c_txt = "Top 5% turnover concentration awaiting live cross-sectional observations."
    top5_tr_sig = (
        SignalState.WARMUP
        if cur_conc is None
        else (SignalState.WARNING if cur_conc >= th["top5_conc_crowded"] else SignalState.NEUTRAL_HOLD)
    )
    r_conc = build_indicator_reading(
        indicator_id="M1.07",
        name="All-A Pareto Turnover Structure (Top 5%/10%/10%-50%/Bottom 50%) & Pairwise Corr",
        module="broad_market",
        series=conc_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=c_sig,
        interpretation=c_txt,
        extra={
            "top10_conc_pct": round(cur_top10, 2) if cur_top10 is not None else None,
            "mid10_50_conc_pct": round(cur_mid10_50, 2) if cur_mid10_50 is not None else None,
            "bottom50_conc_pct": round(cur_bot50, 2) if cur_bot50 is not None else None,
            "pairwise_corr": round(cur_corr, 3),
        },
        allow_static_signal=True,
        sub_series=[
            {"key": "top5", "label_zh": "前5%核心占比", "label_en": "Top 5% Core", "unit": "%", "color": "#38bdf8", "series": conc_s, "signal": top5_tr_sig},
            {"key": "top10", "label_zh": "前10%头部占比", "label_en": "Top 10% Head", "unit": "%", "color": "#a78bfa", "series": top10_s},
            {"key": "mid10_50", "label_zh": "10%-50%中坚占比", "label_en": "10%-50% Mid-Tier", "unit": "%", "color": "#fb7185", "series": mid10_50_s},
            {"key": "bottom50", "label_zh": "后50%长尾占比", "label_en": "Bottom 50% Tail", "unit": "%", "color": "#10b981", "series": bot50_s},
            {"key": "corr", "label_zh": "个股相关性", "label_en": "Pairwise Corr", "unit": "corr", "color": "#f59e0b", "series": pcorr_col, "min_span": 0.25, "hard_min": 0.0, "hard_max": 1.0},
        ],
        cfg=cfg,
    )

    # M1.08: Margin Buy Ratio %, Margin Net Buy, Broad ETF Share Flow & Limit-Up Ecosystem
    mrg_s = mb["margin_buy_ratio_pct"] if not mb.empty else pd.Series(dtype=float)
    cur_mrg = float(mrg_s.dropna().iloc[-1]) if not mrg_s.dropna().empty else 8.5
    mrg_net_col = mb["margin_net_buy_yi"] if (not mb.empty and "margin_net_buy_yi" in mb.columns) else pd.Series(dtype=float)
    cur_mrg_net = float(mrg_net_col.dropna().iloc[-1]) if not mrg_net_col.dropna().empty else None
    etf_col = mb["broad_etf_net_flow_yi"] if (not mb.empty and "broad_etf_net_flow_yi" in mb.columns) else pd.Series(dtype=float)
    cur_etf = float(etf_col.dropna().iloc[-1]) if not etf_col.dropna().empty else None
    brk_col = mb["broken_limit_rate_pct"] if (not mb.empty and "broken_limit_rate_pct" in mb.columns) else pd.Series(dtype=float)
    cur_brk = float(brk_col.dropna().iloc[-1]) if not brk_col.dropna().empty else None
    prm_col = mb["prev_limit_up_prem_pct"] if (not mb.empty and "prev_limit_up_prem_pct" in mb.columns) else pd.Series(dtype=float)
    cur_prm = float(prm_col.dropna().iloc[-1]) if not prm_col.dropna().empty else None

    mrg_net_note = f", margin net buy {cur_mrg_net:+.1f}x100M RMB" if cur_mrg_net is not None else ""
    etf_note = f", ETF share flow {cur_etf:+.1f}x100M RMB" if cur_etf is not None else ""
    brk_note = f", broken limit-up {cur_brk:.1f}%" if cur_brk is not None else ""
    mrg_hot = cur_mrg >= th["margin_buy_hot"]
    brk_hot = cur_brk is not None and cur_brk >= th["broken_limit_warn"]
    if cur_mrg <= th["margin_buy_cold"]:
        m_sig = SignalState.BULLISH_ENTRY
        m_txt = f"Margin buy ratio depressed at {cur_mrg:.2f}%{mrg_net_note}{etf_note}; leverage washed out."
    elif mrg_hot and brk_hot:
        m_sig = SignalState.BEARISH_EXIT
        m_txt = f"Dual retail euphoria & failed breakouts: margin buy {cur_mrg:.2f}%{mrg_net_note}{brk_note}!"
    elif mrg_hot or brk_hot:
        m_sig = SignalState.WARNING
        m_txt = f"Sentiment heat elevated: margin buy {cur_mrg:.2f}%{mrg_net_note}{brk_note}."
    else:
        m_sig = SignalState.NEUTRAL_HOLD
        m_txt = f"Margin buy {cur_mrg:.2f}%{mrg_net_note}{etf_note}{brk_note}."
    mrg_tr_sig = (
        SignalState.WARMUP
        if mrg_s.empty or pd.isna(mrg_s.iloc[-1])
        else (
            SignalState.BULLISH_ENTRY
            if cur_mrg <= th["margin_buy_cold"]
            else SignalState.WARNING
            if mrg_hot
            else SignalState.NEUTRAL_HOLD
        )
    )
    brk_tr_sig = (
        SignalState.WARMUP
        if cur_brk is None
        else SignalState.WARNING
        if brk_hot
        else SignalState.BULLISH_ENTRY
        if cur_brk <= 18.0
        else SignalState.NEUTRAL_HOLD
    )
    r_mrg = build_indicator_reading(
        indicator_id="M1.08",
        name="Margin Buy Ratio, ETF Share Flow & Limit-Up Heat",
        module="broad_market",
        series=mrg_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=m_sig,
        interpretation=m_txt,
        extra={
            "margin_net_buy_yi": round(cur_mrg_net, 2) if cur_mrg_net is not None else None,
            "broad_etf_net_flow_yi": round(cur_etf, 2) if cur_etf is not None else None,
            "broken_limit_rate_pct": round(cur_brk, 1) if cur_brk is not None else None,
            "prev_limit_up_prem_pct": round(cur_prm, 2) if cur_prm is not None else None,
        },
        sub_series=[
            {"key": "margin_buy", "label_zh": "融资买入占比", "label_en": "Margin Buy %", "unit": "%", "color": "#38bdf8", "series": mrg_s, "signal": mrg_tr_sig},
            {"key": "broad_etf_flow", "label_zh": "宽基ETF净流向", "label_en": "Broad ETF Flow", "unit": "yi", "color": "#10b981", "series": etf_col, "axis_mode": "zero_centered", "min_span": 25.0},
            {"key": "broken_rate", "label_zh": "涨停炸板率", "label_en": "Broken Limit %", "unit": "%", "color": "#f43f5e", "series": brk_col, "signal": brk_tr_sig},
        ],
        cfg=cfg,
    )

    # M1.09: Huatai Kernel Bull-Bear Ratio (20D Realized Vol / 20D Mean Total Float Turnover)
    rvol_win = int(cfg.windows.get("realized_vol_window", 20))
    if not all_a.empty and not turn_s.empty:
        bb_ratio_s = compute_bull_bear_vol_turnover_ratio(
            all_a["close"].reindex(mb.index).ffill().pct_change(),
            turn_s,
            window=rvol_win,
        )
    else:
        bb_ratio_s = pd.Series(dtype=float)
    _, bb_pct_raw, _ = compute_series_stats(bb_ratio_s, pct_window=win_pct, min_periods=min_p)
    bb_pct = 50.0 if bb_pct_raw is None else float(bb_pct_raw)
    if bb_pct <= 25.0:
        bb_sig = SignalState.BULLISH_ENTRY
        bb_txt = f"Vol/Turnover resistance low ({bb_pct:.0f}th pct): ample turnover smoothly absorbing volatility (Bull regime)."
    elif bb_pct >= 85.0:
        bb_sig = SignalState.WARNING
        bb_txt = f"Vol/Turnover spiked ({bb_pct:.0f}th pct): high price swings on thin turnover (Bear/panic friction)."
    else:
        bb_sig = SignalState.NEUTRAL_HOLD
        bb_txt = f"Huatai Vol/Turnover Bull-Bear ratio at {bb_pct:.0f}th 3Y percentile."
    r_bb = build_indicator_reading(
        indicator_id="M1.09",
        name="Huatai Bull-Bear Ratio (20D Vol / Turnover)",
        module="broad_market",
        series=bb_ratio_s,
        unit="x",
        pct_window=win_pct,
        min_periods=min_p,
        signal=bb_sig,
        interpretation=bb_txt,
        cfg=cfg,
    )

    # M1.10: Zweig Breadth Thrust (ZBT) & McClellan Summation Index (MSI)
    if not mb.empty:
        zbt_s = compute_zweig_breadth_thrust(mb["adv_count"], mb["dec_count"], span=10) * 100.0
        msi_s = compute_mcclellan_summation_index(mb["adv_count"], mb["dec_count"], mb["total_count"], window=250)
    else:
        zbt_s = pd.Series(dtype=float)
        msi_s = pd.Series(dtype=float)
    cur_zbt = float(zbt_s.dropna().iloc[-1]) if not zbt_s.dropna().empty else 50.0
    min_zbt_10d = float(zbt_s.dropna().iloc[-11:].min()) if len(zbt_s.dropna()) >= 11 else 50.0
    cur_msi = float(msi_s.dropna().iloc[-1]) if not msi_s.dropna().empty else 1000.0
    zbt_thrust = cur_zbt >= 61.5 and min_zbt_10d <= 40.0
    if zbt_thrust:
        z_sig = SignalState.BULLISH_ENTRY
        z_txt = f"ZWEIG BREADTH THRUST TRIGGERED: ZBT surged from {min_zbt_10d:.1f}% to {cur_zbt:.1f}% (MSI {cur_msi:.0f})!"
    elif cur_zbt <= 38.0:
        z_sig = SignalState.BULLISH_ENTRY
        z_txt = f"ZBT washed out at {cur_zbt:.1f}% (<38.0% oversold floor, MSI {cur_msi:.0f}); watch for rebound thrust."
    else:
        z_sig = SignalState.NEUTRAL_HOLD
        z_txt = f"10D Zweig Breadth {cur_zbt:.1f}%, 250D McClellan Summation Index {cur_msi:.0f}."
    r_zbt = build_indicator_reading(
        indicator_id="M1.10",
        name="Zweig Breadth Thrust (ZBT) & McClellan Summation",
        module="broad_market",
        series=zbt_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=z_sig,
        interpretation=z_txt,
        extra={"mcclellan_summation_index": round(cur_msi, 1), "zbt_thrust_fired": zbt_thrust},
        sub_series=[
            {"key": "zbt", "label_zh": "ZBT冲量", "label_en": "ZBT %", "unit": "%", "color": "#38bdf8", "series": zbt_s},
            {"key": "msi", "label_zh": "250日麦克连累积", "label_en": "250D Summation", "unit": "pts", "color": "#a78bfa", "series": msi_s, "axis_mode": "pivot_anchored", "pivot": 1000.0, "min_span": 300.0},
        ],
        cfg=cfg,
    )

    # M1.11: All-A Margin Balance / Circulating Cap Ratio (`RZYEZB`) & 5D Net Flow (T+1 Causal)
    m_mkt_df = provider.get_margin_market_causal(mb.index if not mb.empty else None)
    m_cap_s = m_mkt_df["rzyezb_pct"] if not m_mkt_df.empty else pd.Series(dtype=float)
    _, mcap_pct, _ = compute_series_stats(m_cap_s, pct_window=win_pct, min_periods=min_p)
    cur_mcap = float(m_cap_s.dropna().iloc[-1]) if not m_cap_s.dropna().empty else None
    cur_mbal = float(m_mkt_df["rzye_yi"].dropna().iloc[-1]) if not m_mkt_df.empty and not m_mkt_df["rzye_yi"].dropna().empty else None
    cur_mnet5 = float(m_mkt_df["rzjme_5d_yi"].dropna().iloc[-1]) if not m_mkt_df.empty and not m_mkt_df["rzjme_5d_yi"].dropna().empty else None
    obs_dt_str = str(m_mkt_df["obs_date"].dropna().iloc[-1]) if not m_mkt_df.empty and not m_mkt_df["obs_date"].dropna().empty else None
    cold_th = float(th.get("margin_cap_cold_pct", 18.0))
    crowd_th = float(th.get("margin_cap_crowded_pct", 88.0))
    ma_short_w = int(cfg.windows.get("ma_short", 20))
    all_a_below_ma20 = (
        len(all_a) >= ma_short_w
        and float(all_a["close"].iloc[-1]) < float(all_a["close"].rolling(ma_short_w, min_periods=10).mean().iloc[-1])
    )
    if cur_mcap is None:
        mc_sig = SignalState.WARMUP
        mc_txt = "All-A margin balance / circulating cap ratio awaiting T+1 exchange disclosures."
    elif mcap_pct is not None and mcap_pct <= cold_th:
        mc_sig = SignalState.BULLISH_ENTRY
        mc_txt = (
            f"Stock leverage washed out: Margin/Float-Cap {cur_mcap:.2f}% ({mcap_pct:.0f}th pct, "
            f"balance {cur_mbal or 0:.0f}x100M RMB, 5D net {cur_mnet5 or 0:+.1f}x100M, T-1 {obs_dt_str})."
        )
    elif mcap_pct is not None and mcap_pct >= crowd_th and (all_a_below_ma20 or (cur_mnet5 is not None and cur_mnet5 < 0.0)):
        mc_sig = SignalState.BEARISH_EXIT
        mc_txt = (
            f"High-leverage unwind alert: Margin/Float-Cap at {cur_mcap:.2f}% ({mcap_pct:.0f}th pct) with "
            f"5D net flow {cur_mnet5 or 0:+.1f}x100M RMB (T-1 {obs_dt_str})!"
        )
    elif mcap_pct is not None and mcap_pct >= crowd_th:
        mc_sig = SignalState.WARNING
        mc_txt = (
            f"Margin stock leverage elevated: Margin/Float-Cap {cur_mcap:.2f}% ({mcap_pct:.0f}th pct, "
            f"balance {cur_mbal or 0:.0f}x100M RMB, 5D net {cur_mnet5 or 0:+.1f}x100M, T-1 {obs_dt_str})."
        )
    else:
        mc_sig = SignalState.NEUTRAL_HOLD
        mc_txt = (
            f"Margin/Float-Cap {cur_mcap:.2f}% (balance {cur_mbal or 0:.0f}x100M RMB, "
            f"5D net {cur_mnet5 or 0:+.1f}x100M, T-1 {obs_dt_str})."
        )
    r_mcap = build_indicator_reading(
        indicator_id="M1.11",
        name="All-A Margin Balance / Float Cap Ratio & 5D Flow",
        module="broad_market",
        series=m_cap_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=mc_sig,
        interpretation=mc_txt,
        extra={
            "margin_balance_yi": round(cur_mbal, 1) if cur_mbal is not None else None,
            "margin_net_5d_yi": round(cur_mnet5, 2) if cur_mnet5 is not None else None,
            "margin_obs_date": obs_dt_str,
        },
        allow_static_signal=True,
        sub_series=[
            {"key": "rzyezb", "label_zh": "融资占流通比", "label_en": "Margin/Cap %", "unit": "%", "color": "#38bdf8", "series": m_cap_s},
            {"key": "net5d", "label_zh": "5日融资净买", "label_en": "5D Net Flow", "unit": "yi", "color": "#f59e0b", "series": m_mkt_df["rzjme_5d_yi"] if not m_mkt_df.empty else pd.Series(dtype=float), "axis_mode": "zero_centered", "min_span": 80.0},
        ],
        cfg=cfg,
    )

    # M1.12: All-A Daily Turnover (Trillion RMB / 万亿元), DoD Change & 5D/20D Volume Ratio (with Intraday Projection)
    amt_raw_s = all_a["amount"] if (not all_a.empty and "amount" in all_a.columns) else pd.Series(dtype=float)
    t_prof = compute_turnover_volume_profile(amt_raw_s, now_cst=now_cst)
    eff_tn_s = t_prof["effective_tn_series"]
    _, tn_pct3y, _ = compute_series_stats(eff_tn_s, pct_window=win_pct, min_periods=min_p)
    eff_tn = t_prof["effective_turnover_tn"]
    act_tn = t_prof["actual_turnover_tn"]
    is_proj = bool(t_prof["is_intraday_projected"])
    d_yi = t_prof["delta_prev_yi"]
    d_pct = t_prof["delta_prev_pct"]
    vr5 = t_prof["vol_ratio_5d"]
    vr20 = t_prof["vol_ratio_20d"]

    if eff_tn is None:
        tn_sig = SignalState.WARMUP
        tn_txt = "All-A daily turnover series awaiting 000985.CSI bars."
    elif vr20 is not None and vr20 <= 0.68 and (tn_pct3y is not None and tn_pct3y <= 30.0):
        tn_sig = SignalState.BULLISH_ENTRY
        tn_txt = (
            f"Dry-volume seller exhaustion: All-A turnover {eff_tn:.2f}T RMB "
            f"(vs prev {d_yi or 0:+.0f}x100M, 20D Vol Ratio {vr20:.2f}x)."
        )
    elif vr20 is not None and vr20 >= 1.65 and (tn_pct3y is not None and tn_pct3y >= 88.0):
        tn_sig = SignalState.WARNING
        tn_txt = (
            f"Climax volume churn alert: All-A turnover {eff_tn:.2f}T RMB "
            f"(vs prev {d_yi or 0:+.0f}x100M, 20D Vol Ratio {vr20:.2f}x)."
        )
    elif vr20 is not None and 1.15 <= vr20 < 1.65 and not all_a_below_ma20:
        tn_sig = SignalState.BULLISH_ENTRY
        tn_txt = (
            f"Constructive volume expansion above 20D average: {eff_tn:.2f}T RMB "
            f"(vs prev {d_yi or 0:+.0f}x100M, 20D Vol Ratio {vr20:.2f}x)."
        )
    else:
        tn_sig = SignalState.NEUTRAL_HOLD
        proj_tag = f" [Intraday actual {act_tn:.2f}T, est. full-day]" if is_proj and act_tn is not None else ""
        tn_txt = (
            f"All-A turnover {eff_tn:.2f}T RMB{proj_tag} "
            f"(vs prev {d_yi or 0:+.0f}x100M, 5D/20D Vol Ratio {vr5 or 1.0:.2f}x / {vr20 or 1.0:.2f}x)."
        )
    r_turn_tn = build_indicator_reading(
        indicator_id="M1.12",
        name="All-A Daily Turnover (Trillion RMB) & 5D/20D Vol Ratio",
        module="broad_market",
        series=eff_tn_s,
        unit="Tn",
        pct_window=win_pct,
        min_periods=min_p,
        signal=tn_sig,
        interpretation=tn_txt,
        extra={
            "actual_turnover_tn": act_tn,
            "projected_turnover_tn": t_prof["projected_turnover_tn"],
            "effective_turnover_tn": eff_tn,
            "is_intraday_projected": is_proj,
            "intraday_cum_fraction": t_prof["intraday_cum_fraction"],
            "prev_turnover_tn": t_prof["prev_turnover_tn"],
            "delta_prev_yi": d_yi,
            "delta_prev_pct": d_pct,
            "ma5_turnover_tn": t_prof["ma5_turnover_tn"],
            "ma20_turnover_tn": t_prof["ma20_turnover_tn"],
            "vol_ratio_5d": vr5,
            "vol_ratio_20d": vr20,
        },
        allow_static_signal=True,
        sub_series=[
            {"key": "turnover_tn", "label_zh": "日成交额", "label_en": "Daily Turnover", "unit": "Tn", "color": "#38bdf8", "series": eff_tn_s},
            {"key": "ma20_tn", "label_zh": "20日均量", "label_en": "20D Avg", "unit": "Tn", "color": "#f59e0b", "series": eff_tn_s.rolling(20, min_periods=5).mean() if not eff_tn_s.empty else pd.Series(dtype=float)},
            {"key": "ma5_tn", "label_zh": "5日均量", "label_en": "5D Avg", "unit": "Tn", "color": "#a78bfa", "series": eff_tn_s.rolling(5, min_periods=2).mean() if not eff_tn_s.empty else pd.Series(dtype=float)},
        ],
        cfg=cfg,
    )

    from stock_monitor.modules._learning_indicators import build_m113_style_spectrum
    from stock_monitor.modules._monetary_indicators import (
        build_m114_monetary_corridor,
        build_m115_pboc_net_liquidity,
    )

    r_style = build_m113_style_spectrum(provider, cfg, win_pct=win_pct, min_p=min_p)
    r_dr007 = build_m114_monetary_corridor(
        provider, cfg, target_dates=mb.index if not mb.empty else None, win_pct=win_pct, min_p=min_p
    )
    r_pboc = build_m115_pboc_net_liquidity(provider, cfg, win_pct=win_pct, min_p=min_p)
    readings = (
        r_erp, r_trin, r_breadth, r_mcc, r_nh, r_liq, r_conc, r_mrg, r_bb, r_zbt, r_mcap, r_turn_tn,
        r_style, r_dr007, r_pboc,
    )
    bull_trend = cur_ma200 >= 50.0
    erp_score = to_polarity_score_0_100(r_erp.percentile_3y, higher_is_bullish=True)
    inv_pe_score = to_polarity_score_0_100(pe_pct, higher_is_bullish=False)
    val_blend = (
        0.60 * erp_score + 0.40 * inv_pe_score
        if (erp_score is not None and inv_pe_score is not None)
        else erp_score
    )
    score, state = aggregate_weighted_scores(
        [
            (val_blend, 2.2),
            (to_polarity_score_0_100(r_trin.percentile_3y, higher_is_bullish=True), 1.3),
            (score_crowding_regime_0_100(r_breadth.percentile_3y, trend_up=bull_trend), 1.5),
            (to_polarity_score_0_100(r_mcc.percentile_3y, higher_is_bullish=True), 1.0),
            (score_crowding_regime_0_100(r_liq.percentile_3y, trend_up=bull_trend), 1.1),
            (to_polarity_score_0_100(r_conc.percentile_3y, higher_is_bullish=False), 1.0),
            (score_crowding_regime_0_100(r_mrg.percentile_3y, trend_up=bull_trend), 0.9),
            (score_crowding_regime_0_100(r_mcap.percentile_3y, trend_up=bull_trend), 0.9),
            (to_polarity_score_0_100(r_bb.percentile_3y, higher_is_bullish=False), 1.2),
            (85.0 if zbt_thrust else to_polarity_score_0_100(r_zbt.percentile_3y, higher_is_bullish=True), 1.0),
        ],
        exit_override=(r_liq.signal == SignalState.BEARISH_EXIT),
    )

    summary = (
        f"Broad Market Odds Score {score:.1f}/100 ({state.value}): "
        f"ERP {r_erp.raw_value}%, MA20 Breadth {cur_ma20:.1f}%, 10D TRIN {cur_trin10:.2f}, Margin {cur_mrg:.2f}%."
        if score is not None
        else "Broad Market indicators in warmup."
    )
    return ScoreCard(
        card_id="broad_market",
        title="Module 1: Broad Market Internals & Valuation Anchor",
        score=score,
        state=state,
        summary=summary,
        readings=readings,
    )
