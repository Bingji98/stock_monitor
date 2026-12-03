"""TDD suite for Semantic Y-Axes, Multi-Series Switchers, Option/Master Backfill & Fullscreen Zoom Modal."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from unittest.mock import MagicMock

import pandas as pd
import pytest

from stock_monitor.catalog import INDICATORS_BY_ID
from stock_monitor.config import load_app_config
from stock_monitor.data.sources.live_source import LiveMarketSource
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.i18n import localize_snapshot


def _root() -> Path:
    return Path(__file__).resolve().parents[2]


def test_domain_chart_spec_covers_all_43_indicators_with_semantic_modes() -> None:
    """Every core indicator M1.01..M5.35 must have a declarative physical AxisSpec."""
    from stock_monitor.domain.chart_spec import INDICATOR_AXIS_SPECS, get_indicator_axis_spec

    core_ids = [k for k, v in INDICATORS_BY_ID.items() if v.category == "core_indicator"]
    assert len(core_ids) == 44
    for iid in core_ids:
        assert iid in INDICATOR_AXIS_SPECS, f"Missing AxisSpec for {iid}"
        spec = get_indicator_axis_spec(iid)
        assert spec.mode in {"zero_centered", "bounded_pct", "pivot_anchored", "level_band"}
        assert spec.min_span > 0.0

    assert get_indicator_axis_spec("M1.03").mode == "bounded_pct"
    assert get_indicator_axis_spec("M1.04").mode == "zero_centered"
    assert get_indicator_axis_spec("M1.02").mode == "pivot_anchored"
    assert get_indicator_axis_spec("M1.02").pivot == pytest.approx(1.0)
    assert get_indicator_axis_spec("M5.31").mode == "zero_centered"
    assert get_indicator_axis_spec("M5.34").mode == "pivot_anchored"
    assert get_indicator_axis_spec("M5.34").pivot == pytest.approx(50.0)


def test_options_bs_iv_inversion_and_cffex_sina_historical_backfill(tmp_path: Path) -> None:
    """Black-Scholes IV solver & historical CFFEX IO/MO + Sina 588000 backfill populate full curves."""
    import math
    from stock_monitor.data.sources.live_options_backfill import bs_option_price, solve_bs_iv_pct

    # 1. Exact Black-Scholes round-trip check for Call & Put
    c_px = bs_option_price(S=4000.0, K=4050.0, T=22.0 / 365.0, r=0.018, sigma=0.245, is_call=True)
    p_px = bs_option_price(S=1.38, K=1.35, T=18.0 / 365.0, r=0.018, sigma=0.38, is_call=False)
    assert solve_bs_iv_pct(c_px, 4000.0, 4050.0, 22.0 / 365.0, 0.018, True) == pytest.approx(24.5, abs=0.05)
    assert solve_bs_iv_pct(p_px, 1.38, 1.35, 18.0 / 365.0, 0.018, False) == pytest.approx(38.0, abs=0.05)

    # 2. Historical backfill across 65 trading days for 510300.SH (via CFFEX IO), 000852.SH (MO), and 588000.SH (Sina K-lines)
    store = SQLiteStore(tmp_path / "opt_bf.db")
    store.init_schema()
    dts = pd.bdate_range("2026-08-03", periods=65).strftime("%Y-%m-%d").tolist()

    for sym, px0 in (("000300.SH", 4000.0), ("000852.SH", 6200.0), ("000688.SH", 1380.0)):
        store.upsert_index_bars(
            pd.DataFrame(
                [
                    {
                        "symbol": sym,
                        "trade_date": d,
                        "open": px0,
                        "high": px0 * 1.01,
                        "low": px0 * 0.99,
                        "close": px0 * (1.0 + 0.001 * (i % 7)),
                        "amount": 2e11,
                    }
                    for i, d in enumerate(dts)
                ]
            )
        )

    src = LiveMarketSource(lookback_bars=80)

    def _fake_rtj_raw(_cl, dt_iso: str) -> str:
        # Active contract expiry far enough ahead: IO2612 & MO2612
        c_atm = bs_option_price(4000.0, 4000.0, 45.0 / 365.0, 0.018, 0.21, True)
        p_atm = bs_option_price(4000.0, 4000.0, 45.0 / 365.0, 0.018, 0.22, False)
        c_25 = bs_option_price(4000.0, 4250.0, 45.0 / 365.0, 0.018, 0.24, True)
        p_25 = bs_option_price(4000.0, 3750.0, 45.0 / 365.0, 0.018, 0.21, False)
        lines = [
            "合约代码,今开盘,最高价,最低价,成交量,成交金额,持仓量,持仓变化,今收盘,今结算,前结算,涨跌1,涨跌2,Delta",
            f"IO2612-C-4000,0,0,0,12000,0,18000,0,{c_atm:.2f},{c_atm:.2f},0,0,0,-",
            f"IO2612-P-4000,0,0,0,10800,0,19500,0,{p_atm:.2f},{p_atm:.2f},0,0,0,-0.49",
            f"IO2612-C-4250,0,0,0,6000,0,9000,0,{c_25:.2f},{c_25:.2f},0,0,0,0.25",
            f"IO2612-P-3750,0,0,0,5400,0,9600,0,{p_25:.2f},{p_25:.2f},0,0,0,-0.25",
            "MO2612-C-6200,0,0,0,15000,0,22000,0,180,180,0,0,0,0.50",
            "MO2612-P-6200,0,0,0,13500,0,24200,0,175,175,0,0,0,-0.50",
        ]
        return "\n".join(lines)

    src._fetch_cffex_rtj_text = _fake_rtj_raw  # type: ignore[method-assign]
    src._fetch_sse_588000_history = lambda _cl, target_dates: pd.DataFrame(  # type: ignore[method-assign]
        {
            "underlying": "588000.SH",
            "trade_date": list(target_dates),
            "ivix": [34.5 + 0.2 * (i % 5) for i in range(len(target_dates))],
            "volume_pcr": [0.88] * len(target_dates),
            "oi_pcr": [0.92] * len(target_dates),
            "skew_25d": [2.4] * len(target_dates),
        }
    )
    src._fetch_sse_options_live = lambda _cl: {}  # type: ignore[method-assign]

    src._ingest_options(MagicMock(), store, lmt=65)

    opt_df = store.read_options_daily(["510300.SH", "000852.SH", "588000.SH"])
    for und in ("510300.SH", "588000.SH"):
        sub = opt_df[opt_df["underlying"] == und].dropna(subset=["ivix", "volume_pcr", "skew_25d"])
        assert len(sub) == 65, f"{und} expected 65 option rows, got {len(sub)}"
    mo_sub = opt_df[opt_df["underlying"] == "000852.SH"].dropna(subset=["volume_pcr", "oi_pcr"])
    assert len(mo_sub) == 65


def test_all_43_indicators_have_full_curves_and_multiseries_traces_including_m215_m322_m534(tmp_path: Path) -> None:
    """Zero single-dot charts remain: M2.15, M3.22 & M5.34 all carry >=60 curve points, and composite cards expose series_list."""
    cfg = load_app_config(_root() / "config")
    store = SQLiteStore(tmp_path / "full_curves.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    eng = DashboardEngine(cfg=cfg, store=store, universe=uni)

    snap = eng.seed_demo_and_compute("balanced", lookback_days=140)
    loc = localize_snapshot(snap.to_dict(), lang="zh")

    by_id: dict[str, dict] = {}
    for mod in loc["modules"].values():
        for r in mod["readings"]:
            by_id[r["indicator_id"]] = r
            pts = len(r["extra"].get("history_values") or [])
            assert pts >= 60, f"Indicator {r['indicator_id']} still has short/single-point series ({pts} pts)!"
            assert isinstance(r["extra"].get("axis_spec"), dict), f"Missing axis_spec on {r['indicator_id']}"

    # Verify multi-series traces on key composite cards
    m103_traces = by_id["M1.03"]["extra"].get("series_list") or []
    assert [t["key"] for t in m103_traces] == ["ma20", "ma60", "ma200"]
    assert all(len(t["values"]) == len(by_id["M1.03"]["extra"]["history_dates"]) for t in m103_traces)

    m212_traces = by_id["M2.12"]["extra"].get("series_list") or []
    assert [t["key"] for t in m212_traces] == ["ivix", "oi_pcr", "pcr", "skew"]

    m322_traces = by_id["M3.22"]["extra"].get("series_list") or []
    assert [t["key"] for t in m322_traces] == ["ivix", "pcr", "skew"]
    assert m212_traces[3]["axis_spec"]["mode"] == "zero_centered"
    assert m322_traces[2]["axis_spec"]["mode"] == "zero_centered"

    m534_traces = by_id["M5.34"]["extra"].get("series_list") or []
    assert [t["key"] for t in m534_traces] == ["master", "broad", "smart", "tech", "div"]
    assert m534_traces[0]["values"][-1] == pytest.approx(float(by_id["M5.34"]["raw_value"]), abs=0.05)

    multi_cnt = sum(1 for r in by_id.values() if len(r["extra"].get("series_list") or []) >= 2)
    assert multi_cnt >= 25, f"Expected >=25 multi-series cards across Modules 1-5, got {multi_cnt}"


def test_frontend_semantic_axis_multiseries_switcher_and_fullscreen_zoom_modal() -> None:
    """Verify JS semantic Y-axis scaling, multi-series button toggling, and fullscreen zoom modal in Node ESM."""
    root = _root()
    js_dir = root / "src" / "stock_monitor" / "web" / "static" / "js"

    node_script = f"""
