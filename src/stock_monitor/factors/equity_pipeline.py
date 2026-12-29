"""Generic EquityPipeline providing 3-Level Resonance & 2xATR risk diagnostics for watchlist stocks."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from stock_monitor.config import AppConfig
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.operators.microstructure import compute_amihud_illiq
from stock_monitor.operators.normalization import latest_percentile_causal, safe_denom
from stock_monitor.operators.regression import compute_right_skewed_rsrs
from stock_monitor.operators.trend import (
    compute_atr,
    compute_bias_pct,
    compute_llt,
    compute_relative_strength,
    compute_rsi,
    compute_sma,
)


def evaluate_stock_diagnostics(
    spec: AssetSpec,
    provider: MarketDataProvider,
    cfg: AppConfig,
    *,
    broad_score: float | None,
    sector_diagnostics: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Evaluate a single watchlist stock across Broad x Parent Sector x Stock Technicals."""
    bars = provider.get_asset_bars(spec.symbol, price_mode="adj_bwd")
    raw_bars = provider.get_asset_bars(spec.symbol, price_mode="raw")
    bench_bars = provider.get_asset_bars(spec.benchmark, price_mode="adj_bwd")

    if bars.empty or bench_bars.empty:
        return {
            "symbol": spec.symbol,
            "name": spec.name,
            "parent_sector": spec.parent_sector,
            "signal": SignalState.WARMUP.value,
            "resonance_state": "Warmup",
            "verdict": "Insufficient historical equity bars.",
        }

    close = bars["close"].astype(float)
    high = bars["high"].astype(float)
    low = bars["low"].astype(float)
    amt = bars["amount"].astype(float)
    mv = bars["free_float_mv"].astype(float) if "free_float_mv" in bars.columns else amt * 35.0
    bench_close = bench_bars["close"].reindex(close.index).ffill()

    ma_short_w = int(cfg.windows.get("ma_short", 20))
    ma_mid_w = int(cfg.windows.get("ma_mid", 60))
    llt_w = int(cfg.windows.get("llt_period", 20))
    ols_w = int(cfg.windows.get("rsrs_ols_window", 18))
    z_w = int(cfg.windows.get("rsrs_zscore_window", 250))
    rsi_w = int(cfg.windows.get("rsi_window", 14))
    atr_w = int(cfg.windows.get("atr_window", 14))
    win_pct = int(cfg.windows.get("percentile_lookback", 750))

    ma20 = compute_sma(close, ma_short_w)
    ma60 = compute_sma(close, ma_mid_w)
    llt = compute_llt(close, llt_w)
    llt_slope = 100.0 * (llt - llt.shift(5)) / safe_denom(llt.shift(5))
    rs_broad = compute_relative_strength(close, bench_close)

    parent_sec = spec.parent_sector
    sec_info = sector_diagnostics.get(parent_sec or "", {})
    if parent_sec:
        sec_bars = provider.get_asset_bars(parent_sec, price_mode="adj_bwd")
        if not sec_bars.empty:
            rs_sec = compute_relative_strength(close, sec_bars["close"].reindex(close.index).ffill())
            alpha_vs_sec_20d = (
                100.0 * (float(rs_sec.iloc[-1]) / float(rs_sec.iloc[-21]) - 1.0)
                if len(rs_sec) >= 21
                else 0.0
            )
        else:
            alpha_vs_sec_20d = 0.0
    else:
        alpha_vs_sec_20d = 0.0

    rsrs_df = compute_right_skewed_rsrs(high, low, ols_window=ols_w, zscore_window=min(z_w, max(60, len(close) - 20)))
    bias_20 = compute_bias_pct(close, window=ma_short_w)
    rsi_14 = compute_rsi(close, window=rsi_w)

    turnover_pct = 100.0 * amt / safe_denom(mv)
    turn_pct_opt = latest_percentile_causal(turnover_pct, window=win_pct, min_periods=40, last_valid=True)
    illiq_s = compute_amihud_illiq(
        pd.DataFrame({"stk": close.pct_change()}),
        pd.DataFrame({"stk": amt}),
    )

    cur_adj_close = float(close.iloc[-1])
    cur_raw_close = (
        float(raw_bars["close"].astype(float).iloc[-1])
        if not raw_bars.empty and "close" in raw_bars.columns
        else cur_adj_close
    )
    # Forward-normalize adjusted series to current RMB trading quote scale (qfq at as_of_date)
    rmb_scale = cur_raw_close / max(cur_adj_close, 1e-9)
    qfq_close = close * rmb_scale
    qfq_high = high * rmb_scale
    qfq_low = low * rmb_scale
    qfq_llt = llt * rmb_scale

    def _stk_ret(days: int) -> float | None:
        if len(close) >= days + 1:
            return round(100.0 * (cur_adj_close / float(close.iloc[-(days + 1)]) - 1.0), 2)
        return None

    ret_7d = _stk_ret(7)
    ret_30d = _stk_ret(30)
    ret_60d = _stk_ret(60)
    ret_90d = _stk_ret(90)
    ret_180d = _stk_ret(180)
    ret_250d = _stk_ret(250)
    ret_750d = _stk_ret(750)
    ret_1250d = _stk_ret(1250)
    rmb_atr_s = compute_atr(qfq_high, qfq_low, qfq_close, window=atr_w)
    cur_atr = float(rmb_atr_s.dropna().iloc[-1]) if not rmb_atr_s.dropna().empty else cur_raw_close * 0.025
    stop_2atr = round(max(0.01, cur_raw_close - 2.0 * cur_atr), 3)
    chandelier_20d = round(max(0.01, float(qfq_high.iloc[-20:].max()) - 2.0 * cur_atr), 3)
    ma_bull = bool(
        not ma20.dropna().empty
        and not ma60.dropna().empty
        and cur_adj_close > float(ma20.iloc[-1]) > float(ma60.iloc[-1])
    )
    rsrs_val = float(rsrs_df["right_skewed_rsrs"].dropna().iloc[-1]) if not rsrs_df["right_skewed_rsrs"].dropna().empty else 0.0
    cur_bias = float(bias_20.dropna().iloc[-1]) if not bias_20.dropna().empty else 0.0
    cur_rsi = float(rsi_14.dropna().iloc[-1]) if not rsi_14.dropna().empty else 50.0
    cur_turn_pct = float(turn_pct_opt) if turn_pct_opt is not None else 50.0

    # Individual Stock Margin Balance & Circulating Cap Ratio (T+1 causal disclosure)
    stk_mrg_map = provider.get_margin_equity_causal([spec.symbol], close.index)
    stk_mrg_df = stk_mrg_map.get(spec.symbol, pd.DataFrame())
    stk_mrg_bal: float | None = None
    stk_mrg_ratio: float | None = None
    stk_mrg_pct3y: float | None = None
    stk_mrg_net5d: float | None = None
    stk_mrg_obs: str | None = None
    if not stk_mrg_df.empty and not stk_mrg_df["rzyezb_pct"].dropna().empty:
        zb_stk = stk_mrg_df["rzyezb_pct"]
        stk_mrg_ratio = round(float(zb_stk.dropna().iloc[-1]), 2)
        zb_stk_opt = latest_percentile_causal(zb_stk, window=win_pct, min_periods=40, last_valid=True)
        if zb_stk_opt is not None:
            stk_mrg_pct3y = round(float(zb_stk_opt), 1)
        if not stk_mrg_df["rzye_yi"].dropna().empty:
            stk_mrg_bal = round(float(stk_mrg_df["rzye_yi"].dropna().iloc[-1]), 2)
        if not stk_mrg_df["rzjme_5d_yi"].dropna().empty:
            stk_mrg_net5d = round(float(stk_mrg_df["rzjme_5d_yi"].dropna().iloc[-1]), 2)
        if not stk_mrg_df["obs_date"].dropna().empty:
            stk_mrg_obs = str(stk_mrg_df["obs_date"].dropna().iloc[-1])

    # 3-Level Resonance Logic: Broad Gate x Sector Crowding Gate x Stock Alpha/Trend Gate (preserve explicit 0.0!)
    b_val = 50.0 if broad_score is None else float(broad_score)
    broad_ok = b_val >= 35.0
    raw_sec_crowd = sec_info.get("crowding_percentile_3y")
    sec_crowd = 50.0 if raw_sec_crowd is None else float(raw_sec_crowd)
    sec_overcrowded = sec_crowd >= cfg.thresholds["tech"]["sector_crowding_red_percentile"]
    stock_strong = ma_bull and (rsrs_val > 0.2 or alpha_vs_sec_20d > 0.0)
    high_lev_broken = (stk_mrg_pct3y is not None and stk_mrg_pct3y >= 90.0 and not ma_bull)

    if not broad_ok:
        sig = SignalState.BEARISH_EXIT
        res_state = "Blocked by Systemic Broad Risk"
        verdict = f"Broad regime risk-off (score {broad_score}); stand aside or enforce hard stop at {stop_2atr}."
    elif high_lev_broken:
        sig = SignalState.WARNING
        res_state = "Sector/Stock Overheated Warning"
        verdict = (
            f"Below MA20/60 with crowded margin leverage ({stk_mrg_ratio:.2f}%, {stk_mrg_pct3y:.0f}th pct); "
            f"guard against retail margin unwind toward {stop_2atr}."
        )
    elif sec_overcrowded or cur_bias > 15.0:
        sig = SignalState.WARNING
        res_state = "Sector/Stock Overheated Warning"
        verdict = (
            f"Parent sector crowding at {sec_crowd:.0f}th pct (20D BIAS {cur_bias:+.1f}%); "
            f"avoid chasing highs, trail stop at {stop_2atr}."
        )
    elif stock_strong and alpha_vs_sec_20d >= 0.0:
        sig = SignalState.BULLISH_ENTRY
        res_state = "3-Level Bullish Resonance (Sector Leader)"
        verdict = (
            f"True sector leader (+{alpha_vs_sec_20d:.1f}% 20D alpha vs sector, RSRS {rsrs_val:+.2f}); "
            f"2xATR risk stop at {stop_2atr}."
        )
    elif ma_bull:
        sig = SignalState.NEUTRAL_HOLD
        res_state = "Uptrend Follower (Sector Laggard)"
        verdict = f"Positive trend but trails sector by {alpha_vs_sec_20d:.1f}%; prefer sector ETF unless alpha turns up."
    else:
        sig = SignalState.NEUTRAL_HOLD
        res_state = "Below Trend / Consolidation"
        verdict = f"Below MA20/MA60 trend alignment; wait for LLT & RSRS confirmation."

    return {
        "symbol": spec.symbol,
        "name": spec.name,
        "parent_sector": parent_sec,
        "close": round(cur_raw_close, 3),
        "ret_7d_pct": ret_7d,
        "ret_30d_pct": ret_30d,
        "ret_60d_pct": ret_60d if ret_60d is not None else 0.0,
        "ret_90d_pct": ret_90d,
        "ret_180d_pct": ret_180d,
        "ret_250d_pct": ret_250d,
        "ret_750d_pct": ret_750d,
        "ret_1250d_pct": ret_1250d,
        "stop_loss_2atr": stop_2atr,
        "chandelier_20d_ref": chandelier_20d,
        "atr_14": round(cur_atr, 3),
        "ma_bull_aligned": ma_bull,
        "alpha_vs_sector_20d_pct": round(alpha_vs_sec_20d, 2),
        "rs_vs_broad": round(float(rs_broad.iloc[-1]), 2),
        "right_skewed_rsrs": round(rsrs_val, 3),
        "llt_slope_5d_pct": round(float(llt_slope.dropna().iloc[-1]), 2) if not llt_slope.dropna().empty else 0.0,
        "bias_20d_pct": round(cur_bias, 2),
        "rsi_14": round(cur_rsi, 1),
        "turnover_percentile_3y": round(cur_turn_pct, 1),
        "amihud_illiq": round(float(illiq_s.dropna().iloc[-1]), 4) if not illiq_s.dropna().empty else 0.0,
        "sector_crowding_percentile": round(sec_crowd, 1),
        "margin_balance_yi": stk_mrg_bal,
        "margin_cap_ratio_pct": stk_mrg_ratio,
        "margin_cap_percentile_3y": stk_mrg_pct3y,
        "margin_net_5d_yi": stk_mrg_net5d,
        "margin_obs_date": stk_mrg_obs,
        "resonance_state": res_state,
        "signal": sig.value,
        "verdict": verdict,
        "history_dates": [
            d.strftime("%Y-%m-%d")
            for d in pd.to_datetime(qfq_close.iloc[-int(cfg.windows.get("chart_history_days", 1250)) :].index)
        ],
        "history_close": [
            round(float(v), 3)
            for v in qfq_close.iloc[-int(cfg.windows.get("chart_history_days", 1250)) :].to_numpy()
        ],
        "history_llt": [
            round(float(v), 3)
            for v in qfq_llt.iloc[-int(cfg.windows.get("chart_history_days", 1250)) :].to_numpy()
        ],
    }
