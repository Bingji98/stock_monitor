"""Application Service Facade (`engine/service.py`) isolating `web` and `cli` from `data/sources` & storage internals."""

from __future__ import annotations

from datetime import datetime
import hashlib
from pathlib import Path
import threading
from typing import Any, Callable

from stock_monitor.catalog import render_catalog
from stock_monitor.config import AppConfig, load_app_config
from stock_monitor.data.calendar import CST_TZ, evaluate_live_cache_policy
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import AssetClass, BarbellRole, ExchangeCalendar
from stock_monitor.domain.indicator_meta import CORE_INDICATOR_IDS
from stock_monitor.domain.market_data import infer_board_type
from stock_monitor.domain.signals import (
    SNAPSHOT_SCHEMA_VERSION,
    BarbellCockpitSnapshot,
    validate_snapshot_contract,
)
from stock_monitor.domain.unit_registry import UNIT_REGISTRY
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.i18n import localize_snapshot


def build_ui_meta(cfg: AppConfig) -> dict[str, Any]:
    """Build dynamic frontend UI metadata from canonical Python registries and YAML config."""
    non_tick_units = sorted(
        {
            lbl
            for spec in UNIT_REGISTRY.values()
            if not spec.show_on_axis_tick
            for lbl in (spec.code, spec.en_label, spec.zh_label)
            if lbl
        }
    )
    th_b = cfg.thresholds.get("broad", {})
    th_t = cfg.thresholds.get("tech", {})
    return {
        "expected_schema_version": SNAPSHOT_SCHEMA_VERSION,
        "core_indicator_count": len(CORE_INDICATOR_IDS),
        "non_tick_units": non_tick_units,
        "thresholds": {
            "tmt_red_line_pct": float(th_t.get("tmt_crowding_red_pct", 38.5)),
            "tmt_ice_line_pct": float(th_t.get("tmt_crowding_ice_pct", 17.5)),
            "top5_red_line_pct": float(th_b.get("top5_conc_crowded", 48.0)),
            "micro_red_line_pct": float(th_b.get("micro_cap_crowded", 48.0)),
        },
    }


