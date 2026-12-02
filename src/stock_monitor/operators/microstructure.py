"""Microstructure operators: Amihud ILLIQ, Top-K turnover concentration, pairwise corr, realized vol."""

from __future__ import annotations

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
