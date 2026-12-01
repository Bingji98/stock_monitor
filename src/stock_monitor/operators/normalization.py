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
    med = s.rolling(window=window, min_periods=min_periods).median()

    def _mad(vals: np.ndarray) -> float:
        valid = vals[~np.isnan(vals)]
        if len(valid) < min_periods:
            return np.nan
        m = float(np.median(valid))
        return float(np.median(np.abs(valid - m)))

    mad = s.rolling(window=window, min_periods=min_periods).apply(_mad, raw=True)
    fallback_std = s.rolling(window=window, min_periods=min_periods).std(ddof=1)
    sigma_eq = (1.4826 * mad).where(mad > 1e-12, fallback_std)
    upper = med + n_mad * sigma_eq
    lower = med - n_mad * sigma_eq
    clipped = s.clip(lower=lower, upper=upper)
    # Preserve original values during warmup or when both MAD and std are zero
    valid_bounds = med.notna() & sigma_eq.notna() & (sigma_eq > 1e-12)
    return clipped.where(valid_bounds, s)


def rolling_percentile_causal(
    series: pd.Series,
    window: int = 750,
    min_periods: int = 30,
) -> pd.Series:
    """Strictly causal rolling empirical percentile rank (0..100) without lookahead."""
    s = series.astype(float)

    def _pct_rank(vals: np.ndarray) -> float:
        last = vals[-1]
        if np.isnan(last):
            return np.nan
        valid = vals[~np.isnan(vals)]
        n = len(valid)
        if n < min_periods:
            return np.nan
        less = float(np.sum(valid < last))
        equal = float(np.sum(valid == last))
        return 100.0 * (less + 0.5 * (equal - 1.0)) / max(n - 1, 1)

    return s.rolling(window=window, min_periods=min_periods).apply(_pct_rank, raw=True)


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