const rafQueue = [];
const docListeners = {{}};
globalThis.window = {{ innerWidth: 1440, innerHeight: 900 }};
globalThis.requestAnimationFrame = (cb) => {{ rafQueue.push(cb); return rafQueue.length; }};
globalThis.cancelAnimationFrame = () => {{}};

class FakeNode {{
  constructor(tag) {{
    this.tagName = tag;
    this.id = "";
    this.className = "";
    this.textContent = "";
    this.hidden = false;
    this.style = {{}};
    this.attrs = {{}};
    this.children = [];
    this.listeners = {{}};
    this.classList = {{
      _set: new Set(),
      add: (...cs) => cs.forEach((c) => this.classList._set.add(c)),
      remove: (...cs) => cs.forEach((c) => this.classList._set.delete(c)),
      toggle: (c, force) => {{
        const next = force !== undefined ? !!force : !this.classList._set.has(c);
        if (next) this.classList._set.add(c); else this.classList._set.delete(c);
        return next;
      }},
      contains: (c) => this.classList._set.has(c),
    }};
  }}
  appendChild(ch) {{ if (ch) this.children.push(ch); return ch; }}
  replaceChildren(...nodes) {{ this.children = nodes.filter(Boolean); }}
  setAttribute(k, v) {{ this.attrs[k] = String(v); }}
  getAttribute(k) {{ return this.attrs[k] ?? null; }}
  addEventListener(ev, fn) {{ (this.listeners[ev] = this.listeners[ev] || []).push(fn); }}
  removeEventListener(ev, fn) {{ this.listeners[ev] = (this.listeners[ev] || []).filter((f) => f !== fn); }}
  getBoundingClientRect() {{ return {{ left: 0, top: 0, width: 960, height: 420 }}; }}
  get offsetWidth() {{ return 260; }}
  get offsetHeight() {{ return 140; }}
  dispatch(ev, payload = {{}}) {{
    const p = {{ stopPropagation: () => {{}}, preventDefault: () => {{}}, target: this, ...payload }};
    (this.listeners[ev] || []).forEach((fn) => fn(p));
  }}
  allText() {{ return this.textContent + " " + this.children.map((c) => c.allText()).join(" "); }}
  findAllByTag(t, out = []) {{
    if (this.tagName === t) out.push(this);
    for (const c of this.children) c.findAllByTag(t, out);
    return out;
  }}
  findAllByClass(cls, out = []) {{
    const tokens = [
      ...(this.className || "").split(/\\s+/).filter(Boolean),
      ...(this.attrs.class || "").split(/\\s+/).filter(Boolean),
      ...Array.from(this.classList._set),
    ];
    if (tokens.includes(cls)) out.push(this);
    for (const c of this.children) c.findAllByClass(cls, out);
    return out;
  }}
}}

