"""TDD tests for All-A / Tech (TMT) Interactive Liquidity Charts & Modular Framework Refactoring."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from stock_monitor.catalog import INDICATORS_CATALOG
from stock_monitor.config import load_app_config
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.web.app import create_app

_CST = timezone(timedelta(hours=8))


def test_liquidity_history_payload_causal_replay_and_intraday_projection(tmp_path: Path) -> None:
    """Verify turnover_summary.history provides 1:1 aligned All-A & TMT series with causal replay & U-curve."""
    root = Path(__file__).resolve().parents[2]
    cfg = load_app_config(root / "config")
    store = SQLiteStore(tmp_path / "liq_hist.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)

    snap = engine.seed_demo_and_compute(scenario="tech_boom_crowded", lookback_days=260)
    d = snap.to_dict()
    ts = d["turnover_summary"]
    hist = ts.get("history")
    assert isinstance(hist, dict)

    dates = hist.get("dates") or []
    all_a_tn = hist.get("all_a_turnover_tn") or []
    all_a_ma20 = hist.get("all_a_ma20_tn") or []
    tech_yi = hist.get("tech_turnover_yi") or []
    tech_ma20 = hist.get("tech_ma20_yi") or []
    tmt_sh = hist.get("tmt_share_pct") or []
    star_yi = hist.get("star50_turnover_yi") or []

    n = len(dates)
    assert n >= 240
    assert len(all_a_tn) == n and len(all_a_ma20) == n
    assert len(tech_yi) == n and len(tech_ma20) == n
    assert len(tmt_sh) == n and len(star_yi) == n
    assert dates[-1] == d["as_of_date"]
    assert all_a_tn[-1] == pytest.approx(ts["effective_turnover_tn"], abs=1e-3)
    assert tech_yi[-1] == pytest.approx(ts["tech"]["effective_turnover_yi"], abs=1.0)
    assert tmt_sh[-1] == pytest.approx(ts["tech"]["share_of_all_a_pct"], abs=0.05)

    # Causal historical replay truncation: replaying 30 sessions back must NOT leak future bars
    cut_date = dates[-30]
    snap_past = engine.compute_snapshot(scenario="tech_boom_crowded", as_of_date=cut_date)
    hist_past = snap_past.to_dict()["turnover_summary"]["history"]
    assert hist_past["dates"][-1] == cut_date
    idx_cut = dates.index(cut_date)
    assert hist_past["all_a_turnover_tn"][-1] == pytest.approx(all_a_tn[idx_cut], abs=1e-4)
    assert hist_past["tech_turnover_yi"][-1] == pytest.approx(tech_yi[idx_cut], abs=0.2)

    # Intraday midday U-curve projection scales ONLY the final in-progress bar, never prior completed bars
    lunch_dt = datetime.fromisoformat(f"{dates[-1]}T11:35:00").replace(tzinfo=_CST)
    snap_intra = engine.compute_snapshot(scenario="live", now_cst=lunch_dt)
    hist_intra = snap_intra.to_dict()["turnover_summary"]["history"]
    assert hist_intra["all_a_turnover_tn"][:-1] == all_a_tn[:-1]
    assert hist_intra["tech_turnover_yi"][:-1] == tech_yi[:-1]
    assert hist_intra["all_a_turnover_tn"][-1] == pytest.approx(all_a_tn[-1] / 0.60, rel=0.03)
    assert hist_intra["tech_turnover_yi"][-1] == pytest.approx(tech_yi[-1] / 0.60, rel=0.03)


def test_html_mounts_dual_liquidity_charts_while_preserving_hero_chips_and_no_cache_static(tmp_path: Path) -> None:
    """Ensure #turnover-pulse-bar & #tech-turnover-bar stay intact and #all-a-turnover-chart / #tech-turnover-chart mount below."""
    app = create_app(db_path=tmp_path / "ui_liq.db", default_mode="demo")
    with TestClient(app) as client:
        r_idx = client.get("/")
        assert r_idx.status_code == 200
        html = r_idx.text

        # Hero text chips preserved in exact order
        p_all = html.find('id="turnover-pulse-bar"')
        p_tech = html.find('id="tech-turnover-bar"')
        p_chart_all = html.find('id="all-a-turnover-chart"')
        p_chart_tech = html.find('id="tech-turnover-chart"')
        assert -1 < p_all < p_tech < p_chart_all < p_chart_tech

        # New modular JS assets exist and carry Cache-Control: no-cache headers to prevent stale ES module cache
        for asset_url in ("/static/js/charts/turnover_chart.js", "/static/js/hero_panel.js"):
            r_js = client.get(asset_url)
            assert r_js.status_code == 200
            assert "no-cache" in r_js.headers.get("cache-control", "").lower()


