"""Integration tests for EN/ZH bilingual localization and pre-populated trading date selector."""

from __future__ import annotations

import re
from pathlib import Path

from starlette.testclient import TestClient

from stock_monitor.web.app import create_app

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def test_cockpit_api_supports_en_and_zh_and_returns_available_dates(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "i18n.db", default_mode="demo")

    with TestClient(app) as client:
        # 1. Default English mode returns available_dates and active_as_of without manual input
        r_en = client.get("/api/v1/cockpit?lang=en")
        assert r_en.status_code == 200
        data_en = r_en.json()
        assert len(data_en["available_dates"]) >= 200
        assert data_en["active_as_of"] == data_en["available_dates"][0]
        assert not _CJK_RE.search(data_en["snapshot"]["headline"])

        # 2. Chinese mode (lang=zh) localizes headlines, modules, indicators, checklists, and scenarios
        r_scen_zh = client.get("/api/v1/scenarios?lang=zh")
        assert r_scen_zh.status_code == 200
        assert _CJK_RE.search(r_scen_zh.json()["scenarios"]["balanced"])

        r_zh = client.get("/api/v1/cockpit?lang=zh")
        assert r_zh.status_code == 200
        snap_zh = r_zh.json()["snapshot"]
        assert _CJK_RE.search(snap_zh["headline"])
        assert _CJK_RE.search(snap_zh["modules"]["broad_market"]["title"])
        m01_zh = snap_zh["modules"]["broad_market"]["readings"][0]
        assert _CJK_RE.search(m01_zh["name"])
        assert _CJK_RE.search(m01_zh["interpretation"])
        chk_zh = snap_zh["modules"]["dividend_defense"]["checklist"][0]
        assert _CJK_RE.search(chk_zh["title"])

        # 3. Verifying unified 6-tier window dropdown (7D / 30D / 90D / 180D / 1Y / 3Y) and historical date selection
        r_root = client.get("/")
        assert 'id="date-quick-bar"' not in r_root.text
        assert 'id="window-select"' in r_root.text
        for win_v in ("7", "30", "90", "180", "250", "750", "1250"):
            assert f'value="{win_v}"' in r_root.text

        sec0 = snap_zh["sector_rankings"][0]
        assert {"ret_7d_pct", "ret_30d_pct", "ret_90d_pct", "ret_180d_pct", "ret_250d_pct", "ret_750d_pct", "ret_1250d_pct"} <= set(
            sec0.keys()
        )
        assert len(sec0["rrg_trail_ratio"]) >= 200
        assert {"delta_7d", "delta_30d", "delta_90d", "delta_180d", "delta_250d", "delta_750d", "delta_1250d"} <= set(
            m01_zh["extra"].keys()
        )

        hist_date = data_en["available_dates"][30]
        r_hist = client.get(f"/api/v1/cockpit?lang=zh&as_of={hist_date}")
        assert r_hist.status_code == 200
        assert r_hist.json()["active_as_of"] == hist_date
        assert r_hist.json()["snapshot"]["as_of_date"] == hist_date

        # 4. Adding custom Chinese-named sector and stock succeeds while XSS still fails
        r_cn_stk = client.post(
            "/api/v1/universe/stock",
            json={"symbol": "600519.SH", "name": "贵州茅台", "tags": ["consumption"]},
        )
        assert r_cn_stk.status_code == 201

        r_xss = client.post(
            "/api/v1/universe/stock",
            json={"symbol": "600519.SH", "name": "<script>evil()</script>"},
        )
        assert r_xss.status_code == 400
