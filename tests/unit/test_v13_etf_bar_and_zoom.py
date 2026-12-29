"""TDD contract tests for v13: SSE 5Y ETF backfill, mutually exclusive bars, modal drag-box zoom, and English architecture guide."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_monitor.data.sqlite_store import SQLiteStore

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_v13_sse_etf_backfill_replaces_dead_eastmoney_report(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SSE archive backfill must parse TOT_VOL*1e4 accurately, skip cached dates, and never call RPT_FUND_SCALELIST."""
    from stock_monitor.data.sources.live_etf_backfill import backfill_sse_etf_shares

    store = SQLiteStore(tmp_path / "sse_etf.db")
    store.init_schema()
    # Pre-seed 2026-12-28 so incremental run skips re-fetching it
    store.upsert_etf_shares(
        pd.DataFrame(
            [
                {"symbol": sym, "trade_date": "2026-12-28", "shares": 1e9, "close": 3.0}
                for sym in ("510050.SH", "510300.SH", "510310.SH", "510500.SH", "512100.SH", "588000.SH")
            ]
        )
    )

    hit_urls: list[str] = []

    class _FakeResp:
        def __init__(self, payload: dict) -> None:
            self._p = payload
            self.status_code = 200

        def json(self) -> dict:
            return self._p

        def raise_for_status(self) -> None:
            return None

    def _fake_get(url: str, **_kwargs):  # type: ignore[no-untyped-def]
        hit_urls.append(url)
        if "STAT_DATE=2026-12-25" in url:
            return _FakeResp(
                {
                    "result": [
                        {"STAT_DATE": "2026-12-25", "SEC_CODE": "510300", "TOT_VOL": "6800000.5"},
                        {"STAT_DATE": "2026-12-25", "SEC_CODE": "588000", "TOT_VOL": "10700000.0"},
                    ]
                }
            )
        if "STAT_DATE=2026-12-29" in url:
            return _FakeResp(
                {
                    "result": [
                        {"STAT_DATE": "2026-12-29", "SEC_CODE": "510300", "TOT_VOL": "6815028.77"},
                        {"STAT_DATE": "2026-12-29", "SEC_CODE": "588000", "TOT_VOL": "10789466.82"},
                    ]
                }
            )
        return _FakeResp({"result": []})

    class _FakeClient:
        def get(self, url: str, **kwargs):  # type: ignore[no-untyped-def]
            return _fake_get(url, **kwargs)

    close_map = {
        "510300.SH": {"2026-12-25": 3.95, "2026-12-29": 3.988},
        "588000.SH": {"2026-12-25": 1.25, "2026-12-29": 1.289},
    }
    inserted = backfill_sse_etf_shares(
        _FakeClient(),  # type: ignore[arg-type]
        store,
        dates=["2026-12-25", "2026-12-28", "2026-12-29"],
        raw_close_map=close_map,
        max_workers=2,
    )
    assert inserted == 4
    assert not any("RPT_FUND_SCALELIST" in u for u in hit_urls)
    assert not any("STAT_DATE=2026-12-28" in u for u in hit_urls), "Cached date should be skipped"

    df = store.read_etf_shares(["510300.SH", "588000.SH"])
    r300 = df[(df["symbol"] == "510300.SH") & (df["trade_date"].dt.strftime("%Y-%m-%d") == "2026-12-29")].iloc[0]
    assert float(r300["shares"]) == pytest.approx(68_150_287_700.0)
    assert float(r300["close"]) == pytest.approx(3.988)

    macro_src = (REPO_ROOT / "src/stock_monitor/data/sources/live_macro_sector_sync.py").read_text(encoding="utf-8")
    assert "RPT_FUND_SCALELIST" not in macro_src
    assert "pageSize=72" in macro_src


