"""TDD tests for 3-Layer Margin (`两融`) Indicators & `T+1` Morning Disclosure Causality."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_monitor.catalog import INDICATORS_CATALOG, render_catalog
from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import SignalState
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.factors.basket_pipeline import evaluate_sector_basket
from stock_monitor.factors.equity_pipeline import evaluate_stock_diagnostics
from stock_monitor.i18n import localize_snapshot
from stock_monitor.modules.broad_market import evaluate_broad_market_module
from stock_monitor.modules.tech_offense import evaluate_tech_offense_module


def test_t1_morning_disclosure_causal_alignment_prevents_same_day_lookahead(tmp_path: Path) -> None:
    """Exchange margin data for session T is disclosed at T+1 ~08:45 CST: T 15:00 cutoff must only see < T!"""
    cfg = load_app_config(Path("config"))
    store = SQLiteStore(tmp_path / "mrg_causal.db")
    store.init_schema()
    universe = UniverseStore(cfg, store)

    # Seed 3 trading sessions: Dec 1, Dec 2, Dec 3
    store.upsert_index_bars(
        pd.DataFrame(
            [
                {"symbol": "000300.SH", "trade_date": "2026-12-01", "open": 4000.0, "high": 4010.0, "low": 3990.0, "close": 4000.0, "amount": 3e11},
                {"symbol": "000300.SH", "trade_date": "2026-12-02", "open": 4000.0, "high": 4020.0, "low": 3995.0, "close": 4010.0, "amount": 3.1e11},
                {"symbol": "000300.SH", "trade_date": "2026-12-03", "open": 4010.0, "high": 4030.0, "low": 4000.0, "close": 4020.0, "amount": 3.2e11},
            ]
        )
    )
    store.upsert_margin_market(
        pd.DataFrame(
            [
                {"trade_date": "2026-11-30", "rzye_yi": 21500.0, "rzyezb_pct": 2.35, "rzmre_yi": 1800.0, "rzjme_yi": 10.0, "ltsz_yi": 914893.0},
                {"trade_date": "2026-12-01", "rzye_yi": 21870.0, "rzyezb_pct": 2.45, "rzmre_yi": 1976.8, "rzjme_yi": 155.1, "ltsz_yi": 892608.0},
                # Huge spike on Dec 2 (disclosed Dec 3 morning — MUST NOT leak into Dec 2 15:00 replay!)
                {"trade_date": "2026-12-02", "rzye_yi": 23500.0, "rzyezb_pct": 2.98, "rzmre_yi": 3100.0, "rzjme_yi": 880.0, "ltsz_yi": 788590.0},
            ]
        )
    )
    store.upsert_margin_equities(
        pd.DataFrame(
            [
                {"symbol": "300308.SZ", "trade_date": "2026-12-01", "rzye_yi": 165.2, "rzyezb_pct": 3.01, "rzmre_yi": 33.1, "rzjme_yi": 6.4},
                {"symbol": "300308.SZ", "trade_date": "2026-12-02", "rzye_yi": 210.0, "rzyezb_pct": 4.25, "rzmre_yi": 65.0, "rzjme_yi": 44.8},
            ]
        )
    )

    prov_dec2 = MarketDataProvider(store, universe, as_of_date="2026-12-02")
    m_dec2 = prov_dec2.get_margin_market_causal()
    assert float(m_dec2.loc[pd.Timestamp("2026-12-02"), "rzyezb_pct"]) == pytest.approx(2.45)
    assert str(m_dec2.loc[pd.Timestamp("2026-12-02"), "obs_date"]) == "2026-12-01"

    eq_dec2 = prov_dec2.get_margin_equity_causal(["300308.SZ"])["300308.SZ"]
    assert float(eq_dec2.loc[pd.Timestamp("2026-12-02"), "rzyezb_pct"]) == pytest.approx(3.01)
    assert str(eq_dec2.loc[pd.Timestamp("2026-12-02"), "obs_date"]) == "2026-12-01"

    # Once we advance to Dec 3, Dec 2's margin disclosure is causally visible!
    prov_dec3 = MarketDataProvider(store, universe, as_of_date="2026-12-03")
    m_dec3 = prov_dec3.get_margin_market_causal()
    assert float(m_dec3.loc[pd.Timestamp("2026-12-03"), "rzyezb_pct"]) == pytest.approx(2.98)
    assert str(m_dec3.loc[pd.Timestamp("2026-12-03"), "obs_date"]) == "2026-12-02"


def test_m1_11_and_m3_25_and_stock_margin_diagnostics(tmp_path: Path) -> None:
    """Verify Broad M1.11, Hard Tech M3.25 ('价滞杠杆增' divergence), Sector margin ratio, and Stock margin card."""
    cfg = load_app_config(Path("config"))
    store = SQLiteStore(tmp_path / "mrg_full.db")
    store.init_schema()
    universe = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=universe)

    # Seed baseline demo universe (120 sessions) then override margin tables with controlled divergence scenario
    engine.seed_demo_and_compute(scenario="balanced", lookback_days=130)
    sse_dates = engine.provider.get_sse_dates()
    assert len(sse_dates) >= 100

    # Build controlled margin_market_daily: climbs steadily to 95th+ pct with negative 5D net flow on final bars
    mkt_rows = []
    for i, ts in enumerate(sse_dates[:-1]):
        ratio = 1.90 + 0.80 * (i / max(1, len(sse_dates) - 2))
        net_yi = -35.0 if i >= len(sse_dates) - 7 else 18.0
        mkt_rows.append(
            {
                "trade_date": ts.strftime("%Y-%m-%d"),
                "rzye_yi": ratio * 9000.0,
                "rzyezb_pct": ratio,
                "rzmre_yi": 1500.0,
                "rzjme_yi": net_yi,
                "ltsz_yi": 900000.0,
            }
        )
    store.upsert_margin_market(pd.DataFrame(mkt_rows))

    # Build controlled margin_equity_daily for Hard Tech constituents + 300308.SZ:
    # Leverage surges to 98th percentile (+5D net buy > 0) while we force tech constituent prices below MA20!
    tech_syms: set[str] = {"300308.SZ"}
    for sec_sym in ("SECTOR:COMPUTING", "SECTOR:CN_SUB", "SECTOR:SEMICONDUCTOR"):
        sp = universe.get_asset(sec_sym)
        if sp:
            tech_syms.update(sp.members)

    eq_mrg_rows = []
    for i, ts in enumerate(sse_dates[:-1]):
        dt_s = ts.strftime("%Y-%m-%d")
        # Surge leverage in final 10 days while prices drop -> classic retail leverage-chasing divergence!
        r_pct = 2.10 + (1.80 if i >= len(sse_dates) - 10 else 0.40 * (i / len(sse_dates)))
        net_i = 4.5 if i >= len(sse_dates) - 8 else 0.2
        for sym in sorted(tech_syms):
            # Vary float cap across stocks to test exact cap-weighted aggregation (not naive unweighted average!)
            cap_yi = 5000.0 if sym == "300308.SZ" else 1000.0
            sym_pct = (r_pct + 0.60) if sym == "300308.SZ" else r_pct
            eq_mrg_rows.append(
                {
                    "symbol": sym,
                    "trade_date": dt_s,
                    "rzye_yi": cap_yi * (sym_pct / 100.0),
                    "rzyezb_pct": sym_pct,
                    "rzmre_yi": 15.0,
                    "rzjme_yi": net_i,
                }
            )
    store.upsert_margin_equities(pd.DataFrame(eq_mrg_rows))

    # Force last 5 equity bars down by -12% so tech_close < MA20 while margin surged!
    eq_df = store.read_equity_bars(list(tech_syms))
    cutoff_ts = sse_dates[-5]
    mask = eq_df["trade_date"] >= cutoff_ts
    for col in ("open", "high", "low", "close"):
        eq_df.loc[mask, col] = eq_df.loc[mask, col] * 0.86
    eq_df["trade_date"] = eq_df["trade_date"].dt.strftime("%Y-%m-%d")
    store.upsert_equity_bars(eq_df)

    # 1. Verify M1.11 in Broad Market
    broad_card = evaluate_broad_market_module(engine.provider, cfg)
    r_m11 = next((r for r in broad_card.readings if r.indicator_id == "M1.11"), None)
    assert r_m11 is not None
    assert r_m11.raw_value is not None and r_m11.raw_value > 2.60
    assert r_m11.percentile_3y is not None and r_m11.percentile_3y >= 88.0
    assert r_m11.signal in (SignalState.WARNING, SignalState.BEARISH_EXIT)
    assert r_m11.extra.get("margin_obs_date") == sse_dates[-2].strftime("%Y-%m-%d")
    assert r_m11.extra.get("margin_net_5d_yi") < 0

    # 2. Verify M3.25 in Hard Tech Offense ('价滞杠杆增' / falling-knife leverage divergence!)
    tech_card, _ = evaluate_tech_offense_module(engine.provider, cfg)
    r_m25 = next((r for r in tech_card.readings if r.indicator_id == "M3.25"), None)
    assert r_m25 is not None
    assert r_m25.percentile_3y is not None and r_m25.percentile_3y >= 85.0
    assert r_m25.signal in (SignalState.WARNING, SignalState.BEARISH_EXIT)
    assert r_m25.extra.get("leverage_divergence") is True
    assert "SECTOR:COMPUTING" in (r_m25.extra.get("sub_sector_margin_pct") or {})

    # 3. Verify Sector & Stock margin fields + Bilingual Catalog & Localization
    comp_spec = universe.get_asset("SECTOR:COMPUTING")
    assert comp_spec is not None
    sec_snap = evaluate_sector_basket(comp_spec, engine.provider, cfg)
    assert sec_snap.get("margin_cap_ratio_pct") is not None and sec_snap["margin_cap_ratio_pct"] > 3.5
    assert sec_snap.get("margin_net_5d_yi") is not None and sec_snap["margin_net_5d_yi"] > 0

    stk_spec = universe.get_asset("300308.SZ")
    assert stk_spec is not None
    stk_diag = evaluate_stock_diagnostics(
        stk_spec,
        engine.provider,
        cfg,
        broad_score=broad_card.score,
        sector_diagnostics={"SECTOR:COMPUTING": sec_snap},
    )
    assert stk_diag.get("margin_cap_ratio_pct") is not None and stk_diag["margin_cap_ratio_pct"] > 4.0
    assert stk_diag.get("margin_balance_yi") is not None and stk_diag["margin_balance_yi"] > 100.0
    assert stk_diag.get("margin_obs_date") == sse_dates[-2].strftime("%Y-%m-%d")

    cat_ids = {s.indicator_id for s in INDICATORS_CATALOG}
    assert {"M1.11", "M3.25"} <= cat_ids
    full_snap = engine.compute_snapshot(scenario="live")
    zh_snap = localize_snapshot(full_snap.to_dict(), lang="zh")
    zh_m11 = next(r for r in zh_snap["modules"]["broad_market"]["readings"] if r["indicator_id"] == "M1.11")
    zh_m25 = next(r for r in zh_snap["modules"]["tech_offense"]["readings"] if r["indicator_id"] == "M3.25")
    assert "融资" in zh_m11["name"] and "融资" in zh_m11["interpretation"]
    assert "融资" in zh_m25["name"] and "融资" in zh_m25["interpretation"]
    cat_zh = render_catalog(cfg, lang="zh", snapshot_dict=zh_snap)
    assert cat_zh["core_indicator_count"] == 43


def test_incremental_equity_margin_auto_backfills_cold_symbols_and_handles_omitted_optional_keys(tmp_path: Path) -> None:
    """Verify cold symbols (<250 rows) trigger 1350-day backfill even at lmt=2 and omitted RZJME/RZMRE keys do not crash."""
    from unittest.mock import MagicMock
    from stock_monitor.data.sources.live_source import LiveMarketSource

    store = SQLiteStore(tmp_path / "mrg_cold.db")
    store.init_schema()
    src = LiveMarketSource(lookback_bars=850)
    captured_urls: list[str] = []

    def _fake_get(_c: object, url: str, retries: int = 2) -> MagicMock:
        captured_urls.append(url)
        resp = MagicMock()
        # Intentionally omit RZMRE & RZJME keys to test pandas 3.x Series fallback safety!
        resp.json.return_value = {
            "result": {
                "pages": 1,
                "data": [{"DATE": "2026-12-01 00:00:00", "SCODE": "300308", "RZYE": 1.65e10, "RZYEZB": 3.01}],
            }
        }
        return resp

    src._get_with_retry = _fake_get  # type: ignore[method-assign]
    src._ingest_equity_margin(MagicMock(), store, ["300308.SZ"], lmt=2)
    assert len(captured_urls) == 1
    assert "2023-" in captured_urls[0]  # 1350-day full backfill triggered automatically for cold symbol!
    eq_m = store.read_margin_equities(["300308.SZ"])
    assert len(eq_m) == 1
    assert float(eq_m.iloc[0]["rzyezb_pct"]) == pytest.approx(3.01)
    assert pd.isna(eq_m.iloc[0]["rzjme_yi"])


def test_stale_pre_margin_snapshot_cache_auto_invalidates_during_lunch_or_off_hours(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When upgrading via `git pull` on an existing DB whose cached snapshot lacks M1.11/M3.25, `/api/v1/cockpit` must auto-sync."""
    from datetime import datetime, timedelta, timezone
    from starlette.testclient import TestClient
    from stock_monitor.web.app import create_app

    cst = timezone(timedelta(hours=8))
    lunch_time = datetime(2026, 12, 2, 12, 30, 0, tzinfo=cst)
    db_path = tmp_path / "stale_upg.db"
    cfg = load_app_config(Path("config"))
    store = SQLiteStore(db_path)
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)

    # Seed old-style snapshot WITHOUT schema_version / M1.11 / M3.25 and clear margin tables
    snap = engine.seed_demo_and_compute(scenario="balanced", lookback_days=200)
    stale_dict = snap.to_dict()
    stale_dict.pop("schema_version", None)
    stale_dict["modules"]["broad_market"]["readings"] = [
        r for r in stale_dict["modules"]["broad_market"]["readings"] if r["indicator_id"] != "M1.11"
    ]
    with store._connect() as conn:
        conn.execute("DELETE FROM margin_market_daily")
        conn.execute("DELETE FROM margin_equity_daily")
    store.save_cockpit_snapshot("2026-12-02", "live", stale_dict)

    synced: list[bool] = []

    def _fake_live_sync(self: DashboardEngine, *, fast_incremental: bool = False):
        synced.append(fast_incremental)
        fresh = self.seed_demo_and_compute(scenario="balanced", lookback_days=200)
        self.store.save_cockpit_snapshot("2026-12-02", "live", fresh.to_dict())
        return fresh, {"latest_trade_date": "2026-12-02", "synced_at": "2026-12-02 12:30:05"}

    monkeypatch.setattr(DashboardEngine, "sync_realtime_and_compute", _fake_live_sync)
    app = create_app(db_path=db_path, default_mode="live", now_fn=lambda: lunch_time)
    with TestClient(app) as client:
        # Even without refresh=1 during lunch break, stale schema MUST auto-trigger sync & populate M1.11 / M3.25!
        r = client.get("/api/v1/cockpit?lang=zh")
        assert r.status_code == 200
        payload = r.json()
        assert payload["cache_hit"] is False
        assert payload["sync_reason"] == "schema_upgrade_backfill"
        assert synced == [True]
        b_ids = {x["indicator_id"]: x["raw_value"] for x in payload["snapshot"]["modules"]["broad_market"]["readings"]}
        t_ids = {x["indicator_id"]: x["raw_value"] for x in payload["snapshot"]["modules"]["tech_offense"]["readings"]}
        assert b_ids.get("M1.11") is not None
        assert t_ids.get("M3.25") is not None