const bodyNode = new FakeNode("body");
globalThis.document = {{
  body: bodyNode,
  createElement: (t) => new FakeNode(t),
  createElementNS: (_ns, t) => new FakeNode(t),
  getElementById: (id) => {{
    const stack = [bodyNode];
    while (stack.length) {{
      const n = stack.pop();
      if (n.id === id) return n;
      stack.push(...n.children);
    }}
    return null;
  }},
  addEventListener: (ev, fn) => {{ (docListeners[ev] = docListeners[ev] || []).push(fn); }},
  dispatchDoc: (ev, payload) => {{ (docListeners[ev] || []).forEach((fn) => fn(payload)); }},
}};

const {{ computeSemanticAxis }} = await import({json.dumps((js_dir / "axis_scale.js").as_uri())});
const {{ I18N }} = await import({json.dumps((js_dir / "i18n.js").as_uri())});
const {{ renderInteractiveSparkline }} = await import({json.dumps((js_dir / "charts" / "sparkline_chart.js").as_uri())});
const {{ ensureChartModal }} = await import({json.dumps((js_dir / "chart_modal.js").as_uri())});

// 1. Semantic Y-axis rules
const axZero = computeSemanticAxis([12.0, 18.0, 26.0], {{ mode: "zero_centered", min_span: 10.0, unit: "pts" }});
if (!(axZero.min <= 0 && axZero.max >= 26.0)) throw new Error("zero_centered failed to include 0: " + JSON.stringify(axZero));

