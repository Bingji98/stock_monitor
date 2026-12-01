"""YAML configuration loader and validator for universe, indicators, and settings."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from stock_monitor.domain.universe import AssetSpec


@dataclass(frozen=True)
class AppConfig:
    config_dir: Path
    benchmarks: dict[str, str]
    assets: tuple[AssetSpec, ...]
    windows: dict[str, int]
    thresholds: dict[str, dict[str, float]]
    storage: dict[str, Any]
    ingest: dict[str, Any]
    server: dict[str, Any]


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Missing configuration file: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping at root of {path}")
    return data


def load_app_config(config_dir: str | Path | None = None) -> AppConfig:
    """Load declarative universe, indicator parameters, and runtime settings."""
    if config_dir is None:
        resolved_dir = Path(__file__).resolve().parents[2] / "config"
    else:
        resolved_dir = Path(config_dir).resolve()

    universe_raw = _read_yaml(resolved_dir / "universe.yaml")
    indicators_raw = _read_yaml(resolved_dir / "indicators.yaml")
    settings_raw = _read_yaml(resolved_dir / "settings.yaml")

    assets = tuple(AssetSpec.from_dict(item) for item in (universe_raw.get("assets") or []))
    benchmarks = {str(k): str(v) for k, v in (universe_raw.get("benchmarks") or {}).items()}
    windows = {str(k): int(v) for k, v in (indicators_raw.get("windows") or {}).items()}
    thresholds = {
        str(sec): {str(k): float(val) for k, val in (vals or {}).items()}
        for sec, vals in (indicators_raw.get("thresholds") or {}).items()
    }

    return AppConfig(
        config_dir=resolved_dir,
        benchmarks=benchmarks,
        assets=assets,
        windows=windows,
        thresholds=thresholds,
        storage=dict(settings_raw.get("storage") or {}),
        ingest=dict(settings_raw.get("ingest") or {}),
        server=dict(settings_raw.get("server") or {}),
    )
