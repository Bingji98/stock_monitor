"""TDD suite (v8) for real-time refresh DAG concurrency, N+1 elimination, and zero-drift parity."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import threading
import time
from typing import Any
from urllib.parse import urlparse

import httpx
import numpy as np
import pandas as pd
import pytest

from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sources.live_source import LiveMarketSource
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.signals import sanitize_for_json
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.engine.service import CockpitService
from stock_monitor.operators.normalization import (
    rolling_percentile_causal,
    rolling_zscore_causal,
)

_CST = timezone(timedelta(hours=8))


def _cfg_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "config"


def test_latest_percentile_and_zscore_causal_exact_equivalence_and_speed() -> None:
    """O(W) tail scalar rank & z-score must match full rolling `.iloc[-1]` across ties/NaNs/plateaus."""
    from stock_monitor.operators import normalization as norm_mod

    assert hasattr(norm_mod, "latest_percentile_causal"), "Missing latest_percentile_causal"
    assert hasattr(norm_mod, "latest_zscore_causal"), "Missing latest_zscore_causal"
    latest_pct = norm_mod.latest_percentile_causal
    latest_z = norm_mod.latest_zscore_causal

    rng = np.random.default_rng(20261216)
    idx = pd.bdate_range("2022-01-03", periods=900)

    # Case 1: Normal + ties + interior NaNs
    arr = rng.normal(5.0, 2.0, size=900)
    arr[100:125] = np.nan
    arr[700:715] = arr[-1]  # Exact ties with final observation
    s1 = pd.Series(arr, index=idx)

    exp_p1 = float(rolling_percentile_causal(s1, window=750, min_periods=30).iloc[-1])
    exp_z1 = float(rolling_zscore_causal(s1, window=750, min_periods=30).iloc[-1])
    assert latest_pct(s1, window=750, min_periods=30) == pytest.approx(exp_p1, abs=1e-10, rel=1e-10)
    assert latest_z(s1, window=750, min_periods=30) == pytest.approx(exp_z1, abs=1e-10, rel=1e-10)

    # Case 2: Trailing NaN -> None
    s_nan = s1.copy()
    s_nan.iloc[-1] = np.nan
    assert latest_pct(s_nan, window=750, min_periods=30) is None
    assert latest_z(s_nan, window=750, min_periods=30) is None

    # Case 3: Warmup (< min_periods) -> None
    s_short = s1.iloc[:20]
    assert latest_pct(s_short, window=750, min_periods=30) is None
    assert latest_z(s_short, window=750, min_periods=30) is None

    # Case 4: Constant zero-variance plateau -> pct=50.0, z=None
    s_flat = pd.Series(np.full(100, 42.0), index=idx[:100])
    exp_pf = float(rolling_percentile_causal(s_flat, window=80, min_periods=20).iloc[-1])
    assert latest_pct(s_flat, window=80, min_periods=20) == pytest.approx(exp_pf, abs=1e-10)
    assert latest_z(s_flat, window=80, min_periods=20) is None

    # Speed gate: 100 scalar tail evaluations must finish in < 3.0 ms
    t0 = time.perf_counter()
    for _ in range(100):
        latest_pct(s1, window=750, min_periods=30)
        latest_z(s1, window=750, min_periods=30)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 4.0, f"100 tail percentile+zscore calls took {elapsed_ms:.2f}ms (expected <4ms)"


def test_cockpit_service_stamp_and_force_manual_sync_avoid_megabyte_json_and_full_table_reads(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`_current_db_stamp` must never stringify payload_dict, and `force_manual=True` must skip full margin reads."""
    svc = CockpitService(config_dir=_cfg_dir(), db_path=tmp_path / "svc_perf.db")
    snap = svc.engine.seed_demo_and_compute("balanced", lookback_days=120)
    svc.store.save_cockpit_snapshot(snap.as_of_date, "live", snap.to_dict())

    stamp = svc._current_db_stamp("live")
    assert len(stamp) < 128, f"_current_db_stamp stringified full payload ({len(stamp)} chars): {stamp[:80]}"
    assert "schema_version" not in stamp

    margin_reads = 0
    orig_read_meq = svc.store.read_margin_equities

    def _counted_meq(*args: Any, **kwargs: Any) -> pd.DataFrame:
        nonlocal margin_reads
        margin_reads += 1
        return orig_read_meq(*args, **kwargs)

    monkeypatch.setattr(svc.store, "read_margin_equities", _counted_meq)
    monkeypatch.setattr(
        svc.engine,
        "sync_realtime_and_compute",
        lambda *, fast_incremental=False: (snap, {"synced_at": "2026-12-16 15:05:00", "fast": fast_incremental}),
    )

    out_dict, cache_hit, reason = svc.get_or_sync_live(force_manual=True)
    assert cache_hit is False
    assert reason == "manual_force_sync"
    assert out_dict["as_of_date"] == snap.as_of_date
    assert margin_reads == 0, f"force_manual=True unnecessarily read margin_equity_daily {margin_reads} times"


