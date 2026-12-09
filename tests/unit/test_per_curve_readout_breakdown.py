"""TDD tests for per-curve readout, 3Y percentile, window delta, and state breakdown on all indicator cards."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from stock_monitor.config import load_app_config
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.signals import SNAPSHOT_SCHEMA_VERSION
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.factors.scoring import build_indicator_reading
from stock_monitor.i18n import localize_snapshot

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_build_indicator_reading_populates_per_curve_telemetry_and_distinct_signals() -> None:
    dates = pd.bdate_range("2023-01-02", periods=320)
    # Primary curve: Top 5% concentration at ~84th pct (neutral/elevated)
    primary = pd.Series(np.linspace(35.0, 44.65, 320), index=dates)
    # Companion curve 1: Pairwise correlation spiking to 0.52 (>0.45 herding warning)
    corr_high = pd.Series(np.linspace(0.12, 0.52, 320), index=dates)
    # Companion curve 2: Low correlation at 0.09 (<=20th pct healthy alpha dispersion)
    corr_low = pd.Series(np.linspace(0.35, 0.09, 320), index=dates)

    r = build_indicator_reading(
        indicator_id="M1.07",
        name="Top 5% Turnover Concentration & Pairwise Corr",
        module="broad_market",
        series=primary,
        unit="%",
        pct_window=300,
        min_periods=30,
        signal=SignalState.NEUTRAL_HOLD,
        interpretation="Top 5% concentration 44.65%.",
        sub_series=[
            {"key": "top5", "label_zh": "前5%集中度", "label_en": "Top 5% Conc", "unit": "%", "color": "#38bdf8", "series": primary},
            {"key": "corr", "label_zh": "个股相关性", "label_en": "Pairwise Corr", "unit": "corr", "color": "#f59e0b", "series": corr_high},
            {"key": "corr_alt", "label_zh": "低相关对照", "label_en": "Low Corr", "unit": "corr", "color": "#10b981", "series": corr_low},
        ],
    )

    assert SNAPSHOT_SCHEMA_VERSION >= 8
    summaries = r.extra.get("curve_summaries")
    assert isinstance(summaries, list) and len(summaries) == 3

    s_top5, s_corr, s_low = summaries
    assert s_top5["key"] == "top5"
    assert s_top5["is_primary"] is True
    assert s_top5["raw_value"] == 44.65
    assert s_top5["percentile_3y"] is not None and s_top5["percentile_3y"] > 90.0
    assert s_top5["delta_180d"] is not None and s_top5["delta_180d"] > 0.0
    assert s_top5["signal"] == "neutral_hold"

    assert s_corr["key"] == "corr"
    assert s_corr["is_primary"] is False
    assert s_corr["raw_value"] == 0.52
    assert s_corr["percentile_3y"] is not None and s_corr["percentile_3y"] > 90.0
    assert s_corr["delta_180d"] is not None and s_corr["delta_180d"] > 0.0
    assert s_corr["signal"] == "warning"

    assert s_low["key"] == "corr_alt"
    assert s_low["signal"] == "bullish_entry"


def test_all_43_indicators_expose_localized_curve_summaries_and_clean_notes(tmp_path: Path) -> None:
    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "curves_test.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap = engine.seed_demo_and_compute("balanced", lookback_days=220).to_dict()
    snap_zh = localize_snapshot(snap, "zh")

    total = 0
    for mod in snap_zh["modules"].values():
        for r in mod["readings"]:
            total += 1
            ex = r["extra"]
            cs = ex.get("curve_summaries")
            assert isinstance(cs, list) and len(cs) >= 1, f"{r['indicator_id']} missing curve_summaries"
            slist = ex.get("series_list") or []
            if len(slist) >= 2:
                assert len(cs) == len(slist), f"{r['indicator_id']} curve_summaries count != series_list count"
            for item in cs:
                assert item.get("label"), f"{r['indicator_id']} empty curve label"
                assert item.get("signal") in {"bullish_entry", "neutral_hold", "warning", "bearish_exit", "warmup"}
                assert item.get("signal_text"), f"{r['indicator_id']} missing localized signal_text"
            # Ensure raw Python dict repr never leaks into Chinese notes/interpretation
            note = ex.get("context_note") or ""
            assert "{'Electronics'" not in note
            assert "{'Electronics'" not in r["interpretation"]
    assert total == 49

    # Verify English mode (`lang="en"`) also populates off-curve context_note parity
    snap_en = localize_snapshot(snap, "en")
    en_notes = {
        r["indicator_id"]: (r["extra"].get("context_note") or "")
        for mod in snap_en["modules"].values()
        for r in mod["readings"]
    }
    for iid in ("M2.11", "M2.12", "M2.13", "M2.14", "M2.15", "M2.16", "M3.17", "M5.34", "M5.35"):
        assert en_notes.get(iid), f"English context_note missing on {iid}"


def test_frontend_renders_named_per_curve_readout_rows_below_chart_and_in_zoom_modal() -> None:
    js_script = f"""
