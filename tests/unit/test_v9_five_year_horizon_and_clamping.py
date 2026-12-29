"""TDD reproducer & contract suite for v9 5-Year (1,250-session) selectable horizon & partial-history clamping."""

from __future__ import annotations

from datetime import date, timedelta
import json
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sources.live_monetary_sync import build_pboc_policy_rate_series
from stock_monitor.data.sources.live_source import LiveMarketSource
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import AssetClass, BarbellRole
from stock_monitor.domain.signals import SNAPSHOT_SCHEMA_VERSION, validate_snapshot_contract
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.factors.basket_pipeline import evaluate_sector_basket
from stock_monitor.factors.equity_pipeline import evaluate_stock_diagnostics
from stock_monitor.factors.liquidity_pipeline import build_liquidity_summary
from stock_monitor.factors.scoring import build_indicator_reading

REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_bdays(n: int, end_str: str = "2026-12-29") -> pd.DatetimeIndex:
    return pd.bdate_range(end=end_str, periods=n)


def test_v9_config_and_schema_decouple_5y_chart_horizon_from_3y_percentile() -> None:
    """v9 must expand default_lookback_days to 1350 and chart_history_days to 1250 while keeping percentile_lookback=750."""
    cfg = load_app_config(REPO_ROOT / "config")
    assert int(cfg.ingest["default_lookback_days"]) == 1350
    assert int(cfg.windows["chart_history_days"]) == 1250
    assert int(cfg.windows["percentile_lookback"]) == 750
    assert SNAPSHOT_SCHEMA_VERSION >= 19


def test_v9_scoring_emits_1250d_history_and_delta_1250d_with_partial_history_safety() -> None:
    """build_indicator_reading emits up to 1250 paired points + delta_1250d, and cleanly clamps partial series."""
    cfg = load_app_config(REPO_ROOT / "config")

    # 1. Full 1,350-session series
    idx_full = _make_bdays(1350)
    s_full = pd.Series(np.linspace(10.0, 145.0, 1350), index=idx_full)
    r_full = build_indicator_reading(
        indicator_id="M1.01",
        name="ERP",
        module="broad_market",
        series=s_full,
        unit="%",
        pct_window=750,
        cfg=cfg,
    )
    assert len(r_full.extra["history_dates"]) == 1250
    assert len(r_full.extra["history_values"]) == 1250
    expected_d1250 = round(float(s_full.iloc[-1] - s_full.iloc[-1251]), 4)
    assert r_full.extra["delta_1250d"] is not None
    assert abs(float(r_full.extra["delta_1250d"]) - expected_d1250) < 1e-3
    assert r_full.extra["curve_summaries"][0]["delta_1250d"] is not None

    # 2. Partial 320-session series (e.g., newer option/derivative instrument)
    idx_part = _make_bdays(320)
    s_part = pd.Series(np.linspace(20.0, 52.0, 320), index=idx_part)
    r_part = build_indicator_reading(
        indicator_id="M2.13",
        name="MO Options",
        module="smart_money",
        series=s_part,
        unit="pt",
        pct_window=750,
        cfg=cfg,
    )
    assert len(r_part.extra["history_dates"]) == 320
    assert r_part.extra["history_dates"][0] == idx_part[0].strftime("%Y-%m-%d")
    assert r_part.extra["delta_1250d"] is None
    assert r_part.extra["delta_750d"] is None
    assert r_part.extra["delta_250d"] is not None


