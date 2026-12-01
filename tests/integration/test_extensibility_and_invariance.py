"""Integration tests for zero-code custom sector/stock extensibility and causal invariance."""

from __future__ import annotations

from pathlib import Path

from stock_monitor.config import load_app_config
from stock_monitor.data.sources.demo_source import DemoScenarioSource
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import AssetClass, BarbellRole
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.engine.runner import DashboardEngine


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


def test_full_pipeline_truncated_future_invariance_prevents_lookahead(tmp_path: Path) -> None:
    """Appending future market crash rows after cutoff date T_k must NEVER change T_k snapshot scores."""
    store_full = SQLiteStore(tmp_path / "full.db")
    store_full.init_schema()
    cfg = load_app_config()
    uni_full = UniverseStore(cfg, store_full)
    DemoScenarioSource(scenario="balanced", lookback_days=280).ingest_all(store_full, uni_full.list_assets())

    eng_full = DashboardEngine(cfg=cfg, store=store_full, universe=uni_full)
    cutoff_date = eng_full.provider.get_sse_dates()[-40].strftime("%Y-%m-%d")
    snap_at_cutoff_from_full = eng_full.compute_snapshot(scenario="balanced", as_of_date=cutoff_date)

    # Mutate future rows (> cutoff_date) with extreme crash values in store_full
    with store_full._connect() as conn:
        conn.execute(
            "UPDATE market_breadth_daily SET ma20_pct = 1.0, trin_ma10 = 9.9, margin_buy_ratio_pct = 25.0 WHERE trade_date > ?",
            (cutoff_date,),
        )
        conn.execute(
            "UPDATE sw_sector_daily SET amount = total_market_amount * 0.90 WHERE trade_date > ?",
            (cutoff_date,),
        )

    snap_at_cutoff_after_future_shock = eng_full.compute_snapshot(scenario="balanced", as_of_date=cutoff_date)
    assert snap_at_cutoff_from_full.broad_score == snap_at_cutoff_after_future_shock.broad_score
    assert snap_at_cutoff_from_full.smart_money_score == snap_at_cutoff_after_future_shock.smart_money_score
    assert snap_at_cutoff_from_full.tech_offense_score == snap_at_cutoff_after_future_shock.tech_offense_score
    assert snap_at_cutoff_from_full.dividend_defense_score == snap_at_cutoff_after_future_shock.dividend_defense_score
