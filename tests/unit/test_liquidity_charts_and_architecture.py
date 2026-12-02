"""TDD tests for All-A / Tech (TMT) Interactive Liquidity Charts & Modular Framework Refactoring."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from stock_monitor.catalog import INDICATORS_CATALOG
from stock_monitor.config import load_app_config
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.web.app import create_app

_CST = timezone(timedelta(hours=8))


def test_liquidity_history_payload_causal_replay_and_intraday_projection(tmp_path: Path) -> None:
    """Verify turnover_summary.history provides 1:1 aligned All-A & TMT series with causal replay & U-curve."""
    root = Path(__file__).resolve().parents[2]
    cfg = load_app_config(root / "config")
    store = SQLiteStore(tmp_path / "liq_hist.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)

    snap = engine.seed_demo_and_compute(scenario="tech_boom_crowded", lookback_days=260)
    d = snap.to_dict()
    ts = d["turnover_summary"]
    hist = ts.get("history")
    assert isinstance(hist, dict)

    dates = hist.get("dates") or []
    all_a_tn = hist.get("all_a_turnover_tn") or []
    all_a_ma20 = hist.get("all_a_ma20_tn") or []
    tech_yi = hist.get("tech_turnover_yi") or []
    tech_ma20 = hist.get("tech_ma20_yi") or []
    tmt_sh = hist.get("tmt_share_pct") or []
    star_yi = hist.get("star50_turnover_yi") or []

    n = len(dates)
    assert n >= 240
    assert len(all_a_tn) == n and len(all_a_ma20) == n
    assert len(tech_yi) == n and len(tech_ma20) == n
    assert len(tmt_sh) == n and len(star_yi) == n
    assert dates[-1] == d["as_of_date"]
    assert all_a_tn[-1] == pytest.approx(ts["effective_turnover_tn"], abs=1e-3)
    assert tech_yi[-1] == pytest.approx(ts["tech"]["effective_turnover_yi"], abs=1.0)
    assert tmt_sh[-1] == pytest.approx(ts["tech"]["share_of_all_a_pct"], abs=0.05)

    # Causal historical replay truncation: replaying 30 sessions back must NOT leak future bars
    cut_date = dates[-30]
    snap_past = engine.compute_snapshot(scenario="tech_boom_crowded", as_of_date=cut_date)
    hist_past = snap_past.to_dict()["turnover_summary"]["history"]
    assert hist_past["dates"][-1] == cut_date
    idx_cut = dates.index(cut_date)
    assert hist_past["all_a_turnover_tn"][-1] == pytest.approx(all_a_tn[idx_cut], abs=1e-4)
    assert hist_past["tech_turnover_yi"][-1] == pytest.approx(tech_yi[idx_cut], abs=0.2)

    # Intraday midday U-curve projection scales ONLY the final in-progress bar, never prior completed bars
    lunch_dt = datetime.fromisoformat(f"{dates[-1]}T11:35:00").replace(tzinfo=_CST)
    snap_intra = engine.compute_snapshot(scenario="live", now_cst=lunch_dt)
    hist_intra = snap_intra.to_dict()["turnover_summary"]["history"]
    assert hist_intra["all_a_turnover_tn"][:-1] == all_a_tn[:-1]
    assert hist_intra["tech_turnover_yi"][:-1] == tech_yi[:-1]
    assert hist_intra["all_a_turnover_tn"][-1] == pytest.approx(all_a_tn[-1] / 0.60, rel=0.03)
    assert hist_intra["tech_turnover_yi"][-1] == pytest.approx(tech_yi[-1] / 0.60, rel=0.03)


def test_html_mounts_dual_liquidity_charts_while_preserving_hero_chips_and_no_cache_static(tmp_path: Path) -> None:
    """Ensure #turnover-pulse-bar & #tech-turnover-bar stay intact and #all-a-turnover-chart / #tech-turnover-chart mount below."""
    app = create_app(db_path=tmp_path / "ui_liq.db", default_mode="demo")
    with TestClient(app) as client:
        r_idx = client.get("/")
        assert r_idx.status_code == 200
        html = r_idx.text

        # Hero text chips preserved in exact order
        p_all = html.find('id="turnover-pulse-bar"')
        p_tech = html.find('id="tech-turnover-bar"')
        p_chart_all = html.find('id="all-a-turnover-chart"')
        p_chart_tech = html.find('id="tech-turnover-chart"')
        assert -1 < p_all < p_tech < p_chart_all < p_chart_tech

        # New modular JS assets exist and carry Cache-Control: no-cache headers to prevent stale ES module cache
        for asset_url in ("/static/js/charts/turnover_chart.js", "/static/js/hero_panel.js"):
            r_js = client.get(asset_url)
            assert r_js.status_code == 200
            assert "no-cache" in r_js.headers.get("cache-control", "").lower()


