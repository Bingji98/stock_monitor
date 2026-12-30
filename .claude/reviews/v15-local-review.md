# Code Review — v15 (`git diff b355ad7..63259c0`)

- **Reviewer**: Independent `code-reviewer` subagent (`74e8a075-d20a-4802-8e74-eac9d0deaa46`)
- **Verdict**: `APPROVE` (0 CRITICAL, 0 HIGH, 2 MEDIUM, 4 LOW)
- **Follow-Up Hardening**: All 2 MEDIUM and 4 LOW items resolved and regression-tested.

## Findings & Resolutions
1. **MEDIUM — `rel_20d_s` / `mkt_20d_s` `min_periods=5` caused false `SMA5 == SMA20` defense vote at `len=5`** (`src/stock_monitor/modules/barbell.py`):
   - Tightened both rolling windows to `min_periods=20` and gated `f2_valid = len(rel_far_s) >= 20 and cur_rel_5d is not None and cur_rel_20d is not None`.
2. **MEDIUM — `BULLISH_ENTRY` could fire before Layer 2 1Y stress gate warmed up (`< 60` rows)** (`src/stock_monitor/modules/barbell.py`):
   - Required `mkt_pct_1y is not None` to emit `Growth / Small-Cap Tech` (`BULLISH_ENTRY`), capping warmup at `Balanced` (`NEUTRAL_HOLD`), and guarded `f1_valid` inside the `hedge_stress_gate` branch.
3. **LOW — Removed dead/divergent 3Y-percentile `M5.33` far-basis branches** (`src/stock_monitor/domain/trace_spec.py`):
   - Documented that `barbell.py` provides authoritative explicit `SignalState` values for `im_ih_far_basis` and `mkt_far_basis`.
4. **LOW — Exposed `bond_proxy_symbol` (`"TL"` vs `"T"`)** (`src/stock_monitor/modules/barbell.py`):
   - Added `bond_proxy_symbol` to `extra` and `interpretation` when falling back to 10Y `T`.
5. **LOW — Row-wise `far_expected_div_pts.fillna(expected_div_pts)`** (`barbell.py`, `smart_money.py`):
   - Prevents partial-NaN rows from dropping valid sessions.
6. **LOW — Strict same-day `IM`/`IH` inner alignment + ZH warmup guard** (`barbell.py`, `smart_money.py`, `i18n.py`):
   - Removed `.ffill()` across same-calendar CFFEX `IM`/`IH` ratios/spreads and added `if sig == "warmup":` guard in `_fmt_zh_reading` for `M5.33`.
