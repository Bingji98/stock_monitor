# ECC Local Code Review — v16 (`M5.35` Uncapped Euler Variance Share)

- **Reviewed**: 2026-12-30
- **Reviewer**: Independent `code-reviewer` subagent (`c272258c-6dac-4ec0-b283-899c25f82f2d`)
- **Commit range reviewed**: `7515b06..06c9867`
- **Decision**: **APPROVE WITH COMMENTS** (all actionable MEDIUM/LOW findings resolved in follow-up polish commit)

## Summary
Uncapping `M5.35` above `100%` exposes genuine negative-correlation Dividend hedging offset (`active_tech_risk_contrib_pct + active_dividend_risk_contrib_pct == 100.0`), switches the chart axis from `bounded_pct` (`hard_max=100.0`) to `pivot_anchored` (`pivot=75.0`, no hard bounds) with a `100%` hedge-offset reference line, and updates bilingual catalog and `i18n` explanations. Zero `CRITICAL` or `HIGH` issues found.

## Findings & Resolutions

### CRITICAL
None.

### HIGH
None.

### MEDIUM
1. **`i18n.py:_m535_hedge_note` accepted `bool`, `NaN`, and `Inf`** (`src/stock_monitor/i18n.py:287-294`)
   - **Resolution**: Added `_is_finite_number()` rejecting `bool`, `NaN`, and `Inf` for both `active_tech_risk_contrib_pct` and `active_dividend_risk_contrib_pct`, with unit test coverage.
2. **Signed `-0.0%` at `100.01%–100.04%` & mixed decimal precision** (`src/stock_monitor/modules/barbell.py:518`, `src/stock_monitor/i18n.py:294`)
   - **Resolution**: Switched hedge-offset formatting in both `barbell.py` and `i18n.py` from `+.1f%` to `+.2f%`, eliminating `-0.0%` and matching 2-decimal `active_tech_risk_contrib_pct` so displayed shares sum cleanly to `100.00%`.
3. **`[-50.0, 150.0]` clamp semantics** (`src/stock_monitor/modules/barbell.py:493, 515`)
   - **Resolution**: Preserved the user-specified `[-50.0, 150.0]` display winsorization guard (5Y live range is `[35.85%, 110.01%]`) and added an inline comment clarifying that `|rho| <= 0.99` already bounds the denominator away from zero.

### LOW
4. **ZH/EN `pitfall` wording clarity** (`src/stock_monitor/catalog/entries_m5_m6.py:301-304`)
   - **Resolution**: Separated compressed Dividend volatility (`<10%`, pushing share toward `100%` and lowering the negative-correlation threshold) from strong negative correlation (`ρ < -σ_D/σ_T`, driving `>100%` via reverse hedging offset) in both ZH and EN.
5. **Unit test gaps & `SNAPSHOT_SCHEMA_VERSION`** (`tests/unit/test_audit_fixes_and_new_indicators.py`, `src/stock_monitor/domain/signals.py:119`)
   - **Resolution**: Added assertions for `en_r35["interpretation"]` and 8 `_m535_hedge_note` edge cases (`100.01`, `100.0`, `NaN`, `Inf`, `bool`, missing/malformed `dc`), and bumped `SNAPSHOT_SCHEMA_VERSION` from `19` to `20` so stale cached snapshots auto-invalidate.
6. **`100%` ref line `tone="bull"`** (`src/stock_monitor/domain/chart_spec.py:167`)
   - **Resolution**: Kept verbatim per explicit user specification (`RefLineSpec(100.0, "100%红利反向减震线", "100% Hedge Offset", "bull")`).

## Compliance & Line Budget
- `src/stock_monitor/modules/barbell.py`: `<= 710L` (598L)
- `src/stock_monitor/domain/chart_spec.py`: `<= 710L` (218L)
- `src/stock_monitor/catalog/entries_m5_m6.py`: `<= 710L` (440L)
- `src/stock_monitor/i18n.py`: `<= 710L` (673L)
- `src/stock_monitor/domain/signals.py`: `<= 710L`
- Zero `innerHTML`, zero emojis in Python comments, inward-only architecture boundaries, causal rolling math.
