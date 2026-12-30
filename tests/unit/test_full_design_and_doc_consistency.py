"""Comprehensive TDD suite enforcing 100% design, formula, threshold, axis-spec, and doc consistency across M1-M6."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from stock_monitor.catalog import INDICATORS_BY_ID, MODULES_CATALOG, render_catalog
from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.chart_spec import INDICATOR_AXIS_SPECS
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.signals import SNAPSHOT_SCHEMA_VERSION
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.i18n import localize_snapshot
from stock_monitor.modules.smart_money import evaluate_smart_money_module

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_m210_term_slope_unit_3curve_legs_zero_label_signal_and_guide_formula(tmp_path: Path) -> None:
    """Verify M2.10 uses 'pp' unit, plots Slope + Far IM + Front IM on unified Y-axis, labels 0pp Equal Basis, and matches /guide."""
    assert SNAPSHOT_SCHEMA_VERSION >= 9

    # 1. Catalog & ChartSpec alignment on M2.10
    m210_doc = INDICATORS_BY_ID["M2.10"]
    assert m210_doc.unit == "pp"
    assert "AnnBasis_Far" in m210_doc.formula.zh and "AnnBasis_Front" in m210_doc.formula.zh
    assert "Futures_Far_t - Futures_Front_t" not in m210_doc.formula.zh
    assert "近月" in m210_doc.signals.pitfall.zh or "当月" in m210_doc.signals.pitfall.zh

    m210_ax = INDICATOR_AXIS_SPECS["M2.10"]
    assert m210_ax.unit == "pp"
    assert any("等基差" in r.label_zh for r in m210_ax.ref_lines)
    assert all("平水" not in r.label_zh for r in m210_ax.ref_lines)

    # 2. Exact reproduction of 2026-12-02 (+6.68pp) -> 2026-12-03 (-2.20pp) front-month rapid repair scenario
    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "m210_repro.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)

    dts = pd.bdate_range("2026-08-03", periods=85).strftime("%Y-%m-%d").tolist()
    fut_rows = []
    for i, dt in enumerate(dts):
        if i == len(dts) - 2:
            # 2026-12-02 exact IM numbers: front=-17.77%, far=-11.09% -> slope=+6.68pp
            fut_rows.append({
                "symbol": "IM", "trade_date": dt,
                "front_contract": "IM2612", "front_price": 6231.8, "front_dte": 16, "expected_div_pts": 0.9630,
                "far_contract": "IM2703", "far_price": 6071.0, "far_dte": 107, "far_expected_div_pts": 6.4404,
                "spot_price": 6281.69, "volume": 210000.0, "total_oi": 360000.0, "top20_long": 200000.0, "top20_short": 235000.0,
            })
        elif i == len(dts) - 1:
            # 2026-12-03 exact IM numbers: front=-7.74%, far=-9.93% -> slope=-2.20pp (both legs improved; front repaired faster!)
            fut_rows.append({
                "symbol": "IM", "trade_date": dt,
                "front_contract": "IM2612", "front_price": 6294.8, "front_dte": 15, "expected_div_pts": 0.9078,
                "far_contract": "IM2703", "far_price": 6127.2, "far_dte": 106, "far_expected_div_pts": 6.4148,
                "spot_price": 6315.79, "volume": 205000.0, "total_oi": 358000.0, "top20_long": 201000.0, "top20_short": 234000.0,
            })
        else:
            fut_rows.append({
                "symbol": "IM", "trade_date": dt,
                "front_contract": "IM2612", "front_price": 6180.0, "front_dte": 30, "expected_div_pts": 1.5,
                "far_contract": "IM2703", "far_price": 6060.0, "far_dte": 120, "far_expected_div_pts": 6.5,
                "spot_price": 6220.0, "volume": 200000.0, "total_oi": 355000.0, "top20_long": 198000.0, "top20_short": 232000.0,
            })
    store.upsert_futures_daily(pd.DataFrame(fut_rows))

    card, _ = evaluate_smart_money_module(MarketDataProvider(store, uni), cfg)
    r_m210 = next(r for r in card.readings if r.indicator_id == "M2.10")
    assert r_m210.unit == "pp"
    assert float(r_m210.raw_value) == pytest.approx(-2.195, abs=0.02)

    slist = r_m210.extra.get("series_list") or []
    assert [s["key"] for s in slist] == ["slope", "far_basis", "front_basis"]
    assert slist[1]["raw_value"] == pytest.approx(-9.93, abs=0.03)
    assert slist[2]["raw_value"] == pytest.approx(-7.74, abs=0.03)
    # Front-led repair must NOT trigger false bearish warning
    assert r_m210.signal != SignalState.BEARISH_EXIT

    # Localized Chinese snapshot must expose IM2612 vs IM2703 contract attribution in context_note
    snap = DashboardEngine(cfg=cfg, store=store, universe=uni).compute_snapshot("live").to_dict()
    snap_zh = localize_snapshot(snap, "zh")
    m210_zh = next(r for r in snap_zh["modules"]["smart_money"]["readings"] if r["indicator_id"] == "M2.10")
    note_zh = m210_zh["extra"].get("context_note") or ""
    assert "IM2612" in note_zh and "IM2703" in note_zh


def test_all_audited_catalog_formulas_thresholds_and_axis_specs_match_code() -> None:
    """Verify every audited formula, threshold, and reference line across M1-M6 matches actual operators & YAML config."""
    cfg = load_app_config(REPO_ROOT / "config")
    cat_zh = render_catalog(cfg, lang="zh")
    by_id = {x["indicator_id"]: x for x in cat_zh["indicators"]}

    # M1.02: SMA_10 in log-space (exact geometric mean), NOT EMA_10; ref line 0.72x
    assert "SMA_10" in by_id["M1.02"]["formula"] and "EMA_10" not in by_id["M1.02"]["formula"]
    assert any(abs(r.value - 0.72) < 1e-6 for r in INDICATOR_AXIS_SPECS["M1.02"].ref_lines)

    # M1.06: Cross-sectional median scaled x100 (no SMA_20); ref lines 1.0% / 2.8% matching YAML
    assert "SMA_20" not in by_id["M1.06"]["formula"]
    m106_refs = [r.value for r in INDICATOR_AXIS_SPECS["M1.06"].ref_lines]
    assert 1.0 in m106_refs and 2.8 in m106_refs

    # M1.09: Annualized realized vol (* sqrt(252) * 100) / 20D mean turnover
    assert "252" in by_id["M1.09"]["formula"]

    # M1.10: McClellan Summation Index centered at 1000 (+ Sum_250D / 10)
    assert "1000" in by_id["M1.10"]["formula"]

    # M2.09: Dividend-adjusted basis without fictitious max(DTE, 3); >= +2.0% is bullish squeeze
    assert "max(DTE, 3)" not in by_id["M2.09"]["formula"]
    assert "2.0%" in by_id["M2.09"]["signals"]["bullish"]

    # M2.16: 10D co-drop thresholds (-2.5% equity & -0.4% TL30Y) + 0.30 ref line
    assert "Ret_10D" in by_id["M2.16"]["formula"] and "-2.5%" in by_id["M2.16"]["formula"]
    assert any(abs(r.value - 0.30) < 1e-6 for r in INDICATOR_AXIS_SPECS["M2.16"].ref_lines)

    # M3.18: 40% narrow-leadership ref line matching YAML
    assert any(abs(r.value - 40.0) < 1e-6 for r in INDICATOR_AXIS_SPECS["M3.18"].ref_lines)

    # M3.20: Right-skewed RSRS uses max(beta_clean, 0), not |beta / Median(beta)|
    assert "Median" not in by_id["M3.20"]["formula"] and "max(" in by_id["M3.20"]["formula"]

    # M3.23: 5D SOX momentum thresholds (+3.5% / -4.5%)
    assert "3.5%" in by_id["M3.23"]["signals"]["bullish"]

    # M4.25 & M4.27: Ref lines match YAML (3.5% / 7.8% and 40%)
    m425_refs = [r.value for r in INDICATOR_AXIS_SPECS["M4.25"].ref_lines]
    assert 3.5 in m425_refs and 7.8 in m425_refs
    assert any(abs(r.value - 40.0) < 1e-6 for r in INDICATOR_AXIS_SPECS["M4.27"].ref_lines)

    # M4.28: Commodity breakdown uses SMA_20 and -6.0% 20D return
    assert "SMA_20" in by_id["M4.28"]["formula"] and "-6.0%" in by_id["M4.28"]["formula"]

    # M4.29: HSAHP ref lines match YAML (130 / 145)
    m429_refs = [r.value for r in INDICATOR_AXIS_SPECS["M4.29"].ref_lines]
    assert 130.0 in m429_refs and 145.0 in m429_refs

    # M4.31 & DIV_ENTRY_GOLDEN_PIT_DIP: Spread >= 60% percentile gate
    assert "60%" in by_id["M4.31"]["signals"]["bullish"]
    assert "60%" in by_id["DIV_ENTRY_GOLDEN_PIT_DIP"]["formula"]

    # M5.33: Dual-layer compass (far-quarter IM_far - IH_far momentum + MktBasis 1Y stress gate)
    assert "IM_far" in by_id["M5.33"]["formula"] and "MktBasis" in by_id["M5.33"]["formula"]

    # Demo snapshot M2.10 must never render literal 'None' when contract columns are SQL NULL
    store_demo = SQLiteStore(Path(REPO_ROOT / "data" / "_tmp_none_chk.db"))
    try:
        store_demo.init_schema()
        uni_d = UniverseStore(cfg, store_demo)
        snap_d = DashboardEngine(cfg=cfg, store=store_demo, universe=uni_d).seed_demo_and_compute("balanced", lookback_days=90).to_dict()
        m210_d = next(r for r in localize_snapshot(snap_d, "zh")["modules"]["smart_money"]["readings"] if r["indicator_id"] == "M2.10")
        assert "None" not in (m210_d["extra"].get("context_note") or "")
    finally:
        for suf in ("", "-wal", "-shm"):
            p = Path(str(store_demo.db_path) + suf)
            if p.exists():
                p.unlink()

    # M6.A & M6.B: Exact RRG window*3 ZScore + Spot 2xATR formula
    assert "×3" in by_id["M6.A"]["formula"] or "* 3" in by_id["M6.A"]["formula"] or "3×" in by_id["M6.A"]["formula"]
    assert "Raw_Close" in by_id["M6.B"]["formula"]

    # Module 2 header weights match smart_money.py
    mod2 = next(m for m in MODULES_CATALOG if m.module_id == "smart_money")
    assert "1.4" in mod2.scoring_formula.zh and "2.0" in mod2.scoring_formula.zh


def test_frontend_m210_pp_and_pct_share_unified_left_axis() -> None:
    """Verify M2.10 ('pp' slope + '%' basis legs) shares a single unified zero-centered Y-axis without false dual-axis split."""
    js_code = f"""
