"""Causal rolling normalization, MAD winsorization, and polarity-aware 0-100 scoring."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd


def safe_denom(series_or_arr: pd.Series | np.ndarray, eps: float = 1e-12) -> pd.Series | np.ndarray:
    """Replace zero or near-zero denominators with NaN to prevent Inf or silent 0."""
    if isinstance(series_or_arr, pd.Series):
        return series_or_arr.where(series_or_arr.abs() >= eps, np.nan)
    arr = np.asarray(series_or_arr, dtype=float)
    return np.where(np.abs(arr) >= eps, arr, np.nan)


def winsorize_mad_causal(
    series: pd.Series,
    window: int = 250,
    min_periods: int = 20,
    n_mad: float = 5.0,
) -> pd.Series:
    """Causal rolling Median Absolute Deviation (MAD) outlier clipping."""
    s = series.astype(float)
    n_len = len(s)
    med = s.rolling(window=window, min_periods=min_periods).median()
    if n_len == 0 or window <= 0:
        mad = pd.Series(np.nan, index=s.index, dtype=float)
    else:
        arr = s.to_numpy(dtype=float, copy=False)
        med_arr = med.to_numpy(dtype=float, copy=False)
        mad_arr = np.full(n_len, np.nan, dtype=float)
        # Vectorized sliding window for full windows; compact loop for warmup prefix
        prefix_end = min(n_len, window - 1)
        for idx in range(min_periods - 1, prefix_end):
            m = med_arr[idx]
            if np.isnan(m):
                continue
            seg = arr[: idx + 1]
            valid = seg[~np.isnan(seg)]
            if len(valid) >= min_periods:
                mad_arr[idx] = float(np.median(np.abs(valid - m)))
        if n_len >= window:
            win_view = np.lib.stride_tricks.sliding_window_view(arr, window)
            tail_med = med_arr[window - 1 :]
            valid_mask = ~np.isnan(win_view)
            counts = valid_mask.sum(axis=1)
            has_nan_rows = counts < window
            abs_dev = np.abs(win_view - tail_med[:, None])
            tail_mad = np.full(len(tail_med), np.nan, dtype=float)
            # Fast path for rows without NaNs (exact C-level partition)
            full_rows = (~has_nan_rows) & (~np.isnan(tail_med))
            if np.any(full_rows):
                tail_mad[full_rows] = np.median(abs_dev[full_rows], axis=1)
            # Fallback path only for rows containing NaNs with >= min_periods valid values
            partial_idx = np.flatnonzero(has_nan_rows & (counts >= min_periods) & (~np.isnan(tail_med)))
            for r_idx in partial_idx:
                row_vals = abs_dev[r_idx]
                tail_mad[r_idx] = float(np.median(row_vals[valid_mask[r_idx]]))
            mad_arr[window - 1 :] = tail_mad
        mad = pd.Series(mad_arr, index=s.index, dtype=float)
    fallback_std = s.rolling(window=window, min_periods=min_periods).std(ddof=1)
    sigma_eq = (1.4826 * mad).where(mad > 1e-12, fallback_std)
    upper = med + n_mad * sigma_eq
    lower = med - n_mad * sigma_eq
    clipped = s.clip(lower=lower, upper=upper)
    # Preserve original values during warmup or when both MAD and std are zero
    valid_bounds = med.notna() & sigma_eq.notna() & (sigma_eq > 1e-12)
    return clipped.where(valid_bounds, s)


def latest_percentile_causal(
    series: pd.Series,
    window: int = 750,
    min_periods: int = 30,
    *,
    last_valid: bool = False,
) -> float | None:
    """O(W) causal empirical percentile rank (0..100) at the final (or last valid) observation."""
    if series is None or series.empty or window <= 0:
        return None
    if not last_valid:
        tail = series.iloc[-window:].to_numpy(dtype=float, copy=False)
        last = float(tail[-1])
        if math.isnan(last):
            return None
        valid = tail[~np.isnan(tail)]
        cnt = int(valid.size)
        if cnt < min_periods:
            return None
        less = int(np.sum(valid < last))
        equal = int(np.sum(valid == last))
        return 100.0 * (less + 0.5 * (equal - 1.0)) / float(max(cnt - 1, 1))

    arr = series.to_numpy(dtype=float, copy=False)
    finite_idx = np.flatnonzero(~np.isnan(arr))
    for pos in reversed(finite_idx.tolist()):
        win = arr[max(0, pos - window + 1) : pos + 1]
        valid = win[~np.isnan(win)]
        cnt = int(valid.size)
        if cnt < min_periods:
            continue
        last = float(arr[pos])
        less = int(np.sum(valid < last))
        equal = int(np.sum(valid == last))
        return 100.0 * (less + 0.5 * (equal - 1.0)) / float(max(cnt - 1, 1))
    return None


def latest_zscore_causal(
    series: pd.Series,
    window: int = 750,
    min_periods: int = 30,
) -> float | None:
    """O(W) causal Z-score at the final observation, returning None when variance is ~0."""
    if series is None or series.empty or window <= 0:
        return None
    tail = series.iloc[-window:].to_numpy(dtype=float, copy=False)
    last = float(tail[-1])
    if math.isnan(last):
        return None
    valid = tail[~np.isnan(tail)]
    cnt = int(valid.size)
    if cnt < min_periods or cnt < 2:
        return None
    mean_v = float(np.mean(valid))
    std_v = float(np.std(valid, ddof=1))
    if not math.isfinite(std_v) or abs(std_v) < 1e-12:
        return None
    return (last - mean_v) / std_v


def rolling_percentile_causal(
    series: pd.Series,
    window: int = 750,
    min_periods: int = 30,
) -> pd.Series:
    """Strictly causal rolling empirical percentile rank (0..100) without lookahead."""
    s = series.astype(float)
    roll = s.rolling(window=window, min_periods=min_periods)
    rank = roll.rank(method="average", pct=False)
    cnt = roll.count()
    pct = 100.0 * (rank - 1.0) / (cnt - 1.0).clip(lower=1.0)
    return pct.where(s.notna() & (cnt >= min_periods))


def rolling_zscore_causal(
    series: pd.Series,
    window: int = 750,
    min_periods: int = 30,
) -> pd.Series:
    """Strictly causal rolling Z-score returning NaN when window variance is ~0."""
    s = series.astype(float)
    mean = s.rolling(window=window, min_periods=min_periods).mean()
    std = s.rolling(window=window, min_periods=min_periods).std(ddof=1)
    return (s - mean) / safe_denom(std)


def to_polarity_score_0_100(
    percentile: float | None,
    *,
    higher_is_bullish: bool = True,
) -> float | None:
    """Convert a 0..100 percentile into a unified bullishness score (0..100)."""
    if percentile is None or math.isnan(percentile):
        return None
    raw = percentile if higher_is_bullish else (100.0 - percentile)
    return float(max(0.0, min(100.0, raw)))


def score_crowding_regime_0_100(
    percentile: float | None,
    *,
    trend_up: bool = True,
) -> float | None:
    """Non-linear regime response curve for crowding/breadth/turnover oscillators.

    - <= 15th pct: Contrarian washout bottom (high forward odds: 77.5..85)
    - 15th..78th pct: Healthy participation zone (72 if trend_up else 52; never penalizes healthy uptrends)
    - 78th..88th pct: Elevated crowding taper (55 down to 30)
    - > 88th pct: Overcrowded mania danger zone (sharp penalty down to 6)
    """
    if percentile is None or math.isnan(percentile):
        return None
    p = float(max(0.0, min(100.0, percentile)))
    if p <= 15.0:
        return round(85.0 - 0.5 * p, 2)
    if p <= 78.0:
        return 72.0 if trend_up else 52.0
    if p <= 88.0:
        return round(55.0 - 2.5 * (p - 78.0), 2)
    return round(max(6.0, 30.0 - 2.0 * (p - 88.0)), 2)
