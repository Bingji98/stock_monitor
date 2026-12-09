"""Domestic monetary corridor (M1.14), PBOC net liquidity operations (M1.15) & CNH HIBOR (M2.20)."""

from __future__ import annotations

from typing import Any

import pandas as pd

from stock_monitor.config import AppConfig
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.signals import IndicatorReading
from stock_monitor.factors.scoring import build_indicator_reading


def build_m114_monetary_corridor(
    provider: MarketDataProvider,
    cfg: AppConfig,
    *,
    target_dates: pd.DatetimeIndex | None,
    win_pct: int,
    min_p: int,
) -> IndicatorReading:
    """M1.14: DR007 vs PBOC Primary Policy Rate Anchor (O/N 1.25% post-2026-11-02) & 1Y AAA NCD."""
    dr007_raw, _ = provider.get_macro_raw("DR007")
    pol_raw, _ = provider.get_macro_raw("PBOC_POLICY_RATE")
    ncd_raw, _ = provider.get_macro_raw("NCD_1Y_AAA")

    base_idx = dr007_raw.index if not dr007_raw.empty else (target_dates if target_dates is not None else pd.DatetimeIndex([]))
    dr_s = dr007_raw.reindex(base_idx).ffill().dropna() if not dr007_raw.empty else pd.Series(dtype=float)
    pol_s = pol_raw.reindex(dr_s.index).ffill() if (not pol_raw.empty and not dr_s.empty) else pd.Series(dtype=float)
    ncd_s = ncd_raw.reindex(dr_s.index).ffill() if (not ncd_raw.empty and not dr_s.empty) else pd.Series(dtype=float)

    cur_dr = float(dr_s.iloc[-1]) if not dr_s.empty else None
    cur_pol = float(pol_s.dropna().iloc[-1]) if not pol_s.dropna().empty else None
    cur_ncd = float(ncd_s.dropna().iloc[-1]) if not ncd_s.dropna().empty else None
    spread_bp = round((cur_dr - cur_pol) * 100.0, 1) if (cur_dr is not None and cur_pol is not None) else None

    if cur_dr is None:
        sig = SignalState.WARMUP
        txt = "Domestic interbank DR007 / Policy Rate / 1Y AAA NCD in warmup."
    elif spread_bp is not None and spread_bp >= 25.0:
        sig = SignalState.WARNING
        txt = f"Interbank funding tight: DR007 {cur_dr:.2f}% sits +{spread_bp:.0f}bp above PBOC policy anchor ({cur_pol:.2f}%)."
    elif spread_bp is not None and spread_bp <= 5.0:
        sig = SignalState.BULLISH_ENTRY
        txt = f"Interbank liquidity ample: DR007 {cur_dr:.2f}% hugging PBOC policy anchor ({cur_pol:.2f}%, {spread_bp:+.0f}bp)."
    else:
        sig = SignalState.NEUTRAL_HOLD
        ncd_txt = f", 1Y AAA NCD {cur_ncd:.2f}%" if cur_ncd is not None else ""
        pol_txt = f" vs Policy {cur_pol:.2f}% ({spread_bp:+.0f}bp)" if (cur_pol is not None and spread_bp is not None) else ""
        txt = f"Balanced interbank corridor: DR007 {cur_dr:.2f}%{pol_txt}{ncd_txt}."

    sub_series: list[dict[str, Any]] = [
        {"key": "dr007", "label_zh": "DR007", "label_en": "DR007", "unit": "%", "color": "#38bdf8", "series": dr_s},
        {"key": "policy_rate", "label_zh": "央行政策利率", "label_en": "PBOC Policy Rate", "unit": "%", "color": "#f43f5e", "series": pol_s},
        {"key": "ncd_1y", "label_zh": "1Y AAA同业存单", "label_en": "1Y AAA NCD", "unit": "%", "color": "#f59e0b", "series": ncd_s},
    ]

    return build_indicator_reading(
        indicator_id="M1.14",
        name="DR007, PBOC Policy Rate Anchor & 1Y AAA NCD",
        module="broad_market",
        series=dr_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min(min_p, 20),
        signal=sig,
        interpretation=txt,
        extra={
            "dr007_pct": round(cur_dr, 3) if cur_dr is not None else None,
            "policy_rate_pct": round(cur_pol, 2) if cur_pol is not None else None,
            "ncd_1y_pct": round(cur_ncd, 3) if cur_ncd is not None else None,
            "dr007_minus_policy_bp": spread_bp,
        },
        sub_series=sub_series,
        cfg=cfg,
    )


