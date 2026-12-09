"""TDD suite for Plan A: Dual Top Liquidity Concentration Hero Charts (Pareto Top-X% & Index Cap/Board Tiers)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

import numpy as np
import pandas as pd
import pytest

from stock_monitor.config import load_app_config
from stock_monitor.data.sources.live_source import LiveMarketSource, _INDEX_QQ_CODES
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.chart_spec import PROMOTED_HERO_PANELS
from stock_monitor.domain.signals import SNAPSHOT_SCHEMA_VERSION, validate_snapshot_contract
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.i18n import localize_snapshot

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_pareto_tiers_live_cross_section_and_backfill(tmp_path: Path) -> None:
    """Verify exact Top 1% / 5% / 10% and Bottom 50% turnover concentration in live snapshot & 850D backfill."""
    for req_idx in ("000016.SH", "000300.SH", "000905.SH", "000852.SH", "399006.SZ", "000688.SH", "899050.BJ"):
        assert req_idx in _INDEX_QQ_CODES, f"Missing required benchmark index {req_idx} in _INDEX_QQ_CODES"

    # Build 100 stocks with exact deterministic turnover summing to 1,000.0 (in RMB):
    # - Rank 1 (1 stock = Top 1%): 200.0 -> 20.0%
    # - Ranks 2..5 (4 stocks): 50.0 each = 200.0 -> Top 5% = 400.0 (40.0%)
    # - Ranks 6..10 (5 stocks): 40.0 each = 200.0 -> Top 10% = 600.0 (60.0%)
    # - Ranks 11..50 (40 stocks): 8.0 each = 320.0
    # - Ranks 51..100 (50 stocks = Bottom 50%): 1.6 each = 80.0 -> Bottom 50% = 8.0%
    amts = np.array([200.0] + [50.0] * 4 + [40.0] * 5 + [8.0] * 40 + [1.6] * 50, dtype=float) * 1e8
    assert len(amts) == 100
    snap_df = pd.DataFrame(
        {
            "code": [f"60{i:04d}" for i in range(100)],
            "name": [f"Stk{i}" for i in range(100)],
            "close": 20.0,
            "prev_close": 19.8,
            "high": 20.2,
            "low": 19.7,
            "chg_pct": 1.01,
            "amount": amts,
            "pe_ttm": 18.0,
            "free_float_mv": amts * 30.0,
        }
    )
    src = LiveMarketSource(lookback_bars=120)
    live_m = src._compute_live_cross_section(snap_df)
    assert live_m["top1_conc_pct"] == pytest.approx(20.0, abs=0.02)
    assert live_m["top5_conc_pct"] == pytest.approx(40.0, abs=0.02)
    assert live_m["top10_conc_pct"] == pytest.approx(60.0, abs=0.02)
    assert live_m["bottom50_conc_pct"] == pytest.approx(8.0, abs=0.02)

    # Also verify backfill_full_market_breadth persists all 4 Pareto columns into SQLite market_breadth_daily
    store = SQLiteStore(tmp_path / "pareto_bf.db")
    store.init_schema()
    dts = ["2026-11-26", "2026-11-27", "2026-11-30"]
    store.upsert_index_bars(
        pd.DataFrame(
            {
                "symbol": ["000985.CSI"] * 3,
                "trade_date": dts,
                "open": 5000.0,
                "high": 5020.0,
                "low": 4980.0,
                "close": [5000.0, 5010.0, 5025.0],
                "amount": float(amts.sum()),
            }
        )
    )
    mock_stocks = {
        f"sh60{i:04d}": pd.DataFrame(
            {
                "trade_date": dts,
                "open": 19.9,
                "high": 20.2,
                "low": 19.8,
                "close": [20.0, 20.1, 20.2],
                "volume": 1e6,
                "amount": float(amts[i]),
            }
        )
        for i in range(100)
    }
    src._fetch_all_a_realtime_snapshot = lambda _client: snap_df[["code", "name"]].copy()  # type: ignore[method-assign]
    src.backfill_full_market_breadth(
        store,
        max_workers=2,
        _fetch_fn=lambda qq: (qq, mock_stocks.get(qq, pd.DataFrame())),
    )
    mb = store.read_market_breadth()
    assert not mb.empty
    for col, expected in (
        ("top1_conc_pct", 20.0),
        ("top5_conc_pct", 40.0),
        ("top10_conc_pct", 60.0),
        ("bottom50_conc_pct", 8.0),
    ):
        assert col in mb.columns
        assert float(mb[col].iloc[-1]) == pytest.approx(expected, abs=0.02)

    # Index 6-column kline rows lacking r[8] must yield amount=0.0 (so CSIndex fallback fires), never vol*pts*100!
    from stock_monitor.data.sources.live_breadth_backfill import _parse_qq_kline_payload

    idx_6col = _parse_qq_kline_payload(
        {"data": {"bj899050": {"day": [["2026-12-04", "1300.0", "1320.0", "1335.0", "1295.0", "5000000"]]}}},
        "bj899050",
    )
    assert float(idx_6col["amount"].iloc[0]) == 0.0


def test_liquidity_pipeline_cap_tiers_null_safe_micro_and_m107_promotion(tmp_path: Path) -> None:
    """Verify Schema v13 turnover_summary.history, 100% cap-tier identity, null-safe micro-cap, and M1.07 promotion."""
    assert SNAPSHOT_SCHEMA_VERSION >= 13
    assert PROMOTED_HERO_PANELS.get("M1.07") == "pareto-conc-chart"

    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "conc_pipe.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap = engine.seed_demo_and_compute(scenario="balanced", lookback_days=140).to_dict()
    assert validate_snapshot_contract(snap) is True

    hist = snap["turnover_summary"]["history"]
    n = len(hist["dates"])
    assert n >= 100
    req_keys = (
        "top5_conc_pct",
        "top10_conc_pct",
        "mid10_50_conc_pct",
        "bottom50_conc_pct",
        "pairwise_corr",
        "sse50_share_pct",
        "csi300_share_pct",
        "csi500_share_pct",
        "csi1000_share_pct",
        "micro_cap_share_pct",
        "chinext_share_pct",
        "star50_share_pct",
        "bse50_share_pct",
        "div_share_pct",
    )
    for k in req_keys:
        assert k in hist and len(hist[k]) == n, f"Missing or misaligned {k} in turnover_summary.history"

    # Complete 100%-partition Pareto order: 0 < bottom50 < top10, top5 < top10 < 100, and top10 + mid10_50 + bottom50 == 100
    assert 0.0 < hist["bottom50_conc_pct"][-1] < hist["top10_conc_pct"][-1]
    assert 0.0 < hist["top5_conc_pct"][-1] < hist["top10_conc_pct"][-1] < 100.0
    assert (
        hist["top10_conc_pct"][-1] + hist["mid10_50_conc_pct"][-1] + hist["bottom50_conc_pct"][-1]
    ) == pytest.approx(100.0, abs=0.05)

    # Mutually exclusive 4-tier cap sum = 100%
    tot_tier = (
        hist["csi300_share_pct"][-1]
        + hist["csi500_share_pct"][-1]
        + hist["csi1000_share_pct"][-1]
        + hist["micro_cap_share_pct"][-1]
    )
    assert tot_tier == pytest.approx(100.0, abs=0.15)
    assert 0.0 < hist["sse50_share_pct"][-1] < hist["csi300_share_pct"][-1]

    # Verify M1.07 sub_series carries top5, top10, mid10_50, bottom50, corr and promoted_to_panel == 'pareto-conc-chart'
    m107 = next(r for r in snap["modules"]["broad_market"]["readings"] if r["indicator_id"] == "M1.07")
    assert m107["extra"].get("promoted_to_panel") == "pareto-conc-chart"
    tr_keys = {t["key"] for t in m107["extra"]["series_list"]}
    assert {"top5", "top10", "mid10_50", "bottom50", "corr"} <= tr_keys

    # Null-safety guard: when 000905.SH is absent on legacy DB, micro_cap_share_pct MUST be None (never fake >50%!)
    with store._connect() as conn:
        conn.execute("DELETE FROM index_bars WHERE symbol = '000905.SH'")
    snap_missing = engine.compute_snapshot(scenario="balanced").to_dict()
    micro_missing = snap_missing["turnover_summary"]["history"]["micro_cap_share_pct"]
    assert all(v is None for v in micro_missing), f"Expected all None when 000905.SH missing, got {micro_missing[-3:]}"


def test_concentration_charts_node_esm_rendering_and_sparse_safety(tmp_path: Path) -> None:
    """Verify #pareto-conc-chart & #index-tier-chart render interactive SVG, handle sparse nulls, & leave 39 matrix cards."""
    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "conc_js.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap = localize_snapshot(engine.seed_demo_and_compute(scenario="tech_boom_crowded", lookback_days=90).to_dict(), "zh")

    node_js = f"""
import {{ I18N }} from "./src/stock_monitor/web/static/js/i18n.js";
import {{ filterMatrixReadings }} from "./src/stock_monitor/web/static/js/dom.js";
import {{ renderTechTurnoverChart }} from "./src/stock_monitor/web/static/js/charts/turnover_chart.js";
import {{ renderParetoConcentrationChart, renderIndexTierShareChart }} from "./src/stock_monitor/web/static/js/charts/concentration_chart.js";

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
  getBoundingClientRect() {{ return {{ left: 0, top: 0, width: 640, height: 290 }}; }}
  get clientWidth() {{ return 640; }}
  get clientHeight() {{ return 290; }}
  get offsetWidth() {{ return 220; }}
  get offsetHeight() {{ return 90; }}
  queryAll(pred, acc = []) {{
    if (pred(this)) acc.push(this);
    this.children.forEach((c) => c.queryAll && c.queryAll(pred, acc));
    return acc;
  }}
  allText() {{
    return this.textContent + this.children.map((c) => (c.allText ? c.allText() : "")).join(" ");
  }}
}}

globalThis.window = {{ innerWidth: 1440, innerHeight: 900 }};
globalThis.requestAnimationFrame = (cb) => {{ cb(); return 1; }};
globalThis.document = {{
  createElement: (t) => new FakeNode(t),
  createElementNS: (_ns, t) => new FakeNode(t),
}};

const snap = {json.dumps(snap)};
const ctx = {{
  L: I18N.zh,
  lang: "zh",
  lookbackWin: 30,
  availableDates: snap.turnover_summary.history.dates,
  selectedAsOf: snap.as_of_date,
}};

const hostPareto = new FakeNode("div");
renderParetoConcentrationChart(hostPareto, snap.turnover_summary, ctx);
const paretoPolys = hostPareto.queryAll((n) => n.tagName === "polyline");
if (paretoPolys.length < 5) {{
  throw new Error(`Expected >=5 polylines (Top 1%/5%/10%, Bottom 50%, Pairwise Corr) on #pareto-conc-chart, got ${{paretoPolys.length}}`);
}}

// Sparse single-point live fallback safety (e.g. legacy DB with 865 Top-5% points and 1 live 10%-50% point)
const sparseTs = JSON.parse(JSON.stringify(snap.turnover_summary));
sparseTs.history.mid10_50_conc_pct = sparseTs.history.mid10_50_conc_pct.map((v, i, a) => (i === a.length - 1 ? v : null));
sparseTs.history.top10_conc_pct = sparseTs.history.top10_conc_pct.map((v, i, a) => (i === a.length - 1 ? v : null));
const hostSparse = new FakeNode("div");
renderParetoConcentrationChart(hostSparse, sparseTs, ctx);
if (hostSparse.queryAll((n) => n.tagName === "svg").length !== 1) {{
  throw new Error("Expected sparse single-point 10%-50% to render SVG cleanly without throwing");
}}

const hostTier = new FakeNode("div");
renderIndexTierShareChart(hostTier, snap.turnover_summary, ctx);
const tierPolys = hostTier.queryAll((n) => n.tagName === "polyline");
if (tierPolys.length < 6) {{
  throw new Error(`Expected >=6 cap/board share polylines on #index-tier-chart, got ${{tierPolys.length}}`);
}}

// Empty history series degrade cleanly to WARMUP text without rendering broken SVGs
const emptyTs = {{ history: {{ dates: snap.turnover_summary.history.dates, all_a_turnover_tn: snap.turnover_summary.history.all_a_turnover_tn }} }};
const hostEmptyP = new FakeNode("div");
renderParetoConcentrationChart(hostEmptyP, emptyTs, ctx);
if (hostEmptyP.queryAll((n) => n.tagName === "svg").length !== 0 || !hostEmptyP.allText().includes(I18N.zh.signals.warmup)) {{
  throw new Error("Expected empty Pareto history to render WARMUP note cleanly");
}}
const hostEmptyT = new FakeNode("div");
renderIndexTierShareChart(hostEmptyT, emptyTs, ctx);
if (hostEmptyT.queryAll((n) => n.tagName === "svg").length !== 0 || !hostEmptyT.allText().includes(I18N.zh.signals.warmup)) {{
  throw new Error("Expected empty Index-Tier history to render WARMUP note cleanly");
}}

// Verify hovering #tech-turnover-chart does NOT repeat static '(拥挤红灯线 38.5%)' text in tooltip rows
const hostTech = new FakeNode("div");
renderTechTurnoverChart(hostTech, snap.turnover_summary, ctx);
const svgTech = hostTech.queryAll((n) => n.tagName === "svg")[0];
(svgTech.listeners.mousemove || []).forEach((fn) => fn({{ clientX: 320, clientY: 80 }}));
if (hostTech.allText().includes("拥挤红灯线 38.5%)")) {{
  throw new Error("Expected redundant static red-line value removed from Tech hover tooltip");
}}

let visibleCards = 0;
for (const mod of Object.values(snap.modules)) {{
  const kept = filterMatrixReadings(mod.readings);
  if (kept.some((r) => ["M1.07", "M1.12", "M3.17", "M3.21", "M5.31"].includes(r.indicator_id))) {{
    throw new Error("Promoted hero indicator leaked into bottom matrix!");
  }}
  visibleCards += kept.length;
}}
if (visibleCards !== 44) {{
  throw new Error(`Expected 44 orthogonal matrix cards after promoting 5 hero charts, got ${{visibleCards}}`);
}}
console.log("CONCENTRATION_CHARTS_OK");
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", node_js], cwd=REPO_ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, f"Node concentration chart test failed:\n{proc.stdout}\n{proc.stderr}"
    assert "CONCENTRATION_CHARTS_OK" in proc.stdout
