"""TDD suite for Full-Volume Indicator Unit Remediation, Big/Small Chart Deduplication & Constituent Panels."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

import numpy as np
import pandas as pd
import pytest

from stock_monitor.catalog import INDICATORS_BY_ID, render_catalog
from stock_monitor.config import load_app_config
from stock_monitor.data.sources.live_source import LiveMarketSource
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.signals import SNAPSHOT_SCHEMA_VERSION, validate_snapshot_contract
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.i18n import localize_snapshot

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_unit_registry_and_full_snapshot_bilingual_units(tmp_path: Path) -> None:
    """Task 0 & Task 1: Canonical unit_registry enforces accurate physical units & zero raw Pinyin/English leaks."""
    from stock_monitor.domain.unit_registry import (
        UNIT_REGISTRY,
        localize_axis_unit_in_place,
        localize_unit,
        validate_unit_code,
    )

    assert validate_unit_code("USD") is True
    assert validate_unit_code("RMB/t") is True
    assert validate_unit_code("RMB/bbl") is True
    assert validate_unit_code("NON_EXISTENT_UNIT") is False
    assert localize_unit(None, "zh") == ""
    assert localize_unit("CUSTOM_RAW", "zh") == "CUSTOM_RAW"
    ax_sample = {"unit": "RMB/t"}
    localize_axis_unit_in_place(ax_sample, "zh")
    assert ax_sample["unit"] == "元/吨"
    assert localize_unit("USD", "zh") == "美元"
    assert localize_unit("RMB/t", "zh") == "元/吨"
    assert localize_unit("RMB/bbl", "zh") == "元/桶"
    assert localize_unit("RMB", "zh") == "元"
    assert localize_unit("Tn", "zh") == "万亿"
    assert localize_unit("yi", "en") == "100M"
    assert localize_unit("yi", "zh") == "亿"

    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "units.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap_raw = engine.seed_demo_and_compute(scenario="balanced", lookback_days=160).to_dict()

    snap_en = localize_snapshot(snap_raw, "en")
    snap_zh = localize_snapshot(snap_raw, "zh")

    en_by_id = {r["indicator_id"]: r for m in snap_en["modules"].values() for r in m["readings"]}
    zh_by_id = {r["indicator_id"]: r for m in snap_zh["modules"].values() for r in m["readings"]}

    # 1. M3.23: US SOXX & QQQ are ETFs in USD ($50..$1200), GFEX Silicon in RMB/t (元/吨)
    m323_en, m323_zh = en_by_id["M3.23"], zh_by_id["M3.23"]
    assert m323_en["unit"] == "USD"
    assert m323_zh["unit"] == "美元"
    assert 50.0 <= float(m323_en["raw_value"]) <= 900.0
    tr323_en = {t["key"]: t for t in m323_en["extra"]["series_list"]}
    tr323_zh = {t["key"]: t for t in m323_zh["extra"]["series_list"]}
    assert tr323_en["soxx"]["unit"] == "USD" and tr323_zh["soxx"]["unit"] == "美元"
    assert tr323_en["ndx"]["unit"] == "USD" and tr323_zh["ndx"]["unit"] == "美元"
    assert 100.0 <= float(next(v for v in reversed(tr323_en["ndx"]["values"]) if v is not None)) <= 1200.0
    assert tr323_en["si"]["unit"] == "RMB/t" and tr323_zh["si"]["unit"] == "元/吨"

    # 2. M4.28: JM & J in RMB/t (元/吨), SC in RMB/bbl (元/桶)
    m428_en, m428_zh = en_by_id["M4.28"], zh_by_id["M4.28"]
    assert m428_en["unit"] == "RMB/t"
    assert m428_zh["unit"] == "元/吨"
    tr428_en = {t["key"]: t for t in m428_en["extra"]["series_list"]}
    tr428_zh = {t["key"]: t for t in m428_zh["extra"]["series_list"]}
    assert tr428_en["jm"]["unit"] == "RMB/t" and tr428_zh["jm"]["unit"] == "元/吨"
    assert tr428_en["j"]["unit"] == "RMB/t" and tr428_zh["j"]["unit"] == "元/吨"
    assert tr428_en["sc"]["unit"] == "RMB/bbl" and tr428_zh["sc"]["unit"] == "元/桶"

    # 3. M5.33: IM/IH in x (倍), IM-IH far basis in pp, market far basis in %, 30Y TL in RMB (元)
    m533_en, m533_zh = en_by_id["M5.33"], zh_by_id["M5.33"]
    assert m533_en["unit"] == "x"
    assert m533_zh["unit"] == "倍"
    tr533_en = {t["key"]: t for t in m533_en["extra"]["series_list"]}
    tr533_zh = {t["key"]: t for t in m533_zh["extra"]["series_list"]}
    assert tr533_en["im_ih"]["unit"] == "x" and tr533_zh["im_ih"]["unit"] == "倍"
    assert tr533_en["im_ih_far_basis"]["unit"] == "pp"
    assert tr533_en["mkt_far_basis"]["unit"] == "%"
    assert tr533_en["tl30"]["unit"] == "RMB" and tr533_zh["tl30"]["unit"] == "元"

    # 4. M3.22 25D Skew in pp & M1.06 Amihud ILLIQ in %/100M (%/亿)
    tr322_en = {t["key"]: t for t in en_by_id["M3.22"]["extra"]["series_list"]}
    assert tr322_en["skew"]["unit"] == "pp"
    tr106_en = {t["key"]: t for t in en_by_id["M1.06"]["extra"]["series_list"]}
    tr106_zh = {t["key"]: t for t in zh_by_id["M1.06"]["extra"]["series_list"]}
    assert tr106_en["illiq"]["unit"] == "%/100M" and tr106_zh["illiq"]["unit"] == "%/亿"

    # 5. Companion curves match card titles (M1.08 ETF flow, M2.17 USDCNH, M3.24 dispersion, M4.27 split, M4.30 div carry)
    assert "broad_etf_flow" in {t["key"] for t in en_by_id["M1.08"]["extra"]["series_list"]}
    assert "margin_net" not in {t["key"] for t in en_by_id["M1.08"]["extra"]["series_list"]}
    assert "usdcnh" in {t["key"] for t in en_by_id["M2.17"]["extra"]["series_list"]}
    assert "dispersion" in {t["key"] for t in en_by_id["M3.24"]["extra"]["series_list"]}
    assert "stable_cyclical_spread" in {t["key"] for t in en_by_id["M4.27"]["extra"]["series_list"]}
    assert "realized_div_60d" in {t["key"] for t in en_by_id["M4.30"]["extra"]["series_list"]}

    # 6. Zero raw Pinyin 'yi' in EN and zero unlocalized 'yuan'/'ratio'/'pts'/'corr'/'sharpe'/'flag'/'beta' in ZH
    forbidden_zh = {"yuan", "ratio", "pts", "idx", "corr", "sharpe", "flag", "beta", "USD", "RMB/t", "RMB/bbl"}
    for iid, r_en in en_by_id.items():
        assert r_en["unit"] in UNIT_REGISTRY, f"{iid} raw unit {r_en['unit']} missing from UNIT_REGISTRY"
        assert r_en["unit"] != "yi", f"{iid} leaked Pinyin 'yi' in EN"
        for tr in r_en["extra"].get("series_list") or []:
            assert tr["unit"] != "yi", f"{iid}.{tr['key']} leaked Pinyin 'yi' in EN"
    for iid, r_zh in zh_by_id.items():
        assert r_zh["unit"] not in forbidden_zh, f"{iid} unlocalized ZH unit: {r_zh['unit']}"
        for tr in r_zh["extra"].get("series_list") or []:
            assert tr["unit"] not in forbidden_zh, f"{iid}.{tr['key']} unlocalized ZH unit: {tr['unit']}"

    # 7. Catalog units align with runtime canonical units & M6.B uses RMB
    assert INDICATORS_BY_ID["M6.B"].unit == "RMB"
    cat_zh = render_catalog(cfg, lang="zh")
    cat_by_id = {x["indicator_id"]: x for x in cat_zh["indicators"]}
    assert cat_by_id["M3.23"]["unit"] == "美元"
    assert cat_by_id["M4.28"]["unit"] == "元/吨"
    assert cat_by_id["M5.33"]["unit"] == "倍"


def test_big_chart_curve_migration_and_matrix_deduplication(tmp_path: Path) -> None:
    """Task 2: Top 4 big charts carry migrated 5D/60D/BroadTech/Scissors/Sharpe series & bottom matrix hides 4 duplicates."""
    from stock_monitor.domain.chart_spec import PROMOTED_HERO_PANELS

    assert PROMOTED_HERO_PANELS == {
        "M1.07": "pareto-conc-chart",
        "M1.12": "all-a-turnover-chart",
        "M3.17": "tech-turnover-chart",
        "M3.21": "rrg-chart",
        "M5.31": "scissors-chart",
    }
    assert SNAPSHOT_SCHEMA_VERSION >= 12

    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "dedup.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap = engine.seed_demo_and_compute(scenario="balanced", lookback_days=160).to_dict()
    assert validate_snapshot_contract(snap) is True

    hist = snap["turnover_summary"]["history"]
    n = len(hist["dates"])
    assert n >= 120
    for key in (
        "all_a_ma5_tn",
        "all_a_ma20_tn",
        "all_a_ma60_tn",
        "tmt_share_ma20_pct",
        "tmt_share_ma60_pct",
        "tech_ma60_yi",
    ):
        assert key in hist and len(hist[key]) == n, f"Missing or misaligned {key} in turnover_summary.history"

    promoted_found = {
        r["indicator_id"]: r["extra"].get("promoted_to_panel")
        for m in snap["modules"].values()
        for r in m["readings"]
        if r["extra"].get("promoted_to_panel")
    }
    assert promoted_found == PROMOTED_HERO_PANELS

    # Node ESM verification: multi-curve Scissors, All-A 5D/20D/60D toggles, Tech BroadShare/60D toggles, & matrix filter
    node_js = f"""