def test_v13_etf_flow_split_guard_preserves_rescue_surges_and_masks_consolidations() -> None:
    """Inverse-price split guard must preserve genuine >=25% creation surges while masking 2-for-1 unit consolidations."""
    from stock_monitor.data.sources.live_etf_backfill import compute_broad_etf_net_flow_series

    df = pd.DataFrame(
        [
            # Genuine Feb 2024 rescue creation surge (+132.8% shares, -6.1% normal close move) -> MUST be preserved!
            {"symbol": "512100.SH", "trade_date": "2024-02-02", "shares": 3_000_000_000.0, "close": 1.849},
            {"symbol": "512100.SH", "trade_date": "2024-02-05", "shares": 6_984_000_000.0, "close": 1.737},
            {"symbol": "512100.SH", "trade_date": "2024-02-06", "shares": 7_100_000_000.0, "close": 1.855},
            # True 2-for-1 unit consolidation (-48.8% shares on t, +100.9% close jump on t+1) -> MUST be masked!
            {"symbol": "510310.SH", "trade_date": "2024-09-19", "shares": 120_000_000_000.0, "close": 1.597},
            {"symbol": "510310.SH", "trade_date": "2024-09-20", "shares": 61_440_000_000.0, "close": 1.599},
            {"symbol": "510310.SH", "trade_date": "2024-09-23", "shares": 61_440_000_000.0, "close": 3.213},
        ]
    )
    idx = pd.Index(["2024-02-02", "2024-02-05", "2024-02-06", "2024-09-19", "2024-09-20", "2024-09-23"])
    flow = compute_broad_etf_net_flow_series(df, idx)
    # 2024-02-05 rescue surge preserved (~ +69.2 yi)
    assert pd.notna(flow.loc["2024-02-05"]) and float(flow.loc["2024-02-05"]) > 60.0
    # 2024-09-20 2-for-1 consolidation masked (NaN, NOT -936 yi!)
    assert pd.isna(flow.loc["2024-09-20"])


def test_v13_incremental_margin_sync_backfills_null_etf_flow() -> None:
    """live_margin_sync must not overwrite freshly computed broad_etf_net_flow_yi with stale NULLs on incremental sync."""
    src = (REPO_ROOT / "src/stock_monitor/data/sources/live_margin_sync.py").read_text(encoding="utf-8")
    assert "etf_unrev = overlap if is_incremental" not in src
    assert "etf_flow_s = etf_flow_s.combine_first(" in src


def test_v13_m115_explicit_per_series_render_as_contract() -> None:
    """M1.15 must tag all 4 flow series as render_as='net_bar' and roll20_net as render_as='line'."""
    src = (REPO_ROOT / "src/stock_monitor/modules/_monetary_indicators.py").read_text(encoding="utf-8")
    assert '"key": "total_net"' in src and '"render_as": "net_bar"' in src
    assert '"key": "roll20_net"' in src and '"render_as": "line"' in src
    for k in ("total_net", "omo_net", "outright_net", "mlf_net"):
        m = re.search(rf'"key": "{k}".*?"render_as": "(\w+)"', src)
        assert m is not None and m.group(1) == "net_bar", f"{k} must declare render_as='net_bar'"
    m_line = re.search(r'"key": "roll20_net".*?"render_as": "(\w+)"', src)
    assert m_line is not None and m_line.group(1) == "line", "roll20_net must declare render_as='line'"

    # End-to-end propagation check through build_indicator_reading()
    from stock_monitor.config import load_app_config
    from stock_monitor.domain.enums import SignalState
    from stock_monitor.factors.scoring import build_indicator_reading

    cfg = load_app_config(REPO_ROOT / "config")
    idx = pd.bdate_range("2026-10-01", periods=30)
    s = pd.Series(np.linspace(-100.0, 100.0, 30), index=idx)
    r = build_indicator_reading(
        indicator_id="M1.15",
        name="PBOC Net",
        module="broad_market",
        series=s,
        unit="100M",
        pct_window=20,
        min_periods=5,
        signal=SignalState.NEUTRAL_HOLD,
        interpretation="test",
        sub_series=[
            {"key": "total_net", "label_en": "Total", "unit": "100M", "color": "#38bdf8", "series": s, "render_as": "net_bar"},
            {"key": "roll20_net", "label_en": "20D", "unit": "Tn", "color": "#f59e0b", "series": s / 1000.0, "render_as": "line"},
        ],
        cfg=cfg,
    )
    by_k = {item["key"]: item.get("render_as") for item in r.extra["series_list"]}
    assert by_k == {"total_net": "net_bar", "roll20_net": "line"}