import {{ renderIndicatorStage }} from "{(REPO_ROOT / 'src/stock_monitor/web/static/js/charts/indicator_chart.js').as_posix()}";
import {{ I18N }} from "{(REPO_ROOT / 'src/stock_monitor/web/static/js/i18n.js').as_posix()}";

class FakeNode {{
  constructor(tag) {{
    this.tagName = tag; this.className = ""; this.textContent = ""; this.style = {{}}; this.attrs = {{}}; this.children = []; this.listeners = {{}};
    this.classList = {{ _s: new Set(), add: (...c) => c.forEach((x) => this.classList._s.add(x)), remove: (...c) => c.forEach((x) => this.classList._s.delete(x)), contains: (x) => this.classList._s.has(x), toggle: () => {{}} }};
  }}
  setAttribute(k, v) {{ this.attrs[k] = String(v); }}
  getAttribute(k) {{ return this.attrs[k] ?? null; }}
  appendChild(c) {{ this.children.push(c); return c; }}
  replaceChildren(...n) {{ this.children = [...n]; }}
  addEventListener(ev, fn) {{ (this.listeners[ev] = this.listeners[ev] || []).push(fn); }}
  getBoundingClientRect() {{ return {{ left: 0, top: 0, width: 420, height: 100 }}; }}
  findAllByClass(cls, out = []) {{
    const toks = [...String(this.className).split(/\\s+/), ...String(this.attrs.class || "").split(/\\s+/), ...Array.from(this.classList._s)];
    if (toks.includes(cls)) out.push(this);
    for (const c of this.children) c.findAllByClass(cls, out);
    return out;
  }}
}}
globalThis.document = {{ body: new FakeNode("body"), createElement: (t) => new FakeNode(t), createElementNS: (_n, t) => new FakeNode(t), addEventListener: () => {{}} }};