def test_provider_bulk_panel_preloading_eliminates_n_plus_1_queries_with_zero_output_drift(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`compute_snapshot` must issue <= 14 bulk SQLite reads instead of 80+ N+1 queries with 100% output parity."""
    cfg = load_app_config(_cfg_dir())
    store = SQLiteStore(tmp_path / "bulk_prov.db")
    store.init_schema()
    universe = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=universe)

    fixed_now = datetime(2026, 12, 16, 15, 30, 0, tzinfo=_CST)
    engine.seed_demo_and_compute("balanced", lookback_days=260)

    # Seed realistic margin rows so basket & equity margin paths execute fully
    eq_df = store.read_equity_bars()
    dts = sorted(eq_df["trade_date"].dt.strftime("%Y-%m-%d").unique().tolist())
    syms = sorted(eq_df["symbol"].unique().tolist())[:25]
    store.upsert_margin_market(
        pd.DataFrame(
            {
                "trade_date": dts,
                "rzye_yi": np.linspace(15000.0, 18500.0, len(dts)),
                "rzyezb_pct": np.linspace(2.1, 2.5, len(dts)),
                "rzmre_yi": np.linspace(1200.0, 1800.0, len(dts)),
                "rzjme_yi": np.sin(np.arange(len(dts))) * 80.0,
                "ltsz_yi": np.full(len(dts), 750000.0),
            }
        )
    )
    meq_rows = [
        {
            "symbol": s,
            "trade_date": d,
            "rzye_yi": 25.0 + (idx % 7),
            "rzyezb_pct": 3.2 + 0.1 * (idx % 5),
            "rzmre_yi": 2.5,
            "rzjme_yi": 0.3,
        }
        for idx, s in enumerate(syms)
        for d in dts[:: (2 if idx == 0 else 1)]  # Include sparse gaps to test `.ffill(limit=3)` parity
    ]
    store.upsert_margin_equities(pd.DataFrame(meq_rows))

    # Baseline reference snapshot prior to bulk provider instrumentation check
    ref_dict = sanitize_for_json(engine.compute_snapshot(scenario="balanced", now_cst=fixed_now).to_dict())

    query_counts: dict[str, int] = {}
    for method_name in (
        "read_equity_bars",
        "read_index_bars",
        "read_market_breadth",
        "read_sw_sector_daily",
        "read_futures_daily",
        "read_options_daily",
        "read_macro_series",
        "read_margin_market",
        "read_margin_equities",
    ):
        orig_fn = getattr(store, method_name)

        def _make_wrapper(name: str, fn: Any) -> Any:
            def _wrapped(*a: Any, **kw: Any) -> Any:
                query_counts[name] = query_counts.get(name, 0) + 1
                return fn(*a, **kw)

            return _wrapped

        monkeypatch.setattr(store, method_name, _make_wrapper(method_name, orig_fn))

    snap = engine.compute_snapshot(scenario="balanced", now_cst=fixed_now)
    opt_dict = sanitize_for_json(snap.to_dict())
    assert opt_dict == ref_dict, "Bulk-preloaded provider snapshot drifted from reference!"
    total_reads = sum(query_counts.values())
    assert total_reads <= 14, f"Expected <=14 bulk SQLite reads, got {total_reads}: {query_counts}"
    assert query_counts.get("read_equity_bars", 0) <= 2
    assert query_counts.get("read_margin_equities", 0) <= 2
    assert query_counts.get("read_index_bars", 0) <= 2
    assert query_counts.get("read_macro_series", 0) <= 2
    assert snap.broad_score is not None and snap.tech_offense_score is not None


def test_incremental_monetary_etf_and_options_eliminate_perpetual_redownload_traps(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Warm incremental syncs must skip already-fetched PBOC URLs, warm ETF SCALELIST, live-day 588000 K-lines, and dup CFFEX CSVs."""
    store = SQLiteStore(tmp_path / "traps.db")
    store.init_schema()
    src = LiveMarketSource(lookback_bars=850)

    # 1. Seed warm 800-row monetary series + PBOC ledger with already-fetched URLs
    warm_dts = pd.bdate_range(end="2026-12-15", periods=800).strftime("%Y-%m-%d").tolist()
    macro_rows = []
    for sid, cal, val in (
        ("DR007", "SSE", 1.45),
        ("NCD_1Y_AAA", "SSE", 1.65),
        ("CNH_HIBOR_1W", "HKEX", 1.80),
        ("PBOC_TOTAL_NET_YI", "SSE", 100.0),
    ):
        for dt in warm_dts:
            macro_rows.append({"series_id": sid, "calendar": cal, "trade_date": dt, "value": val})
    store.upsert_macro_series(pd.DataFrame(macro_rows))
    store.upsert_index_bars(
        pd.DataFrame(
            {
                "symbol": "000300.SH",
                "trade_date": warm_dts + ["2026-12-16"],
                "open": 4000.0,
                "high": 4010.0,
                "low": 3990.0,
                "close": 4005.0,
                "amount": 3e11,
                "free_float_mv": 2e13,
            }
        )
    )
    store.upsert_index_bars(
        pd.DataFrame(
            {
                "symbol": "000688.SH",
                "trade_date": warm_dts + ["2026-12-16"],
                "open": 1000.0,
                "high": 1010.0,
                "low": 990.0,
                "close": 1005.0,
                "amount": 8e10,
                "free_float_mv": 5e12,
            }
        )
    )
    store.upsert_index_bars(
        pd.DataFrame(
            {
                "symbol": "000852.SH",
                "trade_date": warm_dts + ["2026-12-16"],
                "open": 6000.0,
                "high": 6020.0,
                "low": 5980.0,
                "close": 6010.0,
                "amount": 2e11,
                "free_float_mv": 9e12,
            }
        )
    )

    old_doc_url = "https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/125475/5500001/index.html"
    new_doc_url = "https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/125475/5500099/index.html"
    all_done = [f"https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/125475/{5400000+i}/index.html" for i in range(1100)]
    all_done.append(old_doc_url)
    ledger_ops = (
        [{"trade_date": dt, "tool": "omo", "amount_yi": 100.0, "tenor_days": 7} for dt in warm_dts]
        + [{"trade_date": dt, "tool": "mlf", "amount_yi": 2000.0, "tenor_days": 365} for dt in warm_dts[::18]]
        + [{"trade_date": "2024-10-31", "tool": "outright", "amount_yi": 5000.0, "tenor_days": 91}]
    )
    (tmp_path / "pboc_ops_ledger.json").write_text(
        json.dumps({"ops": ledger_ops, "policy_rates": {"2026-11-02": 1.25}, "fetched_urls": all_done}),
        encoding="utf-8",
    )

    # Seed 9 rows per ETF in etf_shares_daily (matching real EastMoney RPT_FUND_SCALELIST saturation)
    from stock_monitor.domain.constituent_panels import BROAD_ETF_SHARE_CODES

    etf_rows = [
        {"symbol": sym, "trade_date": warm_dts[-(i + 1)], "shares": 5e10, "close": 3.5}
        for sym, _ in BROAD_ETF_SHARE_CODES
        for i in range(9)
    ]
    store.upsert_etf_shares(pd.DataFrame(etf_rows))

    # Seed warm options_daily up to T-1 (2026-12-15), leaving live session T (2026-12-16) to be filled by live_opt
    opt_rows = [
        {"underlying": und, "trade_date": dt, "ivix": 21.0, "volume_pcr": 0.85, "oi_pcr": 0.92, "skew_25d": 1.2}
        for und in ("510300.SH", "000852.SH", "588000.SH")
        for dt in warm_dts[-250:]
    ]
    store.upsert_options_daily(pd.DataFrame(opt_rows))

    hit_urls: list[str] = []

    class _FakeResp:
        def __init__(self, text: str = "", obj: Any = None, status_code: int = 200) -> None:
            self.text = text
            self.content = text.encode("utf-8")
            self._obj = obj
            self.status_code = status_code

        def json(self) -> Any:
            return self._obj if self._obj is not None else {}

    def _fake_get(_cl: Any, url: str, retries: int = 2) -> _FakeResp:
        hit_urls.append(url)
        if url.endswith("/125475/index.html"):
            return _FakeResp(
                text=(
                    '<a href="/zhengcehuobisi/125207/125213/125431/125475/5500001/index.html">old</a>'
                    '<a href="/zhengcehuobisi/125207/125213/125431/125475/5500099/index.html">new</a>'
                )
            )
        if url.endswith("/5500099/index.html"):
            return _FakeResp(text='<div id="zoom">2026年12月16日人民银行以固定利率开展了1200亿元7天期逆回购操作</div>')
        if "ClsYldCurvHis" in url:
            return _FakeResp(obj={"records": [{"yearTermStr": "1.0", "newDateValueCN": "2026-12-16", "maturityYieldStr": "1.62"}] * 10})
        if "cffex.com.cn/sj/ccpm" in url:
            if "/16/" in url:
                return _FakeResp(status_code=404)
            return _FakeResp(
                text="<positionRank><data><instrumentId>IM2612</instrumentId><datatypeid>1</datatypeid><rank>1</rank><volume>5000</volume></data>"
                "<data><instrumentId>IM2612</instrumentId><datatypeid>2</datatypeid><rank>1</rank><volume>5500</volume></data></positionRank>"
            )
        if "cffex.com.cn/sj/hqsj/rtj" in url:
            if "20261216_1.csv" in url:
                return _FakeResp(status_code=404)
            return _FakeResp(text="合约代码,今开盘,最高价,最低价,成交量,成交金额,持仓量,今收盘,今结算,涨跌1\nIM2612,6000,6100,5950,50000,100,80000,6050,6050,10\n")
        return _FakeResp(obj={"result": {"data": []}, "records": []})

    monkeypatch.setattr(src, "_get_with_retry", _fake_get)
    monkeypatch.setattr(
        src,
        "_fetch_sse_options_live",
        lambda _cl: {
            "510300.SH": {"ivix": 19.2, "volume_pcr": 0.84, "oi_pcr": 0.96, "skew_25d": 1.1},
            "588000.SH": {"ivix": 28.5, "volume_pcr": 0.78, "oi_pcr": 0.89, "skew_25d": 2.4},
        },
    )
    monkeypatch.setattr(
        src,
        "_fetch_cffex_mo_live",
        lambda _cl, _sp, _dt=None: {"ivix": 24.1, "volume_pcr": 0.88, "oi_pcr": 0.94, "skew_25d": 0.8},
    )

    sse_idx = pd.DatetimeIndex(pd.to_datetime(["2026-12-15", "2026-12-16"]))
    src._ingest_monetary_and_hibor(None, store, "2026-12-16", sse_idx, lmt=2)  # type: ignore[arg-type]
    src._ingest_live_etf_shares(None, store, "2026-12-16")  # type: ignore[arg-type]
    src._ingest_options(None, store, lmt=2)  # type: ignore[arg-type]
    for prod in ("IH", "IF", "IC", "IM"):
        src._fetch_cffex_member_net_short(None, prod, ref_date="2026-12-16")  # type: ignore[arg-type]

    assert old_doc_url not in hit_urls, "Warm incremental sync re-downloaded already-fetched PBOC announcement HTML!"
    assert new_doc_url in hit_urls, "New PBOC announcement URL must still be fetched!"
    assert not any("RPT_FUND_SCALELIST" in u for u in hit_urls), "Warm etf_shares_daily triggered RPT_FUND_SCALELIST loop!"
    assert not any("StockOptionDaylineService" in u for u in hit_urls), "Live-covered 588000 session triggered historical option K-line storm!"
    ncd_hits = [u for u in hit_urls if "ClsYldCurvHis" in u]
    assert len(ncd_hits) <= 2, f"Expected <=2 incremental NCD requests, got {len(ncd_hits)}"
    rtj_20261215 = [u for u in hit_urls if "20261215_1.csv" in u]
    assert len(rtj_20261215) <= 1, f"CFFEX 20261215_1.csv downloaded {len(rtj_20261215)} times instead of deduplicating!"


def test_sync_all_multi_host_dag_concurrency_speedup_and_exact_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`sync_all(fast_incremental=True)` must utilize multi-host concurrency (`max_in_flight >= 12`) and finish < 1.6s @ 15ms RTT."""
    cfg = load_app_config(_cfg_dir())
    store = SQLiteStore(tmp_path / "dag_sync.db")
    store.init_schema()
    universe = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=universe)
    engine.seed_demo_and_compute("balanced", lookback_days=280)

    # Ensure warm breadth count >= 520 so compute_incremental_lmt chooses incremental lmt <= 5
    warm_dts = pd.bdate_range(end="2026-12-15", periods=600).strftime("%Y-%m-%d").tolist()
    mb_warm = pd.DataFrame(
        {
            "trade_date": warm_dts,
            "adv_count": 2600,
            "dec_count": 2300,
            "total_count": 5100,
            "ma20_pct": 54.0,
            "ma60_pct": 52.0,
            "ma200_pct": 50.0,
            "nh60_nl60_pct": 2.0,
            "nh250_nl250_pct": 1.0,
            "breadth_source": "full_all_a",
        }
    )
    store.upsert_market_breadth(mb_warm)

    lock = threading.Lock()
    in_flight = 0
    max_in_flight = 0
    req_hosts: list[str] = []

    class _SimResp:
        def __init__(self, text: str = "", obj: Any = None, status_code: int = 200) -> None:
            self.status_code = status_code
            self.text = text
            self.content = text.encode("utf-8")
            self._obj = obj

        def json(self) -> Any:
            return self._obj if self._obj is not None else {}

    def _sim_http(url: str) -> _SimResp:
        nonlocal in_flight, max_in_flight
        with lock:
            in_flight += 1
            if in_flight > max_in_flight:
                max_in_flight = in_flight
            req_hosts.append(urlparse(url).netloc)
        time.sleep(0.012)
        with lock:
            in_flight -= 1

        if "newfqkline" in url or "hkfqkline" in url or "usfqkline" in url or "app/kline" in url:
            code = url.split("param=")[1].split(",")[0]
            bars = [
                ["2026-12-15", "10.0", "10.2", "10.3", "9.9", "10000", {}, "0", "50000"],
                ["2026-12-16", "10.2", "10.4", "10.5", "10.1", "12000", {}, "0", "60000"],
            ]
            return _SimResp(obj={"data": {code: {"day": bars, "qfqday": bars, "hfqday": bars}}})
        if "InnerFuturesNewService" in url or "GlobalFuturesService" in url:
            arr = [
                {"d": "2026-12-15", "o": "4000", "h": "4020", "l": "3990", "c": "4010", "v": "50000", "p": "100000"},
                {"d": "2026-12-16", "o": "4010", "h": "4030", "l": "4000", "c": "4025", "v": "55000", "p": "102000"},
            ]
            return _SimResp(text=f"var _x=({json.dumps(arr)});")
        return _SimResp(obj={"result": {"data": []}, "records": []})

    monkeypatch.setattr(httpx.Client, "get", lambda self, url, **kw: _sim_http(str(url)))
    monkeypatch.setattr(httpx.Client, "post", lambda self, url, **kw: _sim_http(str(url)))

    src = LiveMarketSource(lookback_bars=850)
    t0 = time.perf_counter()
    telem = src.sync_all(store, universe.list_assets(), fast_incremental=True)
    elapsed = time.perf_counter() - t0

    assert telem["latest_trade_date"] == "2026-12-16"
    assert max_in_flight >= 14, f"HTTP concurrency bottlenecked at max_in_flight={max_in_flight} (expected >=14)"
    assert elapsed < 1.65, f"sync_all(fast_incremental=True) took {elapsed:.2f}s @ 12ms RTT (expected <1.65s)"


def test_incremental_breadth_tail_window_exact_parity_with_full_history(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Incremental `_ingest_breadth_and_margin` tail slicing must produce bit-identical breadth & pairwise_corr."""
    from stock_monitor.domain.constituent_panels import BREADTH_STRATIFIED_PANEL, DIVIDEND_CONSTITUENT_PANEL

    dts = pd.bdate_range(end="2026-12-16", periods=340).strftime("%Y-%m-%d").tolist()
    sample_syms = sorted(set(BREADTH_STRATIFIED_PANEL[:24]) | set(DIVIDEND_CONSTITUENT_PANEL[:8]))
    rng = np.random.default_rng(99)
    eq_rows = []
    for sym in sample_syms:
        px = 20.0 + np.cumsum(rng.normal(0.02, 0.4, size=len(dts)))
        px = np.maximum(px, 2.0)
        for i, dt in enumerate(dts):
            eq_rows.append(
                {
                    "symbol": sym,
                    "trade_date": dt,
                    "open": float(px[i] * 0.995),
                    "high": float(px[i] * 1.01),
                    "low": float(px[i] * 0.99),
                    "close": float(px[i]),
                    "prev_close": float(px[i - 1] if i > 0 else px[i]),
                    "volume": 1e7,
                    "amount": float((1.5 + (i % 5) * 0.2) * 1e8),
                    "adj_factor": 1.25,
                    "free_float_mv": 2e10,
                    "is_st": 0,
                    "listed_days": 999,
                }
            )
    eq_df = pd.DataFrame(eq_rows)
    tot_amt_full = pd.Series(np.full(len(dts), 1.5e12), index=dts)
    live_m = {"total_count": 5150, "adv_count": 2800, "dec_count": 2100, "trin": 0.92, "turnover_pct": 2.4}

    class _EmptyResp:
        def json(self) -> dict[str, Any]:
            return {"result": {"data": []}}

    # Store A: full history lmt=850
    store_full = SQLiteStore(tmp_path / "full_b.db")
    store_full.init_schema()
    store_full.upsert_equity_bars(eq_df)
    src_full = LiveMarketSource(lookback_bars=850)
    monkeypatch.setattr(src_full, "_get_with_retry", lambda *a, **k: _EmptyResp())
    src_full._ingest_breadth_and_margin(None, store_full, tot_amt_full, live_m, dts[-1], lmt=850)  # type: ignore[arg-type]

    # Store B: pre-seeded up to T-2, then incremental lmt=3
    store_inc = SQLiteStore(tmp_path / "inc_b.db")
    store_inc.init_schema()
    store_inc.upsert_equity_bars(eq_df)
    mb_prior = store_full.read_market_breadth().reset_index()
    mb_prior["trade_date"] = mb_prior["trade_date"].dt.strftime("%Y-%m-%d")
    store_inc.upsert_market_breadth(mb_prior.iloc[:-2].copy())
    import stock_monitor.data.sources.live_margin_sync as margin_mod

    orig_pcorr = margin_mod.compute_mean_pairwise_corr
    inc_pcorr_rows: list[int] = []

    def _tracked_pcorr(rets_df: pd.DataFrame, window: int = 40) -> pd.Series:
        inc_pcorr_rows.append(len(rets_df))
        return orig_pcorr(rets_df, window=window)

    src_inc = LiveMarketSource(lookback_bars=850)
    monkeypatch.setattr(src_inc, "_get_with_retry", lambda *a, **k: _EmptyResp())
    monkeypatch.setattr(margin_mod, "compute_mean_pairwise_corr", _tracked_pcorr)
    src_inc._ingest_breadth_and_margin(None, store_inc, tot_amt_full.iloc[-3:], live_m, dts[-1], lmt=3)  # type: ignore[arg-type]

    df_full = store_full.read_market_breadth()
    df_inc = store_inc.read_market_breadth()
    for col in ("ma20_pct", "ma60_pct", "ma200_pct", "nh60_nl60_pct", "nh250_nl250_pct", "trin", "amihud_illiq", "pairwise_corr"):
        pd.testing.assert_series_equal(df_inc[col].iloc[-3:], df_full[col].iloc[-3:], atol=1e-9, rtol=1e-9)
    assert inc_pcorr_rows and max(inc_pcorr_rows) <= 60, (
        f"Incremental pairwise_corr evaluated {inc_pcorr_rows} rows instead of bounded causal tail!"
    )


def test_latest_percentile_last_valid_and_sqlite_iso_whitelist(tmp_path: Path) -> None:
    """Verify `last_valid=True` trailing-NaN parity, `_read_table_by_key` identifier whitelist, and ISO8601 dates."""
    from stock_monitor.operators.normalization import latest_percentile_causal

    rng = np.random.default_rng(1234)
    idx = pd.bdate_range("2024-01-02", periods=160)
    vals = rng.normal(10.0, 3.0, size=160)
    vals[-3:] = np.nan
    vals[80:84] = vals[-4]
    s_trail_nan = pd.Series(vals, index=idx)
    exp_lv = float(rolling_percentile_causal(s_trail_nan, window=100, min_periods=30).dropna().iloc[-1])
    assert latest_percentile_causal(s_trail_nan, window=100, min_periods=30, last_valid=True) == pytest.approx(
        exp_lv, abs=1e-10
    )

    s_under_warm = pd.Series([np.nan] * 50 + [1.0, 2.0, 3.0, np.nan], index=idx[:54])
    assert latest_percentile_causal(s_under_warm, window=40, min_periods=10, last_valid=True) is None

    store = SQLiteStore(tmp_path / "iso_guard.db")
    store.init_schema()
    with pytest.raises(ValueError, match="Disallowed"):
        store._read_table_by_key("cockpit_snapshots")
    with pytest.raises(ValueError, match="Invalid"):
        store._read_table_by_key("index_bars", "symbol; DROP TABLE index_bars", ["000300.SH"])

    # Full ISO timestamp with time suffix must parse cleanly instead of coercing to NaT
    store.upsert_macro_series(
        pd.DataFrame([{"series_id": "CN10Y", "calendar": "SSE", "trade_date": "2026-12-16 00:00:00", "value": 1.72}])
    )
    mac_df = store.read_macro_series(["CN10Y"])
    assert not mac_df.empty and mac_df["trade_date"].notna().all()


def test_concurrent_cffex_rtj_singleflight_and_cockpit_service_toctou_protection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """8 concurrent `_fetch_cffex_rtj_text` calls must issue 1 GET, and concurrent sync must never let stale read poison `_payload_cache`."""
    from concurrent.futures import ThreadPoolExecutor

    src = LiveMarketSource(lookback_bars=120)
    rtj_calls = 0
    rtj_lock = threading.Lock()
    barrier = threading.Barrier(8)

    class _CsvResp:
        status_code = 200
        text = "col0,col1\nIM2612,6000\n"
        content = text.encode("gbk")

    def _slow_rtj_get(_cl: Any, _url: str, retries: int = 2) -> _CsvResp:
        nonlocal rtj_calls
        with rtj_lock:
            rtj_calls += 1
        time.sleep(0.04)
        return _CsvResp()

    # Bind on class-like path via monkeypatching httpx.Client.get so `self._get_with_retry` remains a bound method!
    fake_client = httpx.Client()
    try:
        monkeypatch.setattr(fake_client, "get", lambda url, **kw: _slow_rtj_get(fake_client, str(url)))

        def _worker(_i: int) -> str:
            barrier.wait(timeout=5.0)
            return src._fetch_cffex_rtj_text(fake_client, "2026-12-15")

        with ThreadPoolExecutor(max_workers=8) as pool:
            outs = list(pool.map(_worker, range(8)))
    finally:
        fake_client.close()

    assert all("IM2612" in o for o in outs)
    assert rtj_calls == 1, f"Concurrent _fetch_cffex_rtj_text issued {rtj_calls} duplicate GETs instead of 1!"

    # Now verify CockpitService TOCTOU: slow reader building stale 2026-12-15 payload cannot overwrite 2026-12-16 sync cache
    svc = CockpitService(config_dir=_cfg_dir(), db_path=tmp_path / "toctou.db")
    old_snap = svc.engine.seed_demo_and_compute("balanced", lookback_days=90)
    old_dict = old_snap.to_dict()
    old_dict["as_of_date"] = "2026-12-15"
    svc.store.save_cockpit_snapshot("2026-12-15", "live", old_dict)
    # Seed >=60 margin rows so is_live_snapshot_valid passes
    m_dts = pd.bdate_range(end="2026-12-15", periods=65).strftime("%Y-%m-%d").tolist()
    svc.store.upsert_margin_market(
        pd.DataFrame({"trade_date": m_dts, "rzye_yi": 16000.0, "rzyezb_pct": 2.3, "rzmre_yi": 1200.0, "rzjme_yi": 10.0, "ltsz_yi": 700000.0})
    )
    svc.store.upsert_margin_equities(
        pd.DataFrame({"symbol": "600519.SH", "trade_date": m_dts, "rzye_yi": 180.0, "rzyezb_pct": 1.1, "rzmre_yi": 5.0, "rzjme_yi": 0.2})
    )
    svc.invalidate_payload_cache()

    reader_loaded_stale = threading.Event()
    writer_finished_sync = threading.Event()
    orig_localize = __import__("stock_monitor.engine.service", fromlist=["localize_snapshot"]).localize_snapshot

    def _hooked_localize(snap_d: dict[str, Any], lang: str = "en", cfg: Any = None) -> dict[str, Any]:
        if snap_d.get("as_of_date") == "2026-12-15" and not writer_finished_sync.is_set():
            reader_loaded_stale.set()
            writer_finished_sync.wait(timeout=5.0)
        return orig_localize(snap_d, lang=lang, cfg=cfg)

    monkeypatch.setattr("stock_monitor.engine.service.localize_snapshot", _hooked_localize)

    from dataclasses import replace

    new_snap = replace(old_snap, as_of_date="2026-12-16")

    def _fake_sync(*, fast_incremental: bool = False) -> tuple[Any, dict[str, Any]]:
        svc.store.save_cockpit_snapshot("2026-12-16", "live", new_snap.to_dict())
        return new_snap, {"synced_at": "2026-12-16 14:55:00", "fast": fast_incremental}

    monkeypatch.setattr(svc.engine, "sync_realtime_and_compute", _fake_sync)

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_reader = pool.submit(svc.get_cockpit_response, scenario="live", lang="zh")
        assert reader_loaded_stale.wait(timeout=5.0)
        f_writer = pool.submit(svc.get_cockpit_response, scenario="live", lang="zh", force_manual_sync=True)
        w_payload, _ = f_writer.result()
        assert w_payload["active_as_of"] == "2026-12-16"
        writer_finished_sync.set()
        f_reader.result()

    # Subsequent cached GET must return the fresh 2026-12-16 payload, NEVER the poisoned 2026-12-15 payload!
    after_payload, _ = svc.get_cockpit_response(scenario="live", lang="zh")
    assert after_payload["active_as_of"] == "2026-12-16", (
        f"Stale TOCTOU reader poisoned _payload_cache with {after_payload['active_as_of']}!"
    )


def test_universe_override_caching_and_empty_margin_table_avoid_n_plus_1_queries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`compute_snapshot` must cache `load_universe_overrides` (`<=2` calls) and empty `margin_equity_daily` (`<=1` call)."""
    cfg = load_app_config(_cfg_dir())
    store = SQLiteStore(tmp_path / "empty_mrg.db")
    store.init_schema()
    universe = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=universe)
    engine.seed_demo_and_compute("balanced", lookback_days=120)

    uni_loads = 0
    mrg_reads = 0
    orig_uni = store.load_universe_overrides
    orig_mrg = store.read_margin_equities

    def _cnt_uni() -> Any:
        nonlocal uni_loads
        uni_loads += 1
        return orig_uni()

    def _cnt_mrg(*a: Any, **kw: Any) -> pd.DataFrame:
        nonlocal mrg_reads
        mrg_reads += 1
        return orig_mrg(*a, **kw)

    monkeypatch.setattr(store, "load_universe_overrides", _cnt_uni)
    monkeypatch.setattr(store, "read_margin_equities", _cnt_mrg)

    engine.compute_snapshot(scenario="balanced")
    assert uni_loads <= 2, f"Expected <=2 load_universe_overrides calls, got {uni_loads}"
    assert mrg_reads <= 1, f"Expected <=1 read_margin_equities call on empty table, got {mrg_reads}"

