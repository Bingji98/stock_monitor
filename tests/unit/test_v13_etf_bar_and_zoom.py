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


def test_v13_english_architecture_guide_html_and_route() -> None:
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
