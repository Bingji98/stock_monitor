"""Stratified Daily Breadth & T+1 Market/Equity Margin sync mixin."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import logging
import math
from typing import Any, Sequence

import httpx
import numpy as np
import pandas as pd

from stock_monitor.data.calendar import CST_TZ as _CST
from stock_monitor.data.continuity import (
    anchor_incremental_breadth_delta,
    compute_mid10_50_conc_pct,
)
from stock_monitor.data.sources.live_breadth_backfill import (
    _BREADTH_SAMPLE_TICKERS,
    _DIVIDEND_SAMPLE_TICKERS,
)
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.operators.breadth import compute_nh_nl_pct
from stock_monitor.operators.microstructure import compute_mean_pairwise_corr

logger = logging.getLogger(__name__)


def _causal_pct_above_ma(closes_df: pd.DataFrame, window: int, bar0_pct: float = 50.0) -> pd.Series:
    """Strictly causal % above SMA using expanding prefix (min_periods=2) on warmup bars (zero lookahead)."""
    c = closes_df.astype(float)
    if c.empty:
        return pd.Series(dtype=float)
    ma_df = c.rolling(window=window, min_periods=2).mean()
    valid = c.notna() & ma_df.notna()
    cnt = valid.sum(axis=1).astype(float)
    pct = pd.Series(np.nan, index=c.index, dtype=float)
    has_v = cnt > 0
    pct.loc[has_v] = 100.0 * ((c > ma_df) & valid).sum(axis=1).loc[has_v] / cnt.loc[has_v]
    return pct.ffill().fillna(bar0_pct)


class LiveMarginSyncMixin:
    """Mixin handling stratified daily breadth persistence and T+1 market/equity margin tables."""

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
        is_incremental = lmt < self.lookback_bars and not tot_amt_s.empty
        target_dates = pd.Index(sorted(set(tot_amt_s.index))) if is_incremental else pd.Index([])
        existing_mb = store.read_market_breadth()
        min_eq_dt: str | None = None
        anchor_first_dt: str | None = None
        if is_incremental and len(target_dates) > 0:
            anchor_first_dt = str(target_dates[0])[:10]
            if not existing_mb.empty and "breadth_source" in existing_mb.columns:
                ex_dts = existing_mb.index.strftime("%Y-%m-%d")
                full_mask = (ex_dts < latest_date) & existing_mb["breadth_source"].isin(["full_all_a", "live_all_a"]).to_numpy()
                if full_mask.any():
                    anchor_first_dt = min(anchor_first_dt, str(ex_dts[full_mask][-1])[:10])
            min_eq_dt = (date.fromisoformat(anchor_first_dt) - timedelta(days=440)).isoformat()

        eq = store.read_equity_bars(list(_BREADTH_SAMPLE_TICKERS), min_trade_date=min_eq_dt)
        if eq.empty:
            return
        eq["adj_close"] = eq["close"] * eq["adj_factor"]
        eq["adj_open"] = eq["open"] * eq["adj_factor"]
        eq["trade_date_str"] = eq["trade_date"].dt.strftime("%Y-%m-%d")
        close_piv = eq.pivot(index="trade_date_str", columns="symbol", values="adj_close").sort_index()
        open_piv = eq.pivot(index="trade_date_str", columns="symbol", values="adj_open").reindex(close_piv.index)
        amt_piv = eq.pivot(index="trade_date_str", columns="symbol", values="amount").reindex(close_piv.index).fillna(0.0)
        if is_incremental and anchor_first_dt and anchor_first_dt in close_piv.index:
            p0 = int(close_piv.index.get_loc(anchor_first_dt))
            if p0 > 258:
                s_pos = p0 - 255
                close_piv = close_piv.iloc[s_pos:]
                open_piv = open_piv.iloc[s_pos:]
                amt_piv = amt_piv.iloc[s_pos:]
        rets_piv = close_piv.pct_change()

        bar0_valid = close_piv.iloc[0].notna() & open_piv.iloc[0].notna() if not close_piv.empty else pd.Series(dtype=bool)
        bar0_pct = (
            100.0 * float((close_piv.iloc[0][bar0_valid] >= open_piv.iloc[0][bar0_valid]).mean())
            if bar0_valid.any()
            else 50.0
        )
        ma20_s = _causal_pct_above_ma(close_piv, 20, bar0_pct)
        ma60_s = _causal_pct_above_ma(close_piv, 60, bar0_pct)
        ma200_s = _causal_pct_above_ma(close_piv, 200, bar0_pct)
        nh60_s = compute_nh_nl_pct(close_piv, 60).fillna(0.0)
        nh250_s = compute_nh_nl_pct(close_piv, 250).fillna(0.0)
        if is_incremental and anchor_first_dt and anchor_first_dt in rets_piv.index:
            pc0 = int(rets_piv.index.get_loc(anchor_first_dt))
            pcorr_tail = compute_mean_pairwise_corr(rets_piv.iloc[max(0, pc0 - 42) :], window=40)
            pcorr_s = pcorr_tail.reindex(rets_piv.index)
        else:
            pcorr_s = compute_mean_pairwise_corr(rets_piv, window=40)

        # Backfill real internal MA20/MA60 breadth onto stored CSI Dividend (000922.CSI / H00922.CSI) & All-A (000985.CSI) index bars
        if not is_incremental:
            target_dates = close_piv.index

        min_div_dt = (date.fromisoformat(anchor_first_dt) - timedelta(days=140)).isoformat() if (is_incremental and anchor_first_dt) else None
        eq_div = store.read_equity_bars(list(_DIVIDEND_SAMPLE_TICKERS), min_trade_date=min_div_dt)
        if not eq_div.empty:
            eq_div["adj_close"] = eq_div["close"] * eq_div["adj_factor"]
            eq_div["adj_open"] = eq_div["open"] * eq_div["adj_factor"]
            eq_div["trade_date_str"] = eq_div["trade_date"].dt.strftime("%Y-%m-%d")
            div_piv = eq_div.pivot(index="trade_date_str", columns="symbol", values="adj_close").sort_index()
            div_open = eq_div.pivot(index="trade_date_str", columns="symbol", values="adj_open").reindex(div_piv.index)
            dv0 = div_piv.iloc[0].notna() & div_open.iloc[0].notna()
            div_b0 = 100.0 * float((div_piv.iloc[0][dv0] >= div_open.iloc[0][dv0]).mean()) if dv0.any() else bar0_pct
            div_ma20_s = _causal_pct_above_ma(div_piv, 20, div_b0)
            div_ma60_s = _causal_pct_above_ma(div_piv, 60, div_b0)
        else:
            div_cols = [c for c in _DIVIDEND_SAMPLE_TICKERS if c in close_piv.columns]
            div_ma20_s = _causal_pct_above_ma(close_piv[div_cols], 20, bar0_pct) if div_cols else ma20_s
            div_ma60_s = _causal_pct_above_ma(close_piv[div_cols], 60, bar0_pct) if div_cols else ma60_s
        idx_stored = store.read_index_bars(["000922.CSI", "H00922.CSI", "000985.CSI", "000300.SH"])
        if not idx_stored.empty:
            idx_upd = idx_stored.copy()
            idx_upd["trade_date"] = idx_upd["trade_date"].dt.strftime("%Y-%m-%d")
            if is_incremental:
                idx_upd = idx_upd[idx_upd["trade_date"].isin(target_dates)].copy()
            if not idx_upd.empty:
                is_div = idx_upd["symbol"].isin({"000922.CSI", "H00922.CSI"})
                idx_upd.loc[is_div, "ma20_breadth_pct"] = div_ma20_s.reindex(idx_upd.loc[is_div, "trade_date"]).ffill().fillna(bar0_pct).to_numpy()
                idx_upd.loc[is_div, "ma60_breadth_pct"] = div_ma60_s.reindex(idx_upd.loc[is_div, "trade_date"]).ffill().fillna(bar0_pct).to_numpy()
                idx_upd.loc[~is_div, "ma20_breadth_pct"] = ma20_s.reindex(idx_upd.loc[~is_div, "trade_date"]).ffill().fillna(bar0_pct).to_numpy()
                idx_upd.loc[~is_div, "ma60_breadth_pct"] = ma60_s.reindex(idx_upd.loc[~is_div, "trade_date"]).ffill().fillna(bar0_pct).to_numpy()
                store.upsert_index_bars(idx_upd)

        up_frac = (rets_piv > 0).sum(axis=1) / np.maximum(rets_piv.notna().sum(axis=1), 1)
        dn_frac = (rets_piv < 0).sum(axis=1) / np.maximum(rets_piv.notna().sum(axis=1), 1)
        tot_cnt_scalar = int(live_metrics.get("total_count", 5150))
        cons_s = live_metrics.get("cons_count_series")
        idx_dates = close_piv.index
        if isinstance(cons_s, pd.Series) and not cons_s.empty:
            tot_cnt_s = cons_s.reindex(idx_dates).ffill().fillna(tot_cnt_scalar).round().astype(int)
        else:
            tot_cnt_s = pd.Series(tot_cnt_scalar, index=idx_dates, dtype=int)

        # Strict conservation: 0 <= adv_count + dec_count <= total_count on 100% of dates (Audit B1)
        adv_s = (up_frac * tot_cnt_s).round().astype(int).clip(lower=0, upper=tot_cnt_s)
        dec_s = np.minimum((dn_frac * tot_cnt_s).round().astype(int).clip(lower=0), tot_cnt_s - adv_s)

        amt_up_s = amt_piv.where(rets_piv > 0, 0.0).sum(axis=1).replace(0.0, 1.0)
        amt_dn_s = amt_piv.where(rets_piv < 0, 0.0).sum(axis=1).replace(0.0, 1.0)
        trin_s = ((adv_s.clip(lower=1) / dec_s.clip(lower=1)) / (amt_up_s / amt_dn_s)).clip(lower=0.35, upper=3.5)

        m_rows: list[dict[str, Any]] = []
        need_full_m_mkt = lmt > 40 or not store.has_margin_warmup_rows(250)
        m_pg_size = 500 if need_full_m_mkt else 50
        m_pages = (4 if self.lookback_bars >= 1200 else 3) if need_full_m_mkt else 1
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
        pub_session_dates: set[str] = set()
        if m_rows:
            mdf = pd.DataFrame(m_rows)
            mdf["dt"] = pd.to_datetime(mdf["DIM_DATE"]).dt.strftime("%Y-%m-%d")
            mdf = mdf.drop_duplicates("dt").set_index("dt").sort_index()
            rzmre_pub = pd.to_numeric(mdf["RZMRE"], errors="coerce")
            mkt_on_pub = tot_amt_s.reindex(mdf.index)
            margin_raw = (100.0 * rzmre_pub / mkt_on_pub.replace(0.0, np.nan)).clip(lower=3.0, upper=18.0)
            ltsz_col = mdf["LTSZ"] if "LTSZ" in mdf.columns else pd.Series(np.nan, index=mdf.index)
            rzjme_col = mdf["RZJME"] if "RZJME" in mdf.columns else pd.Series(np.nan, index=mdf.index)
            ltsz_raw = pd.to_numeric(ltsz_col, errors="coerce")
            net_raw = pd.to_numeric(rzjme_col, errors="coerce") / 1e8

            if "RZYE" in mdf.columns and "RZYEZB" in mdf.columns:
                mm_df = pd.DataFrame(
                    {
                        "trade_date": mdf.index,
                        "rzye_yi": pd.to_numeric(mdf["RZYE"], errors="coerce").to_numpy() / 1e8,
                        "rzyezb_pct": pd.to_numeric(mdf["RZYEZB"], errors="coerce").to_numpy(),
                        "rzmre_yi": rzmre_pub.to_numpy() / 1e8,
                        "rzjme_yi": net_raw.fillna(0.0).to_numpy(),
                        "ltsz_yi": ltsz_raw.to_numpy() / 1e8,
                    }
                ).dropna(subset=["rzye_yi", "rzyezb_pct"])
                if not mm_df.empty:
                    store.upsert_margin_market(mm_df)

            # Align T+1 ~08:45 CST disclosed market margin strictly onto session T (`obs_dt < session_dt`)
            left_s = pd.DataFrame({"session_dt": pd.to_datetime(idx_dates), "dt_str": idx_dates}).sort_values("session_dt")
            right_m = pd.DataFrame(
                {
                    "obs_dt": pd.to_datetime(mdf.index),
                    "margin_pct": margin_raw.to_numpy(),
                    "margin_net": net_raw.to_numpy(),
                    "ltsz": ltsz_raw.to_numpy(),
                }
            ).sort_values("obs_dt")
            aligned_m = pd.merge_asof(
                left_s,
                right_m,
                left_on="session_dt",
                right_on="obs_dt",
                direction="backward",
                allow_exact_matches=False,
            ).set_index("dt_str").reindex(idx_dates)
            pub_session_dates = set(aligned_m.index[aligned_m["obs_dt"].notna()].tolist())
            margin_pct_s = aligned_m["margin_pct"].astype(float)
            margin_net_s = aligned_m["margin_net"].astype(float)
            ltsz_causal = aligned_m["ltsz"].astype(float).replace(0.0, np.nan)
            ff_turn_s = (100.0 * tot_mkt / ltsz_causal).clip(lower=0.5, upper=9.5)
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
        illiq_hist = sample_illiq.ffill()

        # Unobserved historical cross-sectional concentration & limit-up metrics stay NaN (NULL), NEVER fake formulas! (Audit B2/B3)
        pareto_cols = ("top1_conc_pct", "top5_conc_pct", "top10_conc_pct", "mid10_50_conc_pct", "bottom50_conc_pct")
        pareto_map = {col: pd.Series(np.nan, index=idx_dates, dtype=float) for col in pareto_cols}
        zt_hist = pd.Series(np.nan, index=idx_dates, dtype=float)
        dt_hist = pd.Series(np.nan, index=idx_dates, dtype=float)
        broken_hist = pd.Series(np.nan, index=idx_dates, dtype=float)
        prem_s = pd.Series(np.nan, index=idx_dates, dtype=float)
        src_s = pd.Series("stratified_120", index=idx_dates, dtype=object)

        # Preserve previously recorded rows in SQLite across BOTH incremental and full syncs!
        sample_ma20 = ma20_s.copy()
        sample_ma60 = ma60_s.copy()
        sample_ma200 = ma200_s.copy()
        sample_nh60 = nh60_s.copy()
        sample_nh250 = nh250_s.copy()
        sample_pcorr = pcorr_s.copy()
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
                unrevised = overlap.difference(pub_session_dates)
                if len(unrevised) > 0:
                    margin_pct_s.loc[unrevised] = ex_df.loc[unrevised, "margin_buy_ratio_pct"]
                    ff_turn_s.loc[unrevised] = ex_df.loc[unrevised, "free_float_turnover_pct"]
                    if "margin_net_buy_yi" in ex_df.columns:
                        margin_net_s.loc[unrevised] = ex_df.loc[unrevised, "margin_net_buy_yi"]
                etf_unrev = overlap if is_incremental else overlap.difference(pub_session_dates)
                if len(etf_unrev) > 0:
                    etf_flow_s.loc[etf_unrev] = ex_df.loc[etf_unrev, "broad_etf_net_flow_yi"]
                margin_pct_s = margin_pct_s.combine_first(ex_df["margin_buy_ratio_pct"]).reindex(idx_dates).ffill()
                ff_turn_s = ff_turn_s.combine_first(ex_df["free_float_turnover_pct"]).reindex(idx_dates).ffill()
                if "margin_net_buy_yi" in ex_df.columns:
                    margin_net_s = margin_net_s.combine_first(ex_df["margin_net_buy_yi"]).reindex(idx_dates).ffill()
                etf_flow_s = etf_flow_s.combine_first(ex_df["broad_etf_net_flow_yi"]).reindex(idx_dates)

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
            if pd.isna(pareto_map["mid10_50_conc_pct"].loc[latest_date]):
                derived_mid = compute_mid10_50_conc_pct(
                    pareto_map["top10_conc_pct"].loc[latest_date],
                    pareto_map["bottom50_conc_pct"].loc[latest_date],
                )
                if derived_mid is not None:
                    pareto_map["mid10_50_conc_pct"].loc[latest_date] = derived_mid
            if live_metrics.get("limit_up_count") is not None:
                zt_hist.loc[latest_date] = float(live_metrics["limit_up_count"])
            if live_metrics.get("limit_down_count") is not None:
                dt_hist.loc[latest_date] = float(live_metrics["limit_down_count"])
            if "broken_limit_rate_pct" in live_metrics:
                brk_v = live_metrics["broken_limit_rate_pct"]
                broken_hist.loc[latest_date] = float(brk_v) if brk_v is not None else np.nan
            if live_metrics.get("prev_limit_up_prem_pct") is not None:
                prem_s.loc[latest_date] = float(live_metrics["prev_limit_up_prem_pct"])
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
                        net_adv_r = float(adv_l - dec_l) / float(max(tot_l, 1))
                        d_ma20 = float(sample_ma20.loc[latest_date] - sample_ma20.loc[prev_dt]) if has_prev_sample else 0.0
                        d_ma60 = float(sample_ma60.loc[latest_date] - sample_ma60.loc[prev_dt]) if has_prev_sample else 0.0
                        d_ma200 = float(sample_ma200.loc[latest_date] - sample_ma200.loc[prev_dt]) if has_prev_sample else 0.0
                        d_nh60 = float(sample_nh60.loc[latest_date] - sample_nh60.loc[prev_dt]) if has_prev_sample else 0.0
                        d_nh250 = float(sample_nh250.loc[latest_date] - sample_nh250.loc[prev_dt]) if has_prev_sample else 0.0
                        ma20_s.loc[latest_date] = anchor_incremental_breadth_delta(
                            float(prior_full.loc[prev_dt, "ma20_pct"]), d_ma20, net_adv_r, shrink=0.65, lo=0.0, hi=100.0
                        )
                        ma60_s.loc[latest_date] = anchor_incremental_breadth_delta(
                            float(prior_full.loc[prev_dt, "ma60_pct"]), d_ma60, net_adv_r, shrink=0.65, lo=0.0, hi=100.0
                        )
                        ma200_s.loc[latest_date] = anchor_incremental_breadth_delta(
                            float(prior_full.loc[prev_dt, "ma200_pct"]), d_ma200, net_adv_r, shrink=0.65, lo=0.0, hi=100.0
                        )
                        nh60_s.loc[latest_date] = anchor_incremental_breadth_delta(
                            float(prior_full.loc[prev_dt, "nh60_nl60_pct"]), d_nh60, net_adv_r, shrink=0.35, lo=-100.0, hi=100.0
                        )
                        nh250_s.loc[latest_date] = anchor_incremental_breadth_delta(
                            float(prior_full.loc[prev_dt, "nh250_nl250_pct"]), d_nh250, net_adv_r, shrink=0.35, lo=-100.0, hi=100.0
                        )
                        if "pairwise_corr" in prior_full.columns and pd.notna(prior_full.loc[prev_dt, "pairwise_corr"]):
                            d_pcorr = (
                                float(sample_pcorr.loc[latest_date] - sample_pcorr.loc[prev_dt])
                                if (prev_dt in sample_pcorr.index and latest_date in sample_pcorr.index)
                                else 0.0
                            )
                            if not np.isfinite(d_pcorr):
                                d_pcorr = 0.0
                            pcorr_s.loc[latest_date] = float(
                                np.clip(float(prior_full.loc[prev_dt, "pairwise_corr"]) + 0.55 * d_pcorr, -1.0, 1.0)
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
                "mid10_50_conc_pct": pareto_map["mid10_50_conc_pct"].to_numpy(),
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
        lmt: int = 1350,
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

        # Split symbols into warm (>=250 stored rows) vs cold/newly-added (<250 rows) via O(1) SQLite GROUP BY
        sym_counts = store.get_margin_equity_counts(list(code_to_sym.values()))
        inc_days = max(18, int(lmt * 1.65) + 12)
        warm_codes: list[str] = []
        cold_codes: list[str] = []
        for c_part, full_sym in sorted(code_to_sym.items()):
            if lmt < self.lookback_bars and int(sym_counts.get(full_sym, 0)) >= 250:
                warm_codes.append(c_part)
            else:
                cold_codes.append(c_part)

        today_d = datetime.now(_CST).date()
        cold_days = max(1350, int(self.lookback_bars * 1.55))
        work_jobs: list[tuple[list[str], str, int]] = []
        for grp, c_days, chunk_sz in ((warm_codes, inc_days, 24), (cold_codes, cold_days, 10)):
            if grp:
                cut_s = (today_d - timedelta(days=c_days)).isoformat()
                for i in range(0, len(grp), chunk_sz):
                    sub_grp = grp[i : i + chunk_sz]
                    est_pages = max(40, math.ceil(len(sub_grp) * c_days * 0.72 / 500) + 2)
                    work_jobs.append((sub_grp, cut_s, est_pages))
        out_rows: list[dict[str, Any]] = []

        def _fetch_chunk(job: tuple[list[str], str, int]) -> list[dict[str, Any]]:
            code_chunk, cutoff_dt, max_pages = job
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
                total_pages = min(int(res1.get("pages") or 1), max_pages)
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
            with ThreadPoolExecutor(max_workers=min(6, len(work_jobs))) as pool:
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
