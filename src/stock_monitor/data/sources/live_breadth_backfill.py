"""All-A 5,200+ stock real-time cross-section & historical hfq breadth/concentration backfill mixin."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import logging
import math
import re
from typing import Any

import httpx
import numpy as np
import pandas as pd

from stock_monitor.data.calendar import CST_TZ as _CST
from stock_monitor.data.continuity import (
    compute_exact_limit_masks,
    compute_mid10_50_conc_pct,
    deduplicate_active_all_a_snapshot,
    resolve_all_a_qq_prefix,
)
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.domain.constituent_panels import (
    BREADTH_STRATIFIED_PANEL,
    BROAD_ETF_SHARE_CODES,
    DIVIDEND_CONSTITUENT_PANEL,
)
from stock_monitor.operators.microstructure import compute_mean_pairwise_corr

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": "https://finance.sina.com.cn/",
}

_DIVIDEND_SAMPLE_TICKERS: tuple[str, ...] = DIVIDEND_CONSTITUENT_PANEL
_BROAD_ETF_SHARE_CODES: tuple[tuple[str, str], ...] = BROAD_ETF_SHARE_CODES
_BREADTH_SAMPLE_TICKERS: tuple[str, ...] = BREADTH_STRATIFIED_PANEL

_RE_CASH_10 = re.compile(r"(?:10\s*)?派\s*([0-9]+(?:\.[0-9]+)?)")
_RE_SONG_10 = re.compile(r"送\s*([0-9]+(?:\.[0-9]+)?)")
_RE_ZHUAN_10 = re.compile(r"转(?:增)?\s*([0-9]+(?:\.[0-9]+)?)")


def _build_all_a_candidate_qq_codes() -> list[str]:
    codes: list[str] = []
    for rng, pfx in (
        (range(600000, 601000), "sh"),
        (range(601000, 602000), "sh"),
        (range(603000, 604000), "sh"),
        (range(605000, 605600), "sh"),
        (range(688001, 689015), "sh"),
        (range(1, 2000), "sz"),
        (range(2001, 3100), "sz"),
        (range(300001, 301700), "sz"),
        (range(430001, 430760), "bj"),
        (range(830770, 840000), "bj"),
        (range(870001, 874000), "bj"),
        (range(920000, 921000), "bj"),
    ):
        codes.extend(f"{pfx}{i:06d}" for i in rng)
    return codes


def _extract_corp_action(raw_info: Any) -> tuple[float, float]:
    """Parse Tencent `r[6]` corporate-action dict into `(cash_div_per_share, split_multiplier)`."""
    if not isinstance(raw_info, dict) or not raw_info:
        return 0.0, 1.0
    txt = str(raw_info.get("FHcontent") or raw_info.get("fh_content") or "")
    cash_10 = 0.0
    fh_sh = raw_info.get("fh_sh")
    if fh_sh not in (None, "", "0", 0):
        try:
            cash_10 = float(fh_sh)
        except ValueError:
            cash_10 = 0.0
    elif txt:
        m_c = _RE_CASH_10.search(txt)
        if m_c:
            cash_10 = float(m_c.group(1))

    song_10 = 0.0
    if raw_info.get("sg") not in (None, "", "0", 0):
        try:
            song_10 = float(raw_info["sg"])
        except ValueError:
            song_10 = 0.0
    elif txt:
        m_s = _RE_SONG_10.search(txt)
        if m_s:
            song_10 = float(m_s.group(1))

    zhuan_10 = 0.0
    if raw_info.get("zz") not in (None, "", "0", 0):
        try:
            zhuan_10 = float(raw_info["zz"])
        except ValueError:
            zhuan_10 = 0.0
    elif txt:
        m_z = _RE_ZHUAN_10.search(txt)
        if m_z:
            zhuan_10 = float(m_z.group(1))

    split_mult = 1.0 + max(0.0, song_10 + zhuan_10) / 10.0
    div_ps = max(0.0, cash_10) / 10.0
    return div_ps, split_mult


def _recompute_corporate_factors(df: pd.DataFrame) -> pd.DataFrame:
    """Compute exact multiplicative `adj_factor` and `split_factor` from chronological raw bars."""
    n = len(df)
    if n == 0:
        df["adj_factor"] = pd.Series(dtype=float)
        df["split_factor"] = pd.Series(dtype=float)
        df["p_ref"] = pd.Series(dtype=float)
        return df
    closes = df["close"].to_numpy(dtype=np.float64)
    divs = df["_div_ps"].to_numpy(dtype=np.float64)
    s_steps = df["_split_step"].to_numpy(dtype=np.float64)
    af = np.ones(n, dtype=np.float64)
    sf = np.ones(n, dtype=np.float64)
    p_ref_arr = np.full(n, np.nan, dtype=np.float64)
    for i in range(1, n):
        s_i = s_steps[i] if s_steps[i] > 0.0 else 1.0
        d_i = divs[i] if divs[i] > 0.0 else 0.0
        sf[i] = sf[i - 1] * s_i
        if (s_i != 1.0 or d_i > 0.0) and closes[i - 1] > d_i + 1e-6:
            p_ref = (closes[i - 1] - d_i) / s_i
            p_ref_arr[i] = p_ref
            af[i] = af[i - 1] * (closes[i - 1] / p_ref)
        else:
            p_ref_arr[i] = closes[i - 1] if (s_i == 1.0 and d_i <= 0.0) else np.nan
            af[i] = af[i - 1] * s_i
    df["adj_factor"] = af
    df["split_factor"] = sf
    df["p_ref"] = p_ref_arr
    return df


def _parse_qq_kline_payload(
    payload: dict[str, Any],
    qq_code: str,
    fqt: str = "",
    *,
    keep_corp_cols: bool = False,
) -> pd.DataFrame:
    data = (payload.get("data") or {}).get(qq_code)
    if not isinstance(data, dict):
        return pd.DataFrame()
    if fqt == "hfq":
        key_order = ["hfqday", "day", "qfqday"]
    elif fqt == "qfq":
        key_order = ["qfqday", "day", "hfqday"]
    else:
        key_order = ["day", "qfqday", "hfqday"]
    rows = None
    used_key = ""
    for k in key_order:
        if isinstance(data.get(k), list) and data[k]:
            rows = data[k]
            used_key = k
            break
    if not rows:
        return pd.DataFrame()

    is_raw_day = used_key == "day"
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
        elif qq_code.startswith(("sh000", "sz399", "bj899", "hkHS")):
            amt_v = 0.0
        else:
            amt_v = vol_v * c_v * 100.0
        div_ps, split_step = _extract_corp_action(r[6]) if (is_raw_day and len(r) > 6) else (0.0, 1.0)
        parsed.append(
            {
                "trade_date": str(r[0]),
                "open": o_v,
                "close": c_v,
                "high": h_v,
                "low": l_v,
                "volume": vol_v,
                "amount": amt_v,
                "_div_ps": div_ps,
                "_split_step": split_step,
            }
        )
    df = pd.DataFrame(parsed)
    if df.empty:
        return df
    df = df.sort_values("trade_date").reset_index(drop=True)
    df = _recompute_corporate_factors(df)
    if not keep_corp_cols:
        df = df.drop(columns=["_div_ps", "_split_step"])
    return df


class LiveBreadthBackfillMixin:
    """Mixin providing live 5,200-stock cross-section and 1350-day full-market hfq breadth backfill."""

    def _fetch_all_a_realtime_snapshot(self, client: httpx.Client) -> pd.DataFrame:
        """Fetch live real-time snapshot across all ~5,400+ active SH/SZ/BJ A-shares via batch quote requests."""
        candidates = _build_all_a_candidate_qq_codes()
        chunks = [candidates[i : i + 750] for i in range(0, len(candidates), 750)]

        def _fetch_batch(batch_codes: list[str]) -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = []
            try:
                txt = self._get_with_retry(client, "https://qt.gtimg.cn/q=" + ",".join(batch_codes)).text
            except Exception as exc:
                logger.debug("Batch snapshot request failed: %s", exc)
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
                            "quote_date": re.sub(r"\D", "", str(p[30]))[:8] if len(p) > 30 else "",
                        }
                    )
                except ValueError:
                    continue
            return out

        rows: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=16) as pool:
            for part in pool.map(_fetch_batch, chunks):
                rows.extend(part)
        return deduplicate_active_all_a_snapshot(pd.DataFrame(rows))

    def _compute_live_cross_section(self, snap_a: pd.DataFrame) -> dict[str, Any]:
        snap_a = deduplicate_active_all_a_snapshot(snap_a)
        if snap_a.empty:
            return {"total_count": 5100, "median_pe": None, "mv_by_code": {}, "zt_codes": []}

        n_tot = len(snap_a)
        chg = snap_a["chg_pct"]
        amt = snap_a["amount"]
        n_up = int((chg > 0).sum())
        n_dn = int((chg < 0).sum())

        # Exact exchange-published limit-up (zt_px) and limit-down (dt_px) prices from qt.gtimg.cn!
        is_st = snap_a["name"].str.upper().str.contains("ST", na=False)
        zt_col = snap_a["zt_px"] if "zt_px" in snap_a.columns else pd.Series(0.0, index=snap_a.index)
        dt_col = snap_a["dt_px"] if "dt_px" in snap_a.columns else pd.Series(0.0, index=snap_a.index)
        has_limits = (zt_col > 0) & (dt_col > 0)
        eps = 0.004
        is_zt = has_limits & (snap_a["close"] >= zt_col - eps)
        is_dt = has_limits & (snap_a["close"] <= dt_col + eps)
        touched_zt = has_limits & (snap_a["high"] >= zt_col - eps)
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

        sorted_amts = np.sort(amt.to_numpy(dtype=float))
        denom_amt = max(tot_amt, 1.0)
        k1 = max(1, int(math.ceil(n_tot * 0.01)))
        k5 = max(1, int(math.ceil(n_tot * 0.05)))
        k10 = max(1, int(math.ceil(n_tot * 0.10)))
        kb50 = max(1, n_tot // 2)
        top1_pct = 100.0 * float(sorted_amts[-k1:].sum()) / denom_amt
        top5_pct = 100.0 * float(sorted_amts[-k5:].sum()) / denom_amt
        top10_pct = 100.0 * float(sorted_amts[-k10:].sum()) / denom_amt
        bot50_pct = 100.0 * float(sorted_amts[:kb50].sum()) / denom_amt
        mid10_50_pct = compute_mid10_50_conc_pct(round(top10_pct, 2), round(bot50_pct, 2), ndigits=2)

        illiq_vals = (chg.abs() / 100.0) / (amt / 1e8).replace(0.0, np.nan)
        illiq = float(illiq_vals.clip(upper=2.0).median())

        pe = snap_a["pe_ttm"]
        mv_col = snap_a["free_float_mv"]
        valid_mask = (pe > 0) & (pe < 500) & (mv_col > 0)
        if valid_mask.any():
            # Aggregate float-cap weighted harmonic PE: Sum(MV) / Sum(MV / PE)
            agg_pe: float | None = round(float(mv_col[valid_mask].sum() / (mv_col[valid_mask] / pe[valid_mask]).sum()), 2)
        else:
            agg_pe = None
        mv_map = dict(zip(snap_a["code"].astype(str), snap_a["free_float_mv"].astype(float)))
        st_codes = set(snap_a.loc[is_st, "code"].astype(str))
        zt_codes = sorted(snap_a.loc[is_zt & (~is_st), "code"].astype(str).tolist())
        return {
            "total_count": n_tot,
            "adv_count": n_up,
            "dec_count": n_dn,
            "trin": float(np.clip(trin, 0.25, 4.5)),
            "turnover_pct": round(turnover_pct, 3),
            "top1_conc_pct": round(top1_pct, 2),
            "top5_conc_pct": round(top5_pct, 2),
            "top10_conc_pct": round(top10_pct, 2),
            "mid10_50_conc_pct": mid10_50_pct,
            "bottom50_conc_pct": round(bot50_pct, 2),
            "amihud_illiq": round(illiq, 6),
            "limit_up_count": zt_cnt,
            "limit_down_count": dt_cnt,
            "broken_limit_rate_pct": round(100.0 * broken_cnt / touched_cnt, 2) if touched_cnt > 0 else None,
            "median_pe": agg_pe,
            "mv_by_code": mv_map,
            "st_codes": st_codes,
            "zt_codes": zt_codes,
        }

    def backfill_full_market_breadth(
        self,
        store: SQLiteStore,
        *,
        max_workers: int = 24,
        _fetch_fn: Any = None,
    ) -> dict[str, Any]:
        """Fetch multi-chunk `hfq` daily bars across all ~5,200 active A-shares and compute exact daily Top-5% concentration & breadth."""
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

            qq_items: list[tuple[str, float, bool]] = []
            for raw_c in snap_a["code"].astype(str):
                pfx = resolve_all_a_qq_prefix(raw_c)
                if raw_c.startswith(("4", "8", "92")):
                    lim_r = 0.30
                elif raw_c.startswith(("688", "689", "300", "301")):
                    lim_r = 0.20
                else:
                    lim_r = 0.10
                qq_items.append((f"{pfx}{raw_c}", lim_r, raw_c in st_codes))

            def _pull_two_chunk(qq: str) -> tuple[str, pd.DataFrame]:
                frames_q: list[pd.DataFrame] = []
                try:
                    r_rec = self._get_with_retry(
                        pool_client,
                        f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?param={qq},day,,,850,",
                        retries=2,
                    ).json()
                    df_rec = _parse_qq_kline_payload(r_rec, qq, fqt="", keep_corp_cols=True)
                    if not df_rec.empty:
                        frames_q.append(df_rec)
                        cur_first_dt = str(df_rec["trade_date"].iloc[0])[:10]
                        for _ in range(3):
                            if cur_first_dt <= warmup_start_dt:
                                break
                            end_old_dt = (date.fromisoformat(cur_first_dt) + timedelta(days=5)).isoformat()
                            r_old = self._get_with_retry(
                                pool_client,
                                f"https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?param={qq},day,{warmup_start_dt},{end_old_dt},640,",
                                retries=2,
                            ).json()
                            df_old = _parse_qq_kline_payload(r_old, qq, fqt="", keep_corp_cols=True)
                            if df_old.empty:
                                break
                            new_first_dt = str(df_old["trade_date"].iloc[0])[:10]
                            if new_first_dt >= cur_first_dt:
                                break
                            frames_q.append(df_old)
                            cur_first_dt = new_first_dt
                except Exception as exc:
                    logger.warning("Multi-chunk kline fetch truncated for %s: %s", qq, exc)
                if not frames_q:
                    return qq, pd.DataFrame()
                merged_q = (
                    pd.concat(list(reversed(frames_q)), ignore_index=True)
                    .drop_duplicates(subset=["trade_date"], keep="last")
                    .sort_values("trade_date")
                    .reset_index(drop=True)
                )
                merged_q = _recompute_corporate_factors(merged_q).drop(columns=["_div_ps", "_split_step"])
                return qq, merged_q

            worker_fn = _fetch_fn if _fetch_fn is not None else _pull_two_chunk
            qq_list = [q for q, _, _ in qq_items]
            meta_lookup = {q: (lim_r, is_st_f) for q, lim_r, is_st_f in qq_items}
            pulled: list[tuple[str, float, bool, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = []
            missing_qq: list[str] = []
            all_dt_set: set[str] = set(target_dates)

            with ThreadPoolExecutor(max_workers=max_workers) as ex:
                for qq_code, kdf in ex.map(worker_fn, qq_list):
                    if kdf.empty:
                        missing_qq.append(qq_code)
                        continue
                    d_arr = kdf["trade_date"].astype(str).to_numpy()
                    all_dt_set.update(d_arr.tolist())
                    raw_c = kdf["close"].to_numpy(dtype=float)
                    raw_h = kdf["high"].to_numpy(dtype=float)
                    af_arr = kdf["adj_factor"].to_numpy(dtype=float) if "adj_factor" in kdf.columns else np.ones(len(kdf), dtype=float)
                    if "p_ref" in kdf.columns:
                        pref_a = kdf["p_ref"].to_numpy(dtype=float)
                    else:
                        pref_a = np.full(len(raw_c), np.nan, dtype=float)
                        if len(raw_c) > 1:
                            pref_a[1:] = raw_c[:-1]
                    lim_r, is_st_f = meta_lookup.get(qq_code, (0.10, False))
                    pulled.append(
                        (
                            qq_code, lim_r, is_st_f, d_arr,
                            kdf["open"].to_numpy(dtype=float) * af_arr,
                            raw_c * af_arr,
                            raw_h * af_arr,
                            kdf["low"].to_numpy(dtype=float) * af_arr,
                            kdf["amount"].to_numpy(dtype=float),
                            raw_c, raw_h, pref_a,
                        )
                    )

        if missing_qq:
            n_sh = sum(1 for q in missing_qq if q.startswith("sh"))
            n_sz = sum(1 for q in missing_qq if q.startswith("sz"))
            n_bj = sum(1 for q in missing_qq if q.startswith("bj"))
            n_920 = sum(1 for q in missing_qq if q.startswith("bj920"))
            logger.info("Breadth backfill %d/%d pulled (missing=%d: sh=%d sz=%d bj=%d [920=%d])", len(pulled), len(snap_a), len(missing_qq), n_sh, n_sz, n_bj, n_920)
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
        raw_close_mat = np.full((n_t, n_s), np.nan, dtype=np.float64)
        raw_high_mat = np.full((n_t, n_s), np.nan, dtype=np.float64)
        ref_px_mat = np.full((n_t, n_s), np.nan, dtype=np.float64)
        amt_mat = np.zeros((n_t, n_s), dtype=np.float64)
        lim_vec = np.empty(n_s, dtype=np.float64)
        st_vec = np.zeros(n_s, dtype=bool)
        first_valid_rows = np.full(n_s, n_t, dtype=np.int64)

        for j, (_qq, lim_v, is_st_f, d_arr, o_a, c_a, h_a, l_a, am_a, rc_a, rh_a, pr_a) in enumerate(pulled):
            r_idx = np.fromiter((dt_to_idx[d] for d in d_arr), dtype=np.int64, count=len(d_arr))
            open_mat[r_idx, j] = o_a
            close_mat[r_idx, j] = c_a
            high_mat[r_idx, j] = h_a
            low_mat[r_idx, j] = l_a
            raw_close_mat[r_idx, j] = rc_a
            raw_high_mat[r_idx, j] = rh_a
            ref_px_mat[r_idx, j] = pr_a
            amt_mat[r_idx, j] = am_a
            lim_vec[j] = lim_v
            st_vec[j] = is_st_f
            if len(r_idx) > 0:
                first_valid_rows[j] = int(r_idx.min())

        active = (amt_mat > 0.0) & np.isfinite(close_mat) & (close_mat > 0.0)
        close_df = pd.DataFrame(close_mat)
        close_ffill = close_df.ffill().to_numpy()
        prev_close = np.roll(close_ffill, 1, axis=0)
        prev_close[0, :] = open_mat[0, :]

        valid_ret = active & np.isfinite(prev_close) & (prev_close > 0.0)
        ret_mat = np.where(valid_ret, close_mat / np.maximum(prev_close, 1e-8) - 1.0, np.nan)

        tot_cnt = active.sum(axis=1).astype(int)
        adv_cnt = (active & (ret_mat > 1e-6)).sum(axis=1).astype(int)
        dec_cnt = np.minimum((active & (ret_mat < -1e-6)).sum(axis=1).astype(int), tot_cnt - adv_cnt)

        # Limit-lock-adjusted TRIN across full universe (both count and turnover exclude one-word limit locks)
        unlocked = active & (high_mat > low_mat * (1.0 + 1e-6))
        use_mask = np.where(unlocked.any(axis=1)[:, None], unlocked, active)
        adv_unlk = (use_mask & (ret_mat > 1e-6)).sum(axis=1)
        dec_unlk = (use_mask & (ret_mat < -1e-6)).sum(axis=1)
        amt_up = np.where(use_mask & (ret_mat > 1e-6), amt_mat, 0.0).sum(axis=1)
        amt_dn = np.where(use_mask & (ret_mat < -1e-6), amt_mat, 0.0).sum(axis=1)
        trin_arr = np.clip(
            (np.maximum(adv_unlk, 1) / np.maximum(dec_unlk, 1)) / (np.maximum(amt_up, 1.0) / np.maximum(amt_dn, 1.0)),
            0.25,
            4.5,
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

        # Exact Top-1% / 5% / 10% / 10%-50% & Bottom-50% Turnover Concentration, Median Amihud ILLIQ, and Limit-Up Ecosystem
        top1_arr = np.full(n_t, np.nan, dtype=np.float64)
        top5_arr = np.full(n_t, np.nan, dtype=np.float64)
        top10_arr = np.full(n_t, np.nan, dtype=np.float64)
        mid10_50_arr = np.full(n_t, np.nan, dtype=np.float64)
        bot50_arr = np.full(n_t, np.nan, dtype=np.float64)
        illiq_arr = np.full(n_t, np.nan, dtype=np.float64)
        # Note: Tencent K-lines omit historical daily ST flags, so current `st_codes` is applied across history
        zt_mask, dt_mask, touch_zt = compute_exact_limit_masks(
            raw_close=raw_close_mat,
            raw_high=raw_high_mat,
            ref_price=ref_px_mat,
            active=active,
            limit_pct_vec=lim_vec,
            is_st_vec=st_vec,
            first_valid_rows=first_valid_rows,
        )
        zt_cnt = zt_mask.sum(axis=1).astype(int)
        dt_cnt = dt_mask.sum(axis=1).astype(int)
        touch_cnt = touch_zt.sum(axis=1).astype(int)
        broken_arr = np.where(touch_cnt > 0, 100.0 * np.maximum(touch_cnt - zt_cnt, 0) / np.maximum(touch_cnt, 1), np.nan)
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
                s_row = np.sort(row_amts)
                k1 = max(1, int(math.ceil(0.01 * n_act)))
                k5 = max(1, int(math.ceil(0.05 * n_act)))
                k10 = max(1, int(math.ceil(0.10 * n_act)))
                kb50 = max(1, n_act // 2)
                top1_arr[r_i] = round(100.0 * float(s_row[-k1:].sum()) / s_tot, 4)
                top5_arr[r_i] = round(100.0 * float(s_row[-k5:].sum()) / s_tot, 4)
                top10_arr[r_i] = round(100.0 * float(s_row[-k10:].sum()) / s_tot, 4)
                bot50_arr[r_i] = round(100.0 * float(s_row[:kb50].sum()) / s_tot, 4)
                mid10_50_arr[r_i] = round(max(0.0, 100.0 - top10_arr[r_i] - bot50_arr[r_i]), 4)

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

        pcorr_full = compute_mean_pairwise_corr(pd.DataFrame(ret_mat), window=40).to_numpy()[f_idx]
        ex_pcorr = _ex_col("pairwise_corr", np.nan)
        pcorr_arr = np.where(np.isfinite(pcorr_full), np.round(pcorr_full, 4), ex_pcorr)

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
                "free_float_turnover_pct": _ex_col("free_float_turnover_pct", np.nan),
                "amihud_illiq": pd.Series(illiq_arr[f_idx]).ffill().to_numpy(),
                "top1_conc_pct": top1_arr[f_idx],
                "top5_conc_pct": top5_arr[f_idx],
                "top10_conc_pct": top10_arr[f_idx],
                "mid10_50_conc_pct": mid10_50_arr[f_idx],
                "bottom50_conc_pct": bot50_arr[f_idx],
                "pairwise_corr": pcorr_arr,
                "margin_buy_ratio_pct": _ex_col("margin_buy_ratio_pct", np.nan),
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
