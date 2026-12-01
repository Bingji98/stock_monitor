"""Integration tests for zero-code custom sector/stock extensibility and causal invariance."""

from __future__ import annotations

from pathlib import Path

from stocks_index.config import load_app_config
from stocks_index.data.sources.demo_source import DemoScenarioSource
from stocks_index.data.sqlite_store import SQLiteStore
from stocks_index.data.universe_store import UniverseStore
from stocks_index.domain.enums import AssetClass, BarbellRole
from stocks_index.domain.universe import AssetSpec
from stocks_index.engine.runner import DashboardEngine


def test_adding_custom_sector_and_stock_requires_zero_code_changes_and_preserves_barbell(
    tmp_path: Path,
) -> None:
    store = SQLiteStore(tmp_path / "ext.db")
    store.init_schema()
    cfg = load_app_config()
    uni = UniverseStore(cfg, store)

    DemoScenarioSource(scenario="balanced", lookback_days=280).ingest_all(store, uni.list_assets())
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    base_snap = engine.compute_snapshot(scenario="balanced")

    # Dynamically add a new custom sector (Low-Altitude Economy) + a custom stock (ZTE)
    uni.upsert_asset(
        AssetSpec(
            symbol="SECTOR:LOW_ALTITUDE",
            name="Low-Altitude Economy & eVTOL",
            asset_class=AssetClass.SECTOR_BASKET,
            barbell_role=BarbellRole.WATCHLIST,
            include_in_barbell=False,
            members=("000099.SZ", "002085.SZ"),
            tags=("custom_theme",),
        )
    )
    uni.upsert_asset(
        AssetSpec(
            symbol="000063.SZ",
            name="ZTE Corporation",
            asset_class=AssetClass.EQUITY,
            barbell_role=BarbellRole.WATCHLIST,
            include_in_barbell=False,
            parent_sector="SECTOR:COMPUTING",
            tags=("telecom", "computing_power"),
        )
    )

    # Re-ingest demo bars for newly added symbols and re-compute snapshot
    DemoScenarioSource(scenario="balanced", lookback_days=280).ingest_all(store, uni.list_assets())
    ext_snap = engine.compute_snapshot(scenario="balanced")

    sec_syms = {s["symbol"] for s in ext_snap.sector_rankings}
    stk_syms = {s["symbol"] for s in ext_snap.stock_diagnostics}
    assert "SECTOR:LOW_ALTITUDE" in sec_syms
    assert "000063.SZ" in stk_syms

    # Because include_in_barbell=False on watchlist items, core Barbell scores remain unpolluted!
    assert ext_snap.tech_offense_score == base_snap.tech_offense_score
    assert ext_snap.dividend_defense_score == base_snap.dividend_defense_score