import {{ I18N }} from "./src/stock_monitor/web/static/js/i18n.js";
import {{ formatAxisTick }} from "./src/stock_monitor/web/static/js/axis_scale.js";
import {{ renderAllATurnoverChart, renderTechTurnoverChart }} from "./src/stock_monitor/web/static/js/charts/turnover_chart.js";
import {{ renderScissorsChart }} from "./src/stock_monitor/web/static/js/charts/scissors_chart.js";
import {{ filterMatrixReadings }} from "./src/stock_monitor/web/static/js/dom.js";

class FakeNode {{
  constructor(tag) {{
    this.tagName = tag;
    this.className = "";
    this.classList = {{ add() {{}}, remove() {{}}, toggle() {{}}, contains() {{ return false; }} }};
    this.textContent = "";
    this.style = {{ setProperty(k, v) {{ this[k] = v; }} }};
    this.attrs = {{}};
    this.children = [];
    this.parentElement = null;
    this.listeners = {{}};
    this.hidden = false;
  }}
  appendChild(c) {{ c.parentElement = this; this.children.push(c); return c; }}
  replaceChildren(...nodes) {{ this.children = []; nodes.forEach((n) => this.appendChild(n)); }}
  setAttribute(k, v) {{ this.attrs[k] = String(v); }}
  getAttribute(k) {{ return this.attrs[k] ?? null; }}
  addEventListener(ev, fn) {{ (this.listeners[ev] ||= []).push(fn); }}
  click() {{ (this.listeners.click || []).forEach((fn) => fn({{ stopPropagation() {{}} }})); }}
  getBoundingClientRect() {{ return {{ left: 0, top: 0, width: 640, height: 268 }}; }}
  get clientWidth() {{ return 640; }}
  get clientHeight() {{ return 268; }}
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

const snap = {json.dumps(localize_snapshot(snap, "zh"))};
const ctx = {{
  L: I18N.zh,
  lang: "zh",
  lookbackWin: 60,
  availableDates: snap.turnover_summary.history.dates,
  selectedAsOf: snap.as_of_date,
}};

const hostAllA = new FakeNode("div");
renderAllATurnoverChart(hostAllA, snap.turnover_summary, ctx);
const allAPolys = hostAllA.queryAll((n) => n.tagName === "polyline");
if (allAPolys.length < 3) throw new Error(`Expected >=3 MA polylines (5D/20D/60D) on All-A chart, got ${{allAPolys.length}}`);

const hostTech = new FakeNode("div");
renderTechTurnoverChart(hostTech, snap.turnover_summary, ctx);
const techPolys = hostTech.queryAll((n) => n.tagName === "polyline");
if (techPolys.length < 3) throw new Error(`Expected >=3 polylines (TMT%, 20D/60D MAs) on Tech chart, got ${{techPolys.length}}`);
const techLegendTexts = hostTech.queryAll((n) => n.tagName === "span").map((n) => n.textContent).join(" ");
if (techLegendTexts.includes("泛科技") || I18N.zh.hdrTechLiq.includes("泛科技") || I18N.en.hdrTechLiq.includes("Broad Tech")) {{
  throw new Error("Expected Broad Tech Share removed from Tech TMT turnover share corridor chart!");
}}

const hostSc = new FakeNode("div");
renderScissorsChart(hostSc, snap.modules.barbell, ctx);
const scPolys = hostSc.queryAll((n) => n.tagName === "polyline");
const scBtns = hostSc.queryAll((n) => n.tagName === "button");
if (scPolys.length < 3) throw new Error(`Expected >=3 curves (20D, 60D, A-Tech 20D) on #scissors-chart, got ${{scPolys.length}}`);
if (scBtns.length < 3) throw new Error(`Expected multi-curve switcher pills on #scissors-chart, got ${{scBtns.length}}`);

let visibleCount = 0;
for (const mod of Object.values(snap.modules)) {{
  const kept = filterMatrixReadings(mod.readings);
  if (kept.some((r) => ["M1.07", "M1.12", "M3.17", "M3.21", "M5.31"].includes(r.indicator_id))) {{
    throw new Error("Promoted duplicate indicator leaked into bottom matrix!");
  }}
  visibleCount += kept.length;
}}
if (visibleCount !== 44) throw new Error(`Expected exactly 44 matrix cards after promoting 5 big charts, got ${{visibleCount}}`);
if (!I18N.zh.secHeadersFmt(30).includes("20D夏普") || !I18N.en.secHeadersFmt(30).includes("20D Sharpe")) {{
  throw new Error("Expected 20D Sharpe column in sector table headers after M3.21 promotion");
}}
if (formatAxisTick(50, "100M") !== "50.0") {{
  throw new Error(`Expected 100M excluded from fused tick suffix, got ${{formatAxisTick(50, "100M")}}`);
}}
const hostEmptySc = new FakeNode("div");
renderScissorsChart(hostEmptySc, {{ readings: [{{ indicator_id: "M5.31", extra: {{ series_list: [{{ key: "a", values: [] }}, {{ key: "b", values: [] }}] }} }}] }}, ctx);
if (hostEmptySc.queryAll((n) => n.tagName === "svg").length !== 0) {{
  throw new Error("Expected empty multi-series M5.31 to safely show warmup text without broken SVG");
}}
console.log("DEDUP_AND_MIGRATION_OK");
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", node_js], cwd=REPO_ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, f"Node test failed:\n{proc.stdout}\n{proc.stderr}"
    assert "DEDUP_AND_MIGRATION_OK" in proc.stdout


def test_constituent_panels_significance_and_pairwise_corr_freshness(tmp_path: Path) -> None:
    """Task 3: Stratified constituent panels meet statistical sample floors & pairwise_corr stays fresh."""
    from stock_monitor.domain.constituent_panels import (
        BREADTH_STRATIFIED_PANEL,
        BROAD_ETF_SHARE_CODES,
        DIVIDEND_SUB_BUCKETS,
        DUAL_LISTED_AH_PAIRS,
        HK_TECH_BREADTH_CODES,
        TMT_SECTOR_BREADTH_PANEL,
        collect_all_panel_equities,
    )

