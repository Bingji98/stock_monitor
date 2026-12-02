"""TDD Batch 1 (P0) reproducer suite for Audit Items A1, A2, D1, and D3."""

from __future__ import annotations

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
from stock_monitor.factors.equity_pipeline import evaluate_stock_diagnostics
from stock_monitor.modules.barbell import evaluate_barbell_module
from stock_monitor.modules.dividend_defense import evaluate_dividend_defense_module
from stock_monitor.web.app import create_app


def _config_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "config"


def test_a1_demo_scenario_never_mutates_live_sqlite_tables(tmp_path: Path) -> None:
    """Audit A1 (P0): Browsing uncached demo scenarios must never overwrite live market rows."""
    live_db = tmp_path / "live_prod.db"
    store = SQLiteStore(live_db)
    store.init_schema()

    store.upsert_index_bars(
        pd.DataFrame(
            [
                {
                    "symbol": "000300.SH",
                    "trade_date": "2026-11-30",
                    "open": 4100.0,
                    "high": 4130.0,
                    "low": 4090.0,
                    "close": 4114.32,
                    "amount": 3.2e11,
                    "pe_ttm": 13.5,
                    "div_yield_ttm": 2.8,
                    "ma20_breadth_pct": 58.0,
                    "ma60_breadth_pct": 54.0,
                }
            ]
        )
    )
    store.upsert_market_breadth(
        pd.DataFrame(
            [
                {
                    "trade_date": "2026-11-30",
                    "adv_count": 3100,
                    "dec_count": 1900,
                    "total_count": 5117,
                    "ma20_pct": 58.0,
                    "ma60_pct": 54.0,
                    "ma200_pct": 51.0,
                    "nh60_nl60_pct": 2.4,
                    "nh250_nl250_pct": 1.1,
                    "trin": 0.88,
                    "log_trin": float(np.log(0.88)),
                    "trin_ma10": 0.92,
                    "free_float_turnover_pct": 2.45,
                    "amihud_illiq": 0.035,
                    "top5_conc_pct": 45.2,
                    "pairwise_corr": 0.28,
                    "margin_buy_ratio_pct": 10.4,
                    "broad_etf_net_flow_yi": 18.5,
                    "limit_up_count": 68,
                    "limit_down_count": 7,
                    "broken_limit_rate_pct": 22.0,
                    "prev_limit_up_prem_pct": 2.1,
                }
            ]
        )
    )

    before_idx = store.read_index_bars(["000300.SH"]).copy()
    before_mb = store.read_market_breadth().copy()

    app = create_app(config_dir=_config_dir(), db_path=live_db, default_mode="live")
    client = TestClient(app)

    for scen in ("balanced", "tech_boom_crowded"):
        resp = client.get(f"/api/v1/cockpit?scenario={scen}")
        assert resp.status_code == 200
        assert resp.json()["scenario"] == scen

    after_idx = store.read_index_bars(["000300.SH"])
    after_mb = store.read_market_breadth()

    assert len(after_idx) == len(before_idx) == 1
    assert float(after_idx.iloc[0]["close"]) == pytest.approx(4114.32, abs=1e-6)
    assert len(after_mb) == len(before_mb) == 1
    assert int(after_mb.iloc[0]["adv_count"]) == 3100


