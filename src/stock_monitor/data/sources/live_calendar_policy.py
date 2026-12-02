"""Exchange contract roll calendars, incremental window sizing & live SQLite cache TTL policy."""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta, timezone

import numpy as np

from stock_monitor.data.calendar import (
    is_cn_trading_day,
    next_cn_trading_day,
    prev_cn_trading_day,
)

def _ticker_to_qq_code(symbol: str) -> str:
    code, _, suffix = symbol.upper().partition(".")
    if suffix in {"SH", "CSI"} or code.startswith(("51", "56", "58", "60", "68")):
        return f"sh{code}"
    if suffix == "BJ" or code.startswith(("8", "43", "92")):
        return f"bj{code}"
    return f"sz{code}"


def _third_friday(year: int, month: int) -> date:
    cal = calendar.monthcalendar(year, month)
    fridays = [wk[calendar.FRIDAY] for wk in cal if wk[calendar.FRIDAY] != 0]
    return date(year, month, fridays[2])


def _fourth_wednesday(year: int, month: int) -> date:
    cal = calendar.monthcalendar(year, month)
    weds = [wk[calendar.WEDNESDAY] for wk in cal if wk[calendar.WEDNESDAY] != 0]
    return date(year, month, weds[3])


def _cffex_expiry_date(year: int, month: int) -> date:
    """CFFEX index futures settle on the 3rd Friday, rolling forward to next CN trading day on holidays."""
    return next_cn_trading_day(_third_friday(year, month))


def _sse_option_expiry_date(year: int, month: int) -> date:
    """SSE ETF options expire on the 4th Wednesday, rolling forward to next CN trading day on holidays."""
    return next_cn_trading_day(_fourth_wednesday(year, month))


def _active_cffex_contracts(ref: date | None = None) -> tuple[str, int, str, int]:
    """Return (front_yymm, front_dte, far_quarter_yymm, far_dte) for CFFEX index futures."""
    today = ref or date.today()
    y, m = today.year, today.month
    exp_cur = _cffex_expiry_date(y, m)
    if (exp_cur - today).days <= 2:
        m += 1
        if m > 12:
            m = 1
            y += 1
        exp_front = _cffex_expiry_date(y, m)
    else:
        exp_front = exp_cur
    front_yymm = f"{exp_front.year % 100:02d}{exp_front.month:02d}"
    front_dte = max(1, (exp_front - today).days)

    # Pick next quarterly month (03, 06, 09, 12) at least 45 days ahead
    qy, qm = exp_front.year, exp_front.month
    while True:
        qm += 1
        if qm > 12:
            qm = 1
            qy += 1
        if qm in {3, 6, 9, 12}:
            exp_far = _cffex_expiry_date(qy, qm)
            if (exp_far - today).days >= 45:
                break
    far_yymm = f"{exp_far.year % 100:02d}{exp_far.month:02d}"
    far_dte = max(30, (exp_far - today).days)
    return front_yymm, front_dte, far_yymm, far_dte


def _listed_cffex_yymms(ref: date | None = None) -> tuple[str, str, str, str]:
    """Return the exact 4 CFFEX listed contracts (current, next, subsequent 2 quarters) on `ref`."""
    today = ref or date.today()
    y, m = today.year, today.month
    if today > _cffex_expiry_date(y, m):
        m += 1
        if m > 12:
            m = 1
            y += 1
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    q_list: list[str] = []
    qy, qm = ny, nm
    while len(q_list) < 2:
        qm += 1
        if qm > 12:
            qm = 1
            qy += 1
        if qm in {3, 6, 9, 12}:
            q_list.append(f"{qy % 100:02d}{qm:02d}")
    return (
        f"{y % 100:02d}{m:02d}",
        f"{ny % 100:02d}{nm:02d}",
        q_list[0],
        q_list[1],
    )


def _active_commodity_contracts(ref: date | None = None) -> tuple[str, str]:
    """Return (front_main_yymm, next_main_yymm) across standard Chinese 01/05/09 main contract cycle."""
    today = ref or date.today()
    candidates: list[date] = []
    for yr in (today.year, today.year + 1):
        for mo in (1, 5, 9):
            # Roll out of delivery month ~20 days prior (around 10th of preceding month)
            exp_approx = date(yr, mo, 15)
            if (exp_approx - today).days >= 28:
                candidates.append(exp_approx)
    candidates.sort()
    f_dt, q_dt = candidates[0], candidates[1]
    return f"{f_dt.year % 100:02d}{f_dt.month:02d}", f"{q_dt.year % 100:02d}{q_dt.month:02d}"


