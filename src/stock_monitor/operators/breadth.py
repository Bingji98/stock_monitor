"""Market breadth operators: MA breadth %, NH-NL %, normalized McClellan, and A-share Log-TRIN."""

from __future__ import annotations

import numpy as np
import pandas as pd

from stock_monitor.operators.normalization import safe_denom
from stock_monitor.operators.trend import compute_ema


def compute_pct_above_ma(closes_df: pd.DataFrame, window: int = 20) -> pd.Series:
    """Percentage of active stocks trading strictly above their N-day SMA."""
    ma_df = closes_df.astype(float).rolling(window=window, min_periods=window).mean()
    valid_mask = closes_df.notna() & ma_df.notna()
    above_mask = (closes_df > ma_df) & valid_mask
    valid_counts = valid_mask.sum(axis=1).astype(float)
    return 100.0 * above_mask.sum(axis=1).astype(float) / safe_denom(valid_counts)


def compute_nh_nl_pct(closes_df: pd.DataFrame, window: int = 60) -> pd.Series:
    """Net New Highs minus New Lows as percentage of active stocks over N days."""
    c = closes_df.astype(float)
    roll_max = c.rolling(window=window, min_periods=window).max()
    roll_min = c.rolling(window=window, min_periods=window).min()
    non_flat = (roll_max - roll_min).abs() > 1e-9
    valid = c.notna() & roll_max.notna()

    is_nh = (c >= roll_max - 1e-9) & non_flat & valid
    is_nl = (c <= roll_min + 1e-9) & non_flat & valid
    total = valid.sum(axis=1).astype(float)
    return 100.0 * (is_nh.sum(axis=1) - is_nl.sum(axis=1)).astype(float) / safe_denom(total)


def compute_normalized_mcclellan(
    adv_count: pd.Series,
    dec_count: pd.Series,
    total_count: pd.Series,
) -> pd.Series:
    """Size-normalized McClellan Oscillator immune to A-share universe expansion."""
    net_ratio_bps = 1000.0 * (adv_count.astype(float) - dec_count.astype(float)) / safe_denom(
        total_count.astype(float)
    )
    return compute_ema(net_ratio_bps, 19) - compute_ema(net_ratio_bps, 39)


def compute_log_trin_ex_limit(
    returns_df: pd.DataFrame,
    amounts_df: pd.DataFrame,
    locked_mask: pd.DataFrame | None = None,
    suspended_mask: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Compute A-share turnover-based TRIN & Log-TRIN excluding one-word limit-locked & halted stocks."""
    rets = returns_df.astype(float)
    amts = amounts_df.astype(float)

    active = rets.notna() & amts.notna() & (amts > 0.0)
    if locked_mask is not None:
        active = active & (~locked_mask.astype(bool))
    if suspended_mask is not None:
        active = active & (~suspended_mask.astype(bool))

    up_mask = active & (rets > 1e-6)
    dn_mask = active & (rets < -1e-6)

    n_up = up_mask.sum(axis=1).astype(float)
    n_dn = dn_mask.sum(axis=1).astype(float)
    amt_up = amts.where(up_mask, 0.0).sum(axis=1)
    amt_dn = amts.where(dn_mask, 0.0).sum(axis=1)

    adv_dec_ratio = n_up / safe_denom(n_dn)
    amt_ratio = amt_up / safe_denom(amt_dn)
    trin = adv_dec_ratio / safe_denom(amt_ratio)
    trin = trin.where(trin > 1e-12, np.nan)
    log_trin = np.log(trin)
    # Geometric 10D smoothing in log-space eliminates Jensen's inequality upward arithmetic bias
    trin_ma10 = np.exp(log_trin.rolling(window=10, min_periods=3).mean())

    return pd.DataFrame(
        {
            "trin": trin,
            "log_trin": log_trin,
            "trin_ma10": trin_ma10,
            "n_up": n_up,
            "n_down": n_dn,
        },
        index=rets.index,
    )


def compute_broken_limit_rate(broken_count: pd.Series, touched_count: pd.Series) -> pd.Series:
    """Percentage of stocks touching limit-up intraday that failed to seal at close."""
    return 100.0 * broken_count.astype(float) / safe_denom(touched_count.astype(float))


def compute_zweig_breadth_thrust(
    adv_count: pd.Series,
    dec_count: pd.Series,
    span: int = 10,
) -> pd.Series:
    """Zweig Breadth Thrust (ZBT): 10-day EMA of Advancing / (Advancing + Declining)."""
    adv = adv_count.astype(float)
    tot = adv + dec_count.astype(float)
    ratio = adv / safe_denom(tot)
    return compute_ema(ratio, span=span)


def compute_mcclellan_summation_index(
    adv_count: pd.Series,
    dec_count: pd.Series,
    total_count: pd.Series,
    window: int = 250,
) -> pd.Series:
    """Causal rolling 250D McClellan Summation Index centered around 1000."""
    osc = compute_normalized_mcclellan(adv_count, dec_count, total_count)
    return 1000.0 + osc.rolling(window=window, min_periods=20).sum() / 10.0
