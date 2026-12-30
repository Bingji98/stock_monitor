"""Standardized causal reading construction, multi-series alignment, and polarity-aware module score aggregation."""

from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np
import pandas as pd

from stock_monitor.domain.chart_spec import (
    PROMOTED_HERO_PANELS,
    get_indicator_axis_spec,
    make_trace_axis_spec,
)
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.indicator_meta import INDICATOR_META_BY_ID
from stock_monitor.domain.signal_labels import resolve_signal_label
from stock_monitor.domain.signals import IndicatorReading, ScoreCard
from stock_monitor.domain.trace_spec import evaluate_trace_signal, get_single_curve_labels
from stock_monitor.operators.normalization import (
    latest_percentile_causal,
    latest_zscore_causal,
    rolling_percentile_causal,
)


def _clean_float(val: Any) -> float | None:
    if val is None:
        return None
    f = float(val)
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, 4)


def _fill_causal_short_gaps(vals: list[float | None], max_gap: int = 2) -> list[float | None]:
    """Causally forward-fill up to `max_gap` missing sessions (e.g. T-1 margin or holiday offset)."""
    out: list[float | None] = []
    last_v: float | None = None
    gap = 0
    for v in vals:
        if v is not None:
            last_v = v
            gap = 0
            out.append(v)
        elif last_v is not None and gap < max_gap:
            gap += 1
            out.append(last_v)
        else:
            out.append(None)
    return out


