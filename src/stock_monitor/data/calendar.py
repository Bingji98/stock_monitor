"""UTC session-close causal cross-market time alignment and holiday return handling."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

from stock_monitor.domain.enums import ExchangeCalendar

# Official SSE / SZSE / CFFEX weekday holiday closures (2023 - 2027)
_CN_HOLIDAY_RANGES: tuple[tuple[str, str], ...] = (
    # 2023
    ("2023-01-02", "2023-01-02"),
    ("2023-01-23", "2023-01-27"),
    ("2023-04-05", "2023-04-05"),
    ("2023-05-01", "2023-05-03"),
    ("2023-06-22", "2023-06-23"),
    ("2023-09-29", "2023-10-06"),
    # 2024
    ("2024-01-01", "2024-01-01"),
    ("2024-02-09", "2024-02-16"),
    ("2024-04-04", "2024-04-05"),
    ("2024-05-01", "2024-05-03"),
    ("2024-06-10", "2024-06-10"),
    ("2024-09-16", "2024-09-17"),
    ("2024-10-01", "2024-10-07"),
    # 2025
    ("2025-01-01", "2025-01-01"),
    ("2025-01-28", "2025-02-04"),
    ("2025-04-04", "2025-04-04"),
    ("2025-05-01", "2025-05-05"),
    ("2025-06-02", "2025-06-02"),
    ("2025-10-01", "2025-10-08"),
    # 2026 (SSE Announcement c_20251222_10802507)
    ("2026-01-01", "2026-01-02"),
    ("2026-02-16", "2026-02-23"),
    ("2026-04-06", "2026-04-06"),
    ("2026-05-01", "2026-05-05"),
    ("2026-06-19", "2026-06-19"),
    ("2026-09-25", "2026-09-25"),
    ("2026-10-01", "2026-10-07"),
    # 2027
    ("2027-01-01", "2027-01-01"),
    ("2027-02-05", "2027-02-12"),
    ("2027-04-05", "2027-04-05"),
    ("2027-05-03", "2027-05-05"),
    ("2027-06-09", "2027-06-09"),
    ("2027-09-15", "2027-09-15"),
    ("2027-10-01", "2027-10-07"),
)


def _expand_holidays() -> frozenset[date]:
    days: set[date] = set()
    for start_s, end_s in _CN_HOLIDAY_RANGES:
        cur = date.fromisoformat(start_s)
        end = date.fromisoformat(end_s)
        while cur <= end:
            days.add(cur)
            cur += timedelta(days=1)
    return frozenset(days)


CN_STATUTORY_HOLIDAYS: frozenset[date] = _expand_holidays()


def is_cn_trading_day(d: date) -> bool:
    """Return True iff `d` is a Mon-Fri session not closed for a Mainland China statutory holiday."""
    return d.weekday() < 5 and d not in CN_STATUTORY_HOLIDAYS


def next_cn_trading_day(d: date) -> date:
    """Return `d` if it is a Mainland trading day, else roll forward to the next active session."""
    cur = d
    while not is_cn_trading_day(cur):
        cur += timedelta(days=1)
    return cur


def prev_cn_trading_day(d: date) -> date:
    """Return `d` if it is a Mainland trading day, else step backward to the prior active session."""
    cur = d
    while not is_cn_trading_day(cur):
        cur -= timedelta(days=1)
    return cur

# Canonical daily session close UTC hour+minute offsets from trade_date 00:00 UTC
_SESSION_CLOSE_UTC_OFFSETS: dict[ExchangeCalendar, pd.Timedelta] = {
    ExchangeCalendar.SSE: pd.Timedelta(hours=7, minutes=0),      # 15:00 BJT
    ExchangeCalendar.SHFE: pd.Timedelta(hours=7, minutes=0),     # 15:00 BJT day close
    ExchangeCalendar.CFFEX: pd.Timedelta(hours=7, minutes=15),   # 15:15 BJT
    ExchangeCalendar.HKEX: pd.Timedelta(hours=8, minutes=0),     # 16:00 HKT
    ExchangeCalendar.SGX: pd.Timedelta(hours=9, minutes=0),      # 17:00 SGT day / evening ref
    ExchangeCalendar.US: pd.Timedelta(hours=21, minutes=0),      # 16:00 ET (~04:00/05:00 BJT T+1)
    ExchangeCalendar.FX24: pd.Timedelta(hours=7, minutes=0),     # Sampled at CN close 15:00 BJT
}


def session_close_utc_timestamp(
    trade_date: pd.Timestamp,
    calendar: ExchangeCalendar,
) -> pd.Timestamp:
    """Convert a naive market trade_date into its exact UTC session close timestamp."""
    day = pd.Timestamp(trade_date).normalize().tz_localize("UTC")
    offset = _SESSION_CLOSE_UTC_OFFSETS.get(calendar, pd.Timedelta(hours=7))
    return day + offset


def _close_utc_series(dates: pd.DatetimeIndex, calendar: ExchangeCalendar) -> pd.Series:
    norm = pd.to_datetime(dates).normalize().tz_localize("UTC")
    offset = _SESSION_CLOSE_UTC_OFFSETS.get(calendar, pd.Timedelta(hours=7))
    return pd.Series(norm + offset, index=dates)


def align_series_causal(
    source: pd.Series,
    source_calendar: ExchangeCalendar,
    target_dates: pd.DatetimeIndex,
    target_calendar: ExchangeCalendar = ExchangeCalendar.SSE,
    max_staleness_days: int = 7,
) -> pd.DataFrame:
    """Align an external market series to target_dates strictly without lookahead.

    A source observation at date S is visible at target date T iff:
        session_close_utc(S, source_calendar) <= session_close_utc(T, target_calendar)
    """
    tgt_idx = pd.DatetimeIndex(pd.to_datetime(target_dates))
    if source.empty or len(tgt_idx) == 0:
        return pd.DataFrame(
            {"value": np.nan, "is_stale": True},
            index=tgt_idx,
        )

    src_clean = source.dropna().astype(float).sort_index()
    if src_clean.empty:
        return pd.DataFrame(
            {"value": np.nan, "is_stale": True},
            index=tgt_idx,
        )

    src_utc = _close_utc_series(pd.DatetimeIndex(src_clean.index), source_calendar)
    tgt_utc = _close_utc_series(tgt_idx, target_calendar)

    left = pd.DataFrame({"target_date": tgt_idx, "close_utc": tgt_utc.to_numpy()}).sort_values("close_utc")
    right = pd.DataFrame(
        {
            "src_close_utc": src_utc.to_numpy(),
            "value": src_clean.to_numpy(),
        }
    ).sort_values("src_close_utc")

    merged = pd.merge_asof(
        left,
        right,
        left_on="close_utc",
        right_on="src_close_utc",
        direction="backward",
    )

    age_days = (merged["close_utc"] - merged["src_close_utc"]).dt.total_seconds() / 86400.0
    is_stale = merged["value"].isna() | (age_days > float(max_staleness_days))
    vals = merged["value"].where(~is_stale, np.nan)

    out = pd.DataFrame(
        {
            "value": vals.to_numpy(),
            "is_stale": is_stale.to_numpy(dtype=bool),
        },
        index=pd.DatetimeIndex(merged["target_date"]),
    )
    return out.reindex(tgt_idx)


def align_cross_market_returns(
    cn_close: pd.Series,
    other_close: pd.Series,
    other_calendar: ExchangeCalendar,
    cn_calendar: ExchangeCalendar = ExchangeCalendar.SSE,
) -> pd.DataFrame:
    """Align price levels causally on CN active sessions first, then compute matched step returns.

    Avoids injecting synthetic 0% holiday returns while capturing cumulative offshore moves
    across multi-day domestic holidays without lookahead.
    """
    cn_s = cn_close.dropna().astype(float).sort_index()
    cn_dates = pd.DatetimeIndex(cn_s.index)
    # Use relaxed staleness (15d) to span Golden Week / Spring Festival cumulative moves
    other_aligned = align_series_causal(
        source=other_close,
        source_calendar=other_calendar,
        target_dates=cn_dates,
        target_calendar=cn_calendar,
        max_staleness_days=15,
    )["value"]

    df = pd.DataFrame(
        {
            "cn_ret": cn_s.pct_change(),
            "other_ret": other_aligned.pct_change(),
        },
        index=cn_dates,
    )
    return df.dropna()
