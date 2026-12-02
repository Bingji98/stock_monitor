"""Standardized indicator readings, checklists, scorecards, and cockpit state DTOs."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from stock_monitor.domain.enums import RegimeAllocation, SignalState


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


SNAPSHOT_SCHEMA_VERSION = 4


@dataclass(frozen=True)
class BarbellCockpitSnapshot:
    as_of_date: str
    broad_score: float | None
    smart_money_score: float | None
    tech_offense_score: float | None
    dividend_defense_score: float | None
    recommended_regime: RegimeAllocation
    suggested_equity_cap_pct: float
    suggested_tech_weight_pct: float
    suggested_dividend_weight_pct: float
    suggested_cash_bond_pct: float
    headline: str
    action_notes: tuple[str, ...]
    modules: dict[str, ScoreCard]
    sector_rankings: tuple[dict[str, Any], ...] = ()
    stock_diagnostics: tuple[dict[str, Any], ...] = ()
    turnover_summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SNAPSHOT_SCHEMA_VERSION,
            "as_of_date": self.as_of_date,
            "broad_score": self.broad_score,
            "smart_money_score": self.smart_money_score,
            "tech_offense_score": self.tech_offense_score,
            "dividend_defense_score": self.dividend_defense_score,
            "recommended_regime": self.recommended_regime.value,
            "suggested_equity_cap_pct": self.suggested_equity_cap_pct,
            "suggested_tech_weight_pct": self.suggested_tech_weight_pct,
            "suggested_dividend_weight_pct": self.suggested_dividend_weight_pct,
            "suggested_cash_bond_pct": self.suggested_cash_bond_pct,
            "headline": self.headline,
            "action_notes": list(self.action_notes),
            "turnover_summary": dict(self.turnover_summary),
            "modules": {k: v.to_dict() for k, v in self.modules.items()},
            "sector_rankings": list(self.sector_rankings),
            "stock_diagnostics": list(self.stock_diagnostics),
        }
