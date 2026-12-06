"""TDD contract suite for V2 Clean Repository Architecture & Zero Legacy Compatibility Shims."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tomllib

from starlette.testclient import TestClient

import stock_monitor.domain as domain_pkg
import stock_monitor.domain.enums as enums_mod
from stock_monitor.config import load_app_config
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.signals import SNAPSHOT_SCHEMA_VERSION
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.i18n import localize_snapshot
from stock_monitor.web.app import create_app

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_legacy_files_dependencies_and_aliases_purged() -> None:
    """Guarantee all v1 compatibility shims, dead dependencies, and wrapper files are removed."""
    deleted_paths = (
        "src/stock_monitor/data/sources/akshare_source.py",
        "src/stock_monitor/web/charts.py",
        "src/stock_monitor/catalog/entries_m1_m2.py",
        "src/stock_monitor/catalog/entries_m3_m6.py",
        "src/stock_monitor/web/static/js/charts/sparkline_chart.js",
        "src/stock_monitor/web/static/js/charts/time_series_chart.js",
    )
    for rel in deleted_paths:
        assert not (REPO_ROOT / rel).exists(), f"Obsolete legacy file still exists: {rel}"

    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["version"] == "2.0.0"
    deps_str = " ".join(pyproject["project"]["dependencies"]).lower()
    assert "plotly" not in deps_str
    opt_deps = pyproject["project"].get("optional-dependencies", {})
    assert "live" not in opt_deps
    pkg_data = pyproject["tool"]["setuptools"]["package-data"]["stock_monitor"]
    assert "web/static/**/*" in pkg_data

    assert SNAPSHOT_SCHEMA_VERSION >= 14
    assert not hasattr(enums_mod, "RegimeAllocation")
    assert not hasattr(domain_pkg, "RegimeAllocation")
    assert not hasattr(DashboardEngine, "sync_live_and_compute")

    sqlite_src = (REPO_ROOT / "src/stock_monitor/data/sqlite_store.py").read_text(encoding="utf-8")
    assert "rebuild_specs" not in sqlite_src
    assert "ALTER TABLE" not in sqlite_src
    assert "sample_72" not in sqlite_src


def test_decomposed_v2_modules_and_line_budget() -> None:
    """Guarantee V2 decomposed modules exist and every file in src/ is cleanly modularized (< 710 lines)."""
    from stock_monitor.data.sources.live_macro_sector_sync import LiveMacroSectorSyncMixin
    from stock_monitor.data.sources.live_source import LiveMarketSource

    assert issubclass(LiveMarketSource, LiveMacroSectorSyncMixin)

    required_js = (
        "src/stock_monitor/web/static/js/charts/scissors_chart.js",
        "src/stock_monitor/web/static/js/charts/curve_readout.js",
        "src/stock_monitor/web/static/js/guide_i18n.js",
    )
    for rel in required_js:
        assert (REPO_ROOT / rel).exists(), f"Missing decomposed V2 frontend module: {rel}"

    for p in sorted((REPO_ROOT / "src/stock_monitor").rglob("*")):
        if p.is_file() and p.suffix in {".py", ".js", ".html", ".css"}:
            n_lines = len(p.read_text(encoding="utf-8").splitlines())
            assert n_lines <= 710, f"{p.relative_to(REPO_ROOT)} exceeds V2 710-line modularity budget ({n_lines} lines)"


def test_pure_v2_web_api_and_js_modules_zero_legacy_fallbacks(tmp_path: Path) -> None:
    """Guarantee /api/v1/cockpit drops dead Plotly 'charts' & JS modules run with zero legacy fallback shims."""
    forbidden_js_tokens = (
        "computeRollingMeanFallback",
        "sliceSeriesOrFallback",
        "fallbackValues",
        "staleServerNote",
        "m107Reading",
        "renderTimeSeriesChart",
        "sparkline_chart",
        "time_series_chart",
    )
    for p in sorted((REPO_ROOT / "src/stock_monitor/web/static/js").rglob("*.js")):
        txt = p.read_text(encoding="utf-8")
        for tok in forbidden_js_tokens:
            assert tok not in txt, f"Legacy fallback token '{tok}' still present in {p.relative_to(REPO_ROOT)}"

    cfg = load_app_config(REPO_ROOT / "config")
    db_path = tmp_path / "v2_api.db"
    store = SQLiteStore(db_path)
    store.init_schema()

    # Monotonic snapshot guard: an older schema_version writer can never downgrade a v14 snapshot
    store.save_cockpit_snapshot("2026-12-04", "live", {"schema_version": 14, "marker": "v14_canonical"})
    store.save_cockpit_snapshot("2026-12-04", "live", {"schema_version": 11, "marker": "stale_v11"})
    assert store.load_latest_cockpit_snapshot("live") == {"schema_version": 14, "marker": "v14_canonical"}

    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap_raw = engine.seed_demo_and_compute("balanced", lookback_days=90).to_dict()

    app = create_app(config_dir=REPO_ROOT / "config", db_path=db_path, default_mode="demo")
    with TestClient(app) as client:
        res = client.get("/api/v1/cockpit?scenario=balanced&lang=zh")
        assert res.status_code == 200
        body = res.json()
        assert "charts" not in body
        assert body["snapshot"]["schema_version"] >= 14

    snap_zh = localize_snapshot(snap_raw, "zh")
    node_js = f"""
