"""Aggregated Module 1 & Module 2 catalog specifications."""

from __future__ import annotations

from stock_monitor.catalog.entries_m1 import ENTRIES_M1
from stock_monitor.catalog.entries_m2 import ENTRIES_M2
from stock_monitor.catalog.schema import IndicatorDocSpec

ENTRIES_M1_M2: tuple[IndicatorDocSpec, ...] = ENTRIES_M1 + ENTRIES_M2
