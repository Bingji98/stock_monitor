"""Live 3.5Y monetary corridor (DR007, PBOC policy anchor, 1Y AAA NCD), PBOC OMO/Outright/MLF net flows & CNH HIBOR."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import json
import logging
from pathlib import Path
import re
import time
from typing import Any, Sequence

import httpx
import numpy as np
import pandas as pd

from stock_monitor.data.calendar import next_cn_trading_day
from stock_monitor.data.sqlite_store import SQLiteStore

logger = logging.getLogger(__name__)

# Authoritative PBOC primary short-term policy rate anchor timeline (%).
# - Prior to 2026-11-02: 7-day OMO reverse repo rate (elevated to sole primary anchor on 2024-07-22).
# - Effective 2026-11-02: PBOC switched primary short-term policy rate to Overnight Reverse Repo (1.25%).
PBOC_POLICY_RATE_SCHEDULE: tuple[tuple[str, float, str], ...] = (
    ("2020-03-30", 2.20, "OMO_7D"),
    ("2022-01-17", 2.10, "OMO_7D"),
    ("2022-08-15", 2.00, "OMO_7D"),
    ("2023-06-13", 1.90, "OMO_7D"),
    ("2023-08-15", 1.80, "OMO_7D"),
    ("2024-07-22", 1.70, "OMO_7D"),
    ("2024-09-27", 1.50, "OMO_7D"),
    ("2025-05-08", 1.40, "OMO_7D"),
    ("2026-11-02", 1.25, "OMO_ON"),
)

_CNH_HIBOR_IDS: dict[str, str] = {
    "001": "CNH_HIBOR_ON",
    "101": "CNH_HIBOR_1W",
    "203": "CNH_HIBOR_3M",
}


def build_pboc_policy_rate_series(
    dates: pd.DatetimeIndex,
    *,
    live_observations: dict[str, float] | None = None,
) -> pd.Series:
    """Build strictly causal daily PBOC primary policy rate step series with optional live overrides."""
    if len(dates) == 0:
        return pd.Series(dtype=float)
    idx = pd.DatetimeIndex(dates).sort_values()
    sched = sorted((pd.Timestamp(dt), float(val)) for dt, val, _ in PBOC_POLICY_RATE_SCHEDULE)
    if live_observations:
        for dt_s, rate in sorted(live_observations.items()):
            ts = pd.Timestamp(dt_s)
            if 0.1 <= float(rate) <= 10.0:
                sched.append((ts, float(rate)))
        sched.sort(key=lambda x: x[0])

    out = np.full(len(idx), np.nan, dtype=float)
    cur_rate = sched[0][1]
    s_pos = 0
    for i, dt in enumerate(idx):
        while s_pos < len(sched) and sched[s_pos][0] <= dt:
            cur_rate = sched[s_pos][1]
            s_pos += 1
        out[i] = cur_rate
    return pd.Series(out, index=idx, dtype=float)


def _deduplicate_pboc_ops(ops: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate PBOC operations by (trade_date, tool, tenor_days), preventing cross-channel double-counting."""
    merged: dict[tuple[str, str, int], dict[str, Any]] = {}
    for op in ops:
        tool = str(op.get("tool", "")).lower()
        if tool not in {"omo", "outright", "mlf"}:
            continue
        try:
            td = str(op["trade_date"])[:10]
            amt = float(op["amount_yi"])
            tenor = int(op.get("tenor_days", 7))
        except (KeyError, TypeError, ValueError):
            continue
        if len(td) != 10 or amt <= 0.0:
            continue
        key = (td, tool, tenor)
        prev = merged.get(key)
        if prev is None or amt > float(prev["amount_yi"]) or (op.get("maturity_date") and not prev.get("maturity_date")):
            entry: dict[str, Any] = {"trade_date": td, "tool": tool, "amount_yi": amt, "tenor_days": tenor}
            if op.get("maturity_date"):
                entry["maturity_date"] = str(op["maturity_date"])[:10]
            merged[key] = entry
    return sorted(merged.values(), key=lambda x: (x["trade_date"], x["tool"], x["tenor_days"]))


