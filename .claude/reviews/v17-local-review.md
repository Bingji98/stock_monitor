# ECC Local Code Review — v17 (Per-Indicator Semantic Signal Labels & Multi-Curve Attribution)

- **Reviewed**: 2026-12-30
- **Reviewer**: Independent `code-reviewer` subagent (`804c5e81-70b1-42be-9987-55f2a1e9cc7a`)
- **Commit range reviewed**: `aa2cbed..6f09b6e`
- **Initial Decision**: `REQUEST CHANGES` (0 CRITICAL · 4 HIGH · 4 MEDIUM · 3 LOW)
- **Final Status**: **ALL 4 HIGH, ALL 4 MEDIUM, AND LOW-1/LOW-2 RESOLVED & RE-VERIFIED**

## Findings & Resolutions

### CRITICAL
None.

### HIGH
1. **Explicit trace `signal` bypassed `effective_signal == SignalState.WARMUP`** (`src/stock_monitor/factors/scoring.py:294`, `broad_market.py:369`)
   - **Resolution**: Gated trace signals in `scoring.py` so `telem["raw_value"] is None`, primary-trace `WARMUP`, or explicit sub-series lacking `percentile_3y` on a warming non-static card always resolve to `SignalState.WARMUP`; guarded `M1.08` `mrg_tr_sig` on `mrg_s.empty or pd.isna(mrg_s.iloc[-1])`.
2. **`M4.28` silently masked broken commodity as `STABLE` when `px_adj` contained `0.0`/`NaN` at `-21` or in `MA20`** (`src/stock_monitor/modules/dividend_defense.py:220-234`)
   - **Resolution**: Filtered `clean_px = px_adj.dropna()` with `min_comm_len = max(21, ma_short_w)` and explicit `np.isfinite(...) and prev20_px > 0.0` guard, returning `SignalState.WARMUP` rather than `NEUTRAL_HOLD` on insufficient/non-finite prices.
3. **Remaining wrong-curve blame bugs across `M2.20`, `M1.06`, `M1.07`, and `M4.26`** (`_monetary_indicators.py`, `broad_market.py`, `dividend_defense.py`)
   - **Resolution**: Added explicit per-trace `signal` evaluation for `hibor_1w`/`hibor_on` (`M2.20`), `turnover` (`M1.06`), `top5` (`M1.07`), and `rvol`/`rsi` (`M4.26`) so each curve reflects only its own threshold condition.
4. **Divergent sub-curves lacking `TRACE_SIGNAL_LABELS` overrides rendered mismatched card metric text** (`domain/signal_labels.py`, `domain/trace_spec.py`)
   - **Resolution**: Split `TRACE_SIGNAL_LABELS` into pure-domain `src/stock_monitor/domain/signal_label_traces.py` (572L), shrinking `domain/signal_labels.py` to 361L, and added bespoke overrides for all divergent sub-curves (`M4.30/realized_div_60d`, `M4.31/bond_beta`, `M2.15/skew_diff,oipcr_ratio`, `M2.10/front_basis,far_basis`, `M3.18/ma60`, `M1.08/margin_buy`, `M2.17/hstech5d,a50_5d`, `M3.21/leader_sharpe`, `M1.01/sse_pe`, `M1.06/turnover`, `M1.07/top5,top10`, `M1.12/ma5_tn,ma20_tn`, `M1.13/sse50..csi1000`, `M1.14/policy_rate,ncd_1y`, `M1.15/omo_net,outright_net,mlf_net`, `M2.09/ic,if,ih`, `M2.14/vrp_1000`, `M2.19/m1_m2_spread`, `M2.20/hibor_*`, `M3.17/tmt_ma20,tmt_ma60`, `M4.24/spread30`, `M4.26/rvol`, `M4.27/ma60`, `M5.31/scissors_60d,ashare_scissors_20d`, `M5.32/broad_tech_div`) plus `sse_pe` rule in `trace_spec.py`.

### MEDIUM
1. **`M5.33` `evaluate_futures_style_compass()` short-history warmup & 10Y `T` proxy label** (`modules/barbell.py`)
   - **Resolution**: Returned `SignalState.WARMUP` when `not f1_valid and not f2_valid`, exposed `f1_valid`/`f2_valid`/`bond_valid` for per-trace `WARMUP` gating, and dynamically switched the bond curve label to `"10Y国债T"` / `"10Y T"` when falling back to `T`.
2. **Neutral-only un-overridden sub-curves inheriting mismatched card text**
   - **Resolution**: Covered in `domain/signal_label_traces.py` above.
3. **Dead legacy label dicts & `M4.28` `i18n.py` warmup/severity gap** (`i18n.py`, `factors/scoring.py`)
   - **Resolution**: Removed unused `SIGNAL_SHORT_ZH` (`i18n.py`) and `SIGNAL_TEXT_EN`/`SIGNAL_SHORT_EN` (`scoring.py`); added `warmup` guard and distinct 1-commodity warning vs 2+ value-trap alert copy for `M4.28` in `i18n.py`.
4. **Missing targeted regression tests** (`tests/unit/test_v17_semantic_signal_labels_and_attribution.py`)
   - **Resolution**: Added `test_v17_review_hardening_warmup_nan_multi_trigger_and_trace_overrides` verifying all trace overrides, `M4.28` warmup & `0.0`/`NaN` breakdown guard, `M2.20`/`M1.06`/`M1.07`/`M1.08`/`M2.19` attribution.

### LOW
1. **Line headroom on `signal_labels.py`**: Split into `signal_labels.py` (361L) + `signal_label_traces.py` (572L); `OVER_710: []` across entire `src/stock_monitor/`.
2. **Badge length & fallback reading**: Shortened `M1.13/bearish_exit` `short_en` to `"SC STRESS"`, and populated `signal_short`/`signal_text` inside `_make_master_reading` (`barbell.py`).
