"""Microstructure operators: Amihud ILLIQ, Top-K turnover concentration, pairwise corr, realized vol."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd

from stock_monitor.operators.normalization import safe_denom


def compute_amihud_illiq(
    returns_df: pd.DataFrame,
    amounts_df: pd.DataFrame,
    scale: float = 1e8,
) -> pd.Series:
    """Cross-sectional median Amihud illiquidity (|decimal return| per 100M RMB turnover), skipping 0-turnover halts."""
    rets = returns_df.astype(float).abs()
    amts = amounts_df.astype(float)
    valid_amts = amts.where(amts > 1e-9, np.nan)
    ratio = ((rets / valid_amts) * scale).clip(upper=2.0)
    return ratio.median(axis=1, skipna=True)


def compute_top_k_turnover_concentration(
    amounts_df: pd.DataFrame,
    top_fraction: float = 0.05,
) -> pd.Series:
    """Share (%) of market turnover captured by the top K% highest-turnover stocks each day."""
    vals = amounts_df.astype(float).to_numpy()
    out = np.full(vals.shape[0], np.nan, dtype=float)
    for idx_row in range(vals.shape[0]):
        row = vals[idx_row]
        valid = row[(~np.isnan(row)) & (row > 0.0)]
        n = len(valid)
        if n == 0:
            continue
        total = float(valid.sum())
        if total <= 1e-12:
            continue
        k = max(1, int(round(n * top_fraction)))
        top_sum = float(np.partition(valid, n - k)[n - k :].sum())
        out[idx_row] = 100.0 * top_sum / total
    return pd.Series(out, index=amounts_df.index)


def compute_mean_pairwise_corr(
    returns_df: pd.DataFrame,
    window: int = 40,
) -> pd.Series:
    """O(T*N) exact algebraic mean pairwise stock correlation over rolling window."""
    rets = returns_df.astype(float)
    vals = rets.to_numpy()
    t_len = vals.shape[0]
    out = np.full(t_len, np.nan, dtype=float)

    for t in range(window - 1, t_len):
        sub = vals[t - window + 1 : t + 1, :]
        # Select columns with full finite observations and positive variance
        col_ok = ~np.isnan(sub).any(axis=0)
        sub_valid = sub[:, col_ok]
        if sub_valid.shape[1] < 2:
            continue
        stds = sub_valid.std(axis=0, ddof=1)
        non_const = stds > 1e-12
        sub_valid = sub_valid[:, non_const]
        stds = stds[non_const]
        n_cols = sub_valid.shape[1]
        if n_cols < 2:
            continue
        means = sub_valid.mean(axis=0)
        z = (sub_valid - means) / stds
        sum_z = z.sum(axis=1)
        var_sum_z = float(np.var(sum_z, ddof=1))
        avg_rho = (var_sum_z - n_cols) / (n_cols * (n_cols - 1.0))
        out[t] = float(np.clip(avg_rho, -1.0, 1.0))

    return pd.Series(out, index=rets.index)


def compute_realized_vol_ann(returns: pd.Series, window: int = 20) -> pd.Series:
    """Annualized realized volatility (%) over N trading days."""
    return returns.astype(float).rolling(window=window, min_periods=window).std(ddof=1) * np.sqrt(252.0) * 100.0


def compute_bull_bear_vol_turnover_ratio(
    returns: pd.Series,
    free_float_turnover_pct: pd.Series,
    window: int = 20,
) -> pd.Series:
    """Huatai Securities Kernel Bull-Bear Indicator: 20D Realized Vol (%) / 20D Mean Turnover (%).

    Low/falling values indicate high liquidity absorbing volatility (Bull); spikes indicate illiquid panic (Bear).
    """
    rvol = compute_realized_vol_ann(returns, window=window)
    avg_turn = free_float_turnover_pct.astype(float).rolling(window=window, min_periods=window).mean()
    return rvol / safe_denom(avg_turn)


def compute_volume_price_corr(
    close: pd.Series,
    amount: pd.Series,
    window: int = 20,
) -> pd.Series:
    """Rolling correlation between price level and turnover (VPC), guarding zero-variance windows."""
    c = close.astype(float)
    a = amount.astype(float)
    std_c = c.rolling(window=window, min_periods=window).std(ddof=1)
    std_a = a.rolling(window=window, min_periods=window).std(ddof=1)
    cov_ca = c.rolling(window=window, min_periods=window).cov(a)
    corr = cov_ca / safe_denom(std_c * std_a)
    return corr.clip(lower=-1.0, upper=1.0)


_CST = timezone(timedelta(hours=8))
# Empirical A-share cumulative intraday turnover U-curve across 240 continuous trading minutes:
# Morning 120m (09:30-11:30) captures ~60% of full-day volume; Afternoon 120m (13:00-15:00) captures ~40%.
_INTRADAY_MINS = np.array([0.0, 15.0, 30.0, 60.0, 90.0, 120.0, 150.0, 180.0, 210.0, 225.0, 240.0])
_INTRADAY_FRACS = np.array([0.0, 0.14, 0.24, 0.38, 0.50, 0.60, 0.69, 0.78, 0.87, 0.92, 1.00])


def estimate_intraday_turnover_fraction(now_cst: datetime, bar_date_iso: str) -> tuple[float, bool]:
    """Return `(cumulative_turnover_fraction, is_intraday_partial)` for A-share session `bar_date_iso`."""
    cur = now_cst.astimezone(_CST) if now_cst.tzinfo is not None else now_cst.replace(tzinfo=_CST)
    if cur.date().isoformat() != str(bar_date_iso)[:10]:
        return 1.0, False
    hm_sec = cur.hour * 3600 + cur.minute * 60 + cur.second
    open_sec = 9 * 3600 + 30 * 60
    morn_end_sec = 11 * 3600 + 30 * 60
    aft_start_sec = 13 * 3600
    close_sec = 15 * 3600

    if hm_sec >= close_sec or hm_sec < 9 * 3600 + 15 * 60:
        return 1.0, False
    if hm_sec < open_sec:
        # 09:15 - 09:30 opening call auction (~5% floor)
        return 0.05, True
    if hm_sec <= morn_end_sec:
        elapsed_min = (hm_sec - open_sec) / 60.0
    elif hm_sec < aft_start_sec:
        elapsed_min = 120.0
    else:
        elapsed_min = 120.0 + (hm_sec - aft_start_sec) / 60.0

    frac = float(np.interp(np.clip(elapsed_min, 1.0, 240.0), _INTRADAY_MINS, _INTRADAY_FRACS))
    return max(0.05, min(1.0, frac)), True


def compute_turnover_volume_profile(
    amount_rmb: pd.Series,
    *,
    now_cst: datetime | None = None,
) -> dict[str, Any]:
    """Compute All-A daily turnover in Trillion RMB (`万亿`), day-over-day change (`亿`), 5D/20D Vol Ratio & intraday projection."""
    clean = pd.to_numeric(amount_rmb, errors="coerce").dropna()
    clean = clean[clean > 0.0]
    if clean.empty:
        return {
            "actual_turnover_tn": None,
            "projected_turnover_tn": None,
            "effective_turnover_tn": None,
            "is_intraday_projected": False,
            "intraday_cum_fraction": 1.0,
            "prev_turnover_tn": None,
            "delta_prev_yi": None,
            "delta_prev_pct": None,
            "ma5_turnover_tn": None,
            "ma20_turnover_tn": None,
            "vol_ratio_5d": None,
            "vol_ratio_20d": None,
            "effective_tn_series": pd.Series(dtype=float),
        }

    tn_s = (clean / 1e12).astype(float).copy()
    last_idx = tn_s.index[-1]
    bar_iso = last_idx.strftime("%Y-%m-%d") if hasattr(last_idx, "strftime") else str(last_idx)[:10]
    actual_tn = float(tn_s.iloc[-1])

    frac, is_intra = (
        estimate_intraday_turnover_fraction(now_cst, bar_iso)
        if now_cst is not None
        else (1.0, False)
    )
    projected_tn = actual_tn / frac if is_intra else actual_tn
    effective_tn = projected_tn
    tn_s.iloc[-1] = effective_tn

    prev_tn = float(tn_s.iloc[-2]) if len(tn_s) >= 2 else None
    delta_yi = (effective_tn - prev_tn) * 10000.0 if prev_tn is not None else None
    delta_pct = 100.0 * (effective_tn / max(prev_tn, 1e-6) - 1.0) if prev_tn is not None else None

    ma5 = float(tn_s.rolling(5, min_periods=2).mean().iloc[-1]) if len(tn_s) >= 2 else effective_tn
    ma20 = float(tn_s.rolling(20, min_periods=5).mean().iloc[-1]) if len(tn_s) >= 5 else ma5
    vr5 = effective_tn / max(ma5, 1e-6)
    vr20 = effective_tn / max(ma20, 1e-6)

    return {
        "actual_turnover_tn": round(actual_tn, 4),
        "projected_turnover_tn": round(projected_tn, 4) if is_intra else None,
        "effective_turnover_tn": round(effective_tn, 4),
        "is_intraday_projected": bool(is_intra),
        "intraday_cum_fraction": round(frac, 4),
        "prev_turnover_tn": round(prev_tn, 4) if prev_tn is not None else None,
        "delta_prev_yi": round(delta_yi, 1) if delta_yi is not None else None,
        "delta_prev_pct": round(delta_pct, 2) if delta_pct is not None else None,
        "ma5_turnover_tn": round(ma5, 4),
        "ma20_turnover_tn": round(ma20, 4),
        "vol_ratio_5d": round(vr5, 3),
        "vol_ratio_20d": round(vr20, 3),
        "effective_tn_series": tn_s,
    }
