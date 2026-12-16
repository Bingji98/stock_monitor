"""TDD Batch 2 (P1) reproducer suite for Audit Items A3-A5, B1-B5, and C1-C6."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest

from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sources.live_source import (
    LiveMarketSource,
    is_a_share_trading_session,
    latest_completed_trading_day,
)
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.modules.broad_market import evaluate_broad_market_module
from stock_monitor.modules.smart_money import evaluate_smart_money_module
from stock_monitor.operators.microstructure import compute_amihud_illiq

_CST = timezone(timedelta(hours=8))


def _config_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "config"


def test_a3_hstech_and_a50_use_hkex_sgx_calendars_preventing_1500_lookahead(tmp_path: Path) -> None:
    """Audit A3 (P1): HSTECH (16:00 HKT) and A50 (17:00 SGT) must not leak into SSE 15:00 BJT."""
    cfg = load_app_config(_config_dir())
    store = SQLiteStore(tmp_path / "a3.db")
    store.init_schema()
    universe = UniverseStore(cfg, store)

    src = LiveMarketSource(lookback_bars=30)
    fake_client = MagicMock()

    def _mock_qq(_cl, code, fqt="", lmt=30, market="cn"):
        if code == "hkHSTECH":
            return pd.DataFrame(
                {
                    "trade_date": ["2026-11-30", "2026-12-01"],
                    "open": [4400.0, 4500.0],
                    "high": [4450.0, 4600.0],
                    "low": [4380.0, 4490.0],
                    "close": [4420.0, 4580.0],
                    "volume": [1e8, 1e8],
                    "amount": [1e10, 1e10],
                }
            )
        return pd.DataFrame()

    def _mock_fut(_cl, code, *, global_fut=False, lmt=None):
        if code == "CHA50CFD":
            return pd.DataFrame(
                {
                    "trade_date": ["2026-11-30", "2026-12-01"],
                    "open": [13200.0, 13400.0],
                    "high": [13300.0, 13550.0],
                    "low": [13150.0, 13380.0],
                    "close": [13250.0, 13500.0],
                    "volume": [50000.0, 50000.0],
                    "oi": [100000.0, 100000.0],
                }
            )
        return pd.DataFrame()

    src._fetch_qq_kline = _mock_qq  # type: ignore[method-assign]
    src._fetch_sina_futures = _mock_fut  # type: ignore[method-assign]
    empty_resp = MagicMock()
    empty_resp.json.return_value = {"result": {"data": []}}
    empty_resp.text = ""
    src._get_with_retry = MagicMock(return_value=empty_resp)  # type: ignore[method-assign]

    src._ingest_macro_and_offshore(fake_client, store, lmt=5)

    hk_df = store.read_macro_series(["HSTECH"])
    a50_df = store.read_macro_series(["A50"])
    assert set(hk_df["calendar"]) == {"HKEX"}
    assert set(a50_df["calendar"]) == {"SGX"}

    provider = MarketDataProvider(store, universe)
    aligned_hk = provider.get_macro_aligned("HSTECH", pd.DatetimeIndex(["2026-12-01"]))
    # At 2026-12-01 15:00 BJT, 2026-12-01 16:00 HKT close has NOT happened yet -> must see 2026-11-30 (4420.0)!
    assert float(aligned_hk["value"].iloc[0]) == pytest.approx(4420.0, abs=1e-4)


def test_a4_mainland_statutory_holidays_and_holiday_contract_expiry_roll() -> None:
    """Audit A4 (P1): Statutory Mainland holidays must be closed and roll CFFEX expiry forward."""
    # Thursday 2026-10-01 10:00 CST (National Day Golden Week) -> market CLOSED!
    nat_day = datetime(2026, 10, 1, 10, 0, tzinfo=_CST)
    assert is_a_share_trading_session(nat_day) is False

    # Monday 2026-10-05 14:00 CST -> latest completed trading day is Wed 2026-09-30!
    golden_week_mon = datetime(2026, 10, 5, 14, 0, tzinfo=_CST)
    assert latest_completed_trading_day(golden_week_mon) == date(2026, 9, 30)

    # Feb 2024 3rd Friday was 2024-02-16 (Spring Festival holiday) -> CFFEX settled Mon 2024-02-19!
    from stock_monitor.data.sources.live_source import _cffex_expiry_date
    assert _cffex_expiry_date(2024, 2) == date(2024, 2, 19)


def test_a5_incremental_equity_pull_fetches_hfq_on_ex_dividend_day_and_parses_st_name(tmp_path: Path) -> None:
    """Audit A5 (P1): Ex-dividend day must update adj_factor even when T-1 overlap close is unchanged."""
    cfg = load_app_config(_config_dir())
    store = SQLiteStore(tmp_path / "a5.db")
    store.init_schema()
    universe = UniverseStore(cfg, store)

    # Pre-seed 220 breadth rows ending 2026-11-30 so incremental lmt <= 5 triggers
    b_dates = pd.bdate_range(end="2026-11-30", periods=220).strftime("%Y-%m-%d").tolist()
    mb_df = pd.DataFrame(
        {
            "trade_date": b_dates,
            "adv_count": 2600,
            "dec_count": 2300,
            "total_count": 5100,
            "ma20_pct": 52.0,
            "ma60_pct": 50.0,
            "ma200_pct": 49.0,
            "nh60_nl60_pct": 1.0,
            "nh250_nl250_pct": 0.5,
            "trin": 0.95,
            "log_trin": -0.05,
            "trin_ma10": 0.96,
            "free_float_turnover_pct": 2.2,
            "amihud_illiq": 0.03,
            "top5_conc_pct": 42.0,
            "pairwise_corr": 0.25,
            "margin_buy_ratio_pct": 9.2,
            "broad_etf_net_flow_yi": 0.0,
            "limit_up_count": 50,
            "limit_down_count": 5,
            "broken_limit_rate_pct": 20.0,
            "prev_limit_up_prem_pct": 1.5,
        }
    )
    store.upsert_market_breadth(mb_df)
    store.upsert_equity_bars(
        pd.DataFrame(
            [
                {
                    "symbol": "600900.SH",
                    "trade_date": "2026-11-30",
                    "open": 20.0,
                    "high": 20.2,
                    "low": 19.9,
                    "close": 20.00,
                    "prev_close": 19.95,
                    "volume": 1e7,
                    "amount": 2e8,
                    "adj_factor": 2.00,
                    "free_float_mv": 5e11,
                    "is_st": 0,
                    "listed_days": 999,
                }
            ]
        )
    )

    src = LiveMarketSource(lookback_bars=250)

    def _mock_qq(_cl, code, fqt="", lmt=5, market="cn"):
        if code == "sh600900":
            if fqt == "":
                # 2026-12-01 goes ex-dividend by 1.00 RMB: raw close drops 20.00 -> 19.00 (0% total return)
                return pd.DataFrame(
                    {
                        "trade_date": ["2026-11-30", "2026-12-01"],
                        "open": [20.0, 19.0],
                        "high": [20.2, 19.1],
                        "low": [19.9, 18.9],
                        "close": [20.00, 19.00],
                        "volume": [1e7, 1e7],
                        "amount": [2e8, 1.9e8],
                    }
                )
            if fqt == "hfq":
                return pd.DataFrame(
                    {
                        "trade_date": ["2026-11-30", "2026-12-01"],
                        "open": [40.0, 40.0],
                        "high": [40.4, 40.21],
                        "low": [39.8, 39.79],
                        "close": [40.00, 40.00],
                        "volume": [1e7, 1e7],
                        "amount": [2e8, 1.9e8],
                    }
                )
        return pd.DataFrame(
            {
                "trade_date": ["2026-11-30", "2026-12-01"],
                "open": [5000.0, 5010.0],
                "high": [5020.0, 5030.0],
                "low": [4990.0, 5000.0],
                "close": [5005.0, 5015.0],
                "volume": [1e9, 1e9],
                "amount": [1.5e12, 1.6e12],
            }
        )

    src._fetch_qq_kline = _mock_qq  # type: ignore[method-assign]
    src._fetch_all_a_realtime_snapshot = MagicMock(  # type: ignore[method-assign]
        return_value=pd.DataFrame(
            [
                {
                    "code": "600900",
                    "name": "*ST测试",
                    "close": 19.0,
                    "prev_close": 19.0,
                    "open": 19.0,
                    "chg_pct": 0.0,
                    "high": 19.1,
                    "low": 18.9,
                    "amount": 1.9e8,
                    "pe_ttm": 12.0,
                    "free_float_mv": 5e11,
                    "zt_px": 19.95,
                    "dt_px": 18.05,
                }
            ]
        )
    )
    src._fetch_official_valuations = MagicMock(return_value={})  # type: ignore[method-assign]
    src._fetch_etf_float_mvs_batch = MagicMock(return_value={})  # type: ignore[method-assign]
    src._compute_hk_tech_breadth = MagicMock(return_value=(pd.Series(dtype=float), pd.Series(dtype=float)))  # type: ignore[method-assign]
    src._ingest_live_etf_shares = MagicMock()  # type: ignore[method-assign]
    src._ingest_tmt_sectors = MagicMock()  # type: ignore[method-assign]
    src._ingest_macro_and_offshore = MagicMock()  # type: ignore[method-assign]
    src._ingest_monetary_and_hibor = MagicMock()  # type: ignore[method-assign]
    src._ingest_breadth_and_margin = MagicMock()  # type: ignore[method-assign]
    src._ingest_equity_margin = MagicMock()  # type: ignore[method-assign]
    src._ingest_all_futures = MagicMock()  # type: ignore[method-assign]
    src._ingest_options = MagicMock()  # type: ignore[method-assign]

    src.sync_all(store, [universe.get_asset("600900.SH")], fast_incremental=True)  # type: ignore[list-item]
    eq_after = store.read_equity_bars(["600900.SH"]).sort_values("trade_date")
    last_row = eq_after.iloc[-1]
    assert float(last_row["adj_factor"]) == pytest.approx(40.00 / 19.00, rel=1e-4)
    assert int(last_row["is_st"]) == 1


def test_b1_b2_b3_breadth_conservation_null_unobserved_history_and_amihud_consistency(tmp_path: Path) -> None:
    """Audit B1/B2/B3 (P1): Conservation adv+dec<=total, NULL unobserved history, and median Amihud."""
    store = SQLiteStore(tmp_path / "b123.db")
    store.init_schema()
    src = LiveMarketSource(lookback_bars=80)

    dates = pd.bdate_range("2026-08-01", periods=40).strftime("%Y-%m-%d").tolist()
    eq_rows = []
    for sym in ("600519.SH", "300750.SZ", "601398.SH"):
        for i, dt in enumerate(dates):
            # Force day 10 to be a 100% crash day across all stocks (like 2025-04-07!)
            px = 90.0 if i == 10 else (100.0 + i * 0.3)
            eq_rows.append(
                {
                    "symbol": sym,
                    "trade_date": dt,
                    "open": px,
                    "high": px * 1.01,
                    "low": px * 0.99,
                    "close": px,
                    "prev_close": 103.0 if i == 10 else px,
                    "volume": 2e7,
                    "amount": 3e9,
                    "adj_factor": 1.0,
                    "free_float_mv": 1.5e11,
                    "is_st": 0,
                    "listed_days": 999,
                }
            )
    store.upsert_equity_bars(pd.DataFrame(eq_rows))

    # Live snapshot with 0 touched limit-ups
    snap_zero_zt = pd.DataFrame(
        [
            {
                "code": "600519",
                "name": "贵州茅台",
                "close": 1500.0,
                "prev_close": 1485.0,
                "open": 1490.0,
                "chg_pct": 1.01,
                "high": 1505.0,
                "low": 1485.0,
                "amount": 5.0e9,
                "pe_ttm": 22.0,
                "free_float_mv": 1.8e12,
                "zt_px": 1633.5,
                "dt_px": 1336.5,
            },
            {
                "code": "300750",
                "name": "宁德时代",
                "close": 240.0,
                "prev_close": 245.0,
                "open": 244.0,
                "chg_pct": -2.04,
                "high": 245.0,
                "low": 238.0,
                "amount": 4.0e9,
                "pe_ttm": 18.0,
                "free_float_mv": 1.0e12,
                "zt_px": 294.0,
                "dt_px": 196.0,
            },
        ]
    )
    live_m = src._compute_live_cross_section(snap_zero_zt)
    assert live_m["broken_limit_rate_pct"] is None

    # Verify Amihud operator matches live cross-section median (% return per 100M RMB)
    op_illiq = compute_amihud_illiq(
        pd.DataFrame([{"a": 0.0101, "b": -0.0204}]),
        pd.DataFrame([{"a": 5.0e9, "b": 4.0e9}]),
    )
    assert float(op_illiq.iloc[0]) == pytest.approx(live_m["amihud_illiq"], rel=1e-2)

    fake_resp = MagicMock()
    fake_resp.json.return_value = {"result": {"data": []}}
    src._get_with_retry = MagicMock(return_value=fake_resp)  # type: ignore[method-assign]
    live_m["top5_conc_pct"] = 49.2
    src._ingest_breadth_and_margin(
        MagicMock(),
        store,
        pd.Series([1.5e12] * len(dates), index=dates),
        live_m,
        dates[-1],
        lmt=80,
    )

    mb = store.read_market_breadth()
    # B1: Strict conservation on every single row (including crash day 10!)
    assert int((mb["adv_count"] + mb["dec_count"] > mb["total_count"]).sum()) == 0
    assert int((mb["adv_count"] < 0).sum()) == 0
    assert int((mb["dec_count"] < 0).sum()) == 0

    # B2 & B3: Unobserved historical rows before latest_date must be NaN, NEVER formula 39.5 + 0.09*(ma20-50)!
    hist_mb = mb.iloc[:-1]
    assert hist_mb["top5_conc_pct"].isna().all()
    assert hist_mb["limit_up_count"].isna().all()
    assert hist_mb["broken_limit_rate_pct"].isna().all()
    assert hist_mb["prev_limit_up_prem_pct"].isna().all()

    # And M1.07 still triggers WARNING on live 49.2% >= 48% static threshold even while 3Y percentile is in warmup
    cfg = load_app_config(_config_dir())
    uni = UniverseStore(cfg, store)
    card = evaluate_broad_market_module(MarketDataProvider(store, uni), cfg)
    r_conc = next(r for r in card.readings if r.indicator_id == "M1.07")
    assert r_conc.raw_value == pytest.approx(49.2, abs=0.05)
    assert r_conc.signal.value == "warning"


def test_b4_margin_net_buy_separated_from_etf_flow_and_yi_unit_exact(tmp_path: Path) -> None:
    """Audit B4 (P1): RZJME must be stored as margin_net_buy_yi (100M RMB), never mislabeled ETF Flow $bn."""
    cfg = load_app_config(_config_dir())
    store = SQLiteStore(tmp_path / "b4.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    src = LiveMarketSource(lookback_bars=80)

    dates = pd.bdate_range("2026-09-01", periods=65).strftime("%Y-%m-%d").tolist()
    store.upsert_equity_bars(
        pd.DataFrame(
            [
                {
                    "symbol": "600519.SH",
                    "trade_date": dt,
                    "open": 100.0,
                    "high": 101.0,
                    "low": 99.0,
                    "close": 100.0,
                    "prev_close": 100.0,
                    "volume": 1e7,
                    "amount": 2e9,
                    "adj_factor": 1.0,
                    "free_float_mv": 1e11,
                    "is_st": 0,
                    "listed_days": 999,
                }
                for dt in dates
            ]
        )
    )

    fake_resp = MagicMock()
    fake_resp.json.return_value = {
        "result": {
            "data": [
                {"DIM_DATE": f"{dt} 00:00:00", "RZMRE": 1.0e11, "LTSZ": 5.0e13, "RZJME": 5.7265e10}
                for dt in dates
            ]
        }
    }
    src._get_with_retry = MagicMock(return_value=fake_resp)  # type: ignore[method-assign]
    src._ingest_breadth_and_margin(
        MagicMock(),
        store,
        pd.Series([1.2e12] * len(dates), index=dates),
        {"total_count": 5100, "adv_count": 2500, "dec_count": 2400},
        dates[-1],
        lmt=80,
    )

    mb = store.read_market_breadth()
    assert "margin_net_buy_yi" in mb.columns
    assert float(mb["margin_net_buy_yi"].iloc[-1]) == pytest.approx(572.65, abs=0.05)
    # Without ETF share history, broad_etf_net_flow_yi must NOT copy 572.65 margin net buy!
    assert pd.isna(mb["broad_etf_net_flow_yi"].iloc[-1])

    card = evaluate_broad_market_module(MarketDataProvider(store, uni), cfg)
    r_mrg = next(r for r in card.readings if r.indicator_id == "M1.08")
    assert "margin_net_buy_yi" in r_mrg.extra
    assert "B RMB" not in r_mrg.interpretation


def test_b5_tmt_sectors_additive_without_clipping_and_distinct_sector_ma20(tmp_path: Path) -> None:
    """Audit B5 (P1): TMT turnover must not exceed parent via 0.22 floor clip, and sector MA20 must differ."""
    store = SQLiteStore(tmp_path / "b5.db")
    store.init_schema()
    src = LiveMarketSource(lookback_bars=40)

    dates = pd.bdate_range("2026-10-08", periods=30).strftime("%Y-%m-%d").tolist()
    # Populate distinct trend stocks for Electronics (rising) vs Computers (falling)
    eq_rows = []
    for sym, slope in [("688981.SH", 0.5), ("002371.SZ", 0.4), ("688111.SH", -0.5), ("600588.SH", -0.4), ("300308.SZ", 0.2), ("300059.SZ", -0.2)]:
        for i, dt in enumerate(dates):
            px = 100.0 + slope * i
            eq_rows.append(
                {
                    "symbol": sym,
                    "trade_date": dt,
                    "open": px,
                    "high": px * 1.01,
                    "low": px * 0.99,
                    "close": px,
                    "prev_close": px,
                    "volume": 1e7,
                    "amount": 1e9,
                    "adj_factor": 1.0,
                    "free_float_mv": 1e11,
                    "is_st": 0,
                    "listed_days": 999,
                }
            )
    store.upsert_equity_bars(pd.DataFrame(eq_rows))

    # Mock CSIndex / QQ klines where Electronics is 88% of InfoTech (>78%!)
    def _mock_qq(_cl, code, fqt="", lmt=40, market="cn"):
        amt_map = {
            "sh000993": 3000e8,  # InfoTech = 3000 yi
            "sh000994": 1000e8,  # CommService = 1000 yi -> True TMT = 4000 yi
            "sz399811": 2640e8,  # Electronics = 2640 yi (88% of InfoTech!)
            "sz399971": 300e8,
        }
        if code in amt_map:
            return pd.DataFrame(
                {
                    "trade_date": dates,
                    "open": 1000.0,
                    "high": 1010.0,
                    "low": 990.0,
                    "close": 1005.0,
                    "volume": 1e8,
                    "amount": amt_map[code],
                }
            )
        return pd.DataFrame()

    src._fetch_qq_kline = _mock_qq  # type: ignore[method-assign]
    src._fetch_csindex_perf = MagicMock(return_value=pd.DataFrame())  # type: ignore[method-assign]
    src._ingest_tmt_sectors(MagicMock(), store, pd.Series([16000e8] * len(dates), index=dates), lmt=30)

    sw = store.read_sw_sector_daily()
    last_dt = sw["trade_date"].max()
    sub_last = sw[sw["trade_date"] == last_dt]
    # Total across stored TMT sectors must equal 4000 yi (<= 3000 + 1000), NOT inflated by 0.22*3000=660 clip!
    assert float(sub_last["amount"].sum()) <= 4000e8 + 1e6
    # Distinct MA20 breadth across sectors!
    assert sub_last["ma20_pct"].nunique() >= 2


def test_c1_c2_cffex_seat_oi_bounds_and_separate_far_div_pts(tmp_path: Path) -> None:
    """Audit C1/C2 (P1): Top-20 seats must never exceed total_oi, no bfill, and far_div != front_div."""
    cfg = load_app_config(_config_dir())
    store = SQLiteStore(tmp_path / "c12.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    src = LiveMarketSource(lookback_bars=80)

    # Multi-contract CFFEX XML (IM2612 + IM2703) where sum across contracts (386k) > IM2612 OI (289k)
    xml_body = """<?xml version="1.0" encoding="GBK"?>
    <positionRank>
      <data><instrumentid>IM2612</instrumentid><datatypeid>1</datatypeid><rank>1</rank><volume>210721</volume></data>
      <data><instrumentid>IM2612</instrumentid><datatypeid>2</datatypeid><rank>1</rank><volume>236271</volume></data>
      <data><instrumentid>IM2703</instrumentid><datatypeid>1</datatypeid><rank>1</rank><volume>175481</volume></data>
      <data><instrumentid>IM2703</instrumentid><datatypeid>2</datatypeid><rank>1</rank><volume>203251</volume></data>
    </positionRank>"""

    rtj_csv = (
        "合约代码,今开盘,最高价,最低价,成交量,成交金额,持仓量,持仓变化,今收盘,今结算,前结算,涨跌1,涨跌2,Delta\n"
        "IM2612,6201,6233,6119,230145,28441660,289247,-34548,6175.4,6172.2,6244,-68.6,-71.8,--\n"
        "IM2703,6044,6082,5965,77642,9355794,239650,-5430,6019.8,6015.2,6098,-78.8,-83.4,--\n"
    )

    def _mock_get(_cl, url, retries=3):
        m = MagicMock()
        if url.endswith("IM.xml") and "202612/01" in url:
            m.status_code = 200
            m.text = xml_body
            m.content = xml_body.encode("gbk")
            return m
        if url.endswith("20261201_1.csv"):
            m.status_code = 200
            m.content = rtj_csv.encode("gbk")
            m.text = rtj_csv
            return m
        m.status_code = 404
        m.text = ""
        m.content = b""
        return m

    src._get_with_retry = _mock_get  # type: ignore[method-assign]
    hit = src._fetch_cffex_xml_on_date(MagicMock(), "IM", "2026-12-01")
    assert hit is not None
    # Whether matched on all disclosed contracts (386202 / 528897) or front contract (210721 / 289247), ratio MUST be <= 1.0!
    _, l_sum, s_sum, matched_oi = hit if len(hit) == 4 else (*hit, 289247.0)  # type: ignore[misc]
    assert 0.0 < l_sum <= matched_oi
    assert 0.0 < s_sum <= matched_oi

    # C2: Verify M2.10 far basis uses far_expected_div_pts rather than front_expected_div_pts across dividend season
    dates = pd.bdate_range("2026-02-02", periods=70).strftime("%Y-%m-%d").tolist()  # Ends early May right before May-Jul div peak!
    fut_rows = []
    for dt in dates:
        # Front expires in 10 days (0 div pts), Far expires in 100 days (spanning entire May-Jul peak = 60 div pts!)
        fut_rows.append(
            {
                "symbol": "IM",
                "trade_date": dt,
                "spot_price": 6000.0,
                "front_price": 6000.0,
                "front_dte": 10,
                "far_price": 5940.0,  # Exactly -60 pts below spot == 0% dividend-adjusted annualized basis!
                "far_dte": 100,
                "expected_div_pts": 0.0,
                "far_expected_div_pts": 60.0,
                "volume": 100000.0,
                "total_oi": 300000.0,
                "top20_long": 180000.0,
                "top20_short": 200000.0,
                "near_higher_than_far": 1,
            }
        )
    store.upsert_futures_daily(pd.DataFrame(fut_rows))
    card, _ = evaluate_smart_money_module(MarketDataProvider(store, uni), cfg)
    r_slope = next(r for r in card.readings if r.indicator_id == "M2.10")
    # Both front and far dividend-adjusted basis are 0.0% -> slope MUST be ~0.0%, NOT -3.65%!
    assert r_slope.raw_value == pytest.approx(0.0, abs=0.05)


def test_c3_c4_c6_nhci_chaining_options_null_and_yield_curve_offshore_alignment(tmp_path: Path) -> None:
    """Audit C3/C4/C6 (P1): NHCI chains continuously, option history has no fake 0.95, curve uses yields & M2.16 aligns."""
    cfg = load_app_config(_config_dir())
    store = SQLiteStore(tmp_path / "c346.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    src = LiveMarketSource(lookback_bars=80)

    # Seed prior NHCI at 1350.0 on 2026-11-30
    store.upsert_futures_daily(
        pd.DataFrame(
            [
                {
                    "symbol": "NHCI",
                    "trade_date": "2026-11-30",
                    "spot_price": 1350.0,
                    "front_price": 1350.0,
                    "front_dte": 30,
                    "far_price": 1350.0,
                    "far_dte": 120,
                    "expected_div_pts": 0.0,
                    "volume": 1e5,
                    "total_oi": 2e5,
                    "top20_long": 1e5,
                    "top20_short": 1e5,
                    "near_higher_than_far": 1,
                }
            ]
        )
    )

    # Incremental 2-bar commodity sync (+1% return on 2026-12-01)
    def _mock_fut(_cl, code, *, global_fut=False, lmt=None):
        if code in {"CU0", "CU2701", "RB0", "RB2701", "AL0", "AL2701"}:
            return pd.DataFrame(
                {
                    "trade_date": ["2026-11-30", "2026-12-01"],
                    "open": [100.0, 100.5],
                    "high": [101.0, 101.5],
                    "low": [99.5, 100.0],
                    "close": [100.0, 101.0],
                    "volume": [50000.0, 50000.0],
                    "oi": [100000.0, 100000.0],
                }
            )
        if code in {"CU2705", "RB2705", "AL2705"}:
            return pd.DataFrame(
                {
                    "trade_date": ["2026-11-30", "2026-12-01"],
                    "open": [98.0, 98.5],
                    "high": [99.0, 99.5],
                    "low": [97.5, 98.0],
                    "close": [98.2, 98.8],  # Genuine far contract price (!= 101 * 0.99 = 99.99!)
                    "volume": [20000.0, 20000.0],
                    "oi": [60000.0, 60000.0],
                }
            )
        return pd.DataFrame()

    src._fetch_sina_futures = _mock_fut  # type: ignore[method-assign]
    src._fetch_qq_kline = MagicMock(return_value=pd.DataFrame())  # type: ignore[method-assign]
    src._ingest_all_futures(MagicMock(), store, lmt=2)

    nhci_after = store.read_futures_daily(["NHCI"]).sort_values("trade_date")
    # C3: NHCI on 2026-12-01 MUST chain from 1350.0 -> 1363.5, NEVER resetting to 1000.0!
    assert float(nhci_after.iloc[-1]["front_price"]) == pytest.approx(1363.5, abs=0.5)
    cu_after = store.read_futures_daily(["CU"]).sort_values("trade_date")
    assert float(cu_after.iloc[-1]["far_price"]) == pytest.approx(98.8, abs=0.01)

    # C4: Options history must not fabricate oi_pcr = 0.95 for unobserved dates
    dates = pd.bdate_range("2026-08-01", periods=70).strftime("%Y-%m-%d").tolist()
    store.upsert_index_bars(
        pd.DataFrame(
            [
                {
                    "symbol": "000300.SH",
                    "trade_date": dt,
                    "open": 4000.0 + i,
                    "high": 4020.0 + i,
                    "low": 3990.0 + i,
                    "close": 4010.0 + i,
                    "amount": 3e11,
                    "pe_ttm": 13.0,
                    "div_yield_ttm": 2.8,
                    "ma20_breadth_pct": 55.0,
                    "ma60_breadth_pct": 52.0,
                }
                for i, dt in enumerate(dates)
            ]
        )
    )
    src._fetch_sse_options_live = MagicMock(  # type: ignore[method-assign]
        return_value={"510300.SH": {"ivix": 19.5, "volume_pcr": 0.88, "oi_pcr": 1.12, "skew_25d": 1.4}}
    )
    src._backfill_missing_options_history = MagicMock(return_value={})  # type: ignore[method-assign]
    src._fetch_cffex_mo_pcr = MagicMock(return_value=None)  # type: ignore[attr-defined]
    src._ingest_options(MagicMock(), store, lmt=70)
    opt_300 = store.read_options_daily(["510300.SH"])
    assert int((opt_300["oi_pcr"] == 0.95).sum()) == 0

    # C6: Parallel +10bp shift in CN10Y & CN30Y (0bp spread change!) while TL drops -1.8% & TS drops -0.2%
    # MUST NOT be misclassified as Bear Steepening!
    store.upsert_futures_daily(
        pd.DataFrame(
            [
                {
                    "symbol": "TL",
                    "trade_date": dt,
                    "spot_price": 115.0 if i < 59 else 112.9,  # -1.8% drop on longer duration
                    "front_price": 115.0 if i < 59 else 112.9,
                    "front_dte": 45,
                    "far_price": 114.5,
                    "far_dte": 135,
                    "expected_div_pts": 0.0,
                    "volume": 5e4,
                    "total_oi": 1e5,
                    "top20_long": 6e4,
                    "top20_short": 6e4,
                    "near_higher_than_far": 1,
                }
                for i, dt in enumerate(dates)
            ]
            + [
                {
                    "symbol": "TS",
                    "trade_date": dt,
                    "spot_price": 102.5 if i < 59 else 102.3,  # -0.2% drop on short duration
                    "front_price": 102.5 if i < 59 else 102.3,
                    "front_dte": 45,
                    "far_price": 102.3,
                    "far_dte": 135,
                    "expected_div_pts": 0.0,
                    "volume": 5e4,
                    "total_oi": 1e5,
                    "top20_long": 6e4,
                    "top20_short": 6e4,
                    "near_higher_than_far": 1,
                }
                for i, dt in enumerate(dates)
            ]
        )
    )
    store.upsert_macro_series(
        pd.DataFrame(
            [
                {"series_id": "CN10Y", "calendar": "SSE", "trade_date": dt, "value": 1.60 if i < 59 else 1.70}
                for i, dt in enumerate(dates)
            ]
            + [
                {"series_id": "CN30Y", "calendar": "SSE", "trade_date": dt, "value": 1.90 if i < 59 else 2.00}
                for i, dt in enumerate(dates)
            ]
            + [
                {"series_id": "HSTECH", "calendar": "HKEX", "trade_date": dt, "value": 4000.0 * (1.008 ** i)}
                for i, dt in enumerate(dates)
            ]
            + [
                {"series_id": "A50", "calendar": "SGX", "trade_date": dt, "value": 14000.0 - i * 15.0}
                for i, dt in enumerate(dates)
            ]
        )
    )

    sm_card, sm_meta = evaluate_smart_money_module(MarketDataProvider(store, uni), cfg)
    assert "Steepening" not in sm_meta["curve_regime"]
    r_off = next(r for r in sm_card.readings if r.indicator_id == "M2.17")
    # M2.17 unit must be "%" (5D composite return), NOT raw A50 index points!
    assert r_off.unit == "%"


def test_c5_hsahp_dual_listed_ah_pairs_weighted_reconstruction(tmp_path: Path) -> None:
    """Audit C5 (P1): HSAHP history must be built from real dual-listed A/H pairs and FX, not CSI300/HSCEI."""
    store = SQLiteStore(tmp_path / "c5.db")
    store.init_schema()
    src = LiveMarketSource(lookback_bars=20)

    # Seed A-share raw bars for 601398.SH (ICBC: 6.50 RMB) and 601088.SH (Shenhua: 42.00 RMB)
    dates = ["2026-11-30", "2026-12-01"]
    store.upsert_equity_bars(
        pd.DataFrame(
            [
                {
                    "symbol": "601398.SH",
                    "trade_date": dt,
                    "open": 6.5,
                    "high": 6.55,
                    "low": 6.45,
                    "close": 6.50,
                    "prev_close": 6.48,
                    "volume": 1e8,
                    "amount": 6.5e8,
                    "adj_factor": 1.0,
                    "free_float_mv": 1.8e12,
                    "is_st": 0,
                    "listed_days": 999,
                }
                for dt in dates
            ]
            + [
                {
                    "symbol": "601088.SH",
                    "trade_date": dt,
                    "open": 42.0,
                    "high": 42.3,
                    "low": 41.8,
                    "close": 42.00,
                    "prev_close": 41.9,
                    "volume": 2e7,
                    "amount": 8.4e8,
                    "adj_factor": 1.0,
                    "free_float_mv": 6.0e11,
                    "is_st": 0,
                    "listed_days": 999,
                }
                for dt in dates
            ]
        )
    )

    # Mock HK raw bars: 01398.HK = 5.00 HKD, 01088.HK = 32.3077 HKD, USDCNH = 7.80 (so HKDCNY = 7.80 / 7.80 = 1.00 -> A/H = 130.0!)
    def _mock_qq(_cl, code, fqt="", lmt=20, market="cn"):
        if code == "hk01398":
            return pd.DataFrame({"trade_date": dates, "open": [5.0, 5.0], "high": [5.0, 5.0], "low": [5.0, 5.0], "close": [5.00, 5.00], "volume": [1e8, 1e8], "amount": [5e8, 5e8]})
        if code == "hk01088":
            return pd.DataFrame({"trade_date": dates, "open": [32.3, 32.3], "high": [32.3, 32.3], "low": [32.3, 32.3], "close": [32.3077, 32.3077], "volume": [2e7, 2e7], "amount": [6e8, 6e8]})
        return pd.DataFrame()

    src._fetch_qq_kline = _mock_qq  # type: ignore[method-assign]
    src._fetch_sina_futures = MagicMock(return_value=pd.DataFrame())  # type: ignore[method-assign]

    def _mock_get(_cl, url, retries=3):
        m = MagicMock()
        m.status_code = 200
        m.json.return_value = {"result": {"data": []}}
        if "fx_susdcnh" in url:
            m.text = 'var _fx=("2026-11-30,7.80,7.80,7.80,7.80|2026-12-01,7.80,7.80,7.80,7.80");'
        else:
            m.text = ""
        return m

    src._get_with_retry = _mock_get  # type: ignore[method-assign]
    src._ingest_macro_and_offshore(MagicMock(), store, lmt=20)
    ah_df = store.read_macro_series(["HSAHP"])
    assert not ah_df.empty
    # At USDCNH=7.80 (~1.00 HKDCNY), 6.50 / 5.00 * 100 == 130.0!
    assert float(ah_df.iloc[-1]["value"]) == pytest.approx(130.0, abs=1.5)

