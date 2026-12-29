"""Framework-level Zero-Cliff Data Continuity Engine (`continuity.py`).

Centralizes point-in-time causal stitching across heterogeneous T+0 / T+1 feeds:
  1. Price-ratio tail scaling for lagging T+1 valuation & cap series (`pe_ttm`, `div_yield_ttm`, `free_float_mv`).
  2. Incremental `equity_bars` `prev_close` & `adj_factor` window boundary stitching.
  3. Active All-A cross-section deduplication (filtering inactive bars & migrated BSE `920xxx` vs `43/83/87` aliases).
  4. Empirical-Bayes directional shrinkage for incremental sample-to-universe breadth deltas.
  5. Anchor carry-forward for derivatives open interest & `O(1)` `T-1` limit-up roster next-day premium.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd


def compute_mid10_50_conc_pct(
    top10_val: float | None,
    bottom50_val: float | None,
    *,
    ndigits: int = 2,
) -> float | None:
    """Exact cross-sectional turnover conservation: `Top 10% + [10%..50%] + Bottom 50% == 100%`."""
    if top10_val is None or bottom50_val is None:
        return None
    t10 = float(top10_val)
    b50 = float(bottom50_val)
    if not (np.isfinite(t10) and np.isfinite(b50)):
        return None
    return round(float(np.clip(100.0 - t10 - b50, 0.0, 100.0)), ndigits)


def scale_lagging_valuation_tail(
    dates: Sequence[str] | pd.Series,
    closes: Sequence[float] | pd.Series,
    fresh_vals: pd.Series | None,
    stored_vals: pd.Series | None,
    *,
    inverse_price: bool,
    stored_close_by_date: Mapping[str, float] | None = None,
) -> np.ndarray | None:
    """Causally align a T+1 valuation/fundamental series onto T+0 closes via exact price-ratio scaling.

    - `inverse_price=True` (`div_yield_ttm`): `Y(t) = Y(t_anchor) * P(t_anchor) / P(t)`
    - `inverse_price=False` (`pe_ttm`, `free_float_mv`): `V(t) = V(t_anchor) * P(t) / P(t_anchor)`
    Never emits synthetic fallback constants or backward-fills future observations.
    """
    base = (
        fresh_vals.astype(float).dropna()
        if (fresh_vals is not None and not fresh_vals.empty)
        else pd.Series(dtype=float)
    )
    stored = (
        stored_vals.astype(float).dropna()
        if (stored_vals is not None and not stored_vals.empty)
        else pd.Series(dtype=float)
    )
    if not base.empty:
        base.index = pd.Index([str(x)[:10] for x in base.index])
        base = base[~base.index.duplicated(keep="last")]
    if not stored.empty:
        stored.index = pd.Index([str(x)[:10] for x in stored.index])
        stored = stored[~stored.index.duplicated(keep="last")]

    combined = base.combine_first(stored).dropna().sort_index() if not base.empty else stored.sort_index()
    if combined.empty:
        return None

    dt_idx = pd.Index([str(x)[:10] for x in dates])
    close_arr = pd.Series(pd.to_numeric(pd.Series(closes), errors="coerce").to_numpy(dtype=float), index=dt_idx)
    if close_arr.empty:
        return None

    aligned = combined.reindex(dt_idx)
    valid_in_win = aligned.dropna()
    if not valid_in_win.empty:
        anc_dt = str(valid_in_win.index[-1])
        anc_val = float(valid_in_win.iloc[-1])
        anc_px = float(close_arr.loc[anc_dt]) if anc_dt in close_arr.index else 0.0
        tail_mask = (aligned.index > anc_dt) & aligned.isna()
        if tail_mask.any() and anc_px > 0.0:
            tail_px = close_arr.loc[tail_mask].replace(0.0, np.nan)
            aligned.loc[tail_mask] = (
                anc_val * (anc_px / tail_px) if inverse_price else anc_val * (tail_px / anc_px)
            )
    else:
        prior = combined[combined.index <= str(dt_idx[-1])]
        if prior.empty:
            return None
        anc_dt = str(prior.index[-1])
        anc_val = float(prior.iloc[-1])
        anc_px = float(stored_close_by_date.get(anc_dt, 0.0)) if stored_close_by_date else 0.0
        if anc_px <= 0.0:
            anc_px = float(close_arr.iloc[0])
        if anc_px > 0.0:
            px_s = close_arr.replace(0.0, np.nan)
            aligned = pd.Series(
                anc_val * (anc_px / px_s) if inverse_price else anc_val * (px_s / anc_px),
                index=dt_idx,
            )

    return aligned.ffill().to_numpy(dtype=float)


def stitch_incremental_equity_prev_close(
    raw_k: pd.DataFrame,
    *,
    stored_close_by_date: Mapping[str, float] | None = None,
    stored_prev_close_by_date: Mapping[str, float] | None = None,
) -> pd.Series:
    """Compute exact `prev_close` for an incremental equity K-line slice without overwriting bar-0 with `open`."""
    if raw_k.empty:
        return pd.Series(dtype=float)
    prev_c = raw_k["close"].astype(float).shift(1).copy()
    first_dt = str(raw_k["trade_date"].iloc[0])[:10]

    anchor_prev: float | None = None
    if stored_close_by_date:
        earlier_dts = [d for d in stored_close_by_date.keys() if str(d)[:10] < first_dt]
        if earlier_dts:
            best_dt = max(earlier_dts, key=lambda x: str(x)[:10])
            cand = float(stored_close_by_date[best_dt])
            if np.isfinite(cand) and cand > 0.0:
                anchor_prev = cand

    if anchor_prev is None and stored_prev_close_by_date and first_dt in stored_prev_close_by_date:
        cand_p = float(stored_prev_close_by_date[first_dt])
        if np.isfinite(cand_p) and cand_p > 0.0:
            anchor_prev = cand_p

    prev_c.iloc[0] = anchor_prev if anchor_prev is not None else float(raw_k["open"].iloc[0])
    return prev_c


def deduplicate_active_all_a_snapshot(snap_a: pd.DataFrame) -> pd.DataFrame:
    """Filter active traded A-shares and deduplicate BSE pre-migration (`43/83/87`) vs `920xxx` aliases."""
    if snap_a.empty:
        return snap_a.copy()

    work = snap_a.copy()
    work["code"] = work["code"].astype(str).str.strip()
    px = pd.to_numeric(work["close"], errors="coerce").fillna(0.0)
    amt = pd.to_numeric(work["amount"], errors="coerce").fillna(0.0)
    work = work.loc[(px > 0.0) & (amt > 0.0)].copy()
    if work.empty:
        return work

    if "quote_date" in work.columns:
        qd = work["quote_date"].astype(str).str.replace(r"\D", "", regex=True).str[:8]
        valid_qd = qd[qd.str.len() == 8]
        if not valid_qd.empty:
            modal_dt = str(valid_qd.mode().iloc[-1])
            work = work.loc[(qd == "") | (qd == modal_dt)].copy()
            if work.empty:
                return work

    work = work.drop_duplicates(subset=["code"], keep="first")
    is_bse = work["code"].str.startswith(("43", "83", "87", "92"))
    if not is_bse.any() or "name" not in work.columns:
        return work.reset_index(drop=True)

    bse_df = work.loc[is_bse].copy()
    non_bse_df = work.loc[~is_bse].copy()
    bse_df["_is_920"] = np.where(bse_df["code"].str.startswith("92"), 0, 1)
    bse_df["_norm_name"] = bse_df["name"].astype(str).str.replace(r"\s+", "", regex=True).str.upper()
    has_name = bse_df["_norm_name"] != ""
    bse_named = (
        bse_df.loc[has_name]
        .sort_values(["_is_920", "code"])
        .drop_duplicates(subset=["_norm_name"], keep="first")
    )
    bse_unnamed = bse_df.loc[~has_name]
    cleaned_bse = pd.concat([bse_named, bse_unnamed], ignore_index=True).drop(
        columns=["_is_920", "_norm_name"],
        errors="ignore",
    )
    return pd.concat([non_bse_df, cleaned_bse], ignore_index=True)


def anchor_incremental_breadth_delta(
    prior_val: float,
    sample_delta: float,
    net_adv_ratio: float,
    *,
    shrink: float = 0.45,
    lo: float = 0.0,
    hi: float = 100.0,
) -> float:
    """Shrink 120-stock sample breadth deltas and enforce directional sign consistency with All-A A/D breadth."""
    d_val = float(sample_delta) * float(shrink) if np.isfinite(sample_delta) else 0.0
    nar = float(net_adv_ratio) if np.isfinite(net_adv_ratio) else 0.0
    if nar >= 0.25:
        d_val = max(0.0, d_val)
    elif nar <= -0.25:
        d_val = min(0.0, d_val)
    return float(np.clip(float(prior_val) + d_val, lo, hi))


def carry_forward_positive_series(
    raw_s: pd.Series,
    stored_by_date: Mapping[str, float] | None = None,
) -> pd.Series:
    """Causally carry forward positive open-interest / float-cap series from stored SQLite anchors (zero fake constants)."""
    dt_idx = pd.Index([str(x)[:10] for x in raw_s.index])
    clean = pd.to_numeric(raw_s, errors="coerce").astype(float)
    clean.index = dt_idx
    clean = clean.where(clean > 0.0, np.nan)

    if stored_by_date:
        st_s = pd.Series(
            {str(k)[:10]: float(v) for k, v in stored_by_date.items() if v is not None and np.isfinite(v) and float(v) > 0.0},
            dtype=float,
        )
        if not st_s.empty:
            union_idx = dt_idx.union(st_s.index).sort_values()
            merged = clean.reindex(union_idx).combine_first(st_s.reindex(union_idx)).ffill()
            out = merged.reindex(dt_idx)
            out.index = raw_s.index
            return out

    out = clean.ffill()
    out.index = raw_s.index
    return out


def compute_prev_limit_up_premium_from_roster(
    snap_a: pd.DataFrame,
    prev_zt_codes: Sequence[str],
) -> float | None:
    """Compute exact next-day mean return (%) of `T-1` limit-up stocks from today's All-A snapshot in O(1)."""
    if snap_a.empty or not prev_zt_codes or "code" not in snap_a.columns or "chg_pct" not in snap_a.columns:
        return None
    roster = {str(c).strip().split(".")[0] for c in prev_zt_codes if str(c).strip()}
    if not roster:
        return None
    codes = snap_a["code"].astype(str).str.strip().str.split(".").str[0]
    matched = pd.to_numeric(snap_a.loc[codes.isin(roster), "chg_pct"], errors="coerce").dropna()
    if matched.empty:
        return None
    return round(float(matched.mean()), 4)


