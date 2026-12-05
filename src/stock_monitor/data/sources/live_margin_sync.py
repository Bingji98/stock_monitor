"""Breadth, T+1 Market/Equity Margin, TMT Sector, Broad ETF Share & Macro/Offshore sync mixin."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import re
from typing import Any, Sequence

import httpx
import numpy as np
import pandas as pd

from stock_monitor.data.calendar import is_cn_trading_day
from stock_monitor.data.sources.live_breadth_backfill import (
    _BREADTH_SAMPLE_TICKERS,
    _BROAD_ETF_SHARE_CODES,
    _DIVIDEND_SAMPLE_TICKERS,
)
from stock_monitor.data.sources.live_calendar_policy import _CST, _ticker_to_qq_code
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.domain.constituent_panels import (
    DUAL_LISTED_AH_PAIRS,
    TMT_SECTOR_BREADTH_PANEL,
)
from stock_monitor.operators.breadth import compute_nh_nl_pct, compute_pct_above_ma
from stock_monitor.operators.microstructure import compute_mean_pairwise_corr

_TMT_SECTOR_SAMPLE_MAP: dict[str, tuple[str, ...]] = TMT_SECTOR_BREADTH_PANEL
_DUAL_LISTED_AH_PAIRS: tuple[tuple[str, str], ...] = DUAL_LISTED_AH_PAIRS


class LiveMarginSyncMixin:
    """Mixin handling macro/offshore series, TMT sectors, breadth persistence, and T+1 margin tables."""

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

        eq_div = store.read_equity_bars(list(_DIVIDEND_SAMPLE_TICKERS))
        if not eq_div.empty:
            eq_div["adj_close"] = eq_div["close"] * eq_div["adj_factor"]
            eq_div["trade_date_str"] = eq_div["trade_date"].dt.strftime("%Y-%m-%d")
            div_piv = eq_div.pivot(index="trade_date_str", columns="symbol", values="adj_close").sort_index()
            div_ma20_s = compute_pct_above_ma(div_piv, 20).ffill().fillna(55.0)
            div_ma60_s = compute_pct_above_ma(div_piv, 60).ffill().fillna(55.0)
        else:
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
        pareto_cols = ("top1_conc_pct", "top5_conc_pct", "top10_conc_pct", "bottom50_conc_pct")
        pareto_map = {col: pd.Series(np.nan, index=idx_dates, dtype=float) for col in pareto_cols}
        zt_hist = pd.Series(np.nan, index=idx_dates, dtype=float)
        dt_hist = pd.Series(np.nan, index=idx_dates, dtype=float)
        broken_hist = pd.Series(np.nan, index=idx_dates, dtype=float)
        prem_s = pd.Series(np.nan, index=idx_dates, dtype=float)
        src_s = pd.Series("sample_72", index=idx_dates, dtype=object)

        # Preserve previously recorded rows in SQLite across BOTH incremental and full syncs!
        sample_ma20 = ma20_s.copy()
        sample_ma60 = ma60_s.copy()
        sample_ma200 = ma200_s.copy()
        sample_nh60 = nh60_s.copy()
        sample_nh250 = nh250_s.copy()
        sample_pcorr = pcorr_s.copy()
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
                for col in pareto_cols:
                    if col in ex_df.columns:
                        pareto_map[col].loc[overlap] = ex_df.loc[overlap, col]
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
                        if "pairwise_corr" in ex_df.columns:
                            ex_pc = ex_df.loc[full_ov, "pairwise_corr"].astype(float)
                            valid_pc = ex_pc.dropna().index
                            if len(valid_pc) > 0:
                                pcorr_s.loc[valid_pc] = ex_pc.loc[valid_pc]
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
            if not existing_mb.empty and latest_date in ex_df.index:
                for col in pareto_cols:
                    if col in ex_df.columns and pd.notna(ex_df.loc[latest_date, col]):
                        pareto_map[col].loc[latest_date] = float(ex_df.loc[latest_date, col])
                if pd.notna(ex_df.loc[latest_date, "limit_up_count"]):
                    zt_hist.loc[latest_date] = float(ex_df.loc[latest_date, "limit_up_count"])
                if pd.notna(ex_df.loc[latest_date, "limit_down_count"]):
                    dt_hist.loc[latest_date] = float(ex_df.loc[latest_date, "limit_down_count"])
                if pd.notna(ex_df.loc[latest_date, "broken_limit_rate_pct"]):
                    broken_hist.loc[latest_date] = float(ex_df.loc[latest_date, "broken_limit_rate_pct"])
                if pd.notna(ex_df.loc[latest_date, "prev_limit_up_prem_pct"]):
                    prem_s.loc[latest_date] = float(ex_df.loc[latest_date, "prev_limit_up_prem_pct"])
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
            for col in pareto_cols:
                if live_metrics.get(col) is not None:
                    pareto_map[col].loc[latest_date] = float(live_metrics[col])
            if live_metrics.get("limit_up_count") is not None:
                zt_hist.loc[latest_date] = float(live_metrics["limit_up_count"])
            if live_metrics.get("limit_down_count") is not None:
                dt_hist.loc[latest_date] = float(live_metrics["limit_down_count"])
            if "broken_limit_rate_pct" in live_metrics:
                brk_v = live_metrics["broken_limit_rate_pct"]
                broken_hist.loc[latest_date] = float(brk_v) if brk_v is not None else np.nan
            if (
                not existing_mb.empty
                and "breadth_source" in ex_df.columns
                and latest_date in ex_df.index
                and str(ex_df.loc[latest_date, "breadth_source"]) == "full_all_a"
            ):
                ma20_s.loc[latest_date] = float(ex_df.loc[latest_date, "ma20_pct"])
                ma60_s.loc[latest_date] = float(ex_df.loc[latest_date, "ma60_pct"])
                ma200_s.loc[latest_date] = float(ex_df.loc[latest_date, "ma200_pct"])
                nh60_s.loc[latest_date] = float(ex_df.loc[latest_date, "nh60_nl60_pct"])
                nh250_s.loc[latest_date] = float(ex_df.loc[latest_date, "nh250_nl250_pct"])
                if "pairwise_corr" in ex_df.columns and pd.notna(ex_df.loc[latest_date, "pairwise_corr"]):
                    pcorr_s.loc[latest_date] = float(ex_df.loc[latest_date, "pairwise_corr"])
                src_s.loc[latest_date] = "full_all_a"
            else:
                if not existing_mb.empty and "breadth_source" in ex_df.columns:
                    prior_full = ex_df[
                        (ex_df.index < latest_date)
                        & ex_df["breadth_source"].isin(["full_all_a", "live_all_a"])
                    ]
                    if not prior_full.empty:
                        prev_dt = str(prior_full.index[-1])
                        has_prev_sample = prev_dt in sample_ma20.index
                        d_ma20 = float(sample_ma20.loc[latest_date] - sample_ma20.loc[prev_dt]) if has_prev_sample else 0.0
                        d_ma60 = float(sample_ma60.loc[latest_date] - sample_ma60.loc[prev_dt]) if has_prev_sample else 0.0
                        d_ma200 = float(sample_ma200.loc[latest_date] - sample_ma200.loc[prev_dt]) if has_prev_sample else 0.0
                        d_nh60 = float(sample_nh60.loc[latest_date] - sample_nh60.loc[prev_dt]) if has_prev_sample else 0.0
                        d_nh250 = float(sample_nh250.loc[latest_date] - sample_nh250.loc[prev_dt]) if has_prev_sample else 0.0
                        ma20_s.loc[latest_date] = float(np.clip(float(prior_full.loc[prev_dt, "ma20_pct"]) + d_ma20, 0.0, 100.0))
                        ma60_s.loc[latest_date] = float(np.clip(float(prior_full.loc[prev_dt, "ma60_pct"]) + d_ma60, 0.0, 100.0))
                        ma200_s.loc[latest_date] = float(np.clip(float(prior_full.loc[prev_dt, "ma200_pct"]) + d_ma200, 0.0, 100.0))
                        nh60_s.loc[latest_date] = float(np.clip(float(prior_full.loc[prev_dt, "nh60_nl60_pct"]) + d_nh60, -100.0, 100.0))
                        nh250_s.loc[latest_date] = float(np.clip(float(prior_full.loc[prev_dt, "nh250_nl250_pct"]) + d_nh250, -100.0, 100.0))
                        if "pairwise_corr" in prior_full.columns and pd.notna(prior_full.loc[prev_dt, "pairwise_corr"]):
                            d_pcorr = (
                                float(sample_pcorr.loc[latest_date] - sample_pcorr.loc[prev_dt])
                                if (prev_dt in sample_pcorr.index and latest_date in sample_pcorr.index)
                                else 0.0
                            )
                            pcorr_s.loc[latest_date] = float(
                                np.clip(float(prior_full.loc[prev_dt, "pairwise_corr"]) + d_pcorr, -1.0, 1.0)
                            )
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
                "top1_conc_pct": pareto_map["top1_conc_pct"].to_numpy(),
                "top5_conc_pct": pareto_map["top5_conc_pct"].to_numpy(),
                "top10_conc_pct": pareto_map["top10_conc_pct"].to_numpy(),
                "bottom50_conc_pct": pareto_map["bottom50_conc_pct"].to_numpy(),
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
            nan_zb = eq_m_out["rzyezb_pct"].isna()
            if nan_zb.any():
                etf_syms = sorted(eq_m_out.loc[nan_zb, "symbol"].unique().tolist())
                idx_mv_df = store.read_index_bars(etf_syms)
                if not idx_mv_df.empty and "free_float_mv" in idx_mv_df.columns:
                    idx_mv_df = idx_mv_df.assign(dt_str=pd.to_datetime(idx_mv_df["trade_date"]).dt.strftime("%Y-%m-%d"))
                    mv_map = idx_mv_df.set_index(["symbol", "dt_str"])["free_float_mv"].to_dict()
                    sym_med = idx_mv_df.groupby("symbol")["free_float_mv"].median().to_dict()
                    keys = list(zip(eq_m_out.loc[nan_zb, "symbol"], eq_m_out.loc[nan_zb, "trade_date"]))
                    mv_yi = np.array(
                        [float(mv_map.get(k) or sym_med.get(k[0]) or 0.0) / 1e8 for k in keys],
                        dtype=float,
                    )
                    calc_zb = np.where(mv_yi > 0.1, 100.0 * eq_m_out.loc[nan_zb, "rzye_yi"].to_numpy() / np.maximum(mv_yi, 0.1), np.nan)
                    eq_m_out.loc[nan_zb, "rzyezb_pct"] = calc_zb
            store.upsert_margin_equities(eq_m_out)
