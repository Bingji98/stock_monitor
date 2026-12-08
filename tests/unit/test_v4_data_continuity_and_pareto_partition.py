"""V4 Framework Contracts: Zero-Cliff Data Continuity Engine, Non-Destructive SQLite Upserts,
100%-Partition Pareto Concentration (`前5% / 前10% / 10%-50% / 后50%长尾`), and Visual SVG README.
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from unittest.mock import MagicMock
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
import pytest

from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sources.live_source import LiveMarketSource
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.signals import SNAPSHOT_SCHEMA_VERSION, validate_snapshot_contract
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.i18n import localize_snapshot

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_sqlite_non_destructive_upsert_preserves_nullable_enrichment_columns(tmp_path: Path) -> None:
    """Lagging T+1 NaNs on incremental upserts MUST NEVER erase previously stored authoritative columns."""
    store = SQLiteStore(tmp_path / "non_destructive.db")
    store.init_schema()

    # 1. Seed authoritative index_bars, futures_daily, options_daily
    store.upsert_index_bars(
        pd.DataFrame(
            [
                {
                    "symbol": "000922.CSI",
                    "trade_date": "2026-12-08",
                    "open": 5580.0,
                    "high": 5610.0,
                    "low": 5540.0,
                    "close": 5560.0,
                    "amount": 3.5e10,
                    "pe_ttm": 7.45,
                    "div_yield_ttm": 4.23,
                    "free_float_mv": 5.2e12,
                    "ma20_breadth_pct": 53.1,
                    "ma60_breadth_pct": 58.4,
                }
            ]
        )
    )
    store.upsert_futures_daily(
        pd.DataFrame(
            [
                {
                    "symbol": "IM",
                    "trade_date": "2026-12-08",
                    "spot_price": 6200.0,
                    "front_price": 6180.0,
                    "front_dte": 11,
                    "far_price": 6110.0,
                    "far_dte": 102,
                    "expected_div_pts": 4.2,
                    "far_expected_div_pts": 18.5,
                    "front_contract": "IM2612",
                    "far_contract": "IM2703",
                    "volume": 195000.0,
                    "total_oi": 285000.0,
                    "top20_long": 182000.0,
                    "top20_short": 205000.0,
                    "near_higher_than_far": 1,
                    "seat_obs_date": "2026-12-08",
                }
            ]
        )
    )
    store.upsert_options_daily(
        pd.DataFrame(
            [
                {
                    "underlying": "588000.SH",
                    "trade_date": "2026-12-08",
                    "ivix": 27.4,
                    "volume_pcr": 0.84,
                    "oi_pcr": 0.79,
                    "skew_25d": 1.65,
                }
            ]
        )
    )

    # 2. Subsequent partial/timeout incremental sync writes updated close/spot with NaN nullable fields
    store.upsert_index_bars(
        pd.DataFrame(
            [
                {
                    "symbol": "000922.CSI",
                    "trade_date": "2026-12-08",
                    "open": 5580.0,
                    "high": 5615.0,
                    "low": 5540.0,
                    "close": 5572.0,
                    "amount": 3.6e10,
                    "pe_ttm": np.nan,
                    "div_yield_ttm": np.nan,
                    "free_float_mv": 5.21e12,
                    "ma20_breadth_pct": np.nan,
                    "ma60_breadth_pct": np.nan,
                }
            ]
        )
    )
    store.upsert_futures_daily(
        pd.DataFrame(
            [
                {
                    "symbol": "IM",
                    "trade_date": "2026-12-08",
                    "spot_price": 6210.0,
                    "front_price": 6190.0,
                    "front_dte": 11,
                    "far_price": 6120.0,
                    "far_dte": 102,
                    "expected_div_pts": 4.2,
                    "far_expected_div_pts": 18.5,
                    "front_contract": "IM2612",
                    "far_contract": "IM2703",
                    "volume": 198000.0,
                    "total_oi": 286000.0,
                    "top20_long": np.nan,
                    "top20_short": np.nan,
                    "near_higher_than_far": 1,
                    "seat_obs_date": None,
                }
            ]
        )
    )
    store.upsert_options_daily(
        pd.DataFrame(
            [
                {
                    "underlying": "588000.SH",
                    "trade_date": "2026-12-08",
                    "ivix": 27.8,
                    "volume_pcr": np.nan,
                    "oi_pcr": np.nan,
                    "skew_25d": np.nan,
                }
            ]
        )
    )

    ib = store.read_index_bars(["000922.CSI"]).iloc[-1]
    assert float(ib["close"]) == pytest.approx(5572.0)
    assert float(ib["pe_ttm"]) == pytest.approx(7.45)
    assert float(ib["div_yield_ttm"]) == pytest.approx(4.23)
    assert float(ib["ma20_breadth_pct"]) == pytest.approx(53.1)

    fut = store.read_futures_daily(["IM"]).iloc[-1]
    assert float(fut["spot_price"]) == pytest.approx(6210.0)
    assert float(fut["top20_long"]) == pytest.approx(182000.0)
    assert float(fut["top20_short"]) == pytest.approx(205000.0)
    assert str(fut["seat_obs_date"]) == "2026-12-08"

    opt = store.read_options_daily(["588000.SH"]).iloc[-1]
    assert float(opt["ivix"]) == pytest.approx(27.8)
    assert float(opt["volume_pcr"]) == pytest.approx(0.84)
    assert float(opt["oi_pcr"]) == pytest.approx(0.79)
    assert float(opt["skew_25d"]) == pytest.approx(1.65)


def test_sqlite_breadth_source_fidelity_rank_monotonicity(tmp_path: Path) -> None:
    """`stratified_120` MUST NEVER downgrade an existing `full_all_a` or `live_all_a` row in SQLite."""
    store = SQLiteStore(tmp_path / "fidelity_rank.db")
    store.init_schema()

    full_row = {
        "trade_date": "2026-12-04",
        "adv_count": 446,
        "dec_count": 4739,
        "total_count": 5206,
        "ma20_pct": 21.63,
        "ma60_pct": 33.42,
        "ma200_pct": 54.07,
        "nh60_nl60_pct": -3.63,
        "nh250_nl250_pct": -2.94,
        "trin": 0.34,
        "log_trin": -1.07,
        "trin_ma10": 1.09,
        "free_float_turnover_pct": 1.66,
        "amihud_illiq": 0.014,
        "top1_conc_pct": 17.70,
        "top5_conc_pct": 44.62,
        "top10_conc_pct": 59.78,
        "mid10_50_conc_pct": 33.05,
        "bottom50_conc_pct": 7.17,
        "pairwise_corr": 0.258,
        "margin_buy_ratio_pct": None,
        "margin_net_buy_yi": None,
        "broad_etf_net_flow_yi": None,
        "limit_up_count": 45,
        "limit_down_count": 18,
        "broken_limit_rate_pct": 31.8,
        "prev_limit_up_prem_pct": -3.10,
        "breadth_source": "full_all_a",
    }
    store.upsert_market_breadth(pd.DataFrame([full_row]))

    # Attempt to overwrite with a low-fidelity stratified_120 row that DOES carry T+1 margin enrichment
    strat_row = dict(full_row)
    strat_row.update(
        {
            "adv_count": 900,
            "dec_count": 4200,
            "total_count": 5150,
            "ma20_pct": 49.5,
            "nh60_nl60_pct": 4.8,
            "top5_conc_pct": np.nan,
            "prev_limit_up_prem_pct": np.nan,
            "margin_buy_ratio_pct": 10.25,
            "margin_net_buy_yi": 58.4,
            "breadth_source": "stratified_120",
        }
    )
    store.upsert_market_breadth(pd.DataFrame([strat_row]))

    mb = store.read_market_breadth().loc[pd.Timestamp("2026-12-04")]
    assert str(mb["breadth_source"]) == "full_all_a"
    assert int(mb["total_count"]) == 5206
    assert int(mb["adv_count"]) == 446
    assert float(mb["ma20_pct"]) == pytest.approx(21.63)
    assert float(mb["nh60_nl60_pct"]) == pytest.approx(-3.63)
    assert float(mb["top5_conc_pct"]) == pytest.approx(44.62)
    assert float(mb["prev_limit_up_prem_pct"]) == pytest.approx(-3.10)
    # Yet the newly arrived T+1 margin enrichment column WAS merged non-destructively!
    assert float(mb["margin_buy_ratio_pct"]) == pytest.approx(10.25)
    assert float(mb["margin_net_buy_yi"]) == pytest.approx(58.4)


def test_data_continuity_engine_equity_prev_close_bse_dedup_and_shrunk_breadth(tmp_path: Path) -> None:
    """Verify DataContinuityEngine stitches incremental prev_close, deduplicates BSE aliases, & guards NH-NL."""
    from stock_monitor.data.continuity import (
        anchor_incremental_breadth_delta,
        compute_prev_limit_up_premium_from_roster,
        deduplicate_active_all_a_snapshot,
        stitch_incremental_equity_prev_close,
    )

    # 1. Incremental equity window prev_close stitching (never overwrite seam day prev_close with open!)
    raw_k = pd.DataFrame(
        {
            "trade_date": ["2026-12-04", "2026-12-07", "2026-12-08"],
            "open": [211.00, 203.00, 204.88],
            "close": [205.02, 205.80, 201.25],
        }
    )
    stitched = stitch_incremental_equity_prev_close(
        raw_k,
        stored_close_by_date={"2026-12-03": 211.65, "2026-12-04": 205.02},
        stored_prev_close_by_date={"2026-12-04": 211.65},
    )
    assert list(np.round(stitched.to_numpy(dtype=float), 2)) == [211.65, 205.02, 205.80]

    # 2. BSE pre-migration (83xxxx / 430xxx / 87xxxx) vs migrated (920xxx) duplicate alias deduplication
    snap_raw = pd.DataFrame(
        [
            {"code": "600519", "name": "贵州茅台", "close": 1502.0, "amount": 4.5e9, "chg_pct": 1.2, "free_float_mv": 1.8e12, "quote_date": "20261208"},
            {"code": "835185", "name": "贝特瑞", "close": 24.5, "amount": 3.2e8, "chg_pct": 4.1, "free_float_mv": 2.7e10, "quote_date": "20261208"},
            {"code": "920185", "name": "贝特瑞", "close": 24.5, "amount": 3.2e8, "chg_pct": 4.1, "free_float_mv": 2.7e10, "quote_date": "20261208"},
            {"code": "600005", "name": "武钢退市", "close": 3.7, "amount": 1.8e8, "chg_pct": 0.0, "free_float_mv": 0.0, "quote_date": "20170214"},
            {"code": "000005", "name": "停牌退市", "close": 1.2, "amount": 0.0, "chg_pct": 0.0, "free_float_mv": 0.0, "quote_date": "20261208"},
        ]
    )
    deduped = deduplicate_active_all_a_snapshot(snap_raw)
    assert len(deduped) == 2
    assert set(deduped["code"]) == {"600519", "920185"}

    # 3. Empirical-Bayes directional guard: 5230 up / 311 down (+88.8% net adv) blocks negative 120-stock NH-NL noise!
    anchored_rally = anchor_incremental_breadth_delta(
        prior_val=-3.63,
        sample_delta=-7.50,
        net_adv_ratio=(5230 - 311) / 5541,
        shrink=0.35,
        lo=-100.0,
        hi=100.0,
    )
    assert anchored_rally >= -3.63  # Cannot drop further negative on an 89% broad market rally!

    anchored_selloff = anchor_incremental_breadth_delta(
        prior_val=-3.63,
        sample_delta=+9.17,
        net_adv_ratio=(1555 - 3882) / 5437,
        shrink=0.35,
        lo=-100.0,
        hi=100.0,
    )
    assert anchored_selloff <= -3.63  # Cannot jump positive on a broad 71% market selloff!

    # 4. O(1) T-1 limit-up roster next-day premium persistence & calculation
    store = SQLiteStore(tmp_path / "roster.db")
    store.init_schema()
    store.upsert_limit_up_roster("2026-12-07", ["600519", "920185"])
    prev_dt, prev_codes = store.read_prev_limit_up_roster("2026-12-08")
    assert prev_dt == "2026-12-07"
    assert set(prev_codes) == {"600519", "920185"}
    prem = compute_prev_limit_up_premium_from_roster(deduped, prev_codes)
    assert prem == pytest.approx((1.2 + 4.1) / 2.0, abs=1e-4)


def test_provider_clips_post_midnight_t_plus_1_offshore_bars_even_when_as_of_none(tmp_path: Path) -> None:
    """Post-midnight 2026-12-09 A50/USDCNH bars MUST NOT leak ahead of SSE 2026-12-08 when as_of_date=None."""
    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "midnight_clip.db")
    store.init_schema()
    store.upsert_index_bars(
        pd.DataFrame(
            [
                {"symbol": "000300.SH", "trade_date": "2026-12-07", "open": 3950, "high": 3960, "low": 3930, "close": 3945, "amount": 2.5e11, "pe_ttm": 12.4, "div_yield_ttm": None, "free_float_mv": 2e13, "ma20_breadth_pct": 48.0, "ma60_breadth_pct": 52.0},
                {"symbol": "000300.SH", "trade_date": "2026-12-08", "open": 3945, "high": 4010, "low": 3940, "close": 4002, "amount": 3.1e11, "pe_ttm": 12.6, "div_yield_ttm": None, "free_float_mv": 2e13, "ma20_breadth_pct": 62.0, "ma60_breadth_pct": 56.0},
            ]
        )
    )
    store.upsert_macro_series(
        pd.DataFrame(
            [
                {"series_id": "A50", "calendar": "SGX", "trade_date": "2026-12-07", "value": 13320.0},
                {"series_id": "A50", "calendar": "SGX", "trade_date": "2026-12-08", "value": 13400.0},
                {"series_id": "A50", "calendar": "SGX", "trade_date": "2026-12-09", "value": 13999.0},
            ]
        )
    )
    uni = UniverseStore(cfg, store)
    provider = MarketDataProvider(store, uni, as_of_date=None)
    assert provider.effective_as_of_ts == pd.Timestamp("2026-12-08")
    raw_a50, _ = provider.get_macro_raw("A50")
    assert raw_a50.index.max() == pd.Timestamp("2026-12-08")
    assert float(raw_a50.iloc[-1]) == pytest.approx(13400.0)
    a50 = provider.get_macro_aligned("A50")
    assert a50.index.max() <= pd.Timestamp("2026-12-08")
    assert float(a50["value"].iloc[-1]) == pytest.approx(13320.0)


def test_options_588000_incremental_backfill_not_blocked_by_30_row_cap_and_io_homogeneity(tmp_path: Path) -> None:
    """`588000.SH` must backfill missing dates even when >=30 rows exist; settled CFFEX IO must not be clobbered by SSE front-month PCR."""
    store = SQLiteStore(tmp_path / "opt_continuity.db")
    store.init_schema()
    dts = pd.bdate_range("2026-10-15", periods=40).strftime("%Y-%m-%d").tolist()
    for sym in ("000300.SH", "000852.SH", "000688.SH"):
        store.upsert_index_bars(
            pd.DataFrame(
                {
                    "symbol": sym,
                    "trade_date": dts,
                    "open": 1000.0,
                    "high": 1010.0,
                    "low": 990.0,
                    "close": 1005.0,
                    "amount": 1e11,
                    "pe_ttm": np.nan,
                    "div_yield_ttm": np.nan,
                    "free_float_mv": 1e12,
                    "ma20_breadth_pct": np.nan,
                    "ma60_breadth_pct": np.nan,
                }
            )
        )
    # Seed 39 days of 588000.SH, 510300.SH, 000852.SH (leaving dts[-1] missing!)
    for und in ("510300.SH", "000852.SH", "588000.SH"):
        store.upsert_options_daily(
            pd.DataFrame(
                {
                    "underlying": und,
                    "trade_date": dts[:-1],
                    "ivix": 24.0,
                    "volume_pcr": 0.86,
                    "oi_pcr": 0.858,
                    "skew_25d": 1.2,
                }
            )
        )

    src = LiveMarketSource(lookback_bars=850)
    called_588_dates: list[str] = []

    def _fake_588_hist(_client: object, target_dates: list[str]) -> pd.DataFrame:
        called_588_dates.extend(target_dates)
        return pd.DataFrame(
            [
                {
                    "underlying": "588000.SH",
                    "trade_date": dts[-1],
                    "ivix": 28.5,
                    "volume_pcr": 0.81,
                    "oi_pcr": 0.81,
                    "skew_25d": 2.1,
                }
            ]
        )

    src._fetch_sse_588000_history = _fake_588_hist  # type: ignore[method-assign]
    src._fetch_cffex_rtj_text = lambda _c, _d: ""  # type: ignore[method-assign]

    res = src._backfill_missing_options_history(MagicMock(), store, dts[-5:])
    assert dts[-1] in called_588_dates
    assert ("588000.SH", dts[-1]) in res

    # Now test homogeneity: CFFEX IO settled on dts[-1] with oi_pcr=0.852 while SSE live_opt reports front-month 0.648
    src._backfill_missing_options_history = lambda _c, _s, _d: {  # type: ignore[method-assign]
        ("510300.SH", dts[-1]): {"ivix": 16.4, "volume_pcr": 0.82, "oi_pcr": 0.852, "skew_25d": 0.9},
        ("000852.SH", dts[-1]): {"ivix": 25.1, "volume_pcr": 0.89, "oi_pcr": 0.910, "skew_25d": -1.1},
        ("588000.SH", dts[-1]): {"ivix": 28.5, "volume_pcr": 0.81, "oi_pcr": 0.810, "skew_25d": 2.1},
    }
    src._fetch_sse_options_live = lambda _c: {  # type: ignore[method-assign]
        "510300.SH": {"ivix": 16.9, "volume_pcr": 0.71, "oi_pcr": 0.648, "skew_25d": 0.4},
    }
    src._ingest_options(MagicMock(), store, lmt=5)

    opt_510300 = store.read_options_daily(["510300.SH"]).sort_values("trade_date").iloc[-1]
    opt_588000 = store.read_options_daily(["588000.SH"]).sort_values("trade_date").iloc[-1]
    assert float(opt_510300["oi_pcr"]) == pytest.approx(0.852)
    assert str(opt_588000["trade_date"])[:10] == dts[-1]
    assert float(opt_588000["ivix"]) == pytest.approx(28.5)


def test_pareto_100_percent_partition_schema_v16_and_frontend_head_to_tail_curves(tmp_path: Path) -> None:
    """Verify Schema v16 Pareto chart displays Top 5%, Top 10%, 10%-50%, Bottom 50% (sum=100%, zero Top 1%)."""
    assert SNAPSHOT_SCHEMA_VERSION >= 16

    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "pareto_v16.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap = localize_snapshot(engine.seed_demo_and_compute(scenario="balanced", lookback_days=90).to_dict(), "zh")
    assert validate_snapshot_contract(snap) is True

    hist = snap["turnover_summary"]["history"]
    conc = snap["turnover_summary"]["concentration"]
    assert "mid10_50_conc_pct" in hist
    assert "mid10_50_conc_pct" in conc
    assert "top1_conc_pct" not in hist

    for t10, m10_50, b50 in zip(hist["top10_conc_pct"], hist["mid10_50_conc_pct"], hist["bottom50_conc_pct"]):
        if t10 is not None and m10_50 is not None and b50 is not None:
            assert (t10 + m10_50 + b50) == pytest.approx(100.0, abs=0.05)

    m107 = next(r for r in snap["modules"]["broad_market"]["readings"] if r["indicator_id"] == "M1.07")
    m107_keys = [s["key"] for s in m107["extra"]["series_list"]]
    assert m107_keys == ["top5", "top10", "mid10_50", "bottom50", "corr"]

    node_script = f"""
