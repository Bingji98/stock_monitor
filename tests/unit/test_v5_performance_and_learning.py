"""TDD suite for v5 performance optimizations, data hardening, and market-learning cockpit."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.operators.normalization import (
    rolling_percentile_causal,
    winsorize_mad_causal,
)


def _reference_rolling_percentile(series: pd.Series, window: int, min_periods: int) -> pd.Series:
    s = series.astype(float)

    def _pct_rank(vals: np.ndarray) -> float:
        last = vals[-1]
        if np.isnan(last):
            return np.nan
        valid = vals[~np.isnan(vals)]
        n = len(valid)
        if n < min_periods:
            return np.nan
        less = float(np.sum(valid < last))
        equal = float(np.sum(valid == last))
        return 100.0 * (less + 0.5 * (equal - 1.0)) / max(n - 1, 1)

    return s.rolling(window=window, min_periods=min_periods).apply(_pct_rank, raw=True)


def _reference_winsorize_mad(series: pd.Series, window: int, min_periods: int, n_mad: float = 5.0) -> pd.Series:
    s = series.astype(float)
    med = s.rolling(window=window, min_periods=min_periods).median()

    def _mad(vals: np.ndarray) -> float:
        valid = vals[~np.isnan(vals)]
        if len(valid) < min_periods:
            return np.nan
        m = float(np.median(valid))
        return float(np.median(np.abs(valid - m)))

    mad = s.rolling(window=window, min_periods=min_periods).apply(_mad, raw=True)
    fallback_std = s.rolling(window=window, min_periods=min_periods).std(ddof=1)
    sigma_eq = (1.4826 * mad).where(mad > 1e-12, fallback_std)
    clipped = s.clip(lower=med - n_mad * sigma_eq, upper=med + n_mad * sigma_eq)
    valid_bounds = med.notna() & sigma_eq.notna() & (sigma_eq > 1e-12)
    return clipped.where(valid_bounds, s)


def test_rolling_percentile_causal_exact_equivalence_and_speed() -> None:
    rng = np.random.default_rng(42)
    vals = rng.normal(0.0, 1.0, size=900)
    # Inject ties, NaNs, and constant plateaus
    vals[50:65] = 0.25
    vals[120:130] = np.nan
    vals[300] = np.nan
    vals[400:420] = -1.5
    s = pd.Series(vals, index=pd.bdate_range("2022-01-03", periods=900))

    expected = _reference_rolling_percentile(s, window=250, min_periods=30)

    t0 = time.perf_counter()
    actual = rolling_percentile_causal(s, window=250, min_periods=30)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    pd.testing.assert_series_equal(actual, expected, atol=1e-9, rtol=1e-9)
    # C-level implementation must finish 900-bar rolling percentile well under 2ms
    assert elapsed_ms < 2.5, f"rolling_percentile_causal too slow: {elapsed_ms:.2f}ms"


def test_winsorize_mad_causal_exact_equivalence_and_speed() -> None:
    rng = np.random.default_rng(7)
    vals = rng.normal(10.0, 2.0, size=900)
    vals[200] = 999.0
    vals[450] = -500.0
    vals[100:110] = np.nan
    vals[600:630] = 10.0
    s = pd.Series(vals, index=pd.bdate_range("2022-01-03", periods=900))

    expected = _reference_winsorize_mad(s, window=250, min_periods=20, n_mad=5.0)

    t0 = time.perf_counter()
    actual = winsorize_mad_causal(s, window=250, min_periods=20, n_mad=5.0)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    pd.testing.assert_series_equal(actual, expected, atol=1e-9, rtol=1e-9)
    # Vectorized MAD must be faster than Python rolling().apply() (~21ms)
    assert elapsed_ms < 12.0, f"winsorize_mad_causal too slow: {elapsed_ms:.2f}ms"


def test_sqlite_store_reuses_connections_and_creates_trade_date_indexes(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "perf.db")
    store.init_schema()

    # Secondary indexes on trade_date must exist for fast time-range scans
    with sqlite3.connect(str(store.db_path)) as conn:
        indexes = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
        }
    assert any("trade_date" in idx for idx in indexes), f"Missing trade_date secondary indexes: {indexes}"

    # Thread-local connection reuse must return the same live connection object within a thread
    c1 = store._get_connection()  # type: ignore[attr-defined]
    c2 = store._get_connection()  # type: ignore[attr-defined]
    assert c1 is c2


def test_provider_memoizes_asset_bars_and_baskets_within_snapshot(tmp_path: Path) -> None:
    cfg = load_app_config()
    store = SQLiteStore(tmp_path / "memo.db")
    store.init_schema()
    universe = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=universe)
    engine.seed_demo_and_compute("balanced", lookback_days=260)

    provider = MarketDataProvider(store=store, universe=universe)
    orig_synth = provider._synthesize_basket
    synth_calls: list[str] = []

    def _tracked_synth(spec, price_mode="adj_bwd"):  # type: ignore[no-untyped-def]
        synth_calls.append(f"{spec.symbol}:{price_mode}")
        return orig_synth(spec, price_mode=price_mode)

    provider._synthesize_basket = _tracked_synth  # type: ignore[method-assign]

    # Repeatedly requesting the same basket must hit provider cache
    b1 = provider.get_asset_bars("SECTOR:COMPUTING", price_mode="adj_bwd")
    b2 = provider.get_asset_bars("SECTOR:COMPUTING", price_mode="adj_bwd")
    assert not b1.empty
    pd.testing.assert_frame_equal(b1, b2)
    assert synth_calls == ["SECTOR:COMPUTING:adj_bwd"], f"Expected single synthesis, got {synth_calls}"


def test_engine_compute_snapshot_avoids_duplicate_sector_basket_evaluation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = load_app_config()
    store = SQLiteStore(tmp_path / "nodup.db")
    store.init_schema()
    universe = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=universe)
    engine.seed_demo_and_compute("balanced", lookback_days=260)

    import stock_monitor.engine.runner as runner_mod
    import stock_monitor.modules.tech_offense as tech_mod

    calls: list[str] = []
    orig_runner_eval = runner_mod.evaluate_sector_basket
    orig_tech_eval = tech_mod.evaluate_sector_basket

    def _wrap_runner(spec, *a, **kw):  # type: ignore[no-untyped-def]
        calls.append(spec.symbol)
        return orig_runner_eval(spec, *a, **kw)

    def _wrap_tech(spec, *a, **kw):  # type: ignore[no-untyped-def]
        calls.append(spec.symbol)
        return orig_tech_eval(spec, *a, **kw)

    monkeypatch.setattr(runner_mod, "evaluate_sector_basket", _wrap_runner)
    monkeypatch.setattr(tech_mod, "evaluate_sector_basket", _wrap_tech)

    engine.compute_snapshot(scenario="demo:balanced")
    # Every sector basket should be evaluated at most once per snapshot
    assert len(calls) == len(set(calls)), f"Duplicate sector basket evaluations detected: {calls}"


def test_web_cockpit_api_supports_gzip_and_etag_304(tmp_path: Path) -> None:
    from starlette.testclient import TestClient
    from stock_monitor.web.app import create_app

    app = create_app(db_path=tmp_path / "web_perf.db", default_mode="balanced")
    client = TestClient(app)

    r1 = client.get("/api/v1/cockpit?scenario=balanced&lang=zh", headers={"Accept-Encoding": "gzip"})
    assert r1.status_code == 200
    assert r1.headers.get("content-encoding") == "gzip"
    etag = r1.headers.get("etag")
    assert etag, "Expected ETag header on /api/v1/cockpit response"

    r2 = client.get(
        "/api/v1/cockpit?scenario=balanced&lang=zh",
        headers={"Accept-Encoding": "gzip", "If-None-Match": etag},
    )
    assert r2.status_code == 304

    # Mutating universe must invalidate response cache and change ETag
    r_add = client.post(
        "/api/v1/universe/stock",
        json={"symbol": "600519.SH", "name": "Kweichow Moutai", "tags": ["consumer"]},
    )
    assert r_add.status_code == 201
    r3 = client.get(
        "/api/v1/cockpit?scenario=balanced&lang=zh",
        headers={"Accept-Encoding": "gzip", "If-None-Match": etag},
    )
    assert r3.status_code == 200
    assert r3.headers.get("etag") != etag


def test_cockpit_service_caches_localized_payload_in_memory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import stock_monitor.engine.service as svc_mod
    from stock_monitor.engine.service import CockpitService

    svc = CockpitService(db_path=tmp_path / "svc_cache.db", default_mode="balanced")
    orig_loc = svc_mod.localize_snapshot
    loc_calls = [0]

    def _tracked_loc(*a, **kw):  # type: ignore[no-untyped-def]
        loc_calls[0] += 1
        return orig_loc(*a, **kw)

    monkeypatch.setattr(svc_mod, "localize_snapshot", _tracked_loc)

    p1 = svc.get_cockpit_payload(scenario="balanced", lang="zh")
    assert loc_calls[0] == 1
    p2 = svc.get_cockpit_payload(scenario="balanced", lang="zh")
    assert loc_calls[0] == 1, f"Expected in-memory localized cache hit, got {loc_calls[0]} localize calls"
    assert p1["active_as_of"] == p2["active_as_of"]


def test_data_sources_use_https_for_tls_capable_endpoints() -> None:
    root = Path(__file__).resolve().parents[2] / "src" / "stock_monitor" / "data" / "sources"
    for fname in ("live_source.py", "live_macro_sector_sync.py", "live_margin_sync.py", "live_breadth_backfill.py"):
        content = (root / fname).read_text(encoding="utf-8")
        assert "http://" not in content, f"Insecure HTTP URL found in {fname}"


def test_live_source_official_valuations_include_extended_broad_benchmarks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from stock_monitor.data.sources.live_source import LiveMarketSource

    src = LiveMarketSource(lookback_bars=60)
    requested_codes: list[str] = []

    def _fake_perf(_client, index_code: str, _start: str, _end: str) -> pd.DataFrame:  # type: ignore[no-untyped-def]
        requested_codes.append(index_code)
        dates = pd.bdate_range("2026-01-05", periods=5).strftime("%Y-%m-%d").tolist()
        return pd.DataFrame(
            {
                "trade_date": dates,
                "close": [100.0 + i for i in range(5)],
                "pe_ttm": [12.5 + 0.1 * i for i in range(5)],
                "amount": [1e10] * 5,
            }
        )

    monkeypatch.setattr(src, "_fetch_csindex_perf", _fake_perf)
    out = src._fetch_official_valuations(None, "2026-12-09", lmt=60)  # type: ignore[arg-type]
    for code, sym in (
        ("000016", "000016.SH"),
        ("000905", "000905.SH"),
        ("000852", "000852.SH"),
        ("000688", "000688.SH"),
    ):
        assert code in requested_codes, f"Expected CSIndex PE fetch for {code}"
        assert sym in out, f"Expected valuation frame for {sym}"


def test_learning_tier_metadata_and_new_indicators_registered() -> None:
    from stock_monitor.catalog import INDICATORS_BY_ID
    from stock_monitor.domain.indicator_meta import (
        ALL_INDICATOR_METAS,
        CORE_INDICATOR_IDS,
        INDICATOR_META_BY_ID,
    )

    for meta in ALL_INDICATOR_METAS:
        assert hasattr(meta, "learning_tier"), f"Missing learning_tier on {meta.indicator_id}"
        assert meta.learning_tier in {"L1", "L2"}

    for new_id in ("M1.13", "M2.19"):
        assert new_id in INDICATOR_META_BY_ID
        assert new_id in CORE_INDICATOR_IDS
        assert new_id in INDICATORS_BY_ID
        assert INDICATOR_META_BY_ID[new_id].learning_tier == "L1"

    for secondary_id in ("M1.02", "M1.04", "M1.09", "M3.22", "M4.30"):
        assert INDICATOR_META_BY_ID[secondary_id].learning_tier == "L2"


def test_universe_contains_extended_style_and_hk_dividend_benchmarks() -> None:
    cfg = load_app_config()
    syms = {a.symbol for a in cfg.assets}
    for required in ("000016.SH", "000905.SH", "399006.SZ", "513630.SH"):
        assert required in syms, f"Expected {required} registered in config/universe.yaml"


def test_m113_and_m219_computed_in_snapshot_with_learning_tier(tmp_path: Path) -> None:
    from stock_monitor.i18n import localize_snapshot

    cfg = load_app_config()
    store = SQLiteStore(tmp_path / "learning.db")
    store.init_schema()
    universe = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=universe)
    snap = engine.seed_demo_and_compute("balanced", lookback_days=260)
    snap_dict = snap.to_dict()

    m1_map = {r["indicator_id"]: r for r in snap_dict["modules"]["broad_market"]["readings"]}
    m2_map = {r["indicator_id"]: r for r in snap_dict["modules"]["smart_money"]["readings"]}
    assert "M1.13" in m1_map
    assert "M2.19" in m2_map
    assert m1_map["M1.13"]["learning_tier"] == "L1"
    assert m2_map["M2.19"]["learning_tier"] == "L1"
    assert m1_map["M1.02"]["learning_tier"] == "L2"
    assert m1_map["M1.13"]["extra"].get("series_list")
    assert m2_map["M2.19"]["extra"].get("series_list")

    loc_zh = localize_snapshot(snap_dict, lang="zh", cfg=cfg)
    zh_m1 = {r["indicator_id"]: r for r in loc_zh["modules"]["broad_market"]["readings"]}
    zh_m2 = {r["indicator_id"]: r for r in loc_zh["modules"]["smart_money"]["readings"]}
    assert "光谱" in zh_m1["M1.13"]["name"] or "风格" in zh_m1["M1.13"]["name"]
    assert "铜金比" in zh_m2["M2.19"]["name"] or "宏观" in zh_m2["M2.19"]["name"]


def test_frontend_exposes_l1_l2_learning_tier_toggle_without_innerhtml() -> None:
    js_root = Path(__file__).resolve().parents[2] / "src" / "stock_monitor" / "web" / "static" / "js"
    main_js = (js_root / "main.js").read_text(encoding="utf-8")
    assert "learning_tier" in main_js
    assert "activeLearningTier" in main_js
    assert "innerHTML" not in main_js


def test_live_macro_sync_fetches_m1_m2_currency_supply_with_causal_release_lag(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from stock_monitor.data.sources.live_source import LiveMarketSource

    store = SQLiteStore(tmp_path / "m1m2.db")
    store.init_schema()
    src = LiveMarketSource(lookback_bars=60)

    class _Resp:
        def __init__(self, payload: dict) -> None:  # type: ignore[type-arg]
            self._p = payload
            self.status_code = 200
            self.text = ""

        def json(self) -> dict:  # type: ignore[type-arg]
            return self._p

    def _fake_get(_client, url: str, retries: int = 3):  # type: ignore[no-untyped-def]
        if "RPT_ECONOMY_CURRENCY_SUPPLY" in url:
            return _Resp(
                {
                    "result": {
                        "data": [
                            {"REPORT_DATE": "2026-09-01 00:00:00", "CURRENCY_SAME": 3.5, "BASIC_CURRENCY_SAME": 7.5},
                            {"REPORT_DATE": "2026-10-01 00:00:00", "CURRENCY_SAME": 4.2, "BASIC_CURRENCY_SAME": 7.2},
                        ]
                    }
                }
            )
        return _Resp({"result": {"data": []}})

    monkeypatch.setattr(src, "_get_with_retry", _fake_get)
    rows = src._fetch_cn_m1_m2_macro(None)  # type: ignore[arg-type]
    assert not rows.empty
    spread = rows[rows["series_id"] == "CN_M1_M2_SPREAD"].sort_values("trade_date")
    assert len(spread) == 2
    assert float(spread.iloc[-1]["value"]) == pytest.approx(-3.0, abs=1e-6)
    # Must apply causal publication lag (month-end + release delay, never 1st of report month)
    assert str(spread.iloc[-1]["trade_date"]) >= "2026-11-10"


def test_etf_shares_history_backfill_when_db_rows_sparse(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from stock_monitor.data.sources.live_source import LiveMarketSource

    store = SQLiteStore(tmp_path / "etf_bf.db")
    store.init_schema()
    src = LiveMarketSource(lookback_bars=60)

    class _Resp:
        def __init__(self, payload: dict | None = None, text: str = "") -> None:  # type: ignore[type-arg]
            self._p = payload or {}
            self.text = text
            self.status_code = 200

        def json(self) -> dict:  # type: ignore[type-arg]
            return self._p

    def _fake_get(_client, url: str, retries: int = 2):  # type: ignore[no-untyped-def]
        if "qt.gtimg.cn" in url:
            return _Resp(text='v_sh510300="1~CSI300ETF~510300~4.00~' + "~".join(["0"] * 68) + '~90000000000~0";')
        if "newfqkline" in url and "sh510300" in url:
            return _Resp(
                payload={
                    "data": {
                        "sh510300": {
                            "day": [
                                ["2026-12-07", "3.94", "3.95", "3.96", "3.93", "100000"],
                                ["2026-12-08", "3.96", "3.98", "3.99", "3.95", "100000"],
                            ]
                        }
                    }
                }
            )
        if "COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L" in url:
            if "STAT_DATE=2026-12-07" in url:
                return _Resp(payload={"result": [{"STAT_DATE": "2026-12-07", "SEC_CODE": "510300", "TOT_VOL": "8800000.0"}]})
            if "STAT_DATE=2026-12-08" in url:
                return _Resp(payload={"result": [{"STAT_DATE": "2026-12-08", "SEC_CODE": "510300", "TOT_VOL": "8900000.0"}]})
        return _Resp()

    monkeypatch.setattr(src, "_get_with_retry", _fake_get)
    src._ingest_live_etf_shares(None, store, "2026-12-09")  # type: ignore[arg-type]
    df = store.read_etf_shares(["510300.SH"])
    assert len(df) >= 3, f"Expected backfilled ETF share history (>=3 rows), got {len(df)}"




