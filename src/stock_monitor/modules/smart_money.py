"""Module 2: Futures & Options Smart Money Radar (M2.09 - M2.17)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from stock_monitor.config import AppConfig
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.signals import ScoreCard
from stock_monitor.factors.scoring import aggregate_weighted_scores, build_indicator_reading
from stock_monitor.operators.derivatives import (
    classify_oi_price_basis_resonance,
    compute_annualized_basis_pct,
    compute_net_short_ratio,
    compute_term_structure_slope,
)
from stock_monitor.operators.normalization import safe_denom, to_polarity_score_0_100


def evaluate_smart_money_module(
    provider: MarketDataProvider,
    cfg: AppConfig,
) -> tuple[ScoreCard, dict[str, Any]]:
    """Evaluate all 9 Futures & Options Smart Money indicator groups (M2.09 - M2.17)."""
    win_pct = cfg.windows.get("percentile_lookback", 750)
    min_p = cfg.windows.get("min_percentile_periods", 60)
    th = cfg.thresholds["smart_money"]

    # Load CFFEX index futures (IH, IF, IC, IM)
    basis_map: dict[str, pd.Series] = {}
    far_basis_map: dict[str, pd.Series] = {}
    for sym in ("IH", "IF", "IC", "IM"):
        fdf = provider.get_futures(sym)
        if not fdf.empty:
            far_div = fdf["far_expected_div_pts"] if "far_expected_div_pts" in fdf.columns and fdf["far_expected_div_pts"].notna().any() else fdf["expected_div_pts"]
            basis_map[sym] = compute_annualized_basis_pct(
                fdf["front_price"], fdf["spot_price"], fdf["front_dte"], fdf["expected_div_pts"]
            )
            far_basis_map[sym] = compute_annualized_basis_pct(
                fdf["far_price"], fdf["spot_price"], fdf["far_dte"], far_div
            )

    im_df = provider.get_futures("IM")
    im_basis = basis_map.get("IM", pd.Series(dtype=float))
    cur_im_b = float(im_basis.dropna().iloc[-1]) if not im_basis.dropna().empty else 0.0
    latest_all_basis = {
        k: round(float(v.dropna().iloc[-1]), 2) for k, v in basis_map.items() if not v.dropna().empty
    }

    # M2.09: CFFEX IH/IF/IC/IM Annualized Basis %
    if cur_im_b >= th["im_squeeze_premium_ann_pct"]:
        b_sig = SignalState.BULLISH_ENTRY
        b_txt = f"IM futures in annualized premium ({cur_im_b:+.2f}%); aggressive institutional bull squeeze."
    elif cur_im_b <= th["im_deep_discount_ann_pct"]:
        b_sig = SignalState.WARNING
        b_txt = f"IM futures in deep discount ({cur_im_b:+.2f}% ann.); heavy hedging/autocall pressure."
    else:
        b_sig = SignalState.NEUTRAL_HOLD
        b_txt = f"Annualized basis: " + ", ".join(f"{k}={v:+.2f}%" for k, v in latest_all_basis.items())
    r_basis = build_indicator_reading(
        indicator_id="M2.09",
        name="CFFEX IH/IF/IC/IM Annualized Basis",
        module="smart_money",
        series=im_basis,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=b_sig,
        interpretation=b_txt,
        extra={"contracts_ann_basis": latest_all_basis},
        sub_series=[
            {"key": "im", "label_zh": "IM基差", "label_en": "IM Basis", "unit": "%", "color": "#38bdf8", "series": basis_map.get("IM", pd.Series(dtype=float))},
            {"key": "ic", "label_zh": "IC基差", "label_en": "IC Basis", "unit": "%", "color": "#a78bfa", "series": basis_map.get("IC", pd.Series(dtype=float))},
            {"key": "if", "label_zh": "IF基差", "label_en": "IF Basis", "unit": "%", "color": "#f59e0b", "series": basis_map.get("IF", pd.Series(dtype=float))},
            {"key": "ih", "label_zh": "IH基差", "label_en": "IH Basis", "unit": "%", "color": "#10b981", "series": basis_map.get("IH", pd.Series(dtype=float))},
        ],
    )

    # M2.10: Term Structure Slope (Far Quarter - Front Month Annualized Basis in pp)
    far_im_s = far_basis_map.get("IM", pd.Series(dtype=float))
    front_im_s = basis_map.get("IM", pd.Series(dtype=float))
    slope_s = (
        compute_term_structure_slope(far_im_s, front_im_s)
        if not far_im_s.empty and not front_im_s.empty
        else pd.Series(dtype=float)
    )
    cur_slope = float(slope_s.dropna().iloc[-1]) if not slope_s.dropna().empty else 0.0
    cur_far_b = float(far_im_s.dropna().iloc[-1]) if not far_im_s.dropna().empty else 0.0
    d_front_1d = float(front_im_s.dropna().iloc[-1] - front_im_s.dropna().iloc[-2]) if len(front_im_s.dropna()) >= 2 else 0.0
    d_far_1d = float(far_im_s.dropna().iloc[-1] - far_im_s.dropna().iloc[-2]) if len(far_im_s.dropna()) >= 2 else 0.0
    raw_fc = im_df["front_contract"].iloc[-1] if (not im_df.empty and "front_contract" in im_df.columns) else None
    raw_farc = im_df["far_contract"].iloc[-1] if (not im_df.empty and "far_contract" in im_df.columns) else None
    front_ct = str(raw_fc).strip() if pd.notna(raw_fc) and str(raw_fc).strip() else "IM_Front"
    far_ct = str(raw_farc).strip() if pd.notna(raw_farc) and str(raw_farc).strip() else "IM_Far"
    front_dte_i = int(round(float(im_df["front_dte"].iloc[-1]))) if (not im_df.empty and "front_dte" in im_df.columns and pd.notna(im_df["front_dte"].iloc[-1])) else None
    far_dte_i = int(round(float(im_df["far_dte"].iloc[-1]))) if (not im_df.empty and "far_dte" in im_df.columns and pd.notna(im_df["far_dte"].iloc[-1])) else None

    if cur_slope <= -8.0 and d_far_1d < -0.5:
        sl_sig = SignalState.WARNING
    elif cur_slope >= 0.5 and cur_far_b > -6.0:
        sl_sig = SignalState.BULLISH_ENTRY
    else:
        sl_sig = SignalState.NEUTRAL_HOLD

    r_slope = build_indicator_reading(
        indicator_id="M2.10",
        name="Index Futures Term Structure Slope (Far - Front)",
        module="smart_money",
        series=slope_s,
        unit="pp",
        pct_window=win_pct,
        min_periods=min_p,
        signal=sl_sig,
        interpretation=(
            f"IM Far ({far_ct}: {cur_far_b:+.2f}%) minus Front ({front_ct}: {cur_im_b:+.2f}%) = {cur_slope:+.2f}pp "
            f"(1D Δ Front {d_front_1d:+.2f}pp, Far {d_far_1d:+.2f}pp)."
        ),
        extra={
            "front_contract": front_ct,
            "far_contract": far_ct,
            "front_dte": front_dte_i,
            "far_dte": far_dte_i,
            "front_ann_basis_pct": round(cur_im_b, 2),
            "far_ann_basis_pct": round(cur_far_b, 2),
            "front_1d_pp": round(d_front_1d, 2),
            "far_1d_pp": round(d_far_1d, 2),
        },
        sub_series=[
            {"key": "slope", "label_zh": "跨期斜率(远-当)", "label_en": "Slope (Far-Front)", "unit": "pp", "color": "#38bdf8", "series": slope_s},
            {"key": "far_basis", "label_zh": "远季IM基差", "label_en": "Far IM Basis", "unit": "%", "color": "#a78bfa", "series": far_im_s},
            {"key": "front_basis", "label_zh": "当月IM基差", "label_en": "Front IM Basis", "unit": "%", "color": "#f59e0b", "series": front_im_s},
        ],
    )

    # M2.11: OI x Price x Basis 3D Resonance State
    if not im_df.empty and not im_basis.empty:
        oi_raw = im_df["total_oi"].astype(float)
        if "front_contract" in im_df.columns:
            roll_mask = im_df["front_contract"].astype(str) != im_df["front_contract"].astype(str).shift(1)
            one_d_rat = (oi_raw / safe_denom(oi_raw.shift(1))).fillna(1.0)
            sym_jump = np.maximum(one_d_rat, 1.0 / safe_denom(one_d_rat)) > 1.50
            clean_rat = one_d_rat.where(~(roll_mask & sym_jump), 1.0).fillna(1.0)
            oi_clean = float(oi_raw.dropna().iloc[0]) * clean_rat.cumprod() if not oi_raw.dropna().empty else oi_raw
        else:
            oi_clean = oi_raw
        res_states = classify_oi_price_basis_resonance(im_df["spot_price"], oi_clean, im_basis)
        cur_state_str = str(res_states.iloc[-1])
        oi_chg_5d = 100.0 * (oi_clean / safe_denom(oi_clean.shift(5)) - 1.0)
        px_chg_5d = 100.0 * (im_df["spot_price"].astype(float) / safe_denom(im_df["spot_price"].astype(float).shift(5)) - 1.0)
    else:
        cur_state_str = "neutral_equilibrium"
        oi_chg_5d = pd.Series(dtype=float)
        px_chg_5d = pd.Series(dtype=float)

    if cur_state_str in {"short_covering_bottom", "bullish_long_build"}:
        oi_sig = SignalState.BULLISH_ENTRY
        oi_txt = f"IM 3D state '{cur_state_str}': short covering / fresh long build confirms upside."
    elif cur_state_str == "panic_short_build":
        oi_sig = SignalState.BEARISH_EXIT
        oi_txt = "IM 3D state 'panic_short_build': falling price + surging OI + widening discount; selloff unfinished."
    else:
        oi_sig = SignalState.NEUTRAL_HOLD
        oi_txt = f"IM 3D OI-Price-Basis state: {cur_state_str}."
    r_oi = build_indicator_reading(
        indicator_id="M2.11",
        name="Futures OI x Price x Basis 3D Resonance",
        module="smart_money",
        series=oi_chg_5d,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=oi_sig,
        interpretation=oi_txt,
        extra={"resonance_state": cur_state_str},
        sub_series=[
            {"key": "oi_5d", "label_zh": "IM 5日持仓变动", "label_en": "IM 5D OI Chg", "unit": "%", "color": "#38bdf8", "series": oi_chg_5d},
            {"key": "price_5d", "label_zh": "现货5日涨跌", "label_en": "Spot 5D Ret", "unit": "%", "color": "#f59e0b", "series": px_chg_5d},
            {"key": "im_basis", "label_zh": "IM年化基差", "label_en": "IM Ann. Basis", "unit": "%", "color": "#a78bfa", "series": im_basis},
        ],
    )

    # M2.12: Top-20 Member Net Short Ratio & Vol/OI Speculation
    if not im_df.empty:
        nsr_s = compute_net_short_ratio(im_df["top20_long"], im_df["top20_short"], im_df["total_oi"])
        spec_s = im_df["volume"] / safe_denom(im_df["total_oi"])
        cur_spec = float(spec_s.dropna().iloc[-1]) if not spec_s.dropna().empty else 0.8
    else:
        nsr_s = pd.Series(dtype=float)
        cur_spec = 0.8
    r_nsr_tmp = build_indicator_reading(
        indicator_id="M2.12", name="NSR", module="smart_money", series=nsr_s, unit="%", pct_window=win_pct, min_periods=min_p
    )
    nsr_pct = 50.0 if r_nsr_tmp.percentile_3y is None else float(r_nsr_tmp.percentile_3y)
    nsr_d5 = 0.0 if r_nsr_tmp.delta_5d is None else float(r_nsr_tmp.delta_5d)
    if nsr_pct >= th["net_short_extreme_pct"] and nsr_d5 < 0.0:
        ns_sig = SignalState.BULLISH_ENTRY
        ns_txt = f"Top-20 member seat net short ({nsr_pct:.0f}th pct) rolling over downward; short-seat concentration easing."
    elif cur_spec >= th["speculation_vol_oi_warn"]:
        ns_sig = SignalState.WARNING
        ns_txt = f"High intraday churn (Vol/OI = {cur_spec:.2f}x, seat net short {nsr_pct:.0f}th pct); inflection volatility."
    else:
        ns_sig = SignalState.NEUTRAL_HOLD
        ns_txt = f"Top-20 member seat net short at {nsr_pct:.0f}th pct, Vol/OI speculation ratio {cur_spec:.2f}x."
    r_nsr = build_indicator_reading(
        indicator_id="M2.12",
        name="Top-20 Member Seat Net Short Ratio & Vol/OI",
        module="smart_money",
        series=nsr_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=ns_sig,
        interpretation=ns_txt,
        extra={"vol_oi_ratio": round(cur_spec, 2)},
        allow_static_signal=True,
        sub_series=[
            {"key": "nsr", "label_zh": "前20净空比", "label_en": "Net Short %", "unit": "%", "color": "#38bdf8", "series": nsr_s},
            {"key": "spec", "label_zh": "投机度Vol/OI", "label_en": "Vol/OI", "unit": "x", "color": "#f59e0b", "series": spec_s if not im_df.empty else pd.Series(dtype=float), "axis_mode": "pivot_anchored", "pivot": 1.0, "min_span": 0.5},
        ],
    )

    # M2.13: Stock-Bond Correlation (CSI300 vs 30Y TL) & Yield Curve Regime (CN30Y - CN10Y)
    csi300 = provider.get_asset_bars("000300.SH", price_mode="adj_bwd")
    tl_df = provider.get_futures("TL")
    ts_df = provider.get_futures("TS")
    cn10_mac = provider.get_macro_aligned("CN10Y")["value"]
    cn30_mac = provider.get_macro_aligned("CN30Y")["value"]
    is_double_kill = False
    curve_regime = "Neutral"
    if not csi300.empty and not tl_df.empty:
        eq_ret = csi300["close"].pct_change()
        tl_close = tl_df["front_price"].reindex(csi300.index).ffill()
        tl_ret = tl_close.pct_change()
        corr_win = cfg.windows.get("corr_window", 40)
        sb_corr = eq_ret.rolling(corr_win, min_periods=20).corr(tl_ret)
        cur_corr = float(sb_corr.dropna().iloc[-1]) if not sb_corr.dropna().empty else 0.0
        eq_10d = float(csi300["close"].iloc[-1] / csi300["close"].iloc[-11] - 1.0) if len(csi300) >= 11 else 0.0
        tl_10d = float(tl_close.iloc[-1] / tl_close.iloc[-11] - 1.0) if len(tl_close) >= 11 else 0.0
        is_double_kill = bool(cur_corr >= th["stock_bond_pos_corr"] and eq_10d < -0.025 and tl_10d < -0.004)

        cn10_c = cn10_mac.dropna()
        cn30_c = cn30_mac.dropna()
        if len(cn10_c) >= 11 and len(cn30_c) >= 11:
            d10 = float(cn10_c.iloc[-1] - cn10_c.iloc[-11])
            d30 = float(cn30_c.iloc[-1] - cn30_c.iloc[-11])
            d_slope = d30 - d10
            if d_slope >= 0.03 and d30 > 0.02:
                curve_regime = "Bear Steepening (Reflation)"
            elif d_slope >= 0.03 and d10 < -0.02:
                curve_regime = "Bull Steepening (Monetary Easing)"
            elif d_slope <= -0.03 and d30 < -0.02:
                curve_regime = "Bull Flattening (Asset Famine / Bond Huddle)"
            elif d_slope <= -0.03 and d10 > 0.02:
                curve_regime = "Bear Flattening (Liquidity Tightening)"
            else:
                curve_regime = "Neutral Curve"
        elif not ts_df.empty:
            ts_close = ts_df["front_price"].reindex(csi300.index).ffill()
            ts_10d = float(ts_close.iloc[-1] / ts_close.iloc[-11] - 1.0) if len(ts_close) >= 11 else 0.0
            # Approximate modified duration normalization (TL ~18y vs TS ~1.9y) when macro yields unavailable
            d30_est = -tl_10d / 0.18
            d2_est = -ts_10d / 0.019
            curve_regime = (
                "Bear Steepening (Reflation)"
                if (d30_est - d2_est) >= 0.03 and d30_est > 0.02
                else "Bull Flattening (Asset Famine / Bond Huddle)"
                if (d30_est - d2_est) <= -0.03 and d30_est < -0.02
                else "Neutral Curve"
            )
    else:
        sb_corr = pd.Series(dtype=float)
        cur_corr = 0.0

    if is_double_kill:
        sb_sig = SignalState.BEARISH_EXIT
        sb_txt = f"SYSTEMIC DOUBLE-KILL ALERT: Stocks & 30Y Treasury falling together (corr {cur_corr:+.2f}); cut risk!"
    elif cur_corr <= th["stock_bond_neg_corr"] and "Reflation" in curve_regime:
        sb_sig = SignalState.BULLISH_ENTRY
        sb_txt = f"Healthy stock-bond seesaw (corr {cur_corr:+.2f}) with {curve_regime}; macro tailwind for equities."
    else:
        sb_sig = SignalState.NEUTRAL_HOLD
        sb_txt = f"CSI300-TL 40D correlation {cur_corr:+.2f}; bond curve in {curve_regime}."
    slope_30_10 = (
        (cn30_mac - cn10_mac.reindex(cn30_mac.index).ffill()) * 100.0
        if not cn30_mac.dropna().empty and not cn10_mac.dropna().empty
        else pd.Series(dtype=float)
    )
    r_sb = build_indicator_reading(
        indicator_id="M2.13",
        name="Stock-Bond Correlation (CSI300 vs 30Y TL) & Curve",
        module="smart_money",
        series=sb_corr,
        unit="corr",
        pct_window=win_pct,
        min_periods=min_p,
        signal=sb_sig,
        interpretation=sb_txt,
        extra={"is_double_kill": is_double_kill, "curve_regime": curve_regime},
        sub_series=[
            {"key": "sb_corr", "label_zh": "股债40D相关性", "label_en": "Stock-Bond Corr", "unit": "corr", "color": "#38bdf8", "series": sb_corr},
            {"key": "curve_bp", "label_zh": "30Y-10Y利差(bp)", "label_en": "30Y-10Y (bp)", "unit": "bp", "color": "#f59e0b", "series": slope_30_10, "min_span": 15.0},
        ],
    )

    # M2.14: Commodity Macro (Industrial/Gold Ratio, Backwardation %, HC/RB)
    nhci_df = provider.get_futures("NHCI")
    au_df = provider.get_futures("AU")
    hc_df = provider.get_futures("HC")
    rb_df = provider.get_futures("RB")
    back_pct_s = provider.get_industrial_backwardation_pct()
    if not nhci_df.empty and not au_df.empty:
        ind_gold = nhci_df["front_price"] / safe_denom(au_df["front_price"].reindex(nhci_df.index).ffill())
    else:
        ind_gold = pd.Series(dtype=float)
    hc_rb = (
        float(hc_df["front_price"].iloc[-1] / rb_df["front_price"].iloc[-1])
        if not hc_df.empty and not rb_df.empty
        else 1.05
    )
    cur_back = float(back_pct_s.iloc[-1]) if not back_pct_s.empty else 50.0
    ind_up = len(ind_gold) >= 21 and float(ind_gold.iloc[-1]) > float(ind_gold.iloc[-21])
    cm_sig = (
        SignalState.BULLISH_ENTRY
        if cur_back >= th["commodity_back_bullish_pct"] and ind_up
        else SignalState.WARNING
        if cur_back < 30.0 and not ind_up
        else SignalState.NEUTRAL_HOLD
    )
    hc_rb_s = (
        hc_df["front_price"] / safe_denom(rb_df["front_price"].reindex(hc_df.index).ffill())
        if not hc_df.empty and not rb_df.empty
        else pd.Series(dtype=float)
    )
    r_comm = build_indicator_reading(
        indicator_id="M2.14",
        name="Industrial/Gold Ratio, Backwardation % & HC/RB",
        module="smart_money",
        series=ind_gold,
        unit="ratio",
        pct_window=win_pct,
        min_periods=min_p,
        signal=cm_sig,
        interpretation=f"Industrial backwardation {cur_back:.0f}%, HC/RB manufacturing-vs-property ratio {hc_rb:.3f}.",
        extra={"backwardation_pct": round(cur_back, 1), "hc_rb_ratio": round(hc_rb, 3)},
        sub_series=[
            {"key": "ind_gold", "label_zh": "工业品/沪金比", "label_en": "Ind/Gold", "unit": "ratio", "color": "#38bdf8", "series": ind_gold},
            {"key": "back_pct", "label_zh": "近月升水占比", "label_en": "Backwardation %", "unit": "%", "color": "#f59e0b", "series": back_pct_s, "axis_mode": "bounded_pct", "min_span": 30.0, "hard_min": 0.0, "hard_max": 100.0},
            {"key": "hc_rb", "label_zh": "热卷/螺纹比", "label_en": "HC/RB", "unit": "ratio", "color": "#10b981", "series": hc_rb_s, "min_span": 0.08},
        ],
    )

    # M2.15: CSI300 ETF Front-Month ATM IV, PCR & 25D Skew
    opt_300 = provider.get_options("510300.SH")
    ivix_s = opt_300["ivix"] if not opt_300.empty else pd.Series(dtype=float)
    pcr_300_s = opt_300["volume_pcr"] if not opt_300.empty and "volume_pcr" in opt_300.columns else pd.Series(dtype=float)
    skew_300_s = opt_300["skew_25d"] if not opt_300.empty and "skew_25d" in opt_300.columns else pd.Series(dtype=float)
    cur_iv = float(ivix_s.dropna().iloc[-1]) if not ivix_s.dropna().empty else 18.0
    cur_pcr = float(pcr_300_s.dropna().iloc[-1]) if not pcr_300_s.dropna().empty else 0.9
    cur_skew = float(skew_300_s.dropna().iloc[-1]) if not skew_300_s.dropna().empty else 0.0
    if cur_iv > 26.0 and cur_pcr > 1.25 and cur_skew < -3.0:
        opt_sig = SignalState.BULLISH_ENTRY
        opt_txt = f"Put protection surge (Front ATM IV {cur_iv:.1f}%, PCR {cur_pcr:.2f}, Skew {cur_skew:+.1f}); contrarian fear zone."
    elif cur_iv > 26.0 and cur_skew > 7.5:
        opt_sig = SignalState.WARNING
        opt_txt = f"Call-buying heat elevated (Front ATM IV {cur_iv:.1f}%, Call Skew {cur_skew:+.1f}); upside crowding warning."
    else:
        opt_sig = SignalState.NEUTRAL_HOLD
        opt_txt = f"CSI300 ETF Front-Month ATM IV {cur_iv:.1f}%, Vol PCR {cur_pcr:.2f}, 25D Skew {cur_skew:+.1f}."
    r_opt = build_indicator_reading(
        indicator_id="M2.15",
        name="CSI300 ETF Front-Month ATM IV, PCR & Skew",
        module="smart_money",
        series=ivix_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=opt_sig,
        interpretation=opt_txt,
        extra={"volume_pcr": round(cur_pcr, 2), "skew_25d": round(cur_skew, 2)},
        allow_static_signal=True,
        sub_series=[
            {"key": "ivix", "label_zh": "隐波iVIX", "label_en": "ATM iVIX", "unit": "%", "color": "#38bdf8", "series": ivix_s},
            {"key": "pcr", "label_zh": "成交PCR", "label_en": "Vol PCR", "unit": "x", "color": "#f59e0b", "series": pcr_300_s, "axis_mode": "pivot_anchored", "pivot": 1.0, "min_span": 0.4},
            {"key": "skew", "label_zh": "25D偏度", "label_en": "25D Skew", "unit": "%", "color": "#a78bfa", "series": skew_300_s, "axis_mode": "zero_centered", "min_span": 6.0},
        ],
    )

    # M2.16: Offshore Lead Compass (5D Composite Return of HKEX HSTECH & SGX A50 + USD/CNH)
    a50_s = provider.get_macro_aligned("A50")["value"]
    hstech_s = provider.get_macro_aligned("HSTECH")["value"]
    cnh_s = provider.get_macro_aligned("USDCNH")["value"]
    hstech_5d_s = 100.0 * hstech_s.pct_change(5) if not hstech_s.empty else pd.Series(dtype=float)
    a50_5d_s = 100.0 * a50_s.pct_change(5) if not a50_s.empty else pd.Series(dtype=float)
    if not hstech_5d_s.dropna().empty and not a50_5d_s.dropna().empty:
        off_comp_s = 0.60 * hstech_5d_s + 0.40 * a50_5d_s.reindex(hstech_5d_s.index).ffill().fillna(0.0)
    elif not hstech_5d_s.dropna().empty:
        off_comp_s = hstech_5d_s
    else:
        off_comp_s = a50_5d_s
    hstech_5d = float(hstech_5d_s.dropna().iloc[-1]) if not hstech_5d_s.dropna().empty else 0.0
    a50_5d = float(a50_5d_s.dropna().iloc[-1]) if not a50_5d_s.dropna().empty else 0.0
    cur_off_5d = float(off_comp_s.dropna().iloc[-1]) if not off_comp_s.dropna().empty else 0.0
    cnh_cur = float(cnh_s.dropna().iloc[-1]) if not cnh_s.dropna().empty else 7.20
    off_sig = SignalState.BULLISH_ENTRY if cur_off_5d > 2.2 else SignalState.WARNING if cur_off_5d < -3.0 else SignalState.NEUTRAL_HOLD
    r_off = build_indicator_reading(
        indicator_id="M2.16",
        name="Offshore 5D Lead Composite (HSTECH + A50 & USD/CNH)",
        module="smart_money",
        series=off_comp_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=off_sig,
        interpretation=f"Offshore 5D composite {cur_off_5d:+.2f}% (HSTECH {hstech_5d:+.1f}%, A50 {a50_5d:+.1f}%), USD/CNH {cnh_cur:.3f}.",
        extra={"hstech_5d_pct": round(hstech_5d, 2), "a50_5d_pct": round(a50_5d, 2), "usdcnh": round(cnh_cur, 4)},
        allow_static_signal=True,
        sub_series=[
            {"key": "comp", "label_zh": "外盘5日合成", "label_en": "Offshore 5D", "unit": "%", "color": "#38bdf8", "series": off_comp_s},
            {"key": "hstech5d", "label_zh": "恒科5日%", "label_en": "HSTECH 5D", "unit": "%", "color": "#f59e0b", "series": hstech_5d_s},
            {"key": "a50_5d", "label_zh": "A50 5日%", "label_en": "A50 5D", "unit": "%", "color": "#10b981", "series": a50_5d_s},
        ],
    )

    # M2.17: China-US 10Y Yield Spread (CN10Y - Causal US10Y) & Global Discount Rate Anchor
    cn10y_s = provider.get_macro_aligned("CN10Y")["value"]
    us10y_s = provider.get_macro_aligned("US10Y")["value"]
    if not cn10y_s.dropna().empty and not us10y_s.dropna().empty:
        cn_us_spread = cn10y_s - us10y_s.reindex(cn10y_s.index).ffill()
        cur_us10 = float(us10y_s.dropna().iloc[-1])
        us10_20d_chg = float(us10y_s.dropna().iloc[-1] - us10y_s.dropna().iloc[-21]) if len(us10y_s.dropna()) >= 21 else 0.0
    else:
        cn_us_spread = pd.Series(dtype=float)
        cur_us10 = 4.25
        us10_20d_chg = 0.0
    if cur_us10 >= 4.55 and us10_20d_chg > 0.20:
        sp_us_sig = SignalState.WARNING
        sp_us_txt = f"US10Y surging ({cur_us10:.2f}%, 20D {us10_20d_chg:+.2f}%): global discount rate headwind for growth/FX."
    elif us10_20d_chg < -0.20:
        sp_us_sig = SignalState.BULLISH_ENTRY
        sp_us_txt = f"US10Y easing ({cur_us10:.2f}%, 20D {us10_20d_chg:+.2f}%): external liquidity tailwind for A/H tech."
    else:
        sp_us_sig = SignalState.NEUTRAL_HOLD
        sp_us_txt = f"Causal US10Y at {cur_us10:.2f}% (CN10Y-US10Y spread {float(cn_us_spread.dropna().iloc[-1]) if not cn_us_spread.dropna().empty else -2.2:+.2f}%)."
    r_cn_us = build_indicator_reading(
        indicator_id="M2.17",
        name="China-US 10Y Yield Spread (CN10Y - US10Y)",
        module="smart_money",
        series=cn_us_spread,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=sp_us_sig,
        interpretation=sp_us_txt,
        extra={"us10y_pct": round(cur_us10, 2), "us10y_20d_change_pct": round(us10_20d_chg, 2)},
        sub_series=[
            {"key": "spread", "label_zh": "中美10Y利差", "label_en": "CN-US Spread", "unit": "%", "color": "#38bdf8", "series": cn_us_spread},
            {"key": "cn10y", "label_zh": "中债10Y", "label_en": "CN10Y", "unit": "%", "color": "#10b981", "series": cn10y_s},
            {"key": "us10y", "label_zh": "美债10Y", "label_en": "US10Y", "unit": "%", "color": "#f43f5e", "series": us10y_s},
        ],
    )

    readings = (r_basis, r_slope, r_oi, r_nsr, r_sb, r_comm, r_opt, r_off, r_cn_us)
    oi_score = 80.0 if oi_sig == SignalState.BULLISH_ENTRY else 15.0 if oi_sig == SignalState.BEARISH_EXIT else 52.0
    sb_score = 10.0 if is_double_kill else 75.0 if sb_sig == SignalState.BULLISH_ENTRY else 55.0

    score, state = aggregate_weighted_scores(
        [
            (to_polarity_score_0_100(r_basis.percentile_3y, higher_is_bullish=True), 1.4),
            (to_polarity_score_0_100(r_slope.percentile_3y, higher_is_bullish=True), 0.8),
            (oi_score, 2.0),
            (to_polarity_score_0_100(r_nsr.percentile_3y, higher_is_bullish=False), 1.0),
            (sb_score, 2.4),
            (to_polarity_score_0_100(r_comm.percentile_3y, higher_is_bullish=True), 1.2),
            (score_opt := (75.0 if opt_sig == SignalState.BULLISH_ENTRY else 30.0 if opt_sig == SignalState.WARNING else 52.0), 0.9),
            (to_polarity_score_0_100(r_off.percentile_3y, higher_is_bullish=True), 1.0),
            (to_polarity_score_0_100(r_cn_us.percentile_3y, higher_is_bullish=True), 0.9),
        ],
        exit_override=(is_double_kill or oi_sig == SignalState.BEARISH_EXIT),
    )

    ih_b = latest_all_basis.get("IH", 0.0)
    im_b = latest_all_basis.get("IM", 0.0)
    ih_im_basis_s = (
        basis_map["IH"] - basis_map["IM"].reindex(basis_map["IH"].index).ffill()
        if "IH" in basis_map and "IM" in basis_map and not basis_map["IH"].empty and not basis_map["IM"].empty
        else pd.Series(dtype=float)
    )
    meta = {
        "is_double_kill": is_double_kill,
        "curve_regime": curve_regime,
        "oi_resonance_state": cur_state_str,
        "ih_im_basis_spread": round(ih_b - im_b, 2),
        "ih_im_basis_series": ih_im_basis_s,
        "tl_10d_up": bool(not tl_df.empty and len(tl_df) >= 11 and float(tl_df["front_price"].iloc[-1]) > float(tl_df["front_price"].iloc[-11])),
    }
    summary = (
        f"Smart Money Score {score:.1f}/100 ({state.value}): "
        f"IM Basis {cur_im_b:+.2f}%, OI State '{cur_state_str}', Double-Kill={is_double_kill}."
        if score is not None
        else "Smart Money indicators in warmup."
    )
    return (
        ScoreCard(
            card_id="smart_money",
            title="Module 2: Futures & Options Smart Money Radar",
            score=score,
            state=state,
            summary=summary,
            readings=readings,
        ),
        meta,
    )
