"""Typed schema and config-interpolated renderer for the bilingual Indicator Encyclopedia."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Literal

from stock_monitor.config import AppConfig
from stock_monitor.domain.unit_registry import localize_unit

_PARAM_TOKEN_RE = re.compile(r"\{([a-z][a-z0-9_]*)\}")

PolarityKind = Literal[
    "momentum_up",       # Higher = stronger trend / bullish momentum
    "contrarian_value",  # Higher = cheaper odds / panic washout entry; lower = overvalued
    "inverse_risk",      # Lower = healthier; high spike = panic / illiquidity / breakdown risk
    "sweet_spot",        # Moderate zone healthy; extreme high = overcrowded exit, extreme low = ice bottom
    "regime_compass",    # Directional style / macro regime switch
]


@dataclass(frozen=True)
class BiText:
    """Bilingual (Chinese primary + English switchable) text template supporting `{param}` interpolation."""

    zh: str
    en: str

    def render(self, lang: str, params: dict[str, Any]) -> str:
        raw = self.zh if lang == "zh" else self.en
        return _PARAM_TOKEN_RE.sub(
            lambda m: str(params[m.group(1)]) if m.group(1) in params else m.group(0),
            raw,
        )


@dataclass(frozen=True)
class SignalPlaybook:
    """Three-state actionable threshold guide plus practical trading pitfall note."""

    bullish: BiText
    neutral: BiText
    bearish: BiText
    pitfall: BiText

    def render(self, lang: str, params: dict[str, Any]) -> dict[str, str]:
        return {
            "bullish": self.bullish.render(lang, params),
            "neutral": self.neutral.render(lang, params),
            "bearish": self.bearish.render(lang, params),
            "pitfall": self.pitfall.render(lang, params),
        }


@dataclass(frozen=True)
class ModuleDocSpec:
    """Architectural specification for one of the 6 quantitative cockpit modules."""

    module_id: str
    order: int
    title: BiText
    summary: BiText
    scoring_formula: BiText

    def render(self, lang: str, params: dict[str, Any]) -> dict[str, Any]:
        return {
            "module_id": self.module_id,
            "order": self.order,
            "title": self.title.render(lang, params),
            "summary": self.summary.render(lang, params),
            "scoring_formula": self.scoring_formula.render(lang, params),
        }


@dataclass(frozen=True)
class IndicatorDocSpec:
    """Single-source-of-truth specification for an indicator or decision rule."""

    indicator_id: str
    module_id: str
    category: Literal["core_indicator", "checklist_rule", "pipeline_model"]
    polarity: PolarityKind
    unit: str
    name: BiText
    tagline: BiText
    data_source: BiText
    meaning: BiText
    formula: BiText
    signals: SignalPlaybook

    def render(
        self,
        lang: str,
        params: dict[str, Any],
        live_reading: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return {
            "indicator_id": self.indicator_id,
            "module_id": self.module_id,
            "category": self.category,
            "polarity": self.polarity,
            "unit": localize_unit(self.unit, lang),
            "name": self.name.render(lang, params),
            "tagline": self.tagline.render(lang, params),
            "data_source": self.data_source.render(lang, params),
            "meaning": self.meaning.render(lang, params),
            "formula": self.formula.render(lang, params),
            "signals": self.signals.render(lang, params),
            "live": live_reading,
        }


def build_template_params(cfg: AppConfig) -> dict[str, Any]:
    """Flatten `config/indicators.yaml` windows and thresholds for live doc interpolation."""
    w = cfg.windows
    th = cfg.thresholds
    return {
        "percentile_lookback": w.get("percentile_lookback", 750),
        "min_percentile_periods": w.get("min_percentile_periods", 60),
        "ma_short": w.get("ma_short", 20),
        "ma_mid": w.get("ma_mid", 60),
        "ma_long": w.get("ma_long", 200),
        "rsrs_ols_window": w.get("rsrs_ols_window", 18),
        "rsrs_zscore_window": w.get("rsrs_zscore_window", 250),
        "llt_period": w.get("llt_period", 20),
        "rrg_window": w.get("rrg_window", 14),
        "sharpe_window": w.get("sharpe_window", 20),
        "corr_window": w.get("corr_window", 40),
        "realized_vol_window": w.get("realized_vol_window", 20),
        "atr_window": w.get("atr_window", 14),
        "rsi_window": w.get("rsi_window", 14),
        # Broad thresholds
        "erp_bullish_pct": th["broad"]["erp_bullish_pct"],
        "erp_bearish_pct": th["broad"]["erp_bearish_pct"],
        "pe_bullish_max_pct": th["broad"].get("pe_bullish_max_pct", 45.0),
        "pe_bearish_min_pct": th["broad"].get("pe_bearish_min_pct", 75.0),
        "ma20_breadth_ice": th["broad"]["ma20_breadth_ice"],
        "ma20_breadth_overheat": th["broad"]["ma20_breadth_overheat"],
        "trin_ma10_oversold": th["broad"]["trin_ma10_oversold"],
        "trin_ma10_overbought": th["broad"]["trin_ma10_overbought"],
        "turnover_ice": th["broad"]["turnover_ice"],
        "turnover_overheat": th["broad"]["turnover_overheat"],
        "top5_conc_crowded": th["broad"]["top5_conc_crowded"],
        "margin_buy_cold": th["broad"]["margin_buy_cold"],
        "margin_buy_hot": th["broad"]["margin_buy_hot"],
        "margin_cap_cold_pct": th["broad"].get("margin_cap_cold_pct", 18.0),
        "margin_cap_crowded_pct": th["broad"].get("margin_cap_crowded_pct", 88.0),
        "broken_limit_warn": th["broad"]["broken_limit_warn"],
        # Smart money thresholds
        "im_deep_discount_ann_pct": th["smart_money"]["im_deep_discount_ann_pct"],
        "im_squeeze_premium_ann_pct": th["smart_money"]["im_squeeze_premium_ann_pct"],
        "net_short_extreme_pct": th["smart_money"]["net_short_extreme_pct"],
        "speculation_vol_oi_warn": th["smart_money"]["speculation_vol_oi_warn"],
        "stock_bond_pos_corr": th["smart_money"]["stock_bond_pos_corr"],
        "stock_bond_neg_corr": th["smart_money"]["stock_bond_neg_corr"],
        "commodity_back_bullish_pct": th["smart_money"]["commodity_back_bullish_pct"],
        # Tech thresholds
        "tmt_crowding_ice_pct": th["tech"]["tmt_crowding_ice_pct"],
        "tmt_crowding_red_pct": th["tech"]["tmt_crowding_red_pct"],
        "sector_crowding_red_percentile": th["tech"]["sector_crowding_red_percentile"],
        "internal_breadth_divergence_floor": th["tech"]["internal_breadth_divergence_floor"],
        "rsrs_bullish_z": th["tech"]["rsrs_bullish_z"],
        "rsrs_bearish_z": th["tech"]["rsrs_bearish_z"],
        "bias_20d_overheat": th["tech"]["bias_20d_overheat"],
        "tech_margin_crowded_pct": th["tech"].get("tech_margin_crowded_pct", 85.0),
        # Dividend thresholds
        "spread_10y_entry_percentile": th["dividend"]["spread_10y_entry_percentile"],
        "spread_10y_exit_percentile": th["dividend"]["spread_10y_exit_percentile"],
        "div_yield_abs_entry_floor": th["dividend"].get("div_yield_abs_entry_floor", 4.5),
        "turnover_share_cold_entry": th["dividend"]["turnover_share_cold_entry"],
        "turnover_share_crowded_exit": th["dividend"]["turnover_share_crowded_exit"],
        "realized_vol_spike_percentile": th["dividend"]["realized_vol_spike_percentile"],
        "rsi_overbought": th["dividend"]["rsi_overbought"],
        "internal_ma20_shrinkage_floor": th["dividend"]["internal_ma20_shrinkage_floor"],
        "ah_premium_favor_hk": th["dividend"]["ah_premium_favor_hk"],
        "ah_premium_favor_a": th["dividend"]["ah_premium_favor_a"],
        # Barbell thresholds
        "scissors_extreme_percentile": th["barbell"]["scissors_extreme_percentile"],
        "offense_tilt_score": th["barbell"]["offense_tilt_score"],
        "defense_tilt_score": th["barbell"]["defense_tilt_score"],
        "systemic_cash_floor_score": th["barbell"]["systemic_cash_floor_score"],
    }