def build_m115_pboc_net_liquidity(
    provider: MarketDataProvider,
    cfg: AppConfig,
    *,
    win_pct: int,
    min_p: int,
) -> IndicatorReading:
    """M1.15: PBOC Open Market Net Injection/Withdrawal (Pledged OMO + Outright Reverse Repo + MLF)."""
    tot_s, _ = provider.get_macro_raw("PBOC_TOTAL_NET_YI")
    omo_s, _ = provider.get_macro_raw("PBOC_OMO_NET_YI")
    out_s, _ = provider.get_macro_raw("PBOC_OUTRIGHT_NET_YI")
    mlf_s, _ = provider.get_macro_raw("PBOC_MLF_NET_YI")

    roll20_s = tot_s.rolling(20, min_periods=1).sum() if not tot_s.empty else pd.Series(dtype=float)
    cur_net = float(tot_s.iloc[-1]) if not tot_s.empty else None
    cur_20d = float(roll20_s.iloc[-1]) if not roll20_s.empty else None

    if cur_net is None:
        sig = SignalState.WARMUP
        txt = "PBOC open market net liquidity flows in warmup."
    elif cur_20d is not None and cur_20d >= 2000.0:
        sig = SignalState.BULLISH_ENTRY
        txt = f"PBOC net injecting liquidity: Daily {cur_net:+.0f} Yi, 20D Cumulative {cur_20d:+.0f} Yi."
    elif cur_20d is not None and cur_20d <= -2000.0:
        sig = SignalState.WARNING
        txt = f"PBOC net draining liquidity: Daily {cur_net:+.0f} Yi, 20D Cumulative {cur_20d:+.0f} Yi."
    else:
        sig = SignalState.NEUTRAL_HOLD
        txt = f"PBOC liquidity neutral: Daily {cur_net:+.0f} Yi, 20D Cumulative {cur_20d or 0.0:+.0f} Yi."

    sub_series: list[dict[str, Any]] = [
        {"key": "total_net", "label_zh": "当日总净投放(亿)", "label_en": "Total Net (100M)", "unit": "100M", "color": "#38bdf8", "series": tot_s},
        {"key": "roll20_net", "label_zh": "20日累计净投放(亿)", "label_en": "20D Cum Net (100M)", "unit": "100M", "color": "#f59e0b", "series": roll20_s},
        {"key": "omo_net", "label_zh": "质押式逆回购净额", "label_en": "Pledged OMO Net", "unit": "100M", "color": "#10b981", "series": omo_s},
        {"key": "outright_net", "label_zh": "买断式逆回购净额", "label_en": "Outright Repo Net", "unit": "100M", "color": "#a78bfa", "series": out_s},
        {"key": "mlf_net", "label_zh": "MLF 净投放", "label_en": "MLF Net", "unit": "100M", "color": "#fb7185", "series": mlf_s},
    ]

    return build_indicator_reading(
        indicator_id="M1.15",
        name="PBOC Open Market Net Liquidity (OMO / Outright Repo / MLF)",
        module="broad_market",
        series=tot_s,
        unit="100M",
        pct_window=win_pct,
        min_periods=min(min_p, 15),
        signal=sig,
        interpretation=txt,
        extra={
            "chart_style": "net_bar",
            "daily_net_yi": round(cur_net, 1) if cur_net is not None else None,
            "cum_20d_net_yi": round(cur_20d, 1) if cur_20d is not None else None,
        },
        sub_series=sub_series,
        cfg=cfg,
    )


def build_m220_cnh_hibor(
    provider: MarketDataProvider,
    cfg: AppConfig,
    *,
    win_pct: int,
    min_p: int,
) -> IndicatorReading:
    """M2.20: Offshore RMB Hong Kong Interbank Offered Rate (CNH HIBOR O/N, 1W, 3M)."""
    on_s, _ = provider.get_macro_raw("CNH_HIBOR_ON")
    w1_s, _ = provider.get_macro_raw("CNH_HIBOR_1W")
    m3_s, _ = provider.get_macro_raw("CNH_HIBOR_3M")

    primary = w1_s if not w1_s.empty else on_s
    cur_on = float(on_s.dropna().iloc[-1]) if not on_s.dropna().empty else None
    cur_1w = float(w1_s.dropna().iloc[-1]) if not w1_s.dropna().empty else None
    cur_3m = float(m3_s.dropna().iloc[-1]) if not m3_s.dropna().empty else None

    if primary.empty or cur_1w is None:
        sig = SignalState.WARMUP
        txt = "Offshore CNH HIBOR in warmup."
    elif cur_1w >= 4.5 or (cur_on is not None and cur_on >= 5.0):
        sig = SignalState.WARNING
        txt = f"Offshore RMB squeeze alert: CNH HIBOR 1W {cur_1w:.2f}% (O/N {cur_on or 0.0:.2f}%); high short-CNH funding cost."
    elif cur_1w <= 2.0:
        sig = SignalState.BULLISH_ENTRY
        txt = f"Offshore CNH liquidity benign: CNH HIBOR 1W {cur_1w:.2f}% (O/N {cur_on or 0.0:.2f}%, 3M {cur_3m or 0.0:.2f}%)."
    else:
        sig = SignalState.NEUTRAL_HOLD
        txt = f"CNH HIBOR normal: 1W {cur_1w:.2f}%, O/N {cur_on or 0.0:.2f}%, 3M {cur_3m or 0.0:.2f}%."

    sub_series: list[dict[str, Any]] = [
        {"key": "hibor_1w", "label_zh": "CNH HIBOR 1周", "label_en": "CNH HIBOR 1W", "unit": "%", "color": "#38bdf8", "series": w1_s},
        {"key": "hibor_on", "label_zh": "CNH HIBOR 隔夜", "label_en": "CNH HIBOR O/N", "unit": "%", "color": "#f43f5e", "series": on_s},
        {"key": "hibor_3m", "label_zh": "CNH HIBOR 3个月", "label_en": "CNH HIBOR 3M", "unit": "%", "color": "#f59e0b", "series": m3_s},
    ]

    return build_indicator_reading(
        indicator_id="M2.20",
        name="Offshore RMB Funding Cost (CNH HIBOR O/N, 1W, 3M)",
        module="smart_money",
        series=primary,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=sig,
        interpretation=txt,
        extra={
            "hibor_on_pct": round(cur_on, 3) if cur_on is not None else None,
            "hibor_1w_pct": round(cur_1w, 3) if cur_1w is not None else None,
            "hibor_3m_pct": round(cur_3m, 3) if cur_3m is not None else None,
        },
        sub_series=sub_series,
        cfg=cfg,
    )