def test_v13_js_bar_mutual_exclusion_and_drag_zoom_slice() -> None:
    """Verify mutual-exclusion bar selection rules and date-range zoom slicing directly via Node ESM."""
    js_ind = (REPO_ROOT / "src/stock_monitor/web/static/js/charts/indicator_chart.js").resolve()
    js_zoom = (REPO_ROOT / "src/stock_monitor/web/static/js/charts/zoom_brush.js").resolve()
    assert js_zoom.exists(), "zoom_brush.js must exist"

    script = f"""
import assert from "node:assert/strict";
import {{ sliceDateRange }} from "{js_zoom.as_uri()}";
import {{
  getDefaultVisibleKeys,
  toggleTraceWithBarExclusion,
}} from "{js_ind.as_uri()}";

const traces = [
  {{ key: "total_net", rawSource: {{ render_as: "net_bar" }} }},
  {{ key: "roll20_net", rawSource: {{ render_as: "line" }} }},
  {{ key: "omo_net", rawSource: {{ render_as: "net_bar" }} }},
  {{ key: "outright_net", rawSource: {{ render_as: "net_bar" }} }},
  {{ key: "mlf_net", rawSource: {{ render_as: "net_bar" }} }},
];

// Default view keeps ONLY the primary bar + companion lines (never stacks bars as lines!)
const def = getDefaultVisibleKeys(traces);
assert.deepEqual([...def].sort(), ["roll20_net", "total_net"]);

// Clicking another bar replaces the active bar while preserving line overlay
let s1 = toggleTraceWithBarExclusion(def, "omo_net", traces);
assert.deepEqual([...s1].sort(), ["omo_net", "roll20_net"]);

// Clicking a third bar replaces omo_net (strict mutual exclusion)
let s2 = toggleTraceWithBarExclusion(s1, "mlf_net", traces);
assert.deepEqual([...s2].sort(), ["mlf_net", "roll20_net"]);

// Removing the bar leaves roll20_net alone as a line
let s3 = toggleTraceWithBarExclusion(s2, "mlf_net", traces);
assert.deepEqual([...s3], ["roll20_net"]);

// Adding a bar back when only line is active keeps line + adds that single bar
let s4 = toggleTraceWithBarExclusion(s3, "outright_net", traces);
assert.deepEqual([...s4].sort(), ["outright_net", "roll20_net"]);

// Date-range zoom slicing
const dates = ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05", "2024-01-08"];
assert.deepEqual(sliceDateRange(dates, {{ startDate: "2024-01-03", endDate: "2024-01-05" }}), {{ startIdx: 1, endIdx: 3 }});
assert.equal(sliceDateRange(dates, null), null);
assert.equal(sliceDateRange(dates, {{ startDate: "2024-01-05", endDate: "2024-01-05" }}), null);
assert.deepEqual(sliceDateRange(dates, {{ startDate: "2024-01-08", endDate: "2024-01-03" }}), {{ startIdx: 1, endIdx: 4 }});
console.log("NODE_V13_OK");
"""
    r = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0 and "NODE_V13_OK" in r.stdout, f"Node test failed:\nSTDOUT: {r.stdout}\nSTDERR: {r.stderr}"


def test_v13_english_architecture_guide_html_and_route(tmp_path: Path) -> None:
    """docs/architecture_guide.html must be 100% English, offline self-contained, and served at /architecture."""
    guide = REPO_ROOT / "docs/architecture_guide.html"
    assert guide.exists(), "docs/architecture_guide.html must exist"
    html = guide.read_text(encoding="utf-8")
    # Strict English-only check (no CJK unified ideographs)
    assert re.search(r"[\u4e00-\u9fff]", html) is None, "architecture_guide.html must be 100% English"
    # Offline self-contained (no external CDN scripts/stylesheets)
    assert "https://cdn" not in html.lower() and "googleapis.com" not in html.lower()
    for pkg in ("domain", "operators", "catalog", "data", "modules", "engine", "web", "cli"):
        assert pkg in html
    assert "Over-Design" in html or "over-design" in html.lower()
    assert "Boundary" in html and "checklist" in html.lower()

    app_src = (REPO_ROOT / "src/stock_monitor/web/app.py").read_text(encoding="utf-8")
    assert '"/architecture"' in app_src

    from starlette.testclient import TestClient
    from stock_monitor.web.app import create_app

    client = TestClient(create_app(config_dir=REPO_ROOT / "config", db_path=tmp_path / "arch_test.db", default_mode="demo"))
    resp = client.get("/architecture")
    assert resp.status_code == 200
    assert "stock_monitor" in resp.text and "Module Boundary" in resp.text


