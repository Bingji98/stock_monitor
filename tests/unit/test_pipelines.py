"""Unit tests for generic capability-driven BasketPipeline, EquityPipeline, and scoring."""

from __future__ import annotations

from pathlib import Path

from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sources.demo_source import DemoScenarioSource
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import AssetClass, BarbellRole, SignalState
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.factors.basket_pipeline import evaluate_sector_basket
from stock_monitor.factors.equity_pipeline import evaluate_stock_diagnostics
from stock_monitor.factors.scoring import aggregate_weighted_scores, build_indicator_reading
import pandas as pd


def test_scoring_handles_warmup_and_polarity() -> None:
    short_s = pd.Series([1.0, 2.0, 3.0], index=pd.bdate_range("2026-01-01", periods=3))
    r_warm = build_indicator_reading(
        indicator_id="T.01",
        name="Test Metric",
        module="test",
        series=short_s,
        unit="%",
        pct_window=100,
        min_periods=30,
        signal=SignalState.NEUTRAL_HOLD,
        interpretation="Test",
    )
    assert r_warm.percentile_3y is None
    assert r_warm.signal == SignalState.WARMUP

    score, state = aggregate_weighted_scores([(None, 1.0), (None, 2.0)])
    assert score is None
    assert state == SignalState.WARMUP


def test_basket_and_equity_pipelines_on_default_and_custom_assets(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pipe.db")
    store.init_schema()
    cfg = load_app_config()
    uni = UniverseStore(cfg, store)

    # Add a brand-new custom sector and a custom stock
    custom_sec = AssetSpec(
        symbol="SECTOR:ROBOTICS",
        name="Humanoid Robotics",
        asset_class=AssetClass.SECTOR_BASKET,
        barbell_role=BarbellRole.WATCHLIST,
        include_in_barbell=False,
        members=("002050.SZ", "603728.SH"),
    )
    custom_stk = AssetSpec(
        symbol="002050.SZ",
        name="Sanhua Intelligent Controls",
        asset_class=AssetClass.EQUITY,
        barbell_role=BarbellRole.WATCHLIST,
        include_in_barbell=False,
        parent_sector="SECTOR:ROBOTICS",
    )
    uni.upsert_asset(custom_sec)
    uni.upsert_asset(custom_stk)

    DemoScenarioSource(scenario="tech_boom_crowded", lookback_days=280).ingest_all(store, uni.list_assets())
    provider = MarketDataProvider(store, uni)

    semi_spec = uni.get_asset("SECTOR:SEMICONDUCTOR")
    assert semi_spec is not None
    semi_diag = evaluate_sector_basket(semi_spec, provider, cfg)
    assert semi_diag["symbol"] == "SECTOR:SEMICONDUCTOR"
    assert semi_diag["rrg_quadrant"] in {"Leading", "Weakening", "Lagging", "Improving"}
    assert semi_diag["score"] is not None

    rob_diag = evaluate_sector_basket(custom_sec, provider, cfg)
    assert rob_diag["symbol"] == "SECTOR:ROBOTICS"
    assert rob_diag["ma20_breadth_pct"] is not None

    stk_diag = evaluate_stock_diagnostics(
        custom_stk,
        provider,
        cfg,
        broad_score=62.0,
        sector_diagnostics={
            "SECTOR:ROBOTICS": rob_diag,
            "SECTOR:SEMICONDUCTOR": semi_diag,
        },
    )
    assert stk_diag["symbol"] == "002050.SZ"
    assert stk_diag["stop_loss_2atr"] < stk_diag["close"]
    assert "resonance_state" in stk_diag
    assert isinstance(stk_diag["verdict"], str) and len(stk_diag["verdict"]) > 10
