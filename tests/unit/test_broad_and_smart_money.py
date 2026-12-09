"""Unit tests for Module 1 (Broad Market M1.01-M1.08) and Module 2 (Smart Money M2.09-M2.16)."""

from __future__ import annotations

from pathlib import Path

from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sources.demo_source import DemoScenarioSource
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import SignalState
from stock_monitor.modules.broad_market import evaluate_broad_market_module
from stock_monitor.modules.smart_money import evaluate_smart_money_module


def _setup_env(tmp_path: Path, scenario: str) -> tuple[MarketDataProvider, object]:
    store = SQLiteStore(tmp_path / f"{scenario}.db")
    store.init_schema()
    cfg = load_app_config()
    uni = UniverseStore(cfg, store)
    DemoScenarioSource(scenario=scenario, lookback_days=280).ingest_all(store, uni.list_assets())
    return MarketDataProvider(store, uni), cfg


def test_broad_market_module_covers_all_8_indicator_groups_and_detects_ice_bottom(tmp_path: Path) -> None:
    provider, cfg = _setup_env(tmp_path, "tech_ice_bottom")
    card = evaluate_broad_market_module(provider, cfg)  # type: ignore[arg-type]

    ids = {r.indicator_id for r in card.readings}
    assert ids == {"M1.01", "M1.02", "M1.03", "M1.04", "M1.05", "M1.06", "M1.07", "M1.08", "M1.09", "M1.10", "M1.11", "M1.12", "M1.13", "M1.14", "M1.15"}
    assert card.score is not None and card.score > 55.0  # Contrarian bottom + high ERP = constructive odds

    by_id = {r.indicator_id: r for r in card.readings}
    # In tech_ice_bottom: MA20 breadth < 15% and TRIN_MA10 > 1.35 trigger contrarian bullish entry signals
    assert by_id["M1.02"].signal == SignalState.BULLISH_ENTRY
    assert by_id["M1.03"].signal == SignalState.BULLISH_ENTRY


def test_smart_money_module_covers_all_8_groups_and_flags_double_kill(tmp_path: Path) -> None:
    provider, cfg = _setup_env(tmp_path, "double_kill_crisis")
    card, meta = evaluate_smart_money_module(provider, cfg)  # type: ignore[arg-type]

    ids = {r.indicator_id for r in card.readings}
    assert ids == {"M2.09", "M2.10", "M2.11", "M2.12", "M2.13", "M2.14", "M2.15", "M2.16", "M2.17", "M2.18", "M2.19", "M2.20"}
    assert meta["is_double_kill"] is True
    by_id = {r.indicator_id: r for r in card.readings}
    assert by_id["M2.16"].signal == SignalState.BEARISH_EXIT
    assert card.state in {SignalState.BEARISH_EXIT, SignalState.WARNING}
