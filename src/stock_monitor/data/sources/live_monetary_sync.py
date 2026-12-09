"""Live monetary corridor (DR007, PBOC policy rate, 1Y AAA NCD), PBOC OMO/Outright/MLF net flows & CNH HIBOR sync."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import logging
import re
from typing import Any, Sequence

import httpx
import numpy as np
import pandas as pd

from stock_monitor.data.sqlite_store import SQLiteStore

logger = logging.getLogger(__name__)

# Authoritative PBOC primary short-term policy rate anchor timeline (%).
# - Prior to 2026-11-02: 7-day OMO reverse repo rate (elevated to sole primary anchor on 2024-07-22).
# - Effective 2026-11-02: PBOC switched primary short-term policy rate to Overnight Reverse Repo (1.25%).
PBOC_POLICY_RATE_SCHEDULE: tuple[tuple[str, float, str], ...] = (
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
    date_list = list(idx)

    for op in ops:
        col = tool_col.get(str(op.get("tool", "")).lower())
        if not col:
            continue
        try:
            dt = pd.Timestamp(str(op["trade_date"])[:10])
            amt = float(op["amount_yi"])
            tenor = int(op.get("tenor_days", 7))
        except (KeyError, TypeError, ValueError):
            continue
        if amt <= 0.0:
            continue

        # Injection lands on trade_date (or next trading day if announced on weekend)
        inj_pos = int(idx.searchsorted(dt, side="left"))
        if inj_pos < len(date_list):
            df.iloc[inj_pos, df.columns.get_loc(col)] += amt

        # Maturity: O/N matures on next trading session; multi-day tenors mature on first trading day >= dt + tenor
        if tenor <= 1:
            mat_pos = inj_pos + 1
        else:
            mat_target = dt + pd.Timedelta(days=tenor)
            mat_pos = int(idx.searchsorted(mat_target, side="left"))
        if mat_pos < len(date_list):
            df.iloc[mat_pos, df.columns.get_loc(col)] -= amt

    df["total_net_yi"] = df["omo_net_yi"] + df["outright_net_yi"] + df["mlf_net_yi"]
    return df


def _parse_pboc_announcement(text: str, default_tool: str) -> tuple[list[dict[str, Any]], float | None]:
    """Extract (operations, primary_policy_rate) from an official PBOC announcement body."""
    clean = re.sub(r"<[^>]+>", " ", text)
    clean = re.sub(r"\s+", " ", clean)
    m_dt = re.search(r"(20\d{2})年(\d{1,2})月(\d{1,2})日", clean)
    if not m_dt:
        return [], None
    td = f"{int(m_dt.group(1)):04d}-{int(m_dt.group(2)):02d}-{int(m_dt.group(3)):02d}"

    ops: list[dict[str, Any]] = []
    policy_rate: float | None = None

    # Pattern 1: Overnight reverse repo (post-2026-11-02 primary policy anchor)
    m_on = re.search(r"(\d+(?:\.\d+)?)\s*亿元[^。]{0,20}隔夜逆回购", clean)
    if m_on:
        ops.append({"trade_date": td, "tool": "omo", "amount_yi": float(m_on.group(1)), "tenor_days": 1})
        m_r = re.search(r"隔夜\s+(\d+)\s*\.\s*(\d+)\s*%", clean)
        if m_r:
            policy_rate = float(f"{m_r.group(1)}.{m_r.group(2)}")

    # Pattern 2: 7D / 14D / 28D pledged reverse repo
    for m_d in re.finditer(r"(\d+(?:\.\d+)?)\s*亿元[^。]{0,18}?(\d+)\s*天期?逆回购", clean):
        ops.append({"trade_date": td, "tool": "omo", "amount_yi": float(m_d.group(1)), "tenor_days": int(m_d.group(2))})
        if int(m_d.group(2)) == 7 and policy_rate is None and td < "2026-11-02":
            m_r7 = re.search(r"7天\s+(\d+)\s*\.\s*(\d+)\s*%", clean)
            if m_r7:
                policy_rate = float(f"{m_r7.group(1)}.{m_r7.group(2)}")

    # Pattern 3: Outright reverse repo (买断式逆回购, 3M=91d / 6M=182d)
    if "买断式逆回购" in clean or default_tool == "outright":
        for m_or in re.finditer(r"(\d+(?:\.\d+)?)\s*亿元[^。]{0,30}?(\d+)\s*个月", clean):
            months = int(m_or.group(2))
            ops.append({"trade_date": td, "tool": "outright", "amount_yi": float(m_or.group(1)), "tenor_days": months * 30})
        if not any(o["tool"] == "outright" for o in ops):
            m_or2 = re.search(r"买断式逆回购[^。]{0,30}?(\d+(?:\.\d+)?)\s*亿元", clean)
            if m_or2:
                ops.append({"trade_date": td, "tool": "outright", "amount_yi": float(m_or2.group(1)), "tenor_days": 91})

    # Pattern 4: MLF (中期借贷便利, 1Y=365d)
    if "中期借贷便利" in clean or "MLF" in clean or default_tool == "mlf":
        m_mlf = re.search(r"(\d+(?:\.\d+)?)\s*亿元[^。]{0,20}(?:中期借贷便利|MLF)", clean)
        if m_mlf:
            ops.append({"trade_date": td, "tool": "mlf", "amount_yi": float(m_mlf.group(1)), "tenor_days": 365})

    return ops, policy_rate


class LiveMonetarySyncMixin:
    """Mixin fetching DR007, 1Y AAA NCD, PBOC Policy Rate, PBOC OMO/Outright/MLF net flows & CNH HIBOR."""

    def _fetch_dr007_series(self, client: httpx.Client) -> pd.DataFrame:
        """Fetch official CFETS DR007 weighted average rate from ChinaMoney."""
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
            logger.warning("CFETS DR007 fetch failed: %s", exc)
        return pd.DataFrame(rows)

    def _fetch_ncd_1y_aaa(self, client: httpx.Client, latest_date: str, lookback_days: int = 120) -> pd.DataFrame:
        """Fetch official CFETS 1Y AAA Negotiable Certificate of Deposit (CYCC41B) yield in <=25d chunks."""
        end_dt = date.fromisoformat(latest_date[:10])
        cm_headers = {"Referer": "https://www.chinamoney.com.cn/", "User-Agent": "Mozilla/5.0"}
        rows: list[dict[str, Any]] = []
        chunk_days = 25
        n_chunks = max(1, min(6, (lookback_days + chunk_days - 1) // chunk_days))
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
                    if client is not None and hasattr(client, "get"):
                        resp = client.get(url, headers=cm_headers)
                    else:
                        resp = self._get_with_retry(client, url, retries=2)
                    rj = resp.json()
                except Exception as exc:
                    logger.warning("CFETS 1Y AAA NCD chunk %d page %d failed: %s", ci, pg, exc)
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
        if not rows:
            return pd.DataFrame()
        return pd.DataFrame(rows).drop_duplicates(subset=["trade_date"], keep="last")

    def _fetch_cnh_hibor(self, client: httpx.Client, *, pages: int = 3) -> pd.DataFrame:
        """Fetch Hong Kong CNH HIBOR (O/N, 1W, 3M) from Eastmoney official interbank feed."""
        rows: list[dict[str, Any]] = []
        for pg in range(1, pages + 1):
            url = (
                "https://datacenter-web.eastmoney.com/api/data/v1/get?"
                "reportName=RPT_IMP_INTRESTRATEN&columns=REPORT_DATE,IR_RATE,INDICATOR_ID"
                f"&filter=(MARKET_CODE%3D%22005%22)(CURRENCY_CODE%3D%22CNH%22)"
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
        max_omo_items: int = 25,
    ) -> tuple[list[dict[str, Any]], dict[str, float]]:
        """Fetch recent official PBOC OMO, Outright Reverse Repo & MLF announcements over HTTPS."""
        channels = (
            ("omo", "https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/125475/index.html", max_omo_items),
            ("outright", "https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/5492845/index.html", 8),
        )
        targets: list[tuple[str, str]] = []
        for tool, list_url, cap in channels:
            try:
                html = self._get_with_retry(client, list_url, retries=2).text
                links = re.findall(r'href=["\'](/zhengcehuobisi/[^"\']+/\d+/index\.html)["\']', html)
                seen: set[str] = set()
                for rel in links:
                    if rel not in seen:
                        seen.add(rel)
                        targets.append((tool, f"https://www.pbc.gov.cn{rel}"))
                    if len(seen) >= cap:
                        break
            except Exception as exc:
                logger.warning("PBOC %s index fetch failed: %s", tool, exc)

        ops: list[dict[str, Any]] = []
        live_rates: dict[str, float] = {}

        def _pull_doc(item: tuple[str, str]) -> tuple[list[dict[str, Any]], float | None]:
            tool, doc_url = item
            try:
                doc_html = self._get_with_retry(client, doc_url, retries=2).text
                return _parse_pboc_announcement(doc_html, tool)
            except Exception:
                return [], None

        if targets:
            with ThreadPoolExecutor(max_workers=6) as pool:
                for doc_ops, rate in pool.map(_pull_doc, targets):
                    ops.extend(doc_ops)
                    if rate is not None and doc_ops:
                        live_rates[str(doc_ops[0]["trade_date"])] = rate
        return ops, live_rates

    def _ingest_monetary_and_hibor(
        self,
        client: httpx.Client,
        store: SQLiteStore,
        latest_date: str,
        sse_dates: pd.DatetimeIndex,
        lmt: int,
    ) -> None:
        """Ingest DR007, PBOC Policy Rate, 1Y AAA NCD, PBOC net liquidity flows & CNH HIBOR."""
        frames: list[pd.DataFrame] = []
        dr_df = self._fetch_dr007_series(client)
        if not dr_df.empty:
            frames.append(dr_df)

        ncd_df = self._fetch_ncd_1y_aaa(client, latest_date, lookback_days=120 if lmt <= 60 else 420)
        if not ncd_df.empty:
            frames.append(ncd_df)

        hibor_df = self._fetch_cnh_hibor(client, pages=1 if lmt <= 40 else 4)
        if not hibor_df.empty:
            frames.append(hibor_df)

        ops, live_rates = self._fetch_pboc_omo_operations(client, max_omo_items=18 if lmt <= 40 else 30)
        if len(sse_dates) > 0:
            pol_s = build_pboc_policy_rate_series(sse_dates, live_observations=live_rates)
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
            if ops:
                net_df = compute_pboc_daily_net_flows(ops, sse_dates[-90:])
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