    assert len(set(BREADTH_STRATIFIED_PANEL)) >= 120
    assert set(TMT_SECTOR_BREADTH_PANEL.keys()) == {"Electronics", "Computers", "Communications", "Media"}
    for sec, members in TMT_SECTOR_BREADTH_PANEL.items():
        assert len(set(members)) >= 16, f"{sec} sample too small: {len(members)}"
    assert len(set(DIVIDEND_SUB_BUCKETS["stable"])) >= 16
    assert len(set(DIVIDEND_SUB_BUCKETS["cyclical"])) >= 16
    assert set(DIVIDEND_SUB_BUCKETS["stable"]).isdisjoint(set(DIVIDEND_SUB_BUCKETS["cyclical"]))
    assert len(set(HK_TECH_BREADTH_CODES)) >= 20
    assert len(DUAL_LISTED_AH_PAIRS) >= 20
    assert len(BROAD_ETF_SHARE_CODES) >= 8

    # Verify config/universe.yaml 000922.CSI sub_bucket_map matches the 16+16 dividend panel
    cfg = load_app_config(REPO_ROOT / "config")
    div_asset = next(a for a in cfg.assets if a.symbol == "000922.CSI")
    assert len(div_asset.sub_bucket_map["stable"]) >= 16
    assert len(div_asset.sub_bucket_map["cyclical"]) >= 16
    assert set(div_asset.sub_bucket_map["stable"]) <= collect_all_panel_equities()
    assert set(div_asset.sub_bucket_map["cyclical"]) <= collect_all_panel_equities()

