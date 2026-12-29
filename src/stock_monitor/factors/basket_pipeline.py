"""Generic capability-driven BasketPipeline for any sector basket, index, or thematic ETF."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from stock_monitor.config import AppConfig
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.operators.microstructure import compute_realized_vol_ann
from stock_monitor.operators.normalization import latest_percentile_causal, safe_denom
from stock_monitor.operators.regression import compute_right_skewed_rsrs
from stock_monitor.operators.trend import (
    compute_bias_pct,
    compute_llt,
    compute_relative_strength,
    compute_rrg_coordinates,
    compute_rsi,
    compute_sharpe_momentum,
)


def evaluate_sector_basket(
    spec: AssetSpec,
    provider: MarketDataProvider,
    cfg: AppConfig,
) -> dict[str, Any]:
    """Compute standardized crowding, breadth, RS, RSRS, LLT, RRG, and momentum for ANY sector/index."""
    bars = provider.get_asset_bars(spec.symbol, price_mode="adj_bwd")
    bench_bars = provider.get_asset_bars(spec.benchmark, price_mode="adj_bwd")
    all_a_bars = provider.get_asset_bars(cfg.benchmarks.get("all_a", "000985.CSI"), price_mode="adj_bwd")

    if bars.empty or bench_bars.empty:
        return {
            "symbol": spec.symbol,
            "name": spec.name,
            "barbell_role": spec.barbell_role.value,
            "include_in_barbell": spec.include_in_barbell,
            "score": None,
            "signal": SignalState.WARMUP.value,
            "rrg_quadrant": "Warmup",
            "verdict": "Insufficient price bars for sector evaluation.",
        }

    close = bars["close"].astype(float)
    high = bars["high"].astype(float)
    low = bars["low"].astype(float)
    bench_close = bench_bars["close"].reindex(close.index).ffill()

    win_pct = cfg.windows.get("percentile_lookback", 750)
    min_p = cfg.windows.get("min_percentile_periods", 60)
    if len(close) < min_p:
        return {
            "symbol": spec.symbol,
            "name": spec.name,
            "barbell_role": spec.barbell_role.value,
            "include_in_barbell": spec.include_in_barbell,
            "obs_count": int(len(close)),
            "score": None,
            "signal": SignalState.WARMUP.value,
            "rrg_quadrant": "Warmup",
            "verdict": f"Warmup ({len(close)}/{min_p} bars): awaiting sufficient history.",
        }

    # 1. Turnover crowding share (%) against All-A market turnover
    mkt_amt = (
        all_a_bars["amount"].reindex(close.index).ffill()
        if not all_a_bars.empty and "amount" in all_a_bars.columns
        else pd.Series(1.0e12, index=close.index)
    )
    sw_tbl = provider.get_sw_sector_table()
    if spec.sw_industry and not sw_tbl.empty:
        sub_sw = sw_tbl[sw_tbl["sector_name"] == spec.sw_industry].set_index("trade_date").sort_index()
        if not sub_sw.empty:
            crowding_s = 100.0 * sub_sw["amount"] / safe_denom(sub_sw["total_market_amount"])
            crowding_s = crowding_s.reindex(close.index).ffill()
        else:
            crowding_s = 100.0 * bars["amount"].astype(float) / safe_denom(mkt_amt)
    else:
        crowding_s = 100.0 * bars["amount"].astype(float) / safe_denom(mkt_amt)

    crowd_pct_opt = latest_percentile_causal(crowding_s, window=win_pct, min_periods=min_p, last_valid=True)

    # 2. Internal MA20 / MA60 breadth & narrow-leadership divergence check
    ma20_b = bars["ma20_breadth_pct"] if "ma20_breadth_pct" in bars.columns else pd.Series(50.0, index=close.index)
    ma60_b = bars["ma60_breadth_pct"] if "ma60_breadth_pct" in bars.columns else pd.Series(50.0, index=close.index)
    near_20d_high = close.iloc[-1] >= 0.97 * float(close.iloc[-20:].max())
    breadth_floor = cfg.thresholds["tech"]["internal_breadth_divergence_floor"]
    cur_ma20_b = float(ma20_b.dropna().iloc[-1]) if not ma20_b.dropna().empty else 50.0
    narrow_divergence = bool(near_20d_high and cur_ma20_b < breadth_floor)

    # 3. Relative Strength, BIAS, RSRS, LLT, Sharpe, RRG
    rs_s = compute_relative_strength(close, bench_close)
    bias_20 = compute_bias_pct(close, cfg.windows.get("ma_short", 20))
    rsrs_df = compute_right_skewed_rsrs(
        high,
        low,
        ols_window=cfg.windows.get("rsrs_ols_window", 18),
        zscore_window=min(cfg.windows.get("rsrs_zscore_window", 250), max(60, len(close) - 20)),
    )
    llt_s = compute_llt(close, period=cfg.windows.get("llt_period", 20))
    llt_slope_pct = 100.0 * (llt_s - llt_s.shift(5)) / safe_denom(llt_s.shift(5))
    sharpe_s = compute_sharpe_momentum(close, window=cfg.windows.get("sharpe_window", 20))
    rrg_df = compute_rrg_coordinates(close, bench_close, window=cfg.windows.get("rrg_window", 14))
    rvol_s = compute_realized_vol_ann(close.pct_change(), window=int(cfg.windows.get("realized_vol_window", 20)))
    rsi_s = compute_rsi(close, window=int(cfg.windows.get("rsi_window", 14)))

    rsrs_val = float(rsrs_df["right_skewed_rsrs"].dropna().iloc[-1]) if not rsrs_df["right_skewed_rsrs"].dropna().empty else 0.0
    sharpe_val = float(sharpe_s.dropna().iloc[-1]) if not sharpe_s.dropna().empty else 0.0
    crowd_pct = float(crowd_pct_opt) if crowd_pct_opt is not None else 50.0
    llt_up = float(llt_slope_pct.dropna().iloc[-1]) > 0.0 if not llt_slope_pct.dropna().empty else False
    quad = str(rrg_df["quadrant"].iloc[-1])
    def _pct_ret(days: int) -> float | None:
        if len(close) >= days + 1:
            return round(100.0 * (float(close.iloc[-1]) / float(close.iloc[-(days + 1)]) - 1.0), 2)
        return None

    ret_7d = _pct_ret(7)
    ret_20d = _pct_ret(20)
    ret_30d = _pct_ret(30)
    ret_60d = _pct_ret(60)
    ret_90d = _pct_ret(90)
    ret_180d = _pct_ret(180)
    ret_250d = _pct_ret(250)
    ret_750d = _pct_ret(750)
    ret_1250d = _pct_ret(1250)
    ret_since_start = round(100.0 * (float(close.iloc[-1]) / float(close.iloc[0]) - 1.0), 2) if len(close) >= 2 else 0.0

    # Composite trend-minus-crowding-penalty score (0..100)
    trend_pts = float(np.clip(50.0 + 18.0 * rsrs_val + 8.0 * sharpe_val + (10.0 if llt_up else -10.0), 5.0, 95.0))
    crowd_penalty = max(0.0, (crowd_pct - 85.0) * 2.2) + (12.0 if narrow_divergence else 0.0)
    score = round(float(np.clip(trend_pts - crowd_penalty, 0.0, 100.0)), 2)

    red_pct = cfg.thresholds["tech"]["sector_crowding_red_percentile"]
    if crowd_pct >= red_pct:
        sig = SignalState.BEARISH_EXIT
        verdict = f"Overcrowded ({crowd_pct:.0f}th pct turnover); lock in gains and guard against unwind."
    elif narrow_divergence:
        sig = SignalState.WARNING
        verdict = f"Narrow leadership divergence (MA20 breadth {cur_ma20_b:.1f}% near highs); trim laggards."
    elif score >= 65.0 and quad in {"Leading", "Improving"}:
        sig = SignalState.BULLISH_ENTRY
        verdict = f"{quad} RRG quadrant with positive LLT/RSRS trend and healthy crowding ({crowd_pct:.0f}th pct)."
    elif crowd_pct <= 15.0 and cur_ma20_b <= 18.0:
        sig = SignalState.BULLISH_ENTRY
        verdict = f"Washout contrarian zone (crowding {crowd_pct:.0f}th pct, breadth {cur_ma20_b:.1f}%); accumulate."
    else:
        sig = SignalState.NEUTRAL_HOLD
        verdict = f"Neutral rotation state ({quad} quadrant, score {score:.1f}/100)."

    chart_days = int(cfg.windows.get("chart_history_days", 1250))
    rrg_clean = rrg_df[["rs_ratio", "rs_momentum"]].dropna().iloc[-chart_days:]
    rs_clean = rs_s.dropna().iloc[-chart_days:]

    # Constituent Margin Crowding (T+1 causal implied-float-cap ratio & 5D net buy) for equity-backed baskets
    sec_mrg_ratio: float | None = None
    sec_mrg_pct3y: float | None = None
    sec_mrg_net5d: float | None = None
    sec_mrg_obs: str | None = None
    mrg_members = spec.members or ((spec.etf_proxy,) if spec.etf_proxy else ())
    if mrg_members:
        m_bask = provider.get_basket_margin_causal(mrg_members, close.index)
        if not m_bask.empty and not m_bask["rzyezb_pct"].dropna().empty:
            zb_s = m_bask["rzyezb_pct"]
            sec_mrg_ratio = round(float(zb_s.dropna().iloc[-1]), 2)
            zb_pct_opt = latest_percentile_causal(
                zb_s,
                window=cfg.windows.get("percentile_lookback", 750),
                min_periods=cfg.windows.get("min_percentile_periods", 60),
                last_valid=True,
            )
            if zb_pct_opt is not None:
                sec_mrg_pct3y = round(float(zb_pct_opt), 1)
            if not m_bask["rzjme_5d_yi"].dropna().empty:
                sec_mrg_net5d = round(float(m_bask["rzjme_5d_yi"].dropna().iloc[-1]), 2)
            if not m_bask["obs_date"].dropna().empty:
                sec_mrg_obs = str(m_bask["obs_date"].dropna().iloc[-1])

    return {
        "symbol": spec.symbol,
        "name": spec.name,
        "etf_proxy": spec.etf_proxy,
        "barbell_role": spec.barbell_role.value,
        "include_in_barbell": spec.include_in_barbell,
        "obs_count": int(len(close)),
        "close": round(float(close.iloc[-1]), 3),
        "ret_7d_pct": ret_7d,
        "ret_20d_pct": ret_20d if ret_20d is not None else 0.0,
        "ret_30d_pct": ret_30d,
        "ret_60d_pct": ret_60d if ret_60d is not None else 0.0,
        "ret_90d_pct": ret_90d,
        "ret_180d_pct": ret_180d,
        "ret_250d_pct": ret_250d,
        "ret_750d_pct": ret_750d,
        "ret_1250d_pct": ret_1250d,
        "ret_since_start_pct": ret_since_start,
        "turnover_share_pct": round(float(crowding_s.iloc[-1]), 3),
        "crowding_percentile_3y": round(crowd_pct, 1),
        "margin_cap_ratio_pct": sec_mrg_ratio,
        "margin_crowding_percentile_3y": sec_mrg_pct3y,
        "margin_net_5d_yi": sec_mrg_net5d,
        "margin_obs_date": sec_mrg_obs,
        "ma20_breadth_pct": round(cur_ma20_b, 1),
        "ma60_breadth_pct": round(float(ma60_b.dropna().iloc[-1]), 1) if not ma60_b.dropna().empty else None,
        "narrow_leadership_divergence": narrow_divergence,
        "rs_vs_bench": round(float(rs_s.iloc[-1]), 2),
        "bias_20d_pct": round(float(bias_20.dropna().iloc[-1]), 2) if not bias_20.dropna().empty else 0.0,
        "right_skewed_rsrs": round(rsrs_val, 3),
        "llt_slope_5d_pct": round(float(llt_slope_pct.dropna().iloc[-1]), 2) if not llt_slope_pct.dropna().empty else 0.0,
        "sharpe_20d": round(sharpe_val, 2),
        "realized_vol_20d_pct": round(float(rvol_s.dropna().iloc[-1]), 2) if not rvol_s.dropna().empty else 0.0,
        "rsi_14": round(float(rsi_s.dropna().iloc[-1]), 1) if not rsi_s.dropna().empty else 50.0,
        "rrg_rs_ratio": round(float(rrg_df["rs_ratio"].dropna().iloc[-1]), 2) if not rrg_df["rs_ratio"].dropna().empty else 100.0,
        "rrg_rs_momentum": round(float(rrg_df["rs_momentum"].dropna().iloc[-1]), 2) if not rrg_df["rs_momentum"].dropna().empty else 100.0,
        "rrg_quadrant": quad,
        "rrg_trail_dates": [d.strftime("%Y-%m-%d") for d in pd.to_datetime(rrg_clean.index)],
        "rrg_trail_ratio": [round(float(v), 2) for v in rrg_clean["rs_ratio"].to_numpy()],
        "rrg_trail_momentum": [round(float(v), 2) for v in rrg_clean["rs_momentum"].to_numpy()],
        "rs_history_dates": [d.strftime("%Y-%m-%d") for d in pd.to_datetime(rs_clean.index)],
        "rs_history_values": [round(float(v), 2) for v in rs_clean.to_numpy()],
        "score": score,
        "signal": sig.value,
        "verdict": verdict,
    }