def test_v9_liquidity_pipeline_emits_1250d_and_never_zero_fills_missing_early_tmt(tmp_path: Path) -> None:
    """When All-A turnover spans 5Y (1300d) while TMT/STAR start later, early TMT/STAR entries MUST be None (not 0.0)."""
    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "liq_5y.db")
    store.init_schema()

    dts = _make_bdays(1300)
    dt_strs = [d.strftime("%Y-%m-%d") for d in dts]
    # All-A (000985.CSI) & CSI300 have full 1300 sessions
    idx_rows = []
    for i, d in enumerate(dt_strs):
        idx_rows.append(
            {
                "symbol": "000985.CSI",
                "trade_date": d,
                "open": 5000.0,
                "high": 5050.0,
                "low": 4950.0,
                "close": 5000.0 + i * 0.5,
                "amount": 1.2e12 + (i % 50) * 1e10,
                "pe_ttm": 15.0,
                "div_yield_ttm": 2.2,
                "free_float_mv": 6e13,
            }
        )
        idx_rows.append(
            {
                "symbol": "000300.SH",
                "trade_date": d,
                "open": 4000.0,
                "high": 4050.0,
                "low": 3950.0,
                "close": 4000.0 + i * 0.3,
                "amount": 3.0e11,
                "pe_ttm": 12.0,
                "div_yield_ttm": 2.8,
                "free_float_mv": 2e13,
            }
        )
    # STAR50 only starts at day 600
    for i in range(600, 1300):
        idx_rows.append(
            {
                "symbol": "000688.SH",
                "trade_date": dt_strs[i],
                "open": 1000.0,
                "high": 1010.0,
                "low": 990.0,
                "close": 1000.0,
                "amount": 8.0e10,
                "pe_ttm": 40.0,
                "div_yield_ttm": 0.6,
                "free_float_mv": 3e12,
            }
        )
    store.upsert_index_bars(pd.DataFrame(idx_rows))

    # sw_sector_daily (TMT) only starts at day 600
    sw_rows = []
    for i in range(600, 1300):
        sw_rows.append(
            {
                "sector_name": "Electronics",
                "trade_date": dt_strs[i],
                "amount": 3.5e11,
                "total_market_amount": 1.2e12,
                "ma20_pct": 55.0,
                "ma60_pct": 50.0,
            }
        )
    store.upsert_sw_sector_daily(pd.DataFrame(sw_rows))

    uni = UniverseStore(cfg, store)
    provider = MarketDataProvider(store=store, universe=uni)
    from stock_monitor.domain.enums import SignalState
    from stock_monitor.domain.signals import ScoreCard

    empty_card = ScoreCard(card_id="broad_market", title="Broad", score=50.0, state=SignalState.NEUTRAL_HOLD, summary="")
    summary = build_liquidity_summary(provider, cfg, broad_card=empty_card, tech_meta={})
    hist = summary["history"]
    assert len(hist["dates"]) == 1250
    # First entry (day index 50 of 1300, well before day 600) MUST be None, NEVER 0.0
    assert hist["tech_turnover_yi"][0] is None
    assert hist["tmt_share_pct"][0] is None
    assert hist["star50_turnover_yi"][0] is None
    # Tail entry MUST be valid positive floats
    assert hist["tech_turnover_yi"][-1] is not None and hist["tech_turnover_yi"][-1] > 0
    assert hist["tmt_share_pct"][-1] is not None and hist["tmt_share_pct"][-1] > 0


