"""Official SSE broad-base ETF historical share-count backfill and split-guarded flow operator."""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import Any, Sequence

import httpx
import numpy as np
import pandas as pd

from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.domain.constituent_panels import BROAD_ETF_SHARE_CODES

logger = logging.getLogger(__name__)

_SSE_ETF_SCALE_URL = (
    "https://query.sse.com.cn/commonQuery.do"
    "?sqlId=COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L"
    "&STAT_DATE={trade_date}&FUND_TYPE=00"
)
_SSE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Referer": "https://www.sse.com.cn/",
}

SSE_BROAD_ETF_CODES: tuple[tuple[str, str], ...] = tuple(
    (sym, qq) for sym, qq in BROAD_ETF_SHARE_CODES if sym.endswith(".SH")
)
_CODE_TO_SYM: dict[str, str] = {sym.split(".")[0]: sym for sym, _ in SSE_BROAD_ETF_CODES}


def compute_broad_etf_net_flow_series(
    etf_sh_df: pd.DataFrame,
    idx_dates: pd.Index,
    *,
    split_guard_ratio: float = 0.25,
) -> pd.Series:
    """Compute daily broad-ETF net creation/redemption flow (100M RMB) from observed share changes.

    Guards against unit splits (`|dShares / prevShares| >= split_guard_ratio`) and computes `diff()`
    per symbol independently so newly onboarded symbols never introduce artificial flow jumps.
    """
    out = pd.Series(np.nan, index=idx_dates, dtype=float)
    if etf_sh_df.empty:
        return out
    work = etf_sh_df.assign(dt=pd.to_datetime(etf_sh_df["trade_date"]).dt.strftime("%Y-%m-%d"))
    sh_piv = work.pivot_table(index="dt", columns="symbol", values="shares", aggfunc="last").sort_index()
    px_piv = work.pivot_table(index="dt", columns="symbol", values="close", aggfunc="last").reindex(sh_piv.index)
    if len(sh_piv) < 2:
        return out
    d_sh = sh_piv.diff()
    rel_chg = d_sh.abs() / sh_piv.shift(1).replace(0.0, np.nan)
    px_prev = px_piv.shift(1).replace(0.0, np.nan)
    px_next = px_piv.shift(-1)
    px_ret_curr = (px_piv / px_prev) - 1.0
    px_ret_next = (px_next / px_piv.replace(0.0, np.nan)) - 1.0
    # True ETF unit splits/consolidations combine >=25% share jumps with an inverse raw-price jump
    # (>=22%, beyond normal A-share daily limits) on session t or t+1; genuine creation surges do not.
    is_split = (rel_chg >= split_guard_ratio) & (
        ((d_sh < 0) & ((px_ret_curr >= 0.22) | (px_ret_next >= 0.22)))
        | ((d_sh > 0) & ((px_ret_curr <= -0.22) | (px_ret_next <= -0.22)))
    )
    valid_delta = d_sh.notna() & px_piv.notna() & (px_piv > 0.0) & (~is_split)
    flow_yi = ((d_sh.where(valid_delta, 0.0) * px_piv).sum(axis=1)) / 1e8
    flow_clean = flow_yi[valid_delta.any(axis=1)]
    ov = idx_dates.intersection(flow_clean.index)
    if len(ov) > 0:
        out.loc[ov] = flow_clean.loc[ov]
    return out


def fetch_sse_etf_shares_for_date(
    client: httpx.Client | None,
    trade_date: str,
    *,
    target_codes: dict[str, str] | None = None,
    retries: int = 2,
    http_get: Any = None,
) -> dict[str, float]:
    """Fetch official SSE end-of-day ETF circulating shares (`TOT_VOL * 10,000`) for one session."""
    codes = target_codes or _CODE_TO_SYM
    url = _SSE_ETF_SCALE_URL.format(trade_date=trade_date[:10])
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            if http_get is not None:
                resp = http_get(url)
            elif client is not None and hasattr(client, "get"):
                resp = client.get(url, headers=_SSE_HEADERS, timeout=15.0)
            else:
                return {}
            if hasattr(resp, "raise_for_status"):
                resp.raise_for_status()
            payload = resp.json() or {}
            rows = payload.get("result") or []
            found: dict[str, float] = {}
            for rec in rows:
                code = str(rec.get("SEC_CODE") or "").strip()
                sym = codes.get(code)
                if not sym:
                    continue
                try:
                    tot_vol = float(rec.get("TOT_VOL") or 0.0)
                except (TypeError, ValueError):
                    continue
                if tot_vol > 100.0:  # TOT_VOL is in 10,000-share lots (>1M shares floor)
                    found[sym] = tot_vol * 10_000.0
            return found
        except Exception as exc:
            last_err = exc
            if attempt + 1 < retries:
                time.sleep(0.35 * (attempt + 1))
    logger.warning("SSE ETF share fetch failed for %s: %s", trade_date, last_err)
    return {}


