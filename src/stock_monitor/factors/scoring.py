"""Standardized causal reading construction and polarity-aware module score aggregation."""

from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np
import pandas as pd

from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.signals import IndicatorReading
from stock_monitor.operators.normalization import rolling_percentile_causal, rolling_zscore_causal


def _clean_float(val: Any) -> float | None:
    if val is None:
        return None
    f = float(val)
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, 4)


def build_indicator_reading(
    *,
    indicator_id: str,
    name: str,
    module: str,
    series: pd.Series,
    unit: str,
    pct_window: int = 750,
    min_periods: int = 30,
    signal: SignalState = SignalState.NEUTRAL_HOLD,
    interpretation: str = "",
    extra: dict[str, Any] | None = None,
) -> IndicatorReading:
    """Build a standardized IndicatorReading from a causal time series."""
    if series.empty:
        return IndicatorReading(
            indicator_id=indicator_id,
            name=name,
            module=module,
            raw_value=None,
            unit=unit,
            signal=SignalState.WARMUP,
            interpretation="No data available (warmup)",
            extra=extra or {},
        )

    s = series.astype(float)
    raw = _clean_float(s.iloc[-1])
    pct_s = rolling_percentile_causal(s, window=pct_window, min_periods=min_periods)
    z_s = rolling_zscore_causal(s, window=pct_window, min_periods=min_periods)

    pct_val = _clean_float(pct_s.iloc[-1]) if not pct_s.empty else None
    z_val = _clean_float(z_s.iloc[-1]) if not z_s.empty else None
    d5 = _clean_float(s.iloc[-1] - s.iloc[-6]) if len(s) >= 6 else None
    d7 = _clean_float(s.iloc[-1] - s.iloc[-8]) if len(s) >= 8 else None
    d20 = _clean_float(s.iloc[-1] - s.iloc[-21]) if len(s) >= 21 else None
    d30 = _clean_float(s.iloc[-1] - s.iloc[-31]) if len(s) >= 31 else None
    d60 = _clean_float(s.iloc[-1] - s.iloc[-61]) if len(s) >= 61 else None
    d90 = _clean_float(s.iloc[-1] - s.iloc[-91]) if len(s) >= 91 else None
    d180 = _clean_float(s.iloc[-1] - s.iloc[-181]) if len(s) >= 181 else None
    d250 = _clean_float(s.iloc[-1] - s.iloc[-251]) if len(s) >= 251 else None
    d750 = (
        _clean_float(s.iloc[-1] - s.iloc[-751])
        if len(s) >= 751
        else (_clean_float(s.iloc[-1] - s.iloc[0]) if len(s) >= 251 else None)
    )

    effective_signal = SignalState.WARMUP if (raw is None or pct_val is None) else signal
    effective_interp = (
        "Insufficient historical lookback window (warmup)"
        if effective_signal == SignalState.WARMUP
        else interpretation
    )

    # Embed up to 750 sessions (~3 trading years) for 7D/30D/90D/180D/1Y/3Y interactive charts
    clean_s = s.dropna()
    tail_vals_s = clean_s.iloc[-750:]
    tail_dates_s = clean_s.iloc[-90:]
    extra_payload = dict(extra or {})
    extra_payload["delta_7d"] = d7
    extra_payload["delta_30d"] = d30
    extra_payload["delta_60d"] = d60
    extra_payload["delta_90d"] = d90
    extra_payload["delta_180d"] = d180
    extra_payload["delta_250d"] = d250
    extra_payload["delta_750d"] = d750
    extra_payload["history_dates"] = [d.strftime("%Y-%m-%d") for d in pd.to_datetime(tail_dates_s.index)]
    extra_payload["history_values"] = [round(float(v), 4) for v in tail_vals_s.to_numpy()]

    return IndicatorReading(
        indicator_id=indicator_id,
        name=name,
        module=module,
        raw_value=raw,
        unit=unit,
        percentile_3y=pct_val,
        zscore_3y=z_val,
        delta_5d=d5,
        delta_20d=d20,
        signal=effective_signal,
        interpretation=effective_interp,
        extra=extra_payload,
    )


def aggregate_weighted_scores(
    items: Sequence[tuple[float | None, float]],
    *,
    bullish_threshold: float = 65.0,
    bearish_threshold: float = 35.0,
    warning_override: bool = False,
    exit_override: bool = False,
) -> tuple[float | None, SignalState]:
    """Aggregate (score_0_100, weight) pairs skipping None warmup entries."""
    valid = [(float(sc), float(w)) for sc, w in items if sc is not None and not math.isnan(sc) and w > 0.0]
    if not valid:
        return None, SignalState.WARMUP

    w_sum = sum(w for _, w in valid)
    composite = float(np.clip(sum(sc * w for sc, w in valid) / w_sum, 0.0, 100.0))

    if exit_override or composite <= bearish_threshold:
        state = SignalState.BEARISH_EXIT
    elif warning_override:
        state = SignalState.WARNING
    elif composite >= bullish_threshold:
        state = SignalState.BULLISH_ENTRY
    else:
        state = SignalState.NEUTRAL_HOLD

    return round(composite, 2), state