def test_v9_basket_and_equity_pipelines_emit_1250d_history_and_ret_1250d_pct(tmp_path: Path) -> None:
    """Sector rankings and stock diagnostics emit up to 1250 trail/history sessions + ret_1250d_pct."""
    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "bask_5y.db")
    store.init_schema()

    dts = _make_bdays(1320)
    dt_strs = [d.strftime("%Y-%m-%d") for d in dts]
    idx_rows = [
        {
            "symbol": sym,
            "trade_date": d,
            "open": 100.0 + i * 0.05,
            "high": 101.0 + i * 0.05,
            "low": 99.0 + i * 0.05,
            "close": 100.0 + i * 0.05,
            "amount": 1e11,
            "pe_ttm": 15.0,
            "div_yield_ttm": 2.0,
            "free_float_mv": 1e13,
        }
        for sym in ("000300.SH", "000985.CSI")
        for i, d in enumerate(dt_strs)
    ]
    store.upsert_index_bars(pd.DataFrame(idx_rows))

    eq_rows = []
    for i, d in enumerate(dt_strs):
        px = 10.0 + i * 0.02
        eq_rows.append(
            {
                "symbol": "600519.SH",
                "trade_date": d,
                "open": px,
                "high": px * 1.01,
                "low": px * 0.99,
                "close": px,
                "prev_close": max(1.0, px - 0.02),
                "volume": 1e6,
                "amount": 5e8,
                "adj_factor": 1.0,
                "free_float_mv": 5e11,
                "is_st": 0,
                "listed_days": 500 + i,
            }
        )
    # Short-history stock (only 300 sessions)
    for i in range(1020, 1320):
        px = 20.0 + (i - 1020) * 0.03
        eq_rows.append(
            {
                "symbol": "688999.SH",
                "trade_date": dt_strs[i],
                "open": px,
                "high": px * 1.01,
                "low": px * 0.99,
                "close": px,
                "prev_close": max(1.0, px - 0.03),
                "volume": 5e5,
                "amount": 2e8,
                "adj_factor": 1.0,
                "free_float_mv": 2e10,
                "is_st": 0,
                "listed_days": 100 + (i - 1020),
            }
        )
    store.upsert_equity_bars(pd.DataFrame(eq_rows))

    uni = UniverseStore(cfg, store)
    sec_spec = AssetSpec(
        symbol="SECTOR:TEST5Y",
        name="Test 5Y Sector",
        asset_class=AssetClass.SECTOR_BASKET,
        barbell_role=BarbellRole.OFFENSE,
        members=("600519.SH",),
    )
    uni.upsert_asset(sec_spec)
    provider = MarketDataProvider(store=store, universe=uni)
    sec_diag = evaluate_sector_basket(sec_spec, provider, cfg)
    assert len(sec_diag["rrg_trail_dates"]) == 1250
    assert len(sec_diag["rs_history_dates"]) == 1250
    assert sec_diag["ret_1250d_pct"] is not None

    stk_full = evaluate_stock_diagnostics(
        AssetSpec(symbol="600519.SH", name="Full Stock", asset_class=AssetClass.EQUITY, barbell_role=BarbellRole.WATCHLIST),
        provider,
        cfg,
        broad_score=60.0,
        sector_diagnostics={},
    )
    assert len(stk_full["history_dates"]) == 1250
    assert stk_full["ret_1250d_pct"] is not None

    stk_short = evaluate_stock_diagnostics(
        AssetSpec(symbol="688999.SH", name="IPO Stock", asset_class=AssetClass.EQUITY, barbell_role=BarbellRole.WATCHLIST),
        provider,
        cfg,
        broad_score=60.0,
        sector_diagnostics={},
    )
    assert len(stk_short["history_dates"]) == 300
    assert stk_short["ret_1250d_pct"] is None