import {{ I18N }} from "./src/stock_monitor/web/static/js/i18n.js";
import {{ renderParetoConcentrationChart }} from "./src/stock_monitor/web/static/js/charts/concentration_chart.js";

class FakeNode {{
  constructor(tag) {{
    this.tagName = tag;
    this.className = "";
    this.classList = {{
      _s: new Set(),
      add(...xs) {{ xs.forEach((x) => this._s.add(x)); }},
      remove(...xs) {{ xs.forEach((x) => this._s.delete(x)); }},
      contains(x) {{ return this._s.has(x) || this.className.split(/\\s+/).includes(x); }},
    }};
    this.textContent = "";
    this.style = {{ setProperty(k, v) {{ this[k] = v; }} }};
    this.attrs = {{}};
    this.children = [];
    this.listeners = {{}};
  }}
  appendChild(c) {{ c.parentElement = this; this.children.push(c); return c; }}
  replaceChildren(...ns) {{ this.children = []; ns.forEach((n) => this.appendChild(n)); }}
  setAttribute(k, v) {{ this.attrs[k] = String(v); }}
  getAttribute(k) {{ return this.attrs[k] ?? null; }}
  addEventListener(ev, fn) {{ (this.listeners[ev] ||= []).push(fn); }}
  dispatch(ev, payload) {{ (this.listeners[ev] || []).forEach((fn) => fn(payload)); }}
  getBoundingClientRect() {{ return {{ left: 0, top: 0, width: 640, height: 292 }}; }}
  get clientWidth() {{ return 640; }}
  get clientHeight() {{ return 292; }}
  get offsetWidth() {{ return 220; }}
  get offsetHeight() {{ return 90; }}
  queryAll(pred, acc = []) {{
    if (pred(this)) acc.push(this);
    this.children.forEach((c) => c.queryAll && c.queryAll(pred, acc));
    return acc;
  }}
}}

