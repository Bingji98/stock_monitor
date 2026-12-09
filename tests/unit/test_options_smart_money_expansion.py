"""TDD suite for Module 2 Options & Futures Smart Money rebalancing (M2.09 - M2.18, schema v10).

Verifies:
1. Futures bloat trimmed from 6 cards down to 3 index-futures cards (M2.09, M2.10, merged M2.11);
   commodity futures card retired from Module 2.
2. Options expanded from 1 card up to 4 contiguous institutional option cards (M2.12 - M2.15):
   - M2.12: CSI 300 Options (IO/510300) ATM iVIX, OI PCR, Vol PCR & 25D Skew (4 curves)
   - M2.13: CSI 1000 Options (MO/000852) ATM IV, OI PCR, Vol PCR & 25D Skew (4 curves)
   - M2.14: Option Volatility Risk Premium VRP = IV - RV20 (CSI300 VRP, CSI1000 VRP, CSI300 RV20, CSI1000 RV20)
   - M2.15: Cross-Index Option IV Scissors & Skew Divergence (MO-IO IV Spread, MO-IO Skew Diff, MO/IO OI-PCR Ratio)
3. Cross-asset & offshore anchors preserved cleanly at M2.16 (Stock-Bond Double-Kill), M2.17 (Offshore Lead), M2.18 (CN-US 10Y).
4. Full parity with all other cockpit indicators: AxisSpec, TraceSpec per-curve signals, ZH/EN context_note, and /guide catalog.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_monitor.catalog import INDICATORS_BY_ID, MODULES_CATALOG, render_catalog
from stock_monitor.config import load_app_config
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.chart_spec import INDICATOR_AXIS_SPECS
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.signals import SNAPSHOT_SCHEMA_VERSION
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.i18n import localize_snapshot
from stock_monitor.operators.derivatives import (
    compute_realized_volatility_pct,
    compute_volatility_risk_premium,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_causal_rv20_and_vrp_operators_precision_and_no_lookahead() -> None:
    """Verify annualized realized volatility (%) and VRP = IV - RV20 (pp) are strictly causal."""
    dates = pd.date_range("2026-01-01", periods=40, freq="B")
    # Constant 1% daily log shock alternating +/-0.01 -> std of 20 alternating +0.01/-0.01 is ~0.01026 -> ~16.29% ann vol
    log_rets = np.array([0.01 if i % 2 == 0 else -0.01 for i in range(40)])
    close = pd.Series(1000.0 * np.exp(np.cumsum(log_rets)), index=dates)
    iv = pd.Series(22.5, index=dates)

    rv20 = compute_realized_volatility_pct(close, window=20)
    vrp = compute_volatility_risk_premium(iv, rv20)

    # Warmup respected (<15 returns -> NaN)
    assert pd.isna(rv20.iloc[5])
    assert pd.notna(rv20.iloc[-1])
    expected_std = pd.Series(log_rets, index=dates).iloc[1:].reindex(dates).rolling(20, min_periods=15).std().iloc[-1]
    assert rv20.iloc[-1] == pytest.approx(100.0 * np.sqrt(252.0) * expected_std, rel=1e-6)
    assert vrp.iloc[-1] == pytest.approx(22.5 - rv20.iloc[-1], abs=1e-6)

    # Strict causality: shocking future prices after t=25 never alters RV20 or VRP at t=25
    close_shocked = close.copy()
    close_shocked.iloc[26:] *= np.linspace(1.0, 0.55, 14)
    rv20_shocked = compute_realized_volatility_pct(close_shocked, window=20)
    vrp_shocked = compute_volatility_risk_premium(iv, rv20_shocked)
    assert rv20.iloc[25] == pytest.approx(rv20_shocked.iloc[25], abs=1e-12)
    assert vrp.iloc[25] == pytest.approx(vrp_shocked.iloc[25], abs=1e-12)
    # After the crash shock, realized vol surges above 22.5% IV -> VRP flips negative (inversion!)
    assert vrp_shocked.iloc[-1] < -5.0


def test_module2_trimmed_futures_and_4_option_cards_full_contract(tmp_path: Path) -> None:
    """Verify M2.09-M2.18 layout, 4-card options suite, merged M2.11, axes, curve_summaries, i18n, and /guide parity."""
    assert SNAPSHOT_SCHEMA_VERSION >= 10

    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "m2_opt.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)

    snap = engine.seed_demo_and_compute(scenario="balanced", lookback_days=160)
    sm_card = snap.modules["smart_money"]
    ids = [r.indicator_id for r in sm_card.readings]
    assert ids == [
        "M2.09",  # Index Futures Basis (IH/IF/IC/IM)
        "M2.10",  # Index Futures Term Slope (Far - Front)
        "M2.11",  # Merged Index Futures OI x Price x Basis + Top-20 Seat Net Short & Vol/OI
        "M2.12",  # Option #1: CSI 300 Options (IO/510300) Surface
        "M2.13",  # Option #2: CSI 1000 Options (MO/000852) Surface
        "M2.14",  # Option #3: Option Volatility Risk Premium VRP (IV - RV20)
        "M2.15",  # Option #4: Cross-Index Option IV Scissors & Skew Divergence (MO - IO)
        "M2.16",  # Stock-Bond 40D Correlation & Double-Kill
        "M2.17",  # Offshore 5D Lead Composite
        "M2.18",  # China-US 10Y Yield Spread
        "M2.19",  # Macro Growth & Reflation Clock (Copper/Gold & NHCI)
        "M2.20",  # Offshore RMB Funding Cost (CNH HIBOR O/N, 1W, 3M)
    ]

    by_id = {r.indicator_id: r for r in sm_card.readings}

    # Merged M2.11 carries OI 5D, Top-20 Net Short %, and Vol/OI speculation ratio together; commodity HC/RB card retired
    m211_keys = [s["key"] for s in by_id["M2.11"].extra["series_list"]]
    assert m211_keys == ["oi_5d", "nsr", "spec"]
    assert all("HC/RB" not in r.name for r in sm_card.readings)

    # Option cards M2.12 - M2.15 all expose multi-curve series_list & per-curve curve_summaries with >= 60 points
    expected_opt_keys = {
        "M2.12": ["ivix", "oi_pcr", "pcr", "skew"],
        "M2.13": ["ivix", "oi_pcr", "pcr", "skew"],
        "M2.14": ["vrp_300", "vrp_1000", "rv_300", "rv_1000"],
        "M2.15": ["iv_spread", "skew_diff", "oipcr_ratio"],
    }
    for oid, exp_keys in expected_opt_keys.items():
        rd = by_id[oid]
        s_list = rd.extra.get("series_list") or []
        c_sums = rd.extra.get("curve_summaries") or []
        assert [s["key"] for s in s_list] == exp_keys
        assert [c["key"] for c in c_sums] == exp_keys
        for s in s_list:
            finite_cnt = sum(1 for v in s["values"] if v is not None)
            assert finite_cnt >= 60, f"{oid}.{s['key']} has only {finite_cnt} points"
        assert oid in INDICATOR_AXIS_SPECS
        assert oid in INDICATORS_BY_ID
        assert rd.unit == INDICATORS_BY_ID[oid].unit

    # Localization (ZH & EN) populates localized curve labels, signal_text, and clean context_note
    for lang in ("zh", "en"):
        loc = localize_snapshot(snap.to_dict(), lang=lang)
        sm_loc = {r["indicator_id"]: r for r in loc["modules"]["smart_money"]["readings"]}
        for oid in ("M2.11", "M2.12", "M2.13", "M2.14", "M2.15", "M2.16"):
            assert sm_loc[oid]["extra"].get("context_note"), f"Missing {lang} context_note on {oid}"
            for cs in sm_loc[oid]["extra"]["curve_summaries"]:
                assert cs.get("label")
                assert cs.get("signal_text")

    # Catalog & Module 2 weights check (44 core indicators + 5 checklist rules + M6.A/M6.B = 51 items)
    cat_zh = render_catalog(cfg, lang="zh", snapshot_dict=snap.to_dict())
    assert cat_zh["core_indicator_count"] == 49
    assert cat_zh["total_items"] == 56
    mod2 = next(m for m in MODULES_CATALOG if m.module_id == "smart_money")
    for oid in ("M2.12", "M2.13", "M2.14", "M2.15"):
        assert oid in mod2.scoring_formula.zh and oid in mod2.scoring_formula.en

    # Double-kill crisis scenario triggers M2.16 stock-bond double-kill BEARISH_EXIT
    snap_bear = engine.seed_demo_and_compute(scenario="double_kill_crisis", lookback_days=160)
    bear_by_id = {r.indicator_id: r for r in snap_bear.modules["smart_money"].readings}
    assert bear_by_id["M2.16"].signal == SignalState.BEARISH_EXIT

    # Cold-start empty DB returns WARMUP with score=None (never synthetic fallback scores)
    from stock_monitor.data.provider import MarketDataProvider
    from stock_monitor.modules.smart_money import evaluate_smart_money_module

    empty_store = SQLiteStore(tmp_path / "empty_m2.db")
    empty_store.init_schema()
    empty_card, _ = evaluate_smart_money_module(MarketDataProvider(empty_store, UniverseStore(cfg, empty_store)), cfg)
    assert empty_card.score is None
    assert empty_card.state == SignalState.WARMUP
