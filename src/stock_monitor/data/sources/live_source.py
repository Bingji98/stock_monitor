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
import threading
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
from stock_monitor.data.continuity import (
    compute_prev_limit_up_premium_from_roster,
    scale_lagging_valuation_tail,
    stitch_incremental_equity_prev_close,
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
from stock_monitor.data.sources.live_monetary_sync import LiveMonetarySyncMixin
from stock_monitor.data.sources.live_options_backfill import LiveOptionsBackfillMixin
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.domain.constituent_panels import HK_TECH_BREADTH_CODES, collect_all_panel_equities
from stock_monitor.domain.enums import AssetClass, ExchangeCalendar
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.operators.breadth import compute_pct_above_ma

_INDEX_QQ_CODES: dict[str, str] = {
    "000985.CSI": "sh000985",
    "000001.SH": "sh000001",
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
    "513630.SH": "sh513630",
}

_HK_TECH_BREADTH_CODES: tuple[str, ...] = HK_TECH_BREADTH_CODES


class LiveMarketSource(
    LiveBreadthBackfillMixin,
    LiveMacroSectorSyncMixin,
    LiveMonetarySyncMixin,
    LiveMarginSyncMixin,
    LiveDerivativesSyncMixin,
    LiveOptionsBackfillMixin,
):
    """High-concurrency live China A-share, futures, options & macro ingestion adapter."""

    def __init__(self, lookback_bars: int = 850, timeout: float = 8.0) -> None:
        self.lookback_bars = lookback_bars
        self.timeout = timeout
        self._kline_cache: dict[tuple[str, str, int, str], pd.DataFrame] | None = None
        self._kline_inflight: dict[tuple[str, str, int, str], threading.Event] = {}
        self._kline_lock = threading.Lock()
        self._rtj_text_cache: dict[tuple[int, int, str], tuple[tuple[bool, Any], tuple[bool, Any], str]] = {}
        self._rtj_inflight: dict[tuple[int, int, str], threading.Event] = {}
        self._rtj_text_lock = threading.Lock()

    def _fetch_csindex_perf(self, client: httpx.Client, index_code: str, start_ymd: str, end_ymd: str) -> pd.DataFrame:
        """Fetch official CSIndex daily close, constituent count, and PE_TTM (`peg`)."""
        url = (
            f"https://www.csindex.com.cn/csindex-home/perf/index-perf"
            f"?indexCode={index_code}&startDate={start_ymd}&endDate={end_ymd}"
        )
        try:
            rj = self._get_with_retry(client, url, retries=3).json()
            rows = rj.get("data") or []
        except Exception as exc:
            logger.warning("CSIndex perf fetch failed for %s (%s..%s): %s", index_code, start_ymd, end_ymd, exc)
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
        """Fetch official daily PE_TTM for core broad indices and realized DivYield_TTM (H00922/000922)."""
        end_dt = date.fromisoformat(latest_date[:10])
        # Pull lmt + ~265 trading sessions (~420 cal days) so 244-session trailing dividend sum is exact without 5Y payload timeouts
        cal_days = max(430, int(lmt * 1.65) + 420)
        start_ymd = (end_dt - timedelta(days=cal_days)).strftime("%Y%m%d")
        end_ymd = end_dt.strftime("%Y%m%d")
        pe_start_ymd = (end_dt - timedelta(days=max(90, int(lmt * 1.65) + 15))).strftime("%Y%m%d")

        pe_targets: tuple[tuple[str, str], ...] = (
            ("000985", "000985.CSI"),
            ("000001", "000001.SH"),
            ("000300", "000300.SH"),
            ("000016", "000016.SH"),
            ("000905", "000905.SH"),
            ("000852", "000852.SH"),
            ("000688", "000688.SH"),
        )
        tasks: list[tuple[str, str]] = [(code, pe_start_ymd) for code, _ in pe_targets] + [
            ("000922", start_ymd),
            ("H00922", start_ymd),
        ]

        def _pull_one(item: tuple[str, str]) -> tuple[str, pd.DataFrame]:
            code, s_ymd = item
            return code, self._fetch_csindex_perf(client, code, s_ymd, end_ymd)

        with ThreadPoolExecutor(max_workers=min(9, len(tasks))) as pool:
            fetched = dict(pool.map(_pull_one, tasks))

        out: dict[str, pd.DataFrame] = {}
        for code, sym in pe_targets:
            df = fetched.get(code, pd.DataFrame())
            if not df.empty:
                out[sym] = df.set_index("trade_date")

        div_p_df = fetched.get("000922", pd.DataFrame())
        div_tr_df = fetched.get("H00922", pd.DataFrame())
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
        limits = httpx.Limits(max_keepalive_connections=48, max_connections=64)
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
        cache = self._kline_cache
        key = (qq_code, fqt, int(bars_n), market)
        is_owner = False
        ev: threading.Event | None = None
        if cache is not None:
            with self._kline_lock:
                if key in cache:
                    return cache[key].copy()
                ev = self._kline_inflight.get(key)
                if ev is None:
                    ev = threading.Event()
                    self._kline_inflight[key] = ev
                    is_owner = True
            if not is_owner and ev is not None:
                ev.wait(timeout=max(30.0, float(self.timeout) * 3.5))
                with self._kline_lock:
                    hit = cache.get(key)
                return hit.copy() if hit is not None else pd.DataFrame()

        if market == "hk":
            url = (
                f"https://web.ifzq.gtimg.cn/appstock/app/hkfqkline/get?param={qq_code},day,,,{bars_n},{fqt}"
                if fqt
                else f"https://web.ifzq.gtimg.cn/appstock/app/kline/kline?param={qq_code},day,,,{bars_n}"
            )
        elif market == "us":
            url = f"https://web.ifzq.gtimg.cn/appstock/app/usfqkline/get?param={qq_code},day,,,{bars_n},{fqt or 'qfq'}"
        else:
            url = f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?param={qq_code},day,,,{bars_n},{fqt}"
        res = pd.DataFrame()
        try:
            rj = self._get_with_retry(client, url).json()
            res = _parse_qq_kline_payload(rj, qq_code, fqt=fqt)
        except Exception as exc:
            logger.debug("QQ kline fetch failed (%s): %s", qq_code, exc)
        finally:
            if cache is not None and is_owner and ev is not None:
                with self._kline_lock:
                    cache[key] = res
                    self._kline_inflight.pop(key, None)
                    ev.set()
        return res.copy() if cache is not None and not res.empty else res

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

    def _fetch_etf_float_mvs_batch(self, client: httpx.Client, qq_codes: Sequence[str]) -> dict[str, float]:
        """Batch-fetch live ETF circulating market values (RMB) from Tencent `qt.gtimg.cn` field 44 in one request."""
        out: dict[str, float] = {}
        if not qq_codes:
            return out
        try:
            txt = self._get_with_retry(client, "https://qt.gtimg.cn/q=" + ",".join(qq_codes), retries=2).text
            target_set = set(qq_codes)
            for line in txt.splitlines():
                if '="' not in line:
                    continue
                lhs, rhs = line.split('="', 1)
                code = lhs.split("v_")[-1].strip()
                if code in target_set:
                    parts = rhs.split('"', 1)[0].split("~")
                    if len(parts) > 44 and parts[44]:
                        mv_yi = float(parts[44])
                        if mv_yi > 1.0:
                            out[code] = mv_yi * 1e8
        except Exception:
            pass
        return out

    def _fetch_etf_float_mv(self, client: httpx.Client, qq_code: str, fallback_mv: float | None = None) -> float | None:
        """Fetch live ETF circulating market value (RMB) from Tencent `qt.gtimg.cn` field 44 (in 100M RMB)."""
        return self._fetch_etf_float_mvs_batch(client, (qq_code,)).get(qq_code, fallback_mv)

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

        self._kline_cache = {}
        self._kline_inflight.clear()
        try:
            with self._new_client() as client:
                # Wave 0: Concurrently fetch 5,100+ stock cross-section & sh000985 benchmark timeline
                with ThreadPoolExecutor(max_workers=2) as w0_pool:
                    f_snap = w0_pool.submit(self._fetch_all_a_realtime_snapshot, client)
                    f_all_a = w0_pool.submit(self._fetch_qq_kline, client, "sh000985", fqt="", lmt=lmt)
                    snap_a = f_snap.result()
                    all_a_k = f_all_a.result()
                live_metrics = self._compute_live_cross_section(snap_a)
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
                prev_session_dt = sse_dates[-2] if len(sse_dates) >= 2 else None

                prev_zt_dt, prev_zt_codes = store.read_prev_limit_up_roster(latest_date)
                if prev_zt_codes and (prev_session_dt is None or prev_zt_dt == prev_session_dt):
                    live_prem = compute_prev_limit_up_premium_from_roster(snap_a, prev_zt_codes)
                    if live_prem is not None:
                        live_metrics["prev_limit_up_prem_pct"] = live_prem
                if not snap_a.empty:
                    store.upsert_limit_up_roster(latest_date, live_metrics.get("zt_codes") or [])

                ex_idx_df = store.read_index_bars(list(_INDEX_QQ_CODES.keys()) + ["H00922.CSI"])
                ex_idx_by_sym: dict[str, pd.DataFrame] = {}
                ex_idx_counts: dict[str, int] = {}
                if not ex_idx_df.empty:
                    for s_key, grp in ex_idx_df.groupby("symbol", sort=False):
                        ex_idx_counts[str(s_key)] = len(grp)
                        ex_idx_by_sym[str(s_key)] = grp.assign(_dt=pd.to_datetime(grp["trade_date"]).dt.strftime("%Y-%m-%d")).drop_duplicates("_dt", keep="last").set_index("_dt")

                def _stored_idx_series(sym_key: str, col_name: str) -> tuple[pd.Series, dict[str, float]]:
                    if not ex_idx_by_sym or col_name not in ex_idx_df.columns:
                        return pd.Series(dtype=float), {}
                    pref_syms = ["H00922.CSI", "000922.CSI"] if (sym_key == "000922.CSI" and col_name == "div_yield_ttm") else [sym_key]
                    merged = pd.Series(dtype=float)
                    px_map: dict[str, float] = {}
                    for p_sym in pref_syms:
                        sub_dt = ex_idx_by_sym.get(p_sym)
                        if sub_dt is None or sub_dt.empty:
                            continue
                        if p_sym == sym_key and "close" in sub_dt.columns:
                            px_map = sub_dt["close"].astype(float).dropna().to_dict()
                        s_cur = pd.to_numeric(sub_dt[col_name], errors="coerce").dropna()
                        merged = s_cur if merged.empty else merged.combine_first(s_cur)
                    if not px_map and sym_key in ex_idx_by_sym and "close" in ex_idx_by_sym[sym_key].columns:
                        px_map = ex_idx_by_sym[sym_key]["close"].astype(float).dropna().to_dict()
                    return merged.sort_index(), px_map

                def _ingest_wave1_indices() -> None:
                    idx_lmts = {
                        s: (self.lookback_bars if (fast_incremental and int(ex_idx_counts.get(s, 0)) < 120) else lmt)
                        for s in _INDEX_QQ_CODES
                    }
                    etf_qq_list = [_INDEX_QQ_CODES[s] for s in ("513180.SH", "511090.SH", "513630.SH") if s in _INDEX_QQ_CODES]
                    use_batch_etf_mv = "_fetch_etf_float_mv" not in self.__dict__
                    with ThreadPoolExecutor(max_workers=14) as idx_pool:
                        f_csi = idx_pool.submit(self._fetch_official_valuations, client, latest_date, lmt=lmt)
                        f_etf_mvs = idx_pool.submit(self._fetch_etf_float_mvs_batch, client, etf_qq_list) if use_batch_etf_mv else None
                        k_futs = {
                            sym: idx_pool.submit(self._fetch_qq_kline, client, qq, fqt="", lmt=idx_lmts[sym])
                            for sym, qq in _INDEX_QQ_CODES.items()
                            if not (sym == "000985.CSI" and not all_a_k.empty and idx_lmts[sym] == lmt)
                        }
                        csi_vals = f_csi.result()
                        etf_mv_map = f_etf_mvs.result() if f_etf_mvs is not None else {}
                        k_map = {sym: f.result() for sym, f in k_futs.items()}
                    if "000985.CSI" not in k_map:
                        k_map["000985.CSI"] = all_a_k
                    if "000985.CSI" in csi_vals and "cons_count" in csi_vals["000985.CSI"].columns:
                        live_metrics["cons_count_series"] = csi_vals["000985.CSI"]["cons_count"]

                    idx_frames: list[pd.DataFrame] = []
                    live_all_a_pe = live_metrics.get("median_pe")
                    obs_mv_sum = float(sum(live_metrics.get("mv_by_code", {}).values()))
                    for sym, qq_code in _INDEX_QQ_CODES.items():
                        sym_idx_lmt = idx_lmts[sym]
                        kdf = k_map.get(sym, pd.DataFrame())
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
                        fresh_pe = v_df["pe_ttm"] if (v_df is not None and "pe_ttm" in v_df.columns) else None
                        st_pe, px_map_sym = _stored_idx_series(sym, "pe_ttm")
                        pe_arr = (
                            scale_lagging_valuation_tail(kdf["trade_date"], kdf["close"], fresh_pe, st_pe, inverse_price=False, stored_close_by_date=px_map_sym)
                            if sym in {"000985.CSI", "000001.SH", "000300.SH", "000922.CSI", "000016.SH", "000905.SH", "000852.SH", "000688.SH"}
                            else None
                        )
                        if pe_arr is not None:
                            pe_col: Any = pe_arr
                        elif sym in {"000985.CSI", "000300.SH"} and live_all_a_pe is not None:
                            pe_col = (float(live_all_a_pe) * (kdf["close"] / last_c)).to_numpy()
                        else:
                            pe_col = np.nan

                        if sym == "000922.CSI":
                            fresh_dy = v_df["div_yield_ttm"] if (v_df is not None and "div_yield_ttm" in v_df.columns) else None
                            st_dy, px_map_div = _stored_idx_series("000922.CSI", "div_yield_ttm")
                            dy_arr = scale_lagging_valuation_tail(kdf["trade_date"], kdf["close"], fresh_dy, st_dy, inverse_price=True, stored_close_by_date=px_map_div)
                            dy_col: Any = dy_arr if dy_arr is not None else np.nan
                        else:
                            dy_col = np.nan
                        amt_col = tot_amt_s.reindex(kdf["trade_date"]).fillna(0.0).to_numpy() if sym == "000985.CSI" else kdf["amount"].fillna(0.0).to_numpy()
                        c_s = kdf["close"]
                        st_mv, px_map_mv = _stored_idx_series(sym, "free_float_mv")
                        st_mv = st_mv[st_mv > 0.0]
                        if sym in {"513180.SH", "511090.SH", "513630.SH"}:
                            etf_mv = etf_mv_map.get(qq_code) if use_batch_etf_mv else self._fetch_etf_float_mv(client, qq_code)
                            if etf_mv is not None:
                                mv_col: Any = (etf_mv * (c_s / last_c)).to_numpy()
                            else:
                                mv_scaled = scale_lagging_valuation_tail(kdf["trade_date"], c_s, None, st_mv, inverse_price=False, stored_close_by_date=px_map_mv)
                                mv_col = mv_scaled if mv_scaled is not None else (float(amt_col[-1]) * 18.0 * (c_s / last_c)).to_numpy()
                            if sym == "513180.SH":
                                hk_b20, hk_b60 = self._compute_hk_tech_breadth(client, list(kdf["trade_date"]), lmt=sym_idx_lmt)
                                b20_col: Any = hk_b20.reindex(kdf["trade_date"]).to_numpy() if not hk_b20.empty else np.nan
                                b60_col: Any = hk_b60.reindex(kdf["trade_date"]).to_numpy() if not hk_b60.empty else np.nan
                            else:
                                b20_col = b60_col = np.nan
                        else:
                            if obs_mv_sum > 0.0:
                                mv_col = (obs_mv_sum * (c_s / last_c)).to_numpy()
                            else:
                                mv_scaled = scale_lagging_valuation_tail(kdf["trade_date"], c_s, None, st_mv, inverse_price=False, stored_close_by_date=px_map_mv)
                                mv_col = mv_scaled if mv_scaled is not None else np.zeros(len(c_s), dtype=float)
                            b20_col = b60_col = np.nan
                        idx_frames.append(
                            pd.DataFrame(
                                {
                                    "symbol": sym, "trade_date": kdf["trade_date"], "open": kdf["open"].fillna(c_s),
                                    "high": kdf["high"].fillna(c_s), "low": kdf["low"].fillna(c_s), "close": c_s,
                                    "amount": amt_col, "pe_ttm": pe_col, "div_yield_ttm": dy_col, "free_float_mv": mv_col,
                                    "ma20_breadth_pct": b20_col, "ma60_breadth_pct": b60_col,
                                }
                            )
                        )
                        if sym == "000922.CSI" and "H00922.CSI" in csi_vals:
                            tr_v = csi_vals["H00922.CSI"].reindex(kdf["trade_date"]).dropna(subset=["close"])
                            if not tr_v.empty:
                                tr_c = tr_v["close"]
                                mv_by_dt = pd.Series(mv_col, index=kdf["trade_date"].astype(str))
                                idx_frames.append(
                                    pd.DataFrame(
                                        {
                                            "symbol": "H00922.CSI", "trade_date": tr_v.index,
                                            "open": tr_v["open"].fillna(tr_c).to_numpy(), "high": tr_v["high"].fillna(tr_c).to_numpy(),
                                            "low": tr_v["low"].fillna(tr_c).to_numpy(), "close": tr_c.to_numpy(),
                                            "amount": tr_v["amount"].fillna(pd.Series(amt_col, index=kdf["trade_date"])).fillna(0.0).to_numpy(),
                                            "pe_ttm": tr_v["pe_ttm"].to_numpy(), "div_yield_ttm": tr_v["div_yield_ttm"].to_numpy(),
                                            "free_float_mv": mv_by_dt.reindex(tr_v.index.astype(str)).ffill().fillna(0.0).to_numpy(),
                                            "ma20_breadth_pct": np.nan, "ma60_breadth_pct": np.nan,
                                        }
                                    )
                                )
                    if idx_frames:
                        store.upsert_index_bars(pd.concat(idx_frames, ignore_index=True))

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
                min_eq_win_dt = (date.fromisoformat(latest_date[:10]) - timedelta(days=int(lmt * 2.5) + 30)).isoformat() if fast_incremental else None
                eq_counts, eq_closes_map, eq_prevs_map = store.get_equity_continuity_context(min_date_for_window=min_eq_win_dt) if fast_incremental else ({}, {}, {})

                def _pull_equity(sym: str) -> pd.DataFrame:
                    qq = _ticker_to_qq_code(sym)
                    needs_full_warmup = fast_incremental and ((bool(cached_adj_map) and sym not in cached_adj_map) or (bool(eq_counts) and eq_counts.get(sym, 0) < 260))
                    sym_lmt = self.lookback_bars if needs_full_warmup else lmt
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
                                raw_adj = raw_adj * (prior_adj / max(float(raw_adj[int(ov_hits[0])]), 1e-12))
                            elif len(dts_arr) > 0 and dts_arr[0] > prior_dt:
                                raw_adj = raw_adj * prior_adj
                        adj: Any = raw_adj
                    else:
                        adj = prior_adj
                        hfq_k = self._fetch_qq_kline(client, qq, fqt="hfq", lmt=sym_lmt)
                        if not hfq_k.empty:
                            hfq_aligned = hfq_k.set_index("trade_date")["close"].reindex(raw_k["trade_date"]).ffill()
                            if hfq_aligned.notna().any():
                                calc_adj = hfq_aligned.to_numpy(dtype=float) / np.maximum(raw_k["close"].to_numpy(dtype=float), 1e-6)
                                adj = np.where(np.isfinite(calc_adj), calc_adj, prior_adj)

                    sf = raw_k["split_factor"].to_numpy(dtype=float) if "split_factor" in raw_k.columns else np.ones(len(raw_k), dtype=float)
                    code_only = sym.split(".")[0]
                    cur_mv = float(mv_lookup.get(code_only) or (float(raw_k["amount"].iloc[-1]) * 35.0))
                    last_px = max(float(raw_k["close"].iloc[-1]), 1e-6)
                    last_sf = max(float(sf[-1]) if len(sf) > 0 else 1.0, 1e-6)
                    mv_series = cur_mv * (raw_k["close"].to_numpy(dtype=float) * sf) / (last_px * last_sf)
                    prev_c = stitch_incremental_equity_prev_close(raw_k, stored_close_by_date=eq_closes_map.get(sym), stored_prev_close_by_date=eq_prevs_map.get(sym))
                    return pd.DataFrame(
                        {
                            "symbol": sym, "trade_date": raw_k["trade_date"], "open": raw_k["open"],
                            "high": raw_k["high"], "low": raw_k["low"], "close": raw_k["close"], "prev_close": prev_c,
                            "volume": raw_k["volume"], "amount": raw_k["amount"], "adj_factor": adj,
                            "free_float_mv": mv_series, "is_st": int(code_only in st_codes or "ST" in sym.upper()), "listed_days": 999,
                        }
                    )

                def _ingest_wave1_equities() -> None:
                    with ThreadPoolExecutor(max_workers=20) as eq_pool:
                        eq_list = [df for df in eq_pool.map(_pull_equity, sorted(needed_equities)) if not df.empty]
                    if eq_list:
                        store.upsert_equity_bars(pd.concat(eq_list, ignore_index=True))

                sse_idx_dates = pd.DatetimeIndex(pd.to_datetime(tot_amt_s.index)).sort_values() if not tot_amt_s.empty else pd.DatetimeIndex([])
                margin_equities: set[str] = set()
                for sp in assets:
                    if sp.asset_class == AssetClass.EQUITY:
                        margin_equities.add(sp.symbol)
                    elif sp.asset_class == AssetClass.SECTOR_BASKET and not sp.members and sp.etf_proxy:
                        margin_equities.add(sp.etf_proxy)
                    margin_equities.update(sp.members)
                    for bm in sp.sub_bucket_map.values():
                        margin_equities.update(bm)
                sorted_mrg_eqs = sorted(margin_equities)

                # Fine-grained Multi-Host Topological DAG: overlap Sina/CFFEX/CFETS/PBOC/EastMoney with Tencent equity K-lines
                with ThreadPoolExecutor(max_workers=10) as dag_pool:
                    f_idx = dag_pool.submit(_ingest_wave1_indices)
                    f_eq = dag_pool.submit(_ingest_wave1_equities)
                    f_etf = dag_pool.submit(self._ingest_live_etf_shares, client, store, latest_date)
                    f_fut = dag_pool.submit(self._ingest_all_futures, client, store, lmt=lmt)

                    def _after_indices_monetary() -> None:
                        f_idx.result()
                        self._ingest_monetary_and_hibor(client, store, latest_date, sse_idx_dates, lmt=lmt)

                    def _after_indices_options() -> None:
                        f_idx.result()
                        self._ingest_options(client, store, lmt=lmt)

                    def _after_indices_eq_margin() -> None:
                        f_idx.result()
                        self._ingest_equity_margin(client, store, sorted_mrg_eqs, lmt=lmt)

                    def _after_equities_tmt() -> None:
                        f_eq.result()
                        self._ingest_tmt_sectors(client, store, tot_amt_s, lmt=lmt)

                    def _after_equities_macro() -> None:
                        f_eq.result()
                        self._ingest_macro_and_offshore(client, store, lmt=lmt)

                    def _after_base_breadth() -> None:
                        f_idx.result()
                        f_eq.result()
                        f_etf.result()
                        self._ingest_breadth_and_margin(client, store, tot_amt_s, live_metrics, latest_date, lmt=lmt)

                    dag_tasks = [
                        f_idx,
                        f_eq,
                        f_etf,
                        f_fut,
                        dag_pool.submit(_after_indices_monetary),
                        dag_pool.submit(_after_indices_options),
                        dag_pool.submit(_after_indices_eq_margin),
                        dag_pool.submit(_after_equities_tmt),
                        dag_pool.submit(_after_equities_macro),
                        dag_pool.submit(_after_base_breadth),
                    ]
                    for fut in dag_tasks:
                        fut.result()
        finally:
            self._kline_cache = None
            self._kline_inflight.clear()
            self._rtj_text_cache.clear()
            self._rtj_inflight.clear()

        return {
            "latest_trade_date": latest_date,
            "synced_at": datetime.now(_CST).strftime("%Y-%m-%d %H:%M:%S"),
            "all_a_stock_count": live_metrics.get("total_count", 0),
            "incremental_lmt": lmt,
            "previous_max_trade_date": prev_max_dt,
        }
