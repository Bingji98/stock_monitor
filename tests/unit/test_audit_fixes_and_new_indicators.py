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

    # Check Barbell Risk-Parity & Risk Contribution metadata on M5.35 (exact Euler conservation)
    m35 = next(r for r in snap.modules["barbell"].readings if r.indicator_id == "M5.35")
    assert 0.0 < m35.extra["risk_parity_tech_pct"] < 50.0  # Tech has higher vol -> <50% risk-parity weight
    tech_rc = m35.extra["active_tech_risk_contrib_pct"]
    div_rc = m35.extra["active_dividend_risk_contrib_pct"]
    assert -50.0 <= tech_rc <= 150.0
    assert tech_rc + div_rc == pytest.approx(100.0, abs=0.02)


def test_m535_uncapped_euler_risk_share_negative_correlation_and_axis_spec(tmp_path: Path) -> None:
    """Under strong negative correlation (rho < -sigma_D/sigma_T), M5.35 must preserve >100% Euler share & negative Dividend hedge offset."""
    from stock_monitor.catalog import INDICATORS_BY_ID, build_template_params
    from stock_monitor.data.provider import MarketDataProvider
    from stock_monitor.domain.chart_spec import get_indicator_axis_spec
    from stock_monitor.domain.enums import SignalState
    from stock_monitor.domain.signals import ScoreCard
    from stock_monitor.i18n import localize_snapshot
    from stock_monitor.modules.barbell import evaluate_barbell_module

    # 1. Chart spec: pivot_anchored without hard 0/100 ceiling + 100% Hedge Offset ref line
    ax = get_indicator_axis_spec("M5.35")
    assert ax.mode == "pivot_anchored"
    assert ax.pivot == pytest.approx(75.0)
    assert ax.hard_min is None and ax.hard_max is None
    ref_map = {r.value: (r.label_zh, r.label_en, r.tone) for r in ax.ref_lines}
    assert 75.0 in ref_map and 82.0 in ref_map
    assert ref_map[100.0] == ("100%红利反向减震线", "100% Hedge Offset", "bull")

    # 2. Construct exact negative-correlation return series: sigma_T ~ 40%, sigma_D ~ 10%, rho ~ -0.5
    rng = np.random.default_rng(42)
    n = 90
    dts = pd.bdate_range("2026-08-01", periods=n)
    z1 = rng.standard_normal(n)
    z2 = rng.standard_normal(n)
    # Orthogonalize exact sample correlation over trailing 20 sessions
    z1_tail = z1[-20:] - z1[-20:].mean()
    z2_tail = z2[-20:] - z2[-20:].mean()
    z2_orth = z2_tail - (np.dot(z1_tail, z2_tail) / np.dot(z1_tail, z1_tail)) * z1_tail
    z1_u = z1_tail / np.std(z1_tail, ddof=1)
    z2_u = z2_orth / np.std(z2_orth, ddof=1)
    rho = -0.5
    rt_tail = (0.40 / np.sqrt(252.0)) * z1_u
    rd_tail = (0.10 / np.sqrt(252.0)) * (rho * z1_u + np.sqrt(1.0 - rho**2) * z2_u)
    rt = np.concatenate([rng.normal(0.0, 0.40 / np.sqrt(252.0), n - 20), rt_tail])
    rd = np.concatenate([rng.normal(0.0, 0.10 / np.sqrt(252.0), n - 20), rd_tail])
    tech_c = pd.Series(1000.0 * np.cumprod(1.0 + rt), index=dts)
    div_c = pd.Series(1000.0 * np.cumprod(1.0 + rd), index=dts)

    cfg = load_app_config(Path(__file__).resolve().parents[2] / "config")
    store = SQLiteStore(tmp_path / "m535_neg_corr.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    provider = MarketDataProvider(store=store, universe=uni)
    sc = ScoreCard("x", "X", 50.0, SignalState.NEUTRAL_HOLD, "", ())
    bb_card, _ = evaluate_barbell_module(
        provider,
        cfg,
        broad_card=sc,
        smart_card=sc,
        tech_card=sc,
        div_card=sc,
        smart_meta={"is_double_kill": False},
        tech_meta={"tech_composite_close": tech_c},
        div_meta={"div_close": div_c},
    )
    r35 = next(r for r in bb_card.readings if r.indicator_id == "M5.35")
    # Exact analytic Euler share for (40%, 10%, -0.5): (1600 - 200) / (1600 + 100 - 400) = 1400/1300 = 107.69%
    assert r35.extra["active_tech_risk_contrib_pct"] == pytest.approx(107.69, abs=0.4)
    assert r35.extra["active_dividend_risk_contrib_pct"] == pytest.approx(-7.69, abs=0.4)
    assert r35.extra["active_tech_risk_contrib_pct"] + r35.extra["active_dividend_risk_contrib_pct"] == pytest.approx(100.0, abs=0.02)
    assert r35.raw_value > 100.0

    # 3. Catalog & i18n hedge-offset explanations
    params = build_template_params(cfg)
    cat_zh = INDICATORS_BY_ID["M5.35"].render(lang="zh", params=params)
    cat_en = INDICATORS_BY_ID["M5.35"].render(lang="en", params=params)
    assert "100%" in cat_zh["meaning"] + cat_zh["signals"]["pitfall"]
    assert "100%" in cat_en["meaning"] + cat_en["signals"]["pitfall"]

    snap_dict = {
        "recommended_regime": "balanced_barbell",
        "modules": {"barbell": {"title": "B", "score": 50.0, "state": "neutral_hold", "summary": "", "readings": [r35.to_dict()], "checklist": []}},
    }
    zh_r35 = localize_snapshot(snap_dict, "zh")["modules"]["barbell"]["readings"][0]
    en_r35 = localize_snapshot(snap_dict, "en")["modules"]["barbell"]["readings"][0]
    assert "红利反向减震" in zh_r35["interpretation"] and "红利反向减震" in zh_r35["extra"]["context_note"]
    assert "hedge offset" in en_r35["interpretation"].lower()
    assert "hedge offset" in en_r35["extra"]["context_note"].lower()

    # 4. Edge-case hardening for _m535_hedge_note (no -0.0%, rejects NaN/Inf/bool, cached fallback)
    from stock_monitor.i18n import _m535_hedge_note

    assert _m535_hedge_note({"active_tech_risk_contrib_pct": 100.01, "active_dividend_risk_contrib_pct": -0.01}, "zh") == " · 红利反向减震 -0.01%"
    assert _m535_hedge_note({"active_tech_risk_contrib_pct": 100.01}, "en") == " · Dividend hedge offset -0.01%"
    assert _m535_hedge_note({"active_tech_risk_contrib_pct": 100.0, "active_dividend_risk_contrib_pct": 0.0}, "zh") == ""
    assert _m535_hedge_note({"active_tech_risk_contrib_pct": float("nan")}, "zh") == ""
    assert _m535_hedge_note({"active_tech_risk_contrib_pct": float("inf")}, "en") == ""
    assert _m535_hedge_note({"active_tech_risk_contrib_pct": True}, "zh") == ""
    assert _m535_hedge_note({"active_tech_risk_contrib_pct": 107.69, "active_dividend_risk_contrib_pct": True}, "en") == " · Dividend hedge offset -7.69%"
    assert _m535_hedge_note({"active_tech_risk_contrib_pct": 107.69, "active_dividend_risk_contrib_pct": float("nan")}, "zh") == " · 红利反向减震 -7.69%"

