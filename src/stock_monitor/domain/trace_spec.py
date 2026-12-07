"""Declarative per-curve naming and domain-faithful signal evaluation (`trace_spec.py`).

Ensures every curve plotted inside an indicator card (whether primary or companion trace)
carries an unambiguous short label and an independent, financially sound `SignalState`.
"""

from __future__ import annotations

from stock_monitor.domain.enums import SignalState

# Concise (zh, en) curve labels for single-curve indicators so no curve row ever falls back
# to a vague "当前读数" or repeats a 30-character full card title.
SINGLE_CURVE_LABELS: dict[str, tuple[str, str]] = {
    "M1.04": ("麦克连摆动值", "McClellan Osc"),
    "M1.09": ("波动/换手比值", "Vol/Turnover Ratio"),
    "M2.10": ("远季-当月斜率", "Far-Near Slope"),
    "M2.11": ("IM 5日持仓变动", "IM 5D OI Chg"),
    "M3.21": ("科技20D夏普", "Tech 20D Sharpe"),
    "M3.24": ("20日量价相关性", "20D Vol-Price Corr"),
    "M4.25": ("红利成交占比", "Div Turnover %"),
    "M4.29": ("AH溢价指数", "AH Premium HSAHP"),
    "M4.30": ("分红日历窗口", "Dividend Season"),
    "M4.31": ("红利250日回撤", "250D Drawdown"),
    "M5.32": ("TMT/红利成交比", "TMT/Div Ratio"),
}


def get_single_curve_labels(indicator_id: str, fallback_name: str) -> tuple[str, str]:
    """Return `(label_zh, label_en)` for single-series indicators."""
    if indicator_id in SINGLE_CURVE_LABELS:
        return SINGLE_CURVE_LABELS[indicator_id]
    return (fallback_name, fallback_name)