def test_v13_dom_m115_bar_exclusivity_and_modal_brush_zoom_reset() -> None:
    """Verify full DOM rendering for M1.15 mutual-exclusion bars and modal brush zoom + 30D button reset."""
    js_dir = (REPO_ROOT / "src/stock_monitor/web/static/js").resolve()
    script = f"""
import assert from "node:assert/strict";

class FakeClassList {{
  constructor(el) {{ this.el = el; this.set = new Set(); }}
  add(...cs) {{ cs.forEach((c) => c && this.set.add(c)); this.el.className = [...this.set].join(" "); }}
  remove(...cs) {{ cs.forEach((c) => this.set.delete(c)); this.el.className = [...this.set].join(" "); }}
  toggle(c, force) {{ if (force === undefined) {{ if (this.set.has(c)) this.set.delete(c); else this.set.add(c); }} else if (force) this.set.add(c); else this.set.delete(c); }}
  contains(c) {{ return this.set.has(c); }}
}}
class FakeEl {{
  constructor(tag) {{
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.attrs = {{}};
    this.style = {{}};
    this.listeners = {{}};
    this.classList = new FakeClassList(this);
    this._className = "";
    this.textContent = "";
    this.hidden = false;
    this.clientWidth = 1200;
    this.clientHeight = 700;
  }}
  set className(v) {{ this._className = String(v || ""); this.classList.set = new Set(this._className.split(/\\s+/).filter(Boolean)); }}
  get className() {{ return this._className; }}
  appendChild(c) {{ this.children.push(c); return c; }}
  replaceChildren(...cs) {{ this.children = [...cs]; }}
  setAttribute(k, v) {{ this.attrs[k] = String(v); }}
  getAttribute(k) {{ return this.attrs[k]; }}
  addEventListener(ev, fn) {{ (this.listeners[ev] ||= []).push(fn); }}
  removeEventListener(ev, fn) {{ if (this.listeners[ev]) this.listeners[ev] = this.listeners[ev].filter((f) => f !== fn); }}
  getBoundingClientRect() {{ return {{ left: 0, top: 0, width: 1200, height: 600 }}; }}
  click() {{ (this.listeners.click || []).forEach((fn) => fn({{ stopPropagation() {{}}, preventDefault() {{}} }})); }}
  findAll(pred, out = []) {{
    if (pred(this)) out.push(this);
    this.children.forEach((c) => c.findAll && c.findAll(pred, out));
    return out;
  }}
}}
const byId = new Map();
globalThis.document = {{
  body: new FakeEl("body"),
  createElement: (t) => new FakeEl(t),
  createElementNS: (_ns, t) => new FakeEl(t),
  getElementById: (id) => byId.get(id) || null,
  addEventListener: () => {{}},
}};
const origAppend = FakeEl.prototype.appendChild;
FakeEl.prototype.appendChild = function (c) {{
  if (c && c.id) byId.set(c.id, c);
  return origAppend.call(this, c);
}};
globalThis.window = {{ innerWidth: 1440, innerHeight: 900, addEventListener: () => {{}} }};
globalThis.requestAnimationFrame = (fn) => {{ fn(); return 0; }};
globalThis.cancelAnimationFrame = () => {{}};

const {{ renderIndicatorStage, openIndicatorZoomModal }} = await import("{js_dir.as_uri()}/charts/indicator_chart.js");
const dates = Array.from({{ length: 40 }}, (_, i) => `2026-10-${{String(i + 1).padStart(2, "0")}}`);
const mkArr = (base) => dates.map((_, i) => (i === 25 ? 1400 : base + (i % 5 - 2) * 100));
const reading = {{
  indicator_id: "M1.15",
  name: "PBOC Open Market Net Liquidity",
  unit: "100M",
  signal: "neutral_hold",
  raw_value: 250,
  percentile_3y: 55,
  extra: {{
    chart_style: "net_bar",
    history_dates: dates,
    history_values: mkArr(100),
    axis_spec: {{ mode: "zero_centered", unit: "100M", min_span: 1500, pivot: 0, ref_lines: [] }},
    series_list: [
      {{ key: "total_net", label: "Total Net", unit: "100M", color: "#38bdf8", values: mkArr(100), render_as: "net_bar" }},
      {{ key: "roll20_net", label: "20D Cum", unit: "Tn", color: "#f59e0b", values: dates.map((_, i) => (i === 25 ? -0.35 : 0.1 + i * 0.01)), render_as: "line", axis_spec: {{ mode: "zero_centered", unit: "Tn", min_span: 0.35, pivot: 0, ref_lines: [] }} }},
      {{ key: "omo_net", label: "OMO Net", unit: "100M", color: "#10b981", values: mkArr(50), render_as: "net_bar" }},
      {{ key: "outright_net", label: "Outright", unit: "100M", color: "#a78bfa", values: mkArr(20), render_as: "net_bar" }},
      {{ key: "mlf_net", label: "MLF Net", unit: "100M", color: "#fb7185", values: mkArr(10), render_as: "net_bar" }},
    ],
  }},
}};
const ctx = {{ L: {{ seriesAll: "All", winOptions: {{ 7: "7D", 30: "30D", 1250: "5Y" }}, zoomReset: "Reset Zoom" }}, lookbackWin: 30, availableDates: dates, selectedAsOf: dates[dates.length - 1] }};

const host = new FakeEl("div");
renderIndicatorStage(host, reading, ctx, {{ expanded: false }});
assert.equal(host.findAll((e) => e.attrs && e.attrs.class === "net-flow-bar").length, 30);
assert.equal(host.findAll((e) => e.attrs && e.attrs.class === "series-curve").length, 1);

// Hovering right over the positive bar at sliced idx 15 (orig idx 25: total_net=+1400 top, roll20_net=-0.35 bottom)
// MUST keep activePath hidden; hovering bottom MUST highlight the line!
const compactSvg = host.findAll((e) => e.tagName === "SVG")[0];
const activePolys = compactSvg.findAll((e) => e.tagName === "POLYLINE" && e.attrs && e.attrs["stroke-width"] === "3.8");
assert.equal(activePolys.length, 1);
const hiBar = host.findAll((e) => e.attrs && e.attrs.class === "net-flow-bar")[15];
const barXClient = ((Number(hiBar.attrs.x) + Number(hiBar.attrs.width) / 2) / 380) * 1200;
const barYClient = (Number(hiBar.attrs.y) / 96) * 600;
(compactSvg.listeners.mousemove || []).forEach((fn) => fn({{ clientX: barXClient, clientY: barYClient }}));
assert.equal(activePolys[0].style.display, "none", "Hovering net_bar must NEVER reveal activePath polyline!");
(compactSvg.listeners.mousemove || []).forEach((fn) => fn({{ clientX: barXClient, clientY: 560 }}));
assert.equal(activePolys[0].style.display, "", "Hovering roll20_net line SHOULD reveal activePath highlight!");

const omoPill = host.findAll((e) => e.tagName === "BUTTON" && e.findAll((c) => c.textContent === "OMO Net").length > 0)[0];
omoPill.click();
assert.equal(host.findAll((e) => e.attrs && e.attrs.class === "net-flow-bar").length, 30);
assert.equal(host.findAll((e) => e.attrs && e.attrs.class === "series-curve").length, 1);

host.findAll((e) => e.tagName === "BUTTON" && e.findAll((c) => c.textContent === "OMO Net").length > 0)[0].click();
assert.equal(host.findAll((e) => e.attrs && e.attrs.class === "net-flow-bar").length, 0);
assert.equal(host.findAll((e) => e.attrs && e.attrs.class === "series-curve").length, 1);

openIndicatorZoomModal(reading, ctx);
const modal = document.getElementById("chart-zoom-modal");
modal.findAll((e) => e.tagName === "BUTTON" && e.textContent === "All")[0].click();
const svg = modal.findAll((e) => e.tagName === "SVG")[0];
(svg.listeners.pointerdown || []).forEach((fn) => fn({{ button: 0, pointerType: "mouse", pointerId: 1, clientX: 250 }}));
(svg.listeners.pointermove || []).forEach((fn) => fn({{ pointerId: 1, clientX: 650 }}));
(svg.listeners.pointerup || []).forEach((fn) => fn({{ pointerId: 1, clientX: 650 }}));
const resetBtn = modal.findAll((e) => e.classList && e.classList.contains("btn-zoom-reset"))[0];
assert.ok(resetBtn && !resetBtn.hidden);
const zoomedCount = modal.findAll((e) => e.attrs && e.attrs.class === "net-flow-bar").length;
assert.ok(zoomedCount >= 2 && zoomedCount < 30);

modal.findAll((e) => e.tagName === "BUTTON" && e.textContent === "30D")[0].click();
assert.ok(resetBtn.hidden);
assert.equal(modal.findAll((e) => e.attrs && e.attrs.class === "net-flow-bar").length, 30);
console.log("DOM_V13_PASS");
"""
    r = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0 and "DOM_V13_PASS" in r.stdout, f"Node DOM test failed:\n{r.stdout}\n{r.stderr}"

