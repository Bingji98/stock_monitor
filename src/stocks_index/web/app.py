"""Starlette ASGI web application exposing REST endpoints and English Quant Terminal SPA."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from stocks_index.config import AppConfig, load_app_config
from stocks_index.data.sources.demo_source import DEMO_SCENARIOS, DemoScenarioSource
from stocks_index.data.sqlite_store import SQLiteStore
from stocks_index.data.universe_store import UniverseStore
from stocks_index.domain.enums import AssetClass, BarbellRole, ExchangeCalendar
from stocks_index.domain.market_data import infer_board_type
from stocks_index.domain.universe import AssetSpec
from stocks_index.engine.runner import DashboardEngine
from stocks_index.web.charts import (
    build_allocation_donut_spec,
    build_barbell_scissors_spec,
    build_rrg_quadrant_spec,
)

_SYMBOL_RE = re.compile(r"^[A-Z0-9_:.-]{2,32}$")
_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9 _&/().,+-]{2,80}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _validate_symbol(raw: Any) -> str:
    s = str(raw or "").strip().upper()
    if not _SYMBOL_RE.match(s):
        raise ValueError(f"Invalid symbol '{raw}'. Expected uppercase ticker or SECTOR:NAME (2-32 chars).")
    return s


def _validate_name(raw: Any) -> str:
    s = str(raw or "").strip()
    if not _SAFE_NAME_RE.match(s):
        raise ValueError("Invalid display name. Use 2-80 safe English alphanumeric/punctuation characters.")
    return s


def create_app(
    *,
    config_dir: str | Path | None = None,
    db_path: str | Path | None = None,
) -> Starlette:
    """Create Starlette application wired to SQLiteStore, UniverseStore, and DashboardEngine."""
    cfg: AppConfig = load_app_config(config_dir)
    resolved_db = Path(db_path) if db_path else (cfg.config_dir.parent / str(cfg.storage.get("sqlite_path", "data/stocks_index.db")))
    store = SQLiteStore(resolved_db)
    store.init_schema()
    universe = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=universe)

    state_box: dict[str, str] = {"active_scenario": "balanced"}
    static_dir = Path(__file__).resolve().parent / "static"

    def _ensure_seeded(scenario: str) -> dict[str, Any]:
        snap_dict = store.load_latest_cockpit_snapshot(scenario=scenario)
        if snap_dict is None:
            snap = engine.seed_demo_and_compute(scenario=scenario, lookback_days=280)
            snap_dict = snap.to_dict()
        return snap_dict

    async def index_page(_request: Request) -> HTMLResponse:
        html = (static_dir / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(html)

    async def health_api(_request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok", "active_scenario": state_box["active_scenario"]})

    async def scenarios_api(_request: Request) -> JSONResponse:
        return JSONResponse({"scenarios": DEMO_SCENARIOS, "active": state_box["active_scenario"]})

    async def cockpit_api(request: Request) -> JSONResponse:
        scen = request.query_params.get("scenario", state_box["active_scenario"])
        if scen not in DEMO_SCENARIOS and scen != "live":
            return JSONResponse({"error": f"Unknown scenario '{scen}'"}, status_code=400)
        as_of = request.query_params.get("as_of")
        if as_of and not _DATE_RE.match(as_of):
            return JSONResponse({"error": "Invalid as_of date format (expected YYYY-MM-DD)"}, status_code=400)

        if scen in DEMO_SCENARIOS:
            state_box["active_scenario"] = scen
            if as_of:
                _ensure_seeded(scen)
                snap_dict = engine.compute_snapshot(scenario=scen, as_of_date=as_of).to_dict()
            else:
                # Recompute if universe changed or load cached scenario
                snap_dict = _ensure_seeded(scen)
        else:
            snap_dict = engine.compute_snapshot(scenario="live", as_of_date=as_of).to_dict()

        charts = {
            "rrg": build_rrg_quadrant_spec(snap_dict["sector_rankings"]),
            "allocation": build_allocation_donut_spec(snap_dict),
            "scissors": build_barbell_scissors_spec(snap_dict["modules"]["barbell"]),
        }
        return JSONResponse({"scenario": scen, "snapshot": snap_dict, "charts": charts})

    async def universe_list_api(_request: Request) -> JSONResponse:
        assets = [a.to_dict() for a in universe.list_assets()]
        return JSONResponse({"assets": assets})

    async def add_sector_api(request: Request) -> JSONResponse:
        try:
            body = await request.json()
            symbol = _validate_symbol(body.get("symbol"))
            if not symbol.startswith("SECTOR:"):
                symbol = f"SECTOR:{symbol}"
            name = _validate_name(body.get("name"))
            raw_members = body.get("members") or []
            if not isinstance(raw_members, list) or len(raw_members) == 0:
                raise ValueError("Provide at least one constituent stock ticker in 'members'.")
            members = tuple(_validate_symbol(m) for m in raw_members)
            include_barbell = bool(body.get("include_in_barbell", False))
            role = BarbellRole(body.get("barbell_role", "watchlist"))
            tags = tuple(str(t).strip().lower() for t in (body.get("tags") or []) if str(t).strip())
        except Exception as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

        spec = AssetSpec(
            symbol=symbol,
            name=name,
            asset_class=AssetClass.SECTOR_BASKET,
            calendar=ExchangeCalendar.SSE,
            barbell_role=role,
            include_in_barbell=include_barbell,
            members=members,
            tags=tags,
        )
        universe.upsert_asset(spec)
        scen = state_box["active_scenario"]
        DemoScenarioSource(scenario=scen, lookback_days=280).ingest_all(store, universe.list_assets())
        snap_dict = engine.compute_snapshot(scenario=scen).to_dict()
        return JSONResponse({"status": "created", "asset": spec.to_dict(), "snapshot": snap_dict}, status_code=201)

    async def add_stock_api(request: Request) -> JSONResponse:
        try:
            body = await request.json()
            symbol = _validate_symbol(body.get("symbol"))
            name = _validate_name(body.get("name"))
            parent = body.get("parent_sector")
            parent_clean = _validate_symbol(parent) if parent else None
            tags = tuple(str(t).strip().lower() for t in (body.get("tags") or []) if str(t).strip())
        except Exception as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

        spec = AssetSpec(
            symbol=symbol,
            name=name,
            asset_class=AssetClass.EQUITY,
            board=infer_board_type(symbol),
            calendar=ExchangeCalendar.SSE,
            barbell_role=BarbellRole.WATCHLIST,
            include_in_barbell=False,
            parent_sector=parent_clean,
            tags=tags,
        )
        universe.upsert_asset(spec)
        scen = state_box["active_scenario"]
        DemoScenarioSource(scenario=scen, lookback_days=280).ingest_all(store, universe.list_assets())
        snap_dict = engine.compute_snapshot(scenario=scen).to_dict()
        return JSONResponse({"status": "created", "asset": spec.to_dict(), "snapshot": snap_dict}, status_code=201)

    async def remove_asset_api(request: Request) -> JSONResponse:
        try:
            symbol = _validate_symbol(request.path_params.get("symbol"))
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        universe.remove_asset(symbol)
        scen = state_box["active_scenario"]
        snap_dict = engine.compute_snapshot(scenario=scen).to_dict()
        return JSONResponse({"status": "deleted", "symbol": symbol, "snapshot": snap_dict})

    routes = [
        Route("/", endpoint=index_page, methods=["GET"]),
        Route("/api/v1/health", endpoint=health_api, methods=["GET"]),
        Route("/api/v1/scenarios", endpoint=scenarios_api, methods=["GET"]),
        Route("/api/v1/cockpit", endpoint=cockpit_api, methods=["GET"]),
        Route("/api/v1/universe", endpoint=universe_list_api, methods=["GET"]),
        Route("/api/v1/universe/sector", endpoint=add_sector_api, methods=["POST"]),
        Route("/api/v1/universe/stock", endpoint=add_stock_api, methods=["POST"]),
        Route("/api/v1/universe/{symbol:path}", endpoint=remove_asset_api, methods=["DELETE"]),
        Mount("/static", app=StaticFiles(directory=str(static_dir)), name="static"),
    ]
    return Starlette(debug=False, routes=routes)
