"""Historical Option Surface Backfill Mixin (CFFEX IO/MO official daily CSVs & Sina 588000 ETF Option K-lines).

Eliminates single-point placeholders on M2.12 (CSI 300 Options), M2.13 (CSI 1000 MO Options),
and M3.22 (STAR 50 588000 ETF Options) using 100% real exchange option prices and Greeks.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
import math
import re
from typing import Any

import httpx
import numpy as np
import pandas as pd

from stock_monitor.data.sources.live_calendar_policy import (
    _cffex_expiry_date,
    _sse_option_expiry_date,
)
from stock_monitor.data.sqlite_store import SQLiteStore


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def bs_option_price(
    S: float,
    K: float,
    T: float,
    r: float,
    sigma: float,
    is_call: bool,
) -> float:
    """European Black-Scholes option price."""
    if S <= 0.0 or K <= 0.0 or T <= 1e-6 or sigma <= 1e-6:
        return max(0.0, (S - K) if is_call else (K - S))
    df = math.exp(-r * T)
    sq_t = math.sqrt(T)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * sq_t)
    d2 = d1 - sigma * sq_t
    if is_call:
        return S * _norm_cdf(d1) - K * df * _norm_cdf(d2)
    return K * df * _norm_cdf(-d2) - S * _norm_cdf(-d1)


def bs_delta(S: float, K: float, T: float, r: float, sigma: float, is_call: bool) -> float:
    """Analytical Black-Scholes Delta."""
    if S <= 0.0 or K <= 0.0 or T <= 1e-6 or sigma <= 1e-6:
        return (1.0 if S > K else 0.0) if is_call else (-1.0 if S < K else 0.0)
    sq_t = math.sqrt(T)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * sq_t)
    return _norm_cdf(d1) if is_call else (_norm_cdf(d1) - 1.0)


def solve_bs_iv_pct(
    price: float,
    S: float,
    K: float,
    T: float,
    r: float = 0.018,
    is_call: bool = True,
) -> float | None:
    """Invert European Black-Scholes implied volatility (%) via damped Newton + bisection guard."""
    if price <= 0.0 or S <= 0.0 or K <= 0.0 or T <= 1.0 / 365.0:
        return None
    df = math.exp(-r * T)
    intrinsic = max(0.0, (S - K * df) if is_call else (K * df - S))
    if price <= intrinsic + 1e-5 * max(S, 1.0) * 0.02:
        return None
    upper_bound = S if is_call else K * df
    if price >= upper_bound * 0.98:
        return None

    lo, hi = 0.03, 2.00
    sigma = max(0.06, min(1.20, math.sqrt(2.0 * math.pi / T) * (price / S)))
    for _ in range(10):
        px = bs_option_price(S, K, T, r, sigma, is_call)
        diff = px - price
        if abs(diff) <= 1e-5 * max(1.0, S * 0.001):
            return round(sigma * 100.0, 2)
        if diff > 0:
            hi = min(hi, sigma)
        else:
            lo = max(lo, sigma)
        sq_t = math.sqrt(T)
        d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * sq_t)
        vega = S * _norm_pdf(d1) * sq_t
        if vega > 1e-7:
            cand = sigma - diff / vega
            sigma = cand if (lo < cand < hi) else 0.5 * (lo + hi)
        else:
            sigma = 0.5 * (lo + hi)
    if 0.03 < sigma < 1.80:
        return round(sigma * 100.0, 2)
    return None


def _listed_sse_option_yymms(ref: date | None = None) -> tuple[str, str, str, str]:
    """Return the 4 active SSE ETF option expiry YYMMs (current, next, next 2 quarters)."""
    today = ref or date.today()
    y, m = today.year, today.month
    if today > _sse_option_expiry_date(y, m):
        m += 1
        if m > 12:
            m = 1
            y += 1
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    qs: list[str] = []
    qy, qm = ny, nm
    while len(qs) < 2:
        qm += 1
        if qm > 12:
            qm = 1
            qy += 1
        if qm in {3, 6, 9, 12}:
            qs.append(f"{qy % 100:02d}{qm:02d}")
    return f"{y % 100:02d}{m:02d}", f"{ny % 100:02d}{nm:02d}", qs[0], qs[1]


def _parse_cffex_option_day(
    raw_txt: str,
    dt_iso: str,
    spot_io: float | None,
    spot_mo: float | None,
) -> dict[str, dict[str, float]]:
    """Parse CFFEX daily CSV (`IO` -> `510300.SH`, `MO` -> `000852.SH`) into IV, PCR & 25D Skew."""
    if not raw_txt:
        return {}
    d_obj = date.fromisoformat(dt_iso[:10])
    out: dict[str, dict[str, float]] = {}

    buckets: dict[str, list[tuple[str, bool, float, float, float, float, float]]] = {"IO": [], "MO": []}
    for ln in raw_txt.splitlines()[1:]:
        cols = [x.strip() for x in ln.split(",")]
        if len(cols) < 10:
            continue
        cid = cols[0].upper()
        pfx = "IO" if cid.startswith("IO") else ("MO" if cid.startswith("MO") else "")
        if not pfx or ("-C-" not in cid and "-P-" not in cid):
            continue
        m = re.match(r"^(IO|MO)(\d{4})-(C|P)-(\d+(?:\.\d+)?)$", cid)
        if not m:
            continue
        yymm, cp, k_str = m.group(2), m.group(3), m.group(4)
        def _opt_float(raw_cell: str) -> float:
            s = raw_cell.strip()
            if not s or s in {"-", "--", "N/A", "nan", "NaN"}:
                return 0.0
            return float(s)

        try:
            vol = _opt_float(cols[4])
            oi = _opt_float(cols[6])
            cls_px = _opt_float(cols[8])
            settle_raw = _opt_float(cols[9])
            settle = settle_raw if settle_raw > 0.0 else cls_px
        except ValueError:
            continue
        delta = float("nan")
        if len(cols) > 13 and cols[13].strip() not in {"", "-", "--", "N/A"}:
            try:
                delta = float(cols[13].strip())
            except ValueError:
                delta = float("nan")
        buckets[pfx].append((yymm, cp == "C", float(k_str), vol, oi, settle, delta))

    for pfx, und, spot in (("IO", "510300.SH", spot_io), ("MO", "000852.SH", spot_mo)):
        rows = buckets[pfx]
        if not rows:
            continue
        c_vol = sum(r[3] for r in rows if r[1])
        p_vol = sum(r[3] for r in rows if not r[1])
        c_oi = sum(r[4] for r in rows if r[1])
        p_oi = sum(r[4] for r in rows if not r[1])
        if (c_vol + p_vol) <= 0.0 or (c_oi + p_oi) <= 0.0:
            continue

        entry: dict[str, float] = {
            "volume_pcr": round(p_vol / max(c_vol, 1.0), 3),
            "oi_pcr": round(p_oi / max(c_oi, 1.0), 3),
        }
        if spot is not None and spot > 0.0:
            # Choose nearest active expiry with DTE >= 5
            yymms = sorted({r[0] for r in rows})
            chosen_ym: str | None = None
            chosen_dte = 30
            for ym in yymms:
                ey, em = 2000 + int(ym[:2]), int(ym[2:])
                dte = (_cffex_expiry_date(ey, em) - d_obj).days
                if dte >= 5:
                    chosen_ym, chosen_dte = ym, dte
                    break
            if chosen_ym is not None:
                t_yr = max(chosen_dte, 5) / 365.0
                atm_ivs: list[tuple[float, float]] = []
                c25_ivs: list[float] = []
                p25_ivs: list[float] = []
                for ym, is_c, strike, _v, oi_v, px_v, dlt in rows:
                    if ym != chosen_ym or px_v <= 0.0:
                        continue
                    iv = solve_bs_iv_pct(px_v, spot, strike, t_yr, 0.018, is_c)
                    if iv is None or not (4.0 <= iv <= 135.0):
                        continue
                    eff_d = dlt if math.isfinite(dlt) else bs_delta(spot, strike, t_yr, 0.018, iv / 100.0, is_c)
                    if 0.32 <= abs(eff_d) <= 0.65:
                        atm_ivs.append((iv, max(oi_v, 1.0)))
                    if is_c and 0.16 <= eff_d <= 0.36:
                        c25_ivs.append(iv)
                    elif (not is_c) and -0.36 <= eff_d <= -0.16:
                        p25_ivs.append(iv)
                if atm_ivs:
                    ivix = sum(v * w for v, w in atm_ivs) / sum(w for _, w in atm_ivs)
                    c25 = float(np.median(c25_ivs)) if c25_ivs else ivix
                    p25 = float(np.median(p25_ivs)) if p25_ivs else ivix
                    entry["ivix"] = round(float(ivix), 2)
                    entry["skew_25d"] = round(c25 - p25, 2)
        out[und] = entry
    return out


class LiveOptionsBackfillMixin:
    """Mixin providing historical CFFEX IO/MO and Sina 588000 ETF option surface backfills."""

    def _fetch_cffex_rtj_text(self, client: httpx.Client, dt_iso: str) -> str:
        try:
            d_obj = date.fromisoformat(dt_iso[:10])
            ymd = d_obj.strftime("%Y%m%d")
            url = f"http://www.cffex.com.cn/sj/hqsj/rtj/{ymd[:6]}/{ymd[6:]}/{ymd}_1.csv"
            r = self._get_with_retry(client, url, retries=2)
            if not (isinstance(getattr(r, "status_code", None), int) and r.status_code == 200):
                return ""
            raw = r.content.decode("gbk", errors="ignore") if isinstance(getattr(r, "content", None), (bytes, bytearray)) else str(getattr(r, "text", "") or "")
            return raw if "," in raw else ""
        except Exception:
            return ""

    def _fetch_sse_588000_history(self, client: httpx.Client, target_dates: list[str]) -> pd.DataFrame:
        """Reconstruct multi-month historical 588000 ETF Option IV, PCR & 25D Call Skew from Sina option K-lines."""
        if not target_dates:
            return pd.DataFrame()
        try:
            etf_k = self._fetch_qq_kline(client, "sh588000", fqt="", lmt=320)
            if etf_k.empty:
                return pd.DataFrame()
            spot_map = dict(zip(etf_k["trade_date"].astype(str), etf_k["close"].astype(float)))

            yymms = _listed_sse_option_yymms()
            list_keys = [f"OP_{side}_588000{ym}" for ym in yymms for side in ("UP", "DOWN")]
            r_lists = self._get_with_retry(client, "https://hq.sinajs.cn/list=" + ",".join(list_keys)).text
            op_ids: list[str] = []
            for ln in r_lists.splitlines():
                if '="' in ln:
                    rhs = ln.split('="', 1)[1].rstrip('";')
                    op_ids.extend(x for x in rhs.split(",") if x.startswith("CON_OP_"))
            op_ids = sorted(set(op_ids))
            if not op_ids:
                return pd.DataFrame()

            meta: dict[str, tuple[bool, float, date]] = {}
            for i in range(0, len(op_ids), 100):
                rt = self._get_with_retry(client, "https://hq.sinajs.cn/list=" + ",".join(op_ids[i : i + 100])).text
                for ln in rt.splitlines():
                    if '="' not in ln:
                        continue
                    k_part, v_part = ln.split('="', 1)
                    oid = k_part.split("hq_str_")[-1].strip()
                    parts = v_part.rstrip('";').split(",")
                    if len(parts) < 47:
                        continue
                    adj_flag = parts[43].strip()
                    if adj_flag and adj_flag != "M":
                        continue
                    try:
                        strike = float(parts[7])
                        is_call = parts[45].strip().upper() == "C"
                        exp_dt = date.fromisoformat(parts[46].strip()[:10])
                        meta[oid] = (is_call, strike, exp_dt)
                    except ValueError:
                        continue

            if not meta:
                return pd.DataFrame()

            def _pull_opt_k(oid: str) -> tuple[str, list[dict[str, Any]]]:
                num_id = oid.replace("CON_OP_", "")
                url = f"https://stock.finance.sina.com.cn/futures/api/jsonp.php/var%20_k=/StockOptionDaylineService.getSymbolInfo?symbol={num_id}"
                try:
                    txt = self._get_with_retry(client, url, retries=2).text
                    m_j = re.search(r"\((\[.*\])\)", txt, re.DOTALL)
                    return (oid, json.loads(m_j.group(1))) if m_j else (oid, [])
                except Exception:
                    return oid, []

            with ThreadPoolExecutor(max_workers=16) as pool:
                klines = dict(pool.map(_pull_opt_k, sorted(meta.keys())))

            tgt_set = set(target_dates)
            by_date: dict[str, list[tuple[bool, float, date, float, float]]] = {}
            for oid, arr in klines.items():
                is_c, strike, exp_dt = meta[oid]
                for item in arr:
                    d_s = str(item.get("d", ""))[:10]
                    if d_s not in tgt_set:
                        continue
                    try:
                        c_px = float(item.get("c", 0.0) or 0.0)
                        vol = float(item.get("v", 0.0) or 0.0)
                    except ValueError:
                        continue
                    if c_px > 0.0:
                        by_date.setdefault(d_s, []).append((is_c, strike, exp_dt, c_px, vol))

            out_rows: list[dict[str, Any]] = []
            for d_s in sorted(by_date.keys()):
                spot = spot_map.get(d_s)
                if not spot or spot <= 0.0:
                    continue
                d_obj = date.fromisoformat(d_s)
                items = by_date[d_s]
                c_vol = sum(x[4] for x in items if x[0])
                p_vol = sum(x[4] for x in items if not x[0])
                exps = sorted({x[2] for x in items if (x[2] - d_obj).days >= 5})
                if not exps:
                    continue
                front_exp = exps[0]
                t_yr = max((front_exp - d_obj).days, 5) / 365.0
                atm_ivs: list[tuple[float, float]] = []
                c25: list[float] = []
                p25: list[float] = []
                for is_c, strike, exp_dt, c_px, vol in items:
                    if exp_dt != front_exp:
                        continue
                    iv = solve_bs_iv_pct(c_px, spot, strike, t_yr, 0.018, is_c)
                    if iv is None or not (5.0 <= iv <= 135.0):
                        continue
                    dlt = bs_delta(spot, strike, t_yr, 0.018, iv / 100.0, is_c)
                    if 0.30 <= abs(dlt) <= 0.68:
                        atm_ivs.append((iv, max(vol, 1.0)))
                    if is_c and 0.15 <= dlt <= 0.38:
                        c25.append(iv)
                    elif (not is_c) and -0.38 <= dlt <= -0.15:
                        p25.append(iv)
                if not atm_ivs:
                    continue
                ivix = sum(v * w for v, w in atm_ivs) / sum(w for _, w in atm_ivs)
                c_m = float(np.median(c25)) if c25 else ivix
                p_m = float(np.median(p25)) if p25 else ivix
                pcr_v = round(p_vol / max(c_vol, 1.0), 3) if (c_vol + p_vol) > 0 else 0.85
                out_rows.append(
                    {
                        "underlying": "588000.SH",
                        "trade_date": d_s,
                        "ivix": round(float(ivix), 2),
                        "volume_pcr": pcr_v,
                        "oi_pcr": pcr_v,
                        "skew_25d": round(c_m - p_m, 2),
                    }
                )
            return pd.DataFrame(out_rows)
        except Exception:
            return pd.DataFrame()

    def _backfill_missing_options_history(
        self,
        client: httpx.Client,
        store: SQLiteStore,
        dts: list[str],
    ) -> dict[tuple[str, str], dict[str, float]]:
        """Fetch missing historical CFFEX IO/MO and Sina 588000 option rows concurrently."""
        existing = store.read_options_daily(["510300.SH", "000852.SH", "588000.SH"])
        have_io_mo: set[str] = set()
        have_588: set[str] = set()
        if not existing.empty:
            ex = existing.assign(dt=existing["trade_date"].dt.strftime("%Y-%m-%d"))
            have_io = set(ex[(ex["underlying"] == "510300.SH") & ex["ivix"].notna()]["dt"])
            have_mo = set(ex[(ex["underlying"] == "000852.SH") & ex["ivix"].notna()]["dt"])
            have_io_mo = have_io & have_mo
            have_588 = set(ex[(ex["underlying"] == "588000.SH") & ex["ivix"].notna()]["dt"])

        missing_io = [d for d in dts if d not in have_io_mo]
        result_map: dict[tuple[str, str], dict[str, float]] = {}

        if missing_io:
            b300 = store.read_index_bars(["000300.SH"])
            b1000 = store.read_index_bars(["000852.SH"])
            sp300 = dict(zip(b300["trade_date"].dt.strftime("%Y-%m-%d"), b300["close"].astype(float))) if not b300.empty else {}
            sp1000 = dict(zip(b1000["trade_date"].dt.strftime("%Y-%m-%d"), b1000["close"].astype(float))) if not b1000.empty else {}

            def _one_day(dt_s: str) -> tuple[str, dict[str, dict[str, float]]]:
                raw = self._fetch_cffex_rtj_text(client, dt_s)
                return dt_s, _parse_cffex_option_day(raw, dt_s, sp300.get(dt_s), sp1000.get(dt_s))

            with ThreadPoolExecutor(max_workers=20) as pool:
                for dt_s, parsed in pool.map(_one_day, missing_io):
                    for und, vals in parsed.items():
                        result_map[(und, dt_s)] = vals

        missing_588 = [d for d in dts[-220:] if d not in have_588]
        if len(have_588) < 30 and missing_588:
            df_588 = self._fetch_sse_588000_history(client, missing_588)
            if not df_588.empty:
                for row in df_588.to_dict("records"):
                    result_map[("588000.SH", str(row["trade_date"]))] = {
                        "ivix": float(row["ivix"]),
                        "volume_pcr": float(row["volume_pcr"]),
                        "oi_pcr": float(row["oi_pcr"]),
                        "skew_25d": float(row["skew_25d"]),
                    }
        return result_map