def compute_pboc_daily_net_flows(
    ops: Sequence[dict[str, Any]],
    calendar_dates: pd.DatetimeIndex,
) -> pd.DataFrame:
    """Compute causal daily PBOC net liquidity (injection - scheduled maturities) in 100M RMB (Yi)."""
    idx = pd.DatetimeIndex(calendar_dates).sort_values().unique()
    cols = ("omo_net_yi", "outright_net_yi", "mlf_net_yi", "total_net_yi")
    if len(idx) == 0:
        return pd.DataFrame(columns=list(cols), dtype=float)

    df = pd.DataFrame(0.0, index=idx, columns=list(cols), dtype=float)
    tool_col = {"omo": "omo_net_yi", "outright": "outright_net_yi", "mlf": "mlf_net_yi"}
    first_dt = idx[0]
    n_dates = len(idx)

    for op in _deduplicate_pboc_ops(ops):
        col = tool_col[op["tool"]]
        c_loc = df.columns.get_loc(col)
        dt = pd.Timestamp(op["trade_date"])
        amt = float(op["amount_yi"])
        tenor = int(op["tenor_days"])

        if dt >= first_dt:
            inj_pos = int(idx.searchsorted(dt, side="left"))
            if inj_pos < n_dates:
                df.iloc[inj_pos, c_loc] += amt

        if op.get("maturity_date"):
            mat_raw = pd.Timestamp(str(op["maturity_date"]))
        elif op["tool"] == "mlf" or tenor >= 360:
            mat_raw = dt + pd.DateOffset(years=1)
        else:
            mat_raw = dt + pd.Timedelta(days=max(tenor, 1))
        mat_target = pd.Timestamp(next_cn_trading_day(mat_raw.date()))
        mat_pos = int(idx.searchsorted(mat_target, side="left")) if mat_target >= first_dt else -1

        if 0 <= mat_pos < n_dates:
            df.iloc[mat_pos, c_loc] -= amt

    df["total_net_yi"] = df["omo_net_yi"] + df["outright_net_yi"] + df["mlf_net_yi"]
    return df


def _extract_zoom_html(html: str) -> str:
    m = re.search(r'id=["\']zoom["\'][^>]*>(.*?)</div>', html, re.S | re.I)
    return m.group(1) if m else html


