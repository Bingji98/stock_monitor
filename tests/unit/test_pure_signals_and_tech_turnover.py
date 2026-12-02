"""TDD tests verifying removal of prescriptive portfolio weights and addition of Tech Turnover Comparison."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from stock_monitor.catalog import render_catalog
from stock_monitor.config import load_app_config
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.i18n import localize_snapshot

_CST = timezone(timedelta(hours=8))


def test_no_prescriptive_allocation_weights_and_objective_triggers_preserved(tmp_path: Path) -> None:
    """Ensure 37.5%/25% position advice is gone while objective signals & trigger flags remain intact."""
    root = Path(__file__).resolve().parents[2]
    cfg = load_app_config(root / "config")
    store = SQLiteStore(tmp_path / "pure_sig.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)

    for scen in ("balanced", "tech_boom_crowded", "double_kill_crisis"):
        snap = engine.seed_demo_and_compute(scenario=scen, lookback_days=140)
        d = snap.to_dict()

        # 1. Prescriptive weight fields & action_notes must NOT exist on snapshot
        for banned_key in (
            "suggested_equity_cap_pct",
            "suggested_tech_weight_pct",
            "suggested_dividend_weight_pct",
            "suggested_cash_bond_pct",
            "action_notes",
        ):
            assert banned_key not in d

        # 2. Objective trigger_summary & SignalState badges MUST exist
        trig = d.get("trigger_summary")
        assert isinstance(trig, dict)
        assert trig["master_signal"] in {"bullish_entry", "neutral_hold", "warning", "bearish_exit"}
        assert isinstance(trig["is_double_kill"], bool)
        assert isinstance(trig["tmt_overcrowded"], bool)
        assert isinstance(trig["div_entry_triggered_count"], int)
        assert isinstance(trig["div_exit_triggered_count"], int)

        # 3. Localized ZH & EN snapshots and catalog must not preach 37.5% / ETF allocation weights
        zh_d = localize_snapshot(d, lang="zh")
        for forbidden_phrase in ("37.5%", "建议维持", "建议将权益", "超配硬科技", "Suggested Equity Cap", "Maintain 37.5%"):
            assert forbidden_phrase not in d["headline"]
            assert forbidden_phrase not in zh_d["headline"]
            m34_zh = next(r for r in zh_d["modules"]["barbell"]["readings"] if r["indicator_id"] == "M5.34")
            m35_zh = next(r for r in zh_d["modules"]["barbell"]["readings"] if r["indicator_id"] == "M5.35")
            assert forbidden_phrase not in m34_zh["interpretation"]
            assert forbidden_phrase not in m35_zh["interpretation"]
            assert "当前建议仓位" not in m35_zh["interpretation"]

    cat_zh = render_catalog(cfg, lang="zh")
    m34_cat = next(x for x in cat_zh["indicators"] if x["indicator_id"] == "M5.34")
    assert "37.5%" not in m34_cat["meaning"] and "建议仓位" not in m34_cat["name"]

    # 4. HTML shell has no allocation-strip boxes and places #tech-turnover-bar right below #turnover-pulse-bar
    index_html = (root / "src" / "stock_monitor" / "web" / "static" / "index.html").read_text(encoding="utf-8")
    assert "allocation-strip" not in index_html
    assert 'id="w-tech"' not in index_html
    assert 'id="action-notes"' not in index_html
    pos_all_a = index_html.find('id="turnover-pulse-bar"')
    pos_tech = index_html.find('id="tech-turnover-bar"')
    assert pos_all_a != -1 and pos_tech != -1 and pos_tech > pos_all_a


def test_tech_turnover_comparison_metrics_and_intraday_projection(tmp_path: Path) -> None:
    """Verify turnover_summary.tech provides TMT RMB turnover, DoD delta, All-A share shift, 5D/20D vol ratio & sub-sectors."""
    root = Path(__file__).resolve().parents[2]
    cfg = load_app_config(root / "config")
    store = SQLiteStore(tmp_path / "tech_turn.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)

    snap = engine.seed_demo_and_compute(scenario="tech_boom_crowded", lookback_days=140)
    d = snap.to_dict()
    tech_ts = (d.get("turnover_summary") or {}).get("tech")
    assert isinstance(tech_ts, dict)
    assert tech_ts["actual_turnover_yi"] is not None and tech_ts["actual_turnover_yi"] > 500.0
    assert tech_ts["delta_prev_yi"] is not None
    assert tech_ts["delta_prev_pct"] is not None
    assert tech_ts["share_of_all_a_pct"] is not None and tech_ts["share_of_all_a_pct"] > 35.0
    assert tech_ts["share_delta_prev_pct"] is not None
    assert tech_ts["vol_ratio_20d"] is not None and tech_ts["vol_ratio_20d"] > 1.05
    assert tech_ts["vol_ratio_5d"] is not None
    subs = tech_ts.get("sub_turnover_yi") or {}
    assert {"Electronics", "Computers", "Communications", "Media"} <= set(subs.keys())
    assert tech_ts.get("star50_turnover_yi") is not None

    # Intraday midday live compute also projects Tech turnover consistently via U-curve
    last_iso = snap.as_of_date
    lunch_dt = datetime.fromisoformat(f"{last_iso}T11:35:00").replace(tzinfo=_CST)
    snap_intra = engine.compute_snapshot(scenario="live", now_cst=lunch_dt)
    t_intra = snap_intra.to_dict()["turnover_summary"]["tech"]
    assert t_intra["is_intraday_projected"] is True
    assert t_intra["projected_turnover_yi"] == pytest.approx(t_intra["actual_turnover_yi"] / 0.60, rel=0.03)
    assert t_intra["star50_actual_yi"] < t_intra["star50_turnover_yi"]