def evaluate_trace_signal(
    *,
    indicator_id: str,
    trace_key: str,
    raw_val: float | None,
    pct_3y: float | None,
    primary_signal: SignalState,
    is_primary: bool = False,
) -> SignalState:
    """Evaluate a domain-accurate `SignalState` for an individual chart curve."""
    if raw_val is None:
        return SignalState.WARMUP
    if is_primary:
        return primary_signal

    p = float(pct_3y) if pct_3y is not None else 50.0
    v = float(raw_val)
    k = trace_key.lower()

    # --- Module 1: Broad Market ---
    if indicator_id == "M1.01":
        if k == "pe":
            if p <= 20.0:
                return SignalState.BULLISH_ENTRY
            if p >= 85.0:
                return SignalState.BEARISH_EXIT
            if p >= 75.0:
                return SignalState.WARNING
            return SignalState.NEUTRAL_HOLD
        if k == "cn10y":
            if p <= 20.0:
                return SignalState.BULLISH_ENTRY
            if p >= 80.0:
                return SignalState.WARNING
            return SignalState.NEUTRAL_HOLD

    if indicator_id == "M1.02" and k == "trin1":
        if v >= 2.20:
            return SignalState.BULLISH_ENTRY
        if v <= 0.55:
            return SignalState.WARNING
        return SignalState.NEUTRAL_HOLD

    if indicator_id in {"M1.03", "M3.18", "M4.27"} and k in {"ma60", "ma200"}:
        low_th = 18.0 if indicator_id == "M1.03" else 22.0
        high_th = 80.0 if indicator_id == "M1.03" else 82.0
        if v <= low_th:
            return SignalState.BULLISH_ENTRY
        if v >= high_th:
            return SignalState.WARNING
        return SignalState.NEUTRAL_HOLD

    if indicator_id == "M1.05" and k == "nh250":
        if v >= 2.5 or p >= 75.0:
            return SignalState.BULLISH_ENTRY
        if v <= -4.0 or p <= 15.0:
            return SignalState.WARNING
        return SignalState.NEUTRAL_HOLD

    if indicator_id == "M1.06" and k == "illiq":
        if p >= 92.0:
            return SignalState.BEARISH_EXIT
        if p >= 80.0:
            return SignalState.WARNING
        return SignalState.NEUTRAL_HOLD

    if indicator_id == "M1.07":
        if k.startswith("corr"):
            if v >= 0.45 or p >= 90.0:
                return SignalState.WARNING
            if p <= 20.0:
                return SignalState.BULLISH_ENTRY
            return SignalState.NEUTRAL_HOLD
        if k == "top1":
            if v >= 23.0 or p >= 90.0:
                return SignalState.WARNING
            if v <= 15.0 or p <= 20.0:
                return SignalState.BULLISH_ENTRY
            return SignalState.NEUTRAL_HOLD
        if k == "top10":
            if v >= 67.0 or p >= 90.0:
                return SignalState.WARNING
            if v <= 54.0 or p <= 20.0:
                return SignalState.BULLISH_ENTRY
            return SignalState.NEUTRAL_HOLD
        if k == "bottom50":
            if v <= 7.5 or p <= 10.0:
                return SignalState.WARNING
            if v >= 13.0 or p >= 80.0:
                return SignalState.BULLISH_ENTRY
            return SignalState.NEUTRAL_HOLD

    if indicator_id == "M1.08":
        if k in {"margin_net", "broad_etf_flow"}:
            if k == "broad_etf_flow":
                if v >= 50.0 or p >= 85.0:
                    return SignalState.BULLISH_ENTRY
                if v <= -50.0 or p <= 15.0:
                    return SignalState.WARNING
                return SignalState.NEUTRAL_HOLD
            if p >= 92.0:
                return SignalState.WARNING
            if p <= 10.0:
                return SignalState.BULLISH_ENTRY
            return SignalState.NEUTRAL_HOLD
        if k == "broken_rate":
            if v >= 35.0 or p >= 85.0:
                return SignalState.WARNING
            if v <= 18.0:
                return SignalState.BULLISH_ENTRY
            return SignalState.NEUTRAL_HOLD

    if indicator_id == "M1.10" and k == "msi":
        if v >= 1000.0 and p >= 65.0:
            return SignalState.BULLISH_ENTRY
        if v < 750.0 or p <= 15.0:
            return SignalState.BEARISH_EXIT
        return SignalState.NEUTRAL_HOLD

    if k in {"net5d", "tech_net5"}:
        if p >= 90.0:
            return SignalState.WARNING
        if p <= 10.0:
            return SignalState.BULLISH_ENTRY
        return SignalState.NEUTRAL_HOLD

    if indicator_id == "M1.12" and k in {"ma20_tn", "ma5_tn"}:
        if p >= 85.0:
            return SignalState.WARNING
        if p <= 15.0:
            return SignalState.BULLISH_ENTRY
        return SignalState.NEUTRAL_HOLD

    # --- Module 2: Options & Futures Smart Money ---
    if (indicator_id == "M2.09" and k in {"ic", "if", "ih"}) or (indicator_id == "M2.10" and k in {"far_basis", "front_basis"}):
        if v >= 1.0:
            return SignalState.BULLISH_ENTRY
        if v <= -12.0:
            return SignalState.WARNING
        return SignalState.NEUTRAL_HOLD

    if indicator_id == "M2.11":
        if k == "nsr":
            return SignalState.WARNING if p >= 85.0 else (SignalState.BULLISH_ENTRY if p <= 20.0 else SignalState.NEUTRAL_HOLD)
        if k == "spec":
            return SignalState.WARNING if (v >= 1.8 or p >= 88.0) else SignalState.NEUTRAL_HOLD

    if indicator_id in {"M2.12", "M2.13", "M3.22"}:
        if k in {"oi_pcr", "pcr"}:
            if p >= 88.0:
                return SignalState.BULLISH_ENTRY
            if p <= 12.0:
                return SignalState.WARNING
            return SignalState.NEUTRAL_HOLD
        if k == "skew":
            if p >= 88.0:
                return SignalState.WARNING
            if p <= 15.0:
                return SignalState.BULLISH_ENTRY
            return SignalState.NEUTRAL_HOLD

    if indicator_id == "M2.14":
        if k == "vrp_1000":
            return SignalState.WARNING if v <= -8.0 else (SignalState.BULLISH_ENTRY if v >= 5.0 else SignalState.NEUTRAL_HOLD)
        if k in {"rv_300", "rv_1000"}:
            return SignalState.WARNING if p >= 85.0 else (SignalState.BULLISH_ENTRY if p <= 25.0 else SignalState.NEUTRAL_HOLD)

    if indicator_id == "M2.15":
        if k == "skew_diff":
            return SignalState.WARNING if (v <= -8.0 or v >= 2.0) else SignalState.NEUTRAL_HOLD
        if k == "oipcr_ratio":
            return SignalState.WARNING if (v >= 1.40 or v <= 0.85) else SignalState.NEUTRAL_HOLD

    if indicator_id == "M2.16" and k == "curve_bp":
        if p <= 15.0:
            return SignalState.WARNING
        if p >= 75.0:
            return SignalState.BULLISH_ENTRY
        return SignalState.NEUTRAL_HOLD

    if indicator_id == "M2.17":
        if k in {"hstech5d", "a50_5d"}:
            if v >= 3.0:
                return SignalState.BULLISH_ENTRY
            if v <= -3.5:
                return SignalState.WARNING
            return SignalState.NEUTRAL_HOLD
        if k == "usdcnh":
            return SignalState.WARNING if p >= 85.0 else (SignalState.BULLISH_ENTRY if p <= 20.0 else SignalState.NEUTRAL_HOLD)

    if indicator_id == "M2.18":
        if k == "cn10y":
            return SignalState.BULLISH_ENTRY if p <= 25.0 else (SignalState.WARNING if p >= 80.0 else SignalState.NEUTRAL_HOLD)
        if k == "us10y":
            return SignalState.WARNING if (v >= 4.5 or p >= 80.0) else (SignalState.BULLISH_ENTRY if p <= 25.0 else SignalState.NEUTRAL_HOLD)

    # --- Module 3: Broad Tech & 7-Track Offense ---
    if indicator_id == "M3.17":
        if k == "broad_tech_share":
            if v >= 45.0:
                return SignalState.BEARISH_EXIT
            if v >= 40.0:
                return SignalState.WARNING
            if v <= 22.0:
                return SignalState.BULLISH_ENTRY
            return SignalState.NEUTRAL_HOLD
        if k == "tmt_ma20":
            if v >= 38.5:
                return SignalState.BEARISH_EXIT
            if v >= 34.0:
                return SignalState.WARNING
            if v <= 18.0:
                return SignalState.BULLISH_ENTRY
            return SignalState.NEUTRAL_HOLD

    if indicator_id == "M3.18" and k == "tracks_ma20":
        if v <= 20.0:
            return SignalState.BULLISH_ENTRY
        if v <= 40.0 or v >= 85.0:
            return SignalState.WARNING
        return SignalState.NEUTRAL_HOLD

    if indicator_id == "M3.19":
        if k in {"rs_ashare", "rs_hk"}:
            return SignalState.BULLISH_ENTRY if p >= 65.0 else (SignalState.WARNING if p <= 20.0 else SignalState.NEUTRAL_HOLD)
        if k == "bias":
            if v >= 12.0 or p >= 92.0:
                return SignalState.WARNING
            if v <= -8.0 or v >= 1.5:
                return SignalState.BULLISH_ENTRY
            return SignalState.NEUTRAL_HOLD

    if indicator_id == "M3.20" and k == "llt_slope":
        if v >= 2.0:
            return SignalState.BULLISH_ENTRY
        if v <= -2.0:
            return SignalState.BEARISH_EXIT
        return SignalState.NEUTRAL_HOLD

    if indicator_id == "M3.21" and k == "leader_sharpe":
        return SignalState.BULLISH_ENTRY if v >= 1.5 else (SignalState.BEARISH_EXIT if v <= -1.0 else SignalState.NEUTRAL_HOLD)

    if indicator_id == "M3.23":
        if k == "ndx":
            return SignalState.BULLISH_ENTRY if p >= 65.0 else (SignalState.WARNING if p <= 20.0 else SignalState.NEUTRAL_HOLD)
        if k == "si":
            return SignalState.BULLISH_ENTRY if p >= 70.0 else (SignalState.WARNING if p <= 20.0 else SignalState.NEUTRAL_HOLD)

    if indicator_id == "M3.24" and k == "dispersion":
        return SignalState.WARNING if p >= 88.0 else SignalState.NEUTRAL_HOLD

    # --- Module 4: Dividend Defense ---
    if indicator_id == "M4.24" and k in {"spread30", "dy"}:
        if p >= 75.0:
            return SignalState.BULLISH_ENTRY
        if p <= 20.0:
            return SignalState.BEARISH_EXIT
        return SignalState.NEUTRAL_HOLD

    if indicator_id == "M4.26" and k == "rsi":
        if v >= 72.0:
            return SignalState.WARNING
        if v <= 32.0:
            return SignalState.BULLISH_ENTRY
        return SignalState.NEUTRAL_HOLD

    if indicator_id == "M4.27" and k == "stable_cyclical_spread":
        return SignalState.WARNING if v >= 5.0 else (SignalState.BULLISH_ENTRY if v <= -4.0 else SignalState.NEUTRAL_HOLD)

    if indicator_id == "M4.28" and k in {"j", "sc"}:
        if p <= 15.0:
            return SignalState.BEARISH_EXIT
        if p <= 25.0:
            return SignalState.WARNING
        if p >= 65.0:
            return SignalState.BULLISH_ENTRY
        return SignalState.NEUTRAL_HOLD

    if indicator_id == "M4.30" and k == "realized_div_60d":
        return SignalState.BULLISH_ENTRY if v >= 1.2 else SignalState.NEUTRAL_HOLD

    if indicator_id == "M4.31" and k == "bond_beta":
        return SignalState.BULLISH_ENTRY if v >= 0.25 else SignalState.NEUTRAL_HOLD

    # --- Module 5: Barbell & Master Score ---
    if indicator_id == "M5.31":
        if k in {"scissors_60d", "ashare_scissors_20d"}:
            return SignalState.WARNING if p >= 90.0 else (SignalState.BULLISH_ENTRY if p <= 10.0 else SignalState.NEUTRAL_HOLD)

    if indicator_id == "M5.32" and k == "broad_tech_div":
        return SignalState.BULLISH_ENTRY if v <= 3.5 else (SignalState.WARNING if v >= 12.5 else SignalState.NEUTRAL_HOLD)

    if indicator_id == "M5.33":
        if k == "tl30":
            return SignalState.WARNING if p >= 80.0 else (SignalState.BULLISH_ENTRY if p <= 25.0 else SignalState.NEUTRAL_HOLD)
        if k == "ih_im_basis":
            return SignalState.BULLISH_ENTRY if v <= 0.0 else (SignalState.WARNING if v >= 5.0 else SignalState.NEUTRAL_HOLD)

    if indicator_id == "M5.34" and k in {"broad", "smart", "tech", "div"}:
        if v >= 65.0:
            return SignalState.BULLISH_ENTRY
        if v <= 35.0:
            return SignalState.BEARISH_EXIT
        return SignalState.NEUTRAL_HOLD

    if indicator_id == "M5.35":
        if k == "rp_tech":
            return SignalState.WARNING if v <= 28.0 else SignalState.NEUTRAL_HOLD
        if k in {"vol_tech", "vol_div"}:
            if p >= 85.0:
                return SignalState.WARNING
            if p <= 25.0:
                return SignalState.BULLISH_ENTRY
            return SignalState.NEUTRAL_HOLD

    return SignalState.NEUTRAL_HOLD
