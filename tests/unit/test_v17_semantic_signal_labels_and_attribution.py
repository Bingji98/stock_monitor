"""v17 TDD tests: per-indicator semantic signal labels & multi-curve attribution accuracy."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_monitor.catalog import render_catalog
from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.indicator_meta import CORE_INDICATOR_IDS
from stock_monitor.domain.signals import SNAPSHOT_SCHEMA_VERSION, ScoreCard
from stock_monitor.i18n import localize_snapshot
from stock_monitor.modules._monetary_indicators import build_m115_pboc_net_liquidity
from stock_monitor.modules.barbell import evaluate_barbell_module
from stock_monitor.modules.broad_market import evaluate_broad_market_module
from stock_monitor.modules.dividend_defense import evaluate_dividend_defense_module

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"
REPO_ROOT = Path(__file__).resolve().parents[2]


def test_signal_labels_registry_covers_all_49_indicators_and_avoids_overheat_mislabeling():
    """Every core indicator has bespoke ZH/EN semantic labels; non-overheat warnings never say '局部过热'."""
    from stock_monitor.domain.signal_labels import (
        INDICATOR_SIGNAL_LABELS,
        resolve_signal_label,
    )

    assert SNAPSHOT_SCHEMA_VERSION >= 21
    assert set(CORE_INDICATOR_IDS).issubset(set(INDICATOR_SIGNAL_LABELS.keys()))

    active_states = ("bullish_entry", "neutral_hold", "warning", "bearish_exit")
    for iid in CORE_INDICATOR_IDS:
        for st in active_states:
            s_zh, t_zh = resolve_signal_label(iid, st, lang="zh")
            s_en, t_en = resolve_signal_label(iid, st, lang="en")
            assert s_zh and t_zh, f"Missing ZH label for {iid}/{st}"
            assert s_en and t_en, f"Missing EN label for {iid}/{st}"
            assert len(s_zh) <= 10, f"Card badge too long for {iid}/{st}: {s_zh}"

    # Non-overheat indicators must NEVER say '局部过热' / 'Overheat' on warning
    non_overheat_warnings = (
        "M1.05",
        "M1.09",
        "M1.13",
        "M1.14",
        "M1.15",
        "M2.09",
        "M2.10",
        "M2.14",
        "M2.15",
        "M2.17",
        "M2.18",
        "M2.19",
        "M2.20",
        "M3.18",
        "M3.23",
        "M4.27",
        "M4.28",
        "M4.29",
        "M4.30",
        "M4.31",
        "M5.33",
        "M5.35",
    )
    for iid in non_overheat_warnings:
        s_zh, t_zh = resolve_signal_label(iid, "warning", lang="zh")
        s_en, t_en = resolve_signal_label(iid, "warning", lang="en")
        assert "过热" not in s_zh and "过热" not in t_zh, f"{iid} warning falsely says overheat: {s_zh}/{t_zh}"
        assert "overheat" not in s_en.lower() and "overheat" not in t_en.lower(), f"{iid} EN warning falsely says overheat"

    # Specific trace overrides must convey accurate domain meaning
    _, illiq_zh = resolve_signal_label("M1.06", "warning", trace_key="illiq", lang="zh")
    assert "流动" in illiq_zh and "过热" not in illiq_zh
    _, tl_zh = resolve_signal_label("M5.33", "warning", trace_key="tl30", lang="zh")
    assert "债" in tl_zh and "过热" not in tl_zh
    _, sc_warn_zh = resolve_signal_label("M4.28", "warning", trace_key="sc", lang="zh")
    assert "破位" in sc_warn_zh and "过热" not in sc_warn_zh
    _, sc_bull_zh = resolve_signal_label("M4.28", "bullish_entry", trace_key="sc", lang="zh")
    assert "入场" not in sc_bull_zh and ("景气" in sc_bull_zh or "分红" in sc_bull_zh)

    # Warmup and unknown fallback are safe and never say '局部过热'
    w_s, w_t = resolve_signal_label("M4.28", "warmup", lang="zh")
    assert w_s == "预热期" and "预热" in w_t
    fb_s, fb_t = resolve_signal_label("M9.99", "warning", lang="zh")
    assert fb_s and "过热" not in fb_t


def _make_futures_df(dates: pd.DatetimeIndex, prices: np.ndarray, symbol: str) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "trade_date": dates.strftime("%Y-%m-%d"),
            "symbol": symbol,
            "spot_price": prices,
            "front_price": prices,
            "front_dte": 25,
            "far_price": prices * 1.005,
            "far_dte": 85,
            "expected_div_pts": 0.0,
            "far_expected_div_pts": 0.0,
            "front_contract": f"{symbol}2612",
            "far_contract": f"{symbol}2703",
            "volume": 50000.0,
            "total_oi": 100000.0,
            "top20_long": 40000.0,
            "top20_short": 42000.0,
            "near_higher_than_far": 0,
        }
    )


def test_m428_commodity_attribution_blames_broken_sc_not_calm_jm(tmp_path: Path):
    """Reproduces the 2026-12-30 bug: SC plunges -10.8% from 85th pct while JM/J stay calm."""
    cfg = load_app_config(CONFIG_DIR)
    store = SQLiteStore(tmp_path / "m428_test.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)

    dts = pd.bdate_range("2025-01-02", periods=120)
    # JM: calm low-range consolidation (-2% over 20D, near MA20 -> NOT broken)
    jm_px = np.linspace(1500.0, 1220.0, 100).tolist() + np.linspace(1220.0, 1196.0, 20).tolist()
    # J: steady gentle uptrend (+3% over 20D, above MA20 -> healthy bullish)
    j_px = np.linspace(1700.0, 1800.0, 100).tolist() + np.linspace(1800.0, 1860.0, 20).tolist()
    # SC: climbs to high 3Y percentile (~85th) then drops -11.5% below MA20 in final 20D -> BROKEN!
    sc_px = np.linspace(450.0, 660.0, 100).tolist() + np.linspace(660.0, 584.0, 20).tolist()

    for sym, px in (("JM", jm_px), ("J", j_px), ("SC", sc_px)):
        store.upsert_futures_daily(_make_futures_df(dts, np.array(px, dtype=float), sym))

    provider = MarketDataProvider(store=store, universe=uni)
    div_card, _ = evaluate_dividend_defense_module(provider, cfg)
    r28 = next(r for r in div_card.readings if r.indicator_id == "M4.28")
    assert r28.signal == SignalState.WARNING
    assert len(r28.extra["broken_commodities"]) == 1
    assert r28.extra["broken_commodities"][0].startswith("SC")
    # Card EN interpretation must NOT falsely say "stable above breakdown thresholds" when 1 commodity broke
    assert "SC" in r28.interpretation and "stable above breakdown" not in r28.interpretation.lower()

    cs_by_key = {c["key"]: c for c in r28.extra["curve_summaries"]}
    # JM was NOT broken -> must NOT inherit card WARNING
    assert cs_by_key["jm"]["signal"] == SignalState.NEUTRAL_HOLD.value
    # J is in healthy uptrend -> bullish_entry
    assert cs_by_key["j"]["signal"] == SignalState.BULLISH_ENTRY.value
    # SC broke < MA20 & -11.5% -> MUST be WARNING, NEVER bullish_entry!
    assert cs_by_key["sc"]["signal"] == SignalState.WARNING.value

    # Localized ZH check
    snap = {
        "recommended_regime": "balanced_barbell",
        "modules": {"dividend_defense": {"title": "D", "score": 50.0, "state": "neutral_hold", "summary": "", "readings": [r28.to_dict()], "checklist": []}},
    }
    zh_r28 = localize_snapshot(snap, "zh")["modules"]["dividend_defense"]["readings"][0]
    zh_cs = {c["key"]: c for c in zh_r28["extra"]["curve_summaries"]}
    assert "破位" in zh_r28["extra"]["signal_short"]
    assert "过热" not in zh_r28["extra"]["signal_text"]
    assert "破位" in zh_cs["sc"]["signal_text"] and "过热" not in zh_cs["sc"]["signal_text"]
    assert "过热" not in zh_cs["jm"]["signal_text"]
    assert "入场" not in zh_cs["j"]["signal_text"] and ("景气" in zh_cs["j"]["signal_text"] or "分红" in zh_cs["j"]["signal_text"])

    # Catalog live badge forwards semantic signal_short/signal_text
    cat_zh = render_catalog(cfg, lang="zh", snapshot_dict=localize_snapshot(snap, "zh"))
    m428_cat = next(x for x in cat_zh["indicators"] if x["indicator_id"] == "M4.28")
    assert "破位" in (m428_cat["live"].get("signal_short") or "")


def test_m115_pboc_omo_attributes_20d_drain_to_roll20_not_calm_daily_total(tmp_path: Path):
    """When 20D cumulative OMO drains <= -2000 Yi while today is +200 Yi, roll20_net warns, not total_net."""
    cfg = load_app_config(CONFIG_DIR)
    store = SQLiteStore(tmp_path / "m115_test.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)

    dts = pd.bdate_range("2025-06-02", periods=40)
    # Seed benchmark index bars so provider.get_sse_dates() resolves the 40 trading days
    idx_df = pd.DataFrame(
        {
            "trade_date": dts.strftime("%Y-%m-%d"),
            "symbol": "000985.CSI",
            "open": 4000.0,
            "high": 4020.0,
            "low": 3980.0,
            "close": 4000.0,
            "amount": 1e12,
            "free_float_mv": 6e13,
        }
    )
    store.upsert_index_bars(idx_df)
    vals = [0.0] * 20 + [-200.0] * 19 + [200.0]  # 20D sum = -3600 Yi; today = +200 Yi
    rows = pd.DataFrame(
        {
            "trade_date": dts.strftime("%Y-%m-%d"),
            "series_id": "PBOC_TOTAL_NET_YI",
            "calendar": "SSE",
            "value": vals,
        }
    )
    store.upsert_macro_series(rows)
    provider = MarketDataProvider(store=store, universe=uni)

    r15 = build_m115_pboc_net_liquidity(provider, cfg, win_pct=750, min_p=20)
    assert r15.signal == SignalState.WARNING
    cs = {c["key"]: c for c in r15.extra["curve_summaries"]}
    assert cs["roll20_net"]["signal"] == SignalState.WARNING.value
    assert cs["total_net"]["signal"] == SignalState.NEUTRAL_HOLD.value

    snap = {
        "recommended_regime": "balanced_barbell",
        "modules": {"broad_market": {"title": "B", "score": 50.0, "state": "neutral_hold", "summary": "", "readings": [r15.to_dict()], "checklist": []}},
    }
    zh_r15 = localize_snapshot(snap, "zh")["modules"]["broad_market"]["readings"][0]
    assert "回笼" in zh_r15["extra"]["signal_short"] and "过热" not in zh_r15["interpretation"]
    zh_cs = {c["key"]: c for c in zh_r15["extra"]["curve_summaries"]}
    assert "回笼" in zh_cs["roll20_net"]["signal_text"]


def test_m108_broken_limit_warning_does_not_blame_calm_margin_buy(tmp_path: Path):
    """When broken_limit_rate >= 45% while margin_buy is calm (8.5%), broken_rate warns and margin_buy stays neutral."""
    cfg = load_app_config(CONFIG_DIR)
    store = SQLiteStore(tmp_path / "m108_test.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)

    dts = pd.bdate_range("2025-06-02", periods=80)
    mb = pd.DataFrame(
        {
            "trade_date": dts.strftime("%Y-%m-%d"),
            "adv_count": 2500,
            "dec_count": 2400,
            "total_count": 5000,
            "ma20_pct": 50.0,
            "ma60_pct": 50.0,
            "ma200_pct": 50.0,
            "nh60_nl60_pct": 0.0,
            "nh250_nl250_pct": 0.0,
            "trin": 1.0,
            "log_trin": 0.0,
            "trin_ma10": 1.0,
            "free_float_turnover_pct": 1.8,
            "amihud_illiq": 0.12,
            "top5_conc_pct": 32.0,
            "top10_conc_pct": 46.0,
            "mid10_50_conc_pct": 36.0,
            "bottom50_conc_pct": 18.0,
            "pairwise_corr": 0.28,
            "margin_buy_ratio_pct": 8.5,  # Calm (< margin_buy_hot 10.5 and > margin_buy_cold 6.0)
            "margin_net_buy_yi": 10.0,
            "broad_etf_net_flow_yi": 5.0,
            "broken_limit_rate_pct": [25.0] * 79 + [48.0],  # Latest >= broken_limit_warn (45.0)
            "prev_limit_up_prem_pct": 1.0,
        }
    )
    store.upsert_market_breadth(mb)
    provider = MarketDataProvider(store=store, universe=uni)
    bm_card = evaluate_broad_market_module(provider, cfg)
    r08 = next(r for r in bm_card.readings if r.indicator_id == "M1.08")
    assert r08.signal == SignalState.WARNING
    cs = {c["key"]: c for c in r08.extra["curve_summaries"]}
    assert cs["broken_rate"]["signal"] == SignalState.WARNING.value
    assert cs["margin_buy"]["signal"] == SignalState.NEUTRAL_HOLD.value


def test_m533_tl30_bond_bull_semantic_label_not_overheat(tmp_path: Path):
    """In M5.33, a rising 30Y TL bond bull votes defensive Dividend tilt — never '局部过热'."""
    cfg = load_app_config(CONFIG_DIR)
    store = SQLiteStore(tmp_path / "m533_tl_test.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)

    dts = pd.bdate_range("2025-01-02", periods=100)
    # Rising 30Y TL (above MA20 and MA60 -> tl_bond_bull = True)
    tl_px = np.linspace(105.0, 120.0, 100)
    store.upsert_futures_daily(_make_futures_df(dts, tl_px, "TL"))
    # Weak IM relative to IH (IM/IH below MA20)
    store.upsert_futures_daily(_make_futures_df(dts, np.linspace(6000.0, 5600.0, 100), "IM"))
    store.upsert_futures_daily(_make_futures_df(dts, np.linspace(2600.0, 2700.0, 100), "IH"))

    provider = MarketDataProvider(store=store, universe=uni)
    sc = ScoreCard("x", "X", 50.0, SignalState.NEUTRAL_HOLD, "", ())
    rel_s = pd.Series(np.linspace(-2.0, -3.0, 100), index=dts)
    mkt_s = pd.Series(np.linspace(-3.0, -3.0, 100), index=dts)
    bb_card, _ = evaluate_barbell_module(
        provider,
        cfg,
        broad_card=sc,
        smart_card=sc,
        tech_card=sc,
        div_card=sc,
        smart_meta={"is_double_kill": False, "im_ih_far_basis_series": rel_s, "mkt_far_basis_series": mkt_s},
        tech_meta={},
        div_meta={},
    )
    r33 = next(r for r in bb_card.readings if r.indicator_id == "M5.33")
    cs = {c["key"]: c for c in r33.extra["curve_summaries"]}
    assert cs["tl30"]["signal"] == SignalState.WARNING.value
    assert cs["im_ih"]["signal"] == SignalState.NEUTRAL_HOLD.value

    snap = {
        "recommended_regime": "balanced_barbell",
        "modules": {"barbell": {"title": "B", "score": 50.0, "state": "neutral_hold", "summary": "", "readings": [r33.to_dict()], "checklist": []}},
    }
    zh_r33 = localize_snapshot(snap, "zh")["modules"]["barbell"]["readings"][0]
    zh_cs = {c["key"]: c for c in zh_r33["extra"]["curve_summaries"]}
    assert "债" in zh_cs["tl30"]["signal_text"] and "过热" not in zh_cs["tl30"]["signal_text"]


def test_frontend_js_uses_per_indicator_signal_short_and_no_global_overheat_fallback():
    """JS card header & guide pills read indicator-specific signal_short, and i18n.js drops overheat default."""
    main_js = (REPO_ROOT / "src/stock_monitor/web/static/js/main.js").read_text(encoding="utf-8")
    guide_js = (REPO_ROOT / "src/stock_monitor/web/static/js/guide.js").read_text(encoding="utf-8")
    i18n_js = (REPO_ROOT / "src/stock_monitor/web/static/js/i18n.js").read_text(encoding="utf-8")

    assert "signal_short" in main_js
    assert "signal_short" in guide_js
    assert "局部过热或背离预警" not in i18n_js
    assert "Overheat / Divergence" not in i18n_js


def test_v17_review_hardening_warmup_nan_multi_trigger_and_trace_overrides(tmp_path: Path):
    """Covers review HIGH-1..4 and MEDIUM-1..4: warmup gating, M4.28 NaN/0 guard, M2.20/M1.06/M1.07/M2.19/M4.26 attribution & trace overrides."""
    from stock_monitor.domain.signal_labels import TRACE_SIGNAL_LABELS, resolve_signal_label
    from stock_monitor.modules._learning_indicators import build_m219_macro_commodity_clock
    from stock_monitor.modules._monetary_indicators import build_m220_cnh_hibor

    cfg = load_app_config(CONFIG_DIR)

    # 1. Trace overrides eliminate cross-metric contradictions (HIGH-4)
    assert "分红" in resolve_signal_label("M4.30", "bullish_entry", trace_key="realized_div_60d", lang="zh")[1]
    assert "11-4月" not in resolve_signal_label("M4.30", "bullish_entry", trace_key="realized_div_60d", lang="zh")[1]
    assert "Beta" in resolve_signal_label("M4.31", "bullish_entry", trace_key="bond_beta", lang="zh")[1]
    assert "黄金坑" not in resolve_signal_label("M4.31", "bullish_entry", trace_key="bond_beta", lang="zh")[1]
    assert "偏度" in resolve_signal_label("M2.15", "warning", trace_key="skew_diff", lang="zh")[1]
    assert "PCR" in resolve_signal_label("M2.15", "warning", trace_key="oipcr_ratio", lang="zh")[1]
    assert "当月" in resolve_signal_label("M2.10", "warning", trace_key="front_basis", lang="zh")[1]
    assert "MA60" in resolve_signal_label("M3.18", "bullish_entry", trace_key="ma60", lang="zh")[1]
    assert "炸板" not in resolve_signal_label("M1.08", "warning", trace_key="margin_buy", lang="zh")[1]
    assert "夏普" in resolve_signal_label("M3.21", "bullish_entry", trace_key="leader_sharpe", lang="zh")[1]
    assert "上证" in resolve_signal_label("M1.01", "neutral_hold", trace_key="sse_pe", lang="zh")[1]
    for (iid, tk), smap in TRACE_SIGNAL_LABELS.items():
        for st, pair in smap.items():
            assert pair.short_zh and pair.text_zh and pair.short_en and pair.text_en, f"Empty trace label {iid}/{tk}/{st}"

    # 2. M4.28 warmup gating (30 rows < min_p=60) + NaN/0.0 bar at -21 must NOT mask -16.7% drop as STABLE (HIGH-1 & HIGH-2)
    store_w = SQLiteStore(tmp_path / "m428_warm.db")
    store_w.init_schema()
    dts30 = pd.bdate_range("2025-06-02", periods=30)
    for sym in ("JM", "J", "SC"):
        store_w.upsert_futures_daily(_make_futures_df(dts30, np.linspace(1000.0, 1100.0, 30), sym))
    div_w, _ = evaluate_dividend_defense_module(MarketDataProvider(store=store_w, universe=UniverseStore(cfg, store_w)), cfg)
    r28_w = next(r for r in div_w.readings if r.indicator_id == "M4.28")
    assert r28_w.signal == SignalState.WARMUP
    assert all(c["signal"] == SignalState.WARMUP.value for c in r28_w.extra["curve_summaries"])

    store_nan = SQLiteStore(tmp_path / "m428_nan.db")
    store_nan.init_schema()
    dts80 = pd.bdate_range("2025-02-03", periods=80)
    sc_drop = np.concatenate([np.full(60, 600.0), np.linspace(600.0, 500.0, 20)])
    sc_drop[-21] = 0.0  # Converted to NaN by compute_roll_adjusted_futures_close
    store_nan.upsert_futures_daily(_make_futures_df(dts80, np.full(80, 1200.0), "JM"))
    store_nan.upsert_futures_daily(_make_futures_df(dts80, np.full(80, 1800.0), "J"))
    store_nan.upsert_futures_daily(_make_futures_df(dts80, sc_drop, "SC"))
    div_nan, _ = evaluate_dividend_defense_module(MarketDataProvider(store=store_nan, universe=UniverseStore(cfg, store_nan)), cfg)
    r28_nan = next(r for r in div_nan.readings if r.indicator_id == "M4.28")
    assert r28_nan.signal == SignalState.WARNING and any(x.startswith("SC") for x in r28_nan.extra["broken_commodities"])
    cs_nan = {c["key"]: c for c in r28_nan.extra["curve_summaries"]}
    assert cs_nan["sc"]["signal"] in {SignalState.WARNING.value, SignalState.BEARISH_EXIT.value}

    # 3. M2.20 O/N spike (>=5.0%) while 1W is calm (3.0%) must blame hibor_on, NOT hibor_1w (HIGH-3)
    store_h = SQLiteStore(tmp_path / "m220_test.db")
    store_h.init_schema()
    idx80 = pd.DataFrame(
        {"trade_date": dts80.strftime("%Y-%m-%d"), "symbol": "000985.CSI", "open": 4000.0, "high": 4020.0, "low": 3980.0, "close": 4000.0, "amount": 1e12, "free_float_mv": 6e13}
    )
    store_h.upsert_index_bars(idx80)
    store_h.upsert_macro_series(pd.DataFrame({"trade_date": dts80.strftime("%Y-%m-%d"), "series_id": "CNH_HIBOR_1W", "calendar": "HKEX", "value": 3.0}))
    store_h.upsert_macro_series(pd.DataFrame({"trade_date": dts80.strftime("%Y-%m-%d"), "series_id": "CNH_HIBOR_ON", "calendar": "HKEX", "value": [2.5] * 79 + [5.5]}))
    r20 = build_m220_cnh_hibor(MarketDataProvider(store=store_h, universe=UniverseStore(cfg, store_h)), cfg, win_pct=750, min_p=60)
    assert r20.signal == SignalState.WARNING
    cs20 = {c["key"]: c for c in r20.extra["curve_summaries"]}
    assert cs20["hibor_on"]["signal"] == SignalState.WARNING.value
    assert cs20["hibor_1w"]["signal"] == SignalState.NEUTRAL_HOLD.value

    # 4. M1.06 illiq shock & M1.07 corr spike must NOT blame calm turnover / top5 (HIGH-3)
    store_b = SQLiteStore(tmp_path / "m106_m107_test.db")
    store_b.init_schema()
    mb = pd.DataFrame(
        {
            "trade_date": dts80.strftime("%Y-%m-%d"),
            "adv_count": 2500,
            "dec_count": 2400,
            "total_count": 5000,
            "ma20_pct": 50.0,
            "ma60_pct": 50.0,
            "ma200_pct": 50.0,
            "nh60_nl60_pct": 0.0,
            "nh250_nl250_pct": 0.0,
            "trin": 1.0,
            "log_trin": 0.0,
            "trin_ma10": 1.0,
            "free_float_turnover_pct": 1.5,  # Calm
            "amihud_illiq": np.linspace(0.05, 0.10, 79).tolist() + [0.95],  # 100th pct spike
            "top5_conc_pct": 30.0,  # Calm
            "top10_conc_pct": 45.0,
            "mid10_50_conc_pct": 35.0,
            "bottom50_conc_pct": 20.0,
            "pairwise_corr": [0.25] * 79 + [0.65],  # >= 0.60 spike
            "margin_buy_ratio_pct": [8.5] * 79 + [float("nan")],  # Latest NaN -> warmup
            "margin_net_buy_yi": 10.0,
            "broad_etf_net_flow_yi": 5.0,
            "broken_limit_rate_pct": 25.0,
            "prev_limit_up_prem_pct": 1.0,
        }
    )
    store_b.upsert_market_breadth(mb)
    bm = evaluate_broad_market_module(MarketDataProvider(store=store_b, universe=UniverseStore(cfg, store_b)), cfg)
    r06 = next(r for r in bm.readings if r.indicator_id == "M1.06")
    r07 = next(r for r in bm.readings if r.indicator_id == "M1.07")
    r08 = next(r for r in bm.readings if r.indicator_id == "M1.08")
    assert r06.signal == SignalState.BEARISH_EXIT
    assert {c["key"]: c["signal"] for c in r06.extra["curve_summaries"]}["turnover"] == SignalState.NEUTRAL_HOLD.value
    assert r07.signal == SignalState.WARNING
    assert {c["key"]: c["signal"] for c in r07.extra["curve_summaries"]}["top5"] == SignalState.NEUTRAL_HOLD.value
    assert {c["key"]: c["signal"] for c in r08.extra["curve_summaries"]}["margin_buy"] == SignalState.WARMUP.value

    # 5. M2.19 growth clock nhci_ret20 explicit attribution & warmup consistency (MEDIUM-4)
    store_g = SQLiteStore(tmp_path / "m219_test.db")
    store_g.init_schema()
    store_g.upsert_futures_daily(_make_futures_df(dts80, np.linspace(75000.0, 68000.0, 80), "CU"))
    store_g.upsert_futures_daily(_make_futures_df(dts80, np.linspace(550.0, 620.0, 80), "AU"))
    store_g.upsert_futures_daily(_make_futures_df(dts80, np.linspace(4000.0, 3600.0, 80), "NHCI"))
    r19 = build_m219_macro_commodity_clock(MarketDataProvider(store=store_g, universe=UniverseStore(cfg, store_g)), cfg, win_pct=750, min_p=60)
    assert r19.signal == SignalState.WARNING
    assert {c["key"]: c["signal"] for c in r19.extra["curve_summaries"]}["nhci_ret20"] == SignalState.WARNING.value