const axFlat = computeSemanticAxis([2.44, 2.45, 2.46], {{ mode: "level_band", min_span: 0.6, unit: "%" }});
if (axFlat.max - axFlat.min < 0.59) throw new Error("level_band failed min_span anti-distortion: " + JSON.stringify(axFlat));

const axPct = computeSemanticAxis([31.2, 39.6], {{ mode: "bounded_pct", min_span: 25.0, unit: "%", hard_min: 0, hard_max: 100 }});
if (axPct.min < 0 || axPct.max > 100 || axPct.max - axPct.min < 24.9) throw new Error("bounded_pct invalid: " + JSON.stringify(axPct));

// 2. Multi-series M1.03 card: 3 curves drawn together + switcher pills + zoom modal
ensureChartModal(I18N.zh);
const dates = Array.from({{ length: 30 }}, (_, i) => `2026-11-${{String((i % 28) + 1).padStart(2, "0")}}`);
const m103 = {{
  indicator_id: "M1.03",
  name: "全A多周期均线宽度矩阵",
  raw_value: 39.64,
  unit: "%",
  signal: "neutral_hold",
  extra: {{
    history_dates: dates,
    history_values: dates.map((_, i) => 20 + i * 0.6),
    axis_spec: {{ mode: "bounded_pct", min_span: 25.0, unit: "%", hard_min: 0, hard_max: 100, ref_lines: [{{ value: 15, label: "15%冰点", tone: "bull" }}, {{ value: 80, label: "80%过热", tone: "bear" }}] }},
    series_list: [
      {{ key: "ma20", label: "MA20", unit: "%", color: "#38bdf8", values: dates.map((_, i) => 20 + i * 0.6), axis_spec: {{ mode: "bounded_pct", min_span: 25, unit: "%" }} }},
      {{ key: "ma60", label: "MA60", unit: "%", color: "#f59e0b", values: dates.map((_, i) => 15 + i * 0.2), axis_spec: {{ mode: "bounded_pct", min_span: 25, unit: "%" }} }},
      {{ key: "ma200", label: "MA200", unit: "%", color: "#a78bfa", values: dates.map((_, i) => 11 + i * 0.08), axis_spec: {{ mode: "bounded_pct", min_span: 25, unit: "%" }} }},
    ],
  }},
}};
const ctx = {{ L: I18N.zh, lang: "zh", lookbackWin: 30, availableDates: dates, selectedAsOf: dates[29] }};
const cardChart = renderInteractiveSparkline(m103, m103.extra.history_values, ctx, dates);