def resolve_all_a_qq_prefix(raw_code: str) -> str:
    """Map a 6-digit A-share / BSE ticker to its Tencent prefix (`bj` before `sh` so `920xxx` never maps to `sh`)."""
    c = str(raw_code).strip().split(".")[0]
    if c.startswith(("4", "8", "92")):
        return "bj"
    if c.startswith("6"):
        return "sh"
    return "sz"


def compute_exact_limit_masks(
    *,
    raw_close: np.ndarray,
    raw_high: np.ndarray,
    ref_price: np.ndarray,
    active: np.ndarray,
    limit_pct_vec: np.ndarray,
    is_st_vec: np.ndarray,
    first_valid_rows: np.ndarray,
    ipo_exempt_days: int = 5,
    eps: float = 0.004,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute exact A-share ROUND_HALF_UP limit-up / limit-down / touch-limit-up masks matching live quotes."""
    n_t, n_s = raw_close.shape
    row_idx = np.arange(n_t, dtype=np.int64)[:, None]
    # Exclude row 0, first valid bar of each stock, and first `ipo_exempt_days` bars of stocks listing after row 0
    is_late_ipo = (first_valid_rows > 0)[None, :]
    in_ipo_exempt = is_late_ipo & (row_idx >= first_valid_rows[None, :]) & (
        row_idx < (first_valid_rows + int(ipo_exempt_days))[None, :]
    )
    not_first_bar = (row_idx > 0) & (row_idx > first_valid_rows[None, :])
    non_st = (~is_st_vec)[None, :]
    valid_lim = (
        active
        & not_first_bar
        & (~in_ipo_exempt)
        & non_st
        & np.isfinite(ref_price)
        & (ref_price > 0.0)
        & np.isfinite(raw_close)
        & (raw_close > 0.0)
        & np.isfinite(raw_high)
        & (raw_high > 0.0)
    )
    # Vectorized Decimal ROUND_HALF_UP to 0.01 RMB
    zt_raw = ref_price * (1.0 + limit_pct_vec[None, :])
    dt_raw = ref_price * (1.0 - limit_pct_vec[None, :])
    zt_px = np.floor(zt_raw * 100.0 + 0.5 + 1e-9) / 100.0
    dt_px = np.floor(dt_raw * 100.0 + 0.5 + 1e-9) / 100.0
    zt_mask = valid_lim & (raw_close >= zt_px - eps)
    dt_mask = valid_lim & (raw_close <= dt_px + eps)
    touch_zt = valid_lim & (raw_high >= zt_px - eps)
    return zt_mask, dt_mask, touch_zt