def test_a2_incremental_sync_preserves_older_historical_rows_unchanged(tmp_path: Path) -> None:
    """Audit A2 (P0): A 5-bar incremental sync must never backfill/overwrite older historical rows."""
    store = SQLiteStore(tmp_path / "inc_test.db")
    store.init_schema()

    dates = pd.bdate_range("2025-09-01", periods=80).strftime("%Y-%m-%d").tolist()
    target_old_date = dates[40]  # e.g. late Oct 2025, well outside last 5 bars

    eq_rows = []
    for sym in ("600519.SH", "300750.SZ", "601398.SH", "600900.SH"):
        for i, dt in enumerate(dates):
            eq_rows.append(
                {
                    "symbol": sym,
                    "trade_date": dt,
                    "open": 100.0 + i * 0.2,
                    "high": 101.0 + i * 0.2,
                    "low": 99.0 + i * 0.2,
                    "close": 100.5 + i * 0.2,
                    "prev_close": 100.3 + i * 0.2,
                    "amount": 5.0e9,
                    "free_float_mv": 2.0e11,
                    "adj_factor": 1.0,
                    "is_st": 0,
                    "is_suspended": 0,
                    "listed_days": 999,
                }
            )
    store.upsert_equity_bars(pd.DataFrame(eq_rows))

    mb_rows = []
    for dt in dates[:-2]:
        is_sentinel = dt == target_old_date
        mb_rows.append(
            {
                "trade_date": dt,
                "adv_count": 3333 if is_sentinel else 2600,
                "dec_count": 1555 if is_sentinel else 2300,
                "total_count": 5100,
                "ma20_pct": 61.5,
                "ma60_pct": 55.0,
                "ma200_pct": 52.0,
                "nh60_nl60_pct": 1.5,
                "nh250_nl250_pct": 0.8,
                "trin": 0.91,
                "log_trin": float(np.log(0.91)),
                "trin_ma10": 0.93,
                "free_float_turnover_pct": 2.345 if is_sentinel else 2.1,
                "amihud_illiq": 0.038,
                "top5_conc_pct": 46.78 if is_sentinel else 41.2,
                "pairwise_corr": 0.31,
                "margin_buy_ratio_pct": 11.112 if is_sentinel else 9.5,
                "broad_etf_net_flow_yi": -122.601 if is_sentinel else 5.0,
                "limit_up_count": 77 if is_sentinel else 45,
                "limit_down_count": 6,
                "broken_limit_rate_pct": 19.5 if is_sentinel else 25.0,
                "prev_limit_up_prem_pct": 3.25 if is_sentinel else 1.2,
            }
        )
    store.upsert_market_breadth(pd.DataFrame(mb_rows))

    src = LiveMarketSource(lookback_bars=850)
    fake_client = MagicMock()
    fake_resp = MagicMock()
    # Return only last 5 dates of fixed margin data (11.0% ratio, 2.0% turnover, 0 net buy)
    fake_resp.json.return_value = {
        "result": {
            "data": [
                {
                    "DIM_DATE": f"{d} 00:00:00",
                    "RZMRE": 1.1e11,
                    "LTSZ": 5.0e13,
                    "RZJME": 0.0,
                }
                for d in reversed(dates[-5:])
            ]
        }
    }
    src._get_with_retry = MagicMock(return_value=fake_resp)

    tot_amt_5d = pd.Series([1.0e12] * 5, index=dates[-5:])
    src._ingest_breadth_and_margin(
        fake_client,
        store,
        tot_amt_5d,
        {"total_count": 5120, "adv_count": 2900, "dec_count": 2100, "turnover_pct": 2.2, "top5_conc_pct": 44.1},
        dates[-1],
        lmt=5,
    )

    after_mb = store.read_market_breadth()
    old_row = after_mb.loc[pd.Timestamp(target_old_date)]
    assert float(old_row["margin_buy_ratio_pct"]) == pytest.approx(11.112, abs=1e-4)
    assert float(old_row["free_float_turnover_pct"]) == pytest.approx(2.345, abs=1e-4)
    assert float(old_row["broad_etf_net_flow_yi"]) == pytest.approx(-122.601, abs=1e-4)
    assert float(old_row["top5_conc_pct"]) == pytest.approx(46.78, abs=1e-4)
    assert int(old_row["adv_count"]) == 3333
    assert int(old_row["limit_up_count"]) == 77


