"""Module 3: Broad Tech & 7-Track Growth Offense Radar (M3.17 - M3.25)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

from stock_monitor.config import AppConfig
from stock_monitor.data.calendar import align_cross_market_returns
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.domain.enums import BarbellRole, SignalState
from stock_monitor.domain.signals import ScoreCard
from stock_monitor.factors.basket_pipeline import evaluate_sector_basket
from stock_monitor.factors.scoring import (
    aggregate_weighted_scores,
    build_indicator_reading,
    compute_series_stats,
)
from stock_monitor.operators.derivatives import compute_roll_adjusted_futures_close
from stock_monitor.operators.microstructure import compute_turnover_volume_profile, compute_volume_price_corr
from stock_monitor.operators.normalization import (
    rolling_percentile_causal,
    safe_denom,
    score_crowding_regime_0_100,
    to_polarity_score_0_100,
)
from stock_monitor.operators.regression import compute_right_skewed_rsrs
from stock_monitor.operators.trend import compute_bias_pct, compute_llt, compute_relative_strength


def evaluate_tech_offense_module(
    provider: MarketDataProvider,
    cfg: AppConfig,
    *,
    now_cst: datetime | None = None,
) -> tuple[ScoreCard, dict[str, Any]]:
    """Evaluate all 9 Hard Tech Offense indicator groups (M3.17 - M3.25) and rank tech sub-sectors."""
    win_pct = cfg.windows.get("percentile_lookback", 750)
    min_p = cfg.windows.get("min_percentile_periods", 60)
    th = cfg.thresholds["tech"]

    # 1. Evaluate all 7 Barbell Offense tracks (Computing, CN Sub, Semi, AI Software, Robotics/EV, New Energy, HK Tech)
    offense_specs = provider.universe.list_assets(barbell_role=BarbellRole.OFFENSE, include_in_barbell=True)
    sub_diags = [evaluate_sector_basket(sp, provider, cfg) for sp in offense_specs]
    sub_diags_sorted = sorted(sub_diags, key=lambda d: 0.0 if d.get("score") is None else float(d["score"]), reverse=True)

    # Top-layer Official Broad Tech Composite (000993.CSI 45% + 000994.CSI 20% + 399808.SZ 20% + 513180.SH 15%)
    bt_bench = provider.get_broad_tech_benchmarks(fallback_specs=offense_specs)
    tech_close: pd.Series = bt_bench["tech_close"]
    tech_high: pd.Series = bt_bench["tech_high"]
    tech_low: pd.Series = bt_bench["tech_low"]
    ashare_tech_close: pd.Series = bt_bench["ashare_tech_close"]
    hk_tech_close: pd.Series = bt_bench["hk_tech_close"]
    ne_amt_s: pd.Series = bt_bench["new_energy_amount"]
    hk_amt_s: pd.Series = bt_bench["hk_tech_amount"]
    official_tech_amt_s: pd.Series = bt_bench["official_tech_amount"]

    # M3.17: TMT & Broad-Tech Turnover Share % (preserving 38.5% TMT crowding red-line calibration)
    sw_tbl = provider.get_sw_sector_table()
    tmt_names = ["Electronics", "Communications", "Computers", "Media"]
    tmt_amt = pd.Series(dtype=float)
    broad_tech_share_s = pd.Series(dtype=float)
    sub_turnover_yi: dict[str, float] = {}
    if not sw_tbl.empty:
        tmt_sub = sw_tbl[sw_tbl["sector_name"].isin(tmt_names)]
        tot_mkt = sw_tbl.groupby("trade_date")["total_market_amount"].first().sort_index()
        tmt_amt = tmt_sub.groupby("trade_date")["amount"].sum().reindex(tot_mkt.index).fillna(0.0)
        tmt_share_s = 100.0 * tmt_amt / safe_denom(tot_mkt)
        ne_aligned = ne_amt_s.reindex(tot_mkt.index).ffill().fillna(0.0) if not ne_amt_s.empty else 0.0
        hk_aligned = hk_amt_s.reindex(tot_mkt.index).ffill().fillna(0.0) if not hk_amt_s.empty else 0.0
        broad_tech_amt = tmt_amt + ne_aligned + hk_aligned
        broad_tech_share_s = 100.0 * broad_tech_amt / safe_denom(tot_mkt)
        sub_shares = {
            sec: round(
                float(
                    100.0
                    * sw_tbl[sw_tbl["sector_name"] == sec].set_index("trade_date")["amount"].iloc[-1]
                    / tot_mkt.iloc[-1]
                ),
                2,
            )
            for sec in tmt_names
            if not sw_tbl[sw_tbl["sector_name"] == sec].empty
        }
        sub_turnover_yi = {
            sec: round(
                float(sw_tbl[sw_tbl["sector_name"] == sec].set_index("trade_date")["amount"].iloc[-1]) / 1e8,
                1,
            )
            for sec in tmt_names
            if not sw_tbl[sw_tbl["sector_name"] == sec].empty
        }
        if not ne_amt_s.dropna().empty and float(tot_mkt.iloc[-1]) > 0:
            ne_last = float(ne_amt_s.reindex(tot_mkt.index).ffill().dropna().iloc[-1])
            sub_shares["NewEnergy"] = round(100.0 * ne_last / float(tot_mkt.iloc[-1]), 2)
            sub_turnover_yi["NewEnergy"] = round(ne_last / 1e8, 1)
        if not hk_amt_s.dropna().empty and float(tot_mkt.iloc[-1]) > 0:
            hk_last = float(hk_amt_s.reindex(tot_mkt.index).ffill().dropna().iloc[-1])
            sub_shares["HKTechETF"] = round(100.0 * hk_last / float(tot_mkt.iloc[-1]), 2)
            sub_turnover_yi["HKTechETF"] = round(hk_last / 1e8, 1)
    else:
        tmt_share_s = pd.Series(dtype=float)
        sub_shares = {}

    t_tech_prof = compute_turnover_volume_profile(tmt_amt, now_cst=now_cst)
    sh_clean = tmt_share_s.dropna()
    cur_sh = round(float(sh_clean.iloc[-1]), 2) if not sh_clean.empty else None
    sh_delta_prev = round(float(sh_clean.iloc[-1] - sh_clean.iloc[-2]), 2) if len(sh_clean) >= 2 else None

    star50_bars = provider.get_asset_bars("000688.SH")
    star_amt_s = star50_bars["amount"] if (not star50_bars.empty and "amount" in star50_bars.columns) else pd.Series(dtype=float)
    t_star_prof = compute_turnover_volume_profile(star_amt_s, now_cst=now_cst)

    def _tn_to_yi(val: float | None) -> float | None:
        return round(float(val) * 10000.0, 1) if val is not None else None

    tech_turnover_profile: dict[str, Any] = {
        "actual_turnover_yi": _tn_to_yi(t_tech_prof["actual_turnover_tn"]),
        "projected_turnover_yi": _tn_to_yi(t_tech_prof["projected_turnover_tn"]),
        "effective_turnover_yi": _tn_to_yi(t_tech_prof["effective_turnover_tn"]),
        "is_intraday_projected": bool(t_tech_prof["is_intraday_projected"]),
        "prev_turnover_yi": _tn_to_yi(t_tech_prof["prev_turnover_tn"]),
        "delta_prev_yi": t_tech_prof["delta_prev_yi"],
        "delta_prev_pct": t_tech_prof["delta_prev_pct"],
        "ma5_turnover_yi": _tn_to_yi(t_tech_prof["ma5_turnover_tn"]),
        "ma20_turnover_yi": _tn_to_yi(t_tech_prof["ma20_turnover_tn"]),
        "vol_ratio_5d": t_tech_prof["vol_ratio_5d"],
        "vol_ratio_20d": t_tech_prof["vol_ratio_20d"],
        "share_of_all_a_pct": cur_sh,
        "share_delta_prev_pct": sh_delta_prev,
        "crowding_red_line_pct": float(th["tmt_crowding_red_pct"]),
        "sub_turnover_yi": sub_turnover_yi,
        "sub_sector_shares_pct": sub_shares,
        "star50_turnover_yi": _tn_to_yi(t_star_prof["effective_turnover_tn"]),
        "star50_actual_yi": _tn_to_yi(t_star_prof["actual_turnover_tn"]),
        "star50_delta_prev_pct": t_star_prof["delta_prev_pct"],
    }

    cur_tmt = float(tmt_share_s.dropna().iloc[-1]) if not tmt_share_s.dropna().empty else 25.0
    tmt_overcrowded = cur_tmt >= th["tmt_crowding_red_pct"]
    tmt_ice = cur_tmt <= th["tmt_crowding_ice_pct"]
    if tmt_overcrowded:
        c_sig = SignalState.BEARISH_EXIT
        c_txt = f"RED ALERT: TMT turnover share at {cur_tmt:.1f}% (>={th['tmt_crowding_red_pct']}% danger zone); take profit!"
    elif tmt_ice:
        c_sig = SignalState.BULLISH_ENTRY
        c_txt = f"GREEN LIGHT: TMT turnover washed out at {cur_tmt:.1f}% (<={th['tmt_crowding_ice_pct']}%); contrarian buy zone."
    else:
        c_sig = SignalState.NEUTRAL_HOLD
        c_txt = f"TMT turnover share healthy at {cur_tmt:.1f}% ({sub_shares})."
    cur_broad_sh = float(broad_tech_share_s.dropna().iloc[-1]) if not broad_tech_share_s.dropna().empty else cur_tmt
    r_crowd = build_indicator_reading(
        indicator_id="M3.17",
        name="TMT & Broad-Tech Turnover Share & Crowding",
        module="tech_offense",
        series=tmt_share_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=c_sig,
        interpretation=c_txt,
        extra={
            "sub_sector_shares_pct": sub_shares,
            "broad_tech_share_pct": round(cur_broad_sh, 2),
            "is_overcrowded": tmt_overcrowded,
        },
        sub_series=[
            {"key": "tmt_share", "label_zh": "TMT占比", "label_en": "TMT Share", "unit": "%", "color": "#38bdf8", "series": tmt_share_s},
            {"key": "broad_tech_share", "label_zh": "泛科技占比", "label_en": "Broad Tech %", "unit": "%", "color": "#a78bfa", "series": broad_tech_share_s},
            {"key": "tmt_ma20", "label_zh": "TMT 20D均值", "label_en": "TMT 20D Mean", "unit": "%", "color": "#f59e0b", "series": tmt_share_s.rolling(int(cfg.windows.get("ma_short", 20)), min_periods=5).mean() if not tmt_share_s.empty else pd.Series(dtype=float)},
        ],
        cfg=cfg,
    )

    # M3.18: TMT All-Market & 7-Track Internal MA20/MA60 Breadth & Narrow-Leadership Divergence
    if not sw_tbl.empty:
        tech_ma20_s = sw_tbl[sw_tbl["sector_name"].isin(tmt_names)].groupby("trade_date")["ma20_pct"].mean().sort_index()
        tech_ma60_s = (
            sw_tbl[sw_tbl["sector_name"].isin(tmt_names)].groupby("trade_date")["ma60_pct"].mean().sort_index()
            if "ma60_pct" in sw_tbl.columns
            else tech_ma20_s.rolling(3, min_periods=1).mean()
        )
    else:
        tech_ma20_s = pd.Series(dtype=float)
        tech_ma60_s = pd.Series(dtype=float)
    track_b20_list: list[pd.Series] = []
    for sp in offense_specs:
        sb = provider.get_asset_bars(sp.symbol)
        if not sb.empty and "ma20_breadth_pct" in sb.columns and sb["ma20_breadth_pct"].notna().any():
            track_b20_list.append(sb["ma20_breadth_pct"].astype(float))
    tracks_ma20_s = pd.concat(track_b20_list, axis=1).sort_index().mean(axis=1) if track_b20_list else tech_ma20_s
    div_sectors = [d["name"] for d in sub_diags if d.get("narrow_leadership_divergence")]
    cur_t_ma20 = float(tech_ma20_s.dropna().iloc[-1]) if not tech_ma20_s.dropna().empty else 50.0
    if div_sectors:
        br_sig = SignalState.WARNING
        br_txt = f"Narrow leadership divergence in {', '.join(div_sectors)}; laggards weakening."
    elif cur_t_ma20 <= 14.0:
        br_sig = SignalState.BULLISH_ENTRY
        br_txt = f"Tech internal MA20 breadth capitulated at {cur_t_ma20:.1f}%; high-odds oversold setup."
    else:
        br_sig = SignalState.NEUTRAL_HOLD
        br_txt = f"TMT MA20 breadth at {cur_t_ma20:.1f}% across 7 Tech rotation tracks."
    r_breadth = build_indicator_reading(
        indicator_id="M3.18",
        name="Tech Internal MA20/MA60 & 7-Track Breadth",
        module="tech_offense",
        series=tech_ma20_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=br_sig,
        interpretation=br_txt,
        extra={"divergent_sectors": div_sectors},
        sub_series=[
            {"key": "ma20", "label_zh": "TMT广谱MA20", "label_en": "TMT MA20", "unit": "%", "color": "#38bdf8", "series": tech_ma20_s},
            {"key": "ma60", "label_zh": "TMT广谱MA60", "label_en": "TMT MA60", "unit": "%", "color": "#f59e0b", "series": tech_ma60_s},
            {"key": "tracks_ma20", "label_zh": "7赛道龙头MA20", "label_en": "7-Track MA20", "unit": "%", "color": "#10b981", "series": tracks_ma20_s},
        ],
        cfg=cfg,
    )

    # M3.19: Excess Relative Strength (Broad Tech / A-Share Tech / HK Tech vs CSI 300) & 20D BIAS
    csi300 = provider.get_asset_bars("000300.SH", price_mode="adj_bwd")
    if not tech_close.empty and not csi300.empty:
        rs_s = compute_relative_strength(tech_close, csi300["close"].reindex(tech_close.index).ffill())
        rs_ashare_s = (
            compute_relative_strength(ashare_tech_close, csi300["close"].reindex(ashare_tech_close.index).ffill())
            if not ashare_tech_close.empty
            else rs_s
        )
        rs_hk_s = (
            compute_relative_strength(hk_tech_close, csi300["close"].reindex(hk_tech_close.index).ffill())
            if not hk_tech_close.empty
            else rs_s
        )
        bias_s = compute_bias_pct(tech_close, 20)
    else:
        rs_s = pd.Series(dtype=float)
        rs_ashare_s = pd.Series(dtype=float)
        rs_hk_s = pd.Series(dtype=float)
        bias_s = pd.Series(dtype=float)
    cur_bias = float(bias_s.dropna().iloc[-1]) if not bias_s.dropna().empty else 0.0
    rs_above_ma20 = len(rs_s.dropna()) >= 20 and float(rs_s.iloc[-1]) > float(rs_s.iloc[-20:].mean())
    if cur_bias >= th["bias_20d_overheat"]:
        rs_sig = SignalState.WARNING
        rs_txt = f"Broad Tech 20D BIAS stretched at {cur_bias:+.1f}%; avoid chasing short-term extension."
    elif rs_above_ma20:
        rs_sig = SignalState.BULLISH_ENTRY
        rs_txt = f"Broad Tech RS vs CSI 300 in confirmed uptrend (20D BIAS {cur_bias:+.1f}%); positive alpha active."
    else:
        rs_sig = SignalState.NEUTRAL_HOLD
        rs_txt = f"Broad Tech RS vs CSI 300 consolidating below 20D mean (BIAS {cur_bias:+.1f}%)."
    r_rs = build_indicator_reading(
        indicator_id="M3.19",
        name="Broad Tech / A-Share / HK Excess RS & 20D BIAS",
        module="tech_offense",
        series=rs_s,
        unit="idx",
        pct_window=win_pct,
        min_periods=min_p,
        signal=rs_sig,
        interpretation=rs_txt,
        extra={"bias_20d_pct": round(cur_bias, 2)},
        sub_series=[
            {"key": "rs", "label_zh": "泛科技超额RS", "label_en": "Broad Tech RS", "unit": "idx", "color": "#38bdf8", "series": rs_s},
            {"key": "rs_ashare", "label_zh": "A股科技RS", "label_en": "A-Share Tech RS", "unit": "idx", "color": "#10b981", "series": rs_ashare_s},
            {"key": "rs_hk", "label_zh": "港股恒科RS", "label_en": "HK Tech RS", "unit": "idx", "color": "#a78bfa", "series": rs_hk_s},
            {"key": "bias", "label_zh": "20日乖离率", "label_en": "20D BIAS", "unit": "%", "color": "#f59e0b", "series": bias_s, "axis_mode": "zero_centered", "min_span": 10.0},
        ],
        cfg=cfg,
    )

    # M3.20: Right-Skewed RSRS & LLT Low-Lag Trendline
    ols_w = int(cfg.windows.get("rsrs_ols_window", 18))
    z_w = int(cfg.windows.get("rsrs_zscore_window", 250))
    llt_w = int(cfg.windows.get("llt_period", 20))
    if not tech_close.empty:
        rsrs_df = compute_right_skewed_rsrs(tech_high, tech_low, ols_window=ols_w, zscore_window=min(z_w, max(60, len(tech_close) - 20)))
        rsrs_s = rsrs_df["right_skewed_rsrs"]
        llt_s = compute_llt(tech_close, llt_w)
        llt_slope_s = 100.0 * (llt_s / safe_denom(llt_s.shift(5)) - 1.0)
        llt_slope = float(llt_slope_s.iloc[-1]) if len(llt_s) >= 6 else 0.0
    else:
        rsrs_s = pd.Series(dtype=float)
        llt_slope_s = pd.Series(dtype=float)
        llt_slope = 0.0
    cur_rsrs = float(rsrs_s.dropna().iloc[-1]) if not rsrs_s.dropna().empty else 0.0
    t_sig = (
        SignalState.BULLISH_ENTRY
        if cur_rsrs >= th["rsrs_bullish_z"] and llt_slope > 0.0
        else SignalState.BEARISH_EXIT
        if cur_rsrs <= th["rsrs_bearish_z"] and llt_slope < 0.0
        else SignalState.NEUTRAL_HOLD
    )
    r_rsrs = build_indicator_reading(
        indicator_id="M3.20",
        name="Tech Right-Skewed RSRS & LLT Trend Slope",
        module="tech_offense",
        series=rsrs_s,
        unit="z",
        pct_window=win_pct,
        min_periods=min_p,
        signal=t_sig,
        interpretation=f"Right-skewed RSRS {cur_rsrs:+.2f}, 5D LLT trend slope {llt_slope:+.2f}%.",
        extra={"llt_slope_5d_pct": round(llt_slope, 2)},
        sub_series=[
            {"key": "rsrs", "label_zh": "右偏RSRS", "label_en": "RSRS (z)", "unit": "z", "color": "#38bdf8", "series": rsrs_s},
            {"key": "llt_slope", "label_zh": "LLT 5日斜率", "label_en": "LLT 5D %", "unit": "%", "color": "#10b981", "series": llt_slope_s, "axis_mode": "zero_centered", "min_span": 6.0},
        ],
        cfg=cfg,
    )

    # M3.21: 7-Track JdK RRG 4-Quadrant & 20D Sharpe Momentum Intra-Tech Ranking
    top_sec = sub_diags_sorted[0] if sub_diags_sorted else {}
    sharpe_series = tech_close.pct_change().rolling(20, min_periods=20).mean() / safe_denom(
        tech_close.pct_change().rolling(20, min_periods=20).std()
    ) * np.sqrt(252.0) if not tech_close.empty else pd.Series(dtype=float)
    leader_sharpe_s = sharpe_series
    if top_sec.get("symbol"):
        top_bars = provider.get_asset_bars(str(top_sec["symbol"]), price_mode="adj_bwd")
        if not top_bars.empty:
            top_ret = top_bars["close"].astype(float).pct_change()
            leader_sharpe_s = top_ret.rolling(20, min_periods=20).mean() / safe_denom(
                top_ret.rolling(20, min_periods=20).std()
            ) * np.sqrt(252.0)
    r_rrg = build_indicator_reading(
        indicator_id="M3.21",
        name="7-Track RRG Quadrant & 20D Sharpe Leader",
        module="tech_offense",
        series=sharpe_series,
        unit="sharpe",
        pct_window=win_pct,
        min_periods=min_p,
        signal=SignalState(top_sec.get("signal", SignalState.NEUTRAL_HOLD.value)),
        interpretation=(
            f"Top of {len(sub_diags_sorted)} tracks: {top_sec.get('name', 'N/A')} ({top_sec.get('rrg_quadrant', 'N/A')} quadrant, "
            f"score {top_sec.get('score', 0)}/100)."
        ),
        extra={
            "ranked_sub_sectors": [
                {
                    "symbol": d["symbol"],
                    "name": d["name"],
                    "quadrant": d["rrg_quadrant"],
                    "sharpe_20d": d.get("sharpe_20d"),
                    "score": d.get("score"),
                }
                for d in sub_diags_sorted
            ]
        },
        sub_series=[
            {"key": "broad_sharpe", "label_zh": "泛科技20D夏普", "label_en": "Broad Tech Sharpe", "unit": "sharpe", "color": "#38bdf8", "series": sharpe_series},
            {"key": "leader_sharpe", "label_zh": "领涨赛道夏普", "label_en": "Leader Sharpe", "unit": "sharpe", "color": "#10b981", "series": leader_sharpe_s},
        ],
        cfg=cfg,
    )

    # M3.22: STAR 50 ETF Front-Month Option (588000) ATM IV, PCR & Call Skew
    opt_star = provider.get_options("588000.SH")
    star_iv = opt_star["ivix"] if not opt_star.empty else pd.Series(dtype=float)
    star_pcr_s = opt_star["volume_pcr"] if not opt_star.empty and "volume_pcr" in opt_star.columns else pd.Series(dtype=float)
    star_skew_s = opt_star["skew_25d"] if not opt_star.empty and "skew_25d" in opt_star.columns else pd.Series(dtype=float)
    cur_s_iv = float(star_iv.dropna().iloc[-1]) if not star_iv.dropna().empty else 25.0
    cur_s_pcr = float(star_pcr_s.dropna().iloc[-1]) if not star_pcr_s.dropna().empty else 0.85
    cur_s_skew = float(star_skew_s.dropna().iloc[-1]) if not star_skew_s.dropna().empty else 1.0
    if cur_s_skew >= 8.5 and cur_s_iv >= 32.0:
        so_sig = SignalState.BEARISH_EXIT
        so_txt = f"STAR50 Option Call Skew extreme ({cur_s_skew:+.1f}, Front ATM IV {cur_s_iv:.1f}%): call crowding alert."
    elif cur_s_skew >= 6.5 and cur_s_iv >= 28.0:
        so_sig = SignalState.WARNING
        so_txt = f"STAR50 Option Call Skew heating ({cur_s_skew:+.1f}, Front ATM IV {cur_s_iv:.1f}%): upside leverage building."
    elif cur_s_pcr >= 1.25 and cur_s_iv >= 34.0 and cur_s_skew < -2.0:
        so_sig = SignalState.BULLISH_ENTRY
        so_txt = f"STAR50 Option put protection spike (Front ATM IV {cur_s_iv:.1f}%, PCR {cur_s_pcr:.2f}); contrarian fear floor."
    else:
        so_sig = SignalState.NEUTRAL_HOLD
        so_txt = f"STAR50 Front-Month ATM IV {cur_s_iv:.1f}%, PCR {cur_s_pcr:.2f}, 25D Call Skew {cur_s_skew:+.1f}."
    r_star_opt = build_indicator_reading(
        indicator_id="M3.22",
        name="STAR 50 Option (588000) Front ATM IV, PCR & Skew",
        module="tech_offense",
        series=star_iv,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=so_sig,
        interpretation=so_txt,
        extra={"volume_pcr": round(cur_s_pcr, 2), "skew_25d": round(cur_s_skew, 2)},
        allow_static_signal=True,
        sub_series=[
            {"key": "ivix", "label_zh": "科创隐波iVIX", "label_en": "STAR iVIX", "unit": "%", "color": "#38bdf8", "series": star_iv},
            {"key": "pcr", "label_zh": "成交PCR", "label_en": "Vol PCR", "unit": "x", "color": "#f59e0b", "series": star_pcr_s, "axis_mode": "pivot_anchored", "pivot": 1.0, "min_span": 0.4},
            {"key": "skew", "label_zh": "25D看涨偏度", "label_en": "25D Skew", "unit": "pp", "color": "#a78bfa", "series": star_skew_s, "axis_mode": "zero_centered", "min_span": 8.0},
        ],
        cfg=cfg,
    )

    # M3.23: Global Tech Supply-Chain Mapping (UTC-Causal US SOX, US NDX/QQQ & GFEX Silicon SI)
    sox_raw, sox_cal = provider.get_macro_raw("SOX")
    tgt_idx = tech_close.index if not tech_close.empty else None
    sox_aligned = provider.get_macro_aligned("SOX", tgt_idx)["value"]
    ndx_aligned = provider.get_macro_aligned("NDX", tgt_idx)["value"]
    si_df = provider.get_futures("SI")
    si_adj_s = compute_roll_adjusted_futures_close(si_df) if not si_df.empty else pd.Series(dtype=float)
    if not tech_close.empty and not sox_raw.empty:
        matched_rets = align_cross_market_returns(tech_close, sox_raw, other_calendar=sox_cal)
        sox_corr = float(matched_rets["cn_ret"].iloc[-40:].corr(matched_rets["other_ret"].iloc[-40:])) if len(matched_rets) >= 25 else 0.0
    else:
        sox_corr = 0.0
    sox_5d = 100.0 * (float(sox_aligned.dropna().iloc[-1]) / float(sox_aligned.dropna().iloc[-6]) - 1.0) if len(sox_aligned.dropna()) >= 6 else 0.0
    ndx_5d = 100.0 * (float(ndx_aligned.dropna().iloc[-1]) / float(ndx_aligned.dropna().iloc[-6]) - 1.0) if len(ndx_aligned.dropna()) >= 6 else 0.0
    si_20d = 100.0 * (float(si_adj_s.dropna().iloc[-1]) / float(si_adj_s.dropna().iloc[-21]) - 1.0) if len(si_adj_s.dropna()) >= 21 else 0.0
    sox_ret20_s = 100.0 * sox_aligned.pct_change(20) if not sox_aligned.empty else pd.Series(dtype=float)
    _, sox_ret20_pct, _ = compute_series_stats(sox_ret20_s.dropna(), pct_window=win_pct, min_periods=min(min_p, 30))
    gl_sig = SignalState.BULLISH_ENTRY if sox_5d > 3.5 else SignalState.WARNING if sox_5d < -4.5 else SignalState.NEUTRAL_HOLD
    r_glob = build_indicator_reading(
        indicator_id="M3.23",
        name="Global Tech Chain (US SOXX / QQQ & GFEX Silicon)",
        module="tech_offense",
        series=sox_aligned,
        unit="USD",
        pct_window=win_pct,
        min_periods=min_p,
        signal=gl_sig,
        interpretation=f"Causal US SOXX 5D {sox_5d:+.1f}% (QQQ 5D {ndx_5d:+.1f}%, 40D corr {sox_corr:+.2f}), GFEX Silicon 20D {si_20d:+.1f}%.",
        extra={"sox_corr_40d": round(sox_corr, 2), "ndx_5d_pct": round(ndx_5d, 2), "gfex_silicon_20d_pct": round(si_20d, 2)},
        sub_series=[
            {"key": "soxx", "label_zh": "美股SOXX", "label_en": "US SOXX", "unit": "USD", "color": "#38bdf8", "series": sox_aligned},
            {"key": "ndx", "label_zh": "纳指QQQ", "label_en": "US QQQ", "unit": "USD", "color": "#a78bfa", "series": ndx_aligned, "min_span": 15.0},
            {"key": "si", "label_zh": "工业硅SI", "label_en": "GFEX Silicon", "unit": "RMB/t", "color": "#f59e0b", "series": si_adj_s, "min_span": 600.0},
        ],
        cfg=cfg,
    )

    # M3.24: Broad Tech 20D Volume-Price Correlation (VPC) & 7-Track Return Dispersion
    if not tech_close.empty and not official_tech_amt_s.empty and float(official_tech_amt_s.dropna().sum()) > 0.0:
        matched_tech_amt = official_tech_amt_s.reindex(tech_close.index).ffill()
        vpc_s = compute_volume_price_corr(tech_close, matched_tech_amt, window=20)
    elif not tech_close.empty and not sw_tbl.empty:
        tmt_amt_s = (
            sw_tbl[sw_tbl["sector_name"].isin(tmt_names)]
            .groupby("trade_date")["amount"]
            .sum()
            .reindex(tech_close.index)
            .ffill()
        )
        vpc_s = compute_volume_price_corr(tech_close, tmt_amt_s, window=20)
    else:
        vpc_s = pd.Series(dtype=float)
    cur_vpc = float(vpc_s.dropna().iloc[-1]) if not vpc_s.dropna().empty else 0.0
    track_ret20_cols: list[pd.Series] = []
    for sp in offense_specs:
        tb = provider.get_asset_bars(sp.symbol, price_mode="adj_bwd")
        if not tb.empty and "close" in tb.columns and len(tb) >= 21:
            track_ret20_cols.append(100.0 * tb["close"].astype(float).pct_change(20))
    if len(track_ret20_cols) >= 2:
        ret_mat = pd.concat(track_ret20_cols, axis=1).sort_index()
        disp_20d_s = ret_mat.std(axis=1, ddof=0).where(ret_mat.notna().sum(axis=1) >= 2).dropna()
    else:
        disp_20d_s = pd.Series(dtype=float)
    sub_rets_20d = [0.0 if d.get("ret_20d_pct") is None else float(d["ret_20d_pct"]) for d in sub_diags]
    sub_disp_20d = (
        float(disp_20d_s.iloc[-1])
        if not disp_20d_s.empty
        else (float(np.std(sub_rets_20d)) if len(sub_rets_20d) >= 2 else 0.0)
    )
    tech_up_20d = len(tech_close) >= 21 and float(tech_close.iloc[-1]) > float(tech_close.iloc[-21])
    if cur_vpc > 0.85:
        vpc_sig = SignalState.WARNING
        vpc_txt = f"Parabolic volume-price climax (20D VPC {cur_vpc:+.2f} > 0.85); guard against exhaustion rollover."
    elif cur_vpc >= 0.35 and tech_up_20d:
        vpc_sig = SignalState.BULLISH_ENTRY
        vpc_txt = f"Healthy price-volume expansion (20D VPC {cur_vpc:+.2f}, sub-sector 20D dispersion {sub_disp_20d:.1f}%)."
    elif cur_vpc <= -0.25 and tech_up_20d:
        vpc_sig = SignalState.WARNING
        vpc_txt = f"Shrinking-volume rally divergence (20D VPC {cur_vpc:+.2f}); institutional buying conviction fading."
    else:
        vpc_sig = SignalState.NEUTRAL_HOLD
        vpc_txt = f"Tech 20D Volume-Price Corr {cur_vpc:+.2f}, sub-sector 20D dispersion {sub_disp_20d:.1f}%."
    r_vpc = build_indicator_reading(
        indicator_id="M3.24",
        name="Tech 20D Volume-Price Correlation (VPC) & Dispersion",
        module="tech_offense",
        series=vpc_s,
        unit="corr",
        pct_window=win_pct,
        min_periods=min_p,
        signal=vpc_sig,
        interpretation=vpc_txt,
        extra={"sub_sector_dispersion_20d_pct": round(sub_disp_20d, 2)},
        sub_series=[
            {"key": "vpc", "label_zh": "20日量价相关性", "label_en": "20D Vol-Price Corr", "unit": "corr", "color": "#38bdf8", "series": vpc_s},
            {"key": "dispersion", "label_zh": "7赛道20D离散度", "label_en": "7-Track Dispersion", "unit": "%", "color": "#f59e0b", "series": disp_20d_s, "min_span": 4.0, "hard_min": 0.0},
        ],
        cfg=cfg,
    )

    # M3.25: 60-Stock Tech Margin Crowding & "Price-Stall / Leverage-Surge" Divergence (T+1 Causal)
    all_tech_members: list[str] = []
    mrg_track_rets: list[pd.Series] = []
    sub_mrg_pct: dict[str, float | None] = {}
    sub_mrg_net5: dict[str, float | None] = {}
    for sp in offense_specs:
        if sp.members:
            sb = provider.get_asset_bars(sp.symbol, price_mode="adj_bwd")
            if not sb.empty:
                mrg_track_rets.append(sb["close"].astype(float).pct_change())
        for m in sp.members:
            if m not in all_tech_members:
                all_tech_members.append(m)
    for d in sub_diags_sorted:
        sub_mrg_pct[d["symbol"]] = d.get("margin_cap_ratio_pct")
        sub_mrg_net5[d["symbol"]] = d.get("margin_net_5d_yi")

    mrg_basket_close = (
        1000.0 * (1.0 + pd.concat(mrg_track_rets, axis=1).mean(axis=1).fillna(0.0)).cumprod()
        if mrg_track_rets
        else tech_close
    )
    tech_mrg_df = provider.get_basket_margin_causal(all_tech_members, tech_close.index if not tech_close.empty else None)
    tech_mrg_s = tech_mrg_df["rzyezb_pct"] if not tech_mrg_df.empty else pd.Series(dtype=float)
    _, tmrg_pct, _ = compute_series_stats(tech_mrg_s, pct_window=win_pct, min_periods=min_p)
    cur_tmrg = float(tech_mrg_s.dropna().iloc[-1]) if not tech_mrg_s.dropna().empty else None
    cur_tbal = float(tech_mrg_df["rzye_yi"].dropna().iloc[-1]) if not tech_mrg_df.empty and not tech_mrg_df["rzye_yi"].dropna().empty else None
    cur_tnet5 = float(tech_mrg_df["rzjme_5d_yi"].dropna().iloc[-1]) if not tech_mrg_df.empty and not tech_mrg_df["rzjme_5d_yi"].dropna().empty else None
    tmrg_obs = str(tech_mrg_df["obs_date"].dropna().iloc[-1]) if not tech_mrg_df.empty and not tech_mrg_df["obs_date"].dropna().empty else None
    tech_mrg_crowd_th = float(th.get("tech_margin_crowded_pct", 85.0))
    broad_below_ma20 = (
        len(tech_close) >= 20
        and float(tech_close.iloc[-1]) < float(tech_close.rolling(20, min_periods=10).mean().iloc[-1])
    )
    mrg_basket_below_ma20 = (
        len(mrg_basket_close) >= 20
        and float(mrg_basket_close.iloc[-1]) < float(mrg_basket_close.rolling(20, min_periods=10).mean().iloc[-1])
    )
    tech_below_ma20 = bool(broad_below_ma20 or mrg_basket_below_ma20)
    lev_divergence = bool(
        tmrg_pct is not None
        and tmrg_pct >= tech_mrg_crowd_th
        and tech_below_ma20
        and (cur_tnet5 is not None and cur_tnet5 > 0.0)
    )
    if cur_tmrg is None:
        tm_sig = SignalState.WARMUP
        tm_txt = "Hard Tech constituent margin crowding awaiting T+1 exchange disclosures."
    elif lev_divergence:
        tm_sig = SignalState.BEARISH_EXIT
        tm_txt = (
            f"Leverage-chasing divergence ('价滞杠杆增'): Tech Margin/Cap at {cur_tmrg:.2f}% ({tmrg_pct:.0f}th pct, "
            f"5D net +{cur_tnet5 or 0:.1f}x100M RMB) while composite price broke below MA20!"
        )
    elif tmrg_pct is not None and tmrg_pct >= tech_mrg_crowd_th:
        tm_sig = SignalState.WARNING
        tm_txt = (
            f"Hard Tech margin leverage crowded at {cur_tmrg:.2f}% ({tmrg_pct:.0f}th pct, "
            f"balance {cur_tbal or 0:.1f}x100M RMB, 5D net {cur_tnet5 or 0:+.1f}x100M, T-1 {tmrg_obs})."
        )
    elif tmrg_pct is not None and tmrg_pct <= 22.0 and (cur_tnet5 is None or cur_tnet5 <= 0.0):
        tm_sig = SignalState.BULLISH_ENTRY
        tm_txt = (
            f"Hard Tech margin leverage washed out at {cur_tmrg:.2f}% ({tmrg_pct:.0f}th pct, "
            f"5D net {cur_tnet5 or 0:+.1f}x100M RMB); leveraged overhang cleared."
        )
    else:
        tm_sig = SignalState.NEUTRAL_HOLD
        tm_txt = (
            f"Hard Tech Margin/Float-Cap {cur_tmrg:.2f}% (balance {cur_tbal or 0:.1f}x100M RMB, "
            f"5D net {cur_tnet5 or 0:+.1f}x100M, T-1 {tmrg_obs})."
        )
    r_tmrg = build_indicator_reading(
        indicator_id="M3.25",
        name="Hard Tech Basket Margin Crowding & Leverage Divergence",
        module="tech_offense",
        series=tech_mrg_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=tm_sig,
        interpretation=tm_txt,
        extra={
            "tech_margin_balance_yi": round(cur_tbal, 2) if cur_tbal is not None else None,
            "tech_margin_net_5d_yi": round(cur_tnet5, 2) if cur_tnet5 is not None else None,
            "leverage_divergence": lev_divergence,
            "margin_obs_date": tmrg_obs,
            "sub_sector_margin_pct": sub_mrg_pct,
            "sub_sector_margin_net_5d_yi": sub_mrg_net5,
        },
        allow_static_signal=True,
        sub_series=[
            {"key": "tech_mrg", "label_zh": "科技融资比", "label_en": "Tech Margin %", "unit": "%", "color": "#38bdf8", "series": tech_mrg_s},
            {"key": "tech_net5", "label_zh": "5日科技净买", "label_en": "5D Net Buy", "unit": "yi", "color": "#f59e0b", "series": tech_mrg_df["rzjme_5d_yi"] if not tech_mrg_df.empty else pd.Series(dtype=float), "axis_mode": "zero_centered", "min_span": 20.0},
        ],
        cfg=cfg,
    )

    readings = (r_crowd, r_breadth, r_rs, r_rsrs, r_rrg, r_star_opt, r_glob, r_vpc, r_tmrg)
    valid_sec_scores = [float(d["score"]) for d in sub_diags if d.get("score") is not None]
    mean_sec_score = float(np.mean(valid_sec_scores)) if valid_sec_scores else 50.0
    glob_pct_eff = sox_ret20_pct if sox_ret20_pct is not None else r_glob.percentile_3y
    score, state = aggregate_weighted_scores(
        [
            (score_crowding_regime_0_100(r_crowd.percentile_3y, trend_up=rs_above_ma20), 2.2),
            (mean_sec_score, 2.2),
            (to_polarity_score_0_100(r_rs.percentile_3y, higher_is_bullish=True), 1.4),
            (to_polarity_score_0_100(r_rsrs.percentile_3y, higher_is_bullish=True), 1.4),
            (to_polarity_score_0_100(glob_pct_eff, higher_is_bullish=True), 0.8),
            (score_crowding_regime_0_100(r_vpc.percentile_3y, trend_up=tech_up_20d), 0.9),
            (score_crowding_regime_0_100(r_tmrg.percentile_3y, trend_up=not tech_below_ma20), 1.1),
        ],
        warning_override=bool(div_sectors or lev_divergence),
        exit_override=(tmt_overcrowded or so_sig == SignalState.BEARISH_EXIT),
    )

    summary = (
        f"Hard Tech Offense Score {score:.1f}/100 ({state.value}): "
        f"TMT Share {cur_tmt:.1f}%, Leader={top_sec.get('name', 'N/A')} ({top_sec.get('rrg_quadrant', 'N/A')})."
        if score is not None
        else "Hard Tech indicators in warmup."
    )
    meta = {
        "tmt_share_pct": round(cur_tmt, 2),
        "tmt_share_series": tmt_share_s,
        "broad_tech_share_series": broad_tech_share_s,
        "tmt_overcrowded": tmt_overcrowded,
        "tmt_ice": tmt_ice,
        "tech_composite_close": tech_close,
        "ashare_tech_close": ashare_tech_close,
        "hk_tech_close": hk_tech_close,
        "sub_sector_diagnostics": sub_diags_sorted,
        "tech_turnover_profile": tech_turnover_profile,
    }
    return (
        ScoreCard(
            card_id="tech_offense",
            title="Module 3: Broad Tech & 7-Track Growth Offense Radar",
            score=score,
            state=state,
            summary=summary,
            readings=readings,
        ),
        meta,
    )
