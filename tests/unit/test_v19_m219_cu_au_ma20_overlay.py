"""v19 TDD tests: M2.19 CU/AU 20D MA same-axis overlay, numeric MA20 readouts, and per-curve attribution."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_monitor.catalog import INDICATORS_BY_ID, build_template_params
from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.signals import SNAPSHOT_SCHEMA_VERSION
from stock_monitor.i18n import localize_snapshot
from stock_monitor.modules._learning_indicators import build_m219_macro_commodity_clock

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


def _mk_fut(dates: pd.DatetimeIndex, prices: np.ndarray, sym: str) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "trade_date": dates.strftime("%Y-%m-%d"),
            "symbol": sym,
            "spot_price": prices,
            "front_price": prices,
            "front_dte": 25,
            "far_price": prices * 1.005,
            "far_dte": 85,
            "expected_div_pts": 0.0,
            "far_expected_div_pts": 0.0,
            "front_contract": f"{sym}2612",
            "far_contract": f"{sym}2703",
            "volume": 50000.0,
            "total_oi": 100000.0,
            "top20_long": 40000.0,
            "top20_short": 42000.0,
            "near_higher_than_far": 0,
        }
    )


def test_m219_plots_cu_au_ma20_same_axis_and_displays_ma20_in_en_and_zh(tmp_path: Path):
    """M2.19 exports cu_au_ma20 on the same 'x' axis as cu_au, reports exact MA20, and cleanly splits mixed leg signals."""
    cfg = load_app_config(CONFIG_DIR)
    store = SQLiteStore(tmp_path / "m219_ma20.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)

    dts = pd.bdate_range("2025-01-02", periods=90)
    # Copper flat at 80000, Gold steady at 700 then drops to 680 on last day -> CU/AU jumps above its 20D MA
    cu_px = np.full(90, 80000.0)
    au_px = np.concatenate([np.full(85, 700.0), np.array([700.0, 698.0, 695.0, 690.0, 680.0])])
    # NHCI falls -5% over last 20D -> mixed regime (CU/AU > MA20 bullish, NHCI < -2% warning -> card neutral)
    nhci_px = np.concatenate([np.full(70, 4000.0), np.linspace(4000.0, 3800.0, 20)])

    store.upsert_futures_daily(_mk_fut(dts, cu_px, "CU"))
    store.upsert_futures_daily(_mk_fut(dts, au_px, "AU"))
    store.upsert_futures_daily(_mk_fut(dts, nhci_px, "NHCI"))

    provider = MarketDataProvider(store=store, universe=uni)
    r = build_m219_macro_commodity_clock(provider, cfg, win_pct=750, min_p=60)

    expected_ratio = 80000.0 / 680.0
    expected_ma20 = float(pd.Series(cu_px / au_px).rolling(20, min_periods=10).mean().iloc[-1])

    assert r.signal == SignalState.NEUTRAL_HOLD
    assert r.extra["cu_au_ratio"] == pytest.approx(expected_ratio, abs=0.02)
    assert r.extra["cu_au_ma20"] == pytest.approx(expected_ma20, abs=0.02)
    assert f"MA20 {expected_ma20:.2f}x" in r.interpretation

    # Sub-series includes cu_au_ma20 right after cu_au with identical unit 'x' (same left Y-axis)
    sl = r.extra["series_list"]
    keys = [s["key"] for s in sl]
    assert keys[:2] == ["cu_au", "cu_au_ma20"]
    assert sl[0]["unit"] == "x" and sl[1]["unit"] == "x"
    assert sl[1]["label_zh"] == "铜金比 20D均线"
    assert sl[1]["label_en"] == "CU/AU 20D MA"
    assert sl[1]["raw_value"] == pytest.approx(expected_ma20, abs=0.02)

    # Independent per-curve signals: CU/AU above MA20 -> bullish; MA20 -> neutral anchor; NHCI < -2% -> warning
    cs = {c["key"]: c for c in r.extra["curve_summaries"]}
    assert cs["cu_au"]["signal"] == SignalState.BULLISH_ENTRY.value
    assert cs["cu_au_ma20"]["signal"] == SignalState.NEUTRAL_HOLD.value
    assert cs["nhci_ret20"]["signal"] == SignalState.WARNING.value

    # Localized ZH & EN readings and context notes surface MA20 explicitly
    snap = {
        "recommended_regime": "balanced_barbell",
        "modules": {"smart_money": {"title": "S", "score": 50.0, "state": "neutral_hold", "summary": "", "readings": [r.to_dict()], "checklist": []}},
    }
    zh_r = localize_snapshot(snap, "zh")["modules"]["smart_money"]["readings"][0]
    en_r = localize_snapshot(snap, "en")["modules"]["smart_money"]["readings"][0]
    assert "20D均线" in zh_r["interpretation"] and f"{expected_ma20:.2f}" in zh_r["interpretation"]
    assert "20D均线" in zh_r["extra"]["context_note"]
    assert "MA20" in en_r["extra"]["context_note"]
    zh_cs = {c["key"]: c for c in zh_r["extra"]["curve_summaries"]}
    assert zh_cs["cu_au"]["unit"] == "倍" and zh_cs["cu_au_ma20"]["unit"] == "倍"
    assert "均线" in zh_cs["cu_au"]["signal_text"]
    assert "均线" in zh_cs["cu_au_ma20"]["signal_text"]
    en_cs = {c["key"]: c for c in en_r["extra"]["curve_summaries"]}
    assert "20D MA" in en_cs["cu_au"]["signal_text"] and "20D MA" in en_cs["cu_au_ma20"]["signal_text"]

    # Catalog formula documents MA20 and schema version bumped
    params = build_template_params(cfg)
    cat_zh = INDICATORS_BY_ID["M2.19"].render(lang="zh", params=params)
    assert "SMA_20" in cat_zh["formula"] or "MA20" in cat_zh["formula"]
    assert SNAPSHOT_SCHEMA_VERSION >= 23


def test_m219_cu_au_ma20_warmup_guard_on_short_history(tmp_path: Path):
    """Short history (<10 rows) keeps cu_au_ma20 None and all curves in warmup without fabricating values."""
    cfg = load_app_config(CONFIG_DIR)
    store = SQLiteStore(tmp_path / "m219_short.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)

    dts = pd.bdate_range("2025-12-01", periods=6)
    store.upsert_futures_daily(_mk_fut(dts, np.full(6, 80000.0), "CU"))
    store.upsert_futures_daily(_mk_fut(dts, np.full(6, 700.0), "AU"))
    store.upsert_futures_daily(_mk_fut(dts, np.full(6, 4000.0), "NHCI"))

    r = build_m219_macro_commodity_clock(MarketDataProvider(store=store, universe=uni), cfg, win_pct=750, min_p=60)
    assert r.signal == SignalState.WARMUP
    assert r.extra["cu_au_ma20"] is None
    assert all(c["signal"] == SignalState.WARMUP.value for c in r.extra["curve_summaries"])

    # Below-MA20 warning branch + zero/NaN i18n context_note guard
    store_w = SQLiteStore(tmp_path / "m219_below.db")
    store_w.init_schema()
    dts80 = pd.bdate_range("2025-02-03", periods=80)
    store_w.upsert_futures_daily(_mk_fut(dts80, np.linspace(82000.0, 74000.0, 80), "CU"))
    store_w.upsert_futures_daily(_mk_fut(dts80, np.linspace(680.0, 720.0, 80), "AU"))
    store_w.upsert_futures_daily(_mk_fut(dts80, np.linspace(4000.0, 3600.0, 80), "NHCI"))
    rw = build_m219_macro_commodity_clock(MarketDataProvider(store=store_w, universe=UniverseStore(cfg, store_w)), cfg, win_pct=750, min_p=60)
    assert rw.signal == SignalState.WARNING and "<MA20" in rw.interpretation
    assert {c["key"]: c["signal"] for c in rw.extra["curve_summaries"]}["cu_au"] == SignalState.WARNING.value

    from stock_monitor.i18n import _fmt_en_context_note, _fmt_zh_context_note

    for bad_ma20 in (None, 0.0, float("nan"), float("inf")):
        fake_r = {"indicator_id": "M2.19", "extra": {"cu_au_ratio": 115.0, "cu_au_ma20": bad_ma20}}
        assert _fmt_zh_context_note(fake_r) == ""
        assert _fmt_en_context_note(fake_r) == ""
