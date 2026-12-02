"""Aggregated Modules 3–6 catalog specifications."""

from __future__ import annotations

from stock_monitor.catalog.entries_m3 import ENTRIES_M3
from stock_monitor.catalog.entries_m4 import ENTRIES_M4
from stock_monitor.catalog.entries_m5_m6 import ENTRIES_M5_M6
from stock_monitor.catalog.schema import IndicatorDocSpec

ENTRIES_M3_M6: tuple[IndicatorDocSpec, ...] = ENTRIES_M3 + ENTRIES_M4 + ENTRIES_M5_M6
