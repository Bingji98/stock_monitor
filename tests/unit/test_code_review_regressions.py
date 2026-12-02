"""Regression tests for `ecc:code-review` findings (CR1–CR5)."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest
from starlette.testclient import TestClient

from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sources.live_source import LiveMarketSource
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.web.app import create_app


def test_cr1_legacy_sqlite_notnull_migration(tmp_path: Path) -> None:
    """CR1 (HIGH): Upgrading a legacy `NOT NULL` SQLite DB must rebuild nullable columns cleanly."""
    db_path = tmp_path / "legacy.db"
    with sqlite3.connect(str(db_path)) as conn:
        conn.executescript(
            """
            CREATE TABLE market_breadth_daily (
                trade_date TEXT PRIMARY KEY,
                adv_count INTEGER NOT NULL,
                dec_count INTEGER NOT NULL,
                total_count INTEGER NOT NULL,
                ma20_pct REAL NOT NULL,
                ma60_pct REAL NOT NULL,
                ma200_pct REAL NOT NULL,
                nh60_nl60_pct REAL NOT NULL,
                nh250_nl250_pct REAL NOT NULL,
                trin REAL NOT NULL,
                log_trin REAL NOT NULL,
                trin_ma10 REAL NOT NULL,
                free_float_turnover_pct REAL NOT NULL,
                amihud_illiq REAL NOT NULL,
                top5_conc_pct REAL NOT NULL,
                pairwise_corr REAL NOT NULL,
                margin_buy_ratio_pct REAL NOT NULL,
                broad_etf_net_flow_yi REAL NOT NULL,
                limit_up_count INTEGER NOT NULL,
                limit_down_count INTEGER NOT NULL,
                broken_limit_rate_pct REAL,
                prev_limit_up_prem_pct REAL NOT NULL
            );
            INSERT INTO market_breadth_daily VALUES (
                '2026-11-28', 2500, 2400, 5100, 52.0, 50.0, 48.0, 1.2, 0.8,
                0.98, -0.02, 0.99, 2.3, 0.04, 24.5, 0.31, 9.2, 5.0, 65, 8, 22.0, 1.8
            );
            CREATE TABLE futures_daily (
                symbol TEXT NOT NULL,
                trade_date TEXT NOT NULL,
                spot_price REAL NOT NULL,
                front_price REAL NOT NULL,
                front_dte INTEGER NOT NULL,
                far_price REAL NOT NULL,
                far_dte INTEGER NOT NULL,
                expected_div_pts REAL NOT NULL DEFAULT 0.0,
                volume REAL NOT NULL DEFAULT 0.0,
                total_oi REAL NOT NULL DEFAULT 0.0,
                top20_long REAL NOT NULL DEFAULT 0.0,
                top20_short REAL NOT NULL DEFAULT 0.0,
                near_higher_than_far INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (symbol, trade_date)
            );
            CREATE TABLE options_daily (
                underlying TEXT NOT NULL,
                trade_date TEXT NOT NULL,
                ivix REAL NOT NULL,
                volume_pcr REAL NOT NULL,
                oi_pcr REAL NOT NULL,
                skew_25d REAL NOT NULL,
                PRIMARY KEY (underlying, trade_date)
            );
            """
        )

    store = SQLiteStore(db_path)
    store.init_schema()

    # Insert nullable unobserved rows — must NOT raise IntegrityError or coerce NULL to 0.0
    store.upsert_market_breadth(
        pd.DataFrame(
            [
                {
                    "trade_date": "2026-12-01",
                    "adv_count": 2600,
                    "dec_count": 2300,
                    "total_count": 5100,
                    "ma20_pct": 54.0,
                    "ma60_pct": 51.0,
                    "ma200_pct": 49.0,
                    "nh60_nl60_pct": 1.5,
                    "nh250_nl250_pct": 1.0,
                    "trin": 0.95,
                    "log_trin": -0.05,
                    "trin_ma10": 0.98,
                    "free_float_turnover_pct": np.nan,
                    "amihud_illiq": np.nan,
                    "top5_conc_pct": np.nan,
                    "pairwise_corr": 0.30,
                    "margin_buy_ratio_pct": np.nan,
                    "margin_net_buy_yi": np.nan,
                    "broad_etf_net_flow_yi": np.nan,
                    "limit_up_count": np.nan,
                    "limit_down_count": np.nan,
                    "broken_limit_rate_pct": np.nan,
                    "prev_limit_up_prem_pct": np.nan,
                    "breadth_source": "sample_72",
                }
            ]
        )
    )
    store.upsert_futures_daily(
        pd.DataFrame(
            [
                {
                    "symbol": "TL",
                    "trade_date": "2026-12-01",
                    "spot_price": 114.5,
                    "front_price": 114.5,
                    "front_dte": 30,
                    "far_price": 114.2,
                    "far_dte": 120,
                    "expected_div_pts": 0.0,
                    "volume": 80000.0,
                    "total_oi": 120000.0,
                    "top20_long": np.nan,
                    "top20_short": np.nan,
                    "near_higher_than_far": 1,
                }
            ]
        )
    )
    store.upsert_options_daily(
        pd.DataFrame(
            [
                {
                    "underlying": "000852.SH",
                    "trade_date": "2026-12-01",
                    "ivix": np.nan,
                    "volume_pcr": 0.88,
                    "oi_pcr": 0.92,
                    "skew_25d": np.nan,
                }
            ]
        )
    )

    mb = store.read_market_breadth()
    assert len(mb) == 2
    assert float(mb.loc[pd.Timestamp("2026-11-28"), "top5_conc_pct"]) == pytest.approx(24.5)
    assert pd.isna(mb.loc[pd.Timestamp("2026-12-01"), "top5_conc_pct"])

    fut = store.read_futures_daily(["TL"])
    assert pd.isna(fut.iloc[0]["top20_long"])

    opt = store.read_options_daily(["000852.SH"])
    assert pd.isna(opt.iloc[0]["ivix"])
    assert float(opt.iloc[0]["oi_pcr"]) == pytest.approx(0.92)


def test_cr2_cffex_consistent_oi_scale_across_incremental_sync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """CR2 (HIGH): Incremental CFFEX sync must not mix front-contract OI on T-1 with 4-contract sum OI on T."""
    store = SQLiteStore(tmp_path / "cr2.db")
    store.init_schema()
    store.upsert_index_bars(
        pd.DataFrame(
            [
                {"symbol": "000852.SH", "trade_date": "2026-12-01", "open": 6200.0, "high": 6250.0, "low": 6180.0, "close": 6220.0, "amount": 2.5e11},
                {"symbol": "000852.SH", "trade_date": "2026-12-02", "open": 6220.0, "high": 6260.0, "low": 6200.0, "close": 6240.0, "amount": 2.6e11},
            ]
        )
    )
    store.upsert_futures_daily(
        pd.DataFrame(
            [
                {
                    "symbol": "IM",
                    "trade_date": "2026-12-01",
                    "spot_price": 6220.0,
                    "front_price": 6190.0,
                    "front_dte": 18,
                    "far_price": 6120.0,
                    "far_dte": 108,
                    "expected_div_pts": 3.0,
                    "volume": 190000.0,
                    "total_oi": 289000.0,
                    "top20_long": 120000.0,
                    "top20_short": 135000.0,
                    "near_higher_than_far": 1,
                }
            ]
        )
    )

    src = LiveMarketSource(lookback_bars=850)

    def _fake_sina_fut(_client: object, code: str, *, global_fut: bool = False, lmt: int = 2) -> pd.DataFrame:
        if code.startswith("IM"):
            return pd.DataFrame(
                [
                    {"trade_date": "2026-12-01", "open": 6180.0, "high": 6200.0, "low": 6170.0, "close": 6190.0, "volume": 190000.0, "oi": 289000.0},
                    {"trade_date": "2026-12-02", "open": 6190.0, "high": 6220.0, "low": 6185.0, "close": 6210.0, "volume": 195000.0, "oi": 292000.0},
                ]
            )
        return pd.DataFrame()

    monkeypatch.setattr(src, "_fetch_sina_futures", _fake_sina_fut)
    monkeypatch.setattr(
        src,
        "_fetch_qq_kline",
        lambda _c, qq, fqt="", lmt=2, market="cn": pd.DataFrame(
            [
                {"trade_date": "2026-12-01", "open": 6200.0, "high": 6250.0, "low": 6180.0, "close": 6220.0, "volume": 1e8, "amount": 2.5e11},
                {"trade_date": "2026-12-02", "open": 6220.0, "high": 6260.0, "low": 6200.0, "close": 6240.0, "volume": 1e8, "amount": 2.6e11},
            ]
        )
        if qq == "sh000852"
        else pd.DataFrame(),
    )
    monkeypatch.setattr(
        src,
        "_fetch_cffex_member_net_short",
        lambda _c, sym, ref_date=None: ("2026-12-02", 220000.0, 248000.0, 530000.0) if sym == "IM" else None,
    )

    src._ingest_all_futures(MagicMock(), store, lmt=2)
    im = store.read_futures_daily(["IM"]).sort_values("trade_date").reset_index(drop=True)
    assert len(im) == 2
    # Front-contract OI grew smoothly from 289k -> 292k (~+1.04%), NOT +83% to 530k!
    oi_chg_pct = abs(float(im.loc[1, "total_oi"]) / float(im.loc[0, "total_oi"]) - 1.0) * 100.0
    assert oi_chg_pct < 5.0
    assert 0.0 < float(im.loc[1, "top20_long"]) <= float(im.loc[1, "total_oi"])
    assert 0.0 < float(im.loc[1, "top20_short"]) <= float(im.loc[1, "total_oi"])


def test_cr3_failed_hfq_fetch_preserves_prior_adj_factor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """CR3 (HIGH): When `hfq` K-line transiently returns empty, `adj_factor` must preserve prior factor instead of resetting to 1.0."""
    store = SQLiteStore(tmp_path / "cr3.db")
    store.init_schema()
    # Seed > 200 rows count conceptually or direct equity seed with adj_factor=6.36444
    dates = [f"2026-06-{(i % 28) + 1:02d}" for i in range(1)]
    store.upsert_equity_bars(
        pd.DataFrame(
            [
                {
                    "symbol": "300308.SZ",
                    "trade_date": "2026-12-01",
                    "open": 490.0,
                    "high": 498.0,
                    "low": 488.0,
                    "close": 494.81,
                    "prev_close": 490.0,
                    "volume": 3.0e7,
                    "amount": 1.48e10,
                    "adj_factor": 6.36444,
                    "free_float_mv": 5.5e11,
                    "is_st": 0,
                    "listed_days": 999,
                }
            ]
        )
    )
    # Seed 220 market breadth rows so incremental lmt < lookback_bars triggers
    mb_rows = [
        {
            "trade_date": d.strftime("%Y-%m-%d"),
            "adv_count": 2500,
            "dec_count": 2400,
            "total_count": 5100,
            "ma20_pct": 50.0,
            "ma60_pct": 50.0,
            "ma200_pct": 50.0,
            "nh60_nl60_pct": 0.0,
            "nh250_nl250_pct": 0.0,
            "trin": 1.0,
            "log_trin": 0.0,
            "trin_ma10": 1.0,
            "pairwise_corr": 0.3,
        }
        for d in pd.bdate_range("2026-01-05", periods=220)
    ]
    mb_rows[-1]["trade_date"] = "2026-12-01"
    store.upsert_market_breadth(pd.DataFrame(mb_rows))

    src = LiveMarketSource(lookback_bars=850)
    monkeypatch.setattr(src, "_fetch_all_a_realtime_snapshot", lambda _c: pd.DataFrame())
    monkeypatch.setattr(src, "_fetch_official_valuations", lambda _c, _d, lmt=2: {})
    monkeypatch.setattr(src, "_ingest_tmt_sectors", lambda *a, **k: None)
    monkeypatch.setattr(src, "_ingest_macro_and_offshore", lambda *a, **k: None)
    monkeypatch.setattr(src, "_ingest_breadth_and_margin", lambda *a, **k: None)
    monkeypatch.setattr(src, "_ingest_all_futures", lambda *a, **k: None)
    monkeypatch.setattr(src, "_ingest_options", lambda *a, **k: None)

    def _fake_qq_kline(_c: object, qq: str, fqt: str = "", lmt: int = 2, market: str = "cn") -> pd.DataFrame:
        if fqt == "hfq":
            return pd.DataFrame()  # Simulate transient hfq failure!
        if qq in ("sh000985", "sz300308"):
            px = 5000.0 if qq == "sh000985" else 494.81
            return pd.DataFrame(
                [
                    {"trade_date": "2026-12-01", "open": px, "high": px, "low": px, "close": px, "volume": 1e7, "amount": 1e10},
                    {"trade_date": "2026-12-02", "open": px, "high": px, "low": px, "close": px, "volume": 1e7, "amount": 1e10},
                ]
            )
        return pd.DataFrame()

    monkeypatch.setattr(src, "_fetch_qq_kline", _fake_qq_kline)
    cfg = load_app_config(Path("config"))
    universe = UniverseStore(cfg, store)
    src.sync_all(store, universe.list_assets(), fast_incremental=True)

    eq = store.read_equity_bars(["300308.SZ"]).sort_values("trade_date").reset_index(drop=True)
    assert float(eq.iloc[-1]["adj_factor"]) == pytest.approx(6.36444, rel=1e-4)


def test_cr4_active_scenario_resets_to_live_and_intraday_tr_chains(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """CR4 (MEDIUM): Switching back to `scenario=live` must reset `active_scenario`, and intraday `000922` chains onto `H00922`."""
    cfg = load_app_config(Path("config"))
    store = SQLiteStore(tmp_path / "live_cr4.db")
    store.init_schema()
    universe = UniverseStore(cfg, store)

    # Seed intraday 000922.CSI (+2.0% on 2026-12-02) while H00922.CSI stops at 2026-12-01 EOD
    store.upsert_index_bars(
        pd.DataFrame(
            [
                {"symbol": "000922.CSI", "trade_date": "2026-12-01", "open": 5000.0, "high": 5000.0, "low": 5000.0, "close": 5000.0, "amount": 2e10},
                {"symbol": "000922.CSI", "trade_date": "2026-12-02", "open": 5000.0, "high": 5100.0, "low": 5000.0, "close": 5100.0, "amount": 2.2e10},
                {"symbol": "H00922.CSI", "trade_date": "2026-12-01", "open": 10000.0, "high": 10000.0, "low": 10000.0, "close": 10000.0, "amount": 2e10},
            ]
        )
    )
    prov = MarketDataProvider(store, universe)
    tr_bars = prov.get_asset_bars("000922.CSI", price_mode="adj_bwd")
    assert pd.Timestamp("2026-12-02") in tr_bars.index
    assert float(tr_bars.loc[pd.Timestamp("2026-12-02"), "close"]) == pytest.approx(10200.0, rel=1e-5)

    # Seed minimal live snapshot and verify scenario=balanced -> scenario=live -> default scenario
    engine = DashboardEngine(cfg=cfg, store=store, universe=universe)
    snap = engine.seed_demo_and_compute(scenario="balanced", lookback_days=90)
    store.save_cockpit_snapshot(snap.as_of_date, "live", snap.to_dict())

    app = create_app(cfg=cfg, store=store, universe=universe, engine=engine)
    monkeypatch.setattr("stock_monitor.web.app.should_serve_cached_snapshot", lambda *a, **k: (True, "cached_test"))
    client = TestClient(app)

    r_demo = client.get("/api/v1/cockpit?scenario=balanced")
    assert r_demo.status_code == 200 and r_demo.json()["scenario"] == "balanced"

    r_live = client.get("/api/v1/cockpit?scenario=live")
    assert r_live.status_code == 200 and r_live.json()["scenario"] == "live"

    r_default = client.get("/api/v1/cockpit")
    assert r_default.status_code == 200
    assert r_default.json()["scenario"] == "live"