import {{ renderIndicatorStage, openIndicatorZoomModal }} from "{(REPO_ROOT / 'src/stock_monitor/web/static/js/charts/indicator_chart.js').as_posix()}";
import {{ renderRRGChart }} from "{(REPO_ROOT / 'src/stock_monitor/web/static/js/charts/rrg_chart.js').as_posix()}";
import {{ I18N }} from "{(REPO_ROOT / 'src/stock_monitor/web/static/js/i18n.js').as_posix()}";

class FakeClassList {{
  constructor(node) {{ this.node = node; this.set = new Set(); }}
  add(...cls) {{ cls.forEach((c) => c && this.set.add(c)); }}
  remove(...cls) {{ cls.forEach((c) => this.set.delete(c)); }}
  toggle(c, force) {{
    if (force === undefined) {{
      if (this.set.has(c)) {{ this.set.delete(c); return false; }}
      this.set.add(c); return true;
    }}
    if (force) this.set.add(c); else this.set.delete(c);
    return force;
  }}
  contains(c) {{ return this.set.has(c); }}
}}

class FakeNode {{
  constructor(tag) {{
    this.tagName = tag;
    this.className = "";
    this.id = "";
    this.textContent = "";
    this.hidden = false;
    this.style = {{}};
    this.attrs = {{}};
    this.children = [];
    this.listeners = {{}};
    this.classList = new FakeClassList(this);
  }}
  setAttribute(k, v) {{ this.attrs[k] = String(v); if (k === "id") this.id = String(v); }}
  getAttribute(k) {{ return this.attrs[k] ?? null; }}
  appendChild(ch) {{ this.children.push(ch); return ch; }}
  replaceChildren(...nodes) {{ this.children = [...nodes]; }}
  addEventListener(ev, fn) {{ (this.listeners[ev] = this.listeners[ev] || []).push(fn); }}
  click() {{ (this.listeners.click || []).forEach((fn) => fn({{ stopPropagation() {{}} }})); }}
  getBoundingClientRect() {{ return {{ left: 0, top: 0, width: 600, height: 300 }}; }}
  findAllByClass(cls) {{
    const out = [];
    const tokens = [
      ...String(this.className || "").split(/\\s+/),
      ...String(this.attrs.class || "").split(/\\s+/),
      ...Array.from(this.classList.set),
    ];
    if (tokens.includes(cls)) out.push(this);
    for (const c of this.children) out.push(...c.findAllByClass(cls));
    return out;
  }}
  fullText() {{
    return (this.textContent || "") + this.children.map((c) => c.fullText()).join(" ");
  }}
}}

const body = new FakeNode("body");
globalThis.document = {{
  body,
  fullscreenElement: null,
  createElement: (tag) => new FakeNode(tag),
  createElementNS: (_ns, tag) => new FakeNode(tag),
  getElementById: (id) => {{
    const stack = [body];
    while (stack.length) {{
      const cur = stack.pop();
      if (cur.id === id) return cur;
      stack.push(...cur.children);
    }}
    return null;
  }},
  addEventListener: () => {{}},
}};

const dates = Array.from({{ length: 40 }}, (_, i) => `2026-10-${{String((i % 28) + 1).padStart(2, "0")}}`);
const v1 = Array.from({{ length: 40 }}, (_, i) => 40 + i * 0.12);
const v2 = Array.from({{ length: 40 }}, (_, i) => 0.12 + i * 0.005);