def test_contract_driven_snapshot_validator_auto_invalidates_missing_catalog_indicator_or_history(tmp_path: Path) -> None:
    """Verify domain.signals.validate_snapshot_contract dynamically enforces catalog completeness & history contract."""
    from stock_monitor.domain import signals as sig_mod

    assert hasattr(sig_mod, "validate_snapshot_contract")
    validate_snapshot_contract = sig_mod.validate_snapshot_contract

    root = Path(__file__).resolve().parents[2]
    cfg = load_app_config(root / "config")
    store = SQLiteStore(tmp_path / "contract.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)

    snap_d = engine.seed_demo_and_compute(scenario="balanced", lookback_days=140).to_dict()
    core_ids = {s.indicator_id for s in INDICATORS_CATALOG if s.category == "core_indicator"}

    assert validate_snapshot_contract(snap_d, required_indicator_ids=core_ids) is True

    # Adding a hypothetical new indicator M1.99 automatically invalidates stale cached snapshot without touching app.py!
    assert validate_snapshot_contract(snap_d, required_indicator_ids=core_ids | {"M1.99"}) is False

    # Missing liquidity history invalidates snapshot
    broken_hist = copy.deepcopy(snap_d)
    broken_hist["turnover_summary"]["history"] = {}
    assert validate_snapshot_contract(broken_hist, required_indicator_ids=core_ids) is False


def test_codebase_modularization_enforces_800_line_ceiling_and_clean_exports() -> None:
    """Verify every source file in src/ stays <= 800 lines and decomposed V2 modules expose clean interfaces."""
    from stock_monitor.data.sources import (
        live_breadth_backfill,
        live_calendar_policy,
        live_derivatives_sync,
        live_macro_sector_sync,
        live_margin_sync,
        live_source,
    )
    from stock_monitor.domain import enums as enum_mod
    from stock_monitor.factors import liquidity_pipeline

    assert hasattr(liquidity_pipeline, "build_liquidity_summary")
    assert hasattr(enum_mod, "MarketRegime")
    assert not hasattr(enum_mod, "RegimeAllocation")

    for attr in ("LiveMarketSource", "compute_incremental_lmt", "evaluate_live_cache_policy", "_active_cffex_contracts"):
        assert hasattr(live_source, attr)
    assert issubclass(live_source.LiveMarketSource, live_breadth_backfill.LiveBreadthBackfillMixin)
    assert issubclass(live_source.LiveMarketSource, live_margin_sync.LiveMarginSyncMixin)
    assert issubclass(live_source.LiveMarketSource, live_macro_sector_sync.LiveMacroSectorSyncMixin)
    assert issubclass(live_source.LiveMarketSource, live_derivatives_sync.LiveDerivativesSyncMixin)
    assert callable(live_calendar_policy.evaluate_live_cache_policy)

    root = Path(__file__).resolve().parents[2]
    oversized: list[tuple[str, int]] = []
    for path in sorted((root / "src").rglob("*")):
        if path.is_file() and path.suffix in {".py", ".js", ".html", ".css"}:
            n_lines = len(path.read_text(encoding="utf-8").splitlines())
            if n_lines > 800:
                oversized.append((str(path.relative_to(root)), n_lines))
    assert oversized == [], f"Files exceeding 800-line modular ceiling: {oversized}"


def test_turnover_charts_execute_hover_and_click_pin_under_chart_engine_contract() -> None:
    """Execute renderAllATurnoverChart & renderTechTurnoverChart in Node ESM with simulated pointer hover/click."""
    import json
    import subprocess

    root = Path(__file__).resolve().parents[2]
    js_dir = root / "src" / "stock_monitor" / "web" / "static" / "js"
    node_script = f"""
const rafQueue = [];
globalThis.window = {{ innerWidth: 1440, innerHeight: 900 }};
globalThis.requestAnimationFrame = (cb) => {{ rafQueue.push(cb); return rafQueue.length; }};
globalThis.cancelAnimationFrame = () => {{}};

class FakeNode {{
  constructor(tag) {{
    this.tagName = tag;
    this.className = "";
    this.textContent = "";
    this.style = {{}};
    this.attrs = {{}};
    this.children = [];
    this.listeners = {{}};
    this.classList = {{
      _set: new Set(),
      add: (c) => this.classList._set.add(c),
      remove: (c) => this.classList._set.delete(c),
      contains: (c) => this.classList._set.has(c),
    }};
  }}
  appendChild(ch) {{ if (ch) this.children.push(ch); return ch; }}
  replaceChildren(...nodes) {{ this.children = nodes.filter(Boolean); }}
  setAttribute(k, v) {{ this.attrs[k] = String(v); }}
  getAttribute(k) {{ return this.attrs[k] ?? null; }}
  addEventListener(ev, fn) {{ (this.listeners[ev] = this.listeners[ev] || []).push(fn); }}
  getBoundingClientRect() {{ return {{ left: 0, top: 0, width: 640, height: 268 }}; }}
  get offsetWidth() {{ return 250; }}
  get offsetHeight() {{ return 130; }}
  dispatch(ev, payload) {{ (this.listeners[ev] || []).forEach((fn) => fn(payload)); }}
  allText() {{ return this.textContent + " " + this.children.map((c) => c.allText()).join(" "); }}
  findByTag(t) {{
    if (this.tagName === t) return this;
    for (const c of this.children) {{ const f = c.findByTag(t); if (f) return f; }}
    return null;
  }}
  findByClass(cls) {{
    if ((this.className || "").split(/\\s+/).includes(cls)) return this;
    for (const c of this.children) {{ const f = c.findByClass(cls); if (f) return f; }}
    return null;
  }}
}}

globalThis.document = {{
  createElement: (t) => new FakeNode(t),
  createElementNS: (_ns, t) => new FakeNode(t),
}};

const {{ I18N }} = await import({json.dumps((js_dir / "i18n.js").as_uri())});
const {{ renderAllATurnoverChart, renderTechTurnoverChart }} = await import({json.dumps((js_dir / "charts" / "turnover_chart.js").as_uri())});

const dates = Array.from({{ length: 40 }}, (_, i) => `2026-10-${{String((i % 28) + 1).padStart(2, "0")}}`);
dates[39] = "2026-12-02";
const ts = {{
  is_intraday_projected: false,
  history: {{
    dates,
    all_a_turnover_tn: dates.map((_, i) => 1.5 + (i % 5) * 0.1),
    all_a_ma20_tn: dates.map(() => 1.58),
    tech_turnover_yi: dates.map((_, i) => 4200 + i * 12),
    tech_ma20_yi: dates.map(() => 4080),
    tmt_share_pct: dates.map((_, i) => 25.0 + (i % 6) * 0.5),
    star50_turnover_yi: dates.map(() => 1168),
    tmt_red_line_pct: 38.5,
    tmt_ice_line_pct: 18.0,
  }},
}};
// Pass EMPTY availableDates so resolveDateAt MUST use win.dates directly!
const ctx = {{ L: I18N.zh, lang: "zh", lookbackWin: 30, availableDates: [], selectedAsOf: "" }};

for (const fn of [renderAllATurnoverChart, renderTechTurnoverChart]) {{
  const host = new FakeNode("div");
  fn(host, ts, ctx);
  const svg = host.findByTag("svg");
  if (!svg) throw new Error("Missing SVG");
  svg.dispatch("mousemove", {{ clientX: 615, clientY: 90 }});
  while (rafQueue.length) rafQueue.shift()();
  svg.dispatch("click", {{ clientX: 615, clientY: 90 }});
  const tip = host.findByClass("chart-tooltip");
  if (!tip) throw new Error("Missing .chart-tooltip");
  const tipText = tip.allText();
  if (!tipText.includes("2026-12-02")) throw new Error("Tooltip missing win.dates session: " + tipText);
  if (!tipText.includes("已固定")) throw new Error("Click-to-pin failed: " + tipText);
  svg.dispatch("click", {{ clientX: 615, clientY: 90 }});
  if (tip.classList.contains("visible")) throw new Error("Second click failed to unpin");
}}
console.log("DOM_INTERACTION_OK");
"""
    res = subprocess.run(["node", "--input-type=module", "-e", node_script], capture_output=True, text=True)
    assert res.returncode == 0, f"Node chart interaction failed:\\n{res.stdout}\\n{res.stderr}"
    assert "DOM_INTERACTION_OK" in res.stdout


def test_cli_status_live_recomputes_or_prompts_without_demo_contamination(tmp_path: Path) -> None:
    """Verify `stock-monitor status --scenario live` never crashes with Unknown scenario 'live'."""
    from click.testing import CliRunner
    from stock_monitor.cli import cli

    runner = CliRunner()
    empty_db = tmp_path / "empty_live.db"

    # 1. Cold empty DB with --scenario live returns clean guidance instead of ValueError
    res_cold = runner.invoke(cli, ["--db-path", str(empty_db), "status", "--scenario", "live"])
    assert res_cold.exit_code != 0
    assert "stock-monitor sync" in res_cold.output

    # 2. Populated DB with stale v4 snapshot recomputes v6 live snapshot cleanly
    warm_db = tmp_path / "warm_live.db"
    cfg = load_app_config(Path(__file__).resolve().parents[2] / "config")
    store = SQLiteStore(warm_db)
    store.init_schema()
    uni = UniverseStore(cfg, store)
    eng = DashboardEngine(cfg=cfg, store=store, universe=uni)
    eng.seed_demo_and_compute(scenario="balanced", lookback_days=120)
    store.save_cockpit_snapshot("2026-11-30", "live", {"schema_version": 4, "as_of_date": "2026-11-30"})

    res_warm = runner.invoke(cli, ["--db-path", str(warm_db), "status", "--scenario", "live"])
    assert res_warm.exit_code == 0, res_warm.output
    assert "Master Signal" in res_warm.output