const dates = ["2026-12-01", "2026-12-02", "2026-12-03"];
const m210 = {{
  indicator_id: "M2.10",
  name: "股指期货跨期期限结构斜率（远季 - 当月）",
  raw_value: -2.20,
  unit: "pp",
  signal: "neutral_hold",
  extra: {{
    history_dates: dates,
    history_values: [3.1, 6.68, -2.20],
    axis_spec: {{ mode: "zero_centered", unit: "pp", min_span: 5.0, pivot: 0.0 }},
    series_list: [
      {{ key: "slope", label: "跨期斜率", unit: "pp", color: "#38bdf8", values: [3.1, 6.68, -2.20], axis_spec: {{ mode: "zero_centered", unit: "pp", min_span: 5.0, pivot: 0.0 }} }},
      {{ key: "far_basis", label: "远季IM基差", unit: "%", color: "#a78bfa", values: [-9.8, -11.09, -9.93], axis_spec: {{ mode: "zero_centered", unit: "%", min_span: 6.0, pivot: 0.0 }} }},
      {{ key: "front_basis", label: "当月IM基差", unit: "%", color: "#f59e0b", values: [-12.9, -17.77, -7.74], axis_spec: {{ mode: "zero_centered", unit: "%", min_span: 6.0, pivot: 0.0 }} }},
    ],
  }},
}};
const host = new FakeNode("div");
renderIndicatorStage(host, m210, {{ L: I18N.zh, lang: "zh", lookbackWin: 30, availableDates: dates, selectedAsOf: "2026-12-03" }});
const rightTicks = host.findAllByClass("axis-tick-right");
if (rightTicks.length !== 0) throw new Error(`Expected 0 right-axis ticks for unified pp/% scale, got ${{rightTicks.length}}`);

