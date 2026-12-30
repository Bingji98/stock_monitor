"""Declarative physical Y-axis semantics, reference lines, and trace axis specifications.

Single source of truth for how every core indicator (M1.01 .. M5.35) scales its Y-axis,
draws physical equilibrium/threshold lines, and prevents flat-line min-max distortion.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from stock_monitor.domain.unit_registry import localize_unit

# Indicators promoted to top-level interactive Hero/Overview big charts (hidden from bottom duplicate matrix)
PROMOTED_HERO_PANELS: dict[str, str] = {
    "M1.07": "pareto-conc-chart",
    "M1.12": "all-a-turnover-chart",
    "M3.17": "tech-turnover-chart",
    "M3.21": "rrg-chart",
    "M5.31": "scissors-chart",
}

AxisMode = Literal[
    "zero_centered",   # Always includes & highlights y = 0 (oscillators, net flows, spreads, slopes)
    "bounded_pct",     # Clamped within [hard_min, hard_max] (default [0, 100]%) with min_span guard
    "pivot_anchored",  # Always includes & highlights a physical equilibrium pivot (1.0x, 50 pts, 125 idx)
    "level_band",      # Continuous level/yield/price with physical min_span anti-distortion & thresholds
]


@dataclass(frozen=True)
class RefLineSpec:
    """Horizontal physical threshold or equilibrium line on an indicator chart."""

    value: float
    label_zh: str
    label_en: str
    tone: Literal["neutral", "bull", "bear", "warn"] = "neutral"

    def to_dict(self, lang: str = "en") -> dict[str, Any]:
        return {
            "value": self.value,
            "label_zh": self.label_zh,
            "label_en": self.label_en,
            "label": self.label_zh if lang == "zh" else self.label_en,
            "tone": self.tone,
        }


@dataclass(frozen=True)
class AxisSpec:
    """Physical Y-axis scaling contract for a single indicator or sub-series trace."""

    mode: AxisMode
    unit: str
    min_span: float
    pivot: float | None = None
    hard_min: float | None = None
    hard_max: float | None = None
    ref_lines: tuple[RefLineSpec, ...] = ()

    def to_dict(self, lang: str = "en") -> dict[str, Any]:
        return {
            "mode": self.mode,
            "unit": self.unit,
            "min_span": self.min_span,
            "pivot": self.pivot,
            "hard_min": self.hard_min,
            "hard_max": self.hard_max,
            "ref_lines": [r.to_dict(lang=lang) for r in self.ref_lines],
        }


def make_trace_axis_spec(
    *,
    mode: AxisMode,
    unit: str,
    min_span: float,
    pivot: float | None = None,
    hard_min: float | None = None,
    hard_max: float | None = None,
    ref_lines: tuple[RefLineSpec, ...] = (),
) -> dict[str, Any]:
    """Build a serializable AxisSpec dict for an individual companion trace."""
    return AxisSpec(
        mode=mode,
        unit=unit,
        min_span=min_span,
        pivot=pivot,
        hard_min=hard_min,
        hard_max=hard_max,
        ref_lines=ref_lines,
    ).to_dict()


def localize_axis_spec_dict(raw: dict[str, Any] | None, lang: str) -> dict[str, Any] | None:
    """Translate `unit` and `ref_lines[].label` inside an already-serialized AxisSpec dict."""
    if not isinstance(raw, dict):
        return raw
    out = dict(raw)
    if out.get("unit"):
        out["unit"] = localize_unit(str(out["unit"]), lang)
    refs = []
    for item in raw.get("ref_lines") or []:
        if isinstance(item, dict):
            d = dict(item)
            d["label"] = d.get("label_zh" if lang == "zh" else "label_en", d.get("label", ""))
            refs.append(d)
    out["ref_lines"] = refs
    return out


INDICATOR_AXIS_SPECS: dict[str, AxisSpec] = {
    # --- Module 1: Broad Market ---
    "M1.01": AxisSpec("level_band", "%", 1.2, ref_lines=(RefLineSpec(4.5, "4.5%高赔率", "4.5% High Odds", "bull"), RefLineSpec(2.5, "2.5%低溢价", "2.5% Thin", "bear"))),
    "M1.02": AxisSpec("pivot_anchored", "x", 0.45, pivot=1.0, hard_min=0.2, ref_lines=(RefLineSpec(1.0, "1.0x均衡", "1.0x Neutral", "neutral"), RefLineSpec(1.35, "1.35x超卖", "1.35x Washout", "bull"), RefLineSpec(0.72, "0.72x过热", "0.72x Froth", "warn"))),
    "M1.03": AxisSpec("bounded_pct", "%", 30.0, pivot=50.0, hard_min=0.0, hard_max=100.0, ref_lines=(RefLineSpec(15.0, "15%冰点", "15% Ice", "bull"), RefLineSpec(50.0, "50%中轴", "50% Mid", "neutral"), RefLineSpec(82.0, "82%过热", "82% Overheat", "bear"))),
    "M1.04": AxisSpec("zero_centered", "pts", 60.0, pivot=0.0, ref_lines=(RefLineSpec(0.0, "0轴", "Zero", "neutral"), RefLineSpec(20.0, "+20扩散", "+20 Thrust", "bull"))),
    "M1.05": AxisSpec("zero_centered", "%", 16.0, pivot=0.0, hard_min=-100.0, hard_max=100.0, ref_lines=(RefLineSpec(0.0, "0%净平衡", "0% Net", "neutral"),)),
    "M1.06": AxisSpec("level_band", "%", 1.2, hard_min=0.0, ref_lines=(RefLineSpec(1.0, "1%地量", "1% Dry", "bull"), RefLineSpec(2.8, "2.8%高换手", "2.8% Hot", "warn"))),
    "M1.07": AxisSpec("bounded_pct", "%", 15.0, hard_min=0.0, hard_max=100.0, ref_lines=(RefLineSpec(48.0, "48%拥挤线", "48% Crowded", "warn"),)),
    "M1.08": AxisSpec("level_band", "%", 2.5, hard_min=0.0, ref_lines=(RefLineSpec(6.8, "6.8%冰点", "6.8% Cold", "bull"), RefLineSpec(10.8, "10.8%过热", "10.8% Hot", "warn"))),
    "M1.09": AxisSpec("level_band", "x", 5.0, hard_min=0.0),
    "M1.10": AxisSpec("bounded_pct", "%", 22.0, pivot=50.0, hard_min=0.0, hard_max=100.0, ref_lines=(RefLineSpec(38.0, "38%超卖", "38% Oversold", "bull"), RefLineSpec(61.5, "61.5%冲量", "61.5% Thrust", "bull"))),
    "M1.11": AxisSpec("level_band", "%", 0.45, hard_min=0.0, ref_lines=(RefLineSpec(2.0, "2.0%低杠杆", "2.0% Low", "bull"), RefLineSpec(2.55, "2.55%高杠杆", "2.55% High", "warn"))),
    "M1.12": AxisSpec("level_band", "Tn", 0.8, hard_min=0.0, ref_lines=(RefLineSpec(1.0, "1.0万亿", "1.0T", "bull"), RefLineSpec(1.5, "1.5万亿", "1.5T", "neutral"), RefLineSpec(2.0, "2.0万亿", "2.0T", "warn"))),
    "M1.13": AxisSpec("zero_centered", "%", 8.0, pivot=0.0, ref_lines=(RefLineSpec(0.0, "0%风格均衡", "0% Neutral", "neutral"),)),
    "M1.14": AxisSpec("level_band", "%", 0.6, hard_min=0.5, ref_lines=(RefLineSpec(1.25, "1.25%隔夜政策锚", "1.25% O/N Anchor", "neutral"),)),
    "M1.15": AxisSpec("zero_centered", "100M", 2000.0, pivot=0.0, ref_lines=(RefLineSpec(0.0, "0亿均衡轴", "0 Net Balance", "neutral"),)),
    # --- Module 2: Options & Futures Smart Money ---
    "M2.09": AxisSpec("zero_centered", "%", 6.0, pivot=0.0, ref_lines=(RefLineSpec(0.0, "0%平水", "0% Flat", "neutral"), RefLineSpec(-12.0, "-12%深贴水", "-12% Deep Disc", "warn"))),
    "M2.10": AxisSpec("zero_centered", "pp", 5.0, pivot=0.0, ref_lines=(RefLineSpec(0.0, "0pp 等基差", "0pp Equal Basis", "neutral"),)),
    "M2.11": AxisSpec("zero_centered", "%", 12.0, pivot=0.0, ref_lines=(RefLineSpec(0.0, "0%持仓不变", "0% Flat OI", "neutral"),)),
    "M2.12": AxisSpec("level_band", "%", 8.0, hard_min=5.0, ref_lines=(RefLineSpec(14.0, "14%低波平静", "14% Calm", "neutral"), RefLineSpec(22.0, "22%恐慌高波", "22% Fear", "bull"))),
    "M2.13": AxisSpec("level_band", "%", 10.0, hard_min=8.0, ref_lines=(RefLineSpec(18.0, "18%常态下沿", "18% Calm", "neutral"), RefLineSpec(30.0, "30%尾部高波", "30% Tail Vol", "bull"))),
    "M2.14": AxisSpec("zero_centered", "pp", 8.0, pivot=0.0, ref_lines=(RefLineSpec(0.0, "0pp 隐波=实波", "0pp IV=RV20", "neutral"), RefLineSpec(5.5, "+5.5pp恐慌高溢价", "+5.5pp Rich VRP", "bull"), RefLineSpec(-3.0, "-3pp实波倒挂警戒", "-3pp RV>IV Warn", "bear"))),
    "M2.15": AxisSpec("zero_centered", "pp", 8.0, pivot=0.0, ref_lines=(RefLineSpec(0.0, "0pp 大小盘同波", "0pp Parity", "neutral"), RefLineSpec(6.5, "+6.5pp常态中枢", "+6.5pp Norm", "neutral"), RefLineSpec(14.0, "+14pp尾部撕裂", "+14pp Tail Split", "warn"))),
    "M2.16": AxisSpec("zero_centered", "corr", 0.6, pivot=0.0, hard_min=-1.0, hard_max=1.0, ref_lines=(RefLineSpec(0.0, "0相关", "0 Corr", "neutral"), RefLineSpec(0.30, "+0.30双杀警戒", "+0.30 Risk", "bear"))),
    "M2.17": AxisSpec("zero_centered", "%", 6.0, pivot=0.0, ref_lines=(RefLineSpec(0.0, "0%外盘平盘", "0% Flat", "neutral"),)),
    "M2.18": AxisSpec("level_band", "%", 0.8, ref_lines=(RefLineSpec(-2.5, "-2.5%利差中枢", "-2.5% Mid", "neutral"),)),
    "M2.19": AxisSpec("level_band", "x", 15.0, hard_min=0.0),
    "M2.20": AxisSpec("level_band", "%", 1.5, hard_min=0.0, ref_lines=(RefLineSpec(2.0, "2.0%宽松线", "2.0% Benign", "bull"), RefLineSpec(4.5, "4.5%离岸抽水警戒", "4.5% Squeeze", "warn"))),
    # --- Module 3: Hard Tech Offense ---
    "M3.17": AxisSpec("bounded_pct", "%", 15.0, hard_min=0.0, hard_max=70.0, ref_lines=(RefLineSpec(17.5, "17.5%冰点", "17.5% Ice", "bull"), RefLineSpec(38.5, "38.5%红灯", "38.5% Red", "bear"))),
    "M3.18": AxisSpec("bounded_pct", "%", 35.0, pivot=50.0, hard_min=0.0, hard_max=100.0, ref_lines=(RefLineSpec(40.0, "40%缩圈线", "40% Narrow", "warn"), RefLineSpec(65.0, "65%强势", "65% Strong", "bull"))),
    "M3.19": AxisSpec("pivot_anchored", "idx", 18.0, pivot=100.0, ref_lines=(RefLineSpec(100.0, "100基准", "100 Base", "neutral"),)),
    "M3.20": AxisSpec("zero_centered", "z", 1.6, pivot=0.0, ref_lines=(RefLineSpec(0.0, "0轴", "Zero", "neutral"), RefLineSpec(0.7, "+0.7突破", "+0.7 Bull", "bull"), RefLineSpec(-0.7, "-0.7破位", "-0.7 Bear", "bear"))),
    "M3.21": AxisSpec("zero_centered", "sharpe", 2.0, pivot=0.0, ref_lines=(RefLineSpec(0.0, "0夏普", "0 Sharpe", "neutral"), RefLineSpec(1.5, "1.5强势", "1.5 Strong", "bull"))),
    "M3.22": AxisSpec("level_band", "%", 10.0, hard_min=10.0, ref_lines=(RefLineSpec(28.0, "28%常态", "28% Norm", "neutral"), RefLineSpec(50.0, "50%狂热", "50% Mania", "bear"))),
    "M3.23": AxisSpec("level_band", "USD", 15.0, hard_min=0.0),
    "M3.24": AxisSpec("zero_centered", "corr", 0.7, pivot=0.0, hard_min=-1.0, hard_max=1.0, ref_lines=(RefLineSpec(0.0, "0量价无关", "0 Corr", "neutral"), RefLineSpec(0.35, "+0.35量价齐升", "+0.35 Bull", "bull"), RefLineSpec(0.85, "+0.85一致过热", "+0.85 Mania", "warn"))),
    "M3.25": AxisSpec("level_band", "%", 0.6, hard_min=0.0),
    # --- Module 4: Dividend Defense ---
    "M4.24": AxisSpec("level_band", "%", 1.0, ref_lines=(RefLineSpec(2.5, "2.5%高利差", "2.5% Carry", "bull"),)),
    "M4.25": AxisSpec("level_band", "%", 2.5, hard_min=0.0, ref_lines=(RefLineSpec(3.5, "3.5%冷清", "3.5% Cold", "bull"), RefLineSpec(7.8, "7.8%抱团拥挤", "7.8% Crowded", "bear"))),
    "M4.26": AxisSpec("level_band", "%", 6.0, hard_min=0.0, ref_lines=(RefLineSpec(20.0, "20%高波警戒", "20% Vol Warn", "warn"),)),
    "M4.27": AxisSpec("bounded_pct", "%", 30.0, pivot=50.0, hard_min=0.0, hard_max=100.0, ref_lines=(RefLineSpec(40.0, "40%缩圈警戒", "40% Shrink", "warn"), RefLineSpec(50.0, "50%中轴", "50% Mid", "neutral"))),
    "M4.28": AxisSpec("level_band", "RMB/t", 150.0, hard_min=0.0),
    "M4.29": AxisSpec("pivot_anchored", "idx", 12.0, pivot=135.0, ref_lines=(RefLineSpec(130.0, "130利好A股", "130 Favor A", "bull"), RefLineSpec(145.0, "145利好港股", "145 Favor HK", "warn"))),
    "M4.30": AxisSpec("zero_centered", "flag", 2.0, pivot=0.0, hard_min=-1.2, hard_max=1.2, ref_lines=(RefLineSpec(0.0, "中性窗口", "Neutral", "neutral"),)),
    "M4.31": AxisSpec("zero_centered", "%", 10.0, pivot=0.0, hard_max=0.5, ref_lines=(RefLineSpec(0.0, "0%前高", "0% Peak", "neutral"), RefLineSpec(-7.0, "-7%黄金坑上沿", "-7% Dip", "bull"), RefLineSpec(-14.0, "-14%黄金坑下沿", "-14% Floor", "warn"))),
    # --- Module 5: Barbell Synthesis ---
    "M5.31": AxisSpec("zero_centered", "%", 16.0, pivot=0.0, ref_lines=(RefLineSpec(0.0, "0%均衡轴", "0% Parity", "neutral"),)),
    "M5.32": AxisSpec("level_band", "x", 3.5, hard_min=0.0, ref_lines=(RefLineSpec(2.8, "2.8x科技冷清", "2.8x Cold", "bull"), RefLineSpec(10.5, "10.5x科技拥挤", "10.5x Crowded", "bear"))),
    "M5.33": AxisSpec("level_band", "x", 0.25, hard_min=0.0),
    "M5.34": AxisSpec("pivot_anchored", "score", 26.0, pivot=50.0, hard_min=0.0, hard_max=100.0, ref_lines=(RefLineSpec(38.0, "38风控线", "38 Risk", "bear"), RefLineSpec(50.0, "50均衡", "50 Neutral", "neutral"), RefLineSpec(62.0, "62进攻线", "62 Bull", "bull"))),
    "M5.35": AxisSpec("pivot_anchored", "%", 25.0, pivot=75.0, ref_lines=(RefLineSpec(75.0, "75%常态中枢", "75% Norm", "neutral"), RefLineSpec(82.0, "82%方差主导警戒", "82% Risk Warn", "warn"), RefLineSpec(100.0, "100%红利反向减震线", "100% Hedge Offset", "bull"))),
}


def get_indicator_axis_spec(indicator_id: str, cfg_or_unit: Any = "", *, cfg: Any = None) -> AxisSpec:
    """Lookup physical AxisSpec for `indicator_id`, dynamically syncing thresholds when `cfg` is supplied."""
    unit_fallback = cfg_or_unit if isinstance(cfg_or_unit, str) else ""
    eff_cfg = cfg if cfg is not None else (cfg_or_unit if not isinstance(cfg_or_unit, str) else None)
    base = INDICATOR_AXIS_SPECS.get(indicator_id)
    if base is None:
        return AxisSpec(mode="level_band", unit=unit_fallback, min_span=1.0)
    th = getattr(eff_cfg, "thresholds", None)
    if not isinstance(th, dict):
        return base

    if indicator_id == "M1.03":
        ice = float(th.get("broad", {}).get("ma20_breadth_ice", 15.0))
        hot = float(th.get("broad", {}).get("ma20_breadth_overheat", 82.0))
        return AxisSpec(base.mode, base.unit, base.min_span, base.pivot, base.hard_min, base.hard_max, (
            RefLineSpec(ice, f"{ice:g}%冰点", f"{ice:g}% Ice", "bull"),
            RefLineSpec(50.0, "50%中轴", "50% Mid", "neutral"),
            RefLineSpec(hot, f"{hot:g}%过热", f"{hot:g}% Overheat", "bear"),
        ))
    if indicator_id == "M1.06":
        broad = th.get("broad") if isinstance(th.get("broad"), dict) else {}
        ice = float(broad.get("turnover_ice", 1.0))
        hot = float(broad.get("turnover_overheat", 2.8))
        return AxisSpec(base.mode, base.unit, base.min_span, base.pivot, base.hard_min, base.hard_max, (
            RefLineSpec(ice, f"{ice:g}%地量", f"{ice:g}% Dry", "bull"),
            RefLineSpec(hot, f"{hot:g}%高换手", f"{hot:g}% Hot", "warn"),
        ))
    if indicator_id == "M1.08":
        cold = float(th.get("broad", {}).get("margin_buy_cold", 6.8))
        hot = float(th.get("broad", {}).get("margin_buy_hot", 10.8))
        return AxisSpec(base.mode, base.unit, base.min_span, base.pivot, base.hard_min, base.hard_max, (
            RefLineSpec(cold, f"{cold:g}%冰点", f"{cold:g}% Cold", "bull"),
            RefLineSpec(hot, f"{hot:g}%过热", f"{hot:g}% Hot", "warn"),
        ))
    if indicator_id == "M2.09":
        disc = float(th.get("smart_money", {}).get("im_deep_discount_ann_pct", -12.0))
        return AxisSpec(base.mode, base.unit, base.min_span, base.pivot, base.hard_min, base.hard_max, (
            RefLineSpec(0.0, "0%平水", "0% Flat", "neutral"),
            RefLineSpec(disc, f"{disc:g}%深贴水", f"{disc:g}% Deep Disc", "warn"),
        ))
    if indicator_id == "M3.17":
        ice = float(th.get("tech", {}).get("tmt_crowding_ice_pct", 17.5))
        red = float(th.get("tech", {}).get("tmt_crowding_red_pct", 38.5))
        return AxisSpec(base.mode, base.unit, base.min_span, base.pivot, base.hard_min, base.hard_max, (
            RefLineSpec(ice, f"{ice:g}%冰点", f"{ice:g}% Ice", "bull"),
            RefLineSpec(red, f"{red:g}%红灯", f"{red:g}% Red", "bear"),
        ))
    return base
