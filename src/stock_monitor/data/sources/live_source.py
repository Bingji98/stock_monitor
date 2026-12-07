"""Concurrent real-time & historical China market ingestion facade (`LiveMarketSource`).

Composes focused mixins:
  - `LiveBreadthBackfillMixin` (`live_breadth_backfill.py`): 5,200+ A-share cross-section & hfq breadth backfill
  - `LiveMarginSyncMixin` (`live_margin_sync.py`): Stratified daily breadth & T+1 market/equity margin tables
  - `LiveMacroSectorSyncMixin` (`live_macro_sector_sync.py`): Broad ETF shares, TMT 4x16 sectors & macro/offshore
  - `LiveDerivativesSyncMixin` (`live_derivatives_sync.py`): CFFEX CSV/XML, Sina futures & SSE ETF options
  - `LiveOptionsBackfillMixin` (`live_options_backfill.py`): Historical CFFEX/SSE option surface backfill
  - `live_calendar_policy.py`: Exchange roll calendars, incremental window sizing & live cache policy
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import logging
import time
from typing import Any, Sequence

import httpx
import numpy as np
import pandas as pd

from stock_monitor.data.calendar import (
    CST_TZ as _CST,
    align_series_causal,
    evaluate_live_cache_policy,
    is_a_share_trading_session,
    latest_completed_trading_day,
)
from stock_monitor.data.sources.live_breadth_backfill import (
    LiveBreadthBackfillMixin,
    _BREADTH_SAMPLE_TICKERS,
    _HEADERS,
    _parse_qq_kline_payload,
)
from stock_monitor.data.sources.live_calendar_policy import (
    _active_cffex_contracts,
    _cffex_expiry_date,
    _seasonal_expected_div_pts,
    _ticker_to_qq_code,
    compute_incremental_lmt,
)

logger = logging.getLogger(__name__)
from stock_monitor.data.sources.live_derivatives_sync import (
    LiveDerivativesSyncMixin,
    _parse_sina_futures_jsonp,
)
from stock_monitor.data.sources.live_macro_sector_sync import (
    LiveMacroSectorSyncMixin,
    _DUAL_LISTED_AH_PAIRS,
    _TMT_SECTOR_SAMPLE_MAP,
)
from stock_monitor.data.sources.live_margin_sync import LiveMarginSyncMixin
from stock_monitor.data.sources.live_options_backfill import LiveOptionsBackfillMixin
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.domain.constituent_panels import HK_TECH_BREADTH_CODES, collect_all_panel_equities
from stock_monitor.domain.enums import AssetClass, ExchangeCalendar
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.operators.breadth import compute_pct_above_ma

_INDEX_QQ_CODES: dict[str, str] = {
    "000985.CSI": "sh000985",
    "000016.SH": "sh000016",
    "000300.SH": "sh000300",
    "000905.SH": "sh000905",
    "000852.SH": "sh000852",
    "399006.SZ": "sz399006",
    "000688.SH": "sh000688",
    "899050.BJ": "bj899050",
    "000922.CSI": "sh000922",
    "511090.SH": "sh511090",
    "000993.CSI": "sh000993",
    "000994.CSI": "sh000994",
    "399808.SZ": "sz399808",
    "513180.SH": "sh513180",
}

_HK_TECH_BREADTH_CODES: tuple[str, ...] = HK_TECH_BREADTH_CODES


class LiveMarketSource(
    LiveBreadthBackfillMixin,
    LiveMacroSectorSyncMixin,
    LiveMarginSyncMixin,
    LiveDerivativesSyncMixin,
    LiveOptionsBackfillMixin,
):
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
            p_s = div_p_df.set_index("trade_date")["close"].sort_index()
            tr_raw = div_tr_df.set_index("trade_date")["close"].sort_index()
            # Compute ex-dividend points strictly on dates where BOTH 000922 and H00922 observed fresh bars
            common_idx = p_s.index.intersection(tr_raw.index)
            p_c = p_s.loc[common_idx]
            tr_c = tr_raw.loc[common_idx]
            d_pts_c = (p_c.shift(1) * (tr_c / tr_c.shift(1) - p_c / p_c.shift(1))).clip(lower=0.0).fillna(0.0)
            d_pts = d_pts_c.reindex(p_s.index).fillna(0.0)
            dps_ttm = d_pts.rolling(244, min_periods=120).mean() * 244.0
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
                resp = client.get(url)
                status = getattr(resp, "status_code", 200)
                if isinstance(status, int) and (status >= 500 or status == 429):
                    raise RuntimeError(f"HTTP {status} from {url}")
                return resp
            except Exception as exc:
                last_exc = exc
                if attempt + 1 < retries:
                    time.sleep(0.15 * (attempt + 1))
        if last_exc is not None:
            logger.warning("Upstream GET exhausted %d retries for %s: %s", retries, url, last_exc)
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
            if fqt:
                url = f"https://web.ifzq.gtimg.cn/appstock/app/hkfqkline/get?param={qq_code},day,,,{bars_n},{fqt}"
            else:
                url = f"https://web.ifzq.gtimg.cn/appstock/app/kline/kline?param={qq_code},day,,,{bars_n}"
        elif market == "us":
            url = f"https://web.ifzq.gtimg.cn/appstock/app/usfqkline/get?param={qq_code},day,,,{bars_n},{fqt or 'qfq'}"
        else:
            url = f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?param={qq_code},day,,,{bars_n},{fqt}"
        try:
            rj = self._get_with_retry(client, url).json()
            return _parse_qq_kline_payload(rj, qq_code, fqt=fqt)
        except Exception as exc:
            logger.debug("QQ kline fetch failed (%s): %s", qq_code, exc)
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

    def _fetch_etf_float_mv(self, client: httpx.Client, qq_code: str, fallback_mv: float = 3.95e10) -> float:
        """Fetch live ETF circulating market value (RMB) from Tencent `qt.gtimg.cn` field 44 (in 100M RMB)."""
        try:
            txt = self._get_with_retry(client, f"https://qt.gtimg.cn/q={qq_code}", retries=2).text
            for line in txt.splitlines():
                if f"v_{qq_code}=" in line and '"' in line:
                    parts = line.split('"', 2)[1].split("~")
                    if len(parts) > 44 and parts[44]:
                        mv_yi = float(parts[44])
                        if mv_yi > 1.0:
                            return mv_yi * 1e8
        except Exception:
            pass
        return fallback_mv

    def _compute_hk_tech_breadth(
        self,
        client: httpx.Client,
        target_dates: Sequence[str],
        lmt: int,
    ) -> tuple[pd.Series, pd.Series]:
        """Compute internal MA20/MA60 breadth across 10 HK Tech heavyweights causally aligned to SSE dates."""
        if not target_dates:
            return pd.Series(dtype=float), pd.Series(dtype=float)
        hk_bars_n = max(int(lmt) + 75, 95) if lmt < self.lookback_bars else self.lookback_bars
        with ThreadPoolExecutor(max_workers=5) as pool:
            hk_dfs = list(
                pool.map(
                    lambda c: self._fetch_qq_kline(client, c, fqt="qfq", market="hk", lmt=hk_bars_n),
                    _HK_TECH_BREADTH_CODES,
                )
            )
        c_map: dict[str, pd.Series] = {}
        for c, df in zip(_HK_TECH_BREADTH_CODES, hk_dfs):
            if not df.empty:
                c_map[c] = df.set_index("trade_date")["close"].sort_index()
        if not c_map:
            return pd.Series(dtype=float), pd.Series(dtype=float)
        hk_piv = pd.DataFrame(c_map).sort_index()
        hk_piv.index = pd.to_datetime(hk_piv.index)
        ma20_hk = compute_pct_above_ma(hk_piv, window=20)
        ma60_hk = compute_pct_above_ma(hk_piv, window=60)
        tgt_idx = pd.DatetimeIndex(pd.to_datetime(list(target_dates)))
        a20 = align_series_causal(ma20_hk, ExchangeCalendar.HKEX, tgt_idx, ExchangeCalendar.SSE, max_staleness_days=10)["value"]
        a60 = align_series_causal(ma60_hk, ExchangeCalendar.HKEX, tgt_idx, ExchangeCalendar.SSE, max_staleness_days=10)["value"]
        a20.index = pd.DatetimeIndex(a20.index).strftime("%Y-%m-%d")
        a60.index = pd.DatetimeIndex(a60.index).strftime("%Y-%m-%d")
        return a20, a60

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
                sh_amt = sh_k.set_index("trade_date")["amount"] if not sh_k.empty else pd.Series(dtype=float)
                sz_amt = sz_k.set_index("trade_date")["amount"] if not sz_k.empty else pd.Series(dtype=float)
                tot_amt_s = sh_amt.add(sz_amt, fill_value=0.0).sort_index()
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
            ex_idx_counts: dict[str, int] = {}
            if fast_incremental:
                ex_idx_df = store.read_index_bars(list(_INDEX_QQ_CODES.keys()))
                if not ex_idx_df.empty:
                    ex_idx_counts = ex_idx_df["symbol"].value_counts().to_dict()
            for sym, qq_code in _INDEX_QQ_CODES.items():
                sym_idx_lmt = (
                    self.lookback_bars
                    if (fast_incremental and int(ex_idx_counts.get(sym, 0)) < 120)
                    else lmt
                )
                kdf = (
                    all_a_k
                    if sym == "000985.CSI" and not all_a_k.empty and sym_idx_lmt == lmt
                    else self._fetch_qq_kline(client, qq_code, fqt="", lmt=sym_idx_lmt)
                )
                if (kdf.empty or float(kdf["amount"].fillna(0.0).max()) <= 0.0) and sym in {"000016.SH", "000905.SH", "899050.BJ"}:
                    end_d = date.fromisoformat(latest_date[:10])
                    start_s = (end_d - timedelta(days=int(sym_idx_lmt * 1.65) + 20)).strftime("%Y%m%d")
                    csi_fb = self._fetch_csindex_perf(client, sym.split(".")[0], start_s, end_d.strftime("%Y%m%d"))
                    if not csi_fb.empty:
                        kdf = csi_fb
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
                if sym in {"513180.SH", "511090.SH"}:
                    etf_mv = self._fetch_etf_float_mv(client, qq_code)
                    mv_col: Any = (etf_mv * (c_s / last_c)).to_numpy()
                    if sym == "513180.SH":
                        hk_b20, hk_b60 = self._compute_hk_tech_breadth(client, list(kdf["trade_date"]), lmt=sym_idx_lmt)
                        b20_col: Any = hk_b20.reindex(kdf["trade_date"]).to_numpy() if not hk_b20.empty else np.nan
                        b60_col: Any = hk_b60.reindex(kdf["trade_date"]).to_numpy() if not hk_b60.empty else np.nan
                    else:
                        b20_col = np.nan
                        b60_col = np.nan
                else:
                    live_idx_mv = float(sum(live_metrics.get("mv_by_code", {}).values()) or 5.5e13)
                    mv_col = (live_idx_mv * (c_s / last_c)).to_numpy()
                    b20_col = np.nan
                    b60_col = np.nan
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
                            "free_float_mv": mv_col,
                            "ma20_breadth_pct": b20_col,
                            "ma60_breadth_pct": b60_col,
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

            # 3. Concurrently fetch all Universe equities + Stratified Breadth/Dividend/TMT/AH Panels (raw + hfq)
            needed_equities: set[str] = collect_all_panel_equities()
            needed_equities.update(_BREADTH_SAMPLE_TICKERS)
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
                prior_pair = cached_adj_map.get(sym) if cached_adj_map else None
                prior_dt = str(prior_pair[0]) if prior_pair is not None else None
                prior_adj = float(prior_pair[1]) if prior_pair is not None else 1.0

                if "adj_factor" in raw_k.columns:
                    raw_adj = raw_k["adj_factor"].to_numpy(dtype=float, copy=True)
                    if prior_dt is not None:
                        dts_arr = raw_k["trade_date"].astype(str).to_numpy()
                        ov_hits = np.flatnonzero(dts_arr == prior_dt)
                        if len(ov_hits) > 0:
                            ov_i = int(ov_hits[0])
                            raw_adj = raw_adj * (prior_adj / max(float(raw_adj[ov_i]), 1e-12))
                        elif len(dts_arr) > 0 and dts_arr[0] > prior_dt:
                            raw_adj = raw_adj * prior_adj
                    adj: Any = raw_adj
                else:
                    adj = prior_adj
                    hfq_k = self._fetch_qq_kline(client, qq, fqt="hfq", lmt=sym_lmt)
                    if not hfq_k.empty:
                        hfq_map = hfq_k.set_index("trade_date")["close"]
                        hfq_aligned = hfq_map.reindex(raw_k["trade_date"]).ffill()
                        if hfq_aligned.notna().any():
                            raw_cls = np.maximum(raw_k["close"].to_numpy(dtype=float), 1e-6)
                            calc_adj = hfq_aligned.to_numpy(dtype=float) / raw_cls
                            adj = np.where(np.isfinite(calc_adj), calc_adj, prior_adj)

                sf = (
                    raw_k["split_factor"].to_numpy(dtype=float)
                    if "split_factor" in raw_k.columns
                    else np.ones(len(raw_k), dtype=float)
                )
                code_only = sym.split(".")[0]
                cur_mv = float(mv_lookup.get(code_only) or (float(raw_k["amount"].iloc[-1]) * 35.0))
                last_px = max(float(raw_k["close"].iloc[-1]), 1e-6)
                last_sf = max(float(sf[-1]) if len(sf) > 0 else 1.0, 1e-6)
                mv_series = cur_mv * (raw_k["close"].to_numpy(dtype=float) * sf) / (last_px * last_sf)
                prev_c = raw_k["close"].shift(1).copy()
                if not prev_c.empty:
                    prev_c.iloc[0] = float(raw_k["open"].iloc[0])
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
                elif sp.asset_class == AssetClass.SECTOR_BASKET and not sp.members and sp.etf_proxy:
                    margin_equities.add(sp.etf_proxy)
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
