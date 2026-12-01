"""Integration tests for Click CLI commands, Plotly chart builders, and Starlette REST Web API."""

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
from stock_monitor.web.charts import (
    build_allocation_donut_spec,
    build_barbell_scissors_spec,
    build_rrg_quadrant_spec,
)


def test_plotly_chart_builders_produce_valid_english_specs(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "charts.db")
    store.init_schema()
    cfg = load_app_config()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap = engine.seed_demo_and_compute(scenario="tech_boom_crowded", lookback_days=220)
    snap_dict = snap.to_dict()

    rrg = build_rrg_quadrant_spec(snap_dict["sector_rankings"])
    donut = build_allocation_donut_spec(snap_dict)
    scissors = build_barbell_scissors_spec(snap_dict["modules"]["barbell"])

    assert "data" in rrg and "layout" in rrg
    assert "data" in donut and len(donut["data"]) == 1
    assert "data" in scissors


def test_starlette_web_api_cockpit_scenarios_and_dynamic_universe_crud(tmp_path: Path) -> None:
    db_path = tmp_path / "web.db"
    app = create_app(db_path=db_path)

    with TestClient(app) as client:
        # 1. Root HTML SPA loads cleanly in English
        r_html = client.get("/")
        assert r_html.status_code == 200
        assert "A-Share Quant Regime" in r_html.text and "Barbell Cockpit" in r_html.text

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
        assert "charts" in payload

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
    assert "Recommended Regime" in res_status.output
