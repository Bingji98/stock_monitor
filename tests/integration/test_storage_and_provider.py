"""Integration tests for SQLite canonical store, UniverseStore, BasketSynthesizer, Demo & AKShare adapters."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sources.akshare_source import AKShareSource
from stock_monitor.data.sources.demo_source import DemoScenarioSource
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import AssetClass, BarbellRole, ExchangeCalendar
from stock_monitor.domain.universe import AssetSpec


def test_sqlite_store_idempotent_upserts_and_universe_overrides(tmp_path: Path) -> None:
    db_path = tmp_path / "test_quant.db"
    store = SQLiteStore(db_path)
    store.init_schema()

    cfg = load_app_config()
    uni = UniverseStore(cfg, store)
    base_symbols = {a.symbol for a in uni.list_assets()}
    assert "SECTOR:SEMICONDUCTOR" in base_symbols

    # Dynamically add a custom sector AND an individual stock without editing YAML
    robotics = AssetSpec(
        symbol="SECTOR:ROBOTICS",
        name="Humanoid Robotics Sector",
        asset_class=AssetClass.SECTOR_BASKET,
        calendar=ExchangeCalendar.SSE,
        barbell_role=BarbellRole.WATCHLIST,
        include_in_barbell=False,
        members=("002050.SZ", "603728.SH"),
        tags=("robotics",),
    )
    moutai = AssetSpec(
        symbol="600519.SH",
        name="Kweichow Moutai",
        asset_class=AssetClass.EQUITY,
        calendar=ExchangeCalendar.SSE,
        barbell_role=BarbellRole.WATCHLIST,
        include_in_barbell=False,
        tags=("consumption",),
    )
    uni.upsert_asset(robotics)
    uni.upsert_asset(moutai)

    updated_symbols = {a.symbol for a in uni.list_assets()}
    assert "SECTOR:ROBOTICS" in updated_symbols
    assert "600519.SH" in updated_symbols

    # Delete custom asset cleanly
    uni.remove_asset("600519.SH")
    assert "600519.SH" not in {a.symbol for a in uni.list_assets()}


def test_demo_source_ingests_and_basket_synthesizer_builds_sector_and_subbuckets(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "demo.db")
    store.init_schema()
    cfg = load_app_config()
    uni = UniverseStore(cfg, store)

    # Add a custom sector before ingestion to verify dynamic member synthesis
    uni.upsert_asset(
        AssetSpec(
            symbol="SECTOR:BIOTECH",
            name="Biotech & Innovative Pharma",
            asset_class=AssetClass.SECTOR_BASKET,
            barbell_role=BarbellRole.WATCHLIST,
            include_in_barbell=False,
            members=("600276.SH", "300760.SZ"),
        )
    )

    demo = DemoScenarioSource(scenario="tech_boom_crowded", lookback_days=280)
    demo.ingest_all(store, uni.list_assets())

    provider = MarketDataProvider(store, uni)
    semi_bars = provider.get_asset_bars("SECTOR:SEMICONDUCTOR", price_mode="adj_bwd")
    assert len(semi_bars) >= 260
    assert {"open", "high", "low", "close", "amount", "ma20_breadth_pct"} <= set(semi_bars.columns)

    # Custom Biotech basket synthesized automatically from its 2 equity members
    bio_bars = provider.get_asset_bars("SECTOR:BIOTECH", price_mode="adj_bwd")
    assert len(bio_bars) == len(semi_bars)
    assert bio_bars["close"].iloc[-1] > 0.0

    # Dividend basket synthesizes stable vs cyclical sub-buckets automatically
    div_buckets = provider.get_sub_bucket_closes("000922.CSI")
    assert {"stable", "cyclical"} <= set(div_buckets.columns)

    # Verify US SOX aligned causally to SSE dates
    sox_aligned = provider.get_macro_aligned("SOX")
    assert not sox_aligned["value"].dropna().empty


def test_akshare_source_adapter_maps_mocked_frames_cleanly(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "ak.db")
    store.init_schema()

    fake_ak = SimpleNamespace(
        stock_zh_a_hist=lambda symbol, period, start_date, end_date, adjust: pd.DataFrame(
            {
                "日期": ["2026-05-08", "2026-05-11"],
                "开盘": [10.0, 10.5],
                "收盘": [10.4, 10.8],
                "最高": [10.6, 11.0],
                "最低": [9.9, 10.3],
                "成交量": [100000, 120000],
                "成交额": [1.04e8, 1.29e8],
            }
        ),
        bond_zh_us_rate=lambda start_date="20200101": pd.DataFrame(
            {
                "日期": ["2026-05-08", "2026-05-11"],
                "中国国债收益率10年": [1.85, 1.83],
                "中国国债收益率30年": [2.05, 2.02],
            }
        ),
    )

    ak_src = AKShareSource(ak_module=fake_ak)
    ak_src.ingest_single_equity(store, "688981.SH", start_date="20260501", end_date="20260512")
    ak_src.ingest_china_bond_yields(store, start_date="20260501")

    eq = store.read_equity_bars(["688981.SH"])
    assert len(eq) == 2
    assert eq["close"].iloc[-1] == pytest.approx(10.8)

    macro = store.read_macro_series(["CN10Y", "CN30Y"])
    assert set(macro["series_id"].unique()) == {"CN10Y", "CN30Y"}


def test_sqlite_store_rejects_disallowed_table_and_sanitizes_nan_snapshots(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "sec.db")
    store.init_schema()

    with pytest.raises(ValueError, match="Disallowed SQLite table"):
        store._upsert_df("malicious_table; DROP TABLE equity_bars;--", pd.DataFrame({"a": [1]}))

    store.save_cockpit_snapshot(
        "2026-11-30",
        "balanced",
        {"score": float("nan"), "nested": [float("inf"), 42.5]},
    )
    loaded = store.load_latest_cockpit_snapshot("balanced")
    assert loaded == {"score": None, "nested": [None, 42.5]}
