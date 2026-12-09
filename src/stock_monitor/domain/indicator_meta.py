"""Canonical Single-Source-of-Truth Metadata Registry for all 51 Cataloged Items (`domain/indicator_meta.py`).

Decouples quantitative scoring (`factors/scoring.py`), axis specifications (`domain/chart_spec.py`),
and contract validation (`domain/signals.py`) from the bilingual prose encyclopedia (`catalog/`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

PolarityKind = Literal[
    "momentum_up",
    "contrarian_value",
    "inverse_risk",
    "sweet_spot",
    "regime_compass",
]

ScoreMode = Literal[
    "linear_bull",          # Higher 3Y percentile -> higher bullish score (0..100)
    "linear_bear",          # Lower 3Y percentile -> higher bullish/value score (100 - pct)
    "crowding_sweet_spot",  # Washed-out low pct -> high score; >85th pct -> steep crowding penalty
    "symmetric_sweet_spot", # Mid-corridor healthy; extreme tails penalized
]

CategoryKind = Literal["core_indicator", "checklist_rule", "pipeline_model"]
LearningTier = Literal["L1", "L2"]


@dataclass(frozen=True)
class IndicatorMeta:
    """Canonical structural contract for an indicator, checklist rule, or synthesis pipeline."""

    indicator_id: str
    module_id: str
    category: CategoryKind
    polarity: PolarityKind
    unit: str
    default_weight: float = 0.0
    score_mode: ScoreMode = "linear_bull"
    promoted_to_panel: str | None = None
    learning_tier: LearningTier = "L2"


def _c(
    iid: str,
    mod: str,
    pol: PolarityKind,
    unit: str,
    weight: float,
    score_mode: ScoreMode,
    panel: str | None = None,
    tier: LearningTier = "L2",
) -> IndicatorMeta:
    return IndicatorMeta(iid, mod, "core_indicator", pol, unit, weight, score_mode, panel, tier)


ALL_INDICATOR_METAS: tuple[IndicatorMeta, ...] = (
    # --- Module 1: Broad Market (weights sum to 1.00 across scored core indicators) ---
    _c("M1.01", "broad_market", "contrarian_value", "%", 0.22, "linear_bull", tier="L1"),
    _c("M1.02", "broad_market", "contrarian_value", "x", 0.08, "linear_bull", tier="L2"),
    _c("M1.03", "broad_market", "sweet_spot", "%", 0.14, "crowding_sweet_spot", tier="L1"),
    _c("M1.04", "broad_market", "momentum_up", "pts", 0.10, "linear_bull", tier="L2"),
    _c("M1.05", "broad_market", "momentum_up", "%", 0.00, "linear_bull", tier="L1"),
    _c("M1.06", "broad_market", "sweet_spot", "%", 0.10, "crowding_sweet_spot", tier="L2"),
    _c("M1.07", "broad_market", "inverse_risk", "%", 0.08, "linear_bear", "pareto-conc-chart", tier="L2"),
    _c("M1.08", "broad_market", "sweet_spot", "%", 0.08, "crowding_sweet_spot", tier="L2"),
    _c("M1.09", "broad_market", "inverse_risk", "x", 0.06, "linear_bear", tier="L2"),
    _c("M1.10", "broad_market", "momentum_up", "%", 0.06, "linear_bull", tier="L2"),
    _c("M1.11", "broad_market", "sweet_spot", "%", 0.08, "crowding_sweet_spot", tier="L2"),
    _c("M1.12", "broad_market", "sweet_spot", "Tn", 0.00, "crowding_sweet_spot", "all-a-turnover-chart", tier="L1"),
    _c("M1.13", "broad_market", "regime_compass", "%", 0.00, "linear_bull", tier="L1"),
    _c("M1.14", "broad_market", "inverse_risk", "%", 0.00, "linear_bear", tier="L1"),
    _c("M1.15", "broad_market", "momentum_up", "100M", 0.00, "linear_bull", tier="L1"),
    # --- Module 2: Options & Futures Smart Money ---
    _c("M2.09", "smart_money", "sweet_spot", "%", 0.12, "linear_bull", tier="L1"),
    _c("M2.10", "smart_money", "momentum_up", "pp", 0.08, "linear_bull", tier="L2"),
    _c("M2.11", "smart_money", "regime_compass", "%", 0.14, "linear_bear", tier="L2"),
    _c("M2.12", "smart_money", "sweet_spot", "%", 0.12, "crowding_sweet_spot", tier="L2"),
    _c("M2.13", "smart_money", "sweet_spot", "%", 0.10, "crowding_sweet_spot", tier="L2"),
    _c("M2.14", "smart_money", "contrarian_value", "pp", 0.12, "linear_bull", tier="L2"),
    _c("M2.15", "smart_money", "sweet_spot", "pp", 0.08, "linear_bear", tier="L2"),
    _c("M2.16", "smart_money", "inverse_risk", "corr", 0.10, "linear_bear", tier="L2"),
    _c("M2.17", "smart_money", "momentum_up", "%", 0.08, "linear_bull", tier="L1"),
    _c("M2.18", "smart_money", "momentum_up", "%", 0.06, "linear_bull", tier="L1"),
    _c("M2.19", "smart_money", "regime_compass", "x", 0.00, "linear_bull", tier="L1"),
    _c("M2.20", "smart_money", "inverse_risk", "%", 0.00, "linear_bear", tier="L1"),
    # --- Module 3: Broad Tech Offense ---
    _c("M3.17", "tech_offense", "sweet_spot", "%", 0.18, "crowding_sweet_spot", "tech-turnover-chart", tier="L1"),
    _c("M3.18", "tech_offense", "momentum_up", "%", 0.00, "linear_bull", tier="L2"),
    _c("M3.19", "tech_offense", "momentum_up", "idx", 0.18, "linear_bull", tier="L1"),
    _c("M3.20", "tech_offense", "momentum_up", "z", 0.18, "linear_bull", tier="L2"),
    _c("M3.21", "tech_offense", "momentum_up", "sharpe", 0.16, "linear_bull", "rrg-chart", tier="L1"),
    _c("M3.22", "tech_offense", "sweet_spot", "%", 0.00, "crowding_sweet_spot", tier="L2"),
    _c("M3.23", "tech_offense", "momentum_up", "USD", 0.08, "linear_bull", tier="L2"),
    _c("M3.24", "tech_offense", "sweet_spot", "corr", 0.10, "symmetric_sweet_spot", tier="L2"),
    _c("M3.25", "tech_offense", "sweet_spot", "%", 0.12, "crowding_sweet_spot", tier="L2"),
    # --- Module 4: Dividend Defense ---
    _c("M4.24", "dividend_defense", "contrarian_value", "%", 0.28, "linear_bull", tier="L1"),
    _c("M4.25", "dividend_defense", "sweet_spot", "%", 0.18, "crowding_sweet_spot", tier="L1"),
    _c("M4.26", "dividend_defense", "inverse_risk", "%", 0.12, "linear_bear", tier="L2"),
    _c("M4.27", "dividend_defense", "momentum_up", "%", 0.00, "linear_bull", tier="L2"),
    _c("M4.28", "dividend_defense", "momentum_up", "RMB/t", 0.18, "linear_bull", tier="L2"),
    _c("M4.29", "dividend_defense", "regime_compass", "idx", 0.00, "linear_bear", tier="L1"),
    _c("M4.30", "dividend_defense", "regime_compass", "flag", 0.08, "linear_bull", tier="L2"),
    _c("M4.31", "dividend_defense", "contrarian_value", "%", 0.16, "linear_bear", tier="L2"),
    # --- Module 5: Barbell Synthesis ---
    _c("M5.31", "barbell", "sweet_spot", "%", 0.25, "symmetric_sweet_spot", "scissors-chart", tier="L1"),
    _c("M5.32", "barbell", "sweet_spot", "x", 0.20, "crowding_sweet_spot", tier="L2"),
    _c("M5.33", "barbell", "regime_compass", "x", 0.15, "linear_bull", tier="L2"),
    _c("M5.34", "barbell", "regime_compass", "score", 0.25, "linear_bull", tier="L1"),
    _c("M5.35", "barbell", "sweet_spot", "%", 0.15, "linear_bear", tier="L2"),
    # --- Dividend Explicit Checklist Rules ---
    IndicatorMeta("DIV_ENTRY_STRATEGIC", "dividend_defense", "checklist_rule", "contrarian_value", "bool"),
    IndicatorMeta("DIV_ENTRY_GOLDEN_PIT_DIP", "dividend_defense", "checklist_rule", "contrarian_value", "bool"),
    IndicatorMeta("DIV_ENTRY_TECH_ROTATION", "dividend_defense", "checklist_rule", "regime_compass", "bool"),
    IndicatorMeta("DIV_EXIT_CROWDED_HUDDLE", "dividend_defense", "checklist_rule", "inverse_risk", "bool"),
    IndicatorMeta("DIV_EXIT_VALUE_TRAP_OR_REFLATION", "dividend_defense", "checklist_rule", "inverse_risk", "bool"),
    # --- Module 6: Synthesis Pipelines ---
    IndicatorMeta("M6.A", "custom_universe", "pipeline_model", "momentum_up", "RRG"),
    IndicatorMeta("M6.B", "custom_universe", "pipeline_model", "momentum_up", "RMB"),
)

INDICATOR_META_BY_ID: dict[str, IndicatorMeta] = {m.indicator_id: m for m in ALL_INDICATOR_METAS}
CORE_INDICATOR_IDS: frozenset[str] = frozenset(
    m.indicator_id for m in ALL_INDICATOR_METAS if m.category == "core_indicator"
)