    # Verify backfill_full_market_breadth computes dynamic 40D pairwise_corr instead of static 0.30 fallback
    store = SQLiteStore(tmp_path / "corr_backfill.db")
    store.init_schema()
    dts = pd.bdate_range("2026-06-01", periods=65).strftime("%Y-%m-%d").tolist()
    store.upsert_index_bars(
        pd.DataFrame(
            {
                "symbol": ["000985.CSI"] * len(dts),
                "trade_date": dts,
                "open": 5000.0,
                "high": 5020.0,
                "low": 4980.0,
                "close": np.linspace(5000.0, 5300.0, len(dts)),
                "amount": 1.5e12,
            }
        )
    )
    rng = np.random.default_rng(42)
    common_mkt = rng.normal(0.001, 0.022, size=len(dts))
    mock_stocks: dict[str, pd.DataFrame] = {}
    for idx_s in range(12):
        qq = f"sh600{idx_s:03d}"
        rets = common_mkt + rng.normal(0.0, 0.004, size=len(dts))
        closes = 20.0 * np.cumprod(1.0 + rets)
        mock_stocks[qq] = pd.DataFrame(
            {
                "trade_date": dts,
                "open": closes * 0.998,
                "high": closes * 1.008,
                "low": closes * 0.992,
                "close": closes,
                "volume": 1e7,
                "amount": 2e8,
            }
        )

    src = LiveMarketSource(lookback_bars=120)
    src._fetch_all_a_realtime_snapshot = lambda _client: pd.DataFrame(  # type: ignore[method-assign]
        {
            "code": [f"600{idx_s:03d}" for idx_s in range(12)],
            "name": [f"Stock{idx_s}" for idx_s in range(12)],
        }
    )
    src.backfill_full_market_breadth(
        store,
        max_workers=2,
        _fetch_fn=lambda qq: (qq, mock_stocks.get(qq, pd.DataFrame())),
    )
    mb = store.read_market_breadth()
    assert not mb.empty
    # Zero-lookahead warmup check (unobserved day 0 stays NULL, zero .bfill() or 0.30 constant) + strong common market factor (> 0.75) post-warmup!
    assert pd.isna(mb["pairwise_corr"].iloc[0])
    assert float(mb["pairwise_corr"].iloc[-1]) > 0.75
