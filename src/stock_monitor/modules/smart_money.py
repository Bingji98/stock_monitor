"""Module 2: Options & Futures Smart Money Radar (M2.09 - M2.18).

Balanced 10-indicator derivatives & cross-asset smart-money architecture:
  - Index Futures Core (3): M2.09 Basis, M2.10 Term Slope, M2.11 OI x Price x Basis & Top-20 Seat Net Short
  - Options Smart-Money Suite (4):
      M2.12 CSI 300 Options (IO/510300) ATM iVIX, OI PCR, Vol PCR & 25D Skew
      M2.13 CSI 1000 Options (MO/000852) ATM IV, OI PCR, Vol PCR & 25D Skew
      M2.14 Option Volatility Risk Premium VRP (IV - RV20 across CSI 300 & CSI 1000)
      M2.15 Cross-Index Option IV Scissors & Skew Divergence (MO - IO)
  - Cross-Asset & Offshore Macro (3): M2.16 Stock-Bond Double-Kill, M2.17 Offshore Lead, M2.18 CN-US 10Y Spread
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from stock_monitor.config import AppConfig
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.signals import IndicatorReading, ScoreCard
from stock_monitor.factors.scoring import (
    aggregate_weighted_scores,
    build_indicator_reading,
    compute_series_stats,
)
from stock_monitor.operators.derivatives import (
    classify_oi_price_basis_resonance,
    compute_annualized_basis_pct,
    compute_net_short_ratio,
    compute_realized_volatility_pct,
    compute_roll_adjusted_futures_close,
    compute_roll_safe_futures_returns,
    compute_term_structure_slope,
    compute_volatility_risk_premium,
)
from stock_monitor.operators.normalization import safe_denom, to_polarity_score_0_100
from stock_monitor.operators.trend import compute_sma


def _last_finite(s: pd.Series, default: float) -> float:
    c = s.dropna() if not s.empty else pd.Series(dtype=float)
    return float(c.iloc[-1]) if not c.empty else default


def _build_option_surface_card(
    *,
    indicator_id: str, name: str, prefix_zh: str, prefix_en: str,
    opt_df: pd.DataFrame, win_pct: int, min_p: int,
    fear_iv_th: float, fear_pcr_th: float, fear_skew_th: float,
    fomo_iv_th: float, fomo_skew_th: float, high_iv_warn_th: float, pcr_pivot: float,
    cfg: AppConfig | None = None,
) -> tuple[IndicatorReading, SignalState, pd.Series, pd.Series, pd.Series, pd.Series]:
    """Build a standardized 4-curve Option Surface card (ATM IV, OI PCR, Vol PCR, 25D Skew)."""
    iv_s = opt_df["ivix"].astype(float) if (not opt_df.empty and "ivix" in opt_df.columns) else pd.Series(dtype=float)
    oi_pcr_s = opt_df["oi_pcr"].astype(float) if (not opt_df.empty and "oi_pcr" in opt_df.columns) else pd.Series(dtype=float)
    vol_pcr_s = opt_df["volume_pcr"].astype(float) if (not opt_df.empty and "volume_pcr" in opt_df.columns) else pd.Series(dtype=float)
    skew_s = opt_df["skew_25d"].astype(float) if (not opt_df.empty and "skew_25d" in opt_df.columns) else pd.Series(dtype=float)

    cur_iv, cur_oi_pcr = _last_finite(iv_s, fear_iv_th * 0.7), _last_finite(oi_pcr_s, pcr_pivot)
    cur_vol_pcr, cur_skew = _last_finite(vol_pcr_s, pcr_pivot), _last_finite(skew_s, -2.0)

    if cur_iv >= fomo_iv_th and cur_skew >= fomo_skew_th:
        sig = SignalState.WARNING
        txt = f"{prefix_en} Call-FOMO heat (IV {cur_iv:.1f}%, 25D Skew {cur_skew:+.2f}pp, OI PCR {cur_oi_pcr:.2f}x); upside call speculation crowded."
    elif cur_iv >= fear_iv_th and (cur_oi_pcr >= fear_pcr_th or cur_vol_pcr >= fear_pcr_th) and cur_skew <= fear_skew_th:
        sig = SignalState.BULLISH_ENTRY
        txt = f"{prefix_en} Put-protection climax (IV {cur_iv:.1f}%, OI PCR {cur_oi_pcr:.2f}x, Vol PCR {cur_vol_pcr:.2f}x, Skew {cur_skew:+.2f}pp); contrarian fear zone."
    elif cur_iv >= high_iv_warn_th:
        sig = SignalState.WARNING
        txt = f"{prefix_en} Implied vol elevated ({cur_iv:.1f}%, Skew {cur_skew:+.2f}pp); tail turbulence active."
    else:
        sig = SignalState.NEUTRAL_HOLD
        txt = f"{prefix_en} ATM IV {cur_iv:.1f}%, OI PCR {cur_oi_pcr:.2f}x, Vol PCR {cur_vol_pcr:.2f}x, 25D Skew {cur_skew:+.2f}pp."

    iv_lbl_zh = "隐波iVIX" if indicator_id == "M2.12" else f"{prefix_zh}隐波"
    oi_lbl_zh = "持仓PCR" if indicator_id == "M2.12" else f"{prefix_zh}持仓PCR"
    vol_lbl_zh = "成交PCR" if indicator_id == "M2.12" else f"{prefix_zh}成交PCR"
    sk_lbl_zh = "25D偏度" if indicator_id == "M2.12" else f"{prefix_zh} 25D偏度"

    reading = build_indicator_reading(
        indicator_id=indicator_id, name=name, module="smart_money", series=iv_s, unit="%",
        pct_window=win_pct, min_periods=min_p, signal=sig, interpretation=txt,
        extra={
            "oi_pcr": round(cur_oi_pcr, 3), "volume_pcr": round(cur_vol_pcr, 3),
            "skew_25d": round(cur_skew, 2), "flow_to_wall_ratio": round(cur_vol_pcr / max(cur_oi_pcr, 0.1), 2),
        },
        allow_static_signal=True,
        sub_series=[
            {"key": "ivix", "label_zh": iv_lbl_zh, "label_en": f"{prefix_en} IV", "unit": "%", "color": "#38bdf8", "series": iv_s},
            {"key": "oi_pcr", "label_zh": oi_lbl_zh, "label_en": "OI PCR", "unit": "x", "color": "#10b981", "series": oi_pcr_s, "axis_mode": "pivot_anchored", "pivot": pcr_pivot, "min_span": 0.35},
            {"key": "pcr", "label_zh": vol_lbl_zh, "label_en": "Vol PCR", "unit": "x", "color": "#f59e0b", "series": vol_pcr_s, "axis_mode": "pivot_anchored", "pivot": pcr_pivot, "min_span": 0.35},
            {"key": "skew", "label_zh": sk_lbl_zh, "label_en": "25D Skew", "unit": "pp", "color": "#a78bfa", "series": skew_s, "axis_mode": "zero_centered", "min_span": 6.0},
        ],
        cfg=cfg,
    )
    return reading, sig, iv_s, oi_pcr_s, vol_pcr_s, skew_s


def evaluate_smart_money_module(
    provider: MarketDataProvider,
    cfg: AppConfig,
) -> tuple[ScoreCard, dict[str, Any]]:
    """Evaluate all 10 Options & Futures Smart Money indicators (M2.09 - M2.18)."""
    win_pct = cfg.windows.get("percentile_lookback", 750)
    min_p = cfg.windows.get("min_percentile_periods", 60)
    th = cfg.thresholds["smart_money"]

    # --- 1. Index Futures Streamlined Core (M2.09 - M2.11) ---
    basis_map: dict[str, pd.Series] = {}
    far_basis_map: dict[str, pd.Series] = {}
    for sym in ("IH", "IF", "IC", "IM"):
        fdf = provider.get_futures(sym)
        if not fdf.empty:
            far_div = (
                fdf["far_expected_div_pts"]
                if "far_expected_div_pts" in fdf.columns and fdf["far_expected_div_pts"].notna().any()
                else fdf["expected_div_pts"]
            )
            basis_map[sym] = compute_annualized_basis_pct(
                fdf["front_price"], fdf["spot_price"], fdf["front_dte"], fdf["expected_div_pts"]
            )
            far_basis_map[sym] = compute_annualized_basis_pct(
                fdf["far_price"], fdf["spot_price"], fdf["far_dte"], far_div
            )

    im_df = provider.get_futures("IM")
    im_basis = basis_map.get("IM", pd.Series(dtype=float))
    cur_im_b = _last_finite(im_basis, 0.0)
    latest_all_basis = {
        k: round(float(v.dropna().iloc[-1]), 2) for k, v in basis_map.items() if not v.dropna().empty
    }

    # M2.09: CFFEX IH/IF/IC/IM Dividend-Adjusted Annualized Basis %
    if cur_im_b >= th["im_squeeze_premium_ann_pct"]:
        b_sig = SignalState.BULLISH_ENTRY
        b_txt = f"IM futures in annualized premium ({cur_im_b:+.2f}%); aggressive institutional bull squeeze."
    elif cur_im_b <= th["im_deep_discount_ann_pct"]:
        b_sig = SignalState.WARNING
        b_txt = f"IM futures in deep discount ({cur_im_b:+.2f}% ann.); heavy hedging/autocall pressure."
    else:
        b_sig = SignalState.NEUTRAL_HOLD
        b_txt = "Annualized basis: " + ", ".join(f"{k}={v:+.2f}%" for k, v in latest_all_basis.items())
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
        cfg=cfg,
    )

    # M2.10: Term Structure Slope (Far Quarter - Front Month Annualized Basis in pp)
    far_im_s = far_basis_map.get("IM", pd.Series(dtype=float))
    front_im_s = basis_map.get("IM", pd.Series(dtype=float))
    slope_s = (
        compute_term_structure_slope(far_im_s, front_im_s)
        if not far_im_s.empty and not front_im_s.empty
        else pd.Series(dtype=float)
    )
    cur_slope = _last_finite(slope_s, 0.0)
    cur_far_b = _last_finite(far_im_s, 0.0)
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
        cfg=cfg,
    )

    # M2.11: Unified Futures Positioning — OI x Price x Basis Resonance & Top-20 Seat Net Short / Vol-OI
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
        px_chg_5d_val = float(100.0 * (im_df["spot_price"].astype(float).iloc[-1] / max(float(im_df["spot_price"].astype(float).iloc[-6]), 1e-6) - 1.0)) if len(im_df) >= 6 else 0.0
        nsr_s = compute_net_short_ratio(im_df["top20_long"], im_df["top20_short"], im_df["total_oi"])
        spec_s = im_df["volume"] / safe_denom(im_df["total_oi"])
    else:
        cur_state_str = "neutral_equilibrium"
        oi_chg_5d = pd.Series(dtype=float)
        px_chg_5d_val = 0.0
        nsr_s = pd.Series(dtype=float)
        spec_s = pd.Series(dtype=float)

    cur_spec = _last_finite(spec_s, 0.8)
    _, nsr_pct_raw, nsr_d5_raw = compute_series_stats(nsr_s, pct_window=win_pct, min_periods=min_p)
    nsr_pct = 50.0 if nsr_pct_raw is None else float(nsr_pct_raw)
    nsr_d5 = 0.0 if nsr_d5_raw is None else float(nsr_d5_raw)

    if cur_state_str == "panic_short_build":
        oi_sig = SignalState.BEARISH_EXIT
        oi_txt = "IM 3D state 'panic_short_build': falling price + surging OI + widening discount; selloff unfinished."
    elif cur_state_str in {"short_covering_bottom", "bullish_long_build"} or (nsr_pct >= th["net_short_extreme_pct"] and nsr_d5 < 0.0):
        oi_sig = SignalState.BULLISH_ENTRY
        oi_txt = f"IM 3D '{cur_state_str}', Top-20 net short {nsr_pct:.0f}th pct (5D {nsr_d5:+.2f}pp); short-covering / long build."
    elif cur_spec >= th["speculation_vol_oi_warn"]:
        oi_sig = SignalState.WARNING
        oi_txt = f"High intraday futures churn (Vol/OI {cur_spec:.2f}x, Top-20 net short {nsr_pct:.0f}th pct)."
    else:
        oi_sig = SignalState.NEUTRAL_HOLD
        oi_txt = f"IM 3D '{cur_state_str}', Top-20 net short {nsr_pct:.0f}th pct, Vol/OI {cur_spec:.2f}x."

    r_oi = build_indicator_reading(
        indicator_id="M2.11",
        name="Futures OI-Price-Basis Resonance & Top-20 Net Short",
        module="smart_money",
        series=oi_chg_5d,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=oi_sig,
        interpretation=oi_txt,
        extra={
            "resonance_state": cur_state_str,
            "spot_5d_pct": round(px_chg_5d_val, 2),
            "net_short_pct_3y": round(nsr_pct, 1),
            "vol_oi_ratio": round(cur_spec, 2),
        },
        allow_static_signal=True,
        sub_series=[
            {"key": "oi_5d", "label_zh": "IM 5日持仓变动", "label_en": "IM 5D OI Chg", "unit": "%", "color": "#38bdf8", "series": oi_chg_5d},
            {"key": "nsr", "label_zh": "前20席位净空比", "label_en": "Top20 Net Short", "unit": "%", "color": "#a78bfa", "series": nsr_s},
            {"key": "spec", "label_zh": "投机度Vol/OI", "label_en": "Vol/OI", "unit": "x", "color": "#f59e0b", "series": spec_s, "axis_mode": "pivot_anchored", "pivot": 1.0, "min_span": 0.5},
        ],
        cfg=cfg,
    )

    # --- 2. Four-Pillar Options Smart-Money Suite (M2.12 - M2.15) ---
    opt_300 = provider.get_options("510300.SH")
    opt_1000 = provider.get_options("000852.SH")
    csi300 = provider.get_asset_bars("000300.SH", price_mode="adj_bwd")
    csi1000 = provider.get_asset_bars("000852.SH", price_mode="adj_bwd")

    # M2.12: CSI 300 Options (IO / 510300) ATM iVIX, OI PCR, Vol PCR & 25D Skew
    r_opt_300, opt300_sig, io_iv_s, io_oipcr_s, _io_vpcr_s, io_skew_s = _build_option_surface_card(
        indicator_id="M2.12",
        name="CSI 300 Options (IO/510300) ATM iVIX, OI/Vol PCR & 25D Skew",
        prefix_zh="沪深300",
        prefix_en="CSI300 IO",
        opt_df=opt_300,
        win_pct=win_pct,
        min_p=min_p,
        fear_iv_th=22.0,
        fear_pcr_th=0.80,
        fear_skew_th=-5.0,
        fomo_iv_th=21.0,
        fomo_skew_th=3.5,
        high_iv_warn_th=26.0,
        pcr_pivot=0.70,
        cfg=cfg,
    )

    # M2.13: CSI 1000 Index Options (CFFEX MO) ATM IV, OI PCR, Vol PCR & 25D Skew
    r_opt_1000, opt1000_sig, mo_iv_s, mo_oipcr_s, _mo_vpcr_s, mo_skew_s = _build_option_surface_card(
        indicator_id="M2.13",
        name="CSI 1000 Index Options (MO) ATM IV, OI/Vol PCR & 25D Skew",
        prefix_zh="MO",
        prefix_en="CSI1000 MO",
        opt_df=opt_1000,
        win_pct=win_pct,
        min_p=min_p,
        fear_iv_th=30.0,
        fear_pcr_th=0.92,
        fear_skew_th=-8.0,
        fomo_iv_th=28.0,
        fomo_skew_th=1.2,
        high_iv_warn_th=34.5,
        pcr_pivot=0.80,
        cfg=cfg,
    )

    # M2.14: Option Volatility Risk Premium VRP = IV (%) - 20D Realized Volatility (%)
    rvol_win = int(cfg.windows.get("realized_vol_window", 20))
    rv_300_s = compute_realized_volatility_pct(csi300["close"], window=rvol_win) if not csi300.empty else pd.Series(dtype=float)
    rv_1000_s = compute_realized_volatility_pct(csi1000["close"], window=rvol_win) if not csi1000.empty else pd.Series(dtype=float)
    vrp_300_s = compute_volatility_risk_premium(io_iv_s, rv_300_s)
    vrp_1000_s = compute_volatility_risk_premium(mo_iv_s, rv_1000_s)

    cur_vrp300 = _last_finite(vrp_300_s, 1.8)
    has_vrp1000 = not vrp_1000_s.dropna().empty
    cur_vrp1000 = float(vrp_1000_s.dropna().iloc[-1]) if has_vrp1000 else float("nan")
    cur_rv300 = _last_finite(rv_300_s, 15.0)
    cur_rv1000 = _last_finite(rv_1000_s, 22.0)

    vrp1000_str = f"{cur_vrp1000:+.2f}pp" if has_vrp1000 else "N/A"
    if cur_vrp300 <= -3.0 or (has_vrp1000 and cur_vrp1000 <= -8.0):
        vrp_sig = SignalState.WARNING
        vrp_txt = (
            f"Realized vol exceeds implied vol (CSI300 VRP {cur_vrp300:+.2f}pp, CSI1000 VRP {vrp1000_str}); "
            f"unpriced turbulence / negative-gamma shock active."
        )
    elif cur_vrp300 >= 5.5 and (not has_vrp1000 or cur_vrp1000 >= 3.0):
        vrp_sig = SignalState.BULLISH_ENTRY
        vrp_txt = (
            f"Rich fear premium priced in options (CSI300 VRP {cur_vrp300:+.2f}pp, CSI1000 VRP {vrp1000_str}) "
            f"while realized vol stabilizes; high-odds contrarian setup."
        )
    else:
        vrp_sig = SignalState.NEUTRAL_HOLD
        vrp_txt = (
            f"CSI300 VRP {cur_vrp300:+.2f}pp (RV20 {cur_rv300:.1f}%), "
            f"CSI1000 VRP {vrp1000_str} (RV20 {cur_rv1000:.1f}%)."
        )

    r_vrp = build_indicator_reading(
        indicator_id="M2.14",
        name="Option Volatility Risk Premium VRP (IV - RV20)",
        module="smart_money",
        series=vrp_300_s,
        unit="pp",
        pct_window=win_pct,
        min_periods=min_p,
        signal=vrp_sig,
        interpretation=vrp_txt,
        extra={
            "vrp_300_pp": round(cur_vrp300, 2),
            "vrp_1000_pp": round(cur_vrp1000, 2) if has_vrp1000 else None,
            "rv_300_pct": round(cur_rv300, 2),
            "rv_1000_pct": round(cur_rv1000, 2),
        },
        allow_static_signal=True,
        sub_series=[
            {"key": "vrp_300", "label_zh": "沪深300 VRP", "label_en": "CSI300 VRP", "unit": "pp", "color": "#38bdf8", "series": vrp_300_s, "axis_mode": "zero_centered", "min_span": 8.0},
            {"key": "vrp_1000", "label_zh": "中证1000 VRP", "label_en": "CSI1000 VRP", "unit": "pp", "color": "#a78bfa", "series": vrp_1000_s, "axis_mode": "zero_centered", "min_span": 10.0},
            {"key": "rv_300", "label_zh": "沪深300实波RV20", "label_en": "CSI300 RV20", "unit": "%", "color": "#10b981", "series": rv_300_s, "axis_mode": "level_band", "min_span": 8.0, "hard_min": 5.0},
            {"key": "rv_1000", "label_zh": "中证1000实波RV20", "label_en": "CSI1000 RV20", "unit": "%", "color": "#f59e0b", "series": rv_1000_s, "axis_mode": "level_band", "min_span": 10.0, "hard_min": 8.0},
        ],
        cfg=cfg,
    )

    # M2.15: Cross-Index Option IV Scissors & Skew Divergence (MO - IO)
    if not mo_iv_s.empty and not io_iv_s.empty:
        iv_spread_s = mo_iv_s - io_iv_s.reindex(mo_iv_s.index).ffill()
        skew_diff_s = mo_skew_s - io_skew_s.reindex(mo_skew_s.index).ffill()
        oipcr_ratio_s = mo_oipcr_s / safe_denom(io_oipcr_s.reindex(mo_oipcr_s.index).ffill())
    else:
        iv_spread_s = pd.Series(dtype=float)
        skew_diff_s = pd.Series(dtype=float)
        oipcr_ratio_s = pd.Series(dtype=float)

    cur_iv_sp = _last_finite(iv_spread_s, 6.5)
    cur_sk_df = _last_finite(skew_diff_s, -3.5)
    cur_oipcr_rat = _last_finite(oipcr_ratio_s, 1.15)
    cur_mo_iv = _last_finite(mo_iv_s, 23.0)
    cur_io_iv = _last_finite(io_iv_s, 16.0)

    if cur_iv_sp >= 14.0:
        xopt_sig = SignalState.WARNING
        xopt_txt = (
            f"Small-cap MO IV exceeds CSI300 IO by {cur_iv_sp:+.2f}pp (MO {cur_mo_iv:.1f}% vs IO {cur_io_iv:.1f}%, "
            f"Skew diff {cur_sk_df:+.2f}pp); small-cap tail vol divergence elevated."
        )
    elif 1.5 <= cur_iv_sp <= 9.0 and cur_sk_df >= -4.5:
        xopt_sig = SignalState.BULLISH_ENTRY
        xopt_txt = (
            f"Balanced MO-IO vol spread ({cur_iv_sp:+.2f}pp) and calm skew diff ({cur_sk_df:+.2f}pp); "
            f"benign option pricing for growth beta."
        )
    else:
        xopt_sig = SignalState.NEUTRAL_HOLD
        xopt_txt = f"MO-IO IV spread {cur_iv_sp:+.2f}pp, 25D skew diff {cur_sk_df:+.2f}pp, OI-PCR ratio {cur_oipcr_rat:.2f}x."

    r_xopt = build_indicator_reading(
        indicator_id="M2.15",
        name="Small-vs-Large Option IV Spread & Skew Divergence (MO - IO)",
        module="smart_money",
        series=iv_spread_s,
        unit="pp",
        pct_window=win_pct,
        min_periods=min_p,
        signal=xopt_sig,
        interpretation=xopt_txt,
        extra={
            "mo_iv_pct": round(cur_mo_iv, 2),
            "io_iv_pct": round(cur_io_iv, 2),
            "iv_spread_pp": round(cur_iv_sp, 2),
            "skew_diff_pp": round(cur_sk_df, 2),
            "oipcr_ratio": round(cur_oipcr_rat, 2),
        },
        allow_static_signal=True,
        sub_series=[
            {"key": "iv_spread", "label_zh": "MO-IO隐波差", "label_en": "MO-IO IV Spread", "unit": "pp", "color": "#38bdf8", "series": iv_spread_s, "axis_mode": "zero_centered", "min_span": 8.0},
            {"key": "skew_diff", "label_zh": "MO-IO偏度差", "label_en": "MO-IO Skew Diff", "unit": "pp", "color": "#a78bfa", "series": skew_diff_s, "axis_mode": "zero_centered", "min_span": 6.0},
            {"key": "oipcr_ratio", "label_zh": "MO/IO持仓PCR比", "label_en": "MO/IO OI-PCR", "unit": "x", "color": "#f59e0b", "series": oipcr_ratio_s, "axis_mode": "pivot_anchored", "pivot": 1.15, "min_span": 0.35},
        ],
        cfg=cfg,
    )

    # --- 3. Cross-Asset & Offshore Macro Anchors (M2.16 - M2.18) ---
    tl_df = provider.get_futures("TL")
    ts_df = provider.get_futures("TS")
    cn10_mac = provider.get_macro_aligned("CN10Y")["value"]
    cn30_mac = provider.get_macro_aligned("CN30Y")["value"]
    is_double_kill = False
    curve_regime = "Neutral"
    tl_adj_s = compute_roll_adjusted_futures_close(tl_df, max_abs_roll_jump=0.022) if not tl_df.empty else pd.Series(dtype=float)
    if not csi300.empty and not tl_df.empty:
        eq_ret = csi300["close"].pct_change()
        tl_ret_raw = compute_roll_safe_futures_returns(tl_df, max_abs_roll_jump=0.022)
        tl_ret = tl_ret_raw.reindex(csi300.index).fillna(0.0)
        tl_close = tl_adj_s.reindex(csi300.index).ffill()
        corr_win = cfg.windows.get("corr_window", 40)
        sb_corr = eq_ret.rolling(corr_win, min_periods=20).corr(tl_ret)
        cur_corr = _last_finite(sb_corr, 0.0)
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
            ts_adj = compute_roll_adjusted_futures_close(ts_df, max_abs_roll_jump=0.008)
            ts_close = ts_adj.reindex(csi300.index).ffill()
            ts_10d = float(ts_close.iloc[-1] / ts_close.iloc[-11] - 1.0) if len(ts_close) >= 11 else 0.0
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
        indicator_id="M2.16",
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
        cfg=cfg,
    )

    # M2.17: Offshore Lead Compass (5D Composite Return of HKEX HSTECH & SGX A50 + USD/CNH)
    a50_s = provider.get_macro_aligned("A50")["value"]
    hstech_s = provider.get_macro_aligned("HSTECH")["value"]
    cnh_s = provider.get_macro_aligned("USDCNH")["value"]
    hstech_5d_s = 100.0 * hstech_s.pct_change(5) if not hstech_s.empty else pd.Series(dtype=float)
    a50_5d_s = 100.0 * a50_s.pct_change(5) if not a50_s.empty else pd.Series(dtype=float)
    if not hstech_5d_s.dropna().empty and not a50_5d_s.dropna().empty:
        u_idx = hstech_5d_s.index.union(a50_5d_s.index).sort_values()
        h_al = hstech_5d_s.reindex(u_idx)
        a_al = a50_5d_s.reindex(u_idx).ffill(limit=2)
        w_h = h_al.notna().astype(float) * 0.60
        w_a = a_al.notna().astype(float) * 0.40
        w_tot = (w_h + w_a).replace(0.0, np.nan)
        off_comp_s = (h_al.fillna(0.0) * w_h + a_al.fillna(0.0) * w_a) / w_tot
    elif not hstech_5d_s.dropna().empty:
        off_comp_s = hstech_5d_s
    else:
        off_comp_s = a50_5d_s
    hstech_5d = _last_finite(hstech_5d_s, 0.0)
    a50_5d = _last_finite(a50_5d_s, 0.0)
    cur_off_5d = _last_finite(off_comp_s, 0.0)
    cnh_cur = _last_finite(cnh_s, 7.20)
    off_sig = SignalState.BULLISH_ENTRY if cur_off_5d > 2.2 else SignalState.WARNING if cur_off_5d < -3.0 else SignalState.NEUTRAL_HOLD
    r_off = build_indicator_reading(
        indicator_id="M2.17",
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
            {"key": "usdcnh", "label_zh": "离岸人民币", "label_en": "USD/CNH", "unit": "CNH", "color": "#a78bfa", "series": cnh_s, "min_span": 0.12},
        ],
        cfg=cfg,
    )

    # M2.18: China-US 10Y Yield Spread (CN10Y - Causal US10Y)
    cn10y_s = provider.get_macro_aligned("CN10Y")["value"]
    us10y_s = provider.get_macro_aligned("US10Y")["value"]
    if not cn10y_s.dropna().empty and not us10y_s.dropna().empty:
        cn_us_spread = cn10y_s - us10y_s.reindex(cn10y_s.index).ffill()
        cur_us10 = _last_finite(us10y_s, 4.25)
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
        sp_us_txt = f"Causal US10Y at {cur_us10:.2f}% (CN10Y-US10Y spread {_last_finite(cn_us_spread, -2.2):+.2f}%)."
    r_cn_us = build_indicator_reading(
        indicator_id="M2.18",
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
        cfg=cfg,
    )

    from stock_monitor.modules._learning_indicators import build_m219_macro_commodity_clock
    from stock_monitor.modules._monetary_indicators import build_m220_cnh_hibor

    r_macro_clock = build_m219_macro_commodity_clock(provider, cfg, win_pct=win_pct, min_p=min_p)
    r_hibor = build_m220_cnh_hibor(provider, cfg, win_pct=win_pct, min_p=min_p)
    readings = (r_basis, r_slope, r_oi, r_opt_300, r_opt_1000, r_vrp, r_xopt, r_sb, r_off, r_cn_us, r_macro_clock, r_hibor)

    def _reading_score(
        rd: IndicatorReading,
        bull: float = 78.0,
        warn: float = 28.0,
        neutral: float = 54.0,
        exit_s: float = 12.0,
    ) -> float | None:
        if rd.signal == SignalState.WARMUP or rd.raw_value is None:
            return None
        if rd.signal == SignalState.BULLISH_ENTRY:
            return bull
        if rd.signal == SignalState.BEARISH_EXIT:
            return exit_s
        if rd.signal == SignalState.WARNING:
            return warn
        return neutral

    oi_score = _reading_score(r_oi, bull=80.0, warn=32.0, neutral=52.0, exit_s=15.0)
    sb_score = None if (r_sb.signal == SignalState.WARMUP or r_sb.raw_value is None) else (10.0 if is_double_kill else (75.0 if sb_sig == SignalState.BULLISH_ENTRY else 55.0))

    # Options suite holds the largest aggregate weight (4.8 / 12.0 = 40%), ahead of futures (3.4) & macro (3.8)
    score, state = aggregate_weighted_scores(
        [
            (to_polarity_score_0_100(r_basis.percentile_3y, higher_is_bullish=True), 1.3),
            (to_polarity_score_0_100(r_slope.percentile_3y, higher_is_bullish=True), 0.8),
            (oi_score, 1.3),
            (_reading_score(r_opt_300), 1.2),
            (_reading_score(r_opt_1000), 1.2),
            (_reading_score(r_vrp, bull=80.0, warn=24.0, neutral=55.0), 1.4),
            (_reading_score(r_xopt, bull=72.0, warn=28.0, neutral=52.0), 1.0),
            (sb_score, 2.0),
            (to_polarity_score_0_100(r_off.percentile_3y, higher_is_bullish=True), 1.0),
            (to_polarity_score_0_100(r_cn_us.percentile_3y, higher_is_bullish=True), 0.8),
        ],
        exit_override=(is_double_kill or r_oi.signal == SignalState.BEARISH_EXIT),
    )

    ih_b = latest_all_basis.get("IH", 0.0)
    im_b = latest_all_basis.get("IM", 0.0)
    ih_im_basis_s = (
        basis_map["IH"] - basis_map["IM"].reindex(basis_map["IH"].index).ffill()
        if "IH" in basis_map and "IM" in basis_map and not basis_map["IH"].empty and not basis_map["IM"].empty
        else pd.Series(dtype=float)
    )
    has_far_pair = "IM" in far_basis_map and "IH" in far_basis_map and not far_basis_map["IM"].empty and not far_basis_map["IH"].empty
    ih_far_al = far_basis_map["IH"].reindex(far_basis_map["IM"].index).ffill() if has_far_pair else pd.Series(dtype=float)
    im_ih_far_s = (far_basis_map["IM"] - ih_far_al) if has_far_pair else pd.Series(dtype=float)
    mkt_far_s = (0.5 * (far_basis_map["IM"] + ih_far_al)) if has_far_pair else pd.Series(dtype=float)
    tl_up_sma20 = bool(
        not tl_adj_s.dropna().empty
        and len(tl_adj_s.dropna()) >= 20
        and float(tl_adj_s.dropna().iloc[-1]) > float(compute_sma(tl_adj_s.dropna(), 20).iloc[-1])
    )
    meta = {
        "is_double_kill": is_double_kill,
        "curve_regime": curve_regime,
        "oi_resonance_state": cur_state_str,
        "ih_im_basis_spread": round(ih_b - im_b, 2),
        "ih_im_basis_series": ih_im_basis_s,
        "im_ih_far_basis_series": im_ih_far_s,
        "mkt_far_basis_series": mkt_far_s,
        "vrp_300_pp": round(cur_vrp300, 2),
        "mo_io_iv_spread_pp": round(cur_iv_sp, 2),
        "tl_10d_up": tl_up_sma20 or bool(not tl_adj_s.dropna().empty and len(tl_adj_s.dropna()) >= 11 and float(tl_adj_s.dropna().iloc[-1]) > float(tl_adj_s.dropna().iloc[-11])),
        "tl_above_sma20": tl_up_sma20,
    }
    summary = (
        f"Smart Money Score {score:.1f}/100 ({state.value}): "
        f"CSI300 VRP {cur_vrp300:+.2f}pp, MO-IO IV {cur_iv_sp:+.2f}pp, IM Basis {cur_im_b:+.2f}%, Double-Kill={is_double_kill}."
        if score is not None
        else "Smart Money indicators in warmup."
    )
    return (
        ScoreCard(
            card_id="smart_money",
            title="Module 2: Options & Futures Smart Money Radar",
            score=score,
            state=state,
            summary=summary,
            readings=readings,
        ),
        meta,
    )
