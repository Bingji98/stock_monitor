"""Declarative + runtime-extensible UniverseStore for sectors, ETFs, benchmarks, and stocks."""

from __future__ import annotations

import threading
from typing import Any, Sequence

from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.domain.enums import AssetClass, BarbellRole
from stock_monitor.domain.universe import AssetSpec


class UniverseStore:
    """Merges static base AssetSpec definitions with persistent runtime SQLite overrides."""

    def __init__(self, base_assets_or_cfg: Sequence[AssetSpec] | Any, store: SQLiteStore) -> None:
        raw_assets = getattr(base_assets_or_cfg, "assets", base_assets_or_cfg)
        self._base_assets: tuple[AssetSpec, ...] = tuple(raw_assets)
        self._store = store
        self._lock = threading.RLock()
        self._cached_version: int = -1
        self._cached_catalog: dict[str, AssetSpec] | None = None

    def _merged_map(self) -> dict[str, AssetSpec]:
        ver = getattr(self._store, "write_version", 0)
        with self._lock:
            if self._cached_catalog is not None and self._cached_version == ver:
                return dict(self._cached_catalog)
            catalog: dict[str, AssetSpec] = {spec.symbol: spec for spec in self._base_assets}
            for symbol, spec_dict, is_deleted in self._store.load_universe_overrides():
                if is_deleted:
                    catalog.pop(symbol, None)
                else:
                    catalog[symbol] = AssetSpec.from_dict(spec_dict)
            self._cached_catalog = catalog
            self._cached_version = ver
            return dict(catalog)

    def list_assets(
        self,
        *,
        asset_class: AssetClass | None = None,
        barbell_role: BarbellRole | None = None,
        tag: str | None = None,
        include_in_barbell: bool | None = None,
    ) -> list[AssetSpec]:
        items = list(self._merged_map().values())
        if asset_class is not None:
            items = [a for a in items if a.asset_class == asset_class]
        if barbell_role is not None:
            items = [a for a in items if a.barbell_role == barbell_role]
        if tag is not None:
            items = [a for a in items if tag in a.tags]
        if include_in_barbell is not None:
            items = [a for a in items if a.include_in_barbell is include_in_barbell]
        return items

    def get_asset(self, symbol: str) -> AssetSpec | None:
        return self._merged_map().get(symbol)

    def upsert_asset(self, spec: AssetSpec) -> None:
        self._store.save_universe_override(spec.symbol, spec.to_dict(), is_deleted=False)

    def remove_asset(self, symbol: str) -> None:
        existing = self.get_asset(symbol)
        payload = existing.to_dict() if existing else {"symbol": symbol, "name": symbol, "asset_class": "equity"}
        self._store.save_universe_override(symbol, payload, is_deleted=True)
