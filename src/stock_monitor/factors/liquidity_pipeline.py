"""Stateless causal Liquidity Summary & Multi-Horizon Concentration Pipeline (`factors/liquidity_pipeline.py`).

Synthesizes:
  1. Top Hero All-A & Hard Tech (TMT + STAR 50) turnover pulse metrics (`turnover_summary`).
  2. Synchronized `1:1` 3-year (`750`-session) time-series history (`turnover_summary["history"]`)
     powering all 4 Top Liquidity Observatory charts:
       - `#all-a-turnover-chart` (All-A Turnover + 5D / 20D / 60D MAs + Tech Slice)
       - `#tech-turnover-chart` (TMT Share + Broad-Tech Share + 20D / 60D MAs)
       - `#pareto-conc-chart` (Top 5% / Top 10% / 10%-50% Mid-Tier / Bottom 50% Tail + 40D Pairwise Corr)
       - `#index-tier-chart` (SSE 50 / CSI 300 / CSI 500 / CSI 1000 / Micro-Cap & ChiNext / STAR 50 / BSE 50 / Dividend %)
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

from stock_monitor.config import AppConfig
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.domain.signals import ScoreCard
from stock_monitor.operators.microstructure import compute_turnover_volume_profile
from stock_monitor.operators.normalization import safe_denom

_TMT_SECTORS = ("Electronics", "Communications", "Computers", "Media")

_TIER_INDEX_SPECS: tuple[tuple[str, str], ...] = (
    ("sse50_share_pct", "000016.SH"),
    ("csi300_share_pct", "000300.SH"),
    ("csi500_share_pct", "000905.SH"),
    ("csi1000_share_pct", "000852.SH"),
    ("chinext_share_pct", "399006.SZ"),
    ("star50_share_pct", "000688.SH"),
    ("bse50_share_pct", "899050.BJ"),
    ("div_share_pct", "000922.CSI"),
)


def _to_iso_index(s: pd.Series) -> pd.Series:
    if s.empty:
        return pd.Series(dtype=float)
    out = s.copy()
    out.index = pd.Index([d.strftime("%Y-%m-%d") if hasattr(d, "strftime") else str(d)[:10] for d in out.index])
    return out[~out.index.duplicated(keep="last")].sort_index()


def _nullable_list(s: pd.Series, idx: pd.Index, decimals: int = 2) -> list[float | None]:
    if s.empty:
        return [None] * len(idx)
    aligned = _to_iso_index(s).reindex(idx)
    return [round(float(v), decimals) if pd.notna(v) and np.isfinite(float(v)) else None for v in aligned]


def _last_valid(vals: list[float | None]) -> float | None:
    for v in reversed(vals):
        if v is not None:
            return v
    return None


def _compute_index_share_list(
    provider: MarketDataProvider,
    symbol: str,
    idx: pd.Index,
    all_tn_s: pd.Series,
    now_cst: datetime | None,
) -> list[float | None]:
    df = provider.get_asset_bars(symbol)
    if df.empty or "amount" not in df.columns:
        return [None] * len(idx)
    raw_amt = _to_iso_index(df["amount"].astype(float))
    pos_dates = set(raw_amt[raw_amt > 0.0].index)
    if not pos_dates:
        return [None] * len(idx)
    prof = compute_turnover_volume_profile(df["amount"], now_cst=now_cst)
    eff_tn = _to_iso_index(prof["effective_tn_series"]).reindex(idx)
    sh_s = 100.0 * eff_tn / safe_denom(all_tn_s)
    out: list[float | None] = []
    for dt_s, val in zip(idx, sh_s):
        if str(dt_s) in pos_dates and pd.notna(val) and np.isfinite(float(val)):
            out.append(round(float(np.clip(float(val), 0.0, 100.0)), 2))
        else:
            out.append(None)
    return out


def build_liquidity_summary(
    provider: MarketDataProvider,
    cfg: AppConfig,
    *,
    broad_card: ScoreCard,
    tech_meta: dict[str, Any],
    now_cst: datetime | None = None,
) -> dict[str, Any]:
    """Build top-level `turnover_summary` including Hero metrics, `tech`, `concentration`, and `history` arrays."""
    max_pts = int(cfg.windows.get("percentile_lookback", 750))
    m12_r = next((r for r in broad_card.readings if r.indicator_id == "M1.12"), None)
    ex12 = (m12_r.extra or {}) if m12_r is not None else {}

    all_a_df = provider.get_asset_bars(cfg.benchmarks["all_a"])
    all_a_amt = all_a_df["amount"] if (not all_a_df.empty and "amount" in all_a_df.columns) else pd.Series(dtype=float)
    t_all = compute_turnover_volume_profile(all_a_amt, now_cst=now_cst)
    eff_all_tn = _to_iso_index(t_all["effective_tn_series"])

    sw_tbl = provider.get_sw_sector_table()
    if not sw_tbl.empty:
        tmt_sub = sw_tbl[sw_tbl["sector_name"].isin(_TMT_SECTORS)]
        tot_mkt = sw_tbl.groupby("trade_date")["total_market_amount"].first().sort_index()
        tmt_amt = tmt_sub.groupby("trade_date")["amount"].sum().reindex(tot_mkt.index).fillna(0.0)
        tmt_share_raw = 100.0 * tmt_amt / safe_denom(tot_mkt)
    else:
        tmt_amt = pd.Series(dtype=float)
        tmt_share_raw = pd.Series(dtype=float)

    t_tech = compute_turnover_volume_profile(tmt_amt, now_cst=now_cst)
    eff_tech_yi = _to_iso_index(t_tech["effective_tn_series"]) * 10000.0
    tmt_share_s = _to_iso_index(tmt_share_raw)

    star_df = provider.get_asset_bars("000688.SH")
    star_amt = star_df["amount"] if (not star_df.empty and "amount" in star_df.columns) else pd.Series(dtype=float)
    t_star = compute_turnover_volume_profile(star_amt, now_cst=now_cst)
    eff_star_yi = _to_iso_index(t_star["effective_tn_series"]) * 10000.0

    mb = provider.get_broad_internals()
    top5_red = float(cfg.thresholds.get("broad", {}).get("top5_conc_crowded", 48.0))
    micro_red = float(cfg.thresholds.get("broad", {}).get("micro_cap_crowded", 48.0))

    idx = eff_all_tn.dropna().index[-max_pts:]
    if len(idx) > 0:
        all_tn_s = eff_all_tn.reindex(idx).ffill().fillna(0.0)
        all_ma5_s = all_tn_s.rolling(5, min_periods=1).mean()
        all_ma20_s = all_tn_s.rolling(20, min_periods=1).mean()
        all_ma60_s = all_tn_s.rolling(60, min_periods=1).mean()
        tech_yi_s = eff_tech_yi.reindex(idx).ffill().fillna(0.0)
        tech_ma20_s = tech_yi_s.rolling(20, min_periods=1).mean()
        tech_ma60_s = tech_yi_s.rolling(60, min_periods=1).mean()
        sh_s = tmt_share_s.reindex(idx).ffill().fillna(0.0)
        sh_ma20_s = sh_s.rolling(20, min_periods=1).mean()
        sh_ma60_s = sh_s.rolling(60, min_periods=1).mean()
        star_s = eff_star_yi.reindex(idx).ffill().fillna(0.0)

        # 1. Pareto Cross-Sectional 100%-Partition Concentration (Top 10% + [10%..50%] + Bottom 50% == 100%, Top 5% nested)
        top5_list = _nullable_list(mb["top5_conc_pct"], idx, 2) if (not mb.empty and "top5_conc_pct" in mb.columns) else [None] * len(idx)
        top10_list = _nullable_list(mb["top10_conc_pct"], idx, 2) if (not mb.empty and "top10_conc_pct" in mb.columns) else [None] * len(idx)
        bot50_list = _nullable_list(mb["bottom50_conc_pct"], idx, 2) if (not mb.empty and "bottom50_conc_pct" in mb.columns) else [None] * len(idx)
        raw_mid_list = (
            _nullable_list(mb["mid10_50_conc_pct"], idx, 2)
            if (not mb.empty and "mid10_50_conc_pct" in mb.columns)
            else [None] * len(idx)
        )
        mid10_50_list: list[float | None] = []
        for raw_m, t10, b50 in zip(raw_mid_list, top10_list, bot50_list):
            if t10 is not None and b50 is not None:
                mid10_50_list.append(round(float(np.clip(100.0 - t10 - b50, 0.0, 100.0)), 2))
            else:
                mid10_50_list.append(raw_m)
        pcorr_list = _nullable_list(mb["pairwise_corr"], idx, 3) if (not mb.empty and "pairwise_corr" in mb.columns) else [None] * len(idx)

        # 2. Index Cap-Tier & Growth-Board Turnover Shares (% of All-A)
        tier_lists: dict[str, list[float | None]] = {
            key: _compute_index_share_list(provider, sym, idx, all_tn_s, now_cst)
            for key, sym in _TIER_INDEX_SPECS
        }
        micro_list: list[float | None] = []
        for v300, v500, v1000 in zip(
            tier_lists["csi300_share_pct"],
            tier_lists["csi500_share_pct"],
            tier_lists["csi1000_share_pct"],
        ):
            if v300 is not None and v500 is not None and v1000 is not None:
                micro_list.append(round(float(np.clip(100.0 - (v300 + v500 + v1000), 0.0, 100.0)), 2))
            else:
                micro_list.append(None)

        history: dict[str, Any] = {
            "dates": [str(d) for d in idx],
            "all_a_turnover_tn": [round(float(v), 4) for v in all_tn_s],
            "all_a_ma5_tn": [round(float(v), 4) for v in all_ma5_s],
            "all_a_ma20_tn": [round(float(v), 4) for v in all_ma20_s],
            "all_a_ma60_tn": [round(float(v), 4) for v in all_ma60_s],
            "tech_turnover_yi": [round(float(v), 1) for v in tech_yi_s],
            "tech_ma20_yi": [round(float(v), 1) for v in tech_ma20_s],
            "tech_ma60_yi": [round(float(v), 1) for v in tech_ma60_s],
            "tmt_share_pct": [round(float(v), 2) for v in sh_s],
            "tmt_share_ma20_pct": [round(float(v), 2) for v in sh_ma20_s],
            "tmt_share_ma60_pct": [round(float(v), 2) for v in sh_ma60_s],
            "star50_turnover_yi": [round(float(v), 1) for v in star_s],
            "top5_conc_pct": top5_list,
            "top10_conc_pct": top10_list,
            "mid10_50_conc_pct": mid10_50_list,
            "bottom50_conc_pct": bot50_list,
            "pairwise_corr": pcorr_list,
            **tier_lists,
            "micro_cap_share_pct": micro_list,
            "tmt_red_line_pct": float(cfg.thresholds["tech"]["tmt_crowding_red_pct"]),
            "tmt_ice_line_pct": float(cfg.thresholds["tech"]["tmt_crowding_ice_pct"]),
            "top5_red_line_pct": top5_red,
            "micro_red_line_pct": micro_red,
        }
        conc_summary = {
            "top5_conc_pct": _last_valid(top5_list),
            "top10_conc_pct": _last_valid(top10_list),
            "mid10_50_conc_pct": _last_valid(mid10_50_list),
            "bottom50_conc_pct": _last_valid(bot50_list),
            "pairwise_corr": _last_valid(pcorr_list),
            "sse50_share_pct": _last_valid(tier_lists["sse50_share_pct"]),
            "csi300_share_pct": _last_valid(tier_lists["csi300_share_pct"]),
            "csi500_share_pct": _last_valid(tier_lists["csi500_share_pct"]),
            "csi1000_share_pct": _last_valid(tier_lists["csi1000_share_pct"]),
            "micro_cap_share_pct": _last_valid(micro_list),
            "chinext_share_pct": _last_valid(tier_lists["chinext_share_pct"]),
            "star50_share_pct": _last_valid(tier_lists["star50_share_pct"]),
            "bse50_share_pct": _last_valid(tier_lists["bse50_share_pct"]),
            "div_share_pct": _last_valid(tier_lists["div_share_pct"]),
        }
    else:
        history = {"dates": []}
        conc_summary = {}

    mb_df = provider.get_broad_internals()
    adv_cnt: int | None = None
    dec_cnt: int | None = None
    tot_cnt: int | None = None
    if not mb_df.empty:
        last_mb = mb_df.iloc[-1]
        if pd.notna(last_mb.get("adv_count")):
            adv_cnt = int(round(float(last_mb["adv_count"])))
        if pd.notna(last_mb.get("dec_count")):
            dec_cnt = int(round(float(last_mb["dec_count"])))
        if pd.notna(last_mb.get("total_count")):
            tot_cnt = int(round(float(last_mb["total_count"])))

    return {
        "actual_turnover_tn": ex12.get("actual_turnover_tn", t_all["actual_turnover_tn"]),
        "projected_turnover_tn": ex12.get("projected_turnover_tn", t_all["projected_turnover_tn"]),
        "effective_turnover_tn": ex12.get("effective_turnover_tn", t_all["effective_turnover_tn"]),
        "is_intraday_projected": bool(ex12.get("is_intraday_projected", t_all["is_intraday_projected"])),
        "intraday_cum_fraction": ex12.get("intraday_cum_fraction", t_all["intraday_cum_fraction"]),
        "prev_turnover_tn": ex12.get("prev_turnover_tn", t_all["prev_turnover_tn"]),
        "delta_prev_yi": ex12.get("delta_prev_yi", t_all["delta_prev_yi"]),
        "delta_prev_pct": ex12.get("delta_prev_pct", t_all["delta_prev_pct"]),
        "ma5_turnover_tn": ex12.get("ma5_turnover_tn", t_all["ma5_turnover_tn"]),
        "ma20_turnover_tn": ex12.get("ma20_turnover_tn", t_all["ma20_turnover_tn"]),
        "vol_ratio_5d": ex12.get("vol_ratio_5d", t_all["vol_ratio_5d"]),
        "vol_ratio_20d": ex12.get("vol_ratio_20d", t_all["vol_ratio_20d"]),
        "percentile_3y": m12_r.percentile_3y if m12_r is not None else None,
        "adv_count": adv_cnt,
        "dec_count": dec_cnt,
        "total_count": tot_cnt,
        "tech": dict(tech_meta.get("tech_turnover_profile") or {}),
        "concentration": conc_summary,
        "history": history,
    }
