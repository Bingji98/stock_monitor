"""Standardized indicator readings, checklists, scorecards, and cockpit state DTOs."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field
import math
from typing import Any

from stock_monitor.domain.enums import MarketRegime, SignalState


def sanitize_for_json(obj: Any) -> Any:
    """Recursively replace NaN/Inf floats with None to guarantee RFC 8259 valid JSON."""
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {str(k): sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_for_json(v) for v in obj]
    if hasattr(obj, "item"):
        val = obj.item()
        if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
            return None
        return val
    return obj


@dataclass(frozen=True)
class IndicatorReading:
    indicator_id: str
    name: str
    module: str
    raw_value: float | None
    unit: str = ""
    percentile_3y: float | None = None
    zscore_3y: float | None = None
    delta_5d: float | None = None
    delta_20d: float | None = None
    signal: SignalState = SignalState.NEUTRAL_HOLD
    interpretation: str = ""
    extra: dict[str, Any] = field(default_factory=dict)
    learning_tier: str = "L2"

    @property
    def trend_arrow(self) -> str:
        if self.delta_5d is None:
            return "→"
        if self.delta_5d > 1e-6:
            return "↑"
        if self.delta_5d < -1e-6:
            return "↓"
        return "→"

    def to_dict(self) -> dict[str, Any]:
        return {
            "indicator_id": self.indicator_id,
            "name": self.name,
            "module": self.module,
            "raw_value": self.raw_value,
            "unit": self.unit,
            "percentile_3y": self.percentile_3y,
            "zscore_3y": self.zscore_3y,
            "delta_5d": self.delta_5d,
            "delta_20d": self.delta_20d,
            "trend_arrow": self.trend_arrow,
            "signal": self.signal.value,
            "interpretation": self.interpretation,
            "extra": self.extra,
            "learning_tier": self.learning_tier,
        }


@dataclass(frozen=True)
class ChecklistRuleResult:
    rule_id: str
    title: str
    triggered: bool
    direction: str  # "entry" | "exit" | "guard"
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "title": self.title,
            "triggered": self.triggered,
            "direction": self.direction,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class ScoreCard:
    card_id: str
    title: str
    score: float | None
    state: SignalState
    summary: str
    readings: tuple[IndicatorReading, ...] = ()
    checklist: tuple[ChecklistRuleResult, ...] = ()

    @property
    def is_warmup(self) -> bool:
        return self.score is None or self.state == SignalState.WARMUP

    def to_dict(self) -> dict[str, Any]:
        return {
            "card_id": self.card_id,
            "title": self.title,
            "score": self.score,
            "state": self.state.value,
            "is_warmup": self.is_warmup,
            "summary": self.summary,
            "readings": [r.to_dict() for r in self.readings],
            "checklist": [c.to_dict() for c in self.checklist],
        }


SNAPSHOT_SCHEMA_VERSION = 17


@dataclass(frozen=True)
class BarbellCockpitSnapshot:
    as_of_date: str
    broad_score: float | None
    smart_money_score: float | None
    tech_offense_score: float | None
    dividend_defense_score: float | None
    recommended_regime: MarketRegime
    headline: str
    modules: dict[str, ScoreCard]
    sector_rankings: tuple[dict[str, Any], ...] = ()
    stock_diagnostics: tuple[dict[str, Any], ...] = ()
    turnover_summary: dict[str, Any] = field(default_factory=dict)
    trigger_summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SNAPSHOT_SCHEMA_VERSION,
            "as_of_date": self.as_of_date,
            "broad_score": self.broad_score,
            "smart_money_score": self.smart_money_score,
            "tech_offense_score": self.tech_offense_score,
            "dividend_defense_score": self.dividend_defense_score,
            "recommended_regime": self.recommended_regime.value,
            "headline": self.headline,
            "turnover_summary": dict(self.turnover_summary),
            "trigger_summary": dict(self.trigger_summary),
            "modules": {k: v.to_dict() for k, v in self.modules.items()},
            "sector_rankings": list(self.sector_rankings),
            "stock_diagnostics": list(self.stock_diagnostics),
        }


def validate_snapshot_contract(
    payload: dict[str, Any] | None,
    *,
    required_indicator_ids: Collection[str] = (),
    require_non_null_ids: Collection[str] = (),
) -> bool:
    """Single-source-of-truth contract check for cached SQLite cockpit snapshots."""
    if not isinstance(payload, dict) or payload.get("schema_version") != SNAPSHOT_SCHEMA_VERSION:
        return False
    if not isinstance(payload.get("trigger_summary"), dict) or not payload["trigger_summary"]:
        return False
    ts = payload.get("turnover_summary")
    if not isinstance(ts, dict) or not isinstance(ts.get("tech"), dict) or not ts["tech"]:
        return False
    hist = ts.get("history")
    if not isinstance(hist, dict) or not hist.get("dates"):
        return False
    for req_h in (
        "all_a_ma5_tn",
        "all_a_ma60_tn",
        "tmt_share_ma20_pct",
        "top5_conc_pct",
        "mid10_50_conc_pct",
        "csi300_share_pct",
        "micro_cap_share_pct",
    ):
        if req_h not in hist:
            return False

    val_by_id: dict[str, Any] = {}
    for mod in (payload.get("modules") or {}).values():
        if isinstance(mod, dict):
            for r in mod.get("readings") or []:
                if isinstance(r, dict) and r.get("indicator_id"):
                    val_by_id[str(r["indicator_id"])] = r.get("raw_value")

    if required_indicator_ids and not (set(required_indicator_ids) <= set(val_by_id.keys())):
        return False
    for req_id in require_non_null_ids:
        if val_by_id.get(req_id) is None:
            return False
    return True
