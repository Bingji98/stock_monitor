"""TDD regression suite for comprehensive data-source continuity, futures rollover OI, and catalog/formula unit parity."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest

from stock_monitor.catalog import INDICATORS_BY_ID
from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sources.live_source import LiveMarketSource
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import SignalState
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.modules.broad_market import evaluate_broad_market_module
from stock_monitor.modules.smart_money import evaluate_smart_money_module


def _cfg_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "config"


def _seed_sample_equities(store: SQLiteStore, dates: list[str]) -> None:
    """Seed 4 sample equities where 3 of 4 (75%) sit well above MA20/60/200."""
    rows = []
    for k, sym in enumerate(("600519.SH", "600036.SH", "300308.SZ", "688981.SH")):
        for i, dt in enumerate(dates):
            # First 3 stocks trend up (above MA20/60/200 -> 75% sample breadth); 4th trends down
            px = 100.0 * (1.0 + (0.002 if k < 3 else -0.002) * i)
            prev_px = 100.0 * (1.0 + (0.002 if k < 3 else -0.002) * max(0, i - 1))
            rows.append(
                {
                    "symbol": sym,
                    "trade_date": dt,
                    "open": prev_px,
                    "high": px * 1.01,
                    "low": px * 0.99,
                    "close": px,
                    "prev_close": prev_px,
                    "volume": 1e6,
                    "amount": 1e8,
                    "adj_factor": 1.0,
                    "free_float_mv": 5e10,
                    "is_st": 0,
                    "listed_days": 999,
                }
            )
    store.upsert_equity_bars(pd.DataFrame(rows))


def test_live_breadth_sync_preserves_full_all_a_on_latest_date_and_overlap(tmp_path: Path) -> None:
    """When latest_date & prior dates have full_all_a breadth, live_metrics sync must NOT overwrite ma20/60/200 or pairwise_corr."""
    store = SQLiteStore(tmp_path / "mb_preserve.db")
    store.init_schema()

    dates = pd.bdate_range("2025-12-01", periods=230).strftime("%Y-%m-%d").tolist()
    _seed_sample_equities(store, dates)

    # Seed full_all_a breadth (31.2% / 16.2% / 11.7%, pairwise_corr=0.142) vs sample's 75.0%!
    store.upsert_market_breadth(
        pd.DataFrame(
            [
                {
                    "trade_date": dt,
                    "adv_count": 2100,
                    "dec_count": 2900,
                    "total_count": 5200,
                    "ma20_pct": 31.2,
                    "ma60_pct": 16.2,
                    "ma200_pct": 11.7,
                    "nh60_nl60_pct": -4.5,
                    "nh250_nl250_pct": -6.2,
                    "trin": 1.08,
                    "log_trin": float(np.log(1.08)),
                    "trin_ma10": 1.05,
                    "free_float_turnover_pct": 2.30,
                    "amihud_illiq": 0.042,
                    "top5_conc_pct": 46.0,
                    "pairwise_corr": 0.142,
                    "margin_buy_ratio_pct": 9.1,
                    "margin_net_buy_yi": 18.5,
                    "broad_etf_net_flow_yi": 3.2,
                    "breadth_source": "full_all_a",
                }
                for dt in dates
            ]
        )
    )

    src = LiveMarketSource(lookback_bars=230)
    empty_resp = MagicMock()
    empty_resp.json.return_value = {"result": {"data": []}}
    src._get_with_retry = MagicMock(return_value=empty_resp)  # type: ignore[method-assign]
    src._fetch_etf_share_flows = MagicMock(return_value=pd.Series(dtype=float))  # type: ignore[method-assign]

    live_metrics = {
        "adv_count": 3498,
        "dec_count": 1536,
        "total_count": 5204,
        "trin": 0.72,
        "turnover_pct": 2.41,
        "amihud_illiq": 0.039,
        "top5_conc_pct": 46.86,
        "limit_up_count": 72,
        "limit_down_count": 4,
        "broken_limit_rate_pct": 24.5,
    }
    src._ingest_breadth_and_margin(
        MagicMock(),
        store,
        pd.Series([1.74e12, 1.82e12], index=dates[-2:]),
        live_metrics,
        dates[-1],
        lmt=2,
    )

    mb_after = store.read_market_breadth()
    last_row = mb_after.iloc[-1]
    prev_row = mb_after.iloc[-2]
    assert int(last_row["adv_count"]) == 3498
    assert float(last_row["top5_conc_pct"]) == pytest.approx(46.86)
    assert float(last_row["ma20_pct"]) == pytest.approx(31.2, abs=1e-3)
    assert float(last_row["ma60_pct"]) == pytest.approx(16.2, abs=1e-3)
    assert float(last_row["ma200_pct"]) == pytest.approx(11.7, abs=1e-3)
    assert float(last_row["pairwise_corr"]) == pytest.approx(0.142, abs=1e-3)
    assert float(prev_row["pairwise_corr"]) == pytest.approx(0.142, abs=1e-3)
    assert str(last_row["breadth_source"]) == "full_all_a"


def test_live_breadth_sync_delta_chains_ma_breadth_on_new_trading_day(tmp_path: Path) -> None:
    """On a brand-new trading day not yet backfilled, ma20/60/200 must chain 1-day delta from prior full_all_a (zero +60pct cliff)."""
    store = SQLiteStore(tmp_path / "mb_chain.db")
    store.init_schema()

    dates = pd.bdate_range("2025-12-01", periods=230).strftime("%Y-%m-%d").tolist()
    _seed_sample_equities(store, dates)

    # Seed ONLY up to dates[-2] as full_all_a (ma200 = 11.71%); dates[-1] is a newly opened session!
    store.upsert_market_breadth(
        pd.DataFrame(
            [
                {
                    "trade_date": dt,
                    "adv_count": 1494,
                    "dec_count": 3572,
                    "total_count": 5201,
                    "ma20_pct": 31.21,
                    "ma60_pct": 16.25,
                    "ma200_pct": 11.71,
                    "nh60_nl60_pct": -4.0,
                    "nh250_nl250_pct": -5.5,
                    "trin": 1.12,
                    "log_trin": float(np.log(1.12)),
                    "trin_ma10": 1.06,
                    "free_float_turnover_pct": 2.35,
                    "amihud_illiq": 0.041,
                    "top5_conc_pct": 46.01,
                    "pairwise_corr": 0.1416,
                    "margin_buy_ratio_pct": 9.2,
                    "margin_net_buy_yi": 15.0,
                    "broad_etf_net_flow_yi": 2.0,
                    "breadth_source": "full_all_a",
                }
                for dt in dates[:-1]
            ]
        )
    )

    src = LiveMarketSource(lookback_bars=230)
    empty_resp = MagicMock()
    empty_resp.json.return_value = {"result": {"data": []}}
    src._get_with_retry = MagicMock(return_value=empty_resp)  # type: ignore[method-assign]
    src._fetch_etf_share_flows = MagicMock(return_value=pd.Series(dtype=float))  # type: ignore[method-assign]

    live_metrics = {
        "adv_count": 3498,
        "dec_count": 1536,
        "total_count": 5204,
        "trin": 0.72,
        "turnover_pct": 2.41,
        "top5_conc_pct": 46.86,
    }
    src._ingest_breadth_and_margin(
        MagicMock(),
        store,
        pd.Series([1.82e12, 1.74e12], index=dates[-2:]),
        live_metrics,
        dates[-1],
        lmt=2,
    )

    mb_after = store.read_market_breadth()
    last_row = mb_after.iloc[-1]
    # Sample breadth stays constant 75% -> 75% (delta = 0.0), so chained ma200_pct stays ~11.71%, NEVER jumping to 75.0%!
    assert float(last_row["ma200_pct"]) == pytest.approx(11.71, abs=1.0)
    assert float(last_row["ma20_pct"]) == pytest.approx(31.21, abs=1.0)
    assert float(last_row["pairwise_corr"]) == pytest.approx(0.1416, abs=0.01)


def test_cffex_futures_product_wide_oi_has_no_contract_roll_cliff(tmp_path: Path) -> None:
    """Across IM2611 -> IM2612 rollover week, total_oi must reflect product-wide OI without +300% single-contract roll spikes."""
    cfg = load_app_config(_cfg_dir())
    store = SQLiteStore(tmp_path / "fut_roll.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)

    dts = [
        "2026-11-11",
        "2026-11-12",
        "2026-11-13",
        "2026-11-16",
        "2026-11-17",
        "2026-11-18",
        "2026-11-19",
        "2026-11-20",
        "2026-11-23",
        "2026-11-24",
    ]
    n = len(dts)
    src = LiveMarketSource(lookback_bars=30)

    def _mock_qq(_cl, code, fqt="", lmt=30, market="cn"):
        return pd.DataFrame(
            {
                "trade_date": dts,
                "open": [6200.0] * n,
                "high": [6250.0] * n,
                "low": [6150.0] * n,
                "close": [6200.0 + 10.0 * i for i in range(n)],
                "volume": [1e9] * n,
                "amount": [2e11] * n,
            }
        )

    # Simulate real CFFEX rollover: expiring 2611 bleeds OI from 95k -> 20k while 2612 absorbs OI from 185k -> 265k!
    oi_2611 = [95000, 88000, 81000, 73000, 68000, 48000, 32000, 15000, 0, 0]
    oi_2612 = [185000, 193000, 201000, 210000, 216000, 238000, 255000, 272000, 268000, 271000]
    oi_2701 = [0, 0, 0, 0, 0, 0, 0, 0, 22000, 24000]
    oi_2703 = [42000] * n
    oi_2706 = [18000] * n

    def _mock_fut(_cl, code, *, global_fut=False, lmt=None):
        if code.endswith("0"):
            # Dominant single-contract continuous (Sina IM0)
            return pd.DataFrame(
                {
                    "trade_date": dts,
                    "open": [6180.0] * n,
                    "high": [6230.0] * n,
                    "low": [6130.0] * n,
                    "close": [6185.0 + 10.0 * i for i in range(n)],
                    "volume": [240000.0] * n,
                    "oi": [float(x) for x in oi_2612],
                }
            )
        yymm = code[-4:]
        oi_map = {
            "2611": oi_2611,
            "2612": oi_2612,
            "2701": oi_2701,
            "2703": oi_2703,
            "2706": oi_2706,
        }
        if yymm in oi_map:
            vals = oi_map[yymm]
            rows = [
                {
                    "trade_date": dts[i],
                    "open": 6180.0,
                    "high": 6230.0,
                    "low": 6130.0,
                    "close": 6180.0 + 10.0 * i,
                    "volume": 80000.0,
                    "oi": float(vals[i]),
                }
                for i in range(n)
                if vals[i] > 0
            ]
            return pd.DataFrame(rows)
        return pd.DataFrame()

    src._fetch_qq_kline = _mock_qq  # type: ignore[method-assign]
    src._fetch_sina_futures = _mock_fut  # type: ignore[method-assign]
    src._fetch_cffex_xml_on_date = MagicMock(return_value=None)  # type: ignore[method-assign]
    src._fetch_cffex_member_net_short = MagicMock(return_value=None)  # type: ignore[method-assign]

    src._ingest_all_futures(MagicMock(), store, lmt=10)

    im_df = store.read_futures_daily(["IM"]).sort_values("trade_date")
    oi_pct_1d = im_df["total_oi"].pct_change().dropna().abs() * 100.0
    # Product-wide OI stays smoothly around ~340,000 across 2026-11-17 -> 2026-11-18 (< 5% daily move, NEVER +300%!)
    assert float(im_df["total_oi"].min()) > 300000.0
    assert float(oi_pct_1d.max()) < 8.0

    card, _ = evaluate_smart_money_module(MarketDataProvider(store, uni), cfg)
    r_m11 = next(r for r in card.readings if r.indicator_id == "M2.11")
    assert r_m11.raw_value is not None
    assert abs(float(r_m11.raw_value)) < 15.0


def test_m1_10_zbt_percentage_scale_and_100pct_catalog_unit_parity(tmp_path: Path) -> None:
    """M1.10 Zweig Breadth Thrust must output 0-100% scale, and ALL 43 core indicators must match catalog units."""
    cfg = load_app_config(_cfg_dir())
    store = SQLiteStore(tmp_path / "parity.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    eng = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap = eng.seed_demo_and_compute("balanced", lookback_days=120)
    mismatches = []
    m1_10_reading = None
    for mod in snap.modules.values():
        for r in mod.readings:
            if r.indicator_id == "M1.10":
                m1_10_reading = r
            spec = INDICATORS_BY_ID.get(r.indicator_id)
            assert spec is not None, f"Missing catalog entry for {r.indicator_id}"
            if spec.unit != r.unit:
                mismatches.append((r.indicator_id, r.unit, spec.unit))

    assert m1_10_reading is not None
    assert m1_10_reading.unit == "%"
    assert m1_10_reading.raw_value is not None and 10.0 <= float(m1_10_reading.raw_value) <= 95.0
    assert mismatches == [], f"Engine vs Catalog unit mismatches: {mismatches}"

    # Verify Zweig Breadth Thrust fires BULLISH_ENTRY when 10D EMA surges from <=40% to >=61.5%
    dates = pd.bdate_range("2026-06-01", periods=80)
    mb_rows = []
    for i, dt in enumerate(dates):
        # First 72 sessions washed out (adv=1000, dec=4000 -> 20%), last 8 sessions thrusting (adv=4500, dec=500 -> 90%)
        adv = 1000 if i < 72 else 4500
        dec = 4000 if i < 72 else 500
        mb_rows.append(
            {
                "trade_date": dt.strftime("%Y-%m-%d"),
                "adv_count": adv,
                "dec_count": dec,
                "total_count": 5000,
                "ma20_pct": 55.0,
                "ma60_pct": 50.0,
                "ma200_pct": 48.0,
                "nh60_nl60_pct": 2.0,
                "nh250_nl250_pct": 1.0,
                "trin": 0.85,
                "log_trin": float(np.log(0.85)),
                "trin_ma10": 0.90,
                "free_float_turnover_pct": 2.4,
                "amihud_illiq": 0.04,
                "top5_conc_pct": 42.0,
                "pairwise_corr": 0.22,
                "margin_buy_ratio_pct": 9.0,
                "breadth_source": "full_all_a",
            }
        )
    store2 = SQLiteStore(tmp_path / "zbt_thrust.db")
    store2.init_schema()
    store2.upsert_market_breadth(pd.DataFrame(mb_rows))
    card2 = evaluate_broad_market_module(MarketDataProvider(store2, UniverseStore(cfg, store2)), cfg)
    r_zbt = next(r for r in card2.readings if r.indicator_id == "M1.10")
    assert r_zbt.unit == "%"
    assert float(r_zbt.raw_value) >= 61.5
    assert r_zbt.extra["zbt_thrust_fired"] is True
    assert r_zbt.signal == SignalState.BULLISH_ENTRY