class CockpitService:
    """Unified application service coordinating live/demo snapshots, TTL cache policy, and universe CRUD."""

    def __init__(
        self,
        *,
        config_dir: str | Path | None = None,
        db_path: str | Path | None = None,
        default_mode: str | None = None,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        self.cfg: AppConfig = load_app_config(config_dir)
        self.resolved_db = (
            Path(db_path)
            if db_path
            else (self.cfg.config_dir.parent / str(self.cfg.storage.get("sqlite_path", "data/stock_monitor.db")))
        )
        self.store = SQLiteStore(self.resolved_db)
        self.store.init_schema()
        self.universe = UniverseStore(self.cfg.assets, self.store)
        self.engine = DashboardEngine(cfg=self.cfg, store=self.store, universe=self.universe)
        self.scenarios = self.engine.available_scenarios()
        self._demo_engines: dict[str, DashboardEngine] = {}
        self._now_fn = now_fn
        self._payload_cache: dict[tuple[str, str, str | None], tuple[str, str, dict[str, Any]]] = {}
        self._cache_generation: int = 0
        self._cache_lock = threading.RLock()
        self._sync_lock = threading.RLock()

        configured_mode = default_mode or str(self.cfg.ingest.get("default_source", "live"))
        self.active_scenario = "live" if configured_mode == "live" else "balanced"
        init_stamp = self.store.load_latest_cockpit_snapshot_stamp("live")
        self.last_synced_at = (
            init_stamp[1].astimezone(CST_TZ).strftime("%Y-%m-%d %H:%M:%S")
            if init_stamp is not None
            else self.now_cst().strftime("%Y-%m-%d %H:%M:%S")
        )

    @staticmethod
    def available_scenarios() -> dict[str, str]:
        return DashboardEngine.available_scenarios()

    def now_cst(self) -> datetime:
        return (self._now_fn() if self._now_fn else datetime.now(CST_TZ)).astimezone(CST_TZ)

    def invalidate_payload_cache(self) -> None:
        with self._cache_lock:
            self._cache_generation += 1
            self._payload_cache.clear()

    def seed_demo(self, scenario: str = "balanced", lookback_days: int = 320) -> BarbellCockpitSnapshot:
        with self._sync_lock:
            snap = self.engine.seed_demo_and_compute(scenario=scenario, lookback_days=lookback_days)
            self.invalidate_payload_cache()
            return snap

    def sync_live(self, *, fast_incremental: bool = False) -> tuple[BarbellCockpitSnapshot, dict[str, Any]]:
        with self._sync_lock:
            snap, telemetry = self.engine.sync_realtime_and_compute(fast_incremental=fast_incremental)
            with self._cache_lock:
                self.last_synced_at = str(telemetry.get("synced_at", self.now_cst().strftime("%Y-%m-%d %H:%M:%S")))
            self.invalidate_payload_cache()
            return snap, telemetry

    def backfill_breadth(self, *, max_workers: int = 24) -> tuple[BarbellCockpitSnapshot, dict[str, Any]]:
        with self._sync_lock:
            snap, info = self.engine.backfill_full_breadth_and_compute(max_workers=max_workers)
            with self._cache_lock:
                self.last_synced_at = self.now_cst().strftime("%Y-%m-%d %H:%M:%S")
            self.invalidate_payload_cache()
            return snap, info

    def get_status_snapshot(self, scenario: str | None = None) -> dict[str, Any]:
        snap_dict = self.store.load_latest_cockpit_snapshot(scenario=scenario)
        if validate_snapshot_contract(snap_dict, required_indicator_ids=CORE_INDICATOR_IDS):
            return snap_dict  # type: ignore[return-value]
        row_cnt, _max_dt = self.store.get_breadth_stats()
        if scenario == "live":
            if row_cnt == 0:
                raise ValueError("No live market bars in SQLite. Run `stock-monitor sync` first.")
            return self.engine.compute_snapshot(scenario="live").to_dict()
        if scenario is None and row_cnt > 0:
            eff_scen = "live" if self.store.load_latest_cockpit_snapshot(scenario="live") is not None else "balanced"
            return self.engine.compute_snapshot(scenario=eff_scen).to_dict()
        demo_scen = scenario or "balanced"
        if demo_scen not in self.scenarios:
            raise ValueError(f"Unknown scenario '{demo_scen}'.")
        return self.engine.seed_demo_and_compute(scenario=demo_scen).to_dict()

    def get_catalog_payload(self, lang: str = "zh") -> dict[str, Any]:
        lang_norm = "zh" if lang.strip().lower().startswith("zh") else "en"
        with self._cache_lock:
            scen = self.active_scenario
        if scen == "live":
            raw_snap = self.store.load_latest_cockpit_snapshot(scenario="live")
            if not self.is_live_snapshot_valid(raw_snap):
                try:
                    raw_snap, _, _ = self.get_or_sync_live(force_manual=False, auto_refresh=False)
                except Exception:
                    raw_snap = raw_snap or self.store.load_latest_cockpit_snapshot(scenario="live")
        else:
            raw_snap = self.ensure_demo_seeded(scen)
        loc_snap = localize_snapshot(raw_snap, lang_norm, cfg=self.cfg) if raw_snap is not None else None
        return render_catalog(self.cfg, lang=lang_norm, snapshot_dict=loc_snap)

    def get_demo_engine(self, scenario: str) -> DashboardEngine:
        with self._cache_lock:
            d_eng = self._demo_engines.get(scenario)
            if d_eng is None:
                demo_db = self.resolved_db.with_name(f"{self.resolved_db.stem}_demo_{scenario}.db")
                d_store = SQLiteStore(demo_db)
                d_store.init_schema()
                d_eng = DashboardEngine(cfg=self.cfg, store=d_store, universe=self.universe)
                self._demo_engines[scenario] = d_eng
            return d_eng

    def active_engine(self, scenario: str) -> DashboardEngine:
        return self.engine if scenario == "live" else self.get_demo_engine(scenario)

    def is_live_snapshot_valid(self, snap_payload: dict[str, Any] | None) -> bool:
        if not validate_snapshot_contract(
            snap_payload,
            required_indicator_ids=CORE_INDICATOR_IDS,
            require_non_null_ids=("M1.11", "M1.12", "M3.25"),
        ):
            return False
        if not self.store.has_margin_warmup_rows(60):
            return False
        return True

    def ensure_demo_seeded(self, scenario: str) -> dict[str, Any]:
        d_eng = self.get_demo_engine(scenario)
        snap_dict = d_eng.store.load_latest_cockpit_snapshot(scenario=scenario)
        if not validate_snapshot_contract(snap_dict, required_indicator_ids=CORE_INDICATOR_IDS):
            demo_days = min(320, int(self.cfg.ingest.get("default_lookback_days", 280)))
            snap = d_eng.seed_demo_and_compute(scenario=scenario, lookback_days=demo_days)
            snap_dict = snap.to_dict()
        return snap_dict

    def get_or_sync_live(self, *, force_manual: bool = False, auto_refresh: bool = False) -> tuple[dict[str, Any], bool, str]:
        if force_manual:
            with self._sync_lock:
                has_prior = self.store.load_latest_cockpit_snapshot_stamp(scenario="live") is not None
                snap, telemetry = self.engine.sync_realtime_and_compute(fast_incremental=has_prior)
                with self._cache_lock:
                    self.last_synced_at = str(telemetry.get("synced_at", self.now_cst().strftime("%Y-%m-%d %H:%M:%S")))
                self.invalidate_payload_cache()
                return snap.to_dict(), False, "manual_force_sync"

        def _try_live_cache() -> tuple[dict[str, Any] | None, str, bool]:
            meta = self.store.load_latest_cockpit_snapshot_meta(scenario="live")
            schema_ok = self.is_live_snapshot_valid(meta[0] if meta is not None else None)
            if meta is not None and schema_ok and not auto_refresh:
                with self._cache_lock:
                    self.last_synced_at = meta[2].astimezone(CST_TZ).strftime("%Y-%m-%d %H:%M:%S")
                return meta[0], "historical_cache", True
            if schema_ok:
                row_cnt, max_dt = self.store.get_breadth_stats()
                use_cache, r_str = evaluate_live_cache_policy(
                    row_cnt, max_dt, meta[2] if meta is not None else None, now_cst=self.now_cst(), ttl_seconds=30.0
                )
                if use_cache and meta is not None:
                    with self._cache_lock:
                        self.last_synced_at = meta[2].astimezone(CST_TZ).strftime("%Y-%m-%d %H:%M:%S")
                    return meta[0], r_str, True
                return None, r_str, meta is not None
            return None, "schema_upgrade_backfill", meta is not None

        hit_snap, reason, has_meta = _try_live_cache()
        if hit_snap is not None:
            return hit_snap, True, reason

        with self._sync_lock:
            hit_snap, reason, has_meta = _try_live_cache()
            if hit_snap is not None:
                return hit_snap, True, reason
            snap, telemetry = self.engine.sync_realtime_and_compute(fast_incremental=has_meta)
            with self._cache_lock:
                self.last_synced_at = str(telemetry.get("synced_at", self.now_cst().strftime("%Y-%m-%d %H:%M:%S")))
            self.invalidate_payload_cache()
            return snap.to_dict(), False, reason

    def _current_db_stamp(self, scen: str) -> str:
        if scen == "live":
            stamp_meta = self.store.load_latest_cockpit_snapshot_stamp("live")
            if stamp_meta is not None:
                return f"{stamp_meta[0]}:{stamp_meta[1].isoformat()}:{self._cache_generation}"
        return f"gen:{self._cache_generation}"

    def _compute_etag(self, scen: str, lang: str, active_as_of: str, stamp: str) -> str:
        raw = f"v{SNAPSHOT_SCHEMA_VERSION}|{scen}|{lang}|{active_as_of}|{stamp}|{self.last_synced_at}".encode("utf-8")
        return f'"{hashlib.sha256(raw).hexdigest()[:16]}"'

    def get_cockpit_response(
        self,
        *,
        scenario: str | None = None,
        lang: str = "en",
        as_of: str | None = None,
        force_refresh: bool = False,
        force_manual_sync: bool = False,
    ) -> tuple[dict[str, Any], str]:
        with self._cache_lock:
            scen = "live" if force_manual_sync else (scenario or self.active_scenario)
            cache_key = (scen, lang, as_of)
            pre_gen = self._cache_generation
            stamp = self._current_db_stamp(scen)
            if not force_refresh and not force_manual_sync:
                cached = self._payload_cache.get(cache_key)
                if cached is not None and cached[0] == stamp:
                    self.active_scenario = scen
                    return cached[2], cached[1]

        payload = self._build_cockpit_payload(
            scenario=scen,
            lang=lang,
            as_of=as_of,
            force_refresh=force_refresh,
            force_manual_sync=force_manual_sync,
        )
        with self._cache_lock:
            new_stamp = self._current_db_stamp(payload["scenario"])
            etag = self._compute_etag(payload["scenario"], lang, str(payload.get("active_as_of", "")), new_stamp)
            if force_manual_sync or force_refresh:
                self._payload_cache.clear()
                self._payload_cache[(payload["scenario"], lang, as_of)] = (new_stamp, etag, payload)
            elif self._cache_generation == pre_gen and new_stamp == stamp:
                if len(self._payload_cache) >= 16:
                    self._payload_cache.pop(next(iter(self._payload_cache)))
                self._payload_cache[(payload["scenario"], lang, as_of)] = (new_stamp, etag, payload)
            return payload, etag

    def get_cockpit_payload(
        self,
        *,
        scenario: str | None = None,
        lang: str = "en",
        as_of: str | None = None,
        force_refresh: bool = False,
        force_manual_sync: bool = False,
    ) -> dict[str, Any]:
        payload, _ = self.get_cockpit_response(
            scenario=scenario,
            lang=lang,
            as_of=as_of,
            force_refresh=force_refresh,
            force_manual_sync=force_manual_sync,
        )
        return payload

    def _build_cockpit_payload(
        self,
        *,
        scenario: str | None = None,
        lang: str = "en",
        as_of: str | None = None,
        force_refresh: bool = False,
        force_manual_sync: bool = False,
    ) -> dict[str, Any]:
        with self._cache_lock:
            scen = "live" if force_manual_sync else (scenario or self.active_scenario)
            self.active_scenario = scen
        act_eng = self.active_engine(scen)
        cache_hit = False
        sync_reason = "demo"

        if force_manual_sync:
            snap_dict, cache_hit, sync_reason = self.get_or_sync_live(force_manual=True)
        elif scen == "live":
            base_snap, cache_hit, sync_reason = self.get_or_sync_live(
                force_manual=False,
                auto_refresh=(force_refresh and not as_of),
            )
            snap_dict = (
                act_eng.compute_snapshot(scenario="live", as_of_date=as_of).to_dict()
                if as_of
                else base_snap
            )
        else:
            base_snap = self.ensure_demo_seeded(scen)
            snap_dict = (
                act_eng.compute_snapshot(scenario=scen, as_of_date=as_of).to_dict()
                if as_of
                else base_snap
            )

        sse_dates = [d.strftime("%Y-%m-%d") for d in reversed(act_eng.provider.get_sse_dates())]
        active_as_of = snap_dict.get("as_of_date") or (sse_dates[0] if sse_dates else "")
        localized_snap = localize_snapshot(snap_dict, lang=lang, cfg=self.cfg)
        with self._cache_lock:
            synced_at = self.last_synced_at
        return {
            "scenario": scen,
            "lang": lang,
            "last_synced_at": synced_at,
            "cache_hit": cache_hit,
            "sync_reason": sync_reason,
            "active_as_of": active_as_of,
            "available_dates": sse_dates,
            "ui_meta": build_ui_meta(self.cfg),
            "snapshot": localized_snap,
        }

    def _refresh_after_universe_change(self, recompute_only: bool = False) -> dict[str, Any]:
        with self._sync_lock:
            self.invalidate_payload_cache()
            with self._cache_lock:
                scen = self.active_scenario
            if recompute_only:
                out = self.active_engine(scen).compute_snapshot(scenario=scen).to_dict()
            elif scen == "live":
                if self.store.load_latest_cockpit_snapshot_stamp(scenario="live") is not None:
                    snap, telemetry = self.engine.sync_realtime_and_compute(fast_incremental=False)
                    with self._cache_lock:
                        self.last_synced_at = str(telemetry.get("synced_at", self.last_synced_at))
                    out = snap.to_dict()
                elif self.store.get_breadth_stats()[0] > 0:
                    out = self.engine.compute_snapshot(scenario="live").to_dict()
                else:
                    out = self.engine.seed_demo_and_compute(scenario="balanced", lookback_days=240).to_dict()
            else:
                out = self.get_demo_engine(scen).seed_demo_and_compute(scenario=scen, lookback_days=280).to_dict()
            self.invalidate_payload_cache()
            return out

    def add_sector(
        self,
        *,
        symbol: str,
        name: str,
        members: tuple[str, ...],
        include_in_barbell: bool = False,
        barbell_role: BarbellRole = BarbellRole.WATCHLIST,
        tags: tuple[str, ...] = (),
        refresh_snapshot: bool = True,
    ) -> tuple[AssetSpec, dict[str, Any]]:
        sym = symbol.strip().upper()
        if not sym.startswith("SECTOR:"):
            sym = f"SECTOR:{sym}"
        spec = AssetSpec(
            symbol=sym,
            name=name.strip(),
            asset_class=AssetClass.SECTOR_BASKET,
            calendar=ExchangeCalendar.SSE,
            barbell_role=barbell_role,
            include_in_barbell=include_in_barbell,
            members=members,
            tags=tags,
        )
        self.universe.upsert_asset(spec)
        return spec, (self._refresh_after_universe_change(recompute_only=False) if refresh_snapshot else {})

    def add_stock(
        self,
        *,
        symbol: str,
        name: str,
        parent_sector: str | None = None,
        tags: tuple[str, ...] = (),
        refresh_snapshot: bool = True,
    ) -> tuple[AssetSpec, dict[str, Any]]:
        sym = symbol.strip().upper()
        spec = AssetSpec(
            symbol=sym,
            name=name.strip(),
            asset_class=AssetClass.EQUITY,
            board=infer_board_type(sym),
            calendar=ExchangeCalendar.SSE,
            barbell_role=BarbellRole.WATCHLIST,
            include_in_barbell=False,
            parent_sector=parent_sector.strip().upper() if parent_sector else None,
            tags=tags,
        )
        self.universe.upsert_asset(spec)
        return spec, (self._refresh_after_universe_change(recompute_only=False) if refresh_snapshot else {})

    def remove_asset(self, symbol: str, *, refresh_snapshot: bool = True) -> dict[str, Any]:
        sym = symbol.strip().upper()
        self.universe.remove_asset(sym)
        return self._refresh_after_universe_change(recompute_only=True) if refresh_snapshot else {}