// Data polylines in dataLayer (excluding hidden overlay activePath): check class="series-curve"
const curvesAll = cardChart.findAllByClass("series-curve");
if (curvesAll.length !== 3) throw new Error("Expected 3 curves in [All] mode on M1.03, got " + curvesAll.length);

const pills = cardChart.findAllByClass("series-pill");
if (pills.length !== 4) throw new Error("Expected 4 switcher pills [全部, MA20, MA60, MA200], got " + pills.length);

// Click MA200 pill -> isolates 1 curve!
pills[3].dispatch("click");
const curvesSolo = cardChart.findAllByClass("series-curve");
if (curvesSolo.length !== 1) throw new Error("Expected 1 curve after clicking MA200 pill, got " + curvesSolo.length);

// Click [全部] pill -> restores 3 curves!
pills[0].dispatch("click");
if (cardChart.findAllByClass("series-curve").length !== 3) throw new Error("Failed to restore 3 curves on [全部] click");

// 3. Click Zoom button -> opens Fullscreen Modal with enlarged SVG & Escape closes it
const zoomBtn = cardChart.findAllByClass("btn-chart-zoom")[0];
if (!zoomBtn) throw new Error("Missing .btn-chart-zoom on indicator chart");
zoomBtn.dispatch("click");

const modal = document.getElementById("chart-zoom-modal");
if (!modal || modal.hidden || !modal.classList.contains("open")) throw new Error("Fullscreen modal did not open");
const modalSvgs = modal.findAllByTag("svg");
if (!modalSvgs.length) throw new Error("Modal missing enlarged SVG");
const vb = modalSvgs[0].getAttribute("viewBox") || "";
const vbParts = vb.split(" ").map(Number);
const vbWidth = vbParts[2] || 0;
const vbHeight = vbParts[3] || 0;
if (vbWidth < 1280 || vbHeight < 600) throw new Error("Expected large viewport-filling SVG (>=1280x600), got " + vb);

// One-click Maximize / Fullscreen toggle inside modal
const maxBtn = modal.findAllByClass("btn-modal-max")[0];
if (!maxBtn) throw new Error("Missing .btn-modal-max one-click maximize button");
maxBtn.dispatch("click");
if (!modal.classList.contains("maximized")) throw new Error("Clicking .btn-modal-max did not activate .maximized mode");
const vbMax = (modal.findAllByTag("svg")[0].getAttribute("viewBox") || "").split(" ").map(Number);
if ((vbMax[3] || 0) <= vbHeight) throw new Error(`Expected maximized SVG height (${{vbMax[3]}}) > default modal height (${{vbHeight}})`);

document.dispatchDoc("keydown", {{ key: "Escape" }});
if (!modal.hidden) throw new Error("Escape key failed to close fullscreen modal");

