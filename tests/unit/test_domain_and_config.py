"""Unit tests for domain enums, board price-limit math, DTOs, and YAML config loader."""

from __future__ import annotations

from pathlib import Path

import pytest

from stock_monitor.config import AppConfig, load_app_config
from stock_monitor.domain.enums import (
    AssetClass,
    BarbellRole,
    BoardType,
    ExchangeCalendar,
    RegimeAllocation,
    SignalState,
)
from stock_monitor.domain.market_data import evaluate_price_limit_flags, infer_board_type
from stock_monitor.domain.signals import IndicatorReading, ScoreCard
from stock_monitor.domain.universe import AssetSpec


def test_infer_board_type_from_symbol() -> None:
    assert infer_board_type("688981.SH") == BoardType.STAR
    assert infer_board_type("300308.SZ") == BoardType.CHINEXT
    assert infer_board_type("830799.BJ") == BoardType.BSE
    assert infer_board_type("600900.SH") == BoardType.MAIN
    assert infer_board_type("000001.SZ") == BoardType.MAIN


def test_price_limit_flags_respect_board_st_ipo_and_raw_rounding() -> None:
    # Main board +10% sealed one-word limit-up (high == low == close == limit_up)
    one_word = evaluate_price_limit_flags(
        prev_close=10.00,
        open_p=11.00,
        high_p=11.00,
        low_p=11.00,
        close_p=11.00,
        volume=500.0,
        board=BoardType.MAIN,
        is_st=False,
        listed_days=100,
    )
    assert one_word.is_limit_up is True
    assert one_word.is_one_word_limit is True
    assert one_word.touched_limit_up is True
    assert one_word.is_broken_limit_up is False

    # STAR board +20% touched limit-up then pulled back (broken limit-up)
    broken_star = evaluate_price_limit_flags(
        prev_close=50.00,
        open_p=52.00,
        high_p=60.00,
        low_p=51.50,
        close_p=56.20,
        volume=120000.0,
        board=BoardType.STAR,
        is_st=False,
        listed_days=200,
    )
    assert broken_star.is_limit_up is False
    assert broken_star.touched_limit_up is True
    assert broken_star.is_broken_limit_up is True

    # ST stock ±5% limit-down
    st_down = evaluate_price_limit_flags(
        prev_close=10.00,
        open_p=9.60,
        high_p=9.65,
        low_p=9.50,
        close_p=9.50,
        volume=8000.0,
        board=BoardType.MAIN,
        is_st=True,
        listed_days=300,
    )
    assert st_down.is_limit_down is True

    # IPO first 5 days have no price limit even on +80% surge
    ipo_day = evaluate_price_limit_flags(
        prev_close=20.00,
        open_p=35.00,
        high_p=38.00,
        low_p=30.00,
        close_p=36.00,
        volume=500000.0,
        board=BoardType.STAR,
        is_st=False,
        listed_days=3,
    )
    assert ipo_day.is_limit_up is False
    assert ipo_day.touched_limit_up is False

    # Suspended day (volume == 0) is marked suspended and not limit-locked
    halted = evaluate_price_limit_flags(
        prev_close=15.00,
        open_p=15.00,
        high_p=15.00,
        low_p=15.00,
        close_p=15.00,
        volume=0.0,
        board=BoardType.MAIN,
        is_st=False,
        listed_days=90,
    )
    assert halted.is_suspended is True
    assert halted.is_one_word_limit is False


def test_asset_spec_validation_and_immutability() -> None:
    spec = AssetSpec(
        symbol="SECTOR:ROBOTICS",
        name="Humanoid Robotics",
        asset_class=AssetClass.SECTOR_BASKET,
        calendar=ExchangeCalendar.SSE,
        barbell_role=BarbellRole.WATCHLIST,
        include_in_barbell=False,
        tags=("robotics", "ai"),
        members=("002050.SZ", "603728.SH"),
    )
    assert spec.symbol == "SECTOR:ROBOTICS"
    assert spec.include_in_barbell is False
    with pytest.raises(Exception):
        spec.name = "mutated"  # type: ignore[misc]


def test_warmup_scorecard_and_reading_representation() -> None:
    reading = IndicatorReading(
        indicator_id="M1.01",
        name="All-A Equity Risk Premium (ERP)",
        module="broad_market",
        raw_value=3.45,
        unit="%",
        percentile_3y=None,
        zscore_3y=None,
        delta_5d=0.05,
        delta_20d=0.18,
        signal=SignalState.WARMUP,
        interpretation="Insufficient lookback window (warmup)",
    )
    assert reading.trend_arrow == "↑"
    assert reading.signal == SignalState.WARMUP

    card = ScoreCard(
        card_id="broad",
        title="Broad Market Regime",
        score=None,
        state=SignalState.WARMUP,
        summary="Warmup period",
    )
    assert card.is_warmup is True
    assert RegimeAllocation.TECH_OFFENSE.value == "tech_offense"


def test_load_app_config_from_workspace_yaml() -> None:
    root = Path(__file__).resolve().parents[2]
    cfg = load_app_config(root / "config")
    assert isinstance(cfg, AppConfig)
    assert cfg.benchmarks["broad"] == "000300.SH"
    assert cfg.benchmarks["dividend"] == "000922.CSI"
    symbols = {a.symbol for a in cfg.assets}
    assert {"SECTOR:COMPUTING", "SECTOR:CN_SUB", "SECTOR:SEMICONDUCTOR", "000922.CSI"} <= symbols
    assert "SECTOR:AI" not in symbols
    by_sym = {a.symbol: set(a.members) for a in cfg.assets}
    assert by_sym["SECTOR:COMPUTING"].isdisjoint(by_sym["SECTOR:CN_SUB"])
    assert by_sym["SECTOR:COMPUTING"].isdisjoint(by_sym["SECTOR:SEMICONDUCTOR"])
    assert by_sym["SECTOR:CN_SUB"].isdisjoint(by_sym["SECTOR:SEMICONDUCTOR"])
    assert cfg.windows["percentile_lookback"] == 750
    assert cfg.thresholds["tech"]["tmt_crowding_red_pct"] == pytest.approx(38.5)
