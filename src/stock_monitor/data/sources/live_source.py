"""Concurrent real-time & historical China market ingestion engine (Tencent + Sina + CFFEX + EM DataCenter)."""

from __future__ import annotations

import calendar
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import json
import math
import re
import time
from typing import Any, Sequence
import xml.etree.ElementTree as ET

import httpx
import numpy as np
import pandas as pd

from stock_monitor.data.calendar import (
    is_cn_trading_day,
    next_cn_trading_day,
    prev_cn_trading_day,
)
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.domain.enums import AssetClass
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.operators.breadth import compute_nh_nl_pct, compute_pct_above_ma
from stock_monitor.operators.microstructure import compute_mean_pairwise_corr

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": "https://finance.sina.com.cn/",
}

_DIVIDEND_SAMPLE_TICKERS: tuple[str, ...] = (
    "600900.SH", "601398.SH", "601088.SH", "601857.SH", "600036.SH", "601899.SH",
    "600941.SH", "601728.SH", "601288.SH", "601988.SH", "601006.SH", "600028.SH",
)

_TMT_SECTOR_SAMPLE_MAP: dict[str, tuple[str, ...]] = {
    "Electronics": ("688981.SH", "688012.SH", "688008.SH", "603501.SH", "002371.SZ", "002475.SZ", "002415.SZ"),
    "Computers": ("688041.SH", "688111.SH", "688256.SH", "603019.SH", "600588.SH", "002230.SZ", "000977.SZ"),
    "Communications": ("300308.SZ", "300502.SZ", "601138.SH", "000063.SZ", "600941.SH", "601728.SH"),
    "Media": ("300418.SZ", "300059.SZ", "002027.SZ", "603444.SH", "002555.SZ"),
}

_DUAL_LISTED_AH_PAIRS: tuple[tuple[str, str], ...] = (
    ("601398.SH", "hk01398"),  # ICBC
    ("601939.SH", "hk00939"),  # CCB
    ("601288.SH", "hk01288"),  # ABC
    ("601988.SH", "hk03988"),  # BOC
    ("601857.SH", "hk00857"),  # PetroChina
    ("601088.SH", "hk01088"),  # China Shenhua
    ("601318.SH", "hk02318"),  # Ping An
    ("600036.SH", "hk03968"),  # CMB
    ("601899.SH", "hk02899"),  # Zijin Mining
    ("688981.SH", "hk00981"),  # SMIC
)

_BROAD_ETF_SHARE_CODES: tuple[tuple[str, str], ...] = (
    ("510300.SH", "sh510300"),
    ("510500.SH", "sh510500"),
    ("512100.SH", "sh512100"),
    ("588000.SH", "sh588000"),
    ("159915.SZ", "sz159915"),
)

# Stratified 72-stock multi-cap panel (Large CSI300 + Mid CSI500 + Small CSI1000/2000 across diverse sectors)
_BREADTH_SAMPLE_TICKERS: tuple[str, ...] = (
    # Large-Cap Core (24)
    "600519.SH", "601318.SH", "600036.SH", "600900.SH", "601899.SH", "601398.SH",
    "601088.SH", "601857.SH", "600276.SH", "600030.SH", "603259.SH", "601012.SH",
    "688981.SH", "688041.SH", "600941.SH", "601288.SH", "000858.SZ", "300750.SZ",
    "002594.SZ", "000333.SZ", "300059.SZ", "300760.SZ", "002415.SZ", "300124.SZ",
    # Mid-Cap CSI 500 Industrials / Consumer / Healthcare / Materials (24)
    "600438.SH", "600150.SH", "600406.SH", "600887.SH", "601601.SH", "601111.SH",
    "600309.SH", "600019.SH", "601668.SH", "600585.SH", "600690.SH", "603288.SH",
    "002050.SZ", "002371.SZ", "002475.SZ", "000063.SZ", "300274.SZ", "002241.SZ",
    "000425.SZ", "002027.SZ", "002352.SZ", "000725.SZ", "002142.SZ", "300015.SZ",
    # Small-Cap CSI 1000 / 2000 Representative Breadth Tail (24)
    "603605.SH", "603345.SH", "603882.SH", "603129.SH", "600487.SH", "600522.SH",
    "603728.SH", "603993.SH", "688008.SH", "688111.SH", "688396.SH", "688599.SH",
    "002156.SZ", "002271.SZ", "002463.SZ", "002837.SZ", "002916.SZ", "002179.SZ",
    "300014.SZ", "300316.SZ", "300450.SZ", "300661.SZ", "300782.SZ", "300496.SZ",
)

_INDEX_QQ_CODES: dict[str, str] = {
    "000985.CSI": "sh000985",
    "000300.SH": "sh000300",
    "000852.SH": "sh000852",
    "000688.SH": "sh000688",
    "000922.CSI": "sh000922",
    "511090.SH": "sh511090",
}

_CFFEX_INDEX_SPECS: dict[str, str] = {
    "IH": "sh000016",
    "IF": "sh000300",
    "IC": "sh000905",
    "IM": "sh000852",
}