def test_v9_live_source_multichunk_qq_kline_and_pboc_5y_schedule() -> None:
    """_fetch_qq_kline paginates backward across chunks for lmt=1350, stops cleanly at IPO, and PBOC schedule covers 2021-2022."""
    # 1. PBOC 5Y policy rate anchor check
    pboc_dts = pd.to_datetime(["2021-12-15", "2022-03-15", "2022-09-15", "2024-10-08"])
    rates = build_pboc_policy_rate_series(pboc_dts)
    assert abs(float(rates.loc["2021-12-15"]) - 2.20) < 1e-6
    assert abs(float(rates.loc["2022-03-15"]) - 2.10) < 1e-6
    assert abs(float(rates.loc["2022-09-15"]) - 2.00) < 1e-6

    # 1b. PBOC daily net flows MUST NOT write fake 0.0 rows before earliest ledger announcement date
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        tmp_db = Path(td) / "pboc_clamp.db"
        st = SQLiteStore(tmp_db)
        st.init_schema()
        dts_5y = _make_bdays(1300)
        st.upsert_index_bars(
            pd.DataFrame(
                [
                    {"symbol": "000300.SH", "trade_date": d.strftime("%Y-%m-%d"), "open": 4000.0, "high": 4010.0, "low": 3990.0, "close": 4000.0, "amount": 1e11}
                    for d in dts_5y
                ]
            )
        )
        ledger = Path(td) / "pboc_ops_ledger.json"
        ledger.write_text(
            json.dumps(
                {
                    "ops": [{"trade_date": "2023-06-05", "tool": "omo", "tenor_days": 7, "amount_yi": 200.0}],
                    "policy_rates": {},
                    "fetched_urls": ["https://www.pbc.gov.cn/dummy/1/index.html"],
                }
            ),
            encoding="utf-8",
        )
        src_m = LiveMarketSource(lookback_bars=1350)
        src_m._fetch_dr007_series = lambda *_a, **_k: pd.DataFrame()  # type: ignore[method-assign]
        src_m._fetch_ncd_1y_aaa = lambda *_a, **_k: pd.DataFrame()  # type: ignore[method-assign]
        src_m._fetch_cnh_hibor = lambda *_a, **_k: pd.DataFrame()  # type: ignore[method-assign]
        src_m._fetch_pboc_omo_operations = lambda *_a, **_k: ([], {})  # type: ignore[method-assign]
        src_m._ingest_monetary_and_hibor(None, st, "2026-12-29", dts_5y, 1350)  # type: ignore[arg-type]
        pboc_df = st.read_macro_series(["PBOC_TOTAL_NET_YI"])
        assert not pboc_df.empty
        assert pboc_df["trade_date"].min().strftime("%Y-%m-%d") >= "2023-06-05"

    # 2. Multi-chunk QQ K-line pagination when upstream caps each response at 600 bars
    all_1500_dts = _make_bdays(1500, end_str="2026-12-29")
    all_rows = [
        [d.strftime("%Y-%m-%d"), "100.0", "101.0", "102.0", "99.0", "1000000", {}, "0", "100000"]
        for d in all_1500_dts
    ]

    class _FakeResp:
        def __init__(self, payload: dict[str, Any]) -> None:
            self._payload = payload

        def json(self) -> dict[str, Any]:
            return self._payload

    calls: list[str] = []

    def _fake_get(_client: Any, url: str, retries: int = 3) -> _FakeResp:
        calls.append(url)
        param = url.split("param=", 1)[1]
        parts = param.split(",")
        code = parts[0]
        end_s = parts[3] if len(parts) > 3 else ""
        if code == "sh688ipo":
            # Only 220 total bars (IPO'd recently)
            pool = all_rows[-220:]
        else:
            pool = all_rows
        if end_s:
            subset = [r for r in pool if r[0] <= end_s][-600:]
        else:
            subset = pool[-600:]
        return _FakeResp({"code": 0, "data": {code: {"day": subset}}})

    src = LiveMarketSource(lookback_bars=1350)
    src._get_with_retry = _fake_get  # type: ignore[method-assign]

    df_full = src._fetch_qq_kline(None, "sh000300", fqt="", lmt=1350)  # type: ignore[arg-type]
    assert len(df_full) == 1350
    assert df_full["trade_date"].is_monotonic_increasing
    assert len(calls) == 3

    calls.clear()
    df_ipo = src._fetch_qq_kline(None, "sh688ipo", fqt="", lmt=1350)  # type: ignore[arg-type]
    assert len(df_ipo) == 220
    assert len(calls) <= 2