const reading = {{
  indicator_id: "M1.07",
  name: "全A前5%成交额集中度 & 个股平均相关性",
  raw_value: 44.65,
  unit: "%",
  percentile_3y: 84.2,
  signal: "neutral_hold",
  interpretation: "",
  extra: {{
    history_dates: dates,
    history_values: v1,
    context_note: "",
    series_list: [
      {{ key: "top5", label: "前5%集中度", unit: "%", color: "#38bdf8", values: v1, raw_value: 44.65, percentile_3y: 84.2, delta_180d: 2.27, signal: "neutral_hold", signal_text: "中性均衡/顺势持有" }},
      {{ key: "corr", label: "个股相关性", unit: "corr", color: "#f59e0b", values: v2, raw_value: 0.14, percentile_3y: 41.0, delta_180d: -0.08, signal: "neutral_hold", signal_text: "中性均衡/顺势持有" }},
    ],
    curve_summaries: [
      {{ key: "top5", label: "前5%集中度", unit: "%", color: "#38bdf8", is_primary: true, raw_value: 44.65, percentile_3y: 84.2, delta_180d: 2.27, signal: "neutral_hold", signal_text: "中性均衡/顺势持有" }},
      {{ key: "corr", label: "个股相关性", unit: "corr", color: "#f59e0b", is_primary: false, raw_value: 0.14, percentile_3y: 41.0, delta_180d: -0.08, signal: "neutral_hold", signal_text: "中性均衡/顺势持有" }},
    ],
  }},
}};

const ctx = {{ L: I18N.zh, lang: "zh", lookbackWin: 180, availableDates: dates, selectedAsOf: dates[39] }};
const host = new FakeNode("div");
renderIndicatorStage(host, reading, ctx);

const rows = host.findAllByClass("ind-curve-row");
if (rows.length !== 2) throw new Error(`Expected 2 curve readout rows on card, got ${{rows.length}}`);
const row0Txt = rows[0].fullText();
const row1Txt = rows[1].fullText();
if (!row0Txt.includes("前5%集中度") || !row0Txt.includes("44.65") || !row0Txt.includes("84%") || !row0Txt.includes("中性均衡/顺势持有")) {{
  throw new Error(`Row 0 missing expected telemetry: ${{row0Txt}}`);
}}
if (!row1Txt.includes("个股相关性") || !row1Txt.includes("0.14") || !row1Txt.includes("41%") || !row1Txt.includes("中性均衡/顺势持有")) {{
  throw new Error(`Row 1 missing expected telemetry: ${{row1Txt}}`);
}}

// Also verify zoomed modal includes the per-curve readout rows
openIndicatorZoomModal(reading, ctx);
const modal = document.getElementById("chart-zoom-modal");
const modalRows = modal.findAllByClass("ind-curve-row");
if (modalRows.length !== 2) throw new Error(`Expected 2 curve readout rows in zoom modal, got ${{modalRows.length}}`);

// Verify additive & subtractive multi-curve toggle on a 3-curve chart (M1.03)
const v3 = Array.from({{ length: 40 }}, (_, i) => 12 + i * 0.1);
const m103 = {{
  indicator_id: "M1.03",
  name: "全A多周期均线宽度矩阵",
  raw_value: 34.09,
  unit: "%",
  percentile_3y: 36.0,
  signal: "neutral_hold",
  extra: {{
    history_dates: dates,
    history_values: v1,
    series_list: [
      {{ key: "ma20", label: "MA20", unit: "%", color: "#38bdf8", values: v1 }},
      {{ key: "ma60", label: "MA60", unit: "%", color: "#f59e0b", values: v2 }},
      {{ key: "ma200", label: "MA200", unit: "%", color: "#a78bfa", values: v3 }},
    ],
  }},
}};
const host3 = new FakeNode("div");
renderIndicatorStage(host3, m103, ctx);
if (host3.findAllByClass("series-curve").length !== 3) throw new Error("Expected 3 curves initially");

// 1) Click MA20 -> solo MA20 (1 curve)
host3.findAllByClass("series-pill")[1].click();
if (host3.findAllByClass("series-curve").length !== 1) throw new Error("Expected 1 curve after clicking MA20");

// 2) Click MA60 -> MA20 + MA60 overlaid (2 curves!)
host3.findAllByClass("series-pill")[2].click();
if (host3.findAllByClass("series-curve").length !== 2) throw new Error("Expected 2 overlaid curves after clicking MA60");

// 3) Click MA20 again -> removes MA20, leaving only MA60 (1 curve!)
host3.findAllByClass("series-pill")[1].click();
if (host3.findAllByClass("series-curve").length !== 1) throw new Error("Expected 1 curve after clicking MA20 again to remove it");

// 4) Click MA60 again (last active curve) -> restores all 3 curves
host3.findAllByClass("series-pill")[2].click();
if (host3.findAllByClass("series-curve").length !== 3) throw new Error("Expected 3 curves restored after removing last active curve");