globalThis.window = {{ innerWidth: 1440, innerHeight: 900 }};
globalThis.requestAnimationFrame = (cb) => {{ cb(); return 1; }};
globalThis.document = {{
  createElement: (t) => new FakeNode(t),
  createElementNS: (_ns, t) => new FakeNode(t),
}};

const snap = {json.dumps(snap)};
const host = new FakeNode("div");
renderParetoConcentrationChart(host, snap.turnover_summary, {{
  L: I18N.zh,
  lang: "zh",
  lookbackWin: 30,
  availableDates: snap.turnover_summary.history.dates,
  selectedAsOf: snap.as_of_date,
}});
const legend = host.queryAll((n) => n.className === "rrg-legend")[0];
const labels = legend.children.map((c) => c.textContent + c.children.map((x) => x.textContent).join(""));
console.log(JSON.stringify({{ labels, hdrZh: I18N.zh.hdrParetoConc, hdrEn: I18N.en.hdrParetoConc }}));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    res = json.loads(proc.stdout.strip())
    labels = res["labels"]
    assert len(labels) == 6
    assert labels[0] == "全部"
    assert "前5%" in labels[1]
    assert "前10%" in labels[2]
    assert "10%-50%" in labels[3]
    assert "后50%" in labels[4]
    assert "40D" in labels[5]
    assert all("前1%" not in lbl for lbl in labels)
    assert "10%-50%" in res["hdrZh"] and "前 1%" not in res["hdrZh"]


def test_visual_readme_svg_diagrams_exist_valid_xml_and_referenced_bilingually() -> None:
    """Verify custom SVG architecture diagrams parse cleanly and are embedded in README.md & README.en.md."""
    expected_svgs = (
        "docs/assets/architecture-overview.svg",
        "docs/assets/zero-cliff-continuity.svg",
        "docs/assets/barbell-quant-edge.svg",
    )
    readme_zh = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    readme_en = (REPO_ROOT / "README.en.md").read_text(encoding="utf-8")

    for rel_svg in expected_svgs:
        svg_path = REPO_ROOT / rel_svg
        assert svg_path.is_file(), f"Missing SVG asset: {rel_svg}"
        root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
        assert root.tag.endswith("svg"), f"Invalid SVG root tag in {rel_svg}: {root.tag}"
        assert rel_svg in readme_zh, f"{rel_svg} must be embedded in README.md"
        assert rel_svg in readme_en, f"{rel_svg} must be embedded in README.en.md"

    assert "mermaid" in readme_zh and "mermaid" in readme_en
    assert "前 1%" not in readme_zh and "Top 1%" not in readme_en