def _parse_pboc_announcement(text: str, default_tool: str) -> tuple[list[dict[str, Any]], float | None]:
    """Extract (operations, primary_policy_rate) from official PBOC OMO / Outright Repo / MLF announcements."""
    body_html = _extract_zoom_html(text)
    clean = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body_html)).strip()
    m_dt = re.search(r"(20\d{2})年(\d{1,2})月(\d{1,2})日", clean)
    if not m_dt:
        # Monthly Outright Repo summaries (e.g. "2024年10月...开展了5000亿元买断式逆回购")
        m_ym = re.search(r"(20\d{2})年(\d{1,2})月", clean)
        if not m_ym or "买断式逆回购" not in clean:
            return [], None
        ym_end = pd.Timestamp(f"{int(m_ym.group(1)):04d}-{int(m_ym.group(2)):02d}-01") + pd.offsets.BMonthEnd(0)
        td = ym_end.strftime("%Y-%m-%d")
    else:
        td = f"{int(m_dt.group(1)):04d}-{int(m_dt.group(2)):02d}-{int(m_dt.group(3)):02d}"

    # Channel 'outright' (5492845): STRICTLY parse Outright Reverse Repo only (never 7D OMO tender notices!)
    if default_tool == "outright":
        if "买断式逆回购" not in clean:
            return [], None
        ops_or: list[dict[str, Any]] = []
        m_mat = re.search(r"到期日为\s*(20\d{2})年(\d{1,2})月(\d{1,2})日", clean)
        mat_str = f"{int(m_mat.group(1)):04d}-{int(m_mat.group(2)):02d}-{int(m_mat.group(3)):02d}" if m_mat else None
        _m_days = lambda m_num: {3: 91, 6: 182}.get(m_num, m_num * 30)
        for tr_html in re.findall(r"<tr[^>]*>(.*?)</tr>", body_html, re.S | re.I):
            cells = [re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", c)) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr_html, re.S | re.I)]
            if len(cells) < 2:
                continue
            m_tc = re.search(r"（(\d+)天）|^(\d+)天$|^(\d+)个月", cells[0])
            if not m_tc:
                continue
            t_days = int(m_tc.group(1) or m_tc.group(2)) if (m_tc.group(1) or m_tc.group(2)) else _m_days(int(m_tc.group(3)))
            for c_val in cells[1:]:
                m_amt = re.match(r"^(\d+(?:\.\d+)?)(?:亿元?)?$", c_val)
                if m_amt and float(m_amt.group(1)) >= 50.0:
                    item_t: dict[str, Any] = {"trade_date": td, "tool": "outright", "amount_yi": float(m_amt.group(1)), "tenor_days": t_days}
                    if mat_str:
                        item_t["maturity_date"] = mat_str
                    ops_or.append(item_t)
                    break
        if not ops_or:
            for m_tf in re.finditer(r"(\d+)\s*个月\s*(?:（(\d+)\s*天）)?\s*(\d+(?:\.\d+)?)\s*亿元", clean):
                t_days = int(m_tf.group(2)) if m_tf.group(2) else _m_days(int(m_tf.group(1)))
                item_tf: dict[str, Any] = {"trade_date": td, "tool": "outright", "amount_yi": float(m_tf.group(3)), "tenor_days": t_days}
                if mat_str:
                    item_tf["maturity_date"] = mat_str
                ops_or.append(item_tf)
        if not ops_or:
            for m_row in re.finditer(
                r"(\d+(?:\.\d+)?)\s*亿元[^。]{0,42}?(?:(\d+)\s*个月\s*(?:（(\d+)\s*天）)?|（(\d+)\s*天）)",
                clean,
            ):
                amt = float(m_row.group(1))
                d_exp = m_row.group(3) or m_row.group(4)
                t_days = int(d_exp) if d_exp else _m_days(int(m_row.group(2)))
                item = {"trade_date": td, "tool": "outright", "amount_yi": amt, "tenor_days": t_days}
                if mat_str:
                    item["maturity_date"] = mat_str
                ops_or.append(item)
        if not ops_or:
            m_fb = re.search(r"(?:开展|开展了)\s*(\d+(?:\.\d+)?)\s*亿元买断式逆回购|买断式逆回购[^。]{0,30}?(\d+(?:\.\d+)?)\s*亿元", clean)
            if m_fb:
                amt = float(m_fb.group(1) or m_fb.group(2))
                m_td = re.search(r"（(\d+)\s*天）|(\d+)\s*个月", clean)
                t_days = int(m_td.group(1)) if (m_td and m_td.group(1)) else (_m_days(int(m_td.group(2))) if (m_td and m_td.group(2)) else 91)
                item = {"trade_date": td, "tool": "outright", "amount_yi": amt, "tenor_days": t_days}
                if mat_str:
                    item["maturity_date"] = mat_str
                ops_or.append(item)
        return ops_or, None

    # Channel 'mlf' (125873): Mid-term Lending Facility
    if default_tool == "mlf":
        if "中期借贷便利" not in clean and "MLF" not in clean:
            return [], None
        m_mlf = re.search(
            r"(\d+(?:\.\d+)?)\s*亿元[^。，、和及；\d]{0,16}(?:中期借贷便利|MLF)|(?:中期借贷便利|MLF)[^。，、；\d]{0,20}?(\d+(?:\.\d+)?)\s*亿元",
            clean,
        )
        if m_mlf:
            return [{"trade_date": td, "tool": "mlf", "amount_yi": float(m_mlf.group(1) or m_mlf.group(2)), "tenor_days": 365}], None
        return [], None

    # Channel 'omo' (125475): Daily Open Market Transaction Announcements (tables + prose fallback)
    ops: list[dict[str, Any]] = []
    policy_rate: float | None = None

    # Parse HTML <tr> rows first (handles 2022-2024 multi-tenor tables, pre-2025 MLF tables, and 2024-2026 fixed-rate tables)
    for tr_html in re.findall(r"<tr[^>]*>(.*?)</tr>", body_html, re.S | re.I):
        cells = [re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", c)) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr_html, re.S | re.I)]
        if len(cells) < 2:
            continue
        tenor_cell = cells[0]
        yi_vals: list[float] = []
        rate_val: float | None = None
        for cell in cells[1:]:
            m_yi = re.match(r"^(\d+(?:\.\d+)?)亿元?$", cell)
            if m_yi:
                yi_vals.append(float(m_yi.group(1)))
            m_rt = re.match(r"^(\d+\.\d+)%$", cell)
            if m_rt:
                rate_val = float(m_rt.group(1))
        if not yi_vals:
            continue
        # Last 亿元 column is always the executed/winning bid amount (中标量)
        won_yi = yi_vals[-1]
        if tenor_cell == "隔夜":
            ops.append({"trade_date": td, "tool": "omo", "amount_yi": won_yi, "tenor_days": 1})
            if rate_val is not None and td >= "2026-11-02":
                policy_rate = rate_val
        elif re.match(r"^\d+天期?$", tenor_cell):
            d_num = int(re.findall(r"\d+", tenor_cell)[0])
            ops.append({"trade_date": td, "tool": "omo", "amount_yi": won_yi, "tenor_days": d_num})
            if d_num == 7 and rate_val is not None and td < "2026-11-02":
                policy_rate = rate_val
        elif tenor_cell in {"1年", "1年期", "365天", "12个月"}:
            ops.append({"trade_date": td, "tool": "mlf", "amount_yi": won_yi, "tenor_days": 365})

    if not any(o["tool"] == "omo" for o in ops):
        m_on = re.search(r"(\d+(?:\.\d+)?)\s*亿元[^。]{0,20}隔夜逆回购", clean)
        if m_on:
            ops.append({"trade_date": td, "tool": "omo", "amount_yi": float(m_on.group(1)), "tenor_days": 1})
            m_r = re.search(r"隔夜\s+(\d+)\s*\.\s*(\d+)\s*%", clean)
            if m_r and td >= "2026-11-02":
                policy_rate = float(f"{m_r.group(1)}.{m_r.group(2)}")
        for m_d in re.finditer(r"(\d+(?:\.\d+)?)\s*亿元[^。]{0,18}?(\d+)\s*天期?逆回购", clean):
            ops.append({"trade_date": td, "tool": "omo", "amount_yi": float(m_d.group(1)), "tenor_days": int(m_d.group(2))})
            if int(m_d.group(2)) == 7 and policy_rate is None and td < "2026-11-02":
                m_r7 = re.search(r"7\s*天\s+(?:\d+\s*亿元\s+)?(\d+)\s*\.\s*(\d+)\s*%", clean)
                if m_r7:
                    policy_rate = float(f"{m_r7.group(1)}.{m_r7.group(2)}")
    if not any(o["tool"] == "mlf" for o in ops) and ("中期借贷便利" in clean or "MLF" in clean):
        m_mlf = re.search(r"(\d+(?:\.\d+)?)\s*亿元[^。，、和及；\d]{0,16}(?:中期借贷便利|MLF)", clean)
        if m_mlf:
            ops.append({"trade_date": td, "tool": "mlf", "amount_yi": float(m_mlf.group(1)), "tenor_days": 365})

    return ops, policy_rate


class LiveMonetarySyncMixin:
    """Mixin fetching 3.5Y DR007, 1Y AAA NCD, PBOC Policy Rate, PBOC OMO/Outright/MLF net flows & CNH HIBOR."""

    def _fetch_fdr007_backfill(self, client: httpx.Client, start_s: str, end_s: str) -> pd.DataFrame:
        """Fetch historical CFETS FDR007 (Depository 7D Repo Fixing) for a <=31-day window via POST."""
        url = (
            "https://www.chinamoney.com.cn/ags/ms/cm-u-bk-currency/FrrHis?"
            f"lang=CN&startDate={start_s}&endDate={end_s}&pageNum=1&pageSize=50"
        )
        headers = {"Referer": "https://www.chinamoney.com.cn/", "User-Agent": "Mozilla/5.0"}
        rows: list[dict[str, Any]] = []
        last_exc: Exception | None = None
        for _ in range(2):
            try:
                rj = client.post(url, headers=headers).json()
                for rec in rj.get("records") or []:
                    fmap = rec.get("frValueMap") or {}
                    dt_s = str(fmap.get("date") or rec.get("lfiProducDate") or "")[:10]
                    raw_v = fmap.get("FDR007")
                    try:
                        val = float(raw_v)
                    except (TypeError, ValueError):
                        continue
                    if len(dt_s) == 10 and 0.05 <= val <= 15.0:
                        rows.append({"series_id": "DR007", "calendar": "SSE", "trade_date": dt_s, "value": val})
                last_exc = None
                break
            except Exception as exc:
                last_exc = exc
        if last_exc is not None:
            logger.warning("CFETS FrrHis (%s..%s) failed: %s", start_s, end_s, last_exc)
        return pd.DataFrame(rows)

    def _fetch_dr007_series(self, client: httpx.Client, *, full_3y_until: str | None = None) -> pd.DataFrame:
        """Fetch CFETS DR007 (with automatic 3.6Y FDR007 historical backfill when full_3y_until is set)."""
        frames: list[pd.DataFrame] = []
        is_mocked_get = "_get_with_retry" in self.__dict__ and isinstance(client, httpx.Client)
        if full_3y_until and client is not None and hasattr(client, "post") and not is_mocked_get:
            end_dt = date.fromisoformat(full_3y_until[:10])
            windows: list[tuple[str, str]] = []
            cur_end = end_dt
            cal_span = 1900 if getattr(self, "lookback_bars", 1350) >= 1200 else 1330
            floor_dt = end_dt - timedelta(days=cal_span)
            while cur_end >= floor_dt:
                cur_start = max(floor_dt, cur_end - timedelta(days=29))
                windows.append((cur_start.strftime("%Y-%m-%d"), cur_end.strftime("%Y-%m-%d")))
                cur_end = cur_start - timedelta(days=1)
            with ThreadPoolExecutor(max_workers=8) as pool:
                for df_chunk in pool.map(lambda w: self._fetch_fdr007_backfill(client, w[0], w[1]), windows):
                    if not df_chunk.empty:
                        frames.append(df_chunk)

        rows: list[dict[str, Any]] = []
        try:
            txt = self._get_with_retry(
                client,
                "https://www.chinamoney.com.cn/r/cms/www/chinamoney/data/currency/prr-chrt.csv",
                retries=2,
            ).text
            for line in txt.splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 8 and len(parts[0]) == 10 and parts[7]:
                    try:
                        val = float(parts[7])
                        if 0.05 <= val <= 15.0:
                            rows.append({"series_id": "DR007", "calendar": "SSE", "trade_date": parts[0], "value": val})
                    except ValueError:
                        continue
        except Exception as exc:
            logger.warning("CFETS DR007 prr-chrt fetch failed: %s", exc)
        if rows:
            frames.append(pd.DataFrame(rows))
        if not frames:
            return pd.DataFrame()
        return pd.concat(frames, ignore_index=True).drop_duplicates(subset=["trade_date"], keep="last")

    def _fetch_chinabond_aaa_1y_backfill(self, client: httpx.Client, start_s: str, end_s: str) -> pd.DataFrame:
        """Fetch ChinaBond 1Y AAA Commercial Bank / NCD curve (`syyhsylqx`, <=365d span per POST)."""
        url = "https://yield.chinabond.com.cn/cbweb-pbc-web/pbc/historyQuery"
        rows: list[dict[str, Any]] = []
        last_exc: Exception | None = None
        for _ in range(2):
            try:
                resp = client.post(
                    url,
                    params={"startDate": start_s, "endDate": end_s, "gjqx": "0", "qxId": "syyhsylqx", "locale": "zh_CN"},
                )
                for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", resp.text, re.S | re.I):
                    tds = [re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", td)) for td in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S | re.I)]
                    if len(tds) >= 5 and re.match(r"^20\d{2}-\d{2}-\d{2}$", tds[1]):
                        try:
                            val = float(tds[4])
                        except ValueError:
                            continue
                        if 0.1 <= val <= 15.0:
                            rows.append({"series_id": "NCD_1Y_AAA", "calendar": "SSE", "trade_date": tds[1], "value": val})
                last_exc = None
                break
            except Exception as exc:
                last_exc = exc
        if last_exc is not None:
            logger.warning("ChinaBond AAA 1Y (%s..%s) failed: %s", start_s, end_s, last_exc)
        return pd.DataFrame(rows)

    def _fetch_ncd_1y_aaa(
        self,
        client: httpx.Client,
        latest_date: str,
        lookback_days: int = 50,
        *,
        full_3y_backfill: bool = False,
    ) -> pd.DataFrame:
        """Fetch 1Y AAA NCD yield (3.6Y ChinaBond AAA 1Y backfill + latest CFETS CYCC41B overlay)."""
        end_dt = date.fromisoformat(latest_date[:10])
        frames: list[pd.DataFrame] = []
        is_mocked_get = "_get_with_retry" in self.__dict__ and isinstance(client, httpx.Client)
        if full_3y_backfill and client is not None and hasattr(client, "post") and not is_mocked_get:
            spans: list[tuple[str, str]] = []
            c_end = end_dt
            n_yr = 6 if getattr(self, "lookback_bars", 1350) >= 1200 else 4
            for _ in range(n_yr):
                c_start = c_end - timedelta(days=355)
                spans.append((c_start.strftime("%Y-%m-%d"), c_end.strftime("%Y-%m-%d")))
                c_end = c_start - timedelta(days=1)
            with ThreadPoolExecutor(max_workers=4) as pool:
                for df_cb in pool.map(lambda s: self._fetch_chinabond_aaa_1y_backfill(client, s[0], s[1]), spans):
                    if not df_cb.empty:
                        frames.append(df_cb)

        cm_headers = {"Referer": "https://www.chinamoney.com.cn/", "User-Agent": "Mozilla/5.0"}
        rows: list[dict[str, Any]] = []
        chunk_days = 25
        n_chunks = max(1, min(3, (lookback_days + chunk_days - 1) // chunk_days))
        for ci in range(n_chunks):
            c_end = end_dt - timedelta(days=ci * chunk_days)
            c_start = c_end - timedelta(days=chunk_days - 1)
            for pg in range(1, 6):
                url = (
                    "https://www.chinamoney.com.cn/ags/ms/cm-u-bk-currency/ClsYldCurvHis?"
                    f"lang=CN&reference=1&bondType=CYCC41B&startDate={c_start.strftime('%Y-%m-%d')}"
                    f"&endDate={c_end.strftime('%Y-%m-%d')}&termId=1&pageNum={pg}&pageSize=50"
                )
                try:
                    if client is not None and hasattr(client, "get") and not is_mocked_get:
                        resp = client.get(url, headers=cm_headers)
                    else:
                        resp = self._get_with_retry(client, url, retries=2)
                    rj = resp.json()
                except Exception:
                    break
                recs = rj.get("records") or []
                for rec in recs:
                    if str(rec.get("yearTermStr", "")).strip() not in {"1.0", "1", "1.00"}:
                        continue
                    dt_s = str(rec.get("newDateValueCN") or "")[:10]
                    try:
                        val = float(rec.get("maturityYieldStr"))
                    except (TypeError, ValueError):
                        continue
                    if len(dt_s) == 10 and 0.1 <= val <= 15.0:
                        rows.append({"series_id": "NCD_1Y_AAA", "calendar": "SSE", "trade_date": dt_s, "value": val})
                if len(recs) < 50:
                    break
        if rows:
            frames.append(pd.DataFrame(rows))
        if not frames:
            return pd.DataFrame()
        return pd.concat(frames, ignore_index=True).drop_duplicates(subset=["trade_date"], keep="last")

    def _fetch_cnh_hibor(self, client: httpx.Client, *, pages: int = 6) -> pd.DataFrame:
        """Fetch Hong Kong CNH HIBOR (O/N, 1W, 3M) filtered strictly to target tenors (~4Y in 6 pages)."""
        rows: list[dict[str, Any]] = []
        for pg in range(1, pages + 1):
            url = (
                "https://datacenter-web.eastmoney.com/api/data/v1/get?"
                "reportName=RPT_IMP_INTRESTRATEN&columns=REPORT_DATE,IR_RATE,INDICATOR_ID"
                "&filter=(MARKET_CODE%3D%22005%22)(CURRENCY_CODE%3D%22CNH%22)"
                "(INDICATOR_ID%20in%20(%22001%22,%22101%22,%22203%22))"
                f"&pageNumber={pg}&pageSize=500&sortTypes=-1&sortColumns=REPORT_DATE"
            )
            try:
                rj = self._get_with_retry(client, url, retries=2).json()
                batch = ((rj.get("result") or {}).get("data")) or []
            except Exception as exc:
                logger.warning("CNH HIBOR page %d failed: %s", pg, exc)
                break
            for rec in batch:
                sid = _CNH_HIBOR_IDS.get(str(rec.get("INDICATOR_ID", "")).strip())
                if not sid:
                    continue
                dt_s = str(rec.get("REPORT_DATE") or "")[:10]
                try:
                    val = float(rec.get("IR_RATE"))
                except (TypeError, ValueError):
                    continue
                if len(dt_s) == 10 and 0.0 <= val <= 50.0:
                    rows.append({"series_id": sid, "calendar": "HKEX", "trade_date": dt_s, "value": val})
            if len(batch) < 500:
                break
        return pd.DataFrame(rows)

    def _fetch_pboc_omo_operations(
        self,
        client: httpx.Client,
        *,
        full_3y_backfill: bool = False,
        skip_urls: set[str] | None = None,
        fetched_urls: set[str] | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, float]]:
        """Fetch official PBOC OMO (125475), Outright Repo (5492845) & MLF (125873) over HTTPS."""
        omo_base = "https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/125475"
        or_base = "https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/5492845"
        mlf_base = "https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125437/125446/125873"

        list_pages: list[tuple[str, str]] = [
            ("outright", f"{or_base}/index.html"),
            ("mlf", f"{mlf_base}/index.html"),
            ("omo", f"{omo_base}/index.html"),
        ]
        if full_3y_backfill:
            for p in (2, 3):
                list_pages.append(("outright", f"{or_base}/b0da893b-{p}.html"))
            for p in range(2, 9):
                list_pages.append(("mlf", f"{mlf_base}/17099-{p}.html"))
            for p in range(2, 53):
                list_pages.append(("omo", f"{omo_base}/17081-{p}.html"))

        def _pull_list(item: tuple[str, str]) -> list[tuple[str, str]]:
            tool, l_url = item
            ch_path = "/" + l_url.split("pbc.gov.cn/", 1)[1].rsplit("/", 1)[0] if "pbc.gov.cn/" in l_url else ""
            try:
                html = self._get_with_retry(client, l_url, retries=2).text
                pat = rf'href=["\']({re.escape(ch_path)}/[^/"\']+/index\.html)["\']' if ch_path else r'href=["\'](/zhengcehuobisi/[^"\']+/\d+/index\.html)["\']'
                rels = list(dict.fromkeys(re.findall(pat, html)))
                if not rels:
                    rels = list(dict.fromkeys(re.findall(r'href=["\'](/zhengcehuobisi/[^"\']+/\d+/index\.html)["\']', html)))
                return [(tool, f"https://www.pbc.gov.cn{r}") for r in rels]
            except Exception as exc:
                logger.warning("PBOC list fetch failed (%s): %s", l_url, exc)
                return []

        targets: list[tuple[str, str]] = []
        seen_urls: set[str] = set(skip_urls or ())
        with ThreadPoolExecutor(max_workers=5) as pool:
            for batch_t in pool.map(_pull_list, list_pages):
                for tool, doc_u in batch_t:
                    if doc_u not in seen_urls:
                        seen_urls.add(doc_u)
                        targets.append((tool, doc_u))

        ops: list[dict[str, Any]] = []
        live_rates: dict[str, float] = {}
        if targets:
            is_mocked_get = "_get_with_retry" in self.__dict__ and isinstance(client, httpx.Client)
            use_rotating_pool = full_3y_backfill and isinstance(client, httpx.Client) and len(targets) > 100 and not is_mocked_get
            chunk_sz = 120 if use_rotating_pool else len(targets)
            workers = 3 if full_3y_backfill else 8

            def _fetch_one(cl_obj: httpx.Client, it: tuple[str, str]) -> tuple[str, bool, list[dict[str, Any]], float | None]:
                try:
                    resp = self._get_with_retry(cl_obj, it[1], retries=2)
                    txt = resp.text
                    d_ops, rt = _parse_pboc_announcement(txt, it[0])
                    is_valid = getattr(resp, "status_code", 200) == 200 and (
                        'id="zoom"' in txt or "id='zoom'" in txt or bool(d_ops)
                    )
                    return it[1], is_valid, d_ops, rt
                except Exception as exc:
                    logger.debug("PBOC doc fetch failed (%s): %s", it[1], exc)
                    return it[1], False, [], None

            for start_i in range(0, len(targets), chunk_sz):
                if use_rotating_pool and start_i > 0:
                    time.sleep(1.0)
                chunk = targets[start_i : start_i + chunk_sz]
                if use_rotating_pool:
                    with httpx.Client(timeout=8.0, follow_redirects=True, trust_env=False, headers=dict(client.headers)) as sub_cl:
                        with ThreadPoolExecutor(max_workers=workers) as pool:
                            res_iter = list(pool.map(lambda it: _fetch_one(sub_cl, it), chunk))
                else:
                    with ThreadPoolExecutor(max_workers=workers) as pool:
                        res_iter = list(pool.map(lambda it: _fetch_one(client, it), chunk))
                for u_str, ok_flag, doc_ops, rate in res_iter:
                    if ok_flag and fetched_urls is not None:
                        fetched_urls.add(u_str)
                    ops.extend(doc_ops)
                    if rate is not None and doc_ops:
                        live_rates[str(doc_ops[0]["trade_date"])] = rate
        return _deduplicate_pboc_ops(ops), live_rates

    def _ingest_monetary_and_hibor(
        self,
        client: httpx.Client,
        store: SQLiteStore,
        latest_date: str,
        sse_dates: pd.DatetimeIndex,
        lmt: int,
    ) -> None:
        """Ingest full 3.5Y DR007, PBOC Policy Rate, 1Y AAA NCD, PBOC net liquidity flows & CNH HIBOR."""
        ex_macro = store.read_macro_series(["DR007", "NCD_1Y_AAA", "CNH_HIBOR_1W", "PBOC_TOTAL_NET_YI"])
        cnt_by_sid = ex_macro.groupby("series_id").size().to_dict() if not ex_macro.empty else {}
        min_dt_by_sid = (
            ex_macro.assign(_d=pd.to_datetime(ex_macro["trade_date"]).dt.strftime("%Y-%m-%d")).groupby("series_id")["_d"].min().to_dict()
            if not ex_macro.empty
            else {}
        )

        is_5y = getattr(self, "lookback_bars", 1350) >= 1200
        min_cnt = 1150 if is_5y else 750
        min_cut = "2022-01-15" if is_5y else "2023-06-15"
        need_dr_3y = cnt_by_sid.get("DR007", 0) < min_cnt or min_dt_by_sid.get("DR007", "9999") > min_cut
        need_ncd_3y = cnt_by_sid.get("NCD_1Y_AAA", 0) < min_cnt or min_dt_by_sid.get("NCD_1Y_AAA", "9999") > min_cut
        need_hib_3y = cnt_by_sid.get("CNH_HIBOR_1W", 0) < min_cnt or min_dt_by_sid.get("CNH_HIBOR_1W", "9999") > min_cut

        ledger_path = Path(store.db_path).parent / "pboc_ops_ledger.json"
        cached_ops: list[dict[str, Any]] = []
        cached_rates: dict[str, float] = {}
        done_urls: set[str] = set()
        if ledger_path.exists():
            try:
                raw_ld = json.loads(ledger_path.read_text(encoding="utf-8"))
                if isinstance(raw_ld, dict):
                    cached_ops = list(raw_ld.get("ops") or [])
                    cached_rates = {str(k): float(v) for k, v in (raw_ld.get("policy_rates") or {}).items()}
                    done_urls = set(raw_ld.get("fetched_urls") or [])
                elif isinstance(raw_ld, list):
                    cached_ops = raw_ld
            except Exception:
                cached_ops = []
        omo_dts = [str(op["trade_date"]) for op in cached_ops if op.get("tool") == "omo"]
        mlf_dts = [str(op["trade_date"]) for op in cached_ops if op.get("tool") == "mlf"]
        or_dts = [str(op["trade_date"]) for op in cached_ops if op.get("tool") == "outright"]
        need_pboc_3y = (
            not omo_dts
            or min(omo_dts) > "2023-06-05"
            or len(omo_dts) < 820
            or len(done_urls) < 1050
            or not mlf_dts
            or min(mlf_dts) > "2023-07-01"
            or len(mlf_dts) < 38
            or not or_dts
            or min(or_dts) > "2024-11-05"
            or cnt_by_sid.get("PBOC_TOTAL_NET_YI", 0) < 750
        )

        ncd_lookback = 50 if (need_ncd_3y or lmt > 20) else max(8, int(lmt * 2) + 4)
        hib_pages = (10 if is_5y else 6) if need_hib_3y else (1 if lmt <= 40 else 2)
        new_fetched_urls: set[str] = set()
        with ThreadPoolExecutor(max_workers=4) as pool:
            f_dr = pool.submit(self._fetch_dr007_series, client, full_3y_until=latest_date if need_dr_3y else None)
            f_ncd = pool.submit(self._fetch_ncd_1y_aaa, client, latest_date, lookback_days=ncd_lookback, full_3y_backfill=need_ncd_3y)
            f_hib = pool.submit(self._fetch_cnh_hibor, client, pages=hib_pages)
            f_pboc = pool.submit(
                self._fetch_pboc_omo_operations,
                client,
                full_3y_backfill=need_pboc_3y,
                skip_urls=done_urls if done_urls else None,
                fetched_urls=new_fetched_urls,
            )
            dr_df = f_dr.result()
            ncd_df = f_ncd.result()
            hibor_df = f_hib.result()
            fresh_ops, fresh_rates = f_pboc.result()

        done_urls |= new_fetched_urls
        frames: list[pd.DataFrame] = [df for df in (dr_df, ncd_df, hibor_df) if not df.empty]
        all_ops = _deduplicate_pboc_ops([*cached_ops, *fresh_ops])
        merged_rates = {**cached_rates, **fresh_rates}
        if all_ops or merged_rates:
            try:
                ledger_payload = {"ops": all_ops, "policy_rates": merged_rates, "fetched_urls": sorted(done_urls)}
                ledger_path.write_text(json.dumps(ledger_payload, ensure_ascii=False), encoding="utf-8")
            except Exception:
                pass

        stored_idx = store.read_index_bars(["000300.SH"])
        full_sse_dates = (
            pd.DatetimeIndex(pd.to_datetime(stored_idx["trade_date"])).union(sse_dates).sort_values().unique()
            if not stored_idx.empty
            else pd.DatetimeIndex(sse_dates).sort_values().unique()
        )
        if len(full_sse_dates) > 0:
            pol_s = build_pboc_policy_rate_series(full_sse_dates, live_observations=merged_rates)
            frames.append(
                pd.DataFrame(
                    {
                        "series_id": "PBOC_POLICY_RATE",
                        "calendar": "SSE",
                        "trade_date": pol_s.index.strftime("%Y-%m-%d"),
                        "value": pol_s.to_numpy(),
                    }
                )
            )
            if all_ops:
                op_min_ts = pd.Timestamp(min(str(op["trade_date"])[:10] for op in all_ops))
                pboc_dates = full_sse_dates[full_sse_dates >= op_min_ts]
                net_df = compute_pboc_daily_net_flows(all_ops, pboc_dates)
                for col, sid in (
                    ("omo_net_yi", "PBOC_OMO_NET_YI"),
                    ("outright_net_yi", "PBOC_OUTRIGHT_NET_YI"),
                    ("mlf_net_yi", "PBOC_MLF_NET_YI"),
                    ("total_net_yi", "PBOC_TOTAL_NET_YI"),
                ):
                    frames.append(
                        pd.DataFrame(
                            {
                                "series_id": sid,
                                "calendar": "SSE",
                                "trade_date": net_df.index.strftime("%Y-%m-%d"),
                                "value": net_df[col].to_numpy(),
                            }
                        )
                    )
        if frames:
            store.upsert_macro_series(pd.concat(frames, ignore_index=True))
