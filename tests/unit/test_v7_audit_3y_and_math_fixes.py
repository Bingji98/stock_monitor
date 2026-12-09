"""TDD regression suite for v7 deep forensic audit (3.5Y history, PBOC maturity math, causal alignment, net_bar SVG & ZH i18n)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pandas as pd
import pytest

from stock_monitor.config import load_app_config
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.i18n import localize_snapshot


def test_net_bar_svg_renders_green_for_positive_and_red_for_negative_in_node_esm() -> None:
    root = Path(__file__).resolve().parents[2]
    js_dir = root / "src" / "stock_monitor" / "web" / "static" / "js"
    node_script = f"""
    globalThis.window = {{ innerWidth: 1440, innerHeight: 900 }};
    globalThis.requestAnimationFrame = (cb) => {{ cb(); return 1; }};
    globalThis.cancelAnimationFrame = () => {{}};
    class FakeNode {{
      constructor(tag) {{
        this.tagName = tag; this.attrs = {{}}; this.children = []; this.style = {{}}; this.listeners = {{}};
        this.classList = {{ add() {{}}, remove() {{}}, toggle() {{}}, contains() {{ return false; }} }};
      }}
      appendChild(c) {{ if (c) this.children.push(c); return c; }}
      replaceChildren(...ns) {{ this.children = ns.filter(Boolean); }}
      setAttribute(k, v) {{ this.attrs[k] = String(v); }}
      getAttribute(k) {{ return this.attrs[k] ?? null; }}
      addEventListener(e, f) {{ (this.listeners[e] = this.listeners[e] || []).push(f); }}
      removeEventListener() {{}}
      getBoundingClientRect() {{ return {{ left: 0, top: 0, width: 380, height: 96 }}; }}
      findAllByClass(cls, out = []) {{
        const c = (this.className || "") + " " + (this.attrs.class || "");
        if (c.split(/\\s+/).includes(cls)) out.push(this);
        for (const ch of this.children) ch.findAllByClass(cls, out);
        return out;
      }}
    }}
    globalThis.document = {{
      body: new FakeNode("body"),
      createElement: (t) => new FakeNode(t),
      createElementNS: (_ns, t) => new FakeNode(t),
      getElementById: () => null,
      addEventListener: () => {{}},
    }};
    const {{ I18N }} = await import({json.dumps((js_dir / "i18n.js").as_uri())});
    const {{ renderIndicatorCard }} = await import({json.dumps((js_dir / "charts" / "indicator_chart.js").as_uri())});
    const dts = ["2026-12-07", "2026-12-08", "2026-12-09"];
    const vals = [815.0, -1190.0, 570.0];
    const r = {{
      indicator_id: "M1.15",
      name: "央行净投放",
      raw_value: 570.0,
      unit: "100M",
      signal: "bullish_entry",
      extra: {{
        chart_style: "net_bar",
        history_dates: dts,
        history_values: vals,
        axis_spec: {{ mode: "zero_centered", pivot: 0.0, min_span: 2000.0, unit: "100M" }},
        series_list: [
          {{ key: "total_net", label: "总净投放", unit: "100M", color: "#38bdf8", values: vals, axis_spec: {{ mode: "zero_centered", pivot: 0.0, min_span: 2000.0, unit: "100M" }} }},
          {{ key: "roll20_net", label: "20日累计", unit: "Tn", color: "#f59e0b", values: [0.12, 0.01, 0.06], axis_spec: {{ mode: "zero_centered", pivot: 0.0, min_span: 0.5, unit: "Tn" }} }},
        ],
      }},
    }};
    const card = renderIndicatorCard(r, {{ L: I18N.zh, lang: "zh", lookbackWin: 30, availableDates: dts, selectedAsOf: "2026-12-09" }});
    const bars = card.findAllByClass("net-flow-bar");
    if (bars.length !== 3) throw new Error("Expected 3 net-flow-bar rects, got " + bars.length);
    const fills = bars.map((b) => b.getAttribute("fill"));
    if (fills[0] !== "#10b981" || fills[1] !== "#f43f5e" || fills[2] !== "#10b981") {{
      throw new Error("Wrong bar colors for [+815, -1190, +570]: " + JSON.stringify(fills));
    }}
    """
    res = subprocess.run(["node", "--input-type=module", "-e", node_script], capture_output=True, text=True)
    assert res.returncode == 0, f"Node net_bar test failed:\n{res.stdout}\n{res.stderr}"


def test_pboc_parser_handles_2023_html_tables_mlf_and_never_double_counts_7d_tender() -> None:
    from stock_monitor.data.sources.live_monetary_sync import (
        _parse_pboc_announcement,
        compute_pboc_daily_net_flows,
    )

    # 1. 2023 HTML table format ("开展了20亿元逆回购操作 ... 期限 中标量 中标利率 7 天 20 亿元 1.90%")
    html_2023 = (
        "<div>2023年7月6日人民银行以利率招标方式开展了20亿元逆回购操作。具体情况如下："
        "<table><tr><th>期限</th><th>中标量</th><th>中标利率</th></tr>"
        "<tr><td>7 天</td><td>20 亿元</td><td>1.90%</td></tr></table></div>"
    )
    ops_23, rate_23 = _parse_pboc_announcement(html_2023, "omo")
    assert ops_23 == [{"trade_date": "2023-07-06", "tool": "omo", "amount_yi": 20.0, "tenor_days": 7}]
    assert rate_23 == pytest.approx(1.90)

    # 2. 7D OMO tender notice inside channel 'outright' (5492845) MUST NOT emit duplicate 'omo' op!
    html_tender_7d = (
        "<div>为保持银行体系流动性充裕，2026年11月25日，中国人民银行将以固定数量、利率招标、多重价位中标方式开展5000亿元7天期逆回购操作。</div>"
    )
    ops_tender, _ = _parse_pboc_announcement(html_tender_7d, "outright")
    assert ops_tender == [], f"7D tender notice in 5492845 must be ignored to prevent double-counting, got {ops_tender}"

    # 3. Outright Reverse Repo with AND without explicit maturity date ("3个月（91天）" must yield tenor_days=91, never 90!)
    html_outright = (
        "<div>2026年12月4日，中国人民银行将以固定数量、利率招标、多重价位中标方式开展8000亿元买断式逆回购操作，"
        "期限为3个月（91天），到期日为2027年3月5日（遇节假日顺延）。</div>"
    )
    ops_or, _ = _parse_pboc_announcement(html_outright, "outright")
    assert len(ops_or) == 1
    assert ops_or[0]["tool"] == "outright"
    assert ops_or[0]["amount_yi"] == pytest.approx(8000.0)
    assert ops_or[0]["tenor_days"] == 91
    assert ops_or[0].get("maturity_date") == "2027-03-05"

    html_outright_no_mat = (
        "<div>2025年6月6日，中国人民银行以固定数量、利率招标、多重价位中标方式开展10000亿元买断式逆回购操作，期限为3个月（91天）。</div>"
    )
    ops_or2, _ = _parse_pboc_announcement(html_outright_no_mat, "outright")
    assert len(ops_or2) == 1 and ops_or2[0]["tenor_days"] == 91

    # 4. Combined 7D OMO HTML table + MLF prose/1年期 in same 125475 announcement must emit BOTH omo and mlf!
    html_combo = (
        "<div>2024年7月15日人民银行开展1290亿元逆回购操作和1000亿元中期借贷便利（MLF）操作。"
        "<table><tr><th>期限</th><th>操作量</th><th>中标利率</th></tr>"
        "<tr><td>7天</td><td>1290亿元</td><td>1.80%</td></tr></table></div>"
    )
    ops_combo, _ = _parse_pboc_announcement(html_combo, "omo")
    tools_combo = {o["tool"]: o["amount_yi"] for o in ops_combo}
    assert tools_combo == {"omo": 1290.0, "mlf": 1000.0}

    # 4. MLF announcement & deduplication + exact 1Y maturity subtraction
    html_mlf = "<div>2025年11月25日，中国人民银行开展9000亿元MLF操作，期限为1年期。</div>"
    ops_mlf, _ = _parse_pboc_announcement(html_mlf, "mlf")
    assert len(ops_mlf) == 1 and ops_mlf[0]["tool"] == "mlf" and ops_mlf[0]["amount_yi"] == pytest.approx(9000.0)

    cal = pd.bdate_range("2025-11-20", "2026-12-01")
    # Duplicate entries of same op must be deduplicated; 2025-11-25 9000 MLF matures on 2026-11-25 against new 8000 MLF -> net -1000!
    dup_ops = [
        {"trade_date": "2025-11-25", "tool": "mlf", "amount_yi": 9000.0, "tenor_days": 365},
        {"trade_date": "2025-11-25", "tool": "mlf", "amount_yi": 9000.0, "tenor_days": 365},
        {"trade_date": "2026-11-25", "tool": "mlf", "amount_yi": 8000.0, "tenor_days": 365},
    ]
    net_df = compute_pboc_daily_net_flows(dup_ops, cal)
    assert float(net_df.loc[pd.Timestamp("2025-11-25"), "mlf_net_yi"]) == pytest.approx(9000.0)
    assert float(net_df.loc[pd.Timestamp("2026-11-25"), "mlf_net_yi"]) == pytest.approx(-1000.0)


def test_weekend_monthly_m1_m2_release_is_never_dropped_by_causal_reindex(tmp_path: Path) -> None:
    cfg = load_app_config()
    store = SQLiteStore(tmp_path / "m1m2_wknd.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    engine.seed_demo_and_compute("balanced", lookback_days=80)

    # 2026-11-15 is a Sunday! Must propagate to Monday 2026-11-16..2026-12-09 instead of being dropped by .reindex()!
    dts = store.read_market_breadth().index
    last_dt = dts[-1]
    sun_dt = last_dt - pd.Timedelta(days=10)
    # Force a Sunday timestamp
    sun_dt = sun_dt + pd.Timedelta(days=(6 - sun_dt.weekday()))
    if sun_dt > last_dt:
        sun_dt = sun_dt - pd.Timedelta(days=7)
    prev_dt = sun_dt - pd.Timedelta(days=31)

    store.upsert_macro_series(
        pd.DataFrame(
            [
                {"series_id": "CN_M1_M2_SPREAD", "calendar": "SSE", "trade_date": prev_dt.strftime("%Y-%m-%d"), "value": -4.0},
                {"series_id": "CN_M1_M2_SPREAD", "calendar": "SSE", "trade_date": sun_dt.strftime("%Y-%m-%d"), "value": -2.7},
            ]
        )
    )
    snap = engine.compute_snapshot(scenario="balanced").to_dict()
    m2 = {r["indicator_id"]: r for r in snap["modules"]["smart_money"]["readings"]}
    assert m2["M2.19"]["extra"]["m1_m2_spread_pp"] == pytest.approx(-2.7)


def test_3y_historical_backfill_parsers_for_fdr007_chinabond_ncd_and_filtered_cnh_hibor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from stock_monitor.data.sources.live_source import LiveMarketSource

    src = LiveMarketSource(lookback_bars=850)

    # 1. CFETS FrrHis POST backfill parser (FDR007)
    class _FakeClient:
        def post(self, url: str, **kw):  # type: ignore[no-untyped-def]
            if "FrrHis" in url:
                return type(
                    "R",
                    (),
                    {
                        "status_code": 200,
                        "json": lambda self: {
                            "records": [
                                {"frValueMap": {"date": "2023-06-01", "FDR007": "1.8200"}},
                                {"frValueMap": {"date": "2023-06-02", "FDR007": "1.8350"}},
                            ]
                        },
                    },
                )()
            if "chinabond.com.cn" in url:
                html = (
                    "<table><tr><td>曲线名称</td><td>日期</td><td>3月</td><td>6月</td><td>1年</td></tr>"
                    "<tr><td>中债商业银行普通债收益率曲线(AAA)</td><td>2023-06-01</td><td>2.01</td><td>2.15</td><td>2.3887</td></tr>"
                    "<tr><td>中债商业银行普通债收益率曲线(AAA)</td><td>2023-06-02</td><td>2.02</td><td>2.16</td><td>2.3875</td></tr></table>"
                )
                return type("R", (), {"status_code": 200, "text": html})()
            raise AssertionError(f"Unexpected POST url {url}")

        def get(self, url: str, **kw):  # type: ignore[no-untyped-def]
            if "INDICATOR_ID%20in" in url:
                return type(
                    "R",
                    (),
                    {
                        "status_code": 200,
                        "json": lambda self: {
                            "result": {"data": [{"REPORT_DATE": "2023-06-01 00:00:00", "INDICATOR_ID": "101", "IR_RATE": 2.45}]}
                        },
                    },
                )()
            return type("R", (), {"status_code": 200, "text": "", "json": lambda self: {}})()

    monkeypatch.setattr(src, "_get_with_retry", lambda cl, url, retries=2: cl.get(url))
    fake_cl = _FakeClient()
    dr_hist = src._fetch_fdr007_backfill(fake_cl, "2023-06-01", "2023-06-25")  # type: ignore[arg-type]
    assert len(dr_hist) == 2 and float(dr_hist.iloc[0]["value"]) == pytest.approx(1.82)

    cb_hist = src._fetch_chinabond_aaa_1y_backfill(fake_cl, "2023-06-01", "2023-06-25")  # type: ignore[arg-type]
    assert len(cb_hist) == 2 and float(cb_hist.iloc[0]["value"]) == pytest.approx(2.3887)

    hib_hist = src._fetch_cnh_hibor(fake_cl, pages=1)  # type: ignore[arg-type]
    assert len(hib_hist) == 1 and float(hib_hist.iloc[0]["value"]) == pytest.approx(2.45)


def test_m115_right_axis_tn_and_full_chinese_i18n_for_all_new_indicators(tmp_path: Path) -> None:
    cfg = load_app_config()
    store = SQLiteStore(tmp_path / "i18n_v7.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap = engine.seed_demo_and_compute("balanced", lookback_days=260).to_dict()

    m1_raw = {r["indicator_id"]: r for r in snap["modules"]["broad_market"]["readings"]}
    # roll20_net must use 'Tn' so daily '100M' bars are never compressed on the left axis
    s_units = {s["key"]: s["unit"] for s in m1_raw["M1.15"]["extra"]["series_list"]}
    assert s_units["total_net"] == "100M"
    assert s_units["roll20_net"] == "Tn"

    zh = localize_snapshot(snap, lang="zh", cfg=cfg)
    zh_m1 = {r["indicator_id"]: r for r in zh["modules"]["broad_market"]["readings"]}
    zh_m2 = {r["indicator_id"]: r for r in zh["modules"]["smart_money"]["readings"]}

    assert "上证指数" in zh_m1["M1.01"]["interpretation"]
    assert "小盘-大盘" in zh_m1["M1.13"]["interpretation"] or "风格" in zh_m1["M1.13"]["interpretation"]
    assert "DR007" in zh_m1["M1.14"]["interpretation"] and "政策利率" in zh_m1["M1.14"]["interpretation"]
    assert "净投放" in zh_m1["M1.15"]["interpretation"] or "净回笼" in zh_m1["M1.15"]["interpretation"]
    assert "铜金比" in zh_m2["M2.19"]["interpretation"]
    assert "CNH HIBOR" in zh_m2["M2.20"]["interpretation"]
    for iid, rd in [
        ("M1.13", zh_m1["M1.13"]),
        ("M1.14", zh_m1["M1.14"]),
        ("M1.15", zh_m1["M1.15"]),
        ("M2.19", zh_m2["M2.19"]),
        ("M2.20", zh_m2["M2.20"]),
    ]:
        assert not rd["interpretation"].startswith("当前读数"), f"{iid} fell back to generic Chinese text: {rd['interpretation']}"
    assert "净回笼 -" not in zh_m1["M1.15"]["interpretation"]


def test_incremental_policy_rate_persists_in_pboc_ledger_across_subsequent_syncs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from stock_monitor.data.sources.live_source import LiveMarketSource

    store = SQLiteStore(tmp_path / "pol_persist.db")
    store.init_schema()
    sse_dates = pd.bdate_range("2023-05-31", "2027-02-15")
    src = LiveMarketSource(lookback_bars=850)

    monkeypatch.setattr(src, "_fetch_dr007_series", lambda *a, **kw: pd.DataFrame())
    monkeypatch.setattr(src, "_fetch_ncd_1y_aaa", lambda *a, **kw: pd.DataFrame())
    monkeypatch.setattr(src, "_fetch_cnh_hibor", lambda *a, **kw: pd.DataFrame())

    # Sync 1: PBOC cuts O/N policy rate to 1.15% on 2027-01-15
    monkeypatch.setattr(
        src,
        "_fetch_pboc_omo_operations",
        lambda *a, **kw: ([{"trade_date": "2027-01-15", "tool": "omo", "amount_yi": 500.0, "tenor_days": 1}], {"2027-01-15": 1.15}),
    )
    src._ingest_monetary_and_hibor(None, store, "2027-01-15", sse_dates, lmt=20)  # type: ignore[arg-type]

    # Sync 2 (25 sessions later): page 1 no longer includes 2027-01-15 and returns empty live_rates
    monkeypatch.setattr(
        src,
        "_fetch_pboc_omo_operations",
        lambda *a, **kw: ([{"trade_date": "2027-02-15", "tool": "omo", "amount_yi": 300.0, "tenor_days": 7}], {}),
    )
    src._ingest_monetary_and_hibor(None, store, "2027-02-15", sse_dates, lmt=20)  # type: ignore[arg-type]

    pol_df = store.read_macro_series(["PBOC_POLICY_RATE"]).set_index("trade_date")["value"]
    assert float(pol_df.loc[pd.Timestamp("2027-01-14")]) == pytest.approx(1.25)
    assert float(pol_df.loc[pd.Timestamp("2027-01-15")]) == pytest.approx(1.15)
    assert float(pol_df.loc[pd.Timestamp("2027-02-15")]) == pytest.approx(1.15)

