"""Market-learning structural indicators: M1.13 Style Spectrum and M2.19 Macro Commodity Clock."""

from __future__ import annotations

from typing import Any

import pandas as pd

from stock_monitor.config import AppConfig
from stock_monitor.data.calendar import align_level_to_sse_causal
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.signals import IndicatorReading
from stock_monitor.factors.scoring import build_indicator_reading
from stock_monitor.operators.normalization import safe_denom


def _ret20_pct(bars: pd.DataFrame) -> pd.Series:
    if bars.empty or "close" not in bars.columns:
        return pd.Series(dtype=float)
    close = bars["close"].astype(float)
    return 100.0 * (close / safe_denom(close.shift(20)) - 1.0)


def build_m113_style_spectrum(
    provider: MarketDataProvider,
    cfg: AppConfig,
    *,
    win_pct: int,
    min_p: int,
) -> IndicatorReading:
    """M1.13: A-Share Market-Cap & Style Spectrum (SSE50 / CSI300 / CSI500 / ChiNext / CSI1000 20D Returns)."""
    specs: tuple[tuple[str, str, str, str, str], ...] = (
        ("000016.SH", "sse50", "上证50 20D%", "SSE 50 20D%", "#60a5fa"),
        ("000300.SH", "csi300", "沪深300 20D%", "CSI 300 20D%", "#94a3b8"),
        ("000905.SH", "csi500", "中证500 20D%", "CSI 500 20D%", "#34d399"),
        ("399006.SZ", "chinext", "创业板 20D%", "ChiNext 20D%", "#f59e0b"),
        ("000852.SH", "csi1000", "中证1000 20D%", "CSI 1000 20D%", "#c084fc"),
    )
    ret_map: dict[str, pd.Series] = {}
    for sym, key, _, _, _ in specs:
        ret_map[key] = _ret20_pct(provider.get_asset_bars(sym))

    large_s = ret_map["sse50"] if not ret_map["sse50"].dropna().empty else ret_map["csi300"]
    small_s = ret_map["csi1000"]
    if not small_s.dropna().empty and not large_s.dropna().empty:
        spread_s = (small_s - large_s.reindex(small_s.index).ffill()).dropna()
    else:
        spread_s = pd.Series(dtype=float)

    cur_sp = float(spread_s.iloc[-1]) if not spread_s.empty else 0.0
    if spread_s.empty:
        sig = SignalState.WARMUP
        txt = "A-Share style spectrum in warmup."
    elif cur_sp >= 4.0:
        sig = SignalState.BULLISH_ENTRY
        txt = f"Small-cap risk appetite leading: CSI1000 minus SSE50 20D spread {cur_sp:+.1f}%."
    elif cur_sp <= -4.0:
        sig = SignalState.WARNING
        txt = f"Mega-cap defensive rotation: CSI1000 minus SSE50 20D spread {cur_sp:+.1f}%."
    else:
        sig = SignalState.NEUTRAL_HOLD
        txt = f"Balanced cap style rotation: CSI1000 minus SSE50 20D spread {cur_sp:+.1f}%."

    sub_series: list[dict[str, Any]] = [
        {
            "key": "small_minus_large",
            "label_zh": "小盘-大盘剪刀差(1000-50)",
            "label_en": "Small-Large Spread (1000-50)",
            "unit": "%",
            "color": "#38bdf8",
            "series": spread_s,
        }
    ]
    latest_returns: dict[str, float] = {}
    for _, key, lzh, len_, col in specs:
        s = ret_map[key]
        if not s.dropna().empty:
            latest_returns[key] = round(float(s.dropna().iloc[-1]), 2)
            sub_series.append(
                {
                    "key": key,
                    "label_zh": lzh,
                    "label_en": len_,
                    "unit": "%",
                    "color": col,
                    "series": s,
                }
            )

    return build_indicator_reading(
        indicator_id="M1.13",
        name="A-Share Cap & Style Spectrum (SSE50 / CSI300 / CSI500 / ChiNext / CSI1000)",
        module="broad_market",
        series=spread_s,
        unit="%",
        pct_window=win_pct,
        min_periods=min_p,
        signal=sig,
        interpretation=txt,
        extra={"style_20d_returns_pct": latest_returns},
        sub_series=sub_series,
        cfg=cfg,
    )