def _compute_trace_telemetry(
    s: pd.Series,
    *,
    pct_window: int,
    min_periods: int,
) -> dict[str, float | None]:
    if s is None or s.empty:
        return {
            "raw_value": None,
            "percentile_3y": None,
            "delta_7d": None,
            "delta_30d": None,
            "delta_90d": None,
            "delta_180d": None,
            "delta_250d": None,
            "delta_750d": None,
            "delta_1250d": None,
        }
    clean = s.astype(float).dropna()
    if clean.empty:
        return {
            "raw_value": None,
            "percentile_3y": None,
            "delta_7d": None,
            "delta_30d": None,
            "delta_90d": None,
            "delta_180d": None,
            "delta_250d": None,
            "delta_750d": None,
            "delta_1250d": None,
        }
    eff_min = min(min_periods, max(20, len(clean) // 3)) if len(clean) >= 20 else min_periods
    pct_last = latest_percentile_causal(clean, window=pct_window, min_periods=eff_min)
    return {
        "raw_value": _clean_float(clean.iloc[-1]),
        "percentile_3y": _clean_float(pct_last),
        "delta_7d": _clean_float(clean.iloc[-1] - clean.iloc[-8]) if len(clean) >= 8 else None,
        "delta_30d": _clean_float(clean.iloc[-1] - clean.iloc[-31]) if len(clean) >= 31 else None,
        "delta_90d": _clean_float(clean.iloc[-1] - clean.iloc[-91]) if len(clean) >= 91 else None,
        "delta_180d": _clean_float(clean.iloc[-1] - clean.iloc[-181]) if len(clean) >= 181 else None,
        "delta_250d": _clean_float(clean.iloc[-1] - clean.iloc[-251]) if len(clean) >= 251 else None,
        "delta_750d": _clean_float(clean.iloc[-1] - clean.iloc[-751]) if len(clean) >= 751 else None,
        "delta_1250d": _clean_float(clean.iloc[-1] - clean.iloc[-1251]) if len(clean) >= 1251 else None,
    }


def _series_to_date_map(s: pd.Series) -> dict[str, float | None]:
    if s is None or s.empty:
        return {}
    dt_idx = s.index if isinstance(s.index, pd.DatetimeIndex) else pd.to_datetime(s.index)
    idx_strs = dt_idx.strftime("%Y-%m-%d").tolist()
    arr = s.astype(float).to_numpy(copy=False)
    finite = np.isfinite(arr)
    rounded = np.where(finite, np.round(arr, 4), 0.0).tolist()
    return {
        dt_s: (val if is_ok else None)
        for dt_s, val, is_ok in zip(idx_strs, rounded, finite.tolist())
    }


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
    allow_static_signal: bool = False,
    sub_series: Sequence[dict[str, Any]] | None = None,
    cfg: Any = None,
) -> IndicatorReading:
    """Build a standardized IndicatorReading with physical AxisSpec & optional multi-series traces."""
    primary_axis_dict = get_indicator_axis_spec(indicator_id, cfg if cfg is not None else unit).to_dict(lang="en")
    if series.empty:
        lbl_zh_0, lbl_en_0 = get_single_curve_labels(indicator_id, name)
        ex_empty = dict(extra or {})
        if indicator_id in PROMOTED_HERO_PANELS:
            ex_empty["promoted_to_panel"] = PROMOTED_HERO_PANELS[indicator_id]
        ex_empty["axis_spec"] = primary_axis_dict
        w_short_en, w_text_en = resolve_signal_label(indicator_id, SignalState.WARMUP.value, lang="en")
        ex_empty["curve_summaries"] = [
            {
                "key": "primary",
                "label": lbl_en_0,
                "label_zh": lbl_zh_0,
                "label_en": lbl_en_0,
                "unit": unit,
                "color": "#64748b",
                "is_primary": True,
                "raw_value": None,
                "percentile_3y": None,
                "delta_7d": None,
                "delta_30d": None,
                "delta_90d": None,
                "delta_180d": None,
                "delta_250d": None,
                "delta_750d": None,
                "delta_1250d": None,
                "signal": SignalState.WARMUP.value,
                "signal_text": w_text_en,
                "signal_short": w_short_en,
            }
        ]
        ex_empty["signal_short"], ex_empty["signal_text"] = w_short_en, w_text_en
        return IndicatorReading(
            indicator_id=indicator_id,
            name=name,
            module=module,
            raw_value=None,
            unit=unit,
            signal=SignalState.WARMUP,
            interpretation="No data available (warmup)",
            extra=ex_empty,
        )

    s = series.astype(float)
    raw = _clean_float(s.iloc[-1])
    pct_val = _clean_float(latest_percentile_causal(s, window=pct_window, min_periods=min_periods))
    z_val = _clean_float(latest_zscore_causal(s, window=pct_window, min_periods=min_periods))
    d5 = _clean_float(s.iloc[-1] - s.iloc[-6]) if len(s) >= 6 else None
    d7 = _clean_float(s.iloc[-1] - s.iloc[-8]) if len(s) >= 8 else None
    d20 = _clean_float(s.iloc[-1] - s.iloc[-21]) if len(s) >= 21 else None
    d30 = _clean_float(s.iloc[-1] - s.iloc[-31]) if len(s) >= 31 else None
    d60 = _clean_float(s.iloc[-1] - s.iloc[-61]) if len(s) >= 61 else None
    d90 = _clean_float(s.iloc[-1] - s.iloc[-91]) if len(s) >= 91 else None
    d180 = _clean_float(s.iloc[-1] - s.iloc[-181]) if len(s) >= 181 else None
    d250 = _clean_float(s.iloc[-1] - s.iloc[-251]) if len(s) >= 251 else None
    d750 = _clean_float(s.iloc[-1] - s.iloc[-751]) if len(s) >= 751 else None
    d1250 = _clean_float(s.iloc[-1] - s.iloc[-1251]) if len(s) >= 1251 else None

    if raw is None or (pct_val is None and not allow_static_signal):
        effective_signal = SignalState.WARMUP
        effective_interp = "Insufficient historical lookback window (warmup)"
    else:
        effective_signal = signal
        effective_interp = interpretation

    # Embed 1:1 paired dates and values up to chart_history_days (default 1250 sessions ~= 5 trading years)
    chart_days = (
        int(cfg.windows.get("chart_history_days", 1250))
        if cfg is not None and hasattr(cfg, "windows")
        else 1250
    )
    clean_s = s.dropna()
    tail_s = clean_s.iloc[-chart_days:]
    tail_dt_idx = tail_s.index if isinstance(tail_s.index, pd.DatetimeIndex) else pd.to_datetime(tail_s.index)
    hist_dates = tail_dt_idx.strftime("%Y-%m-%d").tolist()
    hist_vals = [round(v, 4) for v in tail_s.to_numpy(dtype=float, copy=False).tolist()]

    extra_payload = dict(extra or {})
    if indicator_id in PROMOTED_HERO_PANELS:
        extra_payload["promoted_to_panel"] = PROMOTED_HERO_PANELS[indicator_id]
    extra_payload["obs_count"] = int(len(clean_s))
    extra_payload["delta_7d"] = d7
    extra_payload["delta_30d"] = d30
    extra_payload["delta_60d"] = d60
    extra_payload["delta_90d"] = d90
    extra_payload["delta_180d"] = d180
    extra_payload["delta_250d"] = d250
    extra_payload["delta_750d"] = d750
    extra_payload["delta_1250d"] = d1250
    extra_payload["history_dates"] = hist_dates
    extra_payload["history_values"] = hist_vals
    extra_payload["axis_spec"] = primary_axis_dict

    curve_summaries: list[dict[str, Any]] = []
    if sub_series and hist_dates:
        built_traces: list[dict[str, Any]] = []
        for idx_tr, tr in enumerate(sub_series):
            tr_s = tr.get("series")
            dmap = _series_to_date_map(tr_s) if isinstance(tr_s, pd.Series) else {}
            raw_aligned = [dmap.get(dt_s) for dt_s in hist_dates]
            aligned_vals = _fill_causal_short_gaps(raw_aligned, max_gap=2)
            if not any(v is not None for v in aligned_vals):
                continue
            tr_unit = str(tr.get("unit", unit))
            has_custom_axis = any(k in tr for k in ("axis_mode", "min_span", "pivot", "hard_min", "hard_max"))
            if "axis_spec" in tr and isinstance(tr["axis_spec"], dict):
                tr_axis = tr["axis_spec"]
            elif idx_tr == 0 or (tr_unit == unit and not has_custom_axis):
                tr_axis = primary_axis_dict
            else:
                non_null = [float(v) for v in aligned_vals if v is not None]
                obs_span = (max(non_null) - min(non_null)) if len(non_null) >= 2 else 1.0
                tr_axis = make_trace_axis_spec(
                    mode=tr.get("axis_mode", "level_band"),
                    unit=tr_unit,
                    min_span=float(tr.get("min_span", max(0.2, round(obs_span * 0.25, 3)))),
                    pivot=tr.get("pivot"),
                    hard_min=tr.get("hard_min"),
                    hard_max=tr.get("hard_max"),
                )
            lbl_en = str(tr.get("label_en") or tr.get("label") or tr.get("key", f"S{idx_tr+1}"))
            lbl_zh = str(tr.get("label_zh") or lbl_en)
            tr_key = str(tr.get("key", f"s{idx_tr+1}"))
            tr_color = str(tr.get("color", "#38bdf8"))
            is_prim = idx_tr == 0

            if is_prim:
                telem = {
                    "raw_value": raw,
                    "percentile_3y": pct_val,
                    "delta_7d": d7,
                    "delta_30d": d30,
                    "delta_90d": d90,
                    "delta_180d": d180,
                    "delta_250d": d250,
                    "delta_750d": d750,
                    "delta_1250d": d1250,
                }
            else:
                telem = _compute_trace_telemetry(
                    tr_s if isinstance(tr_s, pd.Series) else pd.Series(dtype=float),
                    pct_window=pct_window,
                    min_periods=min_periods,
                )

            explicit_sig = tr.get("signal")
            tr_len = int(tr_s.dropna().shape[0]) if isinstance(tr_s, pd.Series) else 0
            if telem["raw_value"] is None or (is_prim and effective_signal == SignalState.WARMUP):
                tr_sig = SignalState.WARMUP
            elif isinstance(explicit_sig, SignalState):
                if effective_signal == SignalState.WARMUP and not allow_static_signal and tr_len < min_periods:
                    tr_sig = SignalState.WARMUP
                else:
                    tr_sig = explicit_sig
            else:
                tr_sig = evaluate_trace_signal(
                    indicator_id=indicator_id,
                    trace_key=tr_key,
                    raw_val=telem["raw_value"],
                    pct_3y=telem["percentile_3y"],
                    primary_signal=effective_signal,
                    is_primary=is_prim,
                )

            sig_v = tr_sig.value
            tr_short_en, tr_text_en = resolve_signal_label(indicator_id, sig_v, trace_key=tr_key, lang="en")
            summary_entry = {
                "key": tr_key,
                "label": lbl_en,
                "label_zh": lbl_zh,
                "label_en": lbl_en,
                "unit": tr_unit,
                "color": tr_color,
                "is_primary": is_prim,
                **telem,
                "signal": sig_v,
                "signal_text": tr_text_en,
                "signal_short": tr_short_en,
            }
            curve_summaries.append(summary_entry)
            trace_item: dict[str, Any] = {
                **summary_entry,
                "values": aligned_vals,
                "axis_spec": tr_axis,
            }
            if tr.get("render_as"):
                trace_item["render_as"] = str(tr["render_as"])
            built_traces.append(trace_item)
        if len(built_traces) >= 2:
            extra_payload["series_list"] = built_traces

    if not curve_summaries:
        lbl_zh_0, lbl_en_0 = get_single_curve_labels(indicator_id, name)
        sig_v0 = effective_signal.value
        c_short_en, c_text_en = resolve_signal_label(indicator_id, sig_v0, lang="en")
        curve_summaries = [
            {
                "key": "primary",
                "label": lbl_en_0,
                "label_zh": lbl_zh_0,
                "label_en": lbl_en_0,
                "unit": unit,
                "color": "#38bdf8",
                "is_primary": True,
                "raw_value": raw,
                "percentile_3y": pct_val,
                "delta_7d": d7,
                "delta_30d": d30,
                "delta_90d": d90,
                "delta_180d": d180,
                "delta_250d": d250,
                "delta_750d": d750,
                "delta_1250d": d1250,
                "signal": sig_v0,
                "signal_text": c_text_en,
                "signal_short": c_short_en,
            }
        ]
    extra_payload["curve_summaries"] = curve_summaries
    extra_payload["signal_short"], extra_payload["signal_text"] = resolve_signal_label(
        indicator_id, effective_signal.value, lang="en"
    )

    meta_entry = INDICATOR_META_BY_ID.get(indicator_id)
    tier = meta_entry.learning_tier if meta_entry is not None else "L2"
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
        learning_tier=tier,
    )


