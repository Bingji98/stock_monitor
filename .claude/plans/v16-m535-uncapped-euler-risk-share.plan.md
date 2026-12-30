# Plan — v16: Uncap M5.35 Euler Variance Share Above 100% & Expose Dividend Hedge Offset

- **Date**: 2026-12-30
- **Base Commit**: `7515b06`
- **Loop**: `ecc:plan` → `ecc:tdd-workflow` (RED → GREEN → Refactor) → `ecc:code-review` → push `origin/main` → recompute live snapshot & restart `http://127.0.0.1:8050/`

## 1. Problem
Under strong negative correlation ($\rho < -\sigma_D / \sigma_T$), exact Euler variance decomposition yields $RC_T > 100\%$ and $RC_D = 100\% - RC_T < 0\%$ (meaning Dividend actively hedges Tech risk). Previously, `barbell.py` clipped `tech_var_share_s` and `tech_risk_contrib` to `[0.0, 100.0]` and `chart_spec.py` capped `M5.35` with `bounded_pct (hard_min=0.0, hard_max=100.0)`, flatlining the chart roof at `100%` and masking the hedging offset.

## 2. Minimal 4-File Implementation + Tests
1. **`src/stock_monitor/modules/barbell.py`**:
   - Replace `[0.0, 100.0]` hard clip on `tech_var_share_s` and `tech_risk_contrib` with wide numerical divergence guards `[-50.0, 150.0]`.
   - Export `active_dividend_risk_contrib_pct = round(100.0 - tech_risk_contrib, 2)` in `M5.35` `extra` (exact Euler sum conservation `tech + dividend == 100.0`).
   - Append negative dividend offset note to EN `interpretation` when `tech_risk_contrib > 100.0`.
2. **`src/stock_monitor/domain/chart_spec.py`**:
   - Switch `M5.35` from `bounded_pct` (`hard_min=0.0, hard_max=100.0`) to `pivot_anchored` (`pivot=75.0`, no `hard_min`/`hard_max`).
   - Add `RefLineSpec(100.0, "100%红利反向减震线", "100% Hedge Offset", "bull")` alongside `75%` and `82%`.
3. **`src/stock_monitor/catalog/entries_m5_m6.py` & `src/stock_monitor/i18n.py`**:
   - Document in `M5.35` `meaning`/`pitfall` (ZH/EN) that `>100%` indicates strong negative correlation ($\rho < -\sigma_D/\sigma_T$) where Dividend provides negative risk contribution (hedging offset), not zero Dividend volatility.
   - Append `· 红利反向减震 -X.X%` (ZH) / `· Dividend hedge offset -X.X%` (EN) in `i18n.py` (`_fmt_zh_reading`, `_fmt_zh_context_note`, `_fmt_en_context_note`) whenever `active_tech_risk_contrib_pct > 100.0`.
4. **`tests/unit/test_audit_fixes_and_new_indicators.py`**:
   - Replace `0.0 <= active_tech_risk_contrib_pct <= 100.0` with Euler conservation check (`tech + dividend == 100.0`, within `[-50, 150]`).
   - Add dedicated negative-correlation test ($\sigma_T \approx 40\%, \sigma_D \approx 10\%, \rho \approx -0.5$) asserting `M5.35` outputs `> 100%`, `active_dividend_risk_contrib_pct < 0`, updated `chart_spec`, `catalog`, and `i18n` hedge-offset annotations.
