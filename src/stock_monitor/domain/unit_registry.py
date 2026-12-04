"""Canonical Physical & Statistical Unit Registry (`domain/unit_registry.py`).

Single source of truth for unit codes, English/Chinese display labels, axis-sharing groups,
and numeric formatting across Python indicator modules, catalog docs, and Web SVG charts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class UnitSpec:
    """Immutable specification of an indicator or sub-series physical/statistical unit."""

    code: str
    en_label: str
    zh_label: str
    axis_group: str
    decimals: int = 2
    tight_suffix: bool = False
    show_on_axis_tick: bool = True


UNIT_REGISTRY: dict[str, UnitSpec] = {
    "%": UnitSpec("%", "%", "%", axis_group="%", decimals=2, tight_suffix=True, show_on_axis_tick=True),
    "pp": UnitSpec("pp", "pp", "pp", axis_group="%", decimals=2, tight_suffix=True, show_on_axis_tick=True),
    "bp": UnitSpec("bp", "bp", "bp", axis_group="bp", decimals=1, tight_suffix=True, show_on_axis_tick=True),
    "x": UnitSpec("x", "x", "倍", axis_group="x", decimals=2, tight_suffix=True, show_on_axis_tick=True),
    "Tn": UnitSpec("Tn", "Tn", "万亿", axis_group="Tn", decimals=2, tight_suffix=True, show_on_axis_tick=True),
    "yi": UnitSpec("yi", "100M", "亿", axis_group="yi", decimals=2, tight_suffix=False, show_on_axis_tick=False),
    "100M": UnitSpec("100M", "100M", "亿", axis_group="yi", decimals=2, tight_suffix=False, show_on_axis_tick=False),
    "USD": UnitSpec("USD", "USD", "美元", axis_group="USD", decimals=2, tight_suffix=False, show_on_axis_tick=False),
    "RMB": UnitSpec("RMB", "RMB", "元", axis_group="RMB", decimals=2, tight_suffix=False, show_on_axis_tick=False),
    "RMB/t": UnitSpec("RMB/t", "RMB/t", "元/吨", axis_group="RMB/t", decimals=0, tight_suffix=False, show_on_axis_tick=False),
    "RMB/bbl": UnitSpec("RMB/bbl", "RMB/bbl", "元/桶", axis_group="RMB/bbl", decimals=1, tight_suffix=False, show_on_axis_tick=False),
    "CNH": UnitSpec("CNH", "CNH", "汇率", axis_group="CNH", decimals=4, tight_suffix=False, show_on_axis_tick=False),
    "%/100M": UnitSpec("%/100M", "%/100M", "%/亿", axis_group="%/100M", decimals=2, tight_suffix=False, show_on_axis_tick=False),
    "idx": UnitSpec("idx", "idx", "点", axis_group="idx", decimals=2, tight_suffix=False, show_on_axis_tick=False),
    "pts": UnitSpec("pts", "pts", "点", axis_group="pts", decimals=2, tight_suffix=False, show_on_axis_tick=False),
    "score": UnitSpec("score", "pts", "分", axis_group="score", decimals=2, tight_suffix=False, show_on_axis_tick=False),
    "z": UnitSpec("z", "z", "σ", axis_group="z", decimals=2, tight_suffix=True, show_on_axis_tick=False),
    "corr": UnitSpec("corr", "corr", "ρ", axis_group="corr", decimals=2, tight_suffix=False, show_on_axis_tick=False),
    "sharpe": UnitSpec("sharpe", "sharpe", "夏普", axis_group="sharpe", decimals=2, tight_suffix=False, show_on_axis_tick=False),
    "beta": UnitSpec("beta", "beta", "β", axis_group="beta", decimals=2, tight_suffix=False, show_on_axis_tick=False),
    "flag": UnitSpec("flag", "flag", "档", axis_group="flag", decimals=0, tight_suffix=False, show_on_axis_tick=False),
    "bool": UnitSpec("bool", "bool", "布尔", axis_group="bool", decimals=0, tight_suffix=False, show_on_axis_tick=False),
    "RRG": UnitSpec("RRG", "RRG", "四象限", axis_group="RRG", decimals=2, tight_suffix=False, show_on_axis_tick=False),
}


def validate_unit_code(code: str) -> bool:
    """Return True if `code` is a registered canonical unit code."""
    return code in UNIT_REGISTRY


def localize_unit(code: str | None, lang: str = "en") -> str:
    """Convert an internal unit code to its clean English or Chinese display string."""
    if not code:
        return ""
    spec = UNIT_REGISTRY.get(code)
    if spec is None:
        return code
    return spec.zh_label if lang == "zh" else spec.en_label


def localize_axis_unit_in_place(axis_dict: dict[str, Any] | None, lang: str) -> None:
    """Update `axis_dict['unit']` using `UNIT_REGISTRY` when present."""
    if isinstance(axis_dict, dict) and axis_dict.get("unit"):
        axis_dict["unit"] = localize_unit(str(axis_dict["unit"]), lang)