def compute_series_stats(
    series: pd.Series,
    *,
    pct_window: int = 750,
    min_periods: int = 30,
) -> tuple[float | None, float | None, float | None]:
    """Compute (raw_last, causal_3y_percentile, delta_5d) in a single pass without building a throwaway reading."""
    if series is None or series.empty:
        return None, None, None
    s = series.astype(float)
    raw = _clean_float(s.iloc[-1])
    pct_val = _clean_float(latest_percentile_causal(s, window=pct_window, min_periods=min_periods))
    d5 = _clean_float(s.iloc[-1] - s.iloc[-6]) if len(s) >= 6 else None
    return raw, pct_val, d5


def _vectorized_crowding_score(pct_s: pd.Series, raw_s: pd.Series | None = None) -> pd.Series:
    """Vectorized mirror of `score_crowding_regime_0_100` across a full percentile series."""
    arr = pct_s.to_numpy(dtype=float)
    out = np.full_like(arr, np.nan, dtype=float)
    valid = np.isfinite(arr)
    if not valid.any():
        return pd.Series(out, index=pct_s.index, dtype=float)
    v = np.clip(arr[valid], 0.0, 100.0)
    if raw_s is not None and len(raw_s) == len(pct_s):
        ma20 = raw_s.astype(float).rolling(20, min_periods=2).mean()
        trend_arr = (raw_s.astype(float) >= ma20).fillna(True).to_numpy(dtype=bool)[valid]
    else:
        trend_arr = np.ones(len(v), dtype=bool)
    res = np.empty_like(v)
    m_low = v <= 15.0
    m_mid = (v > 15.0) & (v <= 78.0)
    m_tap = (v > 78.0) & (v <= 88.0)
    m_hi = v > 88.0
    res[m_low] = 85.0 - 0.5 * v[m_low]
    res[m_mid] = np.where(trend_arr[m_mid], 72.0, 52.0)
    res[m_tap] = 55.0 - 2.5 * (v[m_tap] - 78.0)
    res[m_hi] = np.maximum(6.0, 30.0 - 2.0 * (v[m_hi] - 88.0))
    out[valid] = np.round(np.clip(res, 0.0, 100.0), 2)
    return pd.Series(out, index=pct_s.index, dtype=float)


