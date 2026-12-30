"""CFFEX daily CSV/Top-20 XML, Sina dated futures & SSE ETF Options live sync mixin."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import json
import logging
import math
import re
from typing import Any
import xml.etree.ElementTree as ET

import httpx
import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

from stock_monitor.data.calendar import CST_TZ as _CST, is_cn_trading_day
from stock_monitor.data.continuity import carry_forward_positive_series
from stock_monitor.data.sources.live_calendar_policy import (
    _active_cffex_contracts,
    _active_commodity_contracts,
    _listed_cffex_yymms,
    _seasonal_expected_div_pts,
    _sse_option_expiry_date,
)
from stock_monitor.data.sources.live_options_backfill import (
    _UND_DIV_YIELD,
    _bs_delta,
    _bs_iv,
    _listed_sse_option_yymms,
)
from stock_monitor.data.sqlite_store import SQLiteStore

_CFFEX_INDEX_SPECS: dict[str, str] = {
    "IH": "sh000016",
    "IF": "sh000300",
    "IC": "sh000905",
    "IM": "sh000852",
}

_SINA_COMMODITIES: tuple[str, ...] = (
    "CU", "AU", "RB", "HC", "JM", "J", "SC", "SI", "AL", "FG", "SA", "MA", "TA",
)


def _parse_sina_futures_jsonp(text: str) -> pd.DataFrame:
    m = re.search(r"\((\[.*\])\)", text, re.DOTALL)
    if not m:
        return pd.DataFrame()
    arr = json.loads(m.group(1))
    if not arr:
        return pd.DataFrame()
    df = pd.DataFrame(arr)
    dt_col = "d" if "d" in df.columns else "date"
    o_col = "o" if "o" in df.columns else "open"
    h_col = "h" if "h" in df.columns else "high"
    l_col = "l" if "l" in df.columns else "low"
    c_col = "c" if "c" in df.columns else "close"
    v_col = "v" if "v" in df.columns else "volume"
    p_col = "p" if "p" in df.columns else "position"
    return pd.DataFrame(
        {
            "trade_date": df[dt_col].astype(str),
            "open": pd.to_numeric(df[o_col], errors="coerce"),
            "high": pd.to_numeric(df[h_col], errors="coerce"),
            "low": pd.to_numeric(df[l_col], errors="coerce"),
            "close": pd.to_numeric(df[c_col], errors="coerce"),
            "volume": pd.to_numeric(df.get(v_col, 0.0), errors="coerce").fillna(0.0),
            "oi": pd.to_numeric(df.get(p_col, 0.0), errors="coerce").fillna(0.0),
        }
    ).dropna(subset=["trade_date", "close"])


class LiveDerivativesSyncMixin:
    """Mixin handling CFFEX index/bond futures, commodity term structure, and SSE ETF options."""

    def _fetch_cffex_rtj_on_date(self, client: httpx.Client, dt_iso: str) -> tuple[dict[str, float], dict[str, float]]:
        """Fetch official CFFEX daily settlement CSV `{yyyymmdd}_1.csv` for per-contract OI & MO CSI1000 Option PCR."""
        contract_oi: dict[str, float] = {}
        mo_stats: dict[str, float] = {}
        try:
            if hasattr(self, "_fetch_cffex_rtj_text"):
                raw_txt = self._fetch_cffex_rtj_text(client, dt_iso)
            else:
                ymd = date.fromisoformat(dt_iso[:10]).strftime("%Y%m%d")
                r = self._get_with_retry(client, f"http://www.cffex.com.cn/sj/hqsj/rtj/{ymd[:6]}/{ymd[6:]}/{ymd}_1.csv", retries=2)
                raw_txt = (r.content.decode("gbk", errors="ignore") if getattr(r, "content", None) else r.text) if r.status_code == 200 else ""
            if not raw_txt:
                return contract_oi, mo_stats
            c_vol = p_vol = c_oi = p_oi = 0.0
            for ln in raw_txt.splitlines()[1:]:
                cols = [x.strip() for x in ln.split(",")]
                if len(cols) < 10:
                    continue
                cid = cols[0].upper()
                try:
                    vol = float(cols[4] or 0.0)
                    oi = float(cols[6] or 0.0)
                except ValueError:
                    continue
                if re.match(r"^(IH|IF|IC|IM|TL|T|TS)\d{4}$", cid) and oi > 0:
                    contract_oi[cid] = oi
                elif cid.startswith("MO") and "-C-" in cid:
                    c_vol += vol
                    c_oi += oi
                elif cid.startswith("MO") and "-P-" in cid:
                    p_vol += vol
                    p_oi += oi
            if (c_vol + p_vol) > 0 and (c_oi + p_oi) > 0:
                mo_stats = {
                    "volume_pcr": round(p_vol / max(c_vol, 1.0), 3),
                    "oi_pcr": round(p_oi / max(c_oi, 1.0), 3),
                }
        except Exception as exc:
            logger.debug("CFFEX rtj CSV fetch skipped on %s: %s", dt_iso, exc)
            return contract_oi, mo_stats
        return contract_oi, mo_stats

    def _fetch_cffex_xml_on_date(
        self,
        client: httpx.Client,
        product: str,
        dt_iso: str,
    ) -> tuple[str, float, float, float] | None:
        """Parse CFFEX Top-20 member XML matched strictly to the same contract set's single-sided OI."""
        try:
            d_obj = date.fromisoformat(dt_iso[:10])
            path = f"{d_obj.strftime('%Y%m')}/{d_obj.strftime('%d')}/{product}.xml"
            # CFFEX seat XML endpoint only serves HTTP (TLS port 443 times out)
            r = self._get_with_retry(client, f"http://www.cffex.com.cn/sj/ccpm/{path}", retries=2)
            if r.status_code != 200 or "<positionRank" not in r.text:
                return None
            root = ET.fromstring(r.text)
            seen: set[tuple[str, str, str]] = set()
            by_inst: dict[str, dict[str, float]] = {}
            for node in root.findall(".//data"):
                inst = (node.findtext("instrumentid") or node.findtext("instrumentId") or product).strip().upper()
                dtype = (node.findtext("datatypeid") or "").strip()
                rk_s = (node.findtext("rank") or "").strip()
                if dtype not in {"1", "2"}:
                    continue
                if rk_s:
                    try:
                        rk_i = int(rk_s)
                        if rk_i < 1 or rk_i > 20:
                            continue
                    except ValueError:
                        continue
                dedup_key = (inst, dtype, rk_s or str(len(seen)))
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)
                vol = float((node.findtext("volume") or "0").strip() or 0.0)
                slot = by_inst.setdefault(inst, {"1": 0.0, "2": 0.0})
                slot[dtype] += vol

            if not by_inst:
                return None

            rtj_oi, _ = self._fetch_cffex_rtj_on_date(client, dt_iso)
            matched_insts = [inst for inst in by_inst if inst in rtj_oi and rtj_oi[inst] > 0]
            if matched_insts:
                tot_oi = sum(rtj_oi[i] for i in matched_insts)
                l_sum = min(sum(by_inst[i]["1"] for i in matched_insts), tot_oi)
                s_sum = min(sum(by_inst[i]["2"] for i in matched_insts), tot_oi)
                if l_sum > 0 and s_sum > 0:
                    return dt_iso[:10], l_sum, s_sum, tot_oi

            # Fallback when rtj CSV unavailable: pick ONLY the single dominant front contract (never sum 4 contracts against 1 OI!)
            front_yymm, _, _, _ = _active_cffex_contracts(d_obj)
            pref_inst = f"{product.upper()}{front_yymm}"
            chosen = pref_inst if pref_inst in by_inst else max(by_inst.keys(), key=lambda k: by_inst[k]["1"] + by_inst[k]["2"])
            l_one = by_inst[chosen]["1"]
            s_one = by_inst[chosen]["2"]
            if l_one > 0 and s_one > 0:
                return dt_iso[:10], l_one, s_one, 0.0
        except Exception as exc:
            logger.debug("CFFEX Top-20 XML fetch skipped for %s on %s: %s", product, dt_iso, exc)
            return None
        return None

    def _fetch_cffex_member_net_short(
        self,
        client: httpx.Client,
        product: str = "IM",
        ref_date: str | None = None,
    ) -> tuple[str, float, float, float] | None:
        base_dt = date.fromisoformat(ref_date[:10]) if ref_date else datetime.now(_CST).date()
        for back in range(0, 7):
            dt = base_dt - timedelta(days=back)
            if not is_cn_trading_day(dt):
                continue
            hit = self._fetch_cffex_xml_on_date(client, product, dt.isoformat())
            if hit is not None:
                return hit
        return None

    def _fetch_sse_options_live(self, client: httpx.Client) -> dict[str, dict[str, float]]:
        """Fetch live SSE ETF options (510300, 510500, 588000) across all 4 listed expiries via Sina Option HQ."""
        yymms = _listed_sse_option_yymms()
        und_map = {"510300.SH": "510300", "510500.SH": "510500", "588000.SH": "588000"}
        list_keys = [f"OP_{side}_{code}{ym}" for code in und_map.values() for ym in yymms for side in ("UP", "DOWN")]
        try:
            r_lists = self._get_with_retry(client, "https://hq.sinajs.cn/list=" + ",".join(list_keys)).text
        except Exception as exc:
            logger.debug("Sina option contract list fetch failed: %s", exc)
            return {}

        contracts_by_und: dict[str, dict[str, list[str]]] = {
            u: {"call": [], "put": []} for u in und_map
        }
        for line in r_lists.splitlines():
            if '="' not in line:
                continue
            lhs, rhs = line.split('="', 1)
            ops = [x for x in rhs.rstrip('";').split(",") if x.startswith("CON_OP_")]
            for u_sym, code in und_map.items():
                if f"OP_UP_{code}" in lhs:
                    contracts_by_und[u_sym]["call"].extend(ops)
                elif f"OP_DOWN_{code}" in lhs:
                    contracts_by_und[u_sym]["put"].extend(ops)

        all_query_ids: list[str] = []
        for d in contracts_by_und.values():
            for op_id in d["call"] + d["put"]:
                all_query_ids.append(op_id)
                all_query_ids.append(op_id.replace("CON_OP_", "CON_SO_"))
        if not all_query_ids:
            return {}

        raw_map: dict[str, str] = {}
        batches = [all_query_ids[i : i + 120] for i in range(0, len(all_query_ids), 120)]

        def _pull_opt_batch(batch_ids: list[str]) -> list[tuple[str, str]]:
            pairs: list[tuple[str, str]] = []
            try:
                rt = self._get_with_retry(client, "https://hq.sinajs.cn/list=" + ",".join(batch_ids)).text
                for ln in rt.splitlines():
                    if '="' in ln:
                        k_part, v_part = ln.split('="', 1)
                        pairs.append((k_part.split("hq_str_")[-1].strip(), v_part.rstrip('";')))
            except Exception as exc:
                logger.debug("Sina option quote batch skipped: %s", exc)
            return pairs

        with ThreadPoolExecutor(max_workers=min(6, len(batches))) as pool:
            for part in pool.map(_pull_opt_batch, batches):
                raw_map.update(part)

        out: dict[str, dict[str, float]] = {}
        for u_sym, cp_dict in contracts_by_und.items():
            c_vol = p_vol = c_oi = p_oi = 0.0
            atm_ivs: list[tuple[float, float]] = []
            call_25d_ivs: list[float] = []
            put_25d_ivs: list[float] = []
            q_div = _UND_DIV_YIELD.get(u_sym, 0.0)
            is_call_map = {"call": True, "put": False}

            for side, is_c in is_call_map.items():
                for op_id in cp_dict[side]:
                    so_id = op_id.replace("CON_OP_", "CON_SO_")
                    op_str = raw_map.get(op_id, "")
                    so_str = raw_map.get(so_id, "")
                    if not op_str or not so_str:
                        continue
                    op_p = op_str.split(",")
                    so_p = so_str.split(",")
                    if len(op_p) < 43 or len(so_p) < 12:
                        continue
                    adj_flag = so_p[16].strip() if len(so_p) > 16 else "M"
                    if adj_flag not in {"", "M", "A", "B"}:
                        continue
                    try:
                        oi = float(op_p[5] or 0.0)
                        vol = float(op_p[41] or 0.0)
                        bid = float(op_p[1] or 0.0)
                        last_px = float(op_p[2] or 0.0)
                        ask = float(op_p[3] or 0.0)
                        strike = float(op_p[7] or (so_p[13] if len(so_p) > 13 else 0.0) or 0.0)
                        dte = float(op_p[47] or 0.0) if len(op_p) > 47 else 0.0
                        spot = float(op_p[49] or 0.0) if len(op_p) > 49 else 0.0
                    except ValueError:
                        continue
                    px = 0.5 * (bid + ask) if (bid > 0.0 and ask > 0.0 and (ask - bid) <= 0.25 * max(ask, 0.01)) else last_px
                    iv_dec = (
                        _bs_iv(px, spot, strike, max(dte, 3.0) / 365.0, 0.018, is_c, q=q_div)
                        if (px > 0.0 and spot > 0.0 and strike > 0.0 and dte >= 2.0)
                        else None
                    )
                    if iv_dec is not None:
                        iv_pct = iv_dec * 100.0
                        delta = _bs_delta(spot, strike, max(dte, 3.0) / 365.0, 0.018, iv_dec, is_c, q=q_div)
                    else:
                        try:
                            delta = float(so_p[5] or 0.0)
                            iv_pct = float(so_p[9] or 0.0) * 100.0
                        except ValueError:
                            continue
                    if is_c:
                        c_vol += vol
                        c_oi += oi
                        if 0.15 <= delta <= 0.38 and 3.0 < iv_pct < 120.0:
                            call_25d_ivs.append(iv_pct)
                    else:
                        p_vol += vol
                        p_oi += oi
                        if -0.38 <= delta <= -0.15 and 3.0 < iv_pct < 120.0:
                            put_25d_ivs.append(iv_pct)
                    if 0.30 <= abs(delta) <= 0.62 and 3.0 < iv_pct < 120.0:
                        atm_ivs.append((iv_pct, max(oi, 1.0)))
                    elif 0.18 <= abs(delta) <= 0.70 and 3.0 < iv_pct < 120.0 and not atm_ivs:
                        atm_ivs.append((iv_pct, max(oi, 1.0)))

            if not atm_ivs:
                continue
            ivix = sum(v * w for v, w in atm_ivs) / sum(w for _, w in atm_ivs)
            c25 = float(np.median(call_25d_ivs)) if call_25d_ivs else ivix
            p25 = float(np.median(put_25d_ivs)) if put_25d_ivs else ivix
            out[u_sym] = {
                "ivix": round(float(ivix), 2),
                "volume_pcr": round(p_vol / max(c_vol, 1.0), 3),
                "oi_pcr": round(p_oi / max(c_oi, 1.0), 3),
                "skew_25d": round(c25 - p25, 2),
            }
        return out

    def _ingest_all_futures(self, client: httpx.Client, store: SQLiteStore, lmt: int) -> None:
        fut_frames: list[pd.DataFrame] = []
        existing_fut = store.read_futures_daily(list(_CFFEX_INDEX_SPECS.keys()) + ["NHCI"])

        def _stored_col_map(sym_code: str, col: str) -> dict[str, float] | None:
            if existing_fut.empty or col not in existing_fut.columns:
                return None
            sub = existing_fut[existing_fut["symbol"] == sym_code]
            return None if sub.empty else sub.assign(_dt=sub["trade_date"].dt.strftime("%Y-%m-%d")).drop_duplicates("_dt", keep="last").set_index("_dt")[col].to_dict()

        bond_syms = ("TL", "T", "TS")
        all_cont_syms = (*_CFFEX_INDEX_SPECS.keys(), *bond_syms, *_SINA_COMMODITIES)
        spot_lmt = max(int(lmt) + 5, 10)
        with ThreadPoolExecutor(max_workers=12) as pool:
            cont_futs = {s: pool.submit(self._fetch_sina_futures, client, f"{s}0", lmt=lmt) for s in all_cont_syms}
            spot_futs = {s: pool.submit(self._fetch_qq_kline, client, qq, lmt=spot_lmt) for s, qq in _CFFEX_INDEX_SPECS.items()}
            cont_map = {s: f.result() for s, f in cont_futs.items()}
            spot_map = {s: f.result() for s, f in spot_futs.items()}

        # Pre-compute contract schedules & batch-fetch all dated contracts + CFFEX Top-20 member XMLs in one parallel wave
        idx_meta: dict[str, tuple[pd.Series, pd.Series, list[str], list[str], list[int], list[int], list[float], list[float], list[tuple[str, ...]]]] = {}
        comm_meta: dict[str, tuple[pd.Series, list[str], list[str]]] = {}
        dated_codes: set[str] = set()
        xml_sample_jobs: list[tuple[str, str]] = []
        mem_now_jobs: dict[str, str] = {}

        for sym in _CFFEX_INDEX_SPECS:
            cont_k, sp_k = cont_map[sym], spot_map[sym]
            if cont_k.empty or sp_k.empty:
                continue
            dts = cont_k["trade_date"].astype(str)
            sp_s = sp_k.set_index("trade_date")["close"].reindex(dts)
            if sp_s.isna().any() and (ex_sp := _stored_col_map(sym, "spot_price")):
                sp_s = sp_s.combine_first(pd.Series(ex_sp).reindex(dts))
            sp_s = sp_s.ffill()
            f_yms, q_yms, f_dtes, q_dtes, f_divs, q_divs, listed_dt = [], [], [], [], [], [], []
            for dt_s, sp_val in zip(dts, sp_s.fillna(0.0).to_numpy()):
                d_obj = date.fromisoformat(dt_s[:10])
                f_ym, fd, q_ym, qd = _active_cffex_contracts(d_obj)
                l_yms = tuple(dict.fromkeys(_listed_cffex_yymms(d_obj)))
                f_yms.append(f"{sym}{f_ym}")
                q_yms.append(f"{sym}{q_ym}")
                f_dtes.append(fd)
                q_dtes.append(qd)
                f_divs.append(_seasonal_expected_div_pts(d_obj, float(sp_val), fd, sym))
                q_divs.append(_seasonal_expected_div_pts(d_obj, float(sp_val), qd, sym))
                listed_dt.append(l_yms)
                for ym in (f_ym, q_ym, *l_yms):
                    dated_codes.add(f"{sym}{ym}")
            idx_meta[sym] = (dts, sp_s, f_yms, q_yms, f_dtes, q_dtes, f_divs, q_divs, listed_dt)
            dts_list = list(dts)
            mem_now_jobs[sym] = dts_list[-1]
            if lmt > 30 and sym in ("IM", "IF"):
                for d_samp in sorted(set(dts_list[::5] + dts_list[-20:])):
                    xml_sample_jobs.append((sym, d_samp))

        comm_closes: dict[str, pd.Series] = {}
        for c_sym in _SINA_COMMODITIES:
            ck = cont_map[c_sym]
            if ck.empty:
                continue
            dts_c = ck["trade_date"].astype(str)
            comm_closes[c_sym] = ck.set_index("trade_date")["close"]
            cf_yms, cq_yms = [], []
            for dt_s in dts_c:
                fy, qy = _active_commodity_contracts(date.fromisoformat(dt_s[:10]), symbol=c_sym)
                cf_yms.append(f"{c_sym}{fy}")
                cq_yms.append(f"{c_sym}{qy}")
                dated_codes.add(f"{c_sym}{fy}")
                dated_codes.add(f"{c_sym}{qy}")
            comm_meta[c_sym] = (dts_c, cf_yms, cq_yms)

        dated_map: dict[str, pd.DataFrame] = {}
        xml_samples_by_sym: dict[str, list[Any]] = {"IM": [], "IF": []}
        mem_now_map: dict[str, Any] = {}
        if dated_codes or mem_now_jobs or xml_sample_jobs:
            with ThreadPoolExecutor(max_workers=14) as pool:
                d_futs = {c: pool.submit(self._fetch_sina_futures, client, c, lmt=None) for c in sorted(dated_codes)}
                m_futs = {s: pool.submit(self._fetch_cffex_member_net_short, client, s, ref_date=rd) for s, rd in mem_now_jobs.items()}
                x_futs = [(s, pool.submit(self._fetch_cffex_xml_on_date, client, s, d)) for s, d in xml_sample_jobs]
                for c, f in d_futs.items():
                    v = f.result()
                    if not v.empty:
                        dated_map[c] = v.drop_duplicates("trade_date", keep="last").set_index("trade_date")
                for s, f in m_futs.items():
                    mem_now_map[s] = f.result()
                for s, f in x_futs:
                    xml_samples_by_sym.setdefault(s, []).append(f.result())

        # 1. CFFEX Index Futures (IH, IF, IC, IM)
        for sym in _CFFEX_INDEX_SPECS:
            if sym not in idx_meta:
                continue
            dts, sp_s, f_ym_list, q_ym_list, f_dte_list, q_dte_list, f_div_list, q_div_list, listed_per_dt = idx_meta[sym]
            cont_idx = cont_map[sym].set_index("trade_date")
            f_px_arr = cont_idx["close"].to_numpy(copy=True)
            oi_arr = carry_forward_positive_series(cont_idx["oi"], _stored_col_map(sym, "total_oi")).fillna(0.0).to_numpy(copy=True)
            vol_arr = cont_idx["volume"].to_numpy(copy=True)
            far_px_arr = np.zeros(len(dts), dtype=float)
            far_dte_arr = np.zeros(len(dts), dtype=int)

            for pos, dt_s in enumerate(dts):
                fc, qc = f_ym_list[pos], q_ym_list[pos]
                if fc in dated_map and dt_s in dated_map[fc].index:
                    f_px_arr[pos] = float(dated_map[fc].loc[dt_s]["close"])
                if qc in dated_map and dt_s in dated_map[qc].index:
                    far_px_arr[pos] = float(dated_map[qc].loc[dt_s]["close"])
                    far_dte_arr[pos] = q_dte_list[pos]
                sum_oi = sum_vol = 0.0
                for ym in listed_per_dt[pos]:
                    cid = f"{sym}{ym}"
                    if cid in dated_map and dt_s in dated_map[cid].index:
                        r_c = dated_map[cid].loc[dt_s]
                        sum_oi += max(0.0, float(r_c["oi"]))
                        sum_vol += max(0.0, float(r_c["volume"]))
                if sum_oi > 0.0:
                    oi_arr[pos] = max(sum_oi, oi_arr[pos])
                if sum_vol > 0.0:
                    vol_arr[pos] = max(sum_vol, vol_arr[pos])

            oi_s = pd.Series(oi_arr, index=dts, dtype=float)
            l_ratio_s = pd.Series(np.nan, index=dts, dtype=float)
            s_ratio_s = pd.Series(np.nan, index=dts, dtype=float)
            seat_dt_s = pd.Series(None, index=dts, dtype=object)

            if not existing_fut.empty:
                sub_ex = existing_fut[existing_fut["symbol"] == sym].copy()
                if not sub_ex.empty:
                    sub_ex["dt"] = sub_ex["trade_date"].dt.strftime("%Y-%m-%d")
                    sub_ex = sub_ex.drop_duplicates("dt").set_index("dt")
                    ov = dts[dts.isin(sub_ex.index)]
                    if not ov.empty:
                        ex_oi = sub_ex.loc[ov, "total_oi"].replace(0.0, np.nan).to_numpy()
                        l_ratio_s.loc[ov.to_numpy()] = (sub_ex.loc[ov, "top20_long"].to_numpy() / ex_oi).clip(0.0, 1.0)
                        s_ratio_s.loc[ov.to_numpy()] = (sub_ex.loc[ov, "top20_short"].to_numpy() / ex_oi).clip(0.0, 1.0)
                        if "seat_obs_date" in sub_ex.columns:
                            seat_dt_s.loc[ov.to_numpy()] = sub_ex.loc[ov, "seat_obs_date"].to_numpy()

            for hit in xml_samples_by_sym.get(sym, ()):
                if hit is not None:
                    d_hit, l_v, s_v, m_oi = hit
                    denom_oi = m_oi if m_oi > 0 else max(float(oi_s.get(d_hit, oi_s.iloc[-1])), 1.0)
                    l_ratio_s.loc[d_hit] = min(l_v / denom_oi, 1.0)
                    s_ratio_s.loc[d_hit] = min(s_v / denom_oi, 1.0)
                    seat_dt_s.loc[d_hit] = d_hit

            mem_now = mem_now_map.get(sym)
            if mem_now:
                obs_dt, l_tot, s_tot, m_oi_now = mem_now
                denom_last = m_oi_now if m_oi_now > 0 else max(float(oi_s.iloc[-1]), 1.0)
                l_ratio_s.iloc[-1] = min(l_tot / denom_last, 1.0)
                s_ratio_s.iloc[-1] = min(s_tot / denom_last, 1.0)
                seat_dt_s.iloc[-1] = obs_dt

            l_ratio_s = l_ratio_s.ffill().clip(lower=0.0, upper=1.0)
            s_ratio_s = s_ratio_s.ffill().clip(lower=0.0, upper=1.0)
            seat_dt_s = seat_dt_s.ffill()
            top20_l = np.minimum(oi_s.to_numpy() * l_ratio_s.to_numpy(), oi_s.to_numpy())
            top20_s = np.minimum(oi_s.to_numpy() * s_ratio_s.to_numpy(), oi_s.to_numpy())

            fut_frames.append(
                pd.DataFrame(
                    {
                        "symbol": sym, "trade_date": dts.to_numpy(), "spot_price": sp_s.to_numpy(),
                        "front_price": f_px_arr, "front_dte": np.array(f_dte_list, dtype=int),
                        "far_price": far_px_arr, "far_dte": far_dte_arr,
                        "expected_div_pts": np.array(f_div_list, dtype=float),
                        "far_expected_div_pts": np.array(q_div_list, dtype=float),
                        "front_contract": np.array(f_ym_list, dtype=object), "far_contract": np.array(q_ym_list, dtype=object),
                        "volume": vol_arr, "total_oi": oi_s.to_numpy(), "top20_long": top20_l, "top20_short": top20_s,
                        "near_higher_than_far": ((far_px_arr > 0.0) & (f_px_arr > far_px_arr)).astype(int),
                        "seat_obs_date": seat_dt_s.to_numpy(),
                    }
                )
            )

        # 2. CFFEX Treasury Futures (TL, T, TS)
        for b_sym in bond_syms:
            s_k = cont_map[b_sym]
            if s_k.empty:
                continue
            dts, cls = s_k["trade_date"], s_k["close"]
            oi_s = carry_forward_positive_series(pd.Series(s_k["oi"].to_numpy(), index=dts), _stored_col_map(b_sym, "total_oi")).fillna(0.0)
            fut_frames.append(
                pd.DataFrame(
                    {
                        "symbol": b_sym, "trade_date": dts, "spot_price": cls.to_numpy(),
                        "front_price": cls.to_numpy(), "front_dte": 45, "far_price": cls.to_numpy(), "far_dte": 135,
                        "expected_div_pts": 0.0, "far_expected_div_pts": 0.0,
                        "front_contract": f"{b_sym}0", "far_contract": f"{b_sym}0",
                        "volume": s_k["volume"].to_numpy(), "total_oi": oi_s.to_numpy(),
                        "top20_long": np.nan, "top20_short": np.nan, "near_higher_than_far": 0, "seat_obs_date": None,
                    }
                )
            )

        # 3. Commodity Futures from Sina + Chained NHCI
        for c_sym in _SINA_COMMODITIES:
            if c_sym not in comm_meta:
                continue
            ck = cont_map[c_sym]
            dts_c, c_f_yms, c_q_yms = comm_meta[c_sym]
            f_arr = ck["close"].to_numpy(copy=True)
            q_arr = np.zeros(len(dts_c), dtype=float)
            far_dte_c = np.zeros(len(dts_c), dtype=int)
            back_arr = np.zeros(len(dts_c), dtype=int)
            for pos, dt_s in enumerate(dts_c):
                fc, qc = c_f_yms[pos], c_q_yms[pos]
                if fc in dated_map and dt_s in dated_map[fc].index:
                    f_arr[pos] = float(dated_map[fc].loc[dt_s]["close"])
                if qc in dated_map and dt_s in dated_map[qc].index:
                    q_arr[pos] = float(dated_map[qc].loc[dt_s]["close"])
                    far_dte_c[pos] = 155
                    back_arr[pos] = int(f_arr[pos] > q_arr[pos])

            fut_frames.append(
                pd.DataFrame(
                    {
                        "symbol": c_sym, "trade_date": dts_c.to_numpy(),
                        "spot_price": f_arr, "front_price": f_arr, "front_dte": 35,
                        "far_price": q_arr, "far_dte": far_dte_c,
                        "expected_div_pts": 0.0, "far_expected_div_pts": 0.0,
                        "front_contract": np.array(c_f_yms, dtype=object),
                        "far_contract": np.array(c_q_yms, dtype=object),
                        "volume": ck["volume"].to_numpy(), "total_oi": ck["oi"].to_numpy(),
                        "top20_long": np.nan, "top20_short": np.nan,
                        "near_higher_than_far": back_arr, "seat_obs_date": None,
                    }
                )
            )

        ind_keys = [k for k in ("CU", "AL", "RB", "HC", "FG", "SA", "MA", "TA", "JM", "SI") if k in comm_closes]
        if ind_keys:
            ind_df = pd.DataFrame({k: comm_closes[k] for k in ind_keys}).sort_index().ffill()
            ind_ret = ind_df.pct_change().fillna(0.0).mean(axis=1)
            # Chain NHCI continuously from prior stored SQLite close on incremental syncs (Audit C3)
            base_nhci = 1000.0
            if not existing_fut.empty:
                ex_nh = existing_fut[existing_fut["symbol"] == "NHCI"].copy()
                if not ex_nh.empty:
                    ex_nh["dt"] = ex_nh["trade_date"].dt.strftime("%Y-%m-%d")
                    ex_map = ex_nh.drop_duplicates("dt").set_index("dt")["front_price"].sort_index()
                    first_dt = str(ind_ret.index[0])
                    if first_dt in ex_map.index:
                        base_nhci = float(ex_map.loc[first_dt])
                        ind_ret.iloc[0] = 0.0
                    else:
                        prior = ex_map[ex_map.index < first_dt]
                        if not prior.empty:
                            base_nhci = float(prior.iloc[-1])
            nhci = base_nhci * (1.0 + ind_ret).cumprod()
            nhci_arr = nhci.to_numpy()
            fut_frames.append(
                pd.DataFrame(
                    {
                        "symbol": "NHCI", "trade_date": nhci.index,
                        "spot_price": nhci_arr, "front_price": nhci_arr, "front_dte": 30,
                        "far_price": nhci_arr, "far_dte": 120, "expected_div_pts": 0.0, "far_expected_div_pts": 0.0,
                        "front_contract": "NHCI", "far_contract": "NHCI",
                        "volume": 0.0, "total_oi": 0.0, "top20_long": np.nan, "top20_short": np.nan,
                        "near_higher_than_far": 0, "seat_obs_date": None,
                    }
                )
            )

        if fut_frames:
            all_fut = pd.concat(fut_frames, ignore_index=True)
            ok = all_fut["spot_price"].notna() & all_fut["front_price"].notna()
            if not ok.all():
                logger.warning("Skipping %d futures rows with missing spot/front price", int((~ok).sum()))
                all_fut = all_fut.loc[ok]
            if not all_fut.empty:
                store.upsert_futures_daily(all_fut)

    def _ingest_options(self, client: httpx.Client, store: SQLiteStore, lmt: int = 1350) -> None:
        """Ingest real CFFEX IO/MO & Sina 588000 option history plus live SSE ETF Greeks (never fake 0.95 history)."""
        live_opt = self._fetch_sse_options_live(client)
        idx_map = {"510300.SH": "000300.SH", "000852.SH": "000852.SH", "588000.SH": "000688.SH"}
        all_idx_bars = store.read_index_bars(list(idx_map.values()))
        idx_by_sym = (
            {str(s): grp.sort_values("trade_date") for s, grp in all_idx_bars.groupby("symbol", sort=False)}
            if not all_idx_bars.empty
            else {}
        )
        union_dts: list[str] = []
        for idx_sym in idx_map.values():
            ib = idx_by_sym.get(idx_sym, pd.DataFrame())
            if not ib.empty:
                ib_dts = ib["trade_date"].dt.strftime("%Y-%m-%d").tolist()
                union_dts.extend(ib_dts[-max(lmt, 1) :] if lmt < self.lookback_bars else ib_dts)
        sorted_union = sorted(set(union_dts))
        live_cov = (sorted_union[-1], {u for u, d in live_opt.items() if d.get("ivix")}) if sorted_union else None
        if hasattr(self, "_backfill_missing_options_history") and sorted_union:
            try:
                backfilled = self._backfill_missing_options_history(client, store, sorted_union, live_covered_latest=live_cov)
            except TypeError:
                backfilled = self._backfill_missing_options_history(client, store, sorted_union)
        else:
            backfilled = {}

        existing_opt = store.read_options_daily(list(idx_map.keys()))
        frames: list[pd.DataFrame] = []
        for und, idx_sym in idx_map.items():
            idx_bars = idx_by_sym.get(idx_sym, pd.DataFrame())
            if idx_bars.empty:
                continue
            all_dts = idx_bars["trade_date"].dt.strftime("%Y-%m-%d").reset_index(drop=True)
            dts = all_dts.iloc[-max(lmt, 1) :].reset_index(drop=True) if lmt < self.lookback_bars else all_dts

            # Unobserved historical option rows remain NaN (NULL) rather than synthetic 0.95 / spot-return formulas
            iv_s = pd.Series(np.nan, index=dts.index, dtype=float)
            pcr_s = pd.Series(np.nan, index=dts.index, dtype=float)
            oi_pcr_s = pd.Series(np.nan, index=dts.index, dtype=float)
            skew_s = pd.Series(np.nan, index=dts.index, dtype=float)

            dt_to_pos = {d: pos for pos, d in enumerate(dts)}
            if not existing_opt.empty:
                sub_ex = existing_opt[existing_opt["underlying"] == und].copy()
                if not sub_ex.empty:
                    sub_ex["dt"] = sub_ex["trade_date"].dt.strftime("%Y-%m-%d")
                    sub_ex = sub_ex.drop_duplicates("dt").set_index("dt")
                    for d_prev, row_prev in sub_ex.iterrows():
                        if d_prev in dt_to_pos:
                            p_idx = dt_to_pos[d_prev]
                            iv_s.iloc[p_idx] = row_prev["ivix"]
                            pcr_s.iloc[p_idx] = row_prev["volume_pcr"]
                            oi_pcr_s.iloc[p_idx] = row_prev["oi_pcr"]
                            skew_s.iloc[p_idx] = row_prev["skew_25d"]

            for d_str, p_idx in dt_to_pos.items():
                bf = backfilled.get((und, d_str))
                if bf:
                    if "ivix" in bf and pd.isna(iv_s.iloc[p_idx]):
                        iv_s.iloc[p_idx] = float(bf["ivix"])
                    if "volume_pcr" in bf and pd.isna(pcr_s.iloc[p_idx]):
                        pcr_s.iloc[p_idx] = float(bf["volume_pcr"])
                    if "oi_pcr" in bf and pd.isna(oi_pcr_s.iloc[p_idx]):
                        oi_pcr_s.iloc[p_idx] = float(bf["oi_pcr"])
                    if "skew_25d" in bf and pd.isna(skew_s.iloc[p_idx]):
                        skew_s.iloc[p_idx] = float(bf["skew_25d"])

            info = dict(live_opt.get(und, {}))
            if und == "000852.SH" and not info:
                last_dt = str(dts.iloc[-1])
                sp_mo = float(idx_bars["close"].iloc[-1]) if not idx_bars.empty else None
                if hasattr(self, "_fetch_cffex_mo_live"):
                    info.update(self._fetch_cffex_mo_live(client, sp_mo, date.fromisoformat(last_dt[:10])))
                if not info:
                    raw_rtj = self._fetch_cffex_rtj_text(client, last_dt) if hasattr(self, "_fetch_cffex_rtj_text") else ""
                    if raw_rtj:
                        from stock_monitor.data.sources.live_options_backfill import _parse_cffex_option_day
                        parsed_mo = _parse_cffex_option_day(raw_rtj, last_dt, None, sp_mo).get("000852.SH", {})
                        if parsed_mo:
                            info.update(parsed_mo)
                if not info:
                    _, mo_stats = self._fetch_cffex_rtj_on_date(client, last_dt)
                    if mo_stats:
                        info.update(mo_stats)

            prefer_cffex = und in {"510300.SH", "000852.SH"}
            if "ivix" in info and (not prefer_cffex or pd.isna(iv_s.iloc[-1])):
                iv_s.iloc[-1] = float(info["ivix"])
            if "volume_pcr" in info and (not prefer_cffex or pd.isna(pcr_s.iloc[-1])):
                pcr_s.iloc[-1] = float(info["volume_pcr"])
            if "oi_pcr" in info and (not prefer_cffex or pd.isna(oi_pcr_s.iloc[-1])):
                oi_pcr_s.iloc[-1] = float(info["oi_pcr"])
            if "skew_25d" in info and (not prefer_cffex or pd.isna(skew_s.iloc[-1])):
                skew_s.iloc[-1] = float(info["skew_25d"])

            opt_frame = pd.DataFrame(
                {
                    "underlying": und, "trade_date": dts.to_numpy(),
                    "ivix": iv_s.to_numpy(copy=True), "volume_pcr": pcr_s.to_numpy(copy=True),
                    "oi_pcr": oi_pcr_s.to_numpy(copy=True), "skew_25d": skew_s.to_numpy(copy=True),
                }
            ).dropna(subset=["ivix", "volume_pcr", "oi_pcr", "skew_25d"], how="all")
            if not opt_frame.empty:
                frames.append(opt_frame)
        if frames:
            store.upsert_options_daily(pd.concat(frames, ignore_index=True))
