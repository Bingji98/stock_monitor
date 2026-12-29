"""Exchange contract roll calendars & incremental window sizing (`live_calendar_policy.py`)."""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd

from stock_monitor.data.calendar import (
    CST_TZ as _CST,
    evaluate_live_cache_policy,
    is_a_share_trading_session,
    is_cn_trading_day,
    latest_completed_trading_day,
    next_cn_trading_day,
    prev_cn_trading_day,
)

__all__ = [
    "_CST",
    "_INDEX_ANN_DIV_YIELD",
    "_active_cffex_contracts",
    "_active_commodity_contracts",
    "_active_option_yymm",
    "build_qq_kline_url",
    "fetch_qq_kline_chunked",
    "_cffex_expiry_date",
    "_fourth_wednesday",
    "_listed_cffex_yymms",
    "_seasonal_expected_div_pts",
    "_sse_option_expiry_date",
    "_third_friday",
    "_ticker_to_qq_code",
    "compute_incremental_lmt",
    "evaluate_live_cache_policy",
    "is_a_share_trading_session",
    "latest_completed_trading_day",
    "prev_cn_trading_day",
]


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


def _active_commodity_contracts(ref: date | None = None, symbol: str = "RB") -> tuple[str, str]:
    """Return (front_main_yymm, next_main_yymm) respecting product-specific main contract cycles."""
    today = ref or date.today()
    main_months = (6, 12) if symbol.upper() == "AU" else (1, 5, 9)
    candidates: list[date] = []
    for yr in (today.year, today.year + 1):
        for mo in main_months:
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


_INDEX_ANN_DIV_YIELD: dict[str, float] = {
    "IH": 0.030,
    "IF": 0.026,
    "IC": 0.017,
    "IM": 0.011,
}


def _seasonal_expected_div_pts(ref_dt: date, spot: float, dte: int, sym: str) -> float:
    """Estimate causal expected cash dividend points over `(ref_dt, ref_dt + dte]`."""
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
    lookback_bars: int = 1350,
    today: date | None = None,
) -> int:
    """Compute exact K-line bar count needed to resume from SQLite MAX(trade_date)."""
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


def build_qq_kline_url(
    qq_code: str,
    *,
    market: str = "cn",
    fqt: str = "",
    bars_n: int = 850,
    start_s: str = "",
    end_s: str = "",
) -> str:
    """Build Tencent K-line URL supporting optional `(start_s, end_s)` backward chunk pagination."""
    span = f"{start_s},{end_s},{bars_n}"
    if market == "hk":
        return (
            f"https://web.ifzq.gtimg.cn/appstock/app/hkfqkline/get?param={qq_code},day,{span},{fqt}"
            if fqt
            else f"https://web.ifzq.gtimg.cn/appstock/app/kline/kline?param={qq_code},day,{span}"
        )
    if market == "us":
        return f"https://web.ifzq.gtimg.cn/appstock/app/usfqkline/get?param={qq_code},day,{span},{fqt or 'qfq'}"
    return f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?param={qq_code},day,{span},{fqt}"


def fetch_qq_kline_chunked(
    fetch_json: Any,
    parse_payload: Any,
    qq_code: str,
    *,
    market: str = "cn",
    fqt: str = "",
    bars_n: int = 1350,
    recompute_factors: Any = None,
) -> pd.DataFrame:
    """Fetch up to `bars_n` daily bars from Tencent K-line using backward chunking and continuous corporate factors."""
    keep_corp = recompute_factors is not None
    parse_fn = (
        (lambda payload, code, fqt=fqt: parse_payload(payload, code, fqt=fqt, keep_corp_cols=True))
        if keep_corp
        else parse_payload
    )
    frames: list[pd.DataFrame] = []
    seen_dates: set[str] = set()
    first_url = build_qq_kline_url(qq_code, market=market, fqt=fqt, bars_n=min(int(bars_n), 850))
    df_first = parse_fn(fetch_json(first_url), qq_code, fqt=fqt)
    if not df_first.empty:
        frames.append(df_first)
        seen_dates.update(df_first["trade_date"].astype(str).str[:10].tolist())
        cur_first = str(df_first["trade_date"].iloc[0])[:10]
        for _ in range(3):
            if int(bars_n) <= 640 or len(seen_dates) >= int(bars_n):
                break
            first_d = date.fromisoformat(cur_first)
            rem = int(bars_n) - len(seen_dates)
            chunk_n = min(max(rem + 20, 64), 640)
            end_prev = (first_d - timedelta(days=1)).isoformat()
            start_prev = (first_d - timedelta(days=int(chunk_n * 1.65) + 45)).isoformat()
            c_url = build_qq_kline_url(
                qq_code, market=market, fqt=fqt, bars_n=chunk_n, start_s=start_prev, end_s=end_prev
            )
            df_old = parse_fn(fetch_json(c_url), qq_code, fqt=fqt)
            if df_old.empty:
                break
            new_first = str(df_old["trade_date"].iloc[0])[:10]
            if new_first >= cur_first:
                break
            frames.append(df_old)
            seen_dates.update(df_old["trade_date"].astype(str).str[:10].tolist())
            cur_first = new_first
    if not frames:
        return pd.DataFrame()
    # Concatenate oldest-first so the newest chunk always wins on overlap
    merged = (
        pd.concat(list(reversed(frames)), ignore_index=True)
        .drop_duplicates(subset=["trade_date"], keep="last")
        .sort_values("trade_date")
        .reset_index(drop=True)
    )
    if keep_corp and {"_div_ps", "_split_step"} <= set(merged.columns):
        merged = recompute_factors(merged).drop(columns=["_div_ps", "_split_step"])
    return merged.iloc[-int(bars_n) :].reset_index(drop=True)