def test_contract_driven_snapshot_validator_auto_invalidates_missing_catalog_indicator_or_history(tmp_path: Path) -> None:
    """Verify domain.signals.validate_snapshot_contract dynamically enforces catalog completeness & history contract."""
    from stock_monitor.domain import signals as sig_mod

    assert hasattr(sig_mod, "validate_snapshot_contract")
    validate_snapshot_contract = sig_mod.validate_snapshot_contract

    root = Path(__file__).resolve().parents[2]
    cfg = load_app_config(root / "config")
    store = SQLiteStore(tmp_path / "contract.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)

    snap_d = engine.seed_demo_and_compute(scenario="balanced", lookback_days=140).to_dict()
    core_ids = {s.indicator_id for s in INDICATORS_CATALOG if s.category == "core_indicator"}

    assert validate_snapshot_contract(snap_d, required_indicator_ids=core_ids) is True

    # Adding a hypothetical new indicator M1.99 automatically invalidates stale cached snapshot without touching app.py!
    assert validate_snapshot_contract(snap_d, required_indicator_ids=core_ids | {"M1.99"}) is False

    # Missing liquidity history invalidates snapshot
    broken_hist = copy.deepcopy(snap_d)
    broken_hist["turnover_summary"]["history"] = {}
    assert validate_snapshot_contract(broken_hist, required_indicator_ids=core_ids) is False


def test_codebase_modularization_enforces_800_line_ceiling_and_backwards_compatible_exports() -> None:
    """Verify every source file in src/ stays <= 800 lines and decomposed modules preserve public imports."""
    from stock_monitor.data.sources import (
        live_breadth_backfill,
        live_calendar_policy,
        live_derivatives_sync,
        live_margin_sync,
        live_source,
    )
    from stock_monitor.domain import enums as enum_mod
    from stock_monitor.factors import liquidity_pipeline

    assert hasattr(liquidity_pipeline, "build_liquidity_summary")
    assert hasattr(enum_mod, "MarketRegime")
    assert enum_mod.RegimeAllocation is enum_mod.MarketRegime

    # Backwards-compatible re-exports on live_source
    for attr in ("LiveMarketSource", "compute_incremental_lmt", "evaluate_live_cache_policy", "_active_cffex_contracts"):
        assert hasattr(live_source, attr)
    assert issubclass(live_source.LiveMarketSource, live_breadth_backfill.LiveBreadthBackfillMixin)
    assert issubclass(live_source.LiveMarketSource, live_margin_sync.LiveMarginSyncMixin)
    assert issubclass(live_source.LiveMarketSource, live_derivatives_sync.LiveDerivativesSyncMixin)
    assert callable(live_calendar_policy.evaluate_live_cache_policy)

    root = Path(__file__).resolve().parents[2]
    oversized: list[tuple[str, int]] = []
    for path in sorted((root / "src").rglob("*")):
        if path.is_file() and path.suffix in {".py", ".js", ".html", ".css"}:
            n_lines = len(path.read_text(encoding="utf-8").splitlines())
            if n_lines > 800:
                oversized.append((str(path.relative_to(root)), n_lines))
    assert oversized == [], f"Files exceeding 800-line modular ceiling: {oversized}"