def test_v9_early_asof_replay_handles_missing_newer_instruments_gracefully(tmp_path: Path) -> None:
    """Selecting an early as_of date where options/ETF-shares/IM do not exist yet must not crash and must return valid JSON."""
    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "early_replay.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    eng = DashboardEngine(cfg=cfg, store=store, universe=uni)
    eng.seed_demo_and_compute("balanced", lookback_days=260)

    # Delete options_daily & etf_shares_daily rows for the first 120 sessions to simulate pre-listing era
    with store._connect() as conn:
        dates = [r[0] for r in conn.execute("SELECT DISTINCT trade_date FROM index_bars ORDER BY trade_date").fetchall()]
        cutoff = dates[120]
        conn.execute("DELETE FROM options_daily WHERE trade_date <= ?", (cutoff,))
        conn.execute("DELETE FROM etf_shares_daily WHERE trade_date <= ?", (cutoff,))
        conn.execute("DELETE FROM futures_daily WHERE symbol = 'IM' AND trade_date <= ?", (cutoff,))

    early_asof = dates[95]
    snap = eng.compute_snapshot(scenario="demo", as_of_date=early_asof)
    payload = snap.to_dict()
    assert payload["as_of_date"] == early_asof
    assert validate_snapshot_contract(payload)
    # Strict RFC 8259 JSON serialization (no NaN / Inf)
    raw = json.dumps(payload, allow_nan=False)
    assert len(raw) > 1000


