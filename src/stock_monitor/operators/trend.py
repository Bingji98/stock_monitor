"""Pure vectorized trend, momentum, LLT filter, RSI, ATR, and causal RRG operators."""

from __future__ import annotations

import numpy as np
import pandas as pd

from stock_monitor.operators.normalization import rolling_zscore_causal, safe_denom


def compute_sma(series: pd.Series, window: int) -> pd.Series:
    """Simple moving average with strict min_periods."""
    return series.astype(float).rolling(window=window, min_periods=window).mean()


def compute_ema(series: pd.Series, span: int) -> pd.Series:
    """Exponential moving average preserving leading NaNs."""
    s = series.astype(float)
    return s.ewm(span=span, adjust=False, min_periods=1).mean().where(s.notna())


def compute_bias_pct(close: pd.Series, window: int = 20) -> pd.Series:
    """Percentage deviation (BIAS) from N-day simple moving average."""
    ma = compute_sma(close, window)
    return 100.0 * (close.astype(float) - ma) / safe_denom(ma)


def compute_llt(close: pd.Series, period: int = 20) -> pd.Series:
    """2nd-order Low-Lag Trendline (LLT) IIR filter resilient to interior NaN halts."""
    s = close.astype(float)
    vals = s.to_numpy(copy=True)
    n = len(vals)
    out = np.full(n, np.nan, dtype=float)

    valid_idx = np.flatnonzero(~np.isnan(vals))
    if len(valid_idx) == 0:
        return pd.Series(out, index=s.index, name=s.name)

    start = int(valid_idx[0])
    # Forward-fill interior gaps strictly after first valid bar to prevent permanent IIR NaN lock
    filled = vals.copy()
    for i in range(start + 1, n):
        if np.isnan(filled[i]):
            filled[i] = filled[i - 1]

    a = 2.0 / (period + 1.0)
    c0 = a - (a * a) / 4.0
    c1 = (a * a) / 2.0
    c2 = -(a - 0.75 * a * a)
    d1 = 2.0 * (1.0 - a)
    d2 = -((1.0 - a) ** 2)

    out[start] = filled[start]
    if start + 1 < n:
        out[start + 1] = filled[start + 1]
    for t in range(start + 2, n):
        out[t] = (
            c0 * filled[t]
            + c1 * filled[t - 1]
            + c2 * filled[t - 2]
            + d1 * out[t - 1]
            + d2 * out[t - 2]
        )
    return pd.Series(out, index=s.index, name=s.name)


def compute_rsi(close: pd.Series, window: int = 14) -> pd.Series:
    """Wilder's RSI returning NaN on zero-movement flat windows instead of Inf."""
    delta = close.astype(float).diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / window, adjust=False, min_periods=window).mean()
    avg_loss = loss.ewm(alpha=1.0 / window, adjust=False, min_periods=window).mean()

    total_move = avg_gain + avg_loss
    rsi = 100.0 * avg_gain / safe_denom(total_move)
    return rsi


def compute_atr(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14) -> pd.Series:
    """Wilder's exponentially smoothed Average True Range (ATR) avoiding rolling-window cliff jumps."""
    h = high.astype(float)
    l = low.astype(float)
    prev_c = close.astype(float).shift(1)
    tr = pd.concat(
        [(h - l).abs(), (h - prev_c).abs(), (l - prev_c).abs()],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1.0 / window, adjust=False, min_periods=window).mean()


def compute_drawdown_pct(close: pd.Series, window: int = 250) -> pd.Series:
    """Percentage drawdown (<= 0%) from causal rolling N-day peak close."""
    s = close.astype(float)
    roll_peak = s.rolling(window=window, min_periods=1).max()
    return 100.0 * (s / safe_denom(roll_peak) - 1.0)


def compute_relative_strength(asset_close: pd.Series, bench_close: pd.Series) -> pd.Series:
    """Relative Strength (RS) normalized to 100 at the first valid shared bar."""
    raw_rs = asset_close.astype(float) / safe_denom(bench_close.astype(float))
    valid = raw_rs.dropna()
    if valid.empty:
        return raw_rs
    base = float(valid.iloc[0])
    if abs(base) < 1e-12:
        return pd.Series(np.nan, index=raw_rs.index)
    return 100.0 * raw_rs / base


def compute_rrg_coordinates(
    asset_close: pd.Series,
    bench_close: pd.Series,
    window: int = 14,
) -> pd.DataFrame:
    """Causal Relative Rotation Graph (RRG) RS-Ratio, RS-Momentum, and 4-quadrant labels."""
    rs = compute_relative_strength(asset_close, bench_close)
    rs_smooth = compute_ema(rs, span=window)
    norm_win = max(window * 3, 30)
    rs_z = rolling_zscore_causal(rs_smooth, window=norm_win, min_periods=window)
    rs_ratio = 100.0 + 10.0 * rs_z

    mom_step = max(1, window // 3)
    mom_raw = rs_ratio.diff(mom_step)
    mom_z = rolling_zscore_causal(mom_raw, window=norm_win, min_periods=window)
    rs_momentum = 100.0 + 10.0 * mom_z

    quadrants: list[str] = []
    for r_val, m_val in zip(rs_ratio.to_numpy(), rs_momentum.to_numpy()):
        if np.isnan(r_val) or np.isnan(m_val):
            quadrants.append("Warmup")
        elif r_val >= 100.0 and m_val >= 100.0:
            quadrants.append("Leading")
        elif r_val >= 100.0 and m_val < 100.0:
            quadrants.append("Weakening")
        elif r_val < 100.0 and m_val < 100.0:
            quadrants.append("Lagging")
        else:
            quadrants.append("Improving")

    return pd.DataFrame(
        {
            "rs_ratio": rs_ratio,
            "rs_momentum": rs_momentum,
            "quadrant": quadrants,
        },
        index=asset_close.index,
    )


def compute_sharpe_momentum(close: pd.Series, window: int = 20) -> pd.Series:
    """Risk-adjusted momentum (annualized return / vol) over rolling window."""
    ret = close.astype(float).pct_change()
    mean_r = ret.rolling(window=window, min_periods=window).mean()
    std_r = ret.rolling(window=window, min_periods=window).std(ddof=1)
    return (mean_r / safe_denom(std_r)) * np.sqrt(252.0)