// Verify RRG chart also supports additive/subtractive multi-sector selection
const rrgHost = new FakeNode("div");
const rrgSectors = [
  {{ symbol: "S1", name: "算力", rrg_quadrant: "领涨", rrg_trail_ratio: [99, 101, 103], rrg_trail_momentum: [99, 101, 102], rrg_trail_dates: dates.slice(-3), score: 72 }},
  {{ symbol: "S2", name: "半导体", rrg_quadrant: "改善", rrg_trail_ratio: [97, 98, 99], rrg_trail_momentum: [100, 101, 103], rrg_trail_dates: dates.slice(-3), score: 65 }},
  {{ symbol: "S3", name: "红利", rrg_quadrant: "落后", rrg_trail_ratio: [98, 97, 96], rrg_trail_momentum: [99, 98, 97], rrg_trail_dates: dates.slice(-3), score: 45 }},
];
const rrgCtx = {{ ...ctx, getWinRet: () => 2.5 }};
renderRRGChart(rrgHost, rrgSectors, rrgCtx);
if (rrgHost.findAllByClass("rrg-sector-trail").length !== 3) throw new Error("Expected 3 RRG trails initially");

rrgHost.findAllByClass("rrg-legend-item")[0].click(); // Solo S1
if (rrgHost.findAllByClass("rrg-sector-trail").length !== 1) throw new Error("Expected 1 RRG trail after clicking S1");

rrgHost.findAllByClass("rrg-legend-item")[1].click(); // Add S2 -> S1 + S2 overlaid!
if (rrgHost.findAllByClass("rrg-sector-trail").length !== 2) throw new Error("Expected 2 RRG trails overlaid after clicking S2");

rrgHost.findAllByClass("rrg-legend-item")[0].click(); // Click S1 again -> remove S1, leaving S2!
if (rrgHost.findAllByClass("rrg-sector-trail").length !== 1) throw new Error("Expected 1 RRG trail after removing S1");

// Regression check: overlaying 2 non-primary mixed-unit curves (M2.15 PCR [x] + Skew [%]) uses PCR's 'x' left AxisSpec
const m215 = {{
  indicator_id: "M2.15",
  name: "沪深300期权隐波/PCR/偏度",
  raw_value: 15.98,
  unit: "%",
  signal: "neutral_hold",
  extra: {{
    history_dates: dates,
    history_values: dates.map(() => 16.0),
    axis_spec: {{ mode: "level_band", min_span: 8.0, unit: "%", hard_min: 5.0 }},
    series_list: [
      {{ key: "ivix", label: "隐波iVIX", unit: "%", color: "#38bdf8", values: dates.map(() => 16.0), axis_spec: {{ mode: "level_band", min_span: 8.0, unit: "%", hard_min: 5.0 }} }},
      {{ key: "pcr", label: "成交PCR", unit: "x", color: "#f59e0b", values: dates.map((_, i) => 0.72 + (i % 4) * 0.03), axis_spec: {{ mode: "pivot_anchored", pivot: 1.0, min_span: 0.4, unit: "x" }} }},
      {{ key: "skew", label: "25D偏度", unit: "%", color: "#a78bfa", values: dates.map((_, i) => -4.0 + i * 0.1), axis_spec: {{ mode: "zero_centered", pivot: 0.0, min_span: 6.0, unit: "%" }} }},
    ],
  }},
}};
const host215 = new FakeNode("div");
renderIndicatorStage(host215, m215, ctx);
host215.findAllByClass("series-pill")[2].click(); // Solo PCR (x)
host215.findAllByClass("series-pill")[3].click(); // Overlay Skew (%) -> [PCR, Skew] without primary iVIX!
const leftTicks = host215.findAllByClass("axis-tick-label")
  .filter((n) => !n.classList.contains("axis-tick-right") && !(n.attrs.class || "").includes("axis-tick-right"))
  .map((n) => n.textContent);
if (!leftTicks.length || !leftTicks.every((t) => t.endsWith("x"))) {{
  throw new Error(`Expected left axis ticks in 'x' for PCR+Skew overlay, got ${{JSON.stringify(leftTicks)}}`);
}}

console.log(JSON.stringify({{ cardRows: rows.length, modalRows: modalRows.length, multiToggleOk: true }}));
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", js_script], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"Node test failed:\\nSTDOUT: {proc.stdout}\\nSTDERR: {proc.stderr}"
    res = json.loads(proc.stdout.strip())
    assert res["cardRows"] == 2
    assert res["modalRows"] == 2
    assert res["multiToggleOk"] is True

    # Ensure middle .ind-val-row was removed from renderModuleIndicators in main.js
    main_js = (REPO_ROOT / "src/stock_monitor/web/static/js/main.js").read_text(encoding="utf-8")
    assert "ind-val-row" not in main_js