def reconstruct_module_score_series(
    card: ScoreCard,
    *,
    pct_window: int = 750,
    min_periods: int = 20,
) -> pd.Series:
    """Reconstruct causal 0-100 daily module score history using exact IndicatorMeta weights & score modes."""
    score_cols: dict[str, pd.Series] = {}
    weights: dict[str, float] = {}
    for r in card.readings:
        dts = r.extra.get("history_dates") or []
        vals = r.extra.get("history_values") or []
        if len(dts) < 5 or len(dts) != len(vals):
            continue
        meta = INDICATOR_META_BY_ID.get(r.indicator_id)
        w = meta.default_weight if meta is not None else 0.10
        s = pd.Series(vals, index=pd.to_datetime(dts), dtype=float)
        eff_min = min(min_periods, max(5, len(s) // 4))
        pct_s = rolling_percentile_causal(s, window=pct_window, min_periods=eff_min)
        mode = meta.score_mode if meta is not None else "linear_bull"
        if mode == "linear_bear":
            sc_s = 100.0 - pct_s
        elif mode == "crowding_sweet_spot":
            sc_s = _vectorized_crowding_score(pct_s, s)
        elif mode == "symmetric_sweet_spot":
            sc_s = (100.0 - 1.5 * (pct_s - 50.0).abs()).clip(10.0, 100.0)
        else:
            sc_s = pct_s
        score_cols[r.indicator_id] = sc_s
        weights[r.indicator_id] = w

    if not score_cols:
        return pd.Series(dtype=float)

    # Exclude 0-weight auxiliary cards when positive-weight cards are present
    pos_ids = [k for k, w in weights.items() if w > 0.0]
    use_ids = pos_ids if pos_ids else list(score_cols.keys())
    panel = pd.DataFrame({k: score_cols[k] for k in use_ids}).sort_index()
    w_vec = np.array([weights[k] if weights[k] > 0.0 else 1.0 for k in use_ids], dtype=float)
    valid_mask = panel.notna().to_numpy(dtype=float)
    denom = valid_mask @ w_vec
    numer = np.nan_to_num(panel.to_numpy(dtype=float), nan=0.0) @ w_vec
    raw_arr = np.where(denom > 1e-9, numer / np.where(denom > 1e-9, denom, 1.0), np.nan)
    raw_hist = pd.Series(raw_arr, index=panel.index, dtype=float).dropna()
    if raw_hist.empty:
        return pd.Series(dtype=float)
    return raw_hist.clip(0.0, 100.0).round(2)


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