// 4. Regression check: negative 25D Skew on M2.15 (hard_min=5 on primary) NEVER clips off-canvas in [All] or [Solo], and M5.34 shows all 6 tooltip rows!
const m215 = {{
  indicator_id: "M2.15",
  name: "沪深300期权隐波/PCR/偏度",
  raw_value: 19.2,
  unit: "%",
  signal: "neutral_hold",
  extra: {{
    history_dates: dates,
    history_values: dates.map((_, i) => 18 + (i % 5)),
    axis_spec: {{ mode: "level_band", min_span: 8.0, unit: "%", hard_min: 5.0 }},
    series_list: [
      {{ key: "ivix", label: "隐波iVIX", unit: "%", color: "#38bdf8", values: dates.map((_, i) => 18 + (i % 5)), axis_spec: {{ mode: "level_band", min_span: 8, unit: "%", hard_min: 5.0 }} }},
      {{ key: "pcr", label: "成交PCR", unit: "x", color: "#f59e0b", values: dates.map(() => 0.92), axis_spec: {{ mode: "pivot_anchored", pivot: 1.0, min_span: 0.4, unit: "x" }} }},
      {{ key: "skew", label: "25D偏度", unit: "%", color: "#a78bfa", values: dates.map((_, i) => -5.5 + i * 0.25), axis_spec: {{ mode: "zero_centered", pivot: 0.0, min_span: 6.0, unit: "%" }} }},
    ],
  }},
}};
const c215 = renderInteractiveSparkline(m215, m215.extra.history_values, ctx, dates);
for (const poly of c215.findAllByClass("series-curve")) {{
  const ys = (poly.getAttribute("points") || "").split(" ").map((p) => Number(p.split(",")[1]));
  if (ys.some((y) => y < 0 || y > 96)) throw new Error("M2.15 [All] clipped off-canvas: " + ys.join(","));
}}
const pills215 = c215.findAllByClass("series-pill");
pills215[3].dispatch("click"); // Solo 25D Skew
const soloPoly = c215.findAllByClass("series-curve")[0];
const soloYs = (soloPoly.getAttribute("points") || "").split(" ").map((p) => Number(p.split(",")[1]));
if (soloYs.some((y) => y < 0 || y > 96)) throw new Error("M2.15 [Solo Skew] clipped off-canvas: " + soloYs.join(","));

const m534 = {{
  indicator_id: "M5.34",
  name: "总控综合分",
  raw_value: 52.0,
  unit: "pts",
  signal: "neutral_hold",
  extra: {{
    history_dates: dates,
    history_values: dates.map(() => 52),
    axis_spec: {{ mode: "pivot_anchored", pivot: 50, min_span: 26, unit: "pts", hard_min: 0, hard_max: 100 }},
    series_list: ["总控分", "大盘分", "聪明钱分", "硬科技分", "红利分"].map((lbl, k) => ({{
      key: `s${{k}}`, label: lbl, unit: "pts", color: "#38bdf8", values: dates.map(() => 45 + k * 4),
      axis_spec: {{ mode: "pivot_anchored", pivot: 50, min_span: 26, unit: "pts" }},
    }})),
  }},
}};
const c534 = renderInteractiveSparkline(m534, m534.extra.history_values, ctx, dates);
const svg534 = c534.findAllByTag("svg")[0];
svg534.dispatch("mousemove", {{ clientX: 250, clientY: 45 }});
while (rafQueue.length) rafQueue.shift()();
const tip534 = c534.findAllByClass("chart-tooltip")[0];
if (!tip534 || !tip534.allText().includes("红利分")) throw new Error("M5.34 6th tooltip row (红利分) missing: " + (tip534 ? tip534.allText() : "no tip"));

console.log("FRONTEND_SEMANTIC_MULTISERIES_MODAL_OK");
"""
    res = subprocess.run(["node", "--input-type=module", "-e", node_script], capture_output=True, text=True)
    assert res.returncode == 0, f"Frontend ESM test failed:\n{res.stdout}\n{res.stderr}"
    assert "FRONTEND_SEMANTIC_MULTISERIES_MODAL_OK" in res.stdout


def test_strict_800_line_modular_bound_preserved() -> None:
    """Every source file under src/ must strictly obey the <= 800 line modular limit."""
    root = _root()
    oversized = []
    for p in sorted((root / "src").rglob("*")):
        if p.is_file() and p.suffix in {".py", ".js", ".css", ".html"}:
            cnt = len(p.read_text(encoding="utf-8").splitlines())
            if cnt > 800:
                oversized.append((str(p.relative_to(root)), cnt))
    assert oversized == [], f"Oversized files (>800 lines): {oversized}"
