"""Thin Starlette ASGI HTTP adapter delegating business & cache orchestration to `CockpitService`."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import re
from typing import Any, Callable

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from stock_monitor.domain.enums import BarbellRole
from stock_monitor.domain.signals import sanitize_for_json
from stock_monitor.engine.service import CockpitService
from stock_monitor.i18n import localize_scenarios

_SYMBOL_RE = re.compile(r"^[A-Z0-9_:.-]{2,32}$")
_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9\u4e00-\u9fff _&/().,+-]{1,80}$")
_TAG_RE = re.compile(r"^[a-z0-9_\u4e00-\u9fff-]{1,24}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MAX_BODY_BYTES = 65_536


class SafeJSONResponse(JSONResponse):
    """JSONResponse that strictly converts NaN/Inf to null (valid RFC 8259 JSON)."""

    def render(self, content: Any) -> bytes:
        try:
            return json.dumps(content, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        except (ValueError, TypeError):
            clean = sanitize_for_json(content)
            return json.dumps(clean, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")


class NoCacheStaticFiles(StaticFiles):
    """Serves static JS/CSS/HTML modules with no-cache headers so updates take effect immediately."""

    async def get_response(self, path: str, scope: Any) -> Any:
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache, must-revalidate"
        return resp


def _validate_symbol(raw: Any) -> str:
    val = str(raw or "").strip().upper()
    if not _SYMBOL_RE.match(val):
        raise ValueError(f"Invalid symbol '{raw}'. Allowed characters: A-Z, 0-9, '_', ':', '.', '-'")
    return val


def _validate_name(raw: Any) -> str:
    val = str(raw or "").strip()
    if not _SAFE_NAME_RE.match(val):
        raise ValueError("Invalid display name (1..80 alphanumeric/CJK characters, no HTML tags).")
    return val


def _validate_tags(raw: Any) -> tuple[str, ...]:
    if not raw:
        return ()
    if not isinstance(raw, list) or len(raw) > 12:
        raise ValueError("'tags' must be a list of at most 12 short strings.")
    cleaned: list[str] = []
    for item in raw:
        tag = str(item).strip().lower()
        if not _TAG_RE.match(tag):
            raise ValueError(f"Invalid tag '{item}'.")
        cleaned.append(tag)
    return tuple(cleaned)


async def _parse_json_bounded(request: Request) -> dict[str, Any]:
    raw_bytes = await request.body()
    if len(raw_bytes) > _MAX_BODY_BYTES:
        raise BufferError("Request payload exceeds 64KB limit.")
    data = json.loads(raw_bytes.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("JSON body must be an object.")
    return data


def create_app(
    *,
    config_dir: str | Path | None = None,
    db_path: str | Path | None = None,
    default_mode: str | None = None,
    now_fn: Callable[[], datetime] | None = None,
) -> Starlette:
    """Create Starlette application backed by `CockpitService`."""
    svc = CockpitService(
        config_dir=config_dir,
        db_path=db_path,
        default_mode=default_mode,
        now_fn=now_fn,
    )
    static_dir = Path(__file__).resolve().parent / "static"
    _no_cache_headers = {"Cache-Control": "no-cache, no-store, must-revalidate"}

    async def index_page(_request: Request) -> HTMLResponse:
        html = (static_dir / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(html, headers=_no_cache_headers)

    async def guide_page(_request: Request) -> HTMLResponse:
        html = (static_dir / "guide.html").read_text(encoding="utf-8")
        return HTMLResponse(html, headers=_no_cache_headers)

    async def architecture_page(_request: Request) -> HTMLResponse:
        arch_path = Path(__file__).resolve().parents[3] / "docs" / "architecture_guide.html"
        if not arch_path.exists():
            return HTMLResponse("Architecture blueprint not found.", status_code=404)
        return HTMLResponse(arch_path.read_text(encoding="utf-8"), headers=_no_cache_headers)

    async def favicon_ico(_request: Request) -> FileResponse:
        return FileResponse(
            static_dir / "favicon.ico",
            media_type="image/x-icon",
            headers={"Cache-Control": "no-cache, must-revalidate"},
        )

    async def catalog_api(request: Request) -> SafeJSONResponse:
        lang = request.query_params.get("lang", "zh")
        payload = await run_in_threadpool(svc.get_catalog_payload, lang=lang)
        return SafeJSONResponse(payload)

    async def health_api(_request: Request) -> SafeJSONResponse:
        return SafeJSONResponse(
            {
                "status": "ok",
                "mode": svc.active_scenario,
                "last_synced_at": svc.last_synced_at,
            }
        )

    async def scenarios_api(request: Request) -> SafeJSONResponse:
        lang = request.query_params.get("lang", "en").lower()
        return SafeJSONResponse(
            {
                "scenarios": localize_scenarios(svc.scenarios, lang=lang),
                "active": svc.active_scenario,
            }
        )

    async def sync_live_api(request: Request) -> SafeJSONResponse:
        lang = request.query_params.get("lang", "zh").lower()
        try:
            payload = await run_in_threadpool(
                svc.get_cockpit_payload,
                lang=lang,
                force_manual_sync=True,
            )
        except Exception as exc:
            return SafeJSONResponse({"error": f"Live sync failed: {exc}"}, status_code=502)
        return SafeJSONResponse(payload)

    async def cockpit_api(request: Request) -> Response:
        scen = request.query_params.get("scenario", svc.active_scenario)
        lang = request.query_params.get("lang", "en").lower()
        force_refresh = request.query_params.get("refresh", "0") == "1"
        if scen not in svc.scenarios and scen != "live":
            return SafeJSONResponse({"error": f"Unknown scenario '{scen}'"}, status_code=400)
        as_of = request.query_params.get("as_of")
        if as_of and not _DATE_RE.match(as_of):
            return SafeJSONResponse({"error": "Invalid as_of date format (expected YYYY-MM-DD)"}, status_code=400)
        payload, etag = await run_in_threadpool(
            svc.get_cockpit_response,
            scenario=scen,
            lang=lang,
            as_of=as_of,
            force_refresh=force_refresh,
        )
        if not force_refresh and request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers={"ETag": etag, "Cache-Control": "no-cache"})
        return SafeJSONResponse(payload, headers={"ETag": etag, "Cache-Control": "no-cache"})

    async def universe_list_api(_request: Request) -> SafeJSONResponse:
        assets = await run_in_threadpool(svc.universe.list_assets)
        return SafeJSONResponse({"assets": [a.to_dict() for a in assets]})

    async def add_sector_api(request: Request) -> SafeJSONResponse:
        try:
            body = await _parse_json_bounded(request)
            symbol = _validate_symbol(body.get("symbol"))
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

        spec, snap_dict = await run_in_threadpool(
            svc.add_sector,
            symbol=symbol,
            name=name,
            members=members,
            include_in_barbell=include_barbell,
            barbell_role=role,
            tags=tags,
        )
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

        spec, snap_dict = await run_in_threadpool(
            svc.add_stock,
            symbol=symbol,
            name=name,
            parent_sector=parent_clean,
            tags=tags,
        )
        return SafeJSONResponse({"status": "created", "asset": spec.to_dict(), "snapshot": snap_dict}, status_code=201)

    async def remove_asset_api(request: Request) -> SafeJSONResponse:
        try:
            symbol = _validate_symbol(request.path_params.get("symbol"))
        except ValueError as exc:
            return SafeJSONResponse({"error": str(exc)}, status_code=400)
        snap_dict = await run_in_threadpool(svc.remove_asset, symbol)
        return SafeJSONResponse({"status": "deleted", "symbol": symbol, "snapshot": snap_dict})

    routes = [
        Route("/", endpoint=index_page, methods=["GET"]),
        Route("/guide", endpoint=guide_page, methods=["GET"]),
        Route("/architecture", endpoint=architecture_page, methods=["GET"]),
        Route("/favicon.ico", endpoint=favicon_ico, methods=["GET"]),
        Route("/api/v1/health", endpoint=health_api, methods=["GET"]),
        Route("/api/v1/catalog", endpoint=catalog_api, methods=["GET"]),
        Route("/api/v1/scenarios", endpoint=scenarios_api, methods=["GET"]),
        Route("/api/v1/sync", endpoint=sync_live_api, methods=["POST"]),
        Route("/api/v1/cockpit", endpoint=cockpit_api, methods=["GET"]),
        Route("/api/v1/universe", endpoint=universe_list_api, methods=["GET"]),
        Route("/api/v1/universe/sector", endpoint=add_sector_api, methods=["POST"]),
        Route("/api/v1/universe/stock", endpoint=add_stock_api, methods=["POST"]),
        Route("/api/v1/universe/{symbol:path}", endpoint=remove_asset_api, methods=["DELETE"]),
        Mount("/static", app=NoCacheStaticFiles(directory=str(static_dir)), name="static"),
    ]
    middleware = [Middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)]
    return Starlette(debug=False, routes=routes, middleware=middleware)


def create_default_app() -> Starlette:
    """ASGI factory entrypoint for `uvicorn --factory --reload`."""
    return create_app()