def test_d1_csi_dividend_uses_official_index_and_total_return_without_4stock_hijack(tmp_path: Path) -> None:
    """Audit D1 (P0): 000922.CSI must reflect official 100-stock index/total-return, not a 4-stock basket."""
    cfg = load_app_config(_config_dir())
    store = SQLiteStore(tmp_path / "d1_test.db")
    store.init_schema()
    universe = UniverseStore(cfg, store)

    dates = pd.bdate_range("2026-07-01", periods=80).strftime("%Y-%m-%d").tolist()

    # Official 000922 Price Index falls -3.93% over last 60 sessions
    p_closes = np.linspace(5718.42, 5494.00, 80)
    # Official H00922 Total Return Index falls only -1.80% over last 60 sessions (reinvested dividends)
    tr_closes = np.linspace(9800.0, 9623.6, 80)

    idx_rows = []
    for i, dt in enumerate(dates):
        idx_rows.append(
            {
                "symbol": "000922.CSI",
                "trade_date": dt,
                "open": p_closes[i],
                "high": p_closes[i] * 1.004,
                "low": p_closes[i] * 0.996,
                "close": p_closes[i],
                "amount": 6.38e10,
                "pe_ttm": 9.17,
                "div_yield_ttm": 4.80,
                "ma20_breadth_pct": 52.0,
                "ma60_breadth_pct": 50.0,
            }
        )
        idx_rows.append(
            {
                "symbol": "H00922.CSI",
                "trade_date": dt,
                "open": tr_closes[i],
                "high": tr_closes[i] * 1.004,
                "low": tr_closes[i] * 0.996,
                "close": tr_closes[i],
                "amount": 6.38e10,
                "pe_ttm": 9.17,
                "div_yield_ttm": 4.80,
                "ma20_breadth_pct": 52.0,
                "ma60_breadth_pct": 50.0,
            }
        )
        idx_rows.append(
            {
                "symbol": "000985.CSI",
                "trade_date": dt,
                "open": 5000.0,
                "high": 5020.0,
                "low": 4980.0,
                "close": 5010.0,
                "amount": 1.80e12,
                "pe_ttm": 18.0,
                "div_yield_ttm": 2.1,
                "ma20_breadth_pct": 55.0,
                "ma60_breadth_pct": 53.0,
            }
        )
    store.upsert_index_bars(pd.DataFrame(idx_rows))

    # Meanwhile the 4 sub-bucket sample stocks rally +10% (diverging sharply from 100-stock 000922!)
    eq_rows = []
    for sym in ("600900.SH", "601398.SH", "601088.SH", "601857.SH"):
        s_closes = np.linspace(20.0, 22.2, 80)
        for i, dt in enumerate(dates):
            eq_rows.append(
                {
                    "symbol": sym,
                    "trade_date": dt,
                    "open": s_closes[i],
                    "high": s_closes[i] * 1.01,
                    "low": s_closes[i] * 0.99,
                    "close": s_closes[i],
                    "prev_close": s_closes[max(0, i - 1)],
                    "amount": 2.0e9,
                    "free_float_mv": 3.0e11,
                    "adj_factor": 1.0,
                    "is_st": 0,
                    "is_suspended": 0,
                    "listed_days": 999,
                }
            )
    store.upsert_equity_bars(pd.DataFrame(eq_rows))

    provider = MarketDataProvider(store, universe)
    raw_div = provider.get_asset_bars("000922.CSI", price_mode="raw")
    tr_div = provider.get_asset_bars("000922.CSI", price_mode="adj_bwd")

    # Raw mode must return official 000922 price index (5494.0, negative 60D return)
    assert float(raw_div["close"].iloc[-1]) == pytest.approx(5494.00, abs=1e-2)
    ret60_raw = 100.0 * (float(raw_div["close"].iloc[-1]) / float(raw_div["close"].iloc[-61]) - 1.0)
    assert ret60_raw < 0.0

    # adj_bwd mode must return official H00922 total-return index (9623.6, negative 60D return, NOT +8% 4-stock rally!)
    assert float(tr_div["close"].iloc[-1]) == pytest.approx(9623.60, abs=1e-2)
    ret60_tr = 100.0 * (float(tr_div["close"].iloc[-1]) / float(tr_div["close"].iloc[-61]) - 1.0)
    assert ret60_tr < 0.0

    # Sub-bucket diagnostic split (M4.27) must still work cleanly
    sub_b = provider.get_sub_bucket_closes("000922.CSI")
    assert {"stable", "cyclical"} <= set(sub_b.columns)


def test_d3_watchlist_stock_reports_unadjusted_rmb_price_and_stop_scale(tmp_path: Path) -> None:
    """Audit D3 (P0): Watchlist stock close & stop reference must be in unadjusted RMB, not 6.36x hfq units."""
    cfg = load_app_config(_config_dir())
    store = SQLiteStore(tmp_path / "d3_test.db")
    store.init_schema()
    universe = UniverseStore(cfg, store)

    dates = pd.bdate_range("2026-06-01", periods=90).strftime("%Y-%m-%d").tolist()
    adj_factor = 6.3644429

    eq_rows = []
    idx_rows = []
    for i, dt in enumerate(dates):
        raw_c = 494.81 if i == len(dates) - 1 else (420.0 + i * 0.9)
        eq_rows.append(
            {
                "symbol": "300308.SZ",
                "trade_date": dt,
                "open": raw_c * 0.99,
                "high": raw_c * 1.02,
                "low": raw_c * 0.97,
                "close": raw_c,
                "prev_close": raw_c * 0.995,
                "amount": 8.5e9,
                "free_float_mv": 4.2e11,
                "adj_factor": adj_factor,
                "is_st": 0,
                "is_suspended": 0,
                "listed_days": 999,
            }
        )
        idx_rows.append(
            {
                "symbol": "000300.SH",
                "trade_date": dt,
                "open": 3900.0 + i,
                "high": 3920.0 + i,
                "low": 3880.0 + i,
                "close": 3910.0 + i,
                "amount": 3.0e11,
                "pe_ttm": 13.0,
                "div_yield_ttm": 2.8,
                "ma20_breadth_pct": 55.0,
                "ma60_breadth_pct": 52.0,
            }
        )
    store.upsert_equity_bars(pd.DataFrame(eq_rows))
    store.upsert_index_bars(pd.DataFrame(idx_rows))

    provider = MarketDataProvider(store, universe)
    spec = universe.get_asset("300308.SZ")
    assert spec is not None

    diag = evaluate_stock_diagnostics(
        spec,
        provider,
        cfg,
        broad_score=62.0,
        sector_diagnostics={"SECTOR:COMPUTING": {"crowding_percentile_3y": 55.0}},
    )

    assert diag["close"] == pytest.approx(494.81, abs=0.01)
    assert 300.0 < diag["stop_loss_2atr"] < 494.81
    assert 1.0 < diag["atr_14"] < 80.0
