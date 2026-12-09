"""TDD tests for All-A Daily Turnover (`M1.12`), Intraday U-Curve Projection & Hero Cockpit Strip."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_monitor.catalog import INDICATORS_CATALOG, render_catalog
from stock_monitor.config import load_app_config
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import SignalState
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.i18n import localize_snapshot

_CST = timezone(timedelta(hours=8))


def test_intraday_u_curve_projection_vs_post_close_exact_turnover() -> None:
    """Verify midday 11:30 (~60% U-curve progress) projects full-day turnover without false morning shrinkage."""
    from stock_monitor.operators import microstructure as ms

    assert hasattr(ms, "estimate_intraday_turnover_fraction")
    assert hasattr(ms, "compute_turnover_volume_profile")
    estimate_intraday_turnover_fraction = ms.estimate_intraday_turnover_fraction
    compute_turnover_volume_profile = ms.compute_turnover_volume_profile
    dates = pd.bdate_range("2026-10-15", periods=25)
    # 24 completed days around 1.80T RMB, yesterday = 1.8230T, today 11:30 lunch = 1.2488T
    amts = [1.80e12] * 23 + [1.8230e12, 1.2488e12]
    amt_s = pd.Series(amts, index=dates)
    today_iso = dates[-1].strftime("%Y-%m-%d")

    # 1. Midday lunch break (12:15 CST on same trading day): cum_fraction == 0.60 -> projected ~2.0813T!
    lunch_dt = datetime.fromisoformat(f"{today_iso}T12:15:00").replace(tzinfo=_CST)
    frac_lunch, is_intra = estimate_intraday_turnover_fraction(lunch_dt, today_iso)
    assert is_intra is True
    assert frac_lunch == pytest.approx(0.60, abs=0.02)

    prof_lunch = compute_turnover_volume_profile(amt_s, now_cst=lunch_dt)
    assert prof_lunch["is_intraday_projected"] is True
    assert prof_lunch["actual_turnover_tn"] == pytest.approx(1.2488, abs=1e-3)
    assert prof_lunch["projected_turnover_tn"] == pytest.approx(1.2488 / frac_lunch, rel=1e-3)
    # Projected ~2.08T > yesterday 1.823T -> positive delta_prev_yi (+2583 yi), NOT fake -5742 yi!
    assert prof_lunch["delta_prev_yi"] > 2000.0
    assert prof_lunch["vol_ratio_20d"] > 1.10

    # 2. Post-close (15:10 CST on same trading day): is_intraday == False, exact actual turnover used!
    close_dt = datetime.fromisoformat(f"{today_iso}T15:10:00").replace(tzinfo=_CST)
    amts_closed = [1.93e12] * 23 + [2.2240e12, 1.8229e12]
    prof_close = compute_turnover_volume_profile(pd.Series(amts_closed, index=dates), now_cst=close_dt)
    assert prof_close["is_intraday_projected"] is False
    assert prof_close["actual_turnover_tn"] == pytest.approx(1.8229, abs=1e-3)
    assert prof_close["delta_prev_yi"] == pytest.approx(-4011.0, abs=5.0)
    assert prof_close["vol_ratio_20d"] == pytest.approx(1.8229 / np.mean([x / 1e12 for x in amts_closed[-20:]]), rel=1e-2)


def test_m1_12_hero_turnover_summary_and_bilingual_catalog(tmp_path: Path) -> None:
    """Verify M1.12 in Broad Market, snapshot.turnover_summary for Hero banner, and ZH/EN localization."""
    cfg = load_app_config(Path("config"))
    store = SQLiteStore(tmp_path / "turn_m12.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)

    snap = engine.seed_demo_and_compute(scenario="balanced", lookback_days=140)
    d = snap.to_dict()

    # 1. Hero turnover_summary present on top-level snapshot
    ts = d.get("turnover_summary")
    assert isinstance(ts, dict) and ts.get("actual_turnover_tn") is not None
    assert ts.get("vol_ratio_20d") is not None
    assert ts.get("delta_prev_yi") is not None

    # 2. M1.12 present in Module 1 with 140-point interactive curve & non-null 3Y percentile
    m12 = next((r for r in d["modules"]["broad_market"]["readings"] if r["indicator_id"] == "M1.12"), None)
    assert m12 is not None
    assert m12["raw_value"] is not None and m12["raw_value"] > 0.3
    assert m12["percentile_3y"] is not None
    assert len(m12["extra"]["history_values"]) >= 120
    assert m12["extra"]["vol_ratio_20d"] is not None

    # 3. Bilingual localization & catalog
    zh_d = localize_snapshot(d, lang="zh")
    zh_m12 = next(r for r in zh_d["modules"]["broad_market"]["readings"] if r["indicator_id"] == "M1.12")
    assert zh_m12["unit"] == "万亿"
    assert "成交额" in zh_m12["name"] and "均量比" in zh_m12["interpretation"]

    assert "M1.12" in {s.indicator_id for s in INDICATORS_CATALOG}
    cat_zh = render_catalog(cfg, lang="zh", snapshot_dict=zh_d)
    assert cat_zh["core_indicator_count"] == 46
    assert cat_zh["total_items"] == 53
