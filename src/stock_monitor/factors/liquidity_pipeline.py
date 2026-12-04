"""Stateless causal Liquidity Summary & Multi-Horizon History Pipeline (`factors/liquidity_pipeline.py`).

Synthesizes:
  1. Top Hero All-A & Hard Tech (TMT + STAR 50) turnover pulse metrics (`turnover_summary`).
  2. Synchronized `1:1` 3-year (`750`-session) time-series history (`turnover_summary["history"]`)
     powering the interactive `#all-a-turnover-chart` (with 5D / 20D / 60D MAs) and
     `#tech-turnover-chart` (with TMT Share, Broad-Tech Share, 20D / 60D MAs & sub-sector shares).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd

from stock_monitor.config import AppConfig
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.domain.signals import ScoreCard
from stock_monitor.operators.microstructure import compute_turnover_volume_profile
from stock_monitor.operators.normalization import safe_denom

_TMT_SECTORS = ("Electronics", "Communications", "Computers", "Media")


def _to_iso_index(s: pd.Series) -> pd.Series:
    if s.empty:
        return pd.Series(dtype=float)
    out = s.copy()
    out.index = pd.Index([d.strftime("%Y-%m-%d") if hasattr(d, "strftime") else str(d)[:10] for d in out.index])
    return out[~out.index.duplicated(keep="last")].sort_index()


def build_liquidity_summary(
    provider: MarketDataProvider,
    cfg: AppConfig,
    *,
    broad_card: ScoreCard,
    tech_meta: dict[str, Any],
    now_cst: datetime | None = None,
) -> dict[str, Any]:
    """Build top-level `turnover_summary` including Hero metrics, `tech` comparison, and `history` arrays."""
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

    broad_sh_raw = tech_meta.get("broad_tech_share_series")
    broad_share_s = (
        _to_iso_index(broad_sh_raw)
        if isinstance(broad_sh_raw, pd.Series) and not broad_sh_raw.empty
        else tmt_share_s
    )

    star_df = provider.get_asset_bars("000688.SH")
    star_amt = star_df["amount"] if (not star_df.empty and "amount" in star_df.columns) else pd.Series(dtype=float)
    t_star = compute_turnover_volume_profile(star_amt, now_cst=now_cst)
    eff_star_yi = _to_iso_index(t_star["effective_tn_series"]) * 10000.0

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
        broad_sh_s = broad_share_s.reindex(idx).ffill().fillna(sh_s)
        star_s = eff_star_yi.reindex(idx).ffill().fillna(0.0)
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
            "broad_tech_share_pct": [round(float(v), 2) for v in broad_sh_s],
            "star50_turnover_yi": [round(float(v), 1) for v in star_s],
            "tmt_red_line_pct": float(cfg.thresholds["tech"]["tmt_crowding_red_pct"]),
            "tmt_ice_line_pct": float(cfg.thresholds["tech"]["tmt_crowding_ice_pct"]),
        }
    else:
        history = {"dates": []}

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
        "tech": dict(tech_meta.get("tech_turnover_profile") or {}),
        "history": history,
    }