import {{ I18N }} from "./src/stock_monitor/web/static/js/i18n.js";
import {{ GUIDE_I18N }} from "./src/stock_monitor/web/static/js/guide_i18n.js";
import {{ renderScissorsChart }} from "./src/stock_monitor/web/static/js/charts/scissors_chart.js";
import {{ renderIndicatorCard }} from "./src/stock_monitor/web/static/js/charts/indicator_chart.js";

if ("GUIDE_I18N" in await import("./src/stock_monitor/web/static/js/i18n.js")) {{
  throw new Error("GUIDE_I18N should live exclusively in guide_i18n.js");
}}
if (!GUIDE_I18N.zh.pageTitle || !GUIDE_I18N.en.pageTitle) {{
  throw new Error("GUIDE_I18N missing bilingual entries");
}}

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
}}

globalThis.window = {{ innerWidth: 1440, innerHeight: 900 }};
globalThis.requestAnimationFrame = (cb) => {{ cb(); return 1; }};
globalThis.document = {{
  createElement: (t) => new FakeNode(t),
  createElementNS: (_ns, t) => new FakeNode(t),
}};

const snap = {json.dumps(snap_zh)};
const ctx = {{
  L: I18N.zh,
  lang: "zh",
  lookbackWin: 30,
  availableDates: snap.turnover_summary.history.dates,
  selectedAsOf: snap.as_of_date,
}};

const hostSc = new FakeNode("div");
renderScissorsChart(hostSc, snap.modules.barbell, ctx);
if (hostSc.queryAll((n) => n.tagName === "polyline").length < 3) {{
  throw new Error("Expected >=3 Scissors curves in pure V2 scissors_chart.js");
}}

// Code-review regression: single-point warmup (totalLen === 1) renders WARMUP note cleanly
const hostSc1 = new FakeNode("div");
renderScissorsChart(hostSc1, {{
  readings: [{{ indicator_id: "M5.31", extra: {{ history_dates: ["2026-12-04"], series_list: [{{ key: "scissors_20d", values: [2.5] }}] }} }}],
}}, ctx);
if (hostSc1.queryAll((n) => n.tagName === "svg").length !== 0) {{
  throw new Error("Expected single-point scissors warmup to show WARMUP text rather than blank SVG");
}}

// Code-review regression: solo 60D curve with leading nulls snaps to observed negative point rather than false Hard Tech Lead at 0
const hostSc60 = new FakeNode("div");
renderScissorsChart(hostSc60, {{
  readings: [{{
    indicator_id: "M5.31",
    extra: {{
      history_dates: ["2026-12-01", "2026-12-02", "2026-12-03"],
      series_list: [
        {{ key: "scissors_20d", label: "泛科技20D", values: [1.0, 2.0, 3.0] }},
        {{ key: "scissors_60d", label: "泛科技60D", values: [null, -6.5, -8.2] }},
      ],
    }},
  }}],
}}, ctx);
const btn60 = hostSc60.queryAll((n) => n.tagName === "button")[2];
(btn60.listeners.click || []).forEach((fn) => fn({{ stopPropagation() {{}} }}));
const svg60 = hostSc60.queryAll((n) => n.tagName === "svg")[0];
(svg60.listeners.mousemove || []).forEach((fn) => fn({{ clientX: 52, clientY: 120 }}));
const allTipTxt = hostSc60.queryAll((n) => typeof n.textContent === "string").map((n) => n.textContent).join(" ");
if (allTipTxt.includes(I18N.zh.scissorsTechLead)) {{
  throw new Error("Solo negative 60D curve with leading null falsely showed Hard Tech Lead!");
}}

const sampleCard = snap.modules.broad_market.readings[0];
const cardStage = renderIndicatorCard(sampleCard, ctx);
if (cardStage.queryAll((n) => n.tagName === "svg").length !== 1) {{
  throw new Error("Expected renderIndicatorCard to render indicator SVG stage directly");
}}
console.log("V2_CLEAN_JS_OK");
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", node_js], cwd=REPO_ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, f"Node V2 test failed:\n{proc.stdout}\n{proc.stderr}"
    assert "V2_CLEAN_JS_OK" in proc.stdout
