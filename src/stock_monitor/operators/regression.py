"""Vectorized rolling OLS and Right-Skewed RSRS (Resistance Support Relative Strength)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from stock_monitor.operators.normalization import (
    rolling_zscore_causal,
    safe_denom,
    winsorize_mad_causal,
)


def compute_right_skewed_rsrs(
    high: pd.Series,
    low: pd.Series,
    ols_window: int = 18,
    zscore_window: int = 250,
) -> pd.DataFrame:
    """Compute OLS beta, R^2, causal Z-score, and right-skewed RSRS (beta * Z * R^2)."""
    h = high.astype(float)
    l = low.astype(float)

    var_l = l.rolling(window=ols_window, min_periods=ols_window).var(ddof=1)
    var_h = h.rolling(window=ols_window, min_periods=ols_window).var(ddof=1)
    cov_lh = l.rolling(window=ols_window, min_periods=ols_window).cov(h)

    denom_l = safe_denom(var_l)
    denom_lh = safe_denom(var_l * var_h)

    beta = cov_lh / denom_l
    r2 = ((cov_lh ** 2) / denom_lh).clip(lower=0.0, upper=1.0)

    min_z = min(max(20, ols_window), zscore_window)
    clean_beta = winsorize_mad_causal(beta, window=zscore_window, min_periods=min_z, n_mad=4.0)
    rsrs_z = rolling_zscore_causal(clean_beta, window=zscore_window, min_periods=min_z)
    # Clip multiplier at 0.0 so negative crash beta + negative Z never flips (-)*(-)=+ into a false buy signal
    right_skewed = rsrs_z * r2 * clean_beta.clip(lower=0.0)

    return pd.DataFrame(
        {
            "beta": beta,
            "r2": r2,
            "rsrs_z": rsrs_z,
            "right_skewed_rsrs": right_skewed,
        },
        index=h.index,
    )
