"""Macro Treasury Yields, Offshore Indices, Dual-Listed A/H Premium, TMT Sectors & Broad ETF Shares sync mixin."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import logging
import re
from typing import Any

import httpx
import numpy as np
import pandas as pd

from stock_monitor.data.calendar import CST_TZ as _CST
from stock_monitor.data.sources.live_breadth_backfill import _BROAD_ETF_SHARE_CODES
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.domain.constituent_panels import (
    DUAL_LISTED_AH_PAIRS,
    TMT_SECTOR_BREADTH_PANEL,
)
from stock_monitor.operators.breadth import compute_pct_above_ma

logger = logging.getLogger(__name__)

_TMT_SECTOR_SAMPLE_MAP: dict[str, tuple[str, ...]] = TMT_SECTOR_BREADTH_PANEL
_DUAL_LISTED_AH_PAIRS: tuple[tuple[str, str], ...] = DUAL_LISTED_AH_PAIRS


class LiveMacroSectorSyncMixin:
    """Mixin handling Broad ETF share counts, TMT sector partitions, and Macro/Offshore/HSAHP series."""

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
        self._backfill_etf_shares_from_eastmoney(client, store)

    def _backfill_etf_shares_from_eastmoney(
        self,
        client: httpx.Client,
        store: SQLiteStore,
        min_rows: int = 5,
    ) -> None:
        """Backfill historical broad ETF share counts from Eastmoney when local history is cold/sparse."""
        existing = store.read_etf_shares()
        counts = existing.groupby("symbol").size().to_dict() if not existing.empty else {}
        sparse_syms = [sym for sym, _ in _BROAD_ETF_SHARE_CODES if counts.get(sym, 0) < min_rows]
        if not sparse_syms:
            return

        def _pull_etf_hist(sym: str) -> list[dict[str, Any]]:
            code = sym.split(".")[0]
            url = (
                "https://datacenter-web.eastmoney.com/api/data/v1/get?"
                f"reportName=RPT_FUND_SCALELIST&columns=TRADE_DATE,TOTAL_SHARE,CLOSE_PRICE"
                f"&filter=(SECURITY_CODE%3D%22{code}%22)&pageNumber=1&pageSize=180"
                f"&sortColumns=TRADE_DATE&sortTypes=-1"
            )
            try:
                rj = self._get_with_retry(client, url, retries=1).json()
                data = ((rj.get("result") or {}).get("data")) or []
            except Exception:
                return []
            out: list[dict[str, Any]] = []
            for rec in data:
                dt_raw = str(rec.get("TRADE_DATE") or "")[:10]
                if len(dt_raw) != 10:
                    continue
                try:
                    sh = float(rec.get("TOTAL_SHARE") or 0.0)
                    px = float(rec.get("CLOSE_PRICE") or 0.0)
                except (TypeError, ValueError):
                    continue
                if sh > 1e6 and px > 0.0:
                    out.append({"symbol": sym, "trade_date": dt_raw, "shares": sh, "close": px})
            return out

        hist_rows: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=min(4, len(sparse_syms))) as pool:
            for part in pool.map(_pull_etf_hist, sparse_syms):
                hist_rows.extend(part)
        if hist_rows:
            store.upsert_etf_shares(pd.DataFrame(hist_rows))

    def _fetch_cn_m1_m2_macro(self, client: httpx.Client) -> pd.DataFrame:
        """Fetch China monthly M1/M2 YoY & M1-M2 scissors from Eastmoney with strict causal publication lag."""
        url = (
            "https://datacenter-web.eastmoney.com/api/data/v1/get?"
            "reportName=RPT_ECONOMY_CURRENCY_SUPPLY&columns=REPORT_DATE,BASIC_CURRENCY_SAME,CURRENCY_SAME"
            "&pageNumber=1&pageSize=60&sortTypes=-1&sortColumns=REPORT_DATE"
        )
        try:
            rj = self._get_with_retry(client, url, retries=2).json()
            data = ((rj.get("result") or {}).get("data")) or []
        except Exception:
            return pd.DataFrame()
        out_rows: list[dict[str, Any]] = []
        for rec in data:
            raw_dt = str(rec.get("REPORT_DATE") or "")[:10]
            if len(raw_dt) != 10:
                continue
            try:
                m1 = float(rec.get("CURRENCY_SAME"))
                m2 = float(rec.get("BASIC_CURRENCY_SAME"))
            except (TypeError, ValueError):
                continue
            # PBOC releases month M currency supply around day 10-15 of month M+1: offset month-end + 15d for strict causality
            pub_ts = pd.Timestamp(raw_dt) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=15)
            pub_str = pub_ts.strftime("%Y-%m-%d")
            out_rows.append({"series_id": "CN_M1_YOY", "calendar": "SSE", "trade_date": pub_str, "value": m1})
            out_rows.append({"series_id": "CN_M2_YOY", "calendar": "SSE", "trade_date": pub_str, "value": m2})
            out_rows.append({"series_id": "CN_M1_M2_SPREAD", "calendar": "SSE", "trade_date": pub_str, "value": round(m1 - m2, 4)})
        return pd.DataFrame(out_rows)

    def _ingest_tmt_sectors(
        self,
        client: httpx.Client,
        store: SQLiteStore,
        tot_amt_s: pd.Series,
        lmt: int,
    ) -> None:
        tmt_codes = ("sz399811", "sh000993", "sh000994", "sz399971")
        with ThreadPoolExecutor(max_workers=4) as pool:
            elec_k, info_k, comm_k, media_k = list(
                pool.map(lambda c: self._fetch_qq_kline(client, c, lmt=lmt), tmt_codes)
            )

        is_inc = lmt < self.lookback_bars and not tot_amt_s.empty
        min_tmt_dt = (
            (date.fromisoformat(str(sorted(tot_amt_s.index)[0])[:10]) - timedelta(days=140)).isoformat()
            if is_inc
            else None
        )
        all_tmt_tickers = sorted({s for grp in _TMT_SECTOR_SAMPLE_MAP.values() for s in grp})
        eq_tmt = store.read_equity_bars(all_tmt_tickers, min_trade_date=min_tmt_dt)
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

        ex_sw = store.read_sw_sector_daily() if is_inc else pd.DataFrame()
        # Strict non-overlapping partition of CSI All-Share TMT (sh000993 + sh000994) without overwriting valid DB rows on transient sub-index timeouts
        sec_series: dict[str, pd.Series] = {}
        if not info_k.empty:
            info_s = info_k.set_index("trade_date")["amount"].sort_index()
            if not elec_k.empty:
                raw_elec = elec_k.set_index("trade_date")["amount"].reindex(info_s.index).ffill().fillna(info_s * 0.65)
                elec_s = np.minimum(raw_elec, info_s * 0.95)
                sec_series["Electronics"] = elec_s
                sec_series["Computers"] = (info_s - elec_s).clip(lower=0.0)
            elif ex_sw.empty:
                elec_s = info_s * 0.68
                sec_series["Electronics"] = elec_s
                sec_series["Computers"] = (info_s - elec_s).clip(lower=0.0)
        elif not elec_k.empty:
            sec_series["Electronics"] = elec_k.set_index("trade_date")["amount"].sort_index()

        if comm_k.empty and not media_k.empty:
            sec_series["Media"] = media_k.set_index("trade_date")["amount"].sort_index()
        elif not comm_k.empty:
            comm_tot = comm_k.set_index("trade_date")["amount"].sort_index()
            if not media_k.empty:
                raw_med = media_k.set_index("trade_date")["amount"].reindex(comm_tot.index).ffill().fillna(comm_tot * 0.28)
                med_s = np.minimum(raw_med, comm_tot * 0.85)
                sec_series["Media"] = med_s
                sec_series["Communications"] = (comm_tot - med_s).clip(lower=0.0)
            elif ex_sw.empty:
                med_s = comm_tot * 0.28
                sec_series["Media"] = med_s
                sec_series["Communications"] = (comm_tot - med_s).clip(lower=0.0)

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
        pg_size = 50 if lmt <= 40 else 500
        full_pages = 4 if self.lookback_bars >= 1200 else 3
        pages = 1 if lmt <= 40 else (2 if lmt < self.lookback_bars else full_pages)

        def _pull_treasury() -> list[dict[str, Any]]:
            rows: list[dict[str, Any]] = []
            for pn in range(1, pages + 1):
                try:
                    url = (
                        f"https://datacenter-web.eastmoney.com/api/data/v1/get?"
                        f"reportName=RPTA_WEB_TREASURYYIELD&columns=ALL&pageNumber={pn}&pageSize={pg_size}"
                        f"&sortTypes=-1&sortColumns=SOLAR_DATE"
                    )
                    rj = self._get_with_retry(client, url).json()
                    batch = ((rj.get("result") or {}).get("data")) or []
                    rows.extend(batch)
                    if len(batch) < pg_size:
                        break
                except Exception:
                    break
            return rows

        def _pull_fx() -> str:
            try:
                return self._get_with_retry(
                    client,
                    "https://vip.stock.finance.sina.com.cn/forex/api/jsonp.php/var%20_fx=/NewForexService.getDayKLine?symbol=fx_susdcnh",
                ).text
            except Exception as exc:
                logger.debug("USDCNH fetch failed: %s", exc)
                return ""

        a_syms = [a for a, _ in _DUAL_LISTED_AH_PAIRS]
        eq_a = store.read_equity_bars(a_syms)
        hk_lmt = max(int((lmt or self.lookback_bars) * 1.15) + 30, 45)

        def _pull_hk_pair(pair: tuple[str, str]) -> tuple[str, pd.Series]:
            a_s, hk_code = pair
            hk_df = self._fetch_qq_kline(client, hk_code, fqt="", lmt=hk_lmt, market="hk")
            return (a_s, pd.Series(dtype=float)) if hk_df.empty else (a_s, hk_df.set_index("trade_date")["close"].sort_index())

        with ThreadPoolExecutor(max_workers=10) as pool:
            f_tr = pool.submit(_pull_treasury)
            f_m1m2 = pool.submit(self._fetch_cn_m1_m2_macro, client)
            f_hst = pool.submit(self._fetch_qq_kline, client, "hkHSTECH", fqt="qfq", lmt=lmt, market="hk")
            f_sox = pool.submit(self._fetch_qq_kline, client, "usSOXX.OQ", fqt="qfq", lmt=lmt, market="us")
            f_ndx = pool.submit(self._fetch_qq_kline, client, "usQQQ.OQ", fqt="qfq", lmt=lmt, market="us")
            f_a50 = pool.submit(self._fetch_sina_futures, client, "CHA50CFD", global_fut=True, lmt=lmt)
            f_fx = pool.submit(_pull_fx)
            hk_futs = [pool.submit(_pull_hk_pair, p) for p in _DUAL_LISTED_AH_PAIRS] if not eq_a.empty else []

            t_rows = f_tr.result()
            m1m2_df = f_m1m2.result()
            hstech_k = f_hst.result()
            sox_k = f_sox.result()
            ndx_k = f_ndx.result()
            a50_k = f_a50.result()
            fx_txt = f_fx.result()
            hk_res = dict(f.result() for f in hk_futs)

        if t_rows:
            tdf = pd.DataFrame(t_rows)
            dts = pd.to_datetime(tdf["SOLAR_DATE"]).dt.strftime("%Y-%m-%d")
            for sid, cal, col in [("CN10Y", "SSE", "EMM00166466"), ("CN30Y", "SSE", "EMM00166469"), ("US10Y", "US", "EMG00001310")]:
                if col in tdf.columns:
                    frames.append(pd.DataFrame({"series_id": sid, "calendar": cal, "trade_date": dts, "value": pd.to_numeric(tdf[col], errors="coerce")}).dropna())
        if not m1m2_df.empty:
            frames.append(m1m2_df)
        if not hstech_k.empty:
            frames.append(pd.DataFrame({"series_id": "HSTECH", "calendar": "HKEX", "trade_date": hstech_k["trade_date"], "value": hstech_k["close"]}))
        if not sox_k.empty:
            frames.append(pd.DataFrame({"series_id": "SOX", "calendar": "US", "trade_date": sox_k["trade_date"], "value": sox_k["close"]}))
        if not ndx_k.empty:
            frames.append(pd.DataFrame({"series_id": "NDX", "calendar": "US", "trade_date": ndx_k["trade_date"], "value": ndx_k["close"]}))
        if not a50_k.empty:
            frames.append(pd.DataFrame({"series_id": "A50", "calendar": "SGX", "trade_date": a50_k["trade_date"], "value": a50_k["close"]}))

        cnh_s = pd.Series(dtype=float)
        fx_bars_n = max(int((lmt or self.lookback_bars) * 1.40) + 80, 45)
        m_fx = re.search(r'\("([^"]+)"\)', fx_txt) if fx_txt else None
        if m_fx:
            fx_rows = [seg.split(",") for seg in m_fx.group(1).split("|") if seg]
            fx_df = pd.DataFrame([{"trade_date": r[0], "value": float(r[4])} for r in fx_rows if len(r) >= 5]).iloc[-fx_bars_n:]
            cnh_s = fx_df.set_index("trade_date")["value"].sort_index()
            frames.append(pd.DataFrame({"series_id": "USDCNH", "calendar": "FX24", "trade_date": fx_df["trade_date"], "value": fx_df["value"]}))
        if cnh_s.empty:
            ex_fx = store.read_macro_series(["USDCNH"])
            if not ex_fx.empty:
                cnh_s = ex_fx.assign(dt=ex_fx["trade_date"].dt.strftime("%Y-%m-%d")).set_index("dt")["value"].sort_index()

        built_ah = False
        if not eq_a.empty:
            eq_a = eq_a.assign(dt=eq_a["trade_date"].dt.strftime("%Y-%m-%d"))
            a_piv = eq_a.pivot(index="dt", columns="symbol", values="close").sort_index()
            mv_piv = eq_a.pivot(index="dt", columns="symbol", values="free_float_mv").reindex(a_piv.index).ffill()
            if lmt < self.lookback_bars:
                a_piv = a_piv.iloc[-max(lmt, 1) :]
                mv_piv = mv_piv.reindex(a_piv.index)

            hk_cols = {a_s: s for a_s, s in hk_res.items() if not s.empty and a_s in a_piv.columns}
            if hk_cols:
                pair_keys = list(hk_cols.keys())
                hk_piv = pd.DataFrame(hk_cols).sort_index()
                union_hk_a = a_piv.index.union(hk_piv.index).sort_values()
                hk_on_a = hk_piv.reindex(union_hk_a).ffill().reindex(a_piv.index)
                if not cnh_s.empty:
                    union_fx = a_piv.index.union(cnh_s.index).sort_values()
                    fx_aligned = cnh_s.reindex(union_fx).ffill().reindex(a_piv.index)
                else:
                    fx_aligned = pd.Series(7.24, index=a_piv.index, dtype=float)
                hkdcny = (fx_aligned / 7.80).replace(0.0, np.nan)
                a_sub = a_piv[pair_keys]
                mv_sub = mv_piv[pair_keys].fillna(1.0)
                ratios = 100.0 * a_sub.div(hk_on_a.mul(hkdcny, axis=0))
                valid_pairs = a_sub.notna() & hk_on_a.notna() & (hk_on_a > 0.0) & ratios.notna()
                w_active = mv_sub.where(valid_pairs, 0.0)
                w_sum = w_active.sum(axis=1).replace(0.0, np.nan)
                ah_series = (ratios.where(valid_pairs, 0.0) * w_active).sum(axis=1) / w_sum
                ah_clean = ah_series.dropna().clip(lower=85.0, upper=220.0)
                if not ah_clean.empty:
                    frames.append(
                        pd.DataFrame(
                            {
                                "series_id": "HSAHP",
                                "calendar": "SSE",
                                "trade_date": ah_clean.index,
                                "value": ah_clean.to_numpy(),
                            }
                        )
                    )
                    built_ah = True

        if not built_ah:
            ah_k = self._fetch_qq_kline(client, "hkHSAHP", lmt=lmt, market="hk")
            if not ah_k.empty and (ah_k["close"] > 50.0).any():
                frames.append(
                    pd.DataFrame(
                        {
                            "series_id": "HSAHP",
                            "calendar": "HKEX",
                            "trade_date": ah_k["trade_date"],
                            "value": ah_k["close"],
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