def build_m219_macro_commodity_clock(
    provider: MarketDataProvider,
    cfg: AppConfig,
    *,
    win_pct: int,
    min_p: int,
) -> IndicatorReading:
    """M2.19: Macro Growth & Reflation Clock (Copper/Gold Ratio CU/AU & NHCI 20D Trend)."""
    cu_df = provider.get_futures("CU")
    au_df = provider.get_futures("AU")
    nhci_df = provider.get_futures("NHCI")

    cu_s = cu_df["front_price"].astype(float) if (not cu_df.empty and "front_price" in cu_df.columns) else pd.Series(dtype=float)
    au_s = au_df["front_price"].astype(float) if (not au_df.empty and "front_price" in au_df.columns) else pd.Series(dtype=float)
    nhci_s = nhci_df["front_price"].astype(float) if (not nhci_df.empty and "front_price" in nhci_df.columns) else pd.Series(dtype=float)

    if not cu_s.dropna().empty and not au_s.dropna().empty:
        cu_au_s = (cu_s / safe_denom(au_s.reindex(cu_s.index).ffill())).dropna()
    else:
        cu_au_s = pd.Series(dtype=float)

    nhci_ret20 = (100.0 * (nhci_s / safe_denom(nhci_s.shift(20)) - 1.0)).dropna() if not nhci_s.empty else pd.Series(dtype=float)
    cu_au_ma20_s = cu_au_s.rolling(20, min_periods=10).mean() if not cu_au_s.empty else pd.Series(dtype=float)
    cur_ratio = float(cu_au_s.iloc[-1]) if not cu_au_s.empty else 0.0
    cur_nhci20 = float(nhci_ret20.iloc[-1]) if not nhci_ret20.empty else 0.0
    ma20_clean = cu_au_ma20_s.dropna()
    ratio_ma20 = float(ma20_clean.iloc[-1]) if not ma20_clean.empty else None

    if cu_au_s.empty or ratio_ma20 is None:
        sig = SignalState.WARMUP
        txt = "Macro Copper/Gold & NHCI clock in warmup."
    elif cur_ratio > ratio_ma20 and cur_nhci20 > 0.0:
        sig = SignalState.BULLISH_ENTRY
        txt = f"Reflation/growth impulse active: Copper/Gold {cur_ratio:.2f}x (>MA20 {ratio_ma20:.2f}x), NHCI 20D {cur_nhci20:+.1f}%."
    elif cur_ratio < ratio_ma20 and cur_nhci20 < -2.0:
        sig = SignalState.WARNING
        txt = f"Deflationary/risk-off tilt: Copper/Gold {cur_ratio:.2f}x (<MA20 {ratio_ma20:.2f}x), NHCI 20D {cur_nhci20:+.1f}%."
    else:
        sig = SignalState.NEUTRAL_HOLD
        txt = f"Mixed macro cycle: Copper/Gold {cur_ratio:.2f}x (vs MA20 {ratio_ma20:.2f}x), NHCI 20D {cur_nhci20:+.1f}%."

    m1m2_raw, _ = provider.get_macro_raw("CN_M1_M2_SPREAD")
    m1m2_s = align_level_to_sse_causal(m1m2_raw, cu_au_s.index) if (not m1m2_raw.empty and not cu_au_s.empty) else pd.Series(dtype=float)
    cur_m1m2 = round(float(m1m2_s.dropna().iloc[-1]), 2) if not m1m2_s.dropna().empty else None

    cu_au_tr_sig = (
        SignalState.WARMUP
        if cu_au_s.empty or ratio_ma20 is None
        else (
            SignalState.BULLISH_ENTRY
            if cur_ratio > ratio_ma20
            else SignalState.WARNING
            if cur_ratio < ratio_ma20
            else SignalState.NEUTRAL_HOLD
        )
    )
    ma20_tr_sig = SignalState.WARMUP if ratio_ma20 is None else SignalState.NEUTRAL_HOLD
    nhci_tr_sig = (
        SignalState.WARMUP
        if nhci_ret20.empty
        else (
            SignalState.BULLISH_ENTRY
            if cur_nhci20 > 0.0
            else SignalState.WARNING
            if cur_nhci20 < -2.0
            else SignalState.NEUTRAL_HOLD
        )
    )
    sub_series: list[dict[str, Any]] = [
        {
            "key": "cu_au",
            "label_zh": "铜金比 (CU/AU)",
            "label_en": "Copper/Gold (CU/AU)",
            "unit": "x",
            "color": "#f59e0b",
            "series": cu_au_s,
            "signal": cu_au_tr_sig,
        },
        {
            "key": "cu_au_ma20",
            "label_zh": "铜金比 20D均线",
            "label_en": "CU/AU 20D MA",
            "unit": "x",
            "color": "#fb7185",
            "series": cu_au_ma20_s,
            "signal": ma20_tr_sig,
        },
        {
            "key": "nhci_ret20",
            "label_zh": "南华工业品 20D%",
            "label_en": "NHCI 20D%",
            "unit": "%",
            "color": "#38bdf8",
            "series": nhci_ret20,
            "axis_mode": "zero_centered",
            "min_span": 8.0,
            "signal": nhci_tr_sig,
        },
    ]
    if not m1m2_s.dropna().empty:
        sub_series.append(
            {
                "key": "m1_m2_spread",
                "label_zh": "M1-M2 剪刀差(%)",
                "label_en": "CN M1-M2 Spread (%)",
                "unit": "%",
                "color": "#34d399",
                "series": m1m2_s,
                "axis_mode": "zero_centered",
                "min_span": 6.0,
            }
        )

    return build_indicator_reading(
        indicator_id="M2.19",
        name="Macro Growth & Reflation Clock (Copper/Gold CU/AU & NHCI)",
        module="smart_money",
        series=cu_au_s,
        unit="x",
        pct_window=win_pct,
        min_periods=min_p,
        signal=sig,
        interpretation=txt,
        extra={
            "cu_au_ratio": round(cur_ratio, 2),
            "cu_au_ma20": round(ratio_ma20, 2) if ratio_ma20 is not None else None,
            "nhci_ret20_pct": round(cur_nhci20, 2),
            "m1_m2_spread_pp": cur_m1m2,
        },
        sub_series=sub_series,
        cfg=cfg,
    )