def _active_option_yymm(ref: date | None = None) -> str:
    today = ref or date.today()
    y, m = today.year, today.month
    if (_sse_option_expiry_date(y, m) - today).days <= 1:
        m += 1
        if m > 12:
            m = 1
            y += 1
    return f"{y % 100:02d}{m:02d}"


_CST = timezone(timedelta(hours=8))


_INDEX_ANN_DIV_YIELD: dict[str, float] = {
    "IH": 0.030,
    "IF": 0.026,
    "IC": 0.017,
    "IM": 0.011,
}


def _seasonal_expected_div_pts(ref_dt: date, spot: float, dte: int, sym: str) -> float:
    """Estimate causal expected cash dividend points over `(ref_dt, ref_dt + dte]`.

    In China A-shares, ~75% of annual index cash dividends go ex-dividend during May 15 – July 31
    (78 calendar days), and ~25% across the remaining 287 days.
    """
    if dte <= 0 or spot <= 0.0:
        return 0.0
    ann_dy = _INDEX_ANN_DIV_YIELD.get(sym, 0.02)
    peak_daily = 0.75 / 78.0
    off_daily = 0.25 / 287.0
    frac = 0.0
    for step in range(1, dte + 1):
        cur = ref_dt + timedelta(days=step)
        if (cur.month == 5 and cur.day >= 15) or cur.month in (6, 7):
            frac += peak_daily
        else:
            frac += off_daily
    return round(spot * ann_dy * frac, 4)


def compute_incremental_lmt(
    row_count: int,
    max_trade_date: str | None,
    *,
    lookback_bars: int = 850,
    today: date | None = None,
) -> int:
    """Compute exact K-line bar count needed to resume from SQLite MAX(trade_date).

    - Cold or under-backfilled DB (`row_count < min_warm`): full `lookback_bars` (850).
    - Same-day intraday refresh (`today <= max_trade_date`): `lmt = 2` (today + yesterday).
    - Multi-day / 1-week / multi-week gap: exact missing weekday sessions + 2 overlap bars.
    """
    min_warm = min(max(180, int(lookback_bars * 0.60)), 520)
    if row_count < min_warm or not max_trade_date:
        return lookback_bars
    try:
        last_dt = date.fromisoformat(max_trade_date[:10])
    except ValueError:
        return lookback_bars
    ref_day = today or datetime.now(_CST).date()
    if ref_day <= last_dt:
        return 2
    missing_bdays = int(np.busday_count(last_dt.isoformat(), ref_day.isoformat()))
    return min(lookback_bars, max(3, missing_bdays + 2))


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

    cur_cst = (now_cst or datetime.now(_CST)).astimezone(_CST)
    synced_cst = snapshot_created_utc.astimezone(_CST)
    age_sec = max(0.0, (cur_cst - synced_cst).total_seconds())

    # 1. Intraday continuous auction / call auction: 30-second anti-burst TTL
    if is_a_share_trading_session(cur_cst):
        if age_sec < ttl_seconds:
            return True, "intraday_ttl_hit"
        return False, "intraday_live_refresh"

    today_str = cur_cst.date().isoformat()
    hm = (cur_cst.hour, cur_cst.minute)

    # 2. Midday lunch break (Trading day 11:36 - 12:54 CST): cached if morning close (>=11:30) already synced
    if is_cn_trading_day(cur_cst.date()) and (11, 35) < hm < (12, 55):
        morning_close_dt = cur_cst.replace(hour=11, minute=30, second=0, microsecond=0)
        if (max_trade_date >= today_str and synced_cst >= morning_close_dt) or age_sec < 300.0:
            return True, "lunch_break_cached"
        return False, "lunch_needs_morning_close"

    # 3. Trading day post-close (>15:05 CST): cached if today's 15:00 closing bar was already synced after 15:01
    if is_cn_trading_day(cur_cst.date()) and hm > (15, 5):
        close_dt = cur_cst.replace(hour=15, minute=1, second=0, microsecond=0)
        if max_trade_date >= today_str and synced_cst >= close_dt:
            return True, "post_close_cached"
        if max_trade_date < today_str and age_sec < 1800.0:
            return True, "holiday_cached"
        return False, "post_close_needs_final_sync"

    # 4. Weekend (Sat/Sun) or Weekday Pre-Open (<09:15 CST)
    target_day = latest_completed_trading_day(cur_cst)
    target_str = target_day.isoformat()
    target_close_dt = datetime(target_day.year, target_day.month, target_day.day, 15, 1, tzinfo=_CST)
    if max_trade_date >= target_str and synced_cst >= target_close_dt:
        return True, "off_hours_up_to_date"
    if age_sec < 1800.0:
        return True, "off_hours_recent_sync"
    return False, "off_hours_stale_db"
