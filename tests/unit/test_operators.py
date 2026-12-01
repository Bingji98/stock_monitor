"""Unit tests for pure vectorized operators, edge-case guards, and causal invariance."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from stock_monitor.operators.breadth import (
    compute_broken_limit_rate,
    compute_log_trin_ex_limit,
    compute_nh_nl_pct,
    compute_normalized_mcclellan,
    compute_pct_above_ma,
)
from stock_monitor.operators.derivatives import (
    classify_oi_price_basis_resonance,
    compute_annualized_basis_pct,
    compute_net_short_ratio,
    compute_term_structure_slope,
)
from stock_monitor.operators.microstructure import (
    compute_amihud_illiq,
    compute_mean_pairwise_corr,
    compute_realized_vol_ann,
    compute_top_k_turnover_concentration,
)
from stock_monitor.operators.normalization import (
    rolling_percentile_causal,
    rolling_zscore_causal,
    to_polarity_score_0_100,
    winsorize_mad_causal,
)
from stock_monitor.operators.regression import compute_right_skewed_rsrs
from stock_monitor.operators.trend import (
    compute_atr,
    compute_bias_pct,
    compute_ema,
    compute_llt,
    compute_relative_strength,
    compute_rrg_coordinates,
    compute_rsi,
    compute_sharpe_momentum,
    compute_sma,
)


def _date_index(n: int) -> pd.DatetimeIndex:
    return pd.bdate_range("2023-01-02", periods=n)


def test_sma_ema_bias_rsi_atr_and_interior_nan_recovery_in_llt() -> None:
    idx = _date_index(80)
    close = pd.Series(np.linspace(100.0, 140.0, 80), index=idx)
    sma20 = compute_sma(close, 20)
    assert sma20.isna().sum() == 19
    assert sma20.iloc[-1] < close.iloc[-1]

    ema20 = compute_ema(close, 20)
    assert np.isfinite(ema20.iloc[-1])

    bias = compute_bias_pct(close, 20)
    assert bias.iloc[-1] > 0.0

    # Inject a 4-day interior halt (NaN) into close and ensure LLT recovers cleanly
    close_with_halt = close.copy()
    close_with_halt.iloc[30:34] = np.nan
    llt = compute_llt(close_with_halt, period=20)
    assert np.isfinite(llt.iloc[-1])
    assert llt.iloc[-1] > llt.iloc[25]

    # RSI on steady uptrend approaches upper range without Inf; flat series yields NaN (not Inf)
    rsi_up = compute_rsi(close, 14)
    assert 70.0 < rsi_up.iloc[-1] <= 100.0
    flat = pd.Series(50.0, index=idx)
    rsi_flat = compute_rsi(flat, 14)
    assert not np.isinf(rsi_flat).any()

    # ATR
    high = close + 1.5
    low = close - 1.5
    atr = compute_atr(high, low, close, 14)
    assert atr.iloc[-1] == pytest.approx(3.0, rel=0.05)


def test_rrg_sharpe_and_relative_strength_quadrants() -> None:
    idx = _date_index(120)
    bench = pd.Series(100.0 * np.cumprod(1.0 + np.full(120, 0.001)), index=idx)
    leader = pd.Series(100.0 * np.cumprod(1.0 + np.full(120, 0.003)), index=idx)
    laggard = pd.Series(100.0 * np.cumprod(1.0 + np.full(120, -0.001)), index=idx)

    rs = compute_relative_strength(leader, bench)
    assert rs.iloc[-1] > rs.iloc[0]

    rrg_lead = compute_rrg_coordinates(leader, bench, window=14)
    rrg_lag = compute_rrg_coordinates(laggard, bench, window=14)
    assert set(rrg_lead.columns) == {"rs_ratio", "rs_momentum", "quadrant"}
    assert rrg_lead["rs_ratio"].iloc[-1] > 100.0
    assert rrg_lag["rs_ratio"].iloc[-1] < 100.0
    assert rrg_lead["quadrant"].iloc[-1] in {"Leading", "Weakening"}
    assert rrg_lag["quadrant"].iloc[-1] in {"Lagging", "Improving"}

    # Sharpe momentum handles zero volatility safely with NaN instead of Inf
    sharpe_ok = compute_sharpe_momentum(leader + np.sin(np.arange(120)), window=20)
    assert np.isfinite(sharpe_ok.iloc[-1])
    sharpe_flat = compute_sharpe_momentum(pd.Series(100.0, index=idx), window=20)
    assert np.isnan(sharpe_flat.iloc[-1])


def test_right_skewed_rsrs_handles_uptrend_and_zero_variance_lows() -> None:
    rng = np.random.default_rng(42)
    idx = _date_index(160)
    low_steps = rng.uniform(0.05, 0.25, 160)
    low = pd.Series(10.0 + np.cumsum(low_steps), index=idx)
    # Continuous high-to-low elasticity expanding from 1.0x to 1.45x in the final 25 bars
    beta_mult = np.where(np.arange(160) >= 135, 1.45, 1.00)
    high = pd.Series(10.3 + np.cumsum(low_steps * beta_mult), index=idx)

    rsrs = compute_right_skewed_rsrs(high, low, ols_window=18, zscore_window=80)
    assert set(rsrs.columns) == {"beta", "r2", "rsrs_z", "right_skewed_rsrs"}
    assert rsrs["beta"].isna().sum() == 17
    assert rsrs["right_skewed_rsrs"].iloc[-1] > 0.5

    # Degenerate constant low series -> zero variance -> emits NaN, never raises LinAlgError or Inf
    flat_low = pd.Series(10.0, index=idx)
    flat_high = pd.Series(10.5, index=idx)
    deg = compute_right_skewed_rsrs(flat_high, flat_low, ols_window=18, zscore_window=80)
    assert not np.isinf(deg["right_skewed_rsrs"]).any()
    assert deg["beta"].isna().all()


def test_breadth_operators_and_ashare_log_trin_ex_limit() -> None:
    idx = _date_index(60)
    # 5-stock synthetic panel: 2 sealed limit-up (tiny turnover), 2 normal up, 1 heavy-sell down
    closes = pd.DataFrame(
        {
            "S1": np.linspace(10, 16, 60),
            "S2": np.linspace(20, 32, 60),
            "S3": np.linspace(15, 22, 60),
            "S4": np.linspace(12, 18, 60),
            "S5": np.linspace(30, 18, 60),
        },
        index=idx,
    )
    pct_ma20 = compute_pct_above_ma(closes, window=20)
    assert pct_ma20.iloc[-1] == pytest.approx(80.0)

    nh_nl = compute_nh_nl_pct(closes, window=20)
    assert nh_nl.iloc[-1] == pytest.approx(60.0)  # 4 highs (80%) - 1 low (20%) = +60%

    mcc = compute_normalized_mcclellan(
        adv_count=pd.Series(3500, index=idx),
        dec_count=pd.Series(1500, index=idx),
        total_count=pd.Series(5000, index=idx),
    )
    assert np.isfinite(mcc.iloc[-1])

    # Log-TRIN excluding one-word limit-locked & suspended stocks
    rets = pd.DataFrame(
        {"S1": [0.10], "S2": [0.10], "S3": [0.03], "S4": [0.02], "S5": [-0.04]},
        index=[idx[0]],
    )
    amounts = pd.DataFrame(
        # S1 & S2 are one-word limit-up with tiny locked turnover (1.0 each); S3 & S4 have 500 each; S5 has 200
        {"S1": [1.0], "S2": [1.0], "S3": [500.0], "S4": [500.0], "S5": [200.0]},
        index=[idx[0]],
    )
    locked = pd.DataFrame(
        {"S1": [True], "S2": [True], "S3": [False], "S4": [False], "S5": [False]},
        index=[idx[0]],
    )
    suspended = pd.DataFrame(False, index=[idx[0]], columns=rets.columns)

    trin_df = compute_log_trin_ex_limit(rets, amounts, locked_mask=locked, suspended_mask=suspended)
    # Excluding S1 & S2: N_up=2, N_down=1; Amt_up=1000, Amt_down=200 -> TRIN = (2/1)/(1000/200) = 2 / 5 = 0.4 < 1 (Log-TRIN < 0!)
    # Without excluding S1 & S2, TRIN would be (4/1)/(1002/200) = 0.80 (distorted upward)
    assert trin_df["trin"].iloc[0] == pytest.approx(0.4)
    assert trin_df["log_trin"].iloc[0] == pytest.approx(np.log(0.4))

    # Zero declining stocks -> NaN, never Inf
    all_up_rets = pd.DataFrame({"S1": [0.02], "S2": [0.03]}, index=[idx[0]])
    all_up_amt = pd.DataFrame({"S1": [100.0], "S2": [200.0]}, index=[idx[0]])
    trin_zero = compute_log_trin_ex_limit(all_up_rets, all_up_amt)
    assert np.isnan(trin_zero["trin"].iloc[0])

    # Broken limit rate with 0 attempts -> NaN (not 0.0)
    broken = compute_broken_limit_rate(
        broken_count=pd.Series([0, 3], index=idx[:2]),
        touched_count=pd.Series([0, 10], index=idx[:2]),
    )
    assert np.isnan(broken.iloc[0])
    assert broken.iloc[1] == pytest.approx(30.0)


def test_microstructure_operators_handle_zero_turnover_and_concentration() -> None:
    idx = _date_index(30)
    rets = pd.DataFrame(
        {f"S{i}": np.sin(np.arange(30) * 0.2 + i * 0.1) * 0.02 for i in range(20)},
        index=idx,
    )
    amounts = pd.DataFrame(
        {f"S{i}": (1000.0 if i == 0 else 20.0) for i in range(20)},
        index=idx,
    )
    # Inject a suspended 0-amount cell -> ILLIQ must stay finite (ignores 0-amount stock)
    amounts.loc[idx[5], "S3"] = 0.0
    illiq = compute_amihud_illiq(rets, amounts)
    assert np.isfinite(illiq.iloc[5])
    assert not np.isinf(illiq).any()

    # Top 5% of 20 stocks = top 1 stock = 1000 / (1000 + 19*20) = 1000 / 1380 = 72.46%
    conc = compute_top_k_turnover_concentration(amounts, top_fraction=0.05)
    assert conc.iloc[0] == pytest.approx(100.0 * 1000.0 / 1380.0)

    corr = compute_mean_pairwise_corr(rets, window=15)
    assert corr.isna().sum() == 14
    assert -1.0 <= corr.iloc[-1] <= 1.0

    rvol = compute_realized_vol_ann(rets["S0"], window=20)
    assert rvol.isna().sum() == 19
    assert rvol.iloc[-1] > 0.0


def test_derivatives_basis_oi_resonance_and_net_short_ratio() -> None:
    idx = _date_index(6)
    spot = pd.Series([1000.0, 990.0, 960.0, 955.0, 980.0, 985.0], index=idx)
    fut = pd.Series([995.0, 978.0, 940.0, 950.0, 982.0, 985.0], index=idx)
    dte = pd.Series([30, 29, 28, 27, 26, 0], index=idx)  # Last day DTE == 0 -> NaN guard

    ann_basis = compute_annualized_basis_pct(fut, spot, dte, expected_div_pts=0.0)
    assert ann_basis.iloc[0] < 0.0
    assert ann_basis.iloc[4] > 0.0
    assert np.isnan(ann_basis.iloc[5])  # Expiry day DTE=0 safely returns NaN

    slope = compute_term_structure_slope(
        far_ann_basis=pd.Series([-8.0, -9.0], index=idx[:2]),
        front_ann_basis=pd.Series([-15.0, -5.0], index=idx[:2]),
    )
    assert slope.iloc[0] == pytest.approx(7.0)
    assert slope.iloc[1] == pytest.approx(-4.0)

    oi = pd.Series([100000.0, 115000.0, 130000.0, 108000.0, 118000.0, 118000.0], index=idx)
    states = classify_oi_price_basis_resonance(spot, oi, ann_basis)
    # Bar 2: price falls sharply, OI surges, basis widens more negative -> panic_short_build
    assert states.iloc[2] == "panic_short_build"
    # Bar 3: price stabilizes/dips slightly while OI drops sharply & basis narrows -> short_covering_bottom
    assert states.iloc[3] == "short_covering_bottom"
    # Bar 4: price rises + OI rises + basis turns positive -> bullish_long_build
    assert states.iloc[4] == "bullish_long_build"

    nsr = compute_net_short_ratio(
        top20_long=pd.Series([80000.0, 50000.0], index=idx[:2]),
        top20_short=pd.Series([100000.0, 50000.0], index=idx[:2]),
        total_oi=pd.Series([150000.0, 0.0], index=idx[:2]),
    )
    assert nsr.iloc[0] == pytest.approx(100.0 * 20000.0 / 150000.0)
    assert np.isnan(nsr.iloc[1])


def test_causal_rolling_normalization_truncated_future_invariance() -> None:
    """CRITICAL: Future shock at T > K must NEVER alter historical percentiles/Z-scores at T <= K."""
    rng = np.random.default_rng(7)
    idx = _date_index(200)
    full_series = pd.Series(rng.normal(0.0, 1.0, 200), index=idx)
    # Inject massive future regime shock after bar 120
    full_series.iloc[121:] = full_series.iloc[121:] * 50.0 + 100.0

    trunc_series = full_series.iloc[:120].copy()

    pct_full = rolling_percentile_causal(full_series, window=80, min_periods=30)
    pct_trunc = rolling_percentile_causal(trunc_series, window=80, min_periods=30)
    np.testing.assert_allclose(pct_full.iloc[:120].to_numpy(), pct_trunc.to_numpy(), equal_nan=True)

    z_full = rolling_zscore_causal(winsorize_mad_causal(full_series, window=80), window=80, min_periods=30)
    z_trunc = rolling_zscore_causal(winsorize_mad_causal(trunc_series, window=80), window=80, min_periods=30)
    np.testing.assert_allclose(z_full.iloc[:120].to_numpy(), z_trunc.to_numpy(), equal_nan=True)

    assert to_polarity_score_0_100(80.0, higher_is_bullish=True) == pytest.approx(80.0)
    assert to_polarity_score_0_100(80.0, higher_is_bullish=False) == pytest.approx(20.0)
    assert to_polarity_score_0_100(None, higher_is_bullish=True) is None
