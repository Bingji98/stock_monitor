"""Unit tests for Module 3 (Hard Tech), Module 4 (Dividend Entry/Exit), and Module 5 (Barbell Cockpit)."""

from __future__ import annotations

from pathlib import Path

from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sources.demo_source import DemoScenarioSource
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import RegimeAllocation, SignalState
from stock_monitor.engine.runner import DashboardEngine


def _run_scenario(tmp_path: Path, scenario: str):
    store = SQLiteStore(tmp_path / f"{scenario}.db")
    store.init_schema()
    cfg = load_app_config()
    uni = UniverseStore(cfg, store)
    DemoScenarioSource(scenario=scenario, lookback_days=300).ingest_all(store, uni.list_assets())
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    return engine.compute_snapshot(scenario=scenario)


def test_tech_crowded_scenario_triggers_tmt_red_light_and_dividend_rotation(tmp_path: Path) -> None:
    snap = _run_scenario(tmp_path, "tech_boom_crowded")
    tech_card = snap.modules["tech_offense"]
    div_card = snap.modules["dividend_defense"]
    barbell_card = snap.modules["barbell"]

    assert {r.indicator_id for r in tech_card.readings} == {
        "M3.17", "M3.18", "M3.19", "M3.20", "M3.21", "M3.22", "M3.23", "M3.24", "M3.25"
    }
    assert {r.indicator_id for r in div_card.readings} == {
        "M4.24", "M4.25", "M4.26", "M4.27", "M4.28", "M4.29", "M4.30", "M4.31"
    }
    assert {r.indicator_id for r in barbell_card.readings} == {
        "M5.31", "M5.32", "M5.33", "M5.34", "M5.35"
    }

    tech_by_id = {r.indicator_id: r for r in tech_card.readings}
    # TMT crowding > 38.5% triggers BEARISH_EXIT warning on tech crowding
    assert tech_by_id["M3.17"].signal == SignalState.BEARISH_EXIT
    # Dividend rotation haven checklist rule should trigger
    triggered_rules = {c.rule_id for c in div_card.checklist if c.triggered}
    assert "DIV_ENTRY_TECH_ROTATION" in triggered_rules

    # Objective trigger summary must reflect TMT crowding and Dividend rotation entry trigger
    assert snap.trigger_summary["tmt_overcrowded"] is True
    assert snap.trigger_summary["div_entry_triggered_count"] >= 1


def test_dividend_crowded_trap_triggers_exit_checklist_and_coal_oil_guard(tmp_path: Path) -> None:
    snap = _run_scenario(tmp_path, "dividend_crowded_trap")
    div_card = snap.modules["dividend_defense"]
    div_by_id = {r.indicator_id: r for r in div_card.readings}

    # Spread compressed (<20th pct), turnover crowded (>7.8%), coal/oil futures breaking down
    assert div_by_id["M4.24"].signal == SignalState.BEARISH_EXIT
    assert div_by_id["M4.25"].signal == SignalState.BEARISH_EXIT
    assert div_by_id["M4.28"].signal in {SignalState.BEARISH_EXIT, SignalState.WARNING}

    triggered_exits = {c.rule_id for c in div_card.checklist if c.triggered and c.direction == "exit"}
    assert len(triggered_exits) >= 1
    assert div_card.state == SignalState.BEARISH_EXIT


def test_double_kill_crisis_forces_systemic_cash_defense(tmp_path: Path) -> None:
    snap = _run_scenario(tmp_path, "double_kill_crisis")
    assert snap.recommended_regime == RegimeAllocation.SYSTEMIC_CASH_DEFENSE
    assert snap.trigger_summary["master_signal"] == SignalState.BEARISH_EXIT.value
