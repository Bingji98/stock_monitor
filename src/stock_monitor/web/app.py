"""Starlette ASGI web application exposing REST endpoints and English Quant Terminal SPA."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from stock_monitor.config import AppConfig, load_app_config
from stock_monitor.data.sqlite_store import SQLiteStore, sanitize_for_json
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import AssetClass, BarbellRole, ExchangeCalendar
from stock_monitor.domain.market_data import infer_board_type
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.i18n import localize_scenarios, localize_snapshot
from stock_monitor.web.charts import (
    build_allocation_donut_spec,
    build_barbell_scissors_spec,
    build_rrg_quadrant_spec,
)

_SYMBOL_RE = re.compile(r"^[A-Z0-9_:.-]{2,32}$")
_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9\u4e00-\u9fff _&/().,+-]{1,80}$")
_TAG_RE = re.compile(r"^[a-z0-9_\u4e00-\u9fff-]{1,24}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MAX_BODY_BYTES = 65_536


class SafeJSONResponse(Response):
    """RFC 8259 strict JSON response converting residual NaN/Inf floats into null."""

    media_type = "application/json"

    def render(self, content: Any) -> bytes:
        clean = sanitize_for_json(content)
        return json.dumps(clean, ensure_ascii=False, allow_nan=False).encode("utf-8")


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


def _validate_tags(raw_tags: Any) -> tuple[str, ...]:
    if raw_tags is None:
        return ()
    if not isinstance(raw_tags, list) or len(raw_tags) > 10:
        raise ValueError("Tags must be a list of at most 10 items.")
    cleaned: list[str] = []
    for t in raw_tags:
        ts = str(t).strip().lower()
        if not ts:
            continue
        if not _TAG_RE.match(ts):
            raise ValueError(f"Invalid tag '{ts}'. Use lowercase alphanumeric, hyphen, or underscore.")
        cleaned.append(ts)
    return tuple(cleaned)


async def _parse_json_bounded(request: Request) -> dict[str, Any]:
    raw_bytes = await request.body()
    if len(raw_bytes) > _MAX_BODY_BYTES:
        raise BufferError("Request payload exceeds maximum 64KB size.")
    data = json.loads(raw_bytes.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Expected JSON object payload.")
    return data


def create_app(
    *,
    config_dir: str | Path | None = None,
    db_path: str | Path | None = None,
) -> Starlette:
    """Create Starlette application wired to SQLiteStore, UniverseStore, and DashboardEngine."""
    cfg: AppConfig = load_app_config(config_dir)
    resolved_db = Path(db_path) if db_path else (cfg.config_dir.parent / str(cfg.storage.get("sqlite_path", "data/stock_monitor.db")))
    store = SQLiteStore(resolved_db)
    store.init_schema()
    universe = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=universe)
    scenarios = engine.available_scenarios()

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

    async def health_api(_request: Request) -> SafeJSONResponse:
        return SafeJSONResponse({"status": "ok", "active_scenario": state_box["active_scenario"]})

    async def scenarios_api(request: Request) -> SafeJSONResponse:
        lang = request.query_params.get("lang", "en").lower()
        return SafeJSONResponse(
            {
                "scenarios": localize_scenarios(scenarios, lang=lang),
                "active": state_box["active_scenario"],
            }
        )

    async def cockpit_api(request: Request) -> SafeJSONResponse:
        scen = request.query_params.get("scenario", state_box["active_scenario"])
        lang = request.query_params.get("lang", "en").lower()
        if scen not in scenarios and scen != "live":
            return SafeJSONResponse({"error": f"Unknown scenario '{scen}'"}, status_code=400)
        as_of = request.query_params.get("as_of")
        if as_of and not _DATE_RE.match(as_of):
            return SafeJSONResponse({"error": "Invalid as_of date format (expected YYYY-MM-DD)"}, status_code=400)

        if scen in scenarios:
            state_box["active_scenario"] = scen
            base_snap = _ensure_seeded(scen)
            snap_dict = (
                engine.compute_snapshot(scenario=scen, as_of_date=as_of).to_dict()
                if as_of
                else base_snap
            )
        else:
            snap_dict = engine.compute_snapshot(scenario="live", as_of_date=as_of).to_dict()

        sse_dates = [d.strftime("%Y-%m-%d") for d in reversed(engine.provider.get_sse_dates())]
        active_as_of = snap_dict.get("as_of_date") or (sse_dates[0] if sse_dates else "")
        localized_snap = localize_snapshot(snap_dict, lang=lang)

        charts = {
            "rrg": build_rrg_quadrant_spec(localized_snap["sector_rankings"]),
            "allocation": build_allocation_donut_spec(localized_snap),
            "scissors": build_barbell_scissors_spec(localized_snap["modules"]["barbell"]),
        }
        return SafeJSONResponse(
            {
                "scenario": scen,
                "lang": lang,
                "active_as_of": active_as_of,
                "available_dates": sse_dates,
                "snapshot": localized_snap,
                "charts": charts,
            }
        )

    async def universe_list_api(_request: Request) -> SafeJSONResponse:
        assets = [a.to_dict() for a in universe.list_assets()]
        return SafeJSONResponse({"assets": assets})

    async def add_sector_api(request: Request) -> SafeJSONResponse:
        try:
            body = await _parse_json_bounded(request)
            symbol = _validate_symbol(body.get("symbol"))
            if not symbol.startswith("SECTOR:"):
                symbol = f"SECTOR:{symbol}"
            name = _validate_name(body.get("name"))
            raw_members = body.get("members") or []
            if not isinstance(raw_members, list) or not (1 <= len(raw_members) <= 100):
                raise ValueError("Provide between 1 and 100 constituent stock tickers in 'members'.")
            members = tuple(_validate_symbol(m) for m in raw_members)
            include_barbell = bool(body.get("include_in_barbell", False))
            role = BarbellRole(body.get("barbell_role", "watchlist"))
            tags = _validate_tags(body.get("tags"))
        except BufferError as exc:
            return SafeJSONResponse({"error": str(exc)}, status_code=413)
        except (json.JSONDecodeError, ValueError) as exc:
            return SafeJSONResponse({"error": str(exc)}, status_code=400)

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
        snap_dict = engine.seed_demo_and_compute(scenario=scen, lookback_days=280).to_dict()
        return SafeJSONResponse({"status": "created", "asset": spec.to_dict(), "snapshot": snap_dict}, status_code=201)

    async def add_stock_api(request: Request) -> SafeJSONResponse:
        try:
            body = await _parse_json_bounded(request)
            symbol = _validate_symbol(body.get("symbol"))
            name = _validate_name(body.get("name"))
            parent = body.get("parent_sector")
            parent_clean = _validate_symbol(parent) if parent else None
            tags = _validate_tags(body.get("tags"))
        except BufferError as exc:
            return SafeJSONResponse({"error": str(exc)}, status_code=413)
        except (json.JSONDecodeError, ValueError) as exc:
            return SafeJSONResponse({"error": str(exc)}, status_code=400)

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
        snap_dict = engine.seed_demo_and_compute(scenario=scen, lookback_days=280).to_dict()
        return SafeJSONResponse({"status": "created", "asset": spec.to_dict(), "snapshot": snap_dict}, status_code=201)

    async def remove_asset_api(request: Request) -> SafeJSONResponse:
        try:
            symbol = _validate_symbol(request.path_params.get("symbol"))
        except ValueError as exc:
            return SafeJSONResponse({"error": str(exc)}, status_code=400)
        universe.remove_asset(symbol)
        scen = state_box["active_scenario"]
        snap_dict = engine.compute_snapshot(scenario=scen).to_dict()
        return SafeJSONResponse({"status": "deleted", "symbol": symbol, "snapshot": snap_dict})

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
