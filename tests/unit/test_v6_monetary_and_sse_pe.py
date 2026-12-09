"""TDD suite for v6 SSE Composite PE, DR007/Policy/NCD corridor, PBOC Net Liquidity & CNH HIBOR."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from stock_monitor.config import load_app_config
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.engine.runner import DashboardEngine


def test_pboc_policy_rate_anchor_reflects_2024_2025_2026_reforms() -> None:
    from stock_monitor.data.sources.live_monetary_sync import build_pboc_policy_rate_series

    dates = pd.to_datetime(
        [
            "2023-07-01",
            "2023-09-01",
            "2024-08-01",
            "2024-10-15",
            "2025-06-01",
            "2026-10-20",
            "2026-11-05",
            "2026-12-09",
        ]
    )
    s = build_pboc_policy_rate_series(dates)
    assert s.loc["2023-07-01"] == pytest.approx(1.90)
    assert s.loc["2023-09-01"] == pytest.approx(1.80)
    assert s.loc["2024-08-01"] == pytest.approx(1.70)
    assert s.loc["2024-10-15"] == pytest.approx(1.50)
    assert s.loc["2025-06-01"] == pytest.approx(1.40)
    assert s.loc["2026-10-20"] == pytest.approx(1.40)
    # 2026-11-02 framework switch: primary policy rate shifted from 7D OMO (1.40%) to O/N OMO (1.25%)
    assert s.loc["2026-11-05"] == pytest.approx(1.25)
    assert s.loc["2026-12-09"] == pytest.approx(1.25)

    # Dynamic override from parsed live PBOC announcement
    s_live = build_pboc_policy_rate_series(dates, live_observations={"2026-12-09": 1.15})
    assert s_live.loc["2026-12-09"] == pytest.approx(1.15)


def test_live_monetary_sync_parses_dr007_ncd_pboc_omo_and_cnh_hibor(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from stock_monitor.data.sources.live_monetary_sync import compute_pboc_daily_net_flows
    from stock_monitor.data.sources.live_source import LiveMarketSource

    store = SQLiteStore(tmp_path / "monetary.db")
    store.init_schema()
    src = LiveMarketSource(lookback_bars=60)

    class _Resp:
        def __init__(self, payload: dict | None = None, text: str = "") -> None:  # type: ignore[type-arg]
            self._p = payload or {}
            self.text = text
            self.status_code = 200

        def json(self) -> dict:  # type: ignore[type-arg]
            return self._p

    def _fake_get(_client, url: str, retries: int = 2):  # type: ignore[no-untyped-def]
        if "prr-chrt.csv" in url:
            return _Resp(
                text="\n2026-12-09,,,,,,1.2467,1.2685,1.2747\n2026-12-08,,,,,,1.2515,1.2745,1.2873\n"
            )
        if "ClsYldCurvHis" in url:
            return _Resp(
                payload={
                    "records": [
                        {"newDateValueCN": "2026-12-09", "yearTermStr": "1.0", "maturityYieldStr": "1.6250"},
                        {"newDateValueCN": "2026-12-08", "yearTermStr": "1.0", "maturityYieldStr": "1.6400"},
                        {"newDateValueCN": "2026-12-09", "yearTermStr": "0.5", "maturityYieldStr": "1.5000"},
                    ]
                }
            )
        if "RPT_IMP_INTRESTRATEN" in url:
            return _Resp(
                payload={
                    "result": {
                        "data": [
                            {"REPORT_DATE": "2026-12-09 00:00:00", "INDICATOR_ID": "001", "IR_RATE": 1.35},
                            {"REPORT_DATE": "2026-12-09 00:00:00", "INDICATOR_ID": "101", "IR_RATE": 1.45},
                            {"REPORT_DATE": "2026-12-09 00:00:00", "INDICATOR_ID": "203", "IR_RATE": 1.70},
                        ]
                    }
                }
            )
        return _Resp(text="")

    monkeypatch.setattr(src, "_get_with_retry", _fake_get)
    dr_df = src._fetch_dr007_series(None)  # type: ignore[arg-type]
    assert len(dr_df) == 2
    assert float(dr_df.sort_values("trade_date").iloc[-1]["value"]) == pytest.approx(1.2685)

    ncd_df = src._fetch_ncd_1y_aaa(None, "2026-12-09", lookback_days=30)  # type: ignore[arg-type]
    assert len(ncd_df) == 2
    assert float(ncd_df.sort_values("trade_date").iloc[-1]["value"]) == pytest.approx(1.6250)

    hibor_df = src._fetch_cnh_hibor(None, pages=1)  # type: ignore[arg-type]
    assert set(hibor_df["series_id"]) == {"CNH_HIBOR_ON", "CNH_HIBOR_1W", "CNH_HIBOR_3M"}

    # Exact causal net flow math: O/N injection on T matures on next business day T+1
    ops = [
        {"trade_date": "2026-12-08", "tool": "omo", "amount_yi": 2000.0, "tenor_days": 1},
        {"trade_date": "2026-12-09", "tool": "omo", "amount_yi": 2425.0, "tenor_days": 1},
        {"trade_date": "2026-12-09", "tool": "outright", "amount_yi": 5000.0, "tenor_days": 91},
        {"trade_date": "2026-12-09", "tool": "mlf", "amount_yi": 1000.0, "tenor_days": 365},
    ]
    cal = pd.bdate_range("2026-12-08", "2026-12-10")
    net_df = compute_pboc_daily_net_flows(ops, cal)
    # On 2026-12-09: OMO net = +2425 - 2000 = +425; Outright = +5000; MLF = +1000; Total = +6425
    row_09 = net_df.loc[pd.Timestamp("2026-12-09")]
    assert float(row_09["omo_net_yi"]) == pytest.approx(425.0)
    assert float(row_09["outright_net_yi"]) == pytest.approx(5000.0)
    assert float(row_09["mlf_net_yi"]) == pytest.approx(1000.0)
    assert float(row_09["total_net_yi"]) == pytest.approx(6425.0)


def test_m101_includes_sse_composite_pe_and_3y_percentile(tmp_path: Path) -> None:
    cfg = load_app_config()
    store = SQLiteStore(tmp_path / "sse_pe.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap = engine.seed_demo_and_compute("balanced", lookback_days=260).to_dict()

    m1_map = {r["indicator_id"]: r for r in snap["modules"]["broad_market"]["readings"]}
    m101 = m1_map["M1.01"]
    assert m101["extra"].get("sse_pe_ttm") is not None
    assert m101["extra"].get("sse_pe_percentile_3y") is not None
    keys = [s["key"] for s in m101["extra"].get("series_list", [])]
    assert "sse_pe" in keys, f"Expected 'sse_pe' in M1.01 series_list, got {keys}"
    cs_map = {c["key"]: c for c in m101["extra"].get("curve_summaries", [])}
    assert cs_map["sse_pe"]["percentile_3y"] is not None


def test_m114_m115_m220_computed_with_l1_tier_and_bilingual_catalog(tmp_path: Path) -> None:
    from stock_monitor.catalog import INDICATORS_BY_ID
    from stock_monitor.domain.chart_spec import INDICATOR_AXIS_SPECS
    from stock_monitor.domain.indicator_meta import CORE_INDICATOR_IDS, INDICATOR_META_BY_ID
    from stock_monitor.i18n import localize_snapshot

    for iid in ("M1.14", "M1.15", "M2.20"):
        assert iid in INDICATOR_META_BY_ID
        assert iid in CORE_INDICATOR_IDS
        assert iid in INDICATOR_AXIS_SPECS
        assert iid in INDICATORS_BY_ID
        assert INDICATOR_META_BY_ID[iid].learning_tier == "L1"

    cfg = load_app_config()
    store = SQLiteStore(tmp_path / "m114_m220.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap = engine.seed_demo_and_compute("balanced", lookback_days=260).to_dict()

    m1_map = {r["indicator_id"]: r for r in snap["modules"]["broad_market"]["readings"]}
    m2_map = {r["indicator_id"]: r for r in snap["modules"]["smart_money"]["readings"]}

    # M1.14: DR007 + Policy Rate + 1Y AAA NCD
    m114 = m1_map["M1.14"]
    assert m114["learning_tier"] == "L1"
    assert {"dr007", "policy_rate", "ncd_1y"} <= {s["key"] for s in m114["extra"]["series_list"]}

    # M1.15: PBOC OMO + Outright Repo + MLF Net Liquidity (bidirectional net_bar)
    m115 = m1_map["M1.15"]
    assert m115["learning_tier"] == "L1"
    assert m115["extra"].get("chart_style") == "net_bar"
    assert {"total_net", "omo_net", "outright_net", "mlf_net"} <= {s["key"] for s in m115["extra"]["series_list"]}

    # M2.20: CNH HIBOR (O/N, 1W, 3M)
    m220 = m2_map["M2.20"]
    assert m220["learning_tier"] == "L1"
    assert {"hibor_on", "hibor_1w", "hibor_3m"} <= {s["key"] for s in m220["extra"]["series_list"]}

    # Bilingual localization check
    zh_snap = localize_snapshot(snap, lang="zh", cfg=cfg)
    zh_m1 = {r["indicator_id"]: r for r in zh_snap["modules"]["broad_market"]["readings"]}
    zh_m2 = {r["indicator_id"]: r for r in zh_snap["modules"]["smart_money"]["readings"]}
    assert "DR007" in zh_m1["M1.14"]["name"]
    assert "央行" in zh_m1["M1.15"]["name"] or "逆回购" in zh_m1["M1.15"]["name"]
    assert "HIBOR" in zh_m2["M2.20"]["name"] or "离岸" in zh_m2["M2.20"]["name"]


def test_indicator_chart_supports_net_bar_rendering_without_innerhtml() -> None:
    chart_js = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "stock_monitor"
        / "web"
        / "static"
        / "js"
        / "charts"
        / "indicator_chart.js"
    ).read_text(encoding="utf-8")
    assert "net_bar" in chart_js
    assert "innerHTML" not in chart_js


def test_hero_panel_shows_daily_adv_dec_and_removes_tech_vol_ratio(tmp_path: Path) -> None:
    cfg = load_app_config()
    store = SQLiteStore(tmp_path / "hero_ad.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap = engine.seed_demo_and_compute("balanced", lookback_days=120).to_dict()

    ts = snap["turnover_summary"]
    assert isinstance(ts.get("adv_count"), int) and ts["adv_count"] > 0
    assert isinstance(ts.get("dec_count"), int) and ts["dec_count"] > 0
    assert isinstance(ts.get("total_count"), int) and ts["total_count"] >= ts["adv_count"] + ts["dec_count"]

    hero_js = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "stock_monitor"
        / "web"
        / "static"
        / "js"
        / "hero_panel.js"
    ).read_text(encoding="utf-8")
    assert "turnAdvDecFmt" in hero_js
    assert "techVolRatioFmt" not in hero_js
    assert "innerHTML" not in hero_js

