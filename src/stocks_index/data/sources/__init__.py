"""Upstream market data source adapters (isolated from indicator modules)."""

from stocks_index.data.sources.akshare_source import AKShareSource
from stocks_index.data.sources.demo_source import DEMO_SCENARIOS, DemoScenarioSource

__all__ = ["AKShareSource", "DEMO_SCENARIOS", "DemoScenarioSource"]
