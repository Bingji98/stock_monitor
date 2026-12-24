"""Integration tests for Click CLI commands and Starlette REST Web API."""

from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner
from starlette.testclient import TestClient

from stock_monitor.cli import cli
from stock_monitor.config import load_app_config
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.web.app import create_app


def test_snapshot_exposes_rrg_trails_and_multi_horizon_scissors_series(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "charts.db")
    store.init_schema()
    cfg = load_app_config()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap = engine.seed_demo_and_compute(scenario="tech_boom_crowded", lookback_days=220)
    snap_dict = snap.to_dict()

    assert len(snap_dict["sector_rankings"]) >= 8
    assert all("rrg_quadrant" in s and "rrg_rs_ratio" in s for s in snap_dict["sector_rankings"])
    m31 = next(r for r in snap_dict["modules"]["barbell"]["readings"] if r["indicator_id"] == "M5.31")
    assert len(m31["extra"]["series_list"]) >= 2


def test_starlette_web_api_cockpit_scenarios_and_dynamic_universe_crud(tmp_path: Path) -> None:
    db_path = tmp_path / "web.db"
    app = create_app(db_path=db_path, default_mode="demo")

    with TestClient(app) as client:
        # 1. Root HTML SPA loads cleanly without any Market Regime Preset dropdown and with Live Refresh button
        r_html = client.get("/")
        assert r_html.status_code == 200
        assert "A-Share Quant Regime" in r_html.text and "Barbell Cockpit" in r_html.text
        assert 'id="scenario-select"' not in r_html.text
        assert 'id="sync-live-btn"' in r_html.text
        assert 'href="/guide"' in r_html.text
        assert 'href="/static/favicon.svg"' in r_html.text
        assert 'href="/favicon.ico"' in r_html.text

        # 1a. Custom favicon assets (SVG, ICO, PNG, Apple Touch Icon) serve cleanly
        r_ico = client.get("/favicon.ico")
        assert r_ico.status_code == 200
        assert "icon" in r_ico.headers.get("content-type", "")
        assert r_ico.content[:4] == b"\x00\x00\x01\x00"

        r_svg = client.get("/static/favicon.svg")
        assert r_svg.status_code == 200
        assert "svg" in r_svg.headers.get("content-type", "")
        assert "<svg" in r_svg.text

        for png_url in ("/static/favicon-32x32.png", "/static/apple-touch-icon.png"):
            r_png = client.get(png_url)
            assert r_png.status_code == 200
            assert "image/png" in r_png.headers.get("content-type", "")
            assert r_png.content[:4] == b"\x89PNG"

        # 1b. Bilingual Indicator Encyclopedia page & Catalog API
        r_guide = client.get("/guide")
        assert r_guide.status_code == 200
        assert 'id="guide-catalog-root"' in r_guide.text
        assert 'href="/static/favicon.svg"' in r_guide.text

        r_cat_zh = client.get("/api/v1/catalog?lang=zh")
        assert r_cat_zh.status_code == 200
        cat_zh = r_cat_zh.json()
        assert cat_zh["lang"] == "zh"
        assert cat_zh["total_items"] == 56
        assert len(cat_zh["modules"]) == 6

        r_cat_en = client.get("/api/v1/catalog?lang=en")
        assert r_cat_en.status_code == 200
        assert r_cat_en.json()["lang"] == "en"

        # 2. Health & Scenarios
        r_health = client.get("/api/v1/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        r_scen = client.get("/api/v1/scenarios")
        assert r_scen.status_code == 200
        assert "tech_boom_crowded" in r_scen.json()["scenarios"]

        # 3. Cockpit JSON with embedded charts & all 5 modules
        r_cockpit = client.get("/api/v1/cockpit?scenario=dividend_crowded_trap")
        assert r_cockpit.status_code == 200
        payload = r_cockpit.json()
        assert set(payload["snapshot"]["modules"].keys()) == {
            "broad_market",
            "smart_money",
            "tech_offense",
            "dividend_defense",
            "barbell",
        }
        assert "charts" not in payload

        # 4. Invalid symbol, invalid tag, malformed JSON, and oversized payload rejected cleanly
        r_bad = client.post(
            "/api/v1/universe/stock",
            json={"symbol": "<script>alert(1)</script>", "name": "Bad"},
        )
        assert r_bad.status_code == 400

        r_bad_tag = client.post(
            "/api/v1/universe/stock",
            json={"symbol": "600519.SH", "name": "Moutai", "tags": ["<bad_tag>"]},
        )
        assert r_bad_tag.status_code == 400

        r_malformed = client.post(
            "/api/v1/universe/stock",
            content=b"{not-valid-json",
            headers={"Content-Type": "application/json"},
        )
        assert r_malformed.status_code == 400

        r_oversized = client.post(
            "/api/v1/universe/stock",
            content=b"x" * 70_000,
            headers={"Content-Type": "application/json"},
        )
        assert r_oversized.status_code == 413

        # 5. Dynamically add a custom sector AND a custom individual stock via REST API
        r_add_sec = client.post(
            "/api/v1/universe/sector",
            json={
                "symbol": "SECTOR:DEFENSE_AERO",
                "name": "Aerospace & Defense",
                "members": ["600893.SH", "000768.SZ"],
                "tags": ["defense_tech"],
            },
        )
        assert r_add_sec.status_code == 201
        sec_syms = {s["symbol"] for s in r_add_sec.json()["snapshot"]["sector_rankings"]}
        assert "SECTOR:DEFENSE_AERO" in sec_syms

        r_add_stk = client.post(
            "/api/v1/universe/stock",
            json={
                "symbol": "603019.SH",
                "name": "Sugon Information Industry",
                "parent_sector": "SECTOR:COMPUTING",
                "tags": ["ai_server"],
            },
        )
        assert r_add_stk.status_code == 201
        stk_syms = {s["symbol"] for s in r_add_stk.json()["snapshot"]["stock_diagnostics"]}
        assert "603019.SH" in stk_syms

        # 6. Remove custom stock
        r_del = client.delete("/api/v1/universe/603019.SH")
        assert r_del.status_code == 200
        r_uni = client.get("/api/v1/universe")
        assert "603019.SH" not in {a["symbol"] for a in r_uni.json()["assets"]}


def test_starlette_web_live_mode_refresh_and_manual_sync(tmp_path: Path, monkeypatch) -> None:
    from datetime import datetime, timedelta, timezone

    cst = timezone(timedelta(hours=8))
    clock = [datetime(2026, 11, 30, 14, 0, 0, tzinfo=cst)]
    db_path = tmp_path / "live_web.db"
    sync_calls: list[bool] = []

    def _fake_sync(self: DashboardEngine, *, fast_incremental: bool = False):
        sync_calls.append(fast_incremental)
        snap = self.seed_demo_and_compute(scenario="balanced", lookback_days=210)
        self.store.save_cockpit_snapshot(snap.as_of_date, "live", snap.to_dict())
        return snap, {"latest_trade_date": snap.as_of_date, "synced_at": "2026-11-30 14:00:05", "all_a_stock_count": 5320}

    monkeypatch.setattr(DashboardEngine, "sync_realtime_and_compute", _fake_sync)
    app = create_app(db_path=db_path, default_mode="live", now_fn=lambda: clock[0])

    with TestClient(app) as client:
        # 1. Cold DB page refresh triggers full bootstrap (fast_incremental=False)
        r1 = client.get("/api/v1/cockpit?lang=zh&refresh=1")
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["scenario"] == "live" and d1["cache_hit"] is False
        assert sync_calls == [False]

        # 2. Rapid F5 within 30s intraday hits SQLite TTL cache without calling upstream sync!
        clock[0] = datetime.now(cst) + timedelta(seconds=5)
        r_ttl = client.get("/api/v1/cockpit?lang=zh&refresh=1")
        assert r_ttl.status_code == 200
        assert r_ttl.json()["cache_hit"] is True
        assert sync_calls == [False]

        # 3. Manual Refresh Live Data button ALWAYS bypasses cache and forces live sync (fast_incremental=True)
        r2 = client.post("/api/v1/sync?lang=zh")
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["scenario"] == "live" and d2["cache_hit"] is False
        assert d2["sync_reason"] == "manual_force_sync"
        assert sync_calls == [False, True]


def test_click_cli_end_to_end_commands(tmp_path: Path) -> None:
    db_file = str(tmp_path / "cli.db")
    runner = CliRunner()

    res_init = runner.invoke(cli, ["--db-path", db_file, "demo-init", "--scenario", "tech_ice_bottom", "--days", "200"])
    assert res_init.exit_code == 0
    assert "Snapshot computed" in res_init.output

    res_add_sec = runner.invoke(
        cli,
        [
            "--db-path",
            db_file,
            "universe",
            "add-sector",
            "--symbol",
            "SECTOR:SOLAR",
            "--name",
            "Solar & Energy Storage",
            "--members",
            "601012.SH,300274.SZ",
        ],
    )
    assert res_add_sec.exit_code == 0

    res_add_stk = runner.invoke(
        cli,
        [
            "--db-path",
            db_file,
            "universe",
            "add-stock",
            "--symbol",
            "601012.SH",
            "--name",
            "LONGi Green Energy",
            "--parent-sector",
            "SECTOR:SOLAR",
        ],
    )
    assert res_add_stk.exit_code == 0

    res_list = runner.invoke(cli, ["--db-path", db_file, "universe", "list"])
    assert res_list.exit_code == 0
    assert "SECTOR:SOLAR" in res_list.output
    assert "601012.SH" in res_list.output

    res_status = runner.invoke(cli, ["--db-path", db_file, "status"])
    assert res_status.exit_code == 0
    assert "Master Signal" in res_status.output and "Regime State" in res_status.output
    assert "Target Allocation" not in res_status.output
