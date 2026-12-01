"""TDD unit & integration tests reproducing 6 math audit fixes and 6 new institutional indicators."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import AssetClass, BarbellRole
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.operators.breadth import (
    compute_log_trin_ex_limit,
    compute_mcclellan_summation_index,
    compute_zweig_breadth_thrust,
)
from stock_monitor.operators.microstructure import (
    compute_bull_bear_vol_turnover_ratio,
    compute_volume_price_corr,
)
from stock_monitor.operators.normalization import score_crowding_regime_0_100
from stock_monitor.operators.regression import compute_right_skewed_rsrs
from stock_monitor.operators.trend import compute_drawdown_pct


def _dates(n: int) -> pd.DatetimeIndex:
    return pd.bdate_range("2025-01-02", periods=n)


def test_right_skewed_rsrs_never_flips_positive_when_beta_is_negative() -> None:
    """Bug Fix #1: Negative beta during choppy crash must NOT flip (-Z)*(-beta) into a positive buy score."""
    idx = _dates(120)
    rng = np.random.default_rng(11)
    # First 100 bars: normal positive relationship (High = 1.05 * Low + 0.5)
    low_arr = np.linspace(20.0, 30.0, 120) + rng.normal(0, 0.2, 120)
    high_arr = 1.05 * low_arr + 0.5
    # Final 20 bars: choppy breakdown where lows bounce slightly while highs compress downward (negative cov)
    tail_x = np.linspace(-1.0, 1.0, 20)
    low_arr[-20:] = 25.0 + tail_x + rng.normal(0, 0.05, 20)
    high_arr[-20:] = 27.0 - 0.8 * tail_x + rng.normal(0, 0.05, 20)

    rsrs = compute_right_skewed_rsrs(
        pd.Series(high_arr, index=idx),
        pd.Series(low_arr, index=idx),
        ols_window=18,
        zscore_window=80,
    )
    assert rsrs["beta"].iloc[-1] < 0.0
    assert rsrs["rsrs_z"].iloc[-1] < 0.0
    assert rsrs["right_skewed_rsrs"].iloc[-1] <= 0.0


def test_trin_ma10_uses_geometric_mean_eliminating_jensens_upward_bias() -> None:
    """Bug Fix #2: 5 days of TRIN=0.5 and 5 days of TRIN=2.0 must have 10D mean = 1.00, NOT 1.25."""
    idx = _dates(10)
    rets = pd.DataFrame({"S_UP": [0.02] * 10, "S_DN": [-0.02] * 10}, index=idx)
    # Alternate (Amt_Up=200, Amt_Dn=100 -> TRIN=0.5) and (Amt_Up=100, Amt_Dn=200 -> TRIN=2.0)
    amts = pd.DataFrame(
        {
            "S_UP": [200.0 if i % 2 == 0 else 100.0 for i in range(10)],
            "S_DN": [100.0 if i % 2 == 0 else 200.0 for i in range(10)],
        },
        index=idx,
    )
    out = compute_log_trin_ex_limit(rets, amts)
    assert out["trin_ma10"].iloc[-1] == pytest.approx(1.0, abs=1e-6)


def test_basket_synthesizer_renormalizes_weights_when_constituent_missing(tmp_path: Path) -> None:
    """Bug Fix #4: Missing early bars for a constituent must NOT collapse basket open/high/low by missing weight."""
    store = SQLiteStore(tmp_path / "synth.db")
    store.init_schema()
    cfg = load_app_config()
    uni = UniverseStore(cfg, store)

    spec = AssetSpec(
        symbol="SECTOR:TEST_IPO",
        name="Test Partial Listing Basket",
        asset_class=AssetClass.SECTOR_BASKET,
        barbell_role=BarbellRole.WATCHLIST,
        members=("600001.SH", "688999.SH"),
    )
    uni.upsert_asset(spec)

    idx = _dates(30).strftime("%Y-%m-%d")
    # 600001.SH trades all 30 days; 688999.SH only lists on day 15
    df_a = pd.DataFrame(
        {
            "symbol": "600001.SH",
            "trade_date": idx,
            "open": 10.0,
            "high": 10.2,
            "low": 9.8,
            "close": 10.0,
            "prev_close": 10.0,
            "volume": 1000.0,
            "amount": 1.0e8,
            "adj_factor": 1.0,
            "free_float_mv": 5.0e9,
            "is_st": 0,
            "listed_days": 500,
        }
    )
    df_b = df_a.iloc[15:].copy()
    df_b["symbol"] = "688999.SH"
    store.upsert_equity_bars(pd.concat([df_a, df_b], ignore_index=True))

    prov = MarketDataProvider(store, uni)
    bars = prov.get_asset_bars("SECTOR:TEST_IPO")
    # Before fix, Days 0..14 had weight=0.5 on missing B, collapsing low to ~500! Must stay ~980.
    assert float(bars["low"].iloc[5]) == pytest.approx(980.0, rel=0.02)
    assert float(bars["high"].iloc[5]) == pytest.approx(1020.0, rel=0.02)


