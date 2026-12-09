"""UTC session-close causal cross-market time alignment and holiday return handling."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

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


CST_TZ = timezone(timedelta(hours=8))


def latest_completed_trading_day(now_cst: datetime) -> date:
    """Return the most recent Mainland trading date whose session is active or completed."""
    d = now_cst.date()
    if not is_cn_trading_day(d):
        return prev_cn_trading_day(d - timedelta(days=1))
    if (now_cst.hour, now_cst.minute) < (9, 15):
        return prev_cn_trading_day(d - timedelta(days=1))
    return d


def is_a_share_trading_session(now_cst: datetime) -> bool:
    """True during active Mainland SSE/SZSE trading days 09:15-11:35 and 12:55-15:05 Asia/Shanghai."""
    if not is_cn_trading_day(now_cst.date()):
        return False
    hm = (now_cst.hour, now_cst.minute)
    return (9, 15) <= hm <= (11, 35) or (12, 55) <= hm <= (15, 5)


def evaluate_live_cache_policy(
    row_count: int,
    max_trade_date: str | None,
    snapshot_created_utc: datetime | None,
    *,
    now_cst: datetime | None = None,
    ttl_seconds: float = 30.0,
) -> tuple[bool, str]:
    """Decide whether browser page load can serve SQLite cache (<30ms) without external HTTP calls."""
    if row_count < 180 or not max_trade_date or snapshot_created_utc is None:
        return False, "cold_bootstrap"

    cur_cst = (now_cst or datetime.now(CST_TZ)).astimezone(CST_TZ)
    synced_cst = snapshot_created_utc.astimezone(CST_TZ)
    age_sec = max(0.0, (cur_cst - synced_cst).total_seconds())

    if is_a_share_trading_session(cur_cst):
        if age_sec < ttl_seconds:
            return True, "intraday_ttl_hit"
        return False, "intraday_live_refresh"

    today_str = cur_cst.date().isoformat()
    hm = (cur_cst.hour, cur_cst.minute)

    if is_cn_trading_day(cur_cst.date()) and (11, 35) < hm < (12, 55):
        morning_close_dt = cur_cst.replace(hour=11, minute=30, second=0, microsecond=0)
        if (max_trade_date >= today_str and synced_cst >= morning_close_dt) or age_sec < 300.0:
            return True, "lunch_break_cached"
        return False, "lunch_needs_morning_close"

    if is_cn_trading_day(cur_cst.date()) and hm > (15, 5):
        close_dt = cur_cst.replace(hour=15, minute=1, second=0, microsecond=0)
        if max_trade_date >= today_str and synced_cst >= close_dt:
            return True, "post_close_cached"
        if max_trade_date < today_str and age_sec < 1800.0:
            return True, "post_close_recent_sync"
        return False, "post_close_needs_final_sync"

    target_day = latest_completed_trading_day(cur_cst)
    target_str = target_day.isoformat()
    target_close_dt = datetime(target_day.year, target_day.month, target_day.day, 15, 1, tzinfo=CST_TZ)
    if max_trade_date >= target_str and synced_cst >= target_close_dt:
        return True, "off_hours_up_to_date"
    if age_sec < 1800.0:
        return True, "off_hours_recent_sync"
    return False, "off_hours_stale_db"


def align_level_to_sse_causal(raw_s: pd.Series, target_dates: pd.DatetimeIndex) -> pd.Series:
    """Causally align a <=15:00 CST rate/level series onto SSE sessions without dropping weekend/holiday fixes."""
    if raw_s.empty:
        return pd.Series(dtype=float)
    clean = raw_s.dropna().sort_index()
    clean = clean[~clean.index.duplicated(keep="last")]
    if clean.empty or len(target_dates) == 0:
        return clean
    tgt = pd.DatetimeIndex(target_dates).sort_values().unique()
    clipped = clean.loc[clean.index <= tgt[-1]]
    if clipped.empty:
        return pd.Series(dtype=float)
    union_idx = tgt.union(clipped.index).sort_values()
    return clipped.reindex(union_idx).ffill().reindex(tgt)