def fetch_etf_raw_closes(
    client: httpx.Client | None,
    etf_codes: Sequence[tuple[str, str]] = SSE_BROAD_ETF_CODES,
    *,
    bars_n: int = 1400,
    http_get: Any = None,
) -> dict[str, dict[str, float]]:
    """Fetch raw unadjusted daily close prices for ETFs via backward-chunked Tencent K-line."""
    out: dict[str, dict[str, float]] = {}
    for sym, qq in etf_codes:
        by_dt: dict[str, float] = {}
        end_dt_str = ""
        for _ in range(4):
            if len(by_dt) >= bars_n:
                break
            rem = min(max(bars_n - len(by_dt) + 20, 64), 640)
            url = (
                f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?"
                f"param={qq},day,,{end_dt_str},{rem},"
            )
            try:
                if http_get is not None:
                    resp = http_get(url)
                elif client is not None and hasattr(client, "get"):
                    resp = client.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15.0)
                else:
                    break
                payload = (resp.json() or {}).get("data") or {}
                node = payload.get(qq) or {}
                raw_bars = node.get("day") or node.get("qfqday") or []
            except Exception as exc:
                logger.warning("ETF raw close fetch failed for %s (%s): %s", sym, end_dt_str or "latest", exc)
                break
            if not raw_bars:
                break
            oldest = None
            added = 0
            for bar in raw_bars:
                if len(bar) < 3:
                    continue
                dt_s = str(bar[0])[:10]
                if len(dt_s) != 10:
                    continue
                try:
                    c_val = float(bar[2])
                except (TypeError, ValueError):
                    continue
                if c_val > 0.0 and dt_s not in by_dt:
                    by_dt[dt_s] = c_val
                    added += 1
                if oldest is None or dt_s < oldest:
                    oldest = dt_s
            if added == 0 or oldest is None:
                break
            end_dt_str = (date.fromisoformat(oldest) - timedelta(days=1)).isoformat()
        out[sym] = by_dt
    return out


def backfill_sse_etf_shares(
    client: httpx.Client | None,
    store: SQLiteStore,
    *,
    dates: Sequence[str] | None = None,
    raw_close_map: dict[str, dict[str, float]] | None = None,
    max_workers: int = 8,
    max_dates: int | None = None,
    latest_date: str | None = None,
    http_get: Any = None,
) -> int:
    """Backfill missing SSE broad-base ETF daily share rows into `etf_shares_daily`."""
    if dates is None:
        mb = store.read_market_breadth()
        if not mb.empty:
            target_dates = sorted(mb.index.strftime("%Y-%m-%d").unique().tolist())
        elif latest_date:
            n_b = max_dates if max_dates is not None else 10
            target_dates = pd.bdate_range(end=latest_date[:10], periods=n_b).strftime("%Y-%m-%d").tolist()
        else:
            return 0
    else:
        target_dates = sorted({str(d)[:10] for d in dates if len(str(d)) >= 10})
    if not target_dates:
        return 0
    if max_dates is not None and len(target_dates) > max_dates:
        target_dates = target_dates[-max_dates:]

    existing = store.read_etf_shares([sym for sym, _ in SSE_BROAD_ETF_CODES])
    sse_syms = {sym for sym, _ in SSE_BROAD_ETF_CODES}
    have_by_dt: dict[str, set[str]] = {}
    if not existing.empty:
        for sym, dt_v in zip(existing["symbol"], existing["trade_date"]):
            if sym in sse_syms:
                dt_s = pd.Timestamp(dt_v).strftime("%Y-%m-%d")
                have_by_dt.setdefault(dt_s, set()).add(sym)

    missing_dates = [dt_s for dt_s in target_dates if len(have_by_dt.get(dt_s, ())) < len(sse_syms)]
    if not missing_dates:
        return 0

    bars_need = max(60, len(missing_dates) + 30) if max_dates is not None else 1400
    close_map = (
        raw_close_map
        if raw_close_map is not None
        else fetch_etf_raw_closes(client, SSE_BROAD_ETF_CODES, bars_n=bars_need, http_get=http_get)
    )

    def _pull_one(dt_s: str) -> list[dict[str, Any]]:
        have = have_by_dt.get(dt_s, set())
        needed_codes = {sym.split(".")[0]: sym for sym in sse_syms if sym not in have}
        if not needed_codes:
            return []
        found = fetch_sse_etf_shares_for_date(client, dt_s, target_codes=needed_codes, retries=1 if http_get else 2, http_get=http_get)
        recs: list[dict[str, Any]] = []
        for sym, sh in found.items():
            px = close_map.get(sym, {}).get(dt_s)
            if px is not None and px > 0.0 and sh > 1e6:
                recs.append({"symbol": sym, "trade_date": dt_s, "shares": sh, "close": px})
        return recs

    rows_buf: list[dict[str, Any]] = []
    inserted = 0
    with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(missing_dates)))) as pool:
        for part in pool.map(_pull_one, missing_dates):
            if part:
                rows_buf.extend(part)
            if len(rows_buf) >= 600:
                store.upsert_etf_shares(pd.DataFrame(rows_buf))
                inserted += len(rows_buf)
                rows_buf.clear()
    if rows_buf:
        store.upsert_etf_shares(pd.DataFrame(rows_buf))
        inserted += len(rows_buf)
    logger.info("SSE ETF share backfill complete: %d rows inserted across %d missing dates", inserted, len(missing_dates))
    return inserted