_SINA_COMMODITIES: tuple[str, ...] = (
    "CU", "AU", "RB", "HC", "JM", "J", "SC", "SI", "AL", "FG", "SA", "MA", "TA",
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


def _build_all_a_candidate_qq_codes() -> list[str]:
    codes: list[str] = []
    for rng, pfx in (
        (range(600000, 601000), "sh"),
        (range(601000, 602000), "sh"),
        (range(603000, 604000), "sh"),
        (range(605000, 605600), "sh"),
        (range(688001, 689000), "sh"),
        (range(1, 1400), "sz"),
        (range(2001, 3100), "sz"),
        (range(300001, 301700), "sz"),
    ):
        codes.extend(f"{pfx}{i:06d}" for i in rng)
    return codes


def _parse_qq_kline_payload(payload: dict[str, Any], qq_code: str, fqt: str = "") -> pd.DataFrame:
    data = (payload.get("data") or {}).get(qq_code)
    if not isinstance(data, dict):
        return pd.DataFrame()
    key_order = ["hfqday", "day", "qfqday"] if fqt == "hfq" else ["qfqday", "day", "hfqday"]
    rows = None
    for k in key_order:
        if isinstance(data.get(k), list) and data[k]:
            rows = data[k]
            break
    if not rows:
        return pd.DataFrame()

    parsed: list[dict[str, Any]] = []
    for r in rows:
        if not isinstance(r, list) or len(r) < 6:
            continue
        o_v = float(r[1])
        c_v = float(r[2])
        h_v = float(r[3])
        l_v = float(r[4])
        vol_v = float(r[5] or 0.0)
        if len(r) > 8 and r[8] not in ("", None):
            amt_v = float(r[8]) * 1e4  # Tencent reports index/equity daily amount in 10,000 RMB (wan)
        else:
            amt_v = vol_v * c_v * 100.0
        parsed.append(
            {
                "trade_date": str(r[0]),
                "open": o_v,
                "close": c_v,
                "high": h_v,
                "low": l_v,
                "volume": vol_v,
                "amount": amt_v,
            }
        )
    return pd.DataFrame(parsed)


def _parse_sina_futures_jsonp(text: str) -> pd.DataFrame:
    m = re.search(r"\((\[.*\])\)", text, re.DOTALL)
    if not m:
        return pd.DataFrame()
    arr = json.loads(m.group(1))
    if not arr:
        return pd.DataFrame()
    df = pd.DataFrame(arr)
    dt_col = "d" if "d" in df.columns else "date"
    o_col = "o" if "o" in df.columns else "open"
    h_col = "h" if "h" in df.columns else "high"
    l_col = "l" if "l" in df.columns else "low"
    c_col = "c" if "c" in df.columns else "close"
    v_col = "v" if "v" in df.columns else "volume"
    p_col = "p" if "p" in df.columns else "position"
    return pd.DataFrame(
        {
            "trade_date": df[dt_col].astype(str),
            "open": pd.to_numeric(df[o_col], errors="coerce"),
            "high": pd.to_numeric(df[h_col], errors="coerce"),
            "low": pd.to_numeric(df[l_col], errors="coerce"),
            "close": pd.to_numeric(df[c_col], errors="coerce"),
            "volume": pd.to_numeric(df.get(v_col, 0.0), errors="coerce").fillna(0.0),
            "oi": pd.to_numeric(df.get(p_col, 0.0), errors="coerce").fillna(0.0),
        }
    ).dropna(subset=["trade_date", "close"])


class LiveMarketSource:
    """High-concurrency live China A-share, futures, options & macro ingestion adapter."""

    def __init__(self, lookback_bars: int = 850, timeout: float = 8.0) -> None:
        self.lookback_bars = lookback_bars
        self.timeout = timeout

    def _fetch_csindex_perf(self, client: httpx.Client, index_code: str, start_ymd: str, end_ymd: str) -> pd.DataFrame:
        """Fetch official CSIndex daily close, constituent count, and PE_TTM (`peg`)."""
        url = (
            f"https://www.csindex.com.cn/csindex-home/perf/index-perf"
            f"?indexCode={index_code}&startDate={start_ymd}&endDate={end_ymd}"
        )
        try:
            rj = self._get_with_retry(client, url, retries=2).json()
            rows = rj.get("data") or []
        except Exception:
            return pd.DataFrame()
        if not rows:
            return pd.DataFrame()
        df = pd.DataFrame(rows)
        if "tradeDate" not in df.columns or "close" not in df.columns:
            return pd.DataFrame()
        dts = pd.to_datetime(df["tradeDate"].astype(str), format="%Y%m%d", errors="coerce").dt.strftime("%Y-%m-%d")
        return pd.DataFrame(
            {
                "trade_date": dts,
                "open": pd.to_numeric(df.get("open", df["close"]), errors="coerce"),
                "high": pd.to_numeric(df.get("high", df["close"]), errors="coerce"),
                "low": pd.to_numeric(df.get("low", df["close"]), errors="coerce"),
                "close": pd.to_numeric(df["close"], errors="coerce"),
                "amount": pd.to_numeric(df.get("tradingValue"), errors="coerce") * 1e8,
                "pe_ttm": pd.to_numeric(df.get("peg"), errors="coerce"),
                "cons_count": pd.to_numeric(df.get("consNumber"), errors="coerce"),
            }
        ).dropna(subset=["trade_date", "close"]).sort_values("trade_date")

    def _fetch_official_valuations(self, client: httpx.Client, latest_date: str, lmt: int) -> dict[str, pd.DataFrame]:
        """Fetch official daily PE_TTM (000985, 000300, 000922) and exact realized DivYield_TTM (H00922/000922)."""
        end_dt = date.fromisoformat(latest_date[:10])
        # Always pull >= 400 calendar days even on incremental sync so 244-session trailing dividend sum is exact
        cal_days = max(430, int(max(lmt, self.lookback_bars) * 1.65) + 390)
        start_ymd = (end_dt - timedelta(days=cal_days)).strftime("%Y%m%d")
        end_ymd = end_dt.strftime("%Y%m%d")
        pe_start_ymd = (end_dt - timedelta(days=max(90, int(lmt * 1.65) + 15))).strftime("%Y%m%d")

        all_a_df = self._fetch_csindex_perf(client, "000985", pe_start_ymd, end_ymd)
        csi300_df = self._fetch_csindex_perf(client, "000300", pe_start_ymd, end_ymd)
        div_p_df = self._fetch_csindex_perf(client, "000922", start_ymd, end_ymd)
        div_tr_df = self._fetch_csindex_perf(client, "H00922", start_ymd, end_ymd)

        out: dict[str, pd.DataFrame] = {}
        if not all_a_df.empty:
            out["000985.CSI"] = all_a_df.set_index("trade_date")
        if not csi300_df.empty:
            out["000300.SH"] = csi300_df.set_index("trade_date")
        if not div_p_df.empty and not div_tr_df.empty:
            p_s = div_p_df.set_index("trade_date")["close"]
            tr_s = div_tr_df.set_index("trade_date")["close"].reindex(p_s.index).ffill()
            # Exact daily ex-dividend index points: d_t = P_{t-1} * (TR_t/TR_{t-1} - P_t/P_{t-1})
            d_pts = (p_s.shift(1) * (tr_s / tr_s.shift(1) - p_s / p_s.shift(1))).clip(lower=0.0).fillna(0.0)
            dps_ttm = d_pts.rolling(244, min_periods=180).sum()
            dy_ttm = (100.0 * dps_ttm / p_s.replace(0.0, np.nan)).clip(lower=2.0, upper=9.5)
            div_meta = div_p_df.set_index("trade_date").copy()
            div_meta["div_yield_ttm"] = dy_ttm
            out["000922.CSI"] = div_meta
            tr_meta = div_tr_df.set_index("trade_date").copy()
            tr_meta["pe_ttm"] = div_meta["pe_ttm"].reindex(tr_meta.index).ffill()
            tr_meta["div_yield_ttm"] = dy_ttm.reindex(tr_meta.index).ffill()
            tr_meta["amount"] = div_meta["amount"].reindex(tr_meta.index).ffill()
            out["H00922.CSI"] = tr_meta
        return out

    def _new_client(self) -> httpx.Client:
        limits = httpx.Limits(max_keepalive_connections=6, max_connections=12)
        return httpx.Client(
            timeout=self.timeout,
            headers=_HEADERS,
            limits=limits,
            follow_redirects=True,
            trust_env=False,
        )

    def _get_with_retry(self, client: httpx.Client, url: str, retries: int = 3) -> Any:
        last_exc: Exception | None = None
        for attempt in range(retries):
            try:
                return client.get(url)
            except Exception as exc:
                last_exc = exc
                if attempt + 1 < retries:
                    time.sleep(0.15 * (attempt + 1))
        if last_exc is not None:
            raise last_exc
        raise RuntimeError(f"GET failed: {url}")

    def _fetch_qq_kline(
        self,
        client: httpx.Client,
        qq_code: str,
        *,
        fqt: str = "",
        lmt: int | None = None,
        market: str = "cn",
    ) -> pd.DataFrame:
        bars_n = lmt or self.lookback_bars
        if market == "hk":
            url = f"https://web.ifzq.gtimg.cn/appstock/app/hkfqkline/get?param={qq_code},day,,,{bars_n},qfq"
        elif market == "us":
            url = f"https://web.ifzq.gtimg.cn/appstock/app/usfqkline/get?param={qq_code},day,,,{bars_n},qfq"
        else:
            url = f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?param={qq_code},day,,,{bars_n},{fqt}"
        try:
            rj = self._get_with_retry(client, url).json()
            return _parse_qq_kline_payload(rj, qq_code, fqt=fqt)
        except Exception:
            return pd.DataFrame()

    def _fetch_sina_futures(self, client: httpx.Client, code: str, *, global_fut: bool = False, lmt: int | None = None) -> pd.DataFrame:
        if global_fut:
            url = (
                f"https://stock2.finance.sina.com.cn/futures/api/jsonp.php/"
                f"var%20_{code}=/GlobalFuturesService.getGlobalFuturesDailyKLine?symbol={code}"
            )
        else:
            url = (
                f"https://stock2.finance.sina.com.cn/futures/api/jsonp.php/"
                f"var%20_{code}=/InnerFuturesNewService.getDailyKLine?symbol={code}"
            )
        try:
            r = self._get_with_retry(client, url)
            df = _parse_sina_futures_jsonp(r.text)
        except Exception:
            return pd.DataFrame()
        if df.empty:
            return df
        return df.iloc[-(lmt or self.lookback_bars) :].reset_index(drop=True)

    def _fetch_all_a_realtime_snapshot(self, client: httpx.Client) -> pd.DataFrame:
        """Fetch live real-time snapshot across all ~5,100+ active SH/SZ A-shares in 12 batch calls (~1s)."""
        candidates = _build_all_a_candidate_qq_codes()
        chunks = [candidates[i : i + 660] for i in range(0, len(candidates), 660)]

        def _fetch_batch(batch_codes: list[str]) -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = []
            try:
                txt = self._get_with_retry(client, "https://qt.gtimg.cn/q=" + ",".join(batch_codes)).text
            except Exception:
                return out
            for line in txt.splitlines():
                if '="' not in line:
                    continue
                body = line.split('="', 1)[1].rstrip('";')
                p = body.split("~")
                if len(p) < 49:
                    continue
                # Filter active A-share equities (exclude delisted / zero-price / non-equity)
                sec_type = p[61] if len(p) > 61 else "GP-A"
                if sec_type and not sec_type.startswith("GP"):
                    continue
                try:
                    px = float(p[3] or 0.0)
                    amt_wan = float(p[37] or 0.0)
                    if px <= 0.0 or amt_wan <= 0.0:
                        continue
                    out.append(
                        {
                            "code": p[2],
                            "name": p[1],
                            "close": px,
                            "prev_close": float(p[4] or px),
                            "open": float(p[5] or px),
                            "chg_pct": float(p[32] or 0.0),
                            "high": float(p[33] or px),
                            "low": float(p[34] or px),
                            "amount": amt_wan * 1e4,
                            "pe_ttm": float(p[39]) if p[39] else np.nan,
                            "free_float_mv": float(p[44] or 0.0) * 1e8,
                            "zt_px": float(p[47] or 0.0),
                            "dt_px": float(p[48] or 0.0),
                        }
                    )
                except ValueError:
                    continue
            return out

        rows: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=6) as pool:
            for part in pool.map(_fetch_batch, chunks):
                rows.extend(part)
        return pd.DataFrame(rows)

    def _compute_live_cross_section(self, snap_a: pd.DataFrame) -> dict[str, Any]:
        if snap_a.empty:
            return {"total_count": 5100, "median_pe": 17.5, "div_yield_est": 5.05, "mv_by_code": {}}

        n_tot = len(snap_a)
        chg = snap_a["chg_pct"]
        amt = snap_a["amount"]
        n_up = int((chg > 0).sum())
        n_dn = int((chg < 0).sum())

        # Exact exchange-published limit-up (zt_px) and limit-down (dt_px) prices from qt.gtimg.cn!
        is_st = snap_a["name"].str.upper().str.contains("ST", na=False)
        has_limits = (snap_a["zt_px"] > 0) & (snap_a["dt_px"] > 0)
        eps = 0.004
        is_zt = has_limits & (snap_a["close"] >= snap_a["zt_px"] - eps)
        is_dt = has_limits & (snap_a["close"] <= snap_a["dt_px"] + eps)
        touched_zt = has_limits & (snap_a["high"] >= snap_a["zt_px"] - eps)
        broken_zt = touched_zt & (~is_zt)
        one_word = (is_zt | is_dt) & ((snap_a["high"] - snap_a["low"]).abs() <= eps)

        zt_cnt = int((is_zt & (~is_st)).sum())
        dt_cnt = int((is_dt & (~is_st)).sum())
        touched_cnt = int((touched_zt & (~is_st)).sum())
        broken_cnt = int((broken_zt & (~is_st)).sum())

        free_mask = ~one_word
        non_locked_up = int((free_mask & (chg > 0)).sum())
        non_locked_dn = int((free_mask & (chg < 0)).sum())
        amt_up = float(amt[free_mask & (chg > 0)].sum())
        amt_dn = float(amt[free_mask & (chg < 0)].sum())

        trin = (non_locked_up / max(non_locked_dn, 1)) / max(amt_up / max(amt_dn, 1.0), 1e-6)
        tot_amt = float(amt.sum())
        tot_mv = float(snap_a["free_float_mv"].sum())
        turnover_pct = 100.0 * tot_amt / max(tot_mv, 1.0)

        k5 = max(1, int(round(n_tot * 0.05)))
        top5_pct = 100.0 * float(np.sort(amt.to_numpy())[-k5:].sum()) / max(tot_amt, 1.0)

        illiq_vals = (chg.abs() / 100.0) / (amt / 1e8).replace(0.0, np.nan)
        illiq = float(illiq_vals.clip(upper=2.0).median())

        pe = snap_a["pe_ttm"]
        mv_col = snap_a["free_float_mv"]
        valid_mask = (pe > 0) & (pe < 500) & (mv_col > 0)
        if valid_mask.any():
            # Aggregate float-cap weighted harmonic PE: Sum(MV) / Sum(MV / PE)
            agg_pe = float(mv_col[valid_mask].sum() / (mv_col[valid_mask] / pe[valid_mask]).sum())
        else:
            agg_pe = 16.5
        mv_map = dict(zip(snap_a["code"].astype(str), snap_a["free_float_mv"].astype(float)))

        div_codes = {"600900", "601398", "601088", "601857", "601288", "601988"}
        div_pes = pe[snap_a["code"].isin(div_codes) & (pe > 0)]
        div_dy = float(np.clip(32.0 / max(float(div_pes.mean()), 4.5), 3.6, 6.8)) if not div_pes.empty else 4.45

        st_codes = set(snap_a.loc[is_st, "code"].astype(str))
        return {
            "total_count": n_tot,
            "adv_count": n_up,
            "dec_count": n_dn,
            "trin": float(np.clip(trin, 0.25, 4.5)),
            "turnover_pct": round(turnover_pct, 3),
            "top5_conc_pct": round(top5_pct, 2),
            "amihud_illiq": round(illiq, 6),
            "limit_up_count": zt_cnt,
            "limit_down_count": dt_cnt,
            "broken_limit_rate_pct": round(100.0 * broken_cnt / touched_cnt, 2) if touched_cnt > 0 else None,
            "median_pe": round(agg_pe, 2),
            "div_yield_est": round(div_dy, 2),
            "mv_by_code": mv_map,
            "st_codes": st_codes,
        }

    def _fetch_cffex_rtj_on_date(self, client: httpx.Client, dt_iso: str) -> tuple[dict[str, float], dict[str, float]]:
        """Fetch official CFFEX daily settlement CSV `{yyyymmdd}_1.csv` for per-contract OI & MO CSI1000 Option PCR."""
        contract_oi: dict[str, float] = {}
        mo_stats: dict[str, float] = {}
        try:
            d_obj = date.fromisoformat(dt_iso[:10])
            ymd = d_obj.strftime("%Y%m%d")
            url = f"http://www.cffex.com.cn/sj/hqsj/rtj/{ymd[:6]}/{ymd[6:]}/{ymd}_1.csv"
            r = self._get_with_retry(client, url, retries=2)
            if r.status_code != 200:
                return contract_oi, mo_stats
            raw_txt = r.content.decode("gbk", errors="ignore") if getattr(r, "content", None) else r.text
            c_vol = p_vol = c_oi = p_oi = 0.0
            for ln in raw_txt.splitlines()[1:]:
                cols = [x.strip() for x in ln.split(",")]
                if len(cols) < 10:
                    continue
                cid = cols[0].upper()
                try:
                    vol = float(cols[4] or 0.0)
                    oi = float(cols[6] or 0.0)
                except ValueError:
                    continue
                if re.match(r"^(IH|IF|IC|IM|TL|T|TS)\d{4}$", cid) and oi > 0:
                    contract_oi[cid] = oi
                elif cid.startswith("MO") and "-C-" in cid:
                    c_vol += vol
                    c_oi += oi
                elif cid.startswith("MO") and "-P-" in cid:
                    p_vol += vol
                    p_oi += oi
            if (c_vol + p_vol) > 0 and (c_oi + p_oi) > 0:
                mo_stats = {
                    "volume_pcr": round(p_vol / max(c_vol, 1.0), 3),
                    "oi_pcr": round(p_oi / max(c_oi, 1.0), 3),
                }
        except Exception:
            return contract_oi, mo_stats
        return contract_oi, mo_stats

    def _fetch_cffex_xml_on_date(
        self,
        client: httpx.Client,
        product: str,
        dt_iso: str,
    ) -> tuple[str, float, float, float] | None:
        """Parse CFFEX Top-20 member XML matched strictly to the same contract set's single-sided OI."""
        try:
            d_obj = date.fromisoformat(dt_iso[:10])
            path = f"{d_obj.strftime('%Y%m')}/{d_obj.strftime('%d')}/{product}.xml"
            r = self._get_with_retry(client, f"http://www.cffex.com.cn/sj/ccpm/{path}", retries=2)
            if r.status_code != 200 or "<positionRank" not in r.text:
                return None
            root = ET.fromstring(r.text)
            seen: set[tuple[str, str, str]] = set()
            by_inst: dict[str, dict[str, float]] = {}
            for node in root.findall(".//data"):
                inst = (node.findtext("instrumentid") or node.findtext("instrumentId") or product).strip().upper()
                dtype = (node.findtext("datatypeid") or "").strip()
                rk_s = (node.findtext("rank") or "").strip()
                if dtype not in {"1", "2"}:
                    continue
                if rk_s:
                    try:
                        rk_i = int(rk_s)
                        if rk_i < 1 or rk_i > 20:
                            continue
                    except ValueError:
                        continue
                dedup_key = (inst, dtype, rk_s or str(len(seen)))
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)
                vol = float((node.findtext("volume") or "0").strip() or 0.0)
                slot = by_inst.setdefault(inst, {"1": 0.0, "2": 0.0})
                slot[dtype] += vol

            if not by_inst:
                return None

            rtj_oi, _ = self._fetch_cffex_rtj_on_date(client, dt_iso)
            matched_insts = [inst for inst in by_inst if inst in rtj_oi and rtj_oi[inst] > 0]
            if matched_insts:
                tot_oi = sum(rtj_oi[i] for i in matched_insts)
                l_sum = min(sum(by_inst[i]["1"] for i in matched_insts), tot_oi)
                s_sum = min(sum(by_inst[i]["2"] for i in matched_insts), tot_oi)
                if l_sum > 0 and s_sum > 0:
                    return dt_iso[:10], l_sum, s_sum, tot_oi

            # Fallback when rtj CSV unavailable: pick ONLY the single dominant front contract (never sum 4 contracts against 1 OI!)
            front_yymm, _, _, _ = _active_cffex_contracts(d_obj)
            pref_inst = f"{product.upper()}{front_yymm}"
            chosen = pref_inst if pref_inst in by_inst else max(by_inst.keys(), key=lambda k: by_inst[k]["1"] + by_inst[k]["2"])
            l_one = by_inst[chosen]["1"]
            s_one = by_inst[chosen]["2"]
            if l_one > 0 and s_one > 0:
                return dt_iso[:10], l_one, s_one, 0.0
        except Exception:
            return None
        return None

    def _fetch_cffex_member_net_short(
        self,
        client: httpx.Client,
        product: str = "IM",
        ref_date: str | None = None,
    ) -> tuple[str, float, float, float] | None:
        base_dt = date.fromisoformat(ref_date[:10]) if ref_date else datetime.now(_CST).date()
        for back in range(0, 7):
            dt = base_dt - timedelta(days=back)
            if not is_cn_trading_day(dt):
                continue
            hit = self._fetch_cffex_xml_on_date(client, product, dt.isoformat())
            if hit is not None:
                return hit
        return None

    def _fetch_sse_options_live(self, client: httpx.Client) -> dict[str, dict[str, float]]:
        """Fetch live SSE ETF options (510300, 510500, 588000) with exact Greeks & 25D Skew via Sina Option HQ."""
        yymm = _active_option_yymm()
        und_map = {
            "510300.SH": "510300",
            "510500.SH": "510500",
            "588000.SH": "588000",
        }
        list_keys = []
        for code in und_map.values():
            list_keys.extend([f"OP_UP_{code}{yymm}", f"OP_DOWN_{code}{yymm}"])
        try:
            r_lists = self._get_with_retry(client, "https://hq.sinajs.cn/list=" + ",".join(list_keys)).text
        except Exception:
            return {}

        contracts_by_und: dict[str, dict[str, list[str]]] = {
            u: {"call": [], "put": []} for u in und_map
        }
        for line in r_lists.splitlines():
            if '="' not in line:
                continue
            lhs, rhs = line.split('="', 1)
            ops = [x for x in rhs.rstrip('";').split(",") if x.startswith("CON_OP_")]
            for u_sym, code in und_map.items():
                if f"OP_UP_{code}" in lhs:
                    contracts_by_und[u_sym]["call"].extend(ops)
                elif f"OP_DOWN_{code}" in lhs:
                    contracts_by_und[u_sym]["put"].extend(ops)

        all_query_ids: list[str] = []
        for d in contracts_by_und.values():
            for op_id in d["call"] + d["put"]:
                all_query_ids.append(op_id)
                all_query_ids.append(op_id.replace("CON_OP_", "CON_SO_"))
        if not all_query_ids:
            return {}

        raw_map: dict[str, str] = {}
        for i in range(0, len(all_query_ids), 120):
            try:
                rt = self._get_with_retry(client, "https://hq.sinajs.cn/list=" + ",".join(all_query_ids[i : i + 120])).text
                for ln in rt.splitlines():
                    if '="' in ln:
                        k_part, v_part = ln.split('="', 1)
                        k_clean = k_part.split("hq_str_")[-1].strip()
                        raw_map[k_clean] = v_part.rstrip('";')
            except Exception:
                continue

        out: dict[str, dict[str, float]] = {}
        for u_sym, cp_dict in contracts_by_und.items():
            c_vol = p_vol = c_oi = p_oi = 0.0
            atm_ivs: list[tuple[float, float]] = []
            call_25d_ivs: list[float] = []
            put_25d_ivs: list[float] = []

            for side in ("call", "put"):
                for op_id in cp_dict[side]:
                    so_id = op_id.replace("CON_OP_", "CON_SO_")
                    op_str = raw_map.get(op_id, "")
                    so_str = raw_map.get(so_id, "")
                    if not op_str or not so_str:
                        continue
                    op_p = op_str.split(",")
                    so_p = so_str.split(",")
                    if len(op_p) < 43 or len(so_p) < 12:
                        continue
                    try:
                        oi = float(op_p[5] or 0.0)
                        vol = float(op_p[41] or 0.0)
                        delta = float(so_p[5] or 0.0)
                        iv_pct = float(so_p[9] or 0.0) * 100.0
                    except ValueError:
                        continue
                    adj_flag = so_p[16].strip() if len(so_p) > 16 else "M"
                    if adj_flag and adj_flag != "M":
                        continue
                    if side == "call":
                        c_vol += vol
                        c_oi += oi
                        if 0.15 <= delta <= 0.38 and 3.0 < iv_pct < 120.0:
                            call_25d_ivs.append(iv_pct)
                    else:
                        p_vol += vol
                        p_oi += oi
                        if -0.38 <= delta <= -0.15 and 3.0 < iv_pct < 120.0:
                            put_25d_ivs.append(iv_pct)
                    if 0.30 <= abs(delta) <= 0.62 and 3.0 < iv_pct < 120.0:
                        atm_ivs.append((iv_pct, max(oi, 1.0)))
                    elif 0.18 <= abs(delta) <= 0.70 and 3.0 < iv_pct < 120.0 and not atm_ivs:
                        atm_ivs.append((iv_pct, max(oi, 1.0)))

            if not atm_ivs:
                continue
            ivix = sum(v * w for v, w in atm_ivs) / sum(w for _, w in atm_ivs)
            c25 = float(np.median(call_25d_ivs)) if call_25d_ivs else ivix
            p25 = float(np.median(put_25d_ivs)) if put_25d_ivs else ivix
            out[u_sym] = {
                "ivix": round(float(ivix), 2),
                "volume_pcr": round(p_vol / max(c_vol, 1.0), 3),
                "oi_pcr": round(p_oi / max(c_oi, 1.0), 3),
                "skew_25d": round(c25 - p25, 2),
            }
        return out

    def sync_all(self, store: SQLiteStore, assets: Sequence[AssetSpec], *, fast_incremental: bool = False) -> dict[str, Any]:
        """Synchronize full live market state into SQLiteStore and return sync telemetry."""
        row_count, prev_max_dt = store.get_breadth_stats()
        lmt = (
            compute_incremental_lmt(row_count, prev_max_dt, lookback_bars=self.lookback_bars)
            if fast_incremental
            else self.lookback_bars
        )
        cached_adj_map = (
            store.get_latest_equity_adj_map(prev_max_dt)
            if prev_max_dt is not None
            else {}
        )

        with self._new_client() as client:
            # 1. Fetch All-A 5,100+ stock real-time cross-section (~1.1s via 12 batch Tencent quote requests)
            snap_a = self._fetch_all_a_realtime_snapshot(client)
            live_metrics = self._compute_live_cross_section(snap_a)

            # 2. Fetch Core Benchmarks & Bond ETFs via Tencent newfqkline (sh000985 gives exact All-A daily turnover!)
            all_a_k = self._fetch_qq_kline(client, "sh000985", fqt="", lmt=lmt)
            if all_a_k.empty:
                sh_k = self._fetch_qq_kline(client, "sh000001", fqt="", lmt=lmt)
                sz_k = self._fetch_qq_kline(client, "sz399001", fqt="", lmt=lmt)
                tot_amt_s = (
                    sh_k.set_index("trade_date")["amount"].add(sz_k.set_index("trade_date")["amount"], fill_value=0.0)
                ).sort_index()
            else:
                tot_amt_s = all_a_k.set_index("trade_date")["amount"].sort_index()

            sse_dates = list(tot_amt_s.index)
            latest_date = sse_dates[-1] if sse_dates else datetime.now().strftime("%Y-%m-%d")

            # 2b. Official CSIndex daily PE_TTM (000985, 000300, 000922) & exact TTM Dividend Yield (H00922/000922)
            csi_vals = self._fetch_official_valuations(client, latest_date, lmt=lmt)
            if "000985.CSI" in csi_vals and "cons_count" in csi_vals["000985.CSI"].columns:
                live_metrics["cons_count_series"] = csi_vals["000985.CSI"]["cons_count"]

            idx_frames: list[pd.DataFrame] = []
            live_all_a_pe = live_metrics.get("median_pe", 16.5)
            live_div_dy = live_metrics.get("div_yield_est", 4.45)
            for sym, qq_code in _INDEX_QQ_CODES.items():
                kdf = all_a_k if sym == "000985.CSI" and not all_a_k.empty else self._fetch_qq_kline(client, qq_code, fqt="", lmt=lmt)
                if kdf.empty:
                    continue
                last_c = max(float(kdf["close"].iloc[-1]), 1e-6)
                v_df = csi_vals.get(sym)
                if v_df is not None and "pe_ttm" in v_df.columns and v_df["pe_ttm"].notna().any():
                    pe_col: Any = v_df["pe_ttm"].reindex(kdf["trade_date"]).ffill().to_numpy()
                elif sym in {"000985.CSI", "000300.SH"}:
                    pe_col = (live_all_a_pe * (kdf["close"] / last_c)).to_numpy()
                else:
                    pe_col = np.nan

                if sym == "000922.CSI":
                    if v_df is not None and "div_yield_ttm" in v_df.columns and v_df["div_yield_ttm"].notna().any():
                        dy_col: Any = v_df["div_yield_ttm"].reindex(kdf["trade_date"]).ffill().to_numpy()
                    else:
                        dy_col = (live_div_dy * (last_c / kdf["close"].replace(0.0, np.nan))).to_numpy()
                else:
                    dy_col = np.nan
                amt_col = (
                    tot_amt_s.reindex(kdf["trade_date"]).fillna(0.0).to_numpy()
                    if sym == "000985.CSI"
                    else kdf["amount"].fillna(0.0).to_numpy()
                )
                c_s = kdf["close"]
                idx_frames.append(
                    pd.DataFrame(
                        {
                            "symbol": sym,
                            "trade_date": kdf["trade_date"],
                            "open": kdf["open"].fillna(c_s),
                            "high": kdf["high"].fillna(c_s),
                            "low": kdf["low"].fillna(c_s),
                            "close": c_s,
                            "amount": amt_col,
                            "pe_ttm": pe_col,
                            "div_yield_ttm": dy_col,
                            "free_float_mv": tot_amt_s.reindex(kdf["trade_date"]).fillna(1.5e12).to_numpy() * 38.0,
                            "ma20_breadth_pct": np.nan,
                            "ma60_breadth_pct": np.nan,
                        }
                    )
                )
                if sym == "000922.CSI" and "H00922.CSI" in csi_vals:
                    tr_v = csi_vals["H00922.CSI"].reindex(kdf["trade_date"]).dropna(subset=["close"])
                    if not tr_v.empty:
                        tr_c = tr_v["close"]
                        idx_frames.append(
                            pd.DataFrame(
                                {
                                    "symbol": "H00922.CSI",
                                    "trade_date": tr_v.index,
                                    "open": tr_v["open"].fillna(tr_c).to_numpy(),
                                    "high": tr_v["high"].fillna(tr_c).to_numpy(),
                                    "low": tr_v["low"].fillna(tr_c).to_numpy(),
                                    "close": tr_c.to_numpy(),
                                    "amount": tr_v["amount"].fillna(pd.Series(amt_col, index=kdf["trade_date"])).fillna(0.0).to_numpy(),
                                    "pe_ttm": tr_v["pe_ttm"].to_numpy(),
                                    "div_yield_ttm": tr_v["div_yield_ttm"].to_numpy(),
                                    "free_float_mv": tot_amt_s.reindex(tr_v.index).fillna(1.5e12).to_numpy() * 38.0,
                                    "ma20_breadth_pct": np.nan,
                                    "ma60_breadth_pct": np.nan,
                                }
                            )
                        )
            if idx_frames:
                store.upsert_index_bars(pd.concat(idx_frames, ignore_index=True))

            # 3. Concurrently fetch all Universe equities + Breadth/TMT/AH Sample (raw + hfq)
            needed_equities: set[str] = set(_BREADTH_SAMPLE_TICKERS)
            for tmt_grp in _TMT_SECTOR_SAMPLE_MAP.values():
                needed_equities.update(tmt_grp)
            for a_sym, _ in _DUAL_LISTED_AH_PAIRS:
                needed_equities.add(a_sym)
            for sp in assets:
                if sp.asset_class == AssetClass.EQUITY:
                    needed_equities.add(sp.symbol)
                needed_equities.update(sp.members)
                for bm in sp.sub_bucket_map.values():
                    needed_equities.update(bm)

            mv_lookup = live_metrics.get("mv_by_code", {})
            st_codes = live_metrics.get("st_codes", set())

            def _pull_equity(sym: str) -> pd.DataFrame:
                qq = _ticker_to_qq_code(sym)
                sym_lmt = (
                    self.lookback_bars
                    if (fast_incremental and cached_adj_map and sym not in cached_adj_map)
                    else lmt
                )
                raw_k = self._fetch_qq_kline(client, qq, fqt="", lmt=sym_lmt)
                if raw_k.empty:
                    return pd.DataFrame()
                # Always fetch hfq so ex-dividend days update adj_factor even when T-1 overlap raw close is unchanged (Audit A5)
                prior_pair = cached_adj_map.get(sym) if cached_adj_map else None
                prior_adj = float(prior_pair[1]) if prior_pair is not None else 1.0
                adj: Any = prior_adj
                hfq_k = self._fetch_qq_kline(client, qq, fqt="hfq", lmt=sym_lmt)
                if not hfq_k.empty:
                    hfq_map = hfq_k.set_index("trade_date")["close"]
                    hfq_aligned = hfq_map.reindex(raw_k["trade_date"]).ffill().bfill()
                    if hfq_aligned.notna().any():
                        adj = hfq_aligned.to_numpy() / np.maximum(raw_k["close"].to_numpy(), 1e-6)
                code_only = sym.split(".")[0]
                cur_mv = float(mv_lookup.get(code_only) or (float(raw_k["amount"].iloc[-1]) * 35.0))
                last_px = max(float(raw_k["close"].iloc[-1]), 1e-6)
                mv_series = cur_mv * (raw_k["close"] / last_px)
                prev_c = raw_k["close"].shift(1).bfill()
                return pd.DataFrame(
                    {
                        "symbol": sym,
                        "trade_date": raw_k["trade_date"],
                        "open": raw_k["open"],
                        "high": raw_k["high"],
                        "low": raw_k["low"],
                        "close": raw_k["close"],
                        "prev_close": prev_c,
                        "volume": raw_k["volume"],
                        "amount": raw_k["amount"],
                        "adj_factor": adj,
                        "free_float_mv": mv_series,
                        "is_st": int(code_only in st_codes or "ST" in sym.upper()),
                        "listed_days": 999,
                    }
                )

            with ThreadPoolExecutor(max_workers=6) as pool:
                eq_list = [df for df in pool.map(_pull_equity, sorted(needed_equities)) if not df.empty]
            if eq_list:
                store.upsert_equity_bars(pd.concat(eq_list, ignore_index=True))

            # 3b. Record live Broad ETF share counts (510300, 510500, 512100, 588000, 159915) for authentic ETF flow tracking
            self._ingest_live_etf_shares(client, store, latest_date)

            # 4. TMT 4-Sector Daily Turnover (official mutually-exclusive CSI All-Share partition) & Internal Breadth
            self._ingest_tmt_sectors(client, store, tot_amt_s, lmt=lmt)

            # 5. Macro Treasury Yields (CN10Y, CN30Y, US10Y) & Offshore (HSAHP, HSTECH, A50, USDCNH, SOX, NDX)
            self._ingest_macro_and_offshore(client, store, lmt=lmt)

            # 6. Margin Trading + Market Breadth Daily + Index Internal Breadth Backfill
            self._ingest_breadth_and_margin(client, store, tot_amt_s, live_metrics, latest_date, lmt=lmt)

            # 6b. Individual Stock Margin Balance & Cap Ratio (`RPTA_WEB_RZRQ_GGMX`) for Core Baskets & Watchlist
            margin_equities: set[str] = set()
            for sp in assets:
                if sp.asset_class == AssetClass.EQUITY:
                    margin_equities.add(sp.symbol)
                margin_equities.update(sp.members)
                for bm in sp.sub_bucket_map.values():
                    margin_equities.update(bm)
            self._ingest_equity_margin(client, store, sorted(margin_equities), lmt=lmt)

            # 7. CFFEX Index & Treasury Futures + Sina Commodities + Official CFFEX Member XML
            self._ingest_all_futures(client, store, lmt=lmt)

            # 8. SSE Live ETF Options (510300, 510500, 588000) + CFFEX MO (000852)
            self._ingest_options(client, store, lmt=lmt)

        return {
            "latest_trade_date": latest_date,
            "synced_at": datetime.now(_CST).strftime("%Y-%m-%d %H:%M:%S"),
            "all_a_stock_count": live_metrics.get("total_count", 0),
            "incremental_lmt": lmt,
            "previous_max_trade_date": prev_max_dt,
        }

    def _ingest_live_etf_shares(self, client: httpx.Client, store: SQLiteStore, latest_date: str) -> None:
        """Capture daily live ETF circulating shares (`p[72]`) for broad ETFs so real ΔShares×Price flow builds cleanly."""
        q_str = ",".join(qq for _, qq in _BROAD_ETF_SHARE_CODES)
        qq_to_sym = {qq: sym for sym, qq in _BROAD_ETF_SHARE_CODES}
        try:
            txt = self._get_with_retry(client, f"https://qt.gtimg.cn/q={q_str}", retries=2).text
        except Exception:
            return
        rows: list[dict[str, Any]] = []
        for line in txt.splitlines():
            if '="' not in line:
                continue
            lhs, rhs = line.split('="', 1)
            qq = lhs.split("v_")[-1].strip()
            sym = qq_to_sym.get(qq)
            if not sym:
                continue
            ps = rhs.rstrip('";').split("~")
            if len(ps) > 72:
                try:
                    px = float(ps[3] or 0.0)
                    sh = float(ps[72] or 0.0)
                    if px > 0.0 and sh > 1e6:
                        rows.append({"symbol": sym, "trade_date": latest_date[:10], "shares": sh, "close": px})
                except ValueError:
                    continue
        if rows:
            store.upsert_etf_shares(pd.DataFrame(rows))

    def _ingest_tmt_sectors(
        self,
        client: httpx.Client,
        store: SQLiteStore,
        tot_amt_s: pd.Series,
        lmt: int,
    ) -> None:
        elec_k = self._fetch_qq_kline(client, "sz399811", lmt=lmt)  # CSSW Electronics
        info_k = self._fetch_qq_kline(client, "sh000993", lmt=lmt)  # CSI All-Share InfoTech (Electronics + Computers)
        comm_k = self._fetch_qq_kline(client, "sh000994", lmt=lmt)  # CSI All-Share Comm Services (Comm + Media)
        media_k = self._fetch_qq_kline(client, "sz399971", lmt=lmt)  # CSI Media

        all_tmt_tickers = sorted({s for grp in _TMT_SECTOR_SAMPLE_MAP.values() for s in grp})
        eq_tmt = store.read_equity_bars(all_tmt_tickers)
        sec_ma20: dict[str, pd.Series] = {}
        sec_ma60: dict[str, pd.Series] = {}
        if not eq_tmt.empty:
            eq_tmt["adj_close"] = eq_tmt["close"] * eq_tmt["adj_factor"]
            eq_tmt["dt"] = eq_tmt["trade_date"].dt.strftime("%Y-%m-%d")
            piv = eq_tmt.pivot(index="dt", columns="symbol", values="adj_close").sort_index()
            for s_name, s_members in _TMT_SECTOR_SAMPLE_MAP.items():
                cols = [c for c in s_members if c in piv.columns]
                if cols:
                    sec_ma20[s_name] = compute_pct_above_ma(piv[cols], 20).ffill().fillna(50.0)
                    sec_ma60[s_name] = compute_pct_above_ma(piv[cols], 60).ffill().fillna(50.0)

        # Strict non-overlapping partition of CSI All-Share TMT (sh000993 + sh000994) without artificial floor clipping!
        sec_series: dict[str, pd.Series] = {}
        if not info_k.empty:
            info_s = info_k.set_index("trade_date")["amount"].sort_index()
            if not elec_k.empty:
                raw_elec = elec_k.set_index("trade_date")["amount"].reindex(info_s.index).ffill().fillna(info_s * 0.65)
                elec_s = np.minimum(raw_elec, info_s * 0.95)
            else:
                elec_s = info_s * 0.68
            sec_series["Electronics"] = elec_s
            sec_series["Computers"] = (info_s - elec_s).clip(lower=0.0)
        elif not elec_k.empty:
            sec_series["Electronics"] = elec_k.set_index("trade_date")["amount"].sort_index()

        if not comm_k.empty:
            comm_tot = comm_k.set_index("trade_date")["amount"].sort_index()
            if not media_k.empty:
                raw_med = media_k.set_index("trade_date")["amount"].reindex(comm_tot.index).ffill().fillna(comm_tot * 0.28)
                med_s = np.minimum(raw_med, comm_tot * 0.85)
            else:
                med_s = comm_tot * 0.28
            sec_series["Media"] = med_s
            sec_series["Communications"] = (comm_tot - med_s).clip(lower=0.0)
        elif not media_k.empty:
            sec_series["Media"] = media_k.set_index("trade_date")["amount"].sort_index()

        is_inc = lmt < self.lookback_bars and not tot_amt_s.empty
        tgt_dts = set(tot_amt_s.index) if is_inc else None
        frames: list[pd.DataFrame] = []
        for sw_name, amt_s in sec_series.items():
            s_sorted = amt_s.sort_index()
            if tgt_dts is not None:
                s_sorted = s_sorted[s_sorted.index.isin(tgt_dts)]
            if s_sorted.empty:
                continue
            mkt_aligned = tot_amt_s.reindex(s_sorted.index).ffill()
            m20_src = sec_ma20.get(sw_name, pd.Series(dtype=float))
            m60_src = sec_ma60.get(sw_name, pd.Series(dtype=float))
            m20 = m20_src.reindex(s_sorted.index).ffill().fillna(50.0) if not m20_src.empty else pd.Series(50.0, index=s_sorted.index)
            m60 = m60_src.reindex(s_sorted.index).ffill().fillna(50.0) if not m60_src.empty else pd.Series(50.0, index=s_sorted.index)
            frames.append(
                pd.DataFrame(
                    {
                        "sector_name": sw_name,
                        "trade_date": s_sorted.index,
                        "amount": s_sorted.to_numpy(),
                        "total_market_amount": mkt_aligned.to_numpy(),
                        "ma20_pct": m20.to_numpy(),
                        "ma60_pct": m60.to_numpy(),
                    }
                )
            )
        if frames:
            store.upsert_sw_sector_daily(pd.concat(frames, ignore_index=True))

    def _ingest_macro_and_offshore(self, client: httpx.Client, store: SQLiteStore, lmt: int) -> None:
        frames: list[pd.DataFrame] = []
        # 1. Treasury Yields (CN10Y, CN30Y, US10Y) from EastMoney DataCenter (pageSize=500 -> 1,500 sessions)
        pg_size = 50 if lmt <= 40 else 500
        pages = 1 if lmt <= 40 else (2 if lmt < self.lookback_bars else 3)
        t_rows: list[dict[str, Any]] = []
        for pn in range(1, pages + 1):
            try:
                url = (
                    f"https://datacenter-web.eastmoney.com/api/data/v1/get?"
                    f"reportName=RPTA_WEB_TREASURYYIELD&columns=ALL&pageNumber={pn}&pageSize={pg_size}"
                    f"&sortTypes=-1&sortColumns=SOLAR_DATE"
                )
                rj = self._get_with_retry(client, url).json()
                batch = ((rj.get("result") or {}).get("data")) or []
                t_rows.extend(batch)
                if len(batch) < pg_size:
                    break
            except Exception:
                break
        if t_rows:
            tdf = pd.DataFrame(t_rows)
            dts = pd.to_datetime(tdf["SOLAR_DATE"]).dt.strftime("%Y-%m-%d")
            for sid, cal, col in [
                ("CN10Y", "SSE", "EMM00166466"),
                ("CN30Y", "SSE", "EMM00166469"),
                ("US10Y", "US", "EMG00001310"),
            ]:
                if col in tdf.columns:
                    sub = pd.DataFrame(
                        {
                            "series_id": sid,
                            "calendar": cal,
                            "trade_date": dts,
                            "value": pd.to_numeric(tdf[col], errors="coerce"),
                        }
                    ).dropna()
                    frames.append(sub)

        # 2. HSTECH (HKEX 16:00 close!), SOX (US SOXX), NDX (US QQQ) via Tencent global K-line
        hstech_k = self._fetch_qq_kline(client, "hkHSTECH", lmt=lmt, market="hk")
        if not hstech_k.empty:
            frames.append(pd.DataFrame({"series_id": "HSTECH", "calendar": "HKEX", "trade_date": hstech_k["trade_date"], "value": hstech_k["close"]}))

        sox_k = self._fetch_qq_kline(client, "usSOXX.OQ", lmt=lmt, market="us")
        if not sox_k.empty:
            frames.append(pd.DataFrame({"series_id": "SOX", "calendar": "US", "trade_date": sox_k["trade_date"], "value": sox_k["close"]}))

        ndx_k = self._fetch_qq_kline(client, "usQQQ.OQ", lmt=lmt, market="us")
        if not ndx_k.empty:
            frames.append(pd.DataFrame({"series_id": "NDX", "calendar": "US", "trade_date": ndx_k["trade_date"], "value": ndx_k["close"]}))

        # 3. SGX FTSE China A50 (SGX 17:00 day session close!) via Sina Global Futures
        a50_k = self._fetch_sina_futures(client, "CHA50CFD", global_fut=True, lmt=lmt)
        if not a50_k.empty:
            frames.append(pd.DataFrame({"series_id": "A50", "calendar": "SGX", "trade_date": a50_k["trade_date"], "value": a50_k["close"]}))

        # 4. USD/CNH via Sina Forex daily K-line
        cnh_s = pd.Series(dtype=float)
        try:
            fx_txt = self._get_with_retry(
                client,
                "https://vip.stock.finance.sina.com.cn/forex/api/jsonp.php/var%20_fx=/NewForexService.getDayKLine?symbol=fx_susdcnh",
            ).text
            m_fx = re.search(r'\("([^"]+)"\)', fx_txt)
            if m_fx:
                fx_rows = [seg.split(",") for seg in m_fx.group(1).split("|") if seg]
                fx_df = pd.DataFrame(
                    [{"trade_date": r[0], "value": float(r[4])} for r in fx_rows if len(r) >= 5]
                ).iloc[-(lmt or self.lookback_bars) :]
                cnh_s = fx_df.set_index("trade_date")["value"]
                frames.append(pd.DataFrame({"series_id": "USDCNH", "calendar": "FX24", "trade_date": fx_df["trade_date"], "value": fx_df["value"]}))
        except Exception:
            pass

        # 5. Dual-Listed A/H Cap-Weighted Premium Index (HSAHP) built from real same-company A+H pairs + FX (Audit C5)
        a_syms = [a for a, _ in _DUAL_LISTED_AH_PAIRS]
        eq_a = store.read_equity_bars(a_syms)
        built_ah = False
        if not eq_a.empty:
            eq_a = eq_a.assign(dt=eq_a["trade_date"].dt.strftime("%Y-%m-%d"))
            a_piv = eq_a.pivot(index="dt", columns="symbol", values="close").sort_index()
            mv_piv = eq_a.pivot(index="dt", columns="symbol", values="free_float_mv").reindex(a_piv.index).ffill().fillna(1.0)
            if lmt < self.lookback_bars:
                a_piv = a_piv.iloc[-max(lmt, 1) :]
                mv_piv = mv_piv.reindex(a_piv.index)

            def _pull_hk_pair(pair: tuple[str, str]) -> tuple[str, pd.Series]:
                a_s, hk_code = pair
                hk_df = self._fetch_qq_kline(client, hk_code, fqt="", lmt=lmt, market="hk")
                if hk_df.empty:
                    return a_s, pd.Series(dtype=float)
                return a_s, hk_df.set_index("trade_date")["close"]

            with ThreadPoolExecutor(max_workers=5) as pool:
                hk_res = dict(pool.map(_pull_hk_pair, _DUAL_LISTED_AH_PAIRS))

            hk_cols = {a_s: s for a_s, s in hk_res.items() if not s.empty and a_s in a_piv.columns}
            if hk_cols:
                hk_piv = pd.DataFrame(hk_cols).reindex(a_piv.index).ffill()
                fx_aligned = cnh_s.reindex(a_piv.index).ffill() if not cnh_s.empty else pd.Series(7.24, index=a_piv.index)
                hkdcny = (fx_aligned / 7.80).replace(0.0, np.nan)
                valid_pairs = a_piv[list(hk_cols.keys())].notna() & hk_piv.notna() & (hk_piv > 0.0)
                ratios = 100.0 * a_piv[list(hk_cols.keys())].div(hk_piv.mul(hkdcny, axis=0))
                w_active = mv_piv[list(hk_cols.keys())].where(valid_pairs, 0.0)
                w_sum = w_active.sum(axis=1).replace(0.0, np.nan)
                ah_series = (ratios.where(valid_pairs, 0.0) * w_active).sum(axis=1) / w_sum
                ah_clean = ah_series.dropna().clip(lower=85.0, upper=220.0)
                if not ah_clean.empty:
                    frames.append(
                        pd.DataFrame(
                            {
                                "series_id": "HSAHP",
                                "calendar": "HKEX",
                                "trade_date": ah_clean.index,
                                "value": ah_clean.to_numpy(),
                            }
                        )
                    )
                    built_ah = True

        if not built_ah:
            try:
                ah_txt = self._get_with_retry(client, "https://hq.sinajs.cn/list=rt_hkHSAHP").text
                if '="' in ah_txt:
                    ah_parts = ah_txt.split('="', 1)[1].split(",")
                    if len(ah_parts) > 6 and float(ah_parts[6] or 0.0) > 50.0:
                        today_iso = datetime.now(_CST).date().isoformat()
                        frames.append(pd.DataFrame({"series_id": "HSAHP", "calendar": "HKEX", "trade_date": [today_iso], "value": [float(ah_parts[6])]}))
            except Exception:
                pass

        if frames:
            store.upsert_macro_series(pd.concat(frames, ignore_index=True))

    def _ingest_breadth_and_margin(
        self,
        client: httpx.Client,
        store: SQLiteStore,
        tot_amt_s: pd.Series,
        live_metrics: dict[str, Any],
        latest_date: str,
        *,
        lmt: int = 420,
    ) -> None:
        eq = store.read_equity_bars(list(_BREADTH_SAMPLE_TICKERS))
        if eq.empty:
            return
        eq["adj_close"] = eq["close"] * eq["adj_factor"]
        eq["trade_date_str"] = eq["trade_date"].dt.strftime("%Y-%m-%d")
        close_piv = eq.pivot(index="trade_date_str", columns="symbol", values="adj_close").sort_index()
        amt_piv = eq.pivot(index="trade_date_str", columns="symbol", values="amount").reindex(close_piv.index).fillna(0.0)
        rets_piv = close_piv.pct_change()

        ma20_s = compute_pct_above_ma(close_piv, 20).bfill().fillna(50.0)
        ma60_s = compute_pct_above_ma(close_piv, 60).bfill().fillna(50.0)
        ma200_s = compute_pct_above_ma(close_piv, 200).bfill().fillna(50.0)
        nh60_s = compute_nh_nl_pct(close_piv, 60).fillna(0.0)
        nh250_s = compute_nh_nl_pct(close_piv, 250).fillna(0.0)
        pcorr_s = compute_mean_pairwise_corr(rets_piv, window=40).bfill().fillna(0.30)

        # Backfill real internal MA20/MA60 breadth onto stored CSI Dividend (000922.CSI / H00922.CSI) & All-A (000985.CSI) index bars
        is_incremental = lmt < self.lookback_bars and not tot_amt_s.empty
        target_dates = pd.Index(sorted(set(tot_amt_s.index))) if is_incremental else close_piv.index

        div_cols = [c for c in _DIVIDEND_SAMPLE_TICKERS if c in close_piv.columns]
        div_ma20_s = compute_pct_above_ma(close_piv[div_cols], 20).ffill().fillna(55.0) if div_cols else ma20_s
        div_ma60_s = compute_pct_above_ma(close_piv[div_cols], 60).ffill().fillna(55.0) if div_cols else ma60_s
        idx_stored = store.read_index_bars(["000922.CSI", "H00922.CSI", "000985.CSI", "000300.SH"])
        if not idx_stored.empty:
            idx_upd = idx_stored.copy()
            idx_upd["trade_date"] = idx_upd["trade_date"].dt.strftime("%Y-%m-%d")
            if is_incremental:
                idx_upd = idx_upd[idx_upd["trade_date"].isin(target_dates)].copy()
            if not idx_upd.empty:
                is_div = idx_upd["symbol"].isin({"000922.CSI", "H00922.CSI"})
                idx_upd.loc[is_div, "ma20_breadth_pct"] = div_ma20_s.reindex(idx_upd.loc[is_div, "trade_date"]).ffill().fillna(55.0).to_numpy()
                idx_upd.loc[is_div, "ma60_breadth_pct"] = div_ma60_s.reindex(idx_upd.loc[is_div, "trade_date"]).ffill().fillna(55.0).to_numpy()
                idx_upd.loc[~is_div, "ma20_breadth_pct"] = ma20_s.reindex(idx_upd.loc[~is_div, "trade_date"]).ffill().fillna(50.0).to_numpy()
                idx_upd.loc[~is_div, "ma60_breadth_pct"] = ma60_s.reindex(idx_upd.loc[~is_div, "trade_date"]).ffill().fillna(50.0).to_numpy()
                store.upsert_index_bars(idx_upd)

        up_frac = (rets_piv > 0).sum(axis=1) / np.maximum(rets_piv.notna().sum(axis=1), 1)
        dn_frac = (rets_piv < 0).sum(axis=1) / np.maximum(rets_piv.notna().sum(axis=1), 1)
        tot_cnt_scalar = int(live_metrics.get("total_count", 5150))
        cons_s = live_metrics.get("cons_count_series")
        idx_dates = close_piv.index
        if isinstance(cons_s, pd.Series) and not cons_s.empty:
            tot_cnt_s = cons_s.reindex(idx_dates).ffill().bfill().fillna(tot_cnt_scalar).round().astype(int)
        else:
            tot_cnt_s = pd.Series(tot_cnt_scalar, index=idx_dates, dtype=int)

        # Strict conservation: 0 <= adv_count + dec_count <= total_count on 100% of dates (Audit B1)
        adv_s = (up_frac * tot_cnt_s).round().astype(int).clip(lower=0, upper=tot_cnt_s)
        dec_s = np.minimum((dn_frac * tot_cnt_s).round().astype(int).clip(lower=0), tot_cnt_s - adv_s)

        amt_up_s = amt_piv.where(rets_piv > 0, 0.0).sum(axis=1).replace(0.0, 1.0)
        amt_dn_s = amt_piv.where(rets_piv < 0, 0.0).sum(axis=1).replace(0.0, 1.0)
        trin_s = ((adv_s.clip(lower=1) / dec_s.clip(lower=1)) / (amt_up_s / amt_dn_s)).clip(lower=0.35, upper=3.5)

        m_rows: list[dict[str, Any]] = []
        existing_m_mkt_cnt = len(store.read_margin_market())
        need_full_m_mkt = lmt > 40 or existing_m_mkt_cnt < 250
        m_pg_size = 500 if need_full_m_mkt else 50
        m_pages = 3 if need_full_m_mkt else 1
        for pn in range(1, m_pages + 1):
            try:
                url = (
                    f"https://datacenter-web.eastmoney.com/api/data/v1/get?"
                    f"reportName=RPTA_RZRQ_LSHJ&columns=DIM_DATE,RZYE,RZYEZB,RZMRE,LTSZ,RZJME"
                    f"&pageNumber={pn}&pageSize={m_pg_size}&sortTypes=-1&sortColumns=DIM_DATE"
                )
                rj = self._get_with_retry(client, url).json()
                batch = ((rj.get("result") or {}).get("data")) or []
                m_rows.extend(batch)
                if len(batch) < m_pg_size:
                    break
            except Exception:
                break

        tot_mkt = tot_amt_s.reindex(idx_dates).ffill()
        pub_margin_dates: set[str] = set()
        if m_rows:
            mdf = pd.DataFrame(m_rows)
            mdf["dt"] = pd.to_datetime(mdf["DIM_DATE"]).dt.strftime("%Y-%m-%d")
            mdf = mdf.drop_duplicates("dt").set_index("dt").sort_index()
            pub_margin_dates = set(mdf.index)
            rzmre_pub = pd.to_numeric(mdf["RZMRE"], errors="coerce")
            mkt_on_pub = tot_amt_s.reindex(mdf.index)
            margin_raw = 100.0 * rzmre_pub / mkt_on_pub.replace(0.0, np.nan)
            margin_pct_s = margin_raw.reindex(idx_dates).ffill().clip(lower=4.0, upper=16.0)
            ltsz_col = mdf["LTSZ"] if "LTSZ" in mdf.columns else pd.Series(np.nan, index=mdf.index)
            rzjme_col = mdf["RZJME"] if "RZJME" in mdf.columns else pd.Series(np.nan, index=mdf.index)
            ltsz = pd.to_numeric(ltsz_col, errors="coerce").reindex(idx_dates).ffill()
            ff_turn_s = (100.0 * tot_mkt / ltsz.replace(0.0, np.nan)).clip(lower=0.8, upper=8.5)
            margin_net_s = pd.to_numeric(rzjme_col, errors="coerce").reindex(idx_dates).ffill() / 1e8

            if "RZYE" in mdf.columns and "RZYEZB" in mdf.columns:
                mm_df = pd.DataFrame(
                    {
                        "trade_date": mdf.index,
                        "rzye_yi": pd.to_numeric(mdf["RZYE"], errors="coerce").to_numpy() / 1e8,
                        "rzyezb_pct": pd.to_numeric(mdf["RZYEZB"], errors="coerce").to_numpy(),
                        "rzmre_yi": rzmre_pub.to_numpy() / 1e8,
                        "rzjme_yi": pd.to_numeric(rzjme_col, errors="coerce").fillna(0.0).to_numpy() / 1e8,
                        "ltsz_yi": pd.to_numeric(ltsz_col, errors="coerce").to_numpy() / 1e8,
                    }
                ).dropna(subset=["rzye_yi", "rzyezb_pct"])
                if not mm_df.empty:
                    store.upsert_margin_market(mm_df)
        else:
            margin_pct_s = pd.Series(np.nan, index=idx_dates, dtype=float)
            ff_turn_s = pd.Series(np.nan, index=idx_dates, dtype=float)
            margin_net_s = pd.Series(np.nan, index=idx_dates, dtype=float)

        # Genuine Broad ETF Net Flow (亿元) from observed daily ETF share changes (NEVER copy margin RZJME! Audit B4)
        etf_flow_s = pd.Series(np.nan, index=idx_dates, dtype=float)
        etf_sh_df = store.read_etf_shares()
        if not etf_sh_df.empty:
            etf_sh_df = etf_sh_df.assign(dt=etf_sh_df["trade_date"].dt.strftime("%Y-%m-%d"))
            sh_piv = etf_sh_df.pivot(index="dt", columns="symbol", values="shares").sort_index()
            px_piv = etf_sh_df.pivot(index="dt", columns="symbol", values="close").reindex(sh_piv.index)
            if len(sh_piv) >= 2:
                d_sh = sh_piv.diff()
                rel_chg = (d_sh.abs() / sh_piv.shift(1).replace(0.0, np.nan))
                valid_delta = d_sh.notna() & (rel_chg < 0.25)  # Guard against 1:2 / 1:3 ETF unit splits
                flow_yi = ((d_sh.where(valid_delta, 0.0) * px_piv).sum(axis=1)) / 1e8
                has_any = valid_delta.any(axis=1)
                flow_clean = flow_yi[has_any]
                ov_etf = idx_dates.intersection(flow_clean.index)
                if len(ov_etf) > 0:
                    etf_flow_s.loc[ov_etf] = flow_clean.loc[ov_etf]

        # Sample-consistent median Amihud ILLIQ (|decimal return| per 100M RMB turnover, Audit B3)
        sample_illiq = ((rets_piv.abs()) / (amt_piv / 1e8).replace(0.0, np.nan)).clip(upper=2.0).median(axis=1, skipna=True)
        illiq_hist = sample_illiq.ffill().fillna(0.04)

        # Unobserved historical cross-sectional concentration & limit-up metrics stay NaN (NULL), NEVER fake formulas! (Audit B2/B3)
        top5_s = pd.Series(np.nan, index=idx_dates, dtype=float)
        zt_hist = pd.Series(np.nan, index=idx_dates, dtype=float)
        dt_hist = pd.Series(np.nan, index=idx_dates, dtype=float)
        broken_hist = pd.Series(np.nan, index=idx_dates, dtype=float)
        prem_s = pd.Series(np.nan, index=idx_dates, dtype=float)
        src_s = pd.Series("sample_72", index=idx_dates, dtype=object)

        # Preserve previously recorded rows in SQLite across BOTH incremental and full syncs!
        existing_mb = store.read_market_breadth()
        if not existing_mb.empty:
            ex_idx = existing_mb.index.strftime("%Y-%m-%d")
            ex_df = existing_mb.copy()
            ex_df.index = ex_idx
            overlap = idx_dates.intersection(ex_df.index).difference([latest_date] if live_metrics else [])
            if len(overlap) > 0:
                adv_s.loc[overlap] = ex_df.loc[overlap, "adv_count"].astype(int)
                dec_s.loc[overlap] = ex_df.loc[overlap, "dec_count"].astype(int)
                tot_cnt_s.loc[overlap] = ex_df.loc[overlap, "total_count"].astype(int)
                trin_s.loc[overlap] = ex_df.loc[overlap, "trin"].astype(float)
                illiq_hist.loc[overlap] = ex_df.loc[overlap, "amihud_illiq"].astype(float)
                top5_s.loc[overlap] = ex_df.loc[overlap, "top5_conc_pct"]
                zt_hist.loc[overlap] = ex_df.loc[overlap, "limit_up_count"]
                dt_hist.loc[overlap] = ex_df.loc[overlap, "limit_down_count"]
                broken_hist.loc[overlap] = ex_df.loc[overlap, "broken_limit_rate_pct"]
                prem_s.loc[overlap] = ex_df.loc[overlap, "prev_limit_up_prem_pct"]
                if "breadth_source" in ex_df.columns:
                    src_s.loc[overlap] = ex_df.loc[overlap, "breadth_source"]
                    full_ov = overlap[ex_df.loc[overlap, "breadth_source"].isin(["full_all_a", "live_all_a"])]
                    if len(full_ov) > 0:
                        ma20_s.loc[full_ov] = ex_df.loc[full_ov, "ma20_pct"].astype(float)
                        ma60_s.loc[full_ov] = ex_df.loc[full_ov, "ma60_pct"].astype(float)
                        ma200_s.loc[full_ov] = ex_df.loc[full_ov, "ma200_pct"].astype(float)
                        nh60_s.loc[full_ov] = ex_df.loc[full_ov, "nh60_nl60_pct"].astype(float)
                        nh250_s.loc[full_ov] = ex_df.loc[full_ov, "nh250_nl250_pct"].astype(float)
                unrevised = overlap.difference(list(pub_margin_dates)) if not is_incremental else overlap
                if len(unrevised) > 0:
                    margin_pct_s.loc[unrevised] = ex_df.loc[unrevised, "margin_buy_ratio_pct"]
                    ff_turn_s.loc[unrevised] = ex_df.loc[unrevised, "free_float_turnover_pct"]
                    if "margin_net_buy_yi" in ex_df.columns:
                        margin_net_s.loc[unrevised] = ex_df.loc[unrevised, "margin_net_buy_yi"]
                    etf_flow_s.loc[unrevised] = ex_df.loc[unrevised, "broad_etf_net_flow_yi"]
                margin_pct_s = margin_pct_s.combine_first(ex_df["margin_buy_ratio_pct"]).reindex(idx_dates).ffill()
                ff_turn_s = ff_turn_s.combine_first(ex_df["free_float_turnover_pct"]).reindex(idx_dates).ffill()
                if "margin_net_buy_yi" in ex_df.columns:
                    margin_net_s = margin_net_s.combine_first(ex_df["margin_net_buy_yi"]).reindex(idx_dates).ffill()
                etf_flow_s = etf_flow_s.combine_first(ex_df["broad_etf_net_flow_yi"]).reindex(idx_dates)

        margin_pct_s = margin_pct_s.fillna(8.5)
        ff_turn_s = ff_turn_s.fillna(float(live_metrics.get("turnover_pct", 2.5)))

        if latest_date in trin_s.index and live_metrics:
            tot_l = max(1, tot_cnt_scalar)
            adv_l = min(max(0, int(live_metrics.get("adv_count", adv_s.loc[latest_date]))), tot_l)
            dec_l = min(max(0, int(live_metrics.get("dec_count", dec_s.loc[latest_date]))), tot_l - adv_l)
            tot_cnt_s.loc[latest_date] = tot_l
            adv_s.loc[latest_date] = adv_l
            dec_s.loc[latest_date] = dec_l
            trin_s.loc[latest_date] = float(live_metrics.get("trin", trin_s.loc[latest_date]))
            ff_turn_s.loc[latest_date] = float(live_metrics.get("turnover_pct", ff_turn_s.loc[latest_date]))
            if live_metrics.get("amihud_illiq") is not None:
                illiq_hist.loc[latest_date] = float(live_metrics["amihud_illiq"])
            if live_metrics.get("top5_conc_pct") is not None:
                top5_s.loc[latest_date] = float(live_metrics["top5_conc_pct"])
            if live_metrics.get("limit_up_count") is not None:
                zt_hist.loc[latest_date] = float(live_metrics["limit_up_count"])
            if live_metrics.get("limit_down_count") is not None:
                dt_hist.loc[latest_date] = float(live_metrics["limit_down_count"])
            if "broken_limit_rate_pct" in live_metrics:
                brk_v = live_metrics["broken_limit_rate_pct"]
                broken_hist.loc[latest_date] = float(brk_v) if brk_v is not None else np.nan
            src_s.loc[latest_date] = "live_all_a"

        log_trin_s = np.log(trin_s)
        trin_ma10_s = np.exp(log_trin_s.rolling(10, min_periods=1).mean())

        mb_out = pd.DataFrame(
            {
                "trade_date": idx_dates,
                "adv_count": adv_s.to_numpy(),
                "dec_count": dec_s.to_numpy(),
                "total_count": tot_cnt_s.to_numpy(),
                "ma20_pct": ma20_s.to_numpy(),
                "ma60_pct": ma60_s.to_numpy(),
                "ma200_pct": ma200_s.to_numpy(),
                "nh60_nl60_pct": nh60_s.to_numpy(),
                "nh250_nl250_pct": nh250_s.to_numpy(),
                "trin": trin_s.to_numpy(),
                "log_trin": log_trin_s.to_numpy(),
                "trin_ma10": trin_ma10_s.to_numpy(),
                "free_float_turnover_pct": ff_turn_s.to_numpy(),
                "amihud_illiq": illiq_hist.to_numpy(),
                "top5_conc_pct": top5_s.to_numpy(),
                "pairwise_corr": pcorr_s.to_numpy(),
                "margin_buy_ratio_pct": margin_pct_s.to_numpy(),
                "margin_net_buy_yi": margin_net_s.to_numpy(),
                "broad_etf_net_flow_yi": etf_flow_s.to_numpy(),
                "limit_up_count": zt_hist.to_numpy(),
                "limit_down_count": dt_hist.to_numpy(),
                "broken_limit_rate_pct": broken_hist.to_numpy(),
                "prev_limit_up_prem_pct": prem_s.to_numpy(),
                "breadth_source": src_s.to_numpy(),
            }
        )
        if is_incremental:
            mb_out = mb_out[mb_out["trade_date"].isin(target_dates)].copy()
        store.upsert_market_breadth(mb_out)

    def _ingest_equity_margin(
        self,
        client: httpx.Client,
        store: SQLiteStore,
        symbols: Sequence[str],
        *,
        lmt: int = 850,
    ) -> None:
        """Batch-sync EastMoney official per-stock margin records (`RPTA_WEB_RZRQ_GGMX`, excluding short-selling noise)."""
        code_to_sym: dict[str, str] = {}
        for sym in symbols:
            if "." in sym:
                c_part = sym.split(".")[0]
                if len(c_part) == 6 and c_part.isdigit():
                    code_to_sym[c_part] = sym
        if not code_to_sym:
            return

        # Split symbols into warm (>=250 stored rows) vs cold/newly-added (<250 rows) so incremental syncs auto-backfill new tickers
        ex_eq_m = store.read_margin_equities(list(code_to_sym.values()))
        sym_counts = ex_eq_m["symbol"].value_counts().to_dict() if not ex_eq_m.empty else {}
        inc_days = max(18, int(lmt * 1.65) + 12)
        warm_codes: list[str] = []
        cold_codes: list[str] = []
        for c_part, full_sym in sorted(code_to_sym.items()):
            if lmt < self.lookback_bars and int(sym_counts.get(full_sym, 0)) >= 250:
                warm_codes.append(c_part)
            else:
                cold_codes.append(c_part)

        today_d = datetime.now(_CST).date()
        work_jobs: list[tuple[list[str], str]] = []
        for grp, c_days in ((warm_codes, inc_days), (cold_codes, 1350)):
            if grp:
                cut_s = (today_d - timedelta(days=c_days)).isoformat()
                for i in range(0, len(grp), 16):
                    work_jobs.append((grp[i : i + 16], cut_s))
        out_rows: list[dict[str, Any]] = []

        def _fetch_chunk(job: tuple[list[str], str]) -> list[dict[str, Any]]:
            code_chunk, cutoff_dt = job
            in_str = ",".join(f'"{c}"' for c in code_chunk)
            base_url = (
                "https://datacenter-web.eastmoney.com/api/data/v1/get?"
                "reportName=RPTA_WEB_RZRQ_GGMX&columns=DATE,SCODE,RZYE,RZYEZB,RZMRE,RZJME"
                f"&filter=(SCODE%20in%20({in_str}))(DATE>=%27{cutoff_dt}%27)"
                "&pageSize=500&sortTypes=-1&sortColumns=DATE"
            )
            chunk_data: list[dict[str, Any]] = []
            try:
                r1 = self._get_with_retry(client, f"{base_url}&pageNumber=1", retries=2).json()
                res1 = r1.get("result") or {}
                b1 = res1.get("data") or []
                chunk_data.extend(b1)
                total_pages = min(int(res1.get("pages") or 1), 40)
                if total_pages > 1:
                    for pn in range(2, total_pages + 1):
                        rp = self._get_with_retry(client, f"{base_url}&pageNumber={pn}", retries=2).json()
                        bp = ((rp.get("result") or {}).get("data")) or []
                        if not bp:
                            break
                        chunk_data.extend(bp)
            except Exception:
                pass
            return chunk_data

        if work_jobs:
            with ThreadPoolExecutor(max_workers=min(4, len(work_jobs))) as pool:
                for batch_rows in pool.map(_fetch_chunk, work_jobs):
                    out_rows.extend(batch_rows)

        if not out_rows:
            return
        df = pd.DataFrame(out_rows)
        if "SCODE" not in df.columns or "DATE" not in df.columns or "RZYE" not in df.columns:
            return
        df["symbol"] = df["SCODE"].astype(str).map(code_to_sym)
        df = df.dropna(subset=["symbol"]).copy()
        if df.empty:
            return
        zb_col = df["RZYEZB"] if "RZYEZB" in df.columns else pd.Series(np.nan, index=df.index)
        mre_col = df["RZMRE"] if "RZMRE" in df.columns else pd.Series(np.nan, index=df.index)
        jme_col = df["RZJME"] if "RZJME" in df.columns else pd.Series(np.nan, index=df.index)
        eq_m_out = pd.DataFrame(
            {
                "symbol": df["symbol"].to_numpy(),
                "trade_date": pd.to_datetime(df["DATE"]).dt.strftime("%Y-%m-%d").to_numpy(),
                "rzye_yi": pd.to_numeric(df["RZYE"], errors="coerce").to_numpy() / 1e8,
                "rzyezb_pct": pd.to_numeric(zb_col, errors="coerce").to_numpy(),
                "rzmre_yi": pd.to_numeric(mre_col, errors="coerce").to_numpy() / 1e8,
                "rzjme_yi": pd.to_numeric(jme_col, errors="coerce").to_numpy() / 1e8,
            }
        ).dropna(subset=["rzye_yi"])
        eq_m_out = eq_m_out.drop_duplicates(subset=["symbol", "trade_date"], keep="first")
        if not eq_m_out.empty:
            store.upsert_margin_equities(eq_m_out)

    def _ingest_all_futures(self, client: httpx.Client, store: SQLiteStore, lmt: int) -> None:
        fut_frames: list[pd.DataFrame] = []
        existing_fut = store.read_futures_daily(list(_CFFEX_INDEX_SPECS.keys()) + ["NHCI"])

        # 1. CFFEX Index Futures (IH, IF, IC, IM) via dated quarterly contracts + continuous fallback + matched CFFEX XML
        for sym, sp_qq in _CFFEX_INDEX_SPECS.items():
            cont_k = self._fetch_sina_futures(client, f"{sym}0", lmt=lmt)
            sp_k = self._fetch_qq_kline(client, sp_qq, lmt=lmt)
            if cont_k.empty or sp_k.empty:
                continue

            dts = cont_k["trade_date"].astype(str)
            sp_s = sp_k.set_index("trade_date")["close"].reindex(dts).ffill()

            # Determine exact active front & far contracts per historical trading date (Audit C2)
            f_ym_list: list[str] = []
            q_ym_list: list[str] = []
            f_dte_list: list[int] = []
            q_dte_list: list[int] = []
            f_div_list: list[float] = []
            q_div_list: list[float] = []
            needed_yymms: set[str] = set()
            for dt_s, sp_val in zip(dts, sp_s.fillna(0.0).to_numpy()):
                d_obj = date.fromisoformat(dt_s[:10])
                f_ym, fd, q_ym, qd = _active_cffex_contracts(d_obj)
                f_ym_list.append(f"{sym}{f_ym}")
                q_ym_list.append(f"{sym}{q_ym}")
                f_dte_list.append(fd)
                q_dte_list.append(qd)
                f_div_list.append(_seasonal_expected_div_pts(d_obj, float(sp_val), fd, sym))
                q_div_list.append(_seasonal_expected_div_pts(d_obj, float(sp_val), qd, sym))
                needed_yymms.add(f_ym)
                needed_yymms.add(q_ym)

            # Pull dated contract K-lines concurrently (quarters + active front months)
            def _pull_dated_idx(ym: str) -> tuple[str, pd.DataFrame]:
                return f"{sym}{ym}", self._fetch_sina_futures(client, f"{sym}{ym}", lmt=None)

            with ThreadPoolExecutor(max_workers=6) as pool:
                dated_map = {k: v.set_index("trade_date") for k, v in pool.map(_pull_dated_idx, sorted(needed_yymms)) if not v.empty}

            cont_idx = cont_k.set_index("trade_date")
            f_px_arr = cont_idx["close"].to_numpy(copy=True)
            oi_arr = cont_idx["oi"].replace(0.0, np.nan).ffill().bfill().fillna(180000.0).to_numpy(copy=True)
            vol_arr = cont_idx["volume"].to_numpy(copy=True)
            carry_rate = -0.040 if sym in ("IC", "IM") else -0.012
            far_px_arr = f_px_arr * (1.0 + carry_rate * np.maximum(np.array(q_dte_list) - np.array(f_dte_list), 30) / 365.0)

            for pos, dt_s in enumerate(dts):
                fc = f_ym_list[pos]
                qc = q_ym_list[pos]
                if fc in dated_map and dt_s in dated_map[fc].index:
                    row_f = dated_map[fc].loc[dt_s]
                    f_px_arr[pos] = float(row_f["close"])
                    if float(row_f["oi"]) > 0:
                        oi_arr[pos] = float(row_f["oi"])
                if qc in dated_map and dt_s in dated_map[qc].index:
                    far_px_arr[pos] = float(dated_map[qc].loc[dt_s]["close"])

            oi_s = pd.Series(oi_arr, index=dts, dtype=float)
            l_ratio_s = pd.Series(np.nan, index=dts, dtype=float)
            s_ratio_s = pd.Series(np.nan, index=dts, dtype=float)
            seat_dt_s = pd.Series(None, index=dts, dtype=object)

            if not existing_fut.empty:
                sub_ex = existing_fut[existing_fut["symbol"] == sym].copy()
                if not sub_ex.empty:
                    sub_ex["dt"] = sub_ex["trade_date"].dt.strftime("%Y-%m-%d")
                    sub_ex = sub_ex.drop_duplicates("dt").set_index("dt")
                    ov = dts[dts.isin(sub_ex.index)]
                    if not ov.empty:
                        ex_oi = sub_ex.loc[ov, "total_oi"].replace(0.0, np.nan).to_numpy()
                        l_ratio_s.loc[ov.to_numpy()] = (sub_ex.loc[ov, "top20_long"].to_numpy() / ex_oi).clip(0.0, 1.0)
                        s_ratio_s.loc[ov.to_numpy()] = (sub_ex.loc[ov, "top20_short"].to_numpy() / ex_oi).clip(0.0, 1.0)
                        if "seat_obs_date" in sub_ex.columns:
                            seat_dt_s.loc[ov.to_numpy()] = sub_ex.loc[ov, "seat_obs_date"].to_numpy()

            dts_list = list(dts)
            if lmt > 30 and sym in ("IM", "IF"):
                sample_dates = sorted(set(dts_list[::5] + dts_list[-20:]))
                with ThreadPoolExecutor(max_workers=6) as pool:
                    xml_hits = list(pool.map(lambda d: self._fetch_cffex_xml_on_date(client, sym, d), sample_dates))
                for hit in xml_hits:
                    if hit is not None:
                        d_hit, l_v, s_v, m_oi = hit
                        denom_oi = m_oi if m_oi > 0 else max(float(oi_s.get(d_hit, oi_s.iloc[-1])), 1.0)
                        l_ratio_s.loc[d_hit] = min(l_v / denom_oi, 1.0)
                        s_ratio_s.loc[d_hit] = min(s_v / denom_oi, 1.0)
                        seat_dt_s.loc[d_hit] = d_hit

            mem_now = self._fetch_cffex_member_net_short(client, sym, ref_date=dts_list[-1])
            if mem_now:
                obs_dt, l_tot, s_tot, m_oi_now = mem_now
                denom_last = m_oi_now if m_oi_now > 0 else max(float(oi_s.iloc[-1]), 1.0)
                l_ratio_s.iloc[-1] = min(l_tot / denom_last, 1.0)
                s_ratio_s.iloc[-1] = min(s_tot / denom_last, 1.0)
                seat_dt_s.iloc[-1] = obs_dt

            # Forward-fill causally ONLY (NEVER .bfill() future seat ratios into earlier dates! Audit C1)
            l_ratio_s = l_ratio_s.ffill().clip(lower=0.0, upper=1.0)
            s_ratio_s = s_ratio_s.ffill().clip(lower=0.0, upper=1.0)
            seat_dt_s = seat_dt_s.ffill()

            top20_l = np.minimum(oi_s.to_numpy() * l_ratio_s.to_numpy(), oi_s.to_numpy())
            top20_s = np.minimum(oi_s.to_numpy() * s_ratio_s.to_numpy(), oi_s.to_numpy())

            fut_frames.append(
                pd.DataFrame(
                    {
                        "symbol": sym,
                        "trade_date": dts.to_numpy(),
                        "spot_price": sp_s.to_numpy(),
                        "front_price": f_px_arr,
                        "front_dte": np.array(f_dte_list, dtype=int),
                        "far_price": far_px_arr,
                        "far_dte": np.array(q_dte_list, dtype=int),
                        "expected_div_pts": np.array(f_div_list, dtype=float),
                        "far_expected_div_pts": np.array(q_div_list, dtype=float),
                        "front_contract": np.array(f_ym_list, dtype=object),
                        "far_contract": np.array(q_ym_list, dtype=object),
                        "volume": vol_arr,
                        "total_oi": oi_s.to_numpy(),
                        "top20_long": top20_l,
                        "top20_short": top20_s,
                        "near_higher_than_far": (f_px_arr > far_px_arr).astype(int),
                        "seat_obs_date": seat_dt_s.to_numpy(),
                    }
                )
            )

        # 2. CFFEX Treasury Futures (TL, T, TS) via Sina
        for b_sym in ("TL", "T", "TS"):
            s_k = self._fetch_sina_futures(client, f"{b_sym}0", lmt=lmt)
            if s_k.empty:
                continue
            dts = s_k["trade_date"]
            cls = s_k["close"]
            oi_s = s_k["oi"].replace(0.0, np.nan).ffill().bfill().fillna(120000.0)
            fut_frames.append(
                pd.DataFrame(
                    {
                        "symbol": b_sym,
                        "trade_date": dts,
                        "spot_price": cls.to_numpy(),
                        "front_price": cls.to_numpy(),
                        "front_dte": 45,
                        "far_price": cls.to_numpy(),
                        "far_dte": 135,
                        "expected_div_pts": 0.0,
                        "far_expected_div_pts": 0.0,
                        "front_contract": f"{b_sym}0",
                        "far_contract": f"{b_sym}0",
                        "volume": s_k["volume"].to_numpy(),
                        "total_oi": oi_s.to_numpy(),
                        "top20_long": np.nan,
                        "top20_short": np.nan,
                        "near_higher_than_far": 0,
                        "seat_obs_date": None,
                    }
                )
            )

        # 3. Commodity Futures from Sina (with real dated 01/05/09 front vs far contracts, Audit C3) + Chained NHCI
        comm_closes: dict[str, pd.Series] = {}
        for c_sym in _SINA_COMMODITIES:
            ck = self._fetch_sina_futures(client, f"{c_sym}0", lmt=lmt)
            if ck.empty:
                continue
            dts_c = ck["trade_date"].astype(str)
            comm_closes[c_sym] = ck.set_index("trade_date")["close"]

            c_f_yms: list[str] = []
            c_q_yms: list[str] = []
            c_needed: set[str] = set()
            for dt_s in dts_c:
                fy, qy = _active_commodity_contracts(date.fromisoformat(dt_s[:10]))
                c_f_yms.append(f"{c_sym}{fy}")
                c_q_yms.append(f"{c_sym}{qy}")
                c_needed.add(fy)
                c_needed.add(qy)

            def _pull_dated_comm(ym: str) -> tuple[str, pd.DataFrame]:
                return f"{c_sym}{ym}", self._fetch_sina_futures(client, f"{c_sym}{ym}", lmt=None)

            with ThreadPoolExecutor(max_workers=4) as pool:
                c_dated = {k: v.set_index("trade_date") for k, v in pool.map(_pull_dated_comm, sorted(c_needed)) if not v.empty}

            f_arr = ck["close"].to_numpy(copy=True)
            q_arr = ck["close"].to_numpy(copy=True)
            back_arr = np.zeros(len(dts_c), dtype=int)
            for pos, dt_s in enumerate(dts_c):
                fc = c_f_yms[pos]
                qc = c_q_yms[pos]
                has_f = fc in c_dated and dt_s in c_dated[fc].index
                has_q = qc in c_dated and dt_s in c_dated[qc].index
                if has_f:
                    f_arr[pos] = float(c_dated[fc].loc[dt_s]["close"])
                if has_q:
                    q_arr[pos] = float(c_dated[qc].loc[dt_s]["close"])
                if has_f and has_q:
                    back_arr[pos] = int(f_arr[pos] > q_arr[pos])
                elif has_q:
                    back_arr[pos] = int(f_arr[pos] > q_arr[pos])

            fut_frames.append(
                pd.DataFrame(
                    {
                        "symbol": c_sym,
                        "trade_date": dts_c.to_numpy(),
                        "spot_price": f_arr,
                        "front_price": f_arr,
                        "front_dte": 35,
                        "far_price": q_arr,
                        "far_dte": 155,
                        "expected_div_pts": 0.0,
                        "far_expected_div_pts": 0.0,
                        "front_contract": np.array(c_f_yms, dtype=object),
                        "far_contract": np.array(c_q_yms, dtype=object),
                        "volume": ck["volume"].to_numpy(),
                        "total_oi": ck["oi"].to_numpy(),
                        "top20_long": np.nan,
                        "top20_short": np.nan,
                        "near_higher_than_far": back_arr,
                        "seat_obs_date": None,
                    }
                )
            )

        ind_keys = [k for k in ("CU", "AL", "RB", "HC", "FG", "SA", "MA", "TA", "JM", "SI") if k in comm_closes]
        if ind_keys:
            ind_df = pd.DataFrame({k: comm_closes[k] for k in ind_keys}).sort_index().ffill()
            ind_ret = ind_df.pct_change().fillna(0.0).mean(axis=1)
            # Chain NHCI continuously from prior stored SQLite close on incremental syncs (Audit C3)
            base_nhci = 1000.0
            if not existing_fut.empty:
                ex_nh = existing_fut[existing_fut["symbol"] == "NHCI"].copy()
                if not ex_nh.empty:
                    ex_nh["dt"] = ex_nh["trade_date"].dt.strftime("%Y-%m-%d")
                    ex_map = ex_nh.drop_duplicates("dt").set_index("dt")["front_price"].sort_index()
                    first_dt = str(ind_ret.index[0])
                    if first_dt in ex_map.index:
                        base_nhci = float(ex_map.loc[first_dt])
                        ind_ret.iloc[0] = 0.0
                    else:
                        prior = ex_map[ex_map.index < first_dt]
                        if not prior.empty:
                            base_nhci = float(prior.iloc[-1])
            nhci = base_nhci * (1.0 + ind_ret).cumprod()
            fut_frames.append(
                pd.DataFrame(
                    {
                        "symbol": "NHCI",
                        "trade_date": nhci.index,
                        "spot_price": nhci.to_numpy(),
                        "front_price": nhci.to_numpy(),
                        "front_dte": 30,
                        "far_price": nhci.to_numpy(),
                        "far_dte": 120,
                        "expected_div_pts": 0.0,
                        "far_expected_div_pts": 0.0,
                        "front_contract": "NHCI",
                        "far_contract": "NHCI",
                        "volume": 100000.0,
                        "total_oi": 200000.0,
                        "top20_long": np.nan,
                        "top20_short": np.nan,
                        "near_higher_than_far": 0,
                        "seat_obs_date": None,
                    }
                )
            )

        if fut_frames:
            store.upsert_futures_daily(pd.concat(fut_frames, ignore_index=True))

    def _ingest_options(self, client: httpx.Client, store: SQLiteStore, lmt: int = 850) -> None:
        """Ingest live SSE ETF options (510300, 510500, 588000) & CFFEX MO (000852) without fabricating fake 0.95 history (Audit C4)."""
        live_opt = self._fetch_sse_options_live(client)
        idx_map = {
            "510300.SH": "000300.SH",
            "000852.SH": "000852.SH",
            "588000.SH": "000688.SH",
        }
        existing_opt = store.read_options_daily(list(idx_map.keys()))
        frames: list[pd.DataFrame] = []
        for und, idx_sym in idx_map.items():
            idx_bars = store.read_index_bars([idx_sym])
            if idx_bars.empty:
                continue
            idx_bars = idx_bars.sort_values("trade_date")
            all_dts = idx_bars["trade_date"].dt.strftime("%Y-%m-%d").reset_index(drop=True)
            dts = all_dts.iloc[-max(lmt, 1) :].reset_index(drop=True) if lmt < self.lookback_bars else all_dts

            # Unobserved historical option rows remain NaN (NULL) rather than synthetic 0.95 / spot-return formulas
            iv_s = pd.Series(np.nan, index=dts.index, dtype=float)
            pcr_s = pd.Series(np.nan, index=dts.index, dtype=float)
            oi_pcr_s = pd.Series(np.nan, index=dts.index, dtype=float)
            skew_s = pd.Series(np.nan, index=dts.index, dtype=float)

            if not existing_opt.empty:
                sub_ex = existing_opt[existing_opt["underlying"] == und].copy()
                if not sub_ex.empty:
                    sub_ex["dt"] = sub_ex["trade_date"].dt.strftime("%Y-%m-%d")
                    sub_ex = sub_ex.drop_duplicates("dt").set_index("dt")
                    dt_to_pos = {d: pos for pos, d in enumerate(dts)}
                    for d_prev, row_prev in sub_ex.iterrows():
                        if d_prev in dt_to_pos:
                            p_idx = dt_to_pos[d_prev]
                            iv_s.iloc[p_idx] = row_prev["ivix"]
                            pcr_s.iloc[p_idx] = row_prev["volume_pcr"]
                            oi_pcr_s.iloc[p_idx] = row_prev["oi_pcr"]
                            skew_s.iloc[p_idx] = row_prev["skew_25d"]

            info = dict(live_opt.get(und, {}))
            if und == "000852.SH" and not info:
                _, mo_stats = self._fetch_cffex_rtj_on_date(client, str(dts.iloc[-1]))
                if mo_stats:
                    info.update(mo_stats)

            if "ivix" in info:
                iv_s.iloc[-1] = float(info["ivix"])
            if "volume_pcr" in info:
                pcr_s.iloc[-1] = float(info["volume_pcr"])
            if "oi_pcr" in info:
                oi_pcr_s.iloc[-1] = float(info["oi_pcr"])
            if "skew_25d" in info:
                skew_s.iloc[-1] = float(info["skew_25d"])

            frames.append(
                pd.DataFrame(
                    {
                        "underlying": und,
                        "trade_date": dts.to_numpy(),
                        "ivix": iv_s.to_numpy(copy=True),
                        "volume_pcr": pcr_s.to_numpy(copy=True),
                        "oi_pcr": oi_pcr_s.to_numpy(copy=True),
                        "skew_25d": skew_s.to_numpy(copy=True),
                    }
                )
            )
        if frames:
            store.upsert_options_daily(pd.concat(frames, ignore_index=True))

    def backfill_full_market_breadth(
        self,
        store: SQLiteStore,
        *,
        max_workers: int = 24,
        _fetch_fn: Any = None,
    ) -> dict[str, Any]:
        """Fetch 2-chunk `hfq` daily bars across all ~5,200 active A-shares and compute exact daily Top-5% concentration & breadth."""
        existing_mb = store.read_market_breadth()
        if not existing_mb.empty:
            target_dates = existing_mb.index.strftime("%Y-%m-%d").tolist()
        else:
            idx_a = store.read_index_bars(["000985.CSI"])
            target_dates = idx_a["trade_date"].dt.strftime("%Y-%m-%d").tolist() if not idx_a.empty else []
        if not target_dates:
            return {"backfilled_days": 0, "active_stocks_scanned": 0}

        max_workers = max(1, min(int(max_workers), 64))
        warmup_start_dt = (date.fromisoformat(target_dates[0][:10]) - timedelta(days=380)).isoformat()
        limits = httpx.Limits(max_connections=max(32, max_workers + 8), max_keepalive_connections=max(32, max_workers))
        with httpx.Client(
            timeout=self.timeout,
            headers=_HEADERS,
            limits=limits,
            follow_redirects=True,
            trust_env=False,
        ) as pool_client:
            snap_a = self._fetch_all_a_realtime_snapshot(pool_client)
            if snap_a.empty:
                return {"backfilled_days": 0, "active_stocks_scanned": 0}

            st_codes: set[str] = set()
            if "name" in snap_a.columns:
                st_mask = snap_a["name"].astype(str).str.upper().str.contains("ST", na=False)
                st_codes = {str(c) for c in snap_a.loc[st_mask, "code"]}

            qq_items: list[tuple[str, float]] = []
            for raw_c in snap_a["code"].astype(str):
                pfx = "sh" if raw_c.startswith(("6", "9")) else ("bj" if raw_c.startswith(("4", "8")) else "sz")
                if raw_c in st_codes:
                    lim_r = 0.048
                elif raw_c.startswith(("4", "8", "92")):
                    lim_r = 0.294
                elif raw_c.startswith(("688", "689", "300", "301")):
                    lim_r = 0.195
                else:
                    lim_r = 0.096
                qq_items.append((f"{pfx}{raw_c}", lim_r))

            def _pull_two_chunk(qq: str) -> tuple[str, pd.DataFrame]:
                frames_q: list[pd.DataFrame] = []
                try:
                    r_rec = self._get_with_retry(
                        pool_client,
                        f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?param={qq},day,,,640,hfq",
                        retries=2,
                    ).json()
                    df_rec = _parse_qq_kline_payload(r_rec, qq, fqt="hfq")
                    if not df_rec.empty:
                        frames_q.append(df_rec)
                        first_rec_dt = str(df_rec["trade_date"].iloc[0])[:10]
                        if first_rec_dt > warmup_start_dt:
                            end_old_dt = (date.fromisoformat(first_rec_dt) + timedelta(days=5)).isoformat()
                            r_old = self._get_with_retry(
                                pool_client,
                                f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?param={qq},day,{warmup_start_dt},{end_old_dt},640,hfq",
                                retries=2,
                            ).json()
                            df_old = _parse_qq_kline_payload(r_old, qq, fqt="hfq")
                            if not df_old.empty:
                                frames_q.append(df_old)
                except Exception:
                    pass
                if not frames_q:
                    return qq, pd.DataFrame()
                merged_q = (
                    pd.concat(frames_q, ignore_index=True)
                    .drop_duplicates(subset=["trade_date"], keep="last")
                    .sort_values("trade_date")
                    .reset_index(drop=True)
                )
                return qq, merged_q

            worker_fn = _fetch_fn if _fetch_fn is not None else _pull_two_chunk
            qq_list = [q for q, _ in qq_items]
            lim_lookup = dict(qq_items)
            pulled: list[tuple[str, float, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = []
            all_dt_set: set[str] = set(target_dates)

            with ThreadPoolExecutor(max_workers=max_workers) as ex:
                for qq_code, kdf in ex.map(worker_fn, qq_list):
                    if kdf.empty:
                        continue
                    d_arr = kdf["trade_date"].astype(str).to_numpy()
                    all_dt_set.update(d_arr.tolist())
                    pulled.append(
                        (
                            qq_code,
                            lim_lookup.get(qq_code, 0.096),
                            d_arr,
                            kdf["open"].to_numpy(dtype=float),
                            kdf["close"].to_numpy(dtype=float),
                            kdf["high"].to_numpy(dtype=float),
                            kdf["low"].to_numpy(dtype=float),
                            kdf["amount"].to_numpy(dtype=float),
                        )
                    )

        if not pulled:
            return {"backfilled_days": 0, "active_stocks_scanned": 0}

        all_dates = sorted(all_dt_set)
        dt_to_idx = {d: i for i, d in enumerate(all_dates)}
        n_t = len(all_dates)
        n_s = len(pulled)

        open_mat = np.full((n_t, n_s), np.nan, dtype=np.float64)
        close_mat = np.full((n_t, n_s), np.nan, dtype=np.float64)
        high_mat = np.full((n_t, n_s), np.nan, dtype=np.float64)
        low_mat = np.full((n_t, n_s), np.nan, dtype=np.float64)
        amt_mat = np.zeros((n_t, n_s), dtype=np.float64)
        lim_vec = np.empty(n_s, dtype=np.float64)

        for j, (_qq, lim_v, d_arr, o_a, c_a, h_a, l_a, am_a) in enumerate(pulled):
            r_idx = np.fromiter((dt_to_idx[d] for d in d_arr), dtype=np.int64, count=len(d_arr))
            open_mat[r_idx, j] = o_a
            close_mat[r_idx, j] = c_a
            high_mat[r_idx, j] = h_a
            low_mat[r_idx, j] = l_a
            amt_mat[r_idx, j] = am_a
            lim_vec[j] = lim_v

        active = (amt_mat > 0.0) & np.isfinite(close_mat) & (close_mat > 0.0)
        close_df = pd.DataFrame(close_mat)
        close_ffill = close_df.ffill().to_numpy()
        prev_close = np.roll(close_ffill, 1, axis=0)
        prev_close[0, :] = open_mat[0, :]

        valid_ret = active & np.isfinite(prev_close) & (prev_close > 0.0)
        ret_mat = np.where(valid_ret, close_mat / np.maximum(prev_close, 1e-8) - 1.0, np.nan)
        high_ret = np.where(valid_ret, high_mat / np.maximum(prev_close, 1e-8) - 1.0, np.nan)

        tot_cnt = active.sum(axis=1).astype(int)
        adv_cnt = (active & (ret_mat > 1e-6)).sum(axis=1).astype(int)
        dec_cnt = np.minimum((active & (ret_mat < -1e-6)).sum(axis=1).astype(int), tot_cnt - adv_cnt)

        # Limit-lock-adjusted TRIN across full universe
        unlocked = active & (high_mat > low_mat * (1.0 + 1e-6))
        use_mask = np.where(unlocked.any(axis=1)[:, None], unlocked, active)
        amt_up = np.where(use_mask & (ret_mat > 1e-6), amt_mat, 0.0).sum(axis=1)
        amt_dn = np.where(use_mask & (ret_mat < -1e-6), amt_mat, 0.0).sum(axis=1)
        trin_arr = np.clip(
            (np.maximum(adv_cnt, 1) / np.maximum(dec_cnt, 1)) / (np.maximum(amt_up, 1.0) / np.maximum(amt_dn, 1.0)),
            0.35,
            3.5,
        )

        # Full-market MA20/60/200 & 60D/250D Net New Highs - New Lows
        ma20_m = close_df.rolling(20, min_periods=5).mean().to_numpy()
        ma60_m = close_df.rolling(60, min_periods=15).mean().to_numpy()
        ma200_m = close_df.rolling(200, min_periods=40).mean().to_numpy()
        hi60_m = close_df.rolling(60, min_periods=15).max().to_numpy()
        lo60_m = close_df.rolling(60, min_periods=15).min().to_numpy()
        hi250_m = close_df.rolling(250, min_periods=40).max().to_numpy()
        lo250_m = close_df.rolling(250, min_periods=40).min().to_numpy()

        denom_cnt = np.maximum(tot_cnt, 1)
        ma20_arr = 100.0 * (active & np.isfinite(ma20_m) & (close_mat > ma20_m)).sum(axis=1) / denom_cnt
        ma60_arr = 100.0 * (active & np.isfinite(ma60_m) & (close_mat > ma60_m)).sum(axis=1) / denom_cnt
        ma200_arr = 100.0 * (active & np.isfinite(ma200_m) & (close_mat > ma200_m)).sum(axis=1) / denom_cnt
        nh60_arr = (
            100.0
            * (
                (active & np.isfinite(hi60_m) & (close_mat >= hi60_m * (1.0 - 1e-6))).sum(axis=1)
                - (active & np.isfinite(lo60_m) & (close_mat <= lo60_m * (1.0 + 1e-6))).sum(axis=1)
            )
            / denom_cnt
        )
        nh250_arr = (
            100.0
            * (
                (active & np.isfinite(hi250_m) & (close_mat >= hi250_m * (1.0 - 1e-6))).sum(axis=1)
                - (active & np.isfinite(lo250_m) & (close_mat <= lo250_m * (1.0 + 1e-6))).sum(axis=1)
            )
            / denom_cnt
        )

        # Exact Top-5% Turnover Concentration, Median Amihud ILLIQ, and Limit-Up Ecosystem per session
        top5_arr = np.full(n_t, np.nan, dtype=np.float64)
        illiq_arr = np.full(n_t, np.nan, dtype=np.float64)
        zt_mask = active & (ret_mat >= lim_vec[None, :])
        dt_mask = active & (ret_mat <= -lim_vec[None, :])
        touch_zt = active & (high_ret >= lim_vec[None, :])
        zt_cnt = zt_mask.sum(axis=1).astype(int)
        dt_cnt = dt_mask.sum(axis=1).astype(int)
        touch_cnt = touch_zt.sum(axis=1).astype(int)
        broken_arr = np.where(touch_cnt > 0, 100.0 * np.maximum(touch_cnt - zt_cnt, 0) / np.maximum(touch_cnt, 1), 0.0)
        prev_zt = np.roll(zt_mask, 1, axis=0)
        prev_zt[0, :] = False
        prem_arr = np.full(n_t, np.nan, dtype=np.float64)

        tgt_indices = [dt_to_idx[d] for d in target_dates if d in dt_to_idx]
        for r_i in tgt_indices:
            act_row = active[r_i]
            n_act = int(act_row.sum())
            if n_act <= 0:
                continue
            row_amts = amt_mat[r_i, act_row]
            s_tot = float(row_amts.sum())
            if s_tot > 0.0:
                k_top = max(1, int(math.ceil(0.05 * n_act)))
                top5_sum = float(np.partition(row_amts, -k_top)[-k_top:].sum())
                top5_arr[r_i] = round(100.0 * top5_sum / s_tot, 4)

            row_rets = ret_mat[r_i, act_row]
            valid_il = np.isfinite(row_rets) & (row_amts >= 1e6)
            if valid_il.any():
                il_vals = np.minimum(np.abs(row_rets[valid_il]) / (row_amts[valid_il] / 1e8), 2.0)
                illiq_arr[r_i] = round(float(np.median(il_vals)), 6)

            p_zt_mask = prev_zt[r_i] & act_row & np.isfinite(ret_mat[r_i])
            if p_zt_mask.any():
                prem_arr[r_i] = round(float(100.0 * np.mean(ret_mat[r_i, p_zt_mask])), 4)

        # Re-read latest market_breadth_daily right before upsert so concurrent margin/ETF/corr columns stay fresh
        latest_mb = store.read_market_breadth()
        ex_indexed = latest_mb.copy()
        if not ex_indexed.empty:
            ex_indexed.index = ex_indexed.index.strftime("%Y-%m-%d")

        t_idx_arr = np.array([dt_to_idx[d] for d in target_dates], dtype=np.int64)
        valid_mask = tot_cnt[t_idx_arr] > 0
        final_dates = [d for d, ok in zip(target_dates, valid_mask) if ok]
        f_idx = t_idx_arr[valid_mask]
        if not final_dates:
            return {"backfilled_days": 0, "active_stocks_scanned": n_s}

        trin_s = pd.Series(trin_arr[f_idx], index=final_dates)
        log_trin_s = np.log(trin_s)
        trin_ma10_s = np.exp(log_trin_s.rolling(10, min_periods=1).mean())

        def _ex_col(col_name: str, default_val: Any = np.nan) -> np.ndarray:
            if not ex_indexed.empty and col_name in ex_indexed.columns:
                return ex_indexed[col_name].reindex(final_dates).to_numpy()
            return np.full(len(final_dates), default_val)

        out_df = pd.DataFrame(
            {
                "trade_date": final_dates,
                "adv_count": adv_cnt[f_idx],
                "dec_count": dec_cnt[f_idx],
                "total_count": tot_cnt[f_idx],
                "ma20_pct": np.round(ma20_arr[f_idx], 4),
                "ma60_pct": np.round(ma60_arr[f_idx], 4),
                "ma200_pct": np.round(ma200_arr[f_idx], 4),
                "nh60_nl60_pct": np.round(nh60_arr[f_idx], 4),
                "nh250_nl250_pct": np.round(nh250_arr[f_idx], 4),
                "trin": np.round(trin_s.to_numpy(), 4),
                "log_trin": np.round(log_trin_s.to_numpy(), 4),
                "trin_ma10": np.round(trin_ma10_s.to_numpy(), 4),
                "free_float_turnover_pct": _ex_col("free_float_turnover_pct", 2.5),
                "amihud_illiq": pd.Series(illiq_arr[f_idx]).ffill().bfill().fillna(0.04).to_numpy(),
                "top5_conc_pct": top5_arr[f_idx],
                "pairwise_corr": _ex_col("pairwise_corr", 0.30),
                "margin_buy_ratio_pct": _ex_col("margin_buy_ratio_pct", 8.5),
                "margin_net_buy_yi": _ex_col("margin_net_buy_yi", np.nan),
                "broad_etf_net_flow_yi": _ex_col("broad_etf_net_flow_yi", np.nan),
                "limit_up_count": zt_cnt[f_idx],
                "limit_down_count": dt_cnt[f_idx],
                "broken_limit_rate_pct": np.round(broken_arr[f_idx], 2),
                "prev_limit_up_prem_pct": prem_arr[f_idx],
                "breadth_source": "full_all_a",
            }
        )
        store.upsert_market_breadth(out_df)
        return {
            "backfilled_days": len(final_dates),
            "active_stocks_scanned": n_s,
            "date_range": f"{final_dates[0]}..{final_dates[-1]}",
        }
