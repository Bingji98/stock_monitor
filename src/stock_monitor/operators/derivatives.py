"""Derivatives & futures operators: dividend-adjusted basis, term slope, OI resonance, net short ratio."""

from __future__ import annotations

import numpy as np
import pandas as pd

from stock_monitor.operators.normalization import safe_denom


def compute_annualized_basis_pct(
    futures_price: pd.Series,
    spot_price: pd.Series,
    dte_days: pd.Series,
    expected_div_pts: pd.Series | float = 0.0,
) -> pd.Series:
    """Compute dividend-adjusted annualized basis (%) guarding against DTE <= 0 or unobserved 0 price."""
    raw_fut = futures_price.astype(float)
    fut = raw_fut.where(raw_fut > 0.0, np.nan)
    spot = spot_price.astype(float)
    dte = dte_days.astype(float).where(dte_days.astype(float) > 0.0, np.nan)
    adj_basis = fut + expected_div_pts - spot
    return 100.0 * (adj_basis / safe_denom(spot)) * (365.0 / dte)


def compute_term_structure_slope(
    far_ann_basis: pd.Series,
    front_ann_basis: pd.Series,
) -> pd.Series:
    """Difference between far-quarter and front-month annualized basis (%)."""
    return far_ann_basis.astype(float) - front_ann_basis.astype(float)


def classify_oi_price_basis_resonance(
    spot_price: pd.Series,
    total_oi: pd.Series,
    ann_basis: pd.Series,
) -> pd.Series:
    """Classify 3D futures state across Price change, Open Interest change, and Basis change."""
    dp = spot_price.astype(float).pct_change()
    doi = total_oi.astype(float).pct_change()
    db = ann_basis.astype(float).diff()
    b_lvl = ann_basis.astype(float)

    states: list[str] = []
    for p_chg, oi_chg, b_chg, b_cur in zip(
        dp.to_numpy(), doi.to_numpy(), db.to_numpy(), b_lvl.to_numpy()
    ):
        if np.isnan(p_chg) or np.isnan(oi_chg) or np.isnan(b_chg):
            states.append("warmup")
        elif p_chg < -0.008 and oi_chg > 0.04 and b_chg < -0.5:
            states.append("panic_short_build")
        elif oi_chg < -0.04 and b_chg > 0.3:
            states.append("short_covering_bottom")
        elif p_chg > 0.008 and oi_chg > 0.03 and (b_cur > 0.0 or b_chg > 0.5):
            states.append("bullish_long_build")
        elif p_chg > 0.005 and oi_chg < -0.04:
            states.append("rally_long_profit_taking")
        else:
            states.append("neutral_equilibrium")
    return pd.Series(states, index=spot_price.index)


def compute_net_short_ratio(
    top20_long: pd.Series,
    top20_short: pd.Series,
    total_oi: pd.Series,
) -> pd.Series:
    """CFFEX Top-20 clearing members net short positioning as % of total Open Interest."""
    return 100.0 * (top20_short.astype(float) - top20_long.astype(float)) / safe_denom(
        total_oi.astype(float)
    )


def compute_realized_volatility_pct(
    close: pd.Series,
    window: int = 20,
    trading_days: int = 252,
) -> pd.Series:
    """Compute strictly causal annualized close-to-close realized volatility (%)."""
    px = close.astype(float).where(close.astype(float) > 0.0, np.nan)
    log_ret = np.log(px / px.shift(1))
    min_p = max(10, (window * 3) // 4)
    return 100.0 * np.sqrt(float(trading_days)) * log_ret.rolling(window, min_periods=min_p).std()


def compute_volatility_risk_premium(
    iv_pct: pd.Series,
    rv_pct: pd.Series,
) -> pd.Series:
    """Compute causal Volatility Risk Premium `VRP = IV (%) - RV (%)` in percentage points (`pp`)."""
    if iv_pct.empty or rv_pct.empty:
        return pd.Series(dtype=float)
    rv_aligned = rv_pct.astype(float).reindex(iv_pct.index).ffill()
    return iv_pct.astype(float) - rv_aligned


def compute_roll_safe_futures_returns(
    fut_df: pd.DataFrame,
    price_col: str = "front_price",
    dte_col: str = "front_dte",
    max_abs_roll_jump: float = 0.115,
) -> pd.Series:
    """Compute daily futures percentage returns neutralizing contract-roll basis jumps.

    Neutralizes single-session contract-switch jumps when:
      1. `front_dte` jumps upward by > 4 days (active contract roll),
      2. `front_contract` changes from the previous trading session, or
      3. An unlabelled continuous contract exhibits an abnormal > `max_abs_roll_jump` basis step.
    """
    if fut_df.empty or price_col not in fut_df.columns:
        return pd.Series(dtype=float)
    raw_px = fut_df[price_col].astype(float)
    px = raw_px.where(raw_px > 0.0, np.nan)
    ret = px.ffill().pct_change()
    roll_mask = pd.Series(False, index=fut_df.index, dtype=bool)
    if dte_col in fut_df.columns:
        dte = fut_df[dte_col].astype(float)
        prev_dte = dte.where(px.notna()).ffill().shift(1)
        roll_mask = roll_mask | (dte > (prev_dte + 4.0))
    if "front_contract" in fut_df.columns:
        raw_fc = fut_df["front_contract"].where(px.notna()).ffill()
        prev_fc = raw_fc.shift(1)
        valid_fc = raw_fc.notna() & prev_fc.notna() & (raw_fc != "") & (prev_fc != "")
        roll_mask = roll_mask | (valid_fc & (raw_fc.astype(str) != prev_fc.astype(str)))
    roll_mask = roll_mask | (ret.abs() > max_abs_roll_jump)
    return ret.where(~roll_mask, 0.0).where(px.notna())


def compute_roll_adjusted_futures_close(
    fut_df: pd.DataFrame,
    price_col: str = "front_price",
    dte_col: str = "front_dte",
    max_abs_roll_jump: float = 0.115,
) -> pd.Series:
    """Reconstruct a roll-gap-free continuous futures price series anchored to the latest positive trading price."""
    if fut_df.empty or price_col not in fut_df.columns:
        return pd.Series(dtype=float)
    raw_px = fut_df[price_col].astype(float)
    pos_px = raw_px.where(raw_px > 0.0, np.nan)
    clean_px = pos_px.dropna()
    if clean_px.empty:
        return pd.Series(np.nan, index=fut_df.index, dtype=float)
    safe_ret = compute_roll_safe_futures_returns(
        fut_df, price_col=price_col, dte_col=dte_col, max_abs_roll_jump=max_abs_roll_jump
    )
    cum_idx = (1.0 + safe_ret.fillna(0.0)).cumprod()
    last_valid_idx = clean_px.index[-1]
    last_cum = float(cum_idx.loc[last_valid_idx])
    if last_cum <= 1e-12:
        return pos_px
    adj_px = float(clean_px.iloc[-1]) * (cum_idx / last_cum)
    return adj_px.where(pos_px.notna(), np.nan)