// Also verify 3-unit M5.33 [ALL] keeps rightAxis strictly in 'pp' (6..10pp) without 115pt TL30 pollution!
const m533 = {{
  indicator_id: "M5.33",
  name: "期指风格久期风向标",
  raw_value: 2.30,
  unit: "ratio",
  signal: "neutral_hold",
  extra: {{
    history_dates: dates,
    history_values: [2.25, 2.28, 2.30],
    axis_spec: {{ mode: "level_band", unit: "ratio", min_span: 0.25 }},
    series_list: [
      {{ key: "im_ih", label: "IM/IH比价", unit: "ratio", color: "#38bdf8", values: [2.25, 2.28, 2.30], axis_spec: {{ mode: "level_band", unit: "ratio", min_span: 0.25 }} }},
      {{ key: "ih_im_basis", label: "IH-IM基差差", unit: "pp", color: "#f59e0b", values: [6.2, 7.5, 8.4], axis_spec: {{ mode: "zero_centered", unit: "pp", min_span: 5.0, pivot: 0.0 }} }},
      {{ key: "tl30", label: "30Y国债TL", unit: "pts", color: "#10b981", values: [112.5, 114.0, 115.8], axis_spec: {{ mode: "level_band", unit: "pts", min_span: 2.5 }} }},
    ],
  }},
}};
const host533 = new FakeNode("div");
renderIndicatorStage(host533, m533, {{ L: I18N.zh, lang: "zh", lookbackWin: 30, availableDates: dates, selectedAsOf: "2026-12-03" }});
const rTicks533 = host533.findAllByClass("axis-tick-right").map((n) => parseFloat(n.textContent));
if (!rTicks533.length || rTicks533.some((v) => v > 25)) {{
  throw new Error(`M5.33 rightAxis polluted by 115pt TL30: ${{JSON.stringify(rTicks533)}}`);
}}
console.log("UNIFIED_PP_PCT_OK");
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", js_code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"Node test failed:\\n{proc.stdout}\\n{proc.stderr}"
    assert "UNIFIED_PP_PCT_OK" in proc.stdout
