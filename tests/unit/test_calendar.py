"""Unit tests for UTC session-close causal cross-market alignment and holiday handling."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from stock_monitor.data.calendar import (
    align_cross_market_returns,
    align_series_causal,
    session_close_utc_timestamp,
)
from stock_monitor.domain.enums import ExchangeCalendar


def test_us_close_t_never_leaks_into_cn_close_t() -> None:
    """US Day T closes at 21:00 UTC (05:00 BJT T+1), AFTER SSE Day T (07:00 UTC).
    Therefore SSE[T] MUST see US[T-1], never US[T].
    """
    dates = pd.to_datetime(["2026-05-11", "2026-05-12", "2026-05-13"])
    sox = pd.Series([5000.0, 5200.0, 4800.0], index=dates, name="SOX")

    aligned = align_series_causal(
        source=sox,
        source_calendar=ExchangeCalendar.US,
        target_dates=dates,
        target_calendar=ExchangeCalendar.SSE,
        max_staleness_days=5,
    )
    # On 2026-05-11 at 07:00 UTC, US[2026-05-11] hasn't happened yet -> NaN
    assert np.isnan(aligned["value"].iloc[0])
    # On 2026-05-12 at 07:00 UTC, latest completed US close is 2026-05-11 (5000.0), NOT 5200.0!
    assert aligned["value"].iloc[1] == pytest.approx(5000.0)
    # On 2026-05-13 at 07:00 UTC, latest completed US close is 2026-05-12 (5200.0)
    assert aligned["value"].iloc[2] == pytest.approx(5200.0)
    assert bool(aligned["is_stale"].iloc[2]) is False


def test_staleness_flag_triggers_beyond_max_gap() -> None:
    src_dates = pd.to_datetime(["2026-05-01"])
    src = pd.Series([142.5], index=src_dates)
    target_dates = pd.to_datetime(["2026-05-04", "2026-05-12"])

    aligned = align_series_causal(
        source=src,
        source_calendar=ExchangeCalendar.SSE,
        target_dates=target_dates,
        target_calendar=ExchangeCalendar.SSE,
        max_staleness_days=5,
    )
    assert aligned["value"].iloc[0] == pytest.approx(142.5)
    assert bool(aligned["is_stale"].iloc[0]) is False
    # 11 days stale -> flagged stale and masked to NaN
    assert bool(aligned["is_stale"].iloc[1]) is True
    assert np.isnan(aligned["value"].iloc[1])


def test_cross_market_returns_accumulate_holiday_move_without_zero_padding() -> None:
    # CN closes during a 3-day holiday (May 4-6) while US trades continuously (with Apr 30 prior close)
    us_dates = pd.bdate_range("2026-04-30", "2026-05-08")
    us_prices = pd.Series([100.0, 101.0, 103.0, 106.0, 109.0, 111.0, 112.0], index=us_dates)
    cn_dates = pd.to_datetime(["2026-05-01", "2026-05-07", "2026-05-08"])
    cn_prices = pd.Series([3000.0, 3060.0, 3090.0], index=cn_dates)

    aligned_rets = align_cross_market_returns(
        cn_close=cn_prices,
        other_close=us_prices,
        other_calendar=ExchangeCalendar.US,
    )
    assert list(aligned_rets.columns) == ["cn_ret", "other_ret"]
    # Post-holiday CN return on May 7 is (3060/3000 - 1) = +2.0%, and US return reflects cumulative holiday move
    assert aligned_rets.loc[pd.Timestamp("2026-05-07"), "cn_ret"] == pytest.approx(0.02)
    assert aligned_rets.loc[pd.Timestamp("2026-05-07"), "other_ret"] > 0.05


def test_session_close_utc_ordering() -> None:
    d = pd.Timestamp("2026-06-01")
    sse_ts = session_close_utc_timestamp(d, ExchangeCalendar.SSE)
    us_ts = session_close_utc_timestamp(d, ExchangeCalendar.US)
    assert sse_ts < us_ts