def test_v9_frontend_5y_selector_partial_clamping_and_batched_bars_in_node() -> None:
    """Frontend supports 5Y (1250), clamps partial series to earliest valid date, and batches >400 bars into O(1) paths."""
    html = (REPO_ROOT / "src/stock_monitor/web/static/index.html").read_text(encoding="utf-8")
    assert 'value="1250"' in html

    node_script = r"""
import { I18N, WINDOW_VALUES, winLabel } from "./src/stock_monitor/web/static/js/i18n.js";
import { pickWindowDelta } from "./src/stock_monitor/web/static/js/charts/curve_readout.js";
import { renderAllATurnoverChart, renderTechTurnoverChart } from "./src/stock_monitor/web/static/js/charts/turnover_chart.js";
import { renderParetoConcentrationChart, renderIndexTierShareChart } from "./src/stock_monitor/web/static/js/charts/concentration_chart.js";
import { renderScissorsChart } from "./src/stock_monitor/web/static/js/charts/scissors_chart.js";
import { renderRRGChart } from "./src/stock_monitor/web/static/js/charts/rrg_chart.js";
import { renderIndicatorStage } from "./src/stock_monitor/web/static/js/charts/indicator_chart.js";

if (!WINDOW_VALUES.includes(1250)) throw new Error("WINDOW_VALUES missing 1250");
if (winLabel("zh", 1250) !== "五年") throw new Error("zh winLabel(1250) mismatch: " + winLabel("zh", 1250));
if (winLabel("en", 1250) !== "5Y") throw new Error("en winLabel(1250) mismatch: " + winLabel("en", 1250));

// pickWindowDelta uses delta_1250d when present, and falls back to earliest valid point when null
const dExact = pickWindowDelta({ delta_1250d: 12.34 }, [null, null, 10, 15], 1250);
if (Math.abs(dExact - 12.34) > 1e-6) throw new Error("Expected delta_1250d 12.34, got " + dExact);
const dFallback = pickWindowDelta({ delta_1250d: null }, [null, null, 10, 14.5, 18.0], 1250);
if (Math.abs(dFallback - 8.0) > 1e-6) throw new Error("Expected earliest-valid fallback 8.0, got " + dFallback);

class FakeClassList {
  constructor(el) { this.el = el; this.set = new Set(); }
  _sync() { this.el._className = Array.from(this.set).join(" "); }
  add(...names) { names.forEach((n) => n && this.set.add(n)); this._sync(); }
  remove(...names) { names.forEach((n) => this.set.delete(n)); this._sync(); }
  toggle(n, force) {
    const on = force !== undefined ? !!force : !this.set.has(n);
    if (on) this.set.add(n); else this.set.delete(n);
    this._sync();
    return on;
  }
  contains(n) { return this.set.has(n); }
}
class FakeNode {
  constructor(tag) {
    this.tagName = String(tag).toLowerCase();
    this.children = [];
    this.attrs = {};
    this.style = {};
    this.listeners = {};
    this._className = "";
    this.classList = new FakeClassList(this);
    this._textContent = "";
    this.offsetWidth = 600;
    this.offsetHeight = 260;
  }
  get className() { return this._className; }
  set className(v) {
    this._className = String(v || "");
    this.classList.set = new Set(this._className.split(/\s+/).filter(Boolean));
  }
  get textContent() {
    return this.children.length === 0
      ? this._textContent
      : this._textContent + this.children.map((c) => c.textContent).join("");
  }
  set textContent(v) { this.children = []; this._textContent = String(v ?? ""); }
  appendChild(c) { this.children.push(c); return c; }
  replaceChildren(...nodes) { this.children = [...nodes]; }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k === "class") this.className = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  querySelectorAll(sel) {
    const out = [];
    const walk = (node) => {
      if (node.tagName === sel) out.push(node);
      node.children.forEach(walk);
    };
    walk(this);
    return out;
  }
}
globalThis.document = {
  createElement: (tag) => new FakeNode(tag),
  createElementNS: (_ns, tag) => new FakeNode(tag),
};
globalThis.window = {};

function assertNoNaN(host, label) {
  const walk = (node) => {
    for (const [k, v] of Object.entries(node.attrs || {})) {
      if (String(v).includes("NaN") || String(v).includes("Infinity")) {
        throw new Error(`${label} has invalid attr ${k}=${v}`);
      }
    }
    node.children.forEach(walk);
  };
  walk(host);
}

function getAllText(host) {
  const texts = [];
  const walk = (node) => {
    if (node.tagName === "text" && node._textContent) texts.push(node._textContent);
    node.children.forEach(walk);
  };
  walk(host);
  return texts;
}

// Build 1250-day date grid (2021-12-01 .. 2026-12-29 approx)
const dates = [];
const startMs = Date.UTC(2021, 11, 1);
for (let i = 0; i < 1250; i++) {
  const d = new Date(startMs + i * 86400 * 1000);
  dates.push(d.toISOString().slice(0, 10));
}
const partialStartIdx = 700;
const partialStartPrefix = dates[partialStartIdx].slice(0, 7); // expected clamped first axis label!
const earliestPrefix = dates[0].slice(0, 7);

// 1. Full 1250d All-A turnover + Partial Tech/Pareto/Tier starting at index 700
const allATn = dates.map((_, i) => 1.0 + 0.5 * Math.sin(i / 40));
const techYi = dates.map((_, i) => (i < partialStartIdx ? null : 3000 + 800 * Math.cos(i / 30)));
const tmtShare = dates.map((_, i) => (i < partialStartIdx ? null : 28.0 + 6.0 * Math.sin(i / 25)));
const top10 = dates.map((_, i) => (i < partialStartIdx ? null : 42.0 + 4.0 * Math.sin(i / 20)));
const top5 = dates.map((_, i) => (i < partialStartIdx ? null : 28.0 + 3.0 * Math.sin(i / 20)));
const bot50 = dates.map((_, i) => (i < partialStartIdx ? null : 18.0 + 2.0 * Math.cos(i / 20)));
const corr40 = dates.map((_, i) => (i < partialStartIdx ? null : 0.38 + 0.1 * Math.sin(i / 25)));
const tier300 = dates.map((_, i) => (i < partialStartIdx ? null : 30.0));
const tier500 = dates.map((_, i) => (i < partialStartIdx ? null : 20.0));
const tier1000 = dates.map((_, i) => (i < partialStartIdx ? null : 22.0));
const tierMicro = dates.map((_, i) => (i < partialStartIdx ? null : 28.0));

const ts = {
  is_intraday_projected: false,
  history: {
    dates,
    all_a_turnover_tn: allATn,
    all_a_ma5_tn: allATn,
    all_a_ma20_tn: allATn,
    all_a_ma60_tn: allATn,
    tech_turnover_yi: techYi,
    tech_ma20_yi: techYi,
    tech_ma60_yi: techYi,
    tmt_share_pct: tmtShare,
    tmt_share_ma20_pct: tmtShare,
    tmt_share_ma60_pct: tmtShare,
    star50_turnover_yi: techYi,
    tmt_red_line_pct: 38.5,
    tmt_ice_line_pct: 17.5,
    top5_conc_pct: top5,
    top10_conc_pct: top10,
    bottom50_conc_pct: bot50,
    pairwise_corr_40d: corr40,
    top5_red_line_pct: 48.0,
    csi300_share_pct: tier300,
    csi500_share_pct: tier500,
    csi1000_share_pct: tier1000,
    micro_cap_share_pct: tierMicro,
    csi50_share_pct: tier300.map((v) => (v === null ? null : 10.0)),
    star_chinext_bse_share_pct: tier300.map((v) => (v === null ? null : 38.0)),
    micro_cap_red_line_pct: 48.0,
  },
};

const ctx = { L: I18N.zh, lang: "zh", lookbackWin: 1250, availableDates: dates, selectedAsOf: dates[dates.length - 1], getWinRet: () => 15.2 };

// Hero 1: All-A Turnover (full 1250d) -> must batch bars into O(1) paths (< 20 rects!)
const hAllA = new FakeNode("div");
renderAllATurnoverChart(hAllA, ts, ctx);
assertNoNaN(hAllA, "All-A Turnover 5Y");
const allARects = hAllA.querySelectorAll("rect").length;
if (allARects > 30) throw new Error(`All-A 5Y should batch >400 bars into path, got ${allARects} rects`);

// Hero 2: Tech Turnover (partial 550d starting at idx 700) -> clamped to earliest valid date & batched!
const hTech = new FakeNode("div");
renderTechTurnoverChart(hTech, ts, ctx);
assertNoNaN(hTech, "Tech Turnover 5Y partial");
const techTexts = getAllText(hTech).join(" | ");
if (techTexts.includes(earliestPrefix) || !techTexts.includes(partialStartPrefix)) {
  throw new Error(`Tech Turnover not clamped to ${partialStartPrefix}; texts=${techTexts.slice(0, 200)}`);
}
const techRects = hTech.querySelectorAll("rect").length;
if (techRects > 30) throw new Error(`Tech Turnover 5Y should batch >400 bars into path, got ${techRects} rects`);

// Hero 3: Pareto Concentration (partial) -> clamped to partialStartPrefix
const hPareto = new FakeNode("div");
renderParetoConcentrationChart(hPareto, ts, ctx);
assertNoNaN(hPareto, "Pareto 5Y partial");
const paretoTexts = getAllText(hPareto).join(" | ");
if (paretoTexts.includes(earliestPrefix) || !paretoTexts.includes(partialStartPrefix)) {
  throw new Error(`Pareto not clamped to ${partialStartPrefix}; texts=${paretoTexts.slice(0, 200)}`);
}

// Hero 4: Index Tier Share (partial) -> clamped to partialStartPrefix
const hTier = new FakeNode("div");
renderIndexTierShareChart(hTier, ts, ctx);
assertNoNaN(hTier, "Index Tier 5Y partial");
const tierTexts = getAllText(hTier).join(" | ");
if (tierTexts.includes(earliestPrefix) || !tierTexts.includes(partialStartPrefix)) {
  throw new Error(`Index Tier not clamped to ${partialStartPrefix}; texts=${tierTexts.slice(0, 200)}`);
}

// Hero 5: RRG (partial 400d trail vs 1250d trail)
const hRrg = new FakeNode("div");
renderRRGChart(hRrg, [
  { symbol: "SECTOR:AI", name: "AI", rrg_quadrant: "Leading", score: 78, rrg_trail_dates: dates, rrg_trail_ratio: dates.map((_, i) => 100 + Math.sin(i / 30) * 4), rrg_trail_momentum: dates.map((_, i) => 100 + Math.cos(i / 30) * 3) },
  { symbol: "SECTOR:NEW", name: "New", rrg_quadrant: "Improving", score: 62, rrg_trail_dates: dates.slice(850), rrg_trail_ratio: dates.slice(850).map((_, i) => 99 + i * 0.01), rrg_trail_momentum: dates.slice(850).map((_, i) => 101 - i * 0.005) },
], ctx);
assertNoNaN(hRrg, "RRG 5Y");

// Hero 6: Scissors (partial leading nulls)
const hSc = new FakeNode("div");
renderScissorsChart(hSc, {
  readings: [{
    indicator_id: "M5.31",
    extra: {
      history_dates: dates,
      history_values: dates.map((_, i) => (i < partialStartIdx ? null : 5 * Math.sin(i / 20))),
      series_list: [
        { key: "scissors_20d", label: "20D", color: "#f59e0b", values: dates.map((_, i) => (i < partialStartIdx ? null : 5 * Math.sin(i / 20))) },
      ],
    },
  }],
}, ctx);
assertNoNaN(hSc, "Scissors 5Y partial");
const scTexts = getAllText(hSc).join(" | ");
if (scTexts.includes(earliestPrefix) || !scTexts.includes(partialStartPrefix)) {
  throw new Error(`Scissors not clamped to ${partialStartPrefix}; texts=${scTexts.slice(0, 200)}`);
}

// Matrix Indicator Card: partial leading nulls + net_bar batching for 1250d
const hIndPart = new FakeNode("div");
renderIndicatorStage(hIndPart, {
  indicator_id: "M2.13",
  name: "MO Options",
  unit: "pt",
  signal: "neutral_hold",
  extra: {
    history_dates: dates,
    history_values: dates.map((_, i) => (i < partialStartIdx ? null : 2.5 + Math.sin(i / 15))),
    series_list: [
      { key: "mo_vrp", label: "MO VRP", unit: "pt", color: "#38bdf8", values: dates.map((_, i) => (i < partialStartIdx ? null : 2.5 + Math.sin(i / 15))) },
    ],
    curve_summaries: [{ key: "mo_vrp", label: "MO VRP", unit: "pt", raw_value: 2.5, pct3y: 55, delta_1250d: null, signal: "neutral_hold" }],
  },
}, ctx, { expanded: true });
assertNoNaN(hIndPart, "Indicator partial 5Y");
const indPartTexts = getAllText(hIndPart).join(" | ");
if (indPartTexts.includes(earliestPrefix) || !indPartTexts.includes(partialStartPrefix)) {
  throw new Error(`Indicator card not clamped to ${partialStartPrefix}; texts=${indPartTexts.slice(0, 200)}`);
}

const hNetBar = new FakeNode("div");
renderIndicatorStage(hNetBar, {
  indicator_id: "M1.15",
  name: "PBOC Net",
  unit: "亿元",
  signal: "neutral_hold",
  extra: {
    history_dates: dates,
    history_values: dates.map((_, i) => (i % 2 === 0 ? 500 : -300)),
    series_list: [
      { key: "pboc_net", label: "PBOC Net", unit: "亿元", color: "#10b981", render_as: "net_bar", values: dates.map((_, i) => (i % 2 === 0 ? 500 : -300)) },
    ],
    curve_summaries: [{ key: "pboc_net", label: "PBOC Net", unit: "亿元", raw_value: 500, pct3y: 60, delta_1250d: 100, signal: "neutral_hold" }],
  },
}, ctx);
assertNoNaN(hNetBar, "Indicator net_bar 5Y");
const netBarRects = hNetBar.querySelectorAll("rect").length;
if (netBarRects > 30) throw new Error(`net_bar 5Y should batch >400 bars into paths, got ${netBarRects} rects`);

console.log("ALL_V9_NODE_CHECKS_PASSED");
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"Node ESM check failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
    assert "ALL_V9_NODE_CHECKS_PASSED" in proc.stdout
