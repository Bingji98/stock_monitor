"""Macro Treasury Yields, Offshore Indices, Dual-Listed A/H Premium, TMT Sectors & Broad ETF Shares sync mixin."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import re
from typing import Any

import httpx
import numpy as np
import pandas as pd

from stock_monitor.data.sources.live_breadth_backfill import _BROAD_ETF_SHARE_CODES
from stock_monitor.data.sources.live_calendar_policy import _CST
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.domain.constituent_panels import (
    DUAL_LISTED_AH_PAIRS,
    TMT_SECTOR_BREADTH_PANEL,
)
from stock_monitor.operators.breadth import compute_pct_above_ma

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

        # Strict non-overlapping partition of CSI All-Share TMT (sh000993 + sh000994) without artificial floor clipping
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

        if comm_k.empty and not media_k.empty:
            sec_series["Media"] = media_k.set_index("trade_date")["amount"].sort_index()
        elif not comm_k.empty:
            comm_tot = comm_k.set_index("trade_date")["amount"].sort_index()
            if not media_k.empty:
                raw_med = media_k.set_index("trade_date")["amount"].reindex(comm_tot.index).ffill().fillna(comm_tot * 0.28)
                med_s = np.minimum(raw_med, comm_tot * 0.85)
            else:
                med_s = comm_tot * 0.28
            sec_series["Media"] = med_s
            sec_series["Communications"] = (comm_tot - med_s).clip(lower=0.0)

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

        hstech_k = self._fetch_qq_kline(client, "hkHSTECH", lmt=lmt, market="hk")
        if not hstech_k.empty:
            frames.append(pd.DataFrame({"series_id": "HSTECH", "calendar": "HKEX", "trade_date": hstech_k["trade_date"], "value": hstech_k["close"]}))

        sox_k = self._fetch_qq_kline(client, "usSOXX.OQ", lmt=lmt, market="us")
        if not sox_k.empty:
            frames.append(pd.DataFrame({"series_id": "SOX", "calendar": "US", "trade_date": sox_k["trade_date"], "value": sox_k["close"]}))

        ndx_k = self._fetch_qq_kline(client, "usQQQ.OQ", lmt=lmt, market="us")
        if not ndx_k.empty:
            frames.append(pd.DataFrame({"series_id": "NDX", "calendar": "US", "trade_date": ndx_k["trade_date"], "value": ndx_k["close"]}))

        a50_k = self._fetch_sina_futures(client, "CHA50CFD", global_fut=True, lmt=lmt)
        if not a50_k.empty:
            frames.append(pd.DataFrame({"series_id": "A50", "calendar": "SGX", "trade_date": a50_k["trade_date"], "value": a50_k["close"]}))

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
