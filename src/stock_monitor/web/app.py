"""Starlette ASGI web application exposing live market sync, REST API, and Quant Cockpit SPA."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import json
import re
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from stock_monitor.catalog import INDICATORS_CATALOG, render_catalog
from stock_monitor.config import AppConfig, load_app_config
from stock_monitor.data.sources.live_source import evaluate_live_cache_policy
from stock_monitor.data.sqlite_store import SQLiteStore, sanitize_for_json
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import AssetClass, BarbellRole, ExchangeCalendar
from stock_monitor.domain.market_data import infer_board_type
from stock_monitor.domain.signals import SNAPSHOT_SCHEMA_VERSION, validate_snapshot_contract
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.i18n import localize_scenarios, localize_snapshot
from stock_monitor.web.charts import (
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


class NoCacheStaticFiles(StaticFiles):
    """Serves ES modules & CSS with `Cache-Control: no-cache` so ETag revalidation prevents stale assets."""

    async def get_response(self, path: str, scope: Any) -> Response:
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache"
        return resp


def _validate_symbol(raw: Any) -> str:
    s = str(raw or "").strip().upper()
    if not _SYMBOL_RE.match(s):
        raise ValueError(f"Invalid symbol '{raw}'. Expected uppercase ticker or SECTOR:NAME (2-32 chars).")
    return s


def _validate_name(raw: Any) -> str:
    s = str(raw or "").strip()
    if not _SAFE_NAME_RE.match(s):
        raise ValueError("Invalid display name. Use 1-80 safe alphanumeric/Chinese/punctuation characters.")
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
            raise ValueError(f"Invalid tag '{ts}'. Use alphanumeric, Chinese, hyphen, or underscore.")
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


_CST = timezone(timedelta(hours=8))


def create_app(
    *,
    config_dir: str | Path | None = None,
    db_path: str | Path | None = None,
    default_mode: str | None = None,
    now_fn: Callable[[], datetime] | None = None,
) -> Starlette:
    """Create Starlette application wired to SQLiteStore, UniverseStore, and DashboardEngine."""
    cfg: AppConfig = load_app_config(config_dir)
    resolved_db = Path(db_path) if db_path else (cfg.config_dir.parent / str(cfg.storage.get("sqlite_path", "data/stock_monitor.db")))
    store = SQLiteStore(resolved_db)
    store.init_schema()
    universe = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=universe)
    scenarios = engine.available_scenarios()
    demo_engines: dict[str, DashboardEngine] = {}

    def _get_demo_engine(scen: str) -> DashboardEngine:
        d_eng = demo_engines.get(scen)
        if d_eng is None:
            demo_db = resolved_db.with_name(f"{resolved_db.stem}_demo_{scen}.db")
            d_store = SQLiteStore(demo_db)
            d_store.init_schema()
            d_eng = DashboardEngine(cfg=cfg, store=d_store, universe=universe)
            demo_engines[scen] = d_eng
        return d_eng

    def _active_engine(scen: str) -> DashboardEngine:
        return engine if scen == "live" else _get_demo_engine(scen)

    def _now_cst() -> datetime:
        return (now_fn() if now_fn else datetime.now(_CST)).astimezone(_CST)

    configured_mode = default_mode or str(cfg.ingest.get("default_source", "live"))
    initial_scen = "live" if configured_mode == "live" else "balanced"
    init_meta = store.load_latest_cockpit_snapshot_meta("live")
    init_sync_str = (
        init_meta[2].astimezone(_CST).strftime("%Y-%m-%d %H:%M:%S")
        if init_meta is not None
        else _now_cst().strftime("%Y-%m-%d %H:%M:%S")
    )
    state_box: dict[str, str] = {
        "active_scenario": initial_scen,
        "last_synced_at": init_sync_str,
    }
    static_dir = Path(__file__).resolve().parent / "static"

    core_indicator_ids = frozenset(
        item.indicator_id for item in INDICATORS_CATALOG if item.category == "core_indicator"
    )

    def _ensure_demo_seeded(scenario: str) -> dict[str, Any]:
        d_eng = _get_demo_engine(scenario)
        snap_dict = d_eng.store.load_latest_cockpit_snapshot(scenario=scenario)
        if not validate_snapshot_contract(snap_dict, required_indicator_ids=core_indicator_ids):
            snap = d_eng.seed_demo_and_compute(scenario=scenario, lookback_days=280)
            snap_dict = snap.to_dict()
        return snap_dict

    def _is_live_snapshot_current_schema(snap_payload: dict[str, Any] | None) -> bool:
        """Validate cached live snapshot against catalog indicator IDs, history contract & margin tables."""
        if not validate_snapshot_contract(
            snap_payload,
            required_indicator_ids=core_indicator_ids,
            require_non_null_ids=("M1.11", "M1.12", "M3.25"),
        ):
            return False
        if len(store.read_margin_market()) < 60 or len(store.read_margin_equities()) < 60:
            return False
        return True

    def _get_or_sync_live(*, force_manual: bool = False, auto_refresh: bool = False) -> tuple[dict[str, Any], bool, str]:
        meta = store.load_latest_cockpit_snapshot_meta(scenario="live")
        row_cnt, max_dt = store.get_breadth_stats()
        schema_ok = _is_live_snapshot_current_schema(meta[0] if meta is not None else None)

        if force_manual:
            snap, telemetry = engine.sync_realtime_and_compute(fast_incremental=(meta is not None))
            state_box["last_synced_at"] = str(telemetry.get("synced_at", _now_cst().strftime("%Y-%m-%d %H:%M:%S")))
            return snap.to_dict(), False, "manual_force_sync"

        if meta is not None and schema_ok and not auto_refresh:
            state_box["last_synced_at"] = meta[2].astimezone(_CST).strftime("%Y-%m-%d %H:%M:%S")
            return meta[0], True, "historical_cache"

        if schema_ok:
            use_cache, reason = evaluate_live_cache_policy(
                row_cnt,
                max_dt,
                meta[2] if meta is not None else None,
                now_cst=_now_cst(),
                ttl_seconds=30.0,
            )
            if use_cache and meta is not None:
                state_box["last_synced_at"] = meta[2].astimezone(_CST).strftime("%Y-%m-%d %H:%M:%S")
                return meta[0], True, reason
        else:
            reason = "schema_upgrade_backfill"

        snap, telemetry = engine.sync_realtime_and_compute(fast_incremental=(meta is not None))
        state_box["last_synced_at"] = str(telemetry.get("synced_at", _now_cst().strftime("%Y-%m-%d %H:%M:%S")))
        return snap.to_dict(), False, reason

    _NO_CACHE_HEADERS = {"Cache-Control": "no-cache, no-store, must-revalidate"}

    async def index_page(_request: Request) -> HTMLResponse:
        html = (static_dir / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(html, headers=_NO_CACHE_HEADERS)

    async def guide_page(_request: Request) -> HTMLResponse:
        html = (static_dir / "guide.html").read_text(encoding="utf-8")
        return HTMLResponse(html, headers=_NO_CACHE_HEADERS)

    async def catalog_api(request: Request) -> SafeJSONResponse:
        lang = request.query_params.get("lang", "zh").strip().lower()
        lang_norm = "zh" if lang.startswith("zh") else "en"
        scen = state_box["active_scenario"]
        act_store = _active_engine(scen).store
        raw_snap = act_store.load_latest_cockpit_snapshot(scenario=scen)
        if scen == "live" and not _is_live_snapshot_current_schema(raw_snap):
            try:
                raw_snap, _, _ = _get_or_sync_live(force_manual=False, auto_refresh=False)
            except Exception:
                raw_snap = raw_snap or store.load_latest_cockpit_snapshot(scenario="live")
        elif raw_snap is None:
            raw_snap = store.load_latest_cockpit_snapshot(scenario="live")
        loc_snap = localize_snapshot(raw_snap, lang_norm) if raw_snap is not None else None
        payload = render_catalog(cfg, lang=lang_norm, snapshot_dict=loc_snap)
        return SafeJSONResponse(payload)

    async def health_api(_request: Request) -> SafeJSONResponse:
        return SafeJSONResponse(
            {
                "status": "ok",
                "mode": state_box["active_scenario"],
                "last_synced_at": state_box["last_synced_at"],
            }
        )

    async def scenarios_api(request: Request) -> SafeJSONResponse:
        lang = request.query_params.get("lang", "en").lower()
        return SafeJSONResponse(
            {
                "scenarios": localize_scenarios(scenarios, lang=lang),
                "active": state_box["active_scenario"],
            }
        )

    async def sync_live_api(request: Request) -> SafeJSONResponse:
        lang = request.query_params.get("lang", "zh").lower()
        state_box["active_scenario"] = "live"
        try:
            snap_dict, cache_hit, sync_reason = _get_or_sync_live(force_manual=True)
        except Exception as exc:
            return SafeJSONResponse({"error": f"Live sync failed: {exc}"}, status_code=502)

        sse_dates = [d.strftime("%Y-%m-%d") for d in reversed(engine.provider.get_sse_dates())]
        active_as_of = snap_dict.get("as_of_date") or (sse_dates[0] if sse_dates else "")
        localized_snap = localize_snapshot(snap_dict, lang=lang)
        charts = {
            "rrg": build_rrg_quadrant_spec(localized_snap["sector_rankings"]),
            "scissors": build_barbell_scissors_spec(localized_snap["modules"]["barbell"]),
        }
        return SafeJSONResponse(
            {
                "scenario": "live",
                "lang": lang,
                "last_synced_at": state_box["last_synced_at"],
                "cache_hit": cache_hit,
                "sync_reason": sync_reason,
                "active_as_of": active_as_of,
                "available_dates": sse_dates,
                "snapshot": localized_snap,
                "charts": charts,
            }
        )

    async def cockpit_api(request: Request) -> SafeJSONResponse:
        scen = request.query_params.get("scenario", state_box["active_scenario"])
        lang = request.query_params.get("lang", "en").lower()
        force_refresh = request.query_params.get("refresh", "0") == "1"
        if scen not in scenarios and scen != "live":
            return SafeJSONResponse({"error": f"Unknown scenario '{scen}'"}, status_code=400)
        as_of = request.query_params.get("as_of")
        if as_of and not _DATE_RE.match(as_of):
            return SafeJSONResponse({"error": "Invalid as_of date format (expected YYYY-MM-DD)"}, status_code=400)

        cache_hit = False
        sync_reason = "demo"
        act_eng = _active_engine(scen)
        if scen == "live":
            state_box["active_scenario"] = "live"
            base_snap, cache_hit, sync_reason = _get_or_sync_live(
                force_manual=False,
                auto_refresh=(force_refresh and not as_of),
            )
            snap_dict = (
                act_eng.compute_snapshot(scenario="live", as_of_date=as_of).to_dict()
                if as_of
                else base_snap
            )
        else:
            state_box["active_scenario"] = scen
            base_snap = _ensure_demo_seeded(scen)
            snap_dict = (
                act_eng.compute_snapshot(scenario=scen, as_of_date=as_of).to_dict()
                if as_of
                else base_snap
            )

        sse_dates = [d.strftime("%Y-%m-%d") for d in reversed(act_eng.provider.get_sse_dates())]
        active_as_of = snap_dict.get("as_of_date") or (sse_dates[0] if sse_dates else "")
        localized_snap = localize_snapshot(snap_dict, lang=lang)

        charts = {
            "rrg": build_rrg_quadrant_spec(localized_snap["sector_rankings"]),
            "scissors": build_barbell_scissors_spec(localized_snap["modules"]["barbell"]),
        }
        return SafeJSONResponse(
            {
                "scenario": scen,
                "lang": lang,
                "last_synced_at": state_box["last_synced_at"],
                "cache_hit": cache_hit,
                "sync_reason": sync_reason,
                "active_as_of": active_as_of,
                "available_dates": sse_dates,
                "snapshot": localized_snap,
                "charts": charts,
            }
        )

    async def universe_list_api(_request: Request) -> SafeJSONResponse:
        assets = [a.to_dict() for a in universe.list_assets()]
        return SafeJSONResponse({"assets": assets})

    def _refresh_after_universe_mutation() -> dict[str, Any]:
        scen = state_box["active_scenario"]
        if scen == "live":
            snap, telemetry = engine.sync_realtime_and_compute(fast_incremental=False)
            state_box["last_synced_at"] = str(telemetry.get("synced_at", state_box["last_synced_at"]))
            return snap.to_dict()
        return _get_demo_engine(scen).seed_demo_and_compute(scenario=scen, lookback_days=280).to_dict()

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
        snap_dict = _refresh_after_universe_mutation()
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
        snap_dict = _refresh_after_universe_mutation()
        return SafeJSONResponse({"status": "created", "asset": spec.to_dict(), "snapshot": snap_dict}, status_code=201)

    async def remove_asset_api(request: Request) -> SafeJSONResponse:
        try:
            symbol = _validate_symbol(request.path_params.get("symbol"))
        except ValueError as exc:
            return SafeJSONResponse({"error": str(exc)}, status_code=400)
        universe.remove_asset(symbol)
        scen = state_box["active_scenario"]
        snap_dict = _active_engine(scen).compute_snapshot(scenario=scen).to_dict()
        return SafeJSONResponse({"status": "deleted", "symbol": symbol, "snapshot": snap_dict})

    routes = [
        Route("/", endpoint=index_page, methods=["GET"]),
        Route("/guide", endpoint=guide_page, methods=["GET"]),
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
    return Starlette(debug=False, routes=routes)


def create_default_app() -> Starlette:
    """ASGI factory entrypoint for `uvicorn --factory --reload`."""
    return create_app()