def test_non_linear_crowding_regime_scoring_and_new_operators() -> None:
    """Bug Fix #5 & New Operators: Healthy trend zone vs washout vs overcrowded red zone."""
    # Washout (<12th pct) -> high contrarian score; Healthy mid-trend (55th pct) -> constructive; Mania (95th pct) -> low
    assert score_crowding_regime_0_100(8.0, trend_up=False) >= 75.0
    assert score_crowding_regime_0_100(55.0, trend_up=True) >= 65.0
    assert score_crowding_regime_0_100(95.0, trend_up=True) <= 22.0

    idx = _dates(40)
    close = pd.Series(np.linspace(100.0, 125.0, 40), index=idx)
    amt = pd.Series(np.linspace(1.0e9, 2.5e9, 40), index=idx)
    vpc = compute_volume_price_corr(close, amt, window=20)
    assert vpc.iloc[-1] > 0.85

    # Drawdown from peak
    peak_then_dip = pd.Series([100.0, 110.0, 105.0, 99.0], index=_dates(4))
    dd = compute_drawdown_pct(peak_then_dip, window=4)
    assert dd.iloc[-1] == pytest.approx(-10.0)

    # Zweig Breadth Thrust & McClellan Summation Index
    adv = pd.Series([1500] * 15 + [4200] * 10, index=_dates(25))
    dec = pd.Series([3500] * 15 + [800] * 10, index=_dates(25))
    tot = adv + dec
    zbt = compute_zweig_breadth_thrust(adv, dec)
    msi = compute_mcclellan_summation_index(adv, dec, tot)
    assert zbt.iloc[-1] > 0.615
    assert np.isfinite(msi.iloc[-1])

    # Huatai Bull-Bear Volatility / Turnover Ratio
    rets = pd.Series(np.sin(np.arange(40)) * 0.015, index=idx)
    turn = pd.Series(2.5, index=idx)
    bb_ratio = compute_bull_bear_vol_turnover_ratio(rets, turn, window=20)
    assert bb_ratio.iloc[-1] > 0.0


def test_full_cockpit_exposes_all_6_new_institutional_indicators(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "full_new.db")
    store.init_schema()
    cfg = load_app_config()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap = engine.seed_demo_and_compute(scenario="balanced", lookback_days=280)

    broad_ids = {r.indicator_id for r in snap.modules["broad_market"].readings}
    smart_ids = {r.indicator_id for r in snap.modules["smart_money"].readings}
    tech_ids = {r.indicator_id for r in snap.modules["tech_offense"].readings}
    div_ids = {r.indicator_id for r in snap.modules["dividend_defense"].readings}
    barbell_ids = {r.indicator_id for r in snap.modules["barbell"].readings}

    assert {"M1.09", "M1.10"} <= broad_ids
    assert "M2.17" in smart_ids
    assert "M3.24" in tech_ids
    assert "M4.31" in div_ids
    assert "M5.35" in barbell_ids

    # Check Dividend Golden Pit Dip checklist rule exists
    rule_ids = {c.rule_id for c in snap.modules["dividend_defense"].checklist}
    assert "DIV_ENTRY_GOLDEN_PIT_DIP" in rule_ids

    # Check Barbell Risk-Parity & Risk Contribution metadata on M5.35
    m35 = next(r for r in snap.modules["barbell"].readings if r.indicator_id == "M5.35")
    assert 0.0 < m35.extra["risk_parity_tech_pct"] < 50.0  # Tech has higher vol -> <50% risk-parity weight
    assert 0.0 <= m35.extra["active_tech_risk_contrib_pct"] <= 100.0
