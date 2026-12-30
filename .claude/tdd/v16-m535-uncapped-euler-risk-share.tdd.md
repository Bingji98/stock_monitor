# TDD Evidence Report: v16 — Uncap M5.35 Euler Variance Share Above 100%

## 1. Source Plan
- Plan file: `.claude/plans/v16-m535-uncapped-euler-risk-share.plan.md`
- RED checkpoint commit: `37117b4` (`test(v16): add RED tests for uncapped M5.35 Euler variance share above 100%`)

## 2. User Journeys
1. **True Euler Risk Decomposition**: When Tech and Dividend returns exhibit negative correlation ($\rho < -\sigma_D / \sigma_T$), `M5.35` reports the uncapped Tech variance share (`> 100%`, protected only against numerical divergence by `[-50.0, 150.0]`) and exposes `active_dividend_risk_contrib_pct = round(100.0 - active_tech_risk_contrib_pct, 2)` so Euler conservation (`tech + dividend == 100.0`) holds identically.
2. **Adaptive Y-Axis with 100% Hedge-Offset Reference Line**: The `M5.35` chart uses `pivot_anchored` (`pivot=75.0`, `hard_min=None`, `hard_max=None`) instead of `bounded_pct` (`hard_max=100.0`), preventing flat-top clipping above `100%`, and draws a `100%红利反向减震线` / `100% Hedge Offset` reference line alongside `75%` and `82%`.
3. **Clear Bilingual Explanation**: Both `catalog` (`entries_m5_m6.py`) and live `i18n` summaries (`_m535_hedge_note` in `i18n.py`) explain that `> 100%` represents negative Dividend risk contribution (reverse hedging offset) rather than zero Dividend volatility, appending `· 红利反向减震 -X.X%` / `· Dividend hedge offset -X.X%` whenever `active_tech_risk_contrib_pct > 100.0` (with fallback `100.0 - vc` for cached snapshots).

## 3. Task Report & RED/GREEN Evidence

| Stage | Command | Observed Result |
|---|---|---|
| **RED** (`37117b4`) | `.venv/bin/pytest -q --tb=short tests/unit/test_audit_fixes_and_new_indicators.py` | `2 failed, 4 passed in 1.16s` — failed on missing `active_dividend_risk_contrib_pct` key and `axis_spec.mode == 'bounded_pct' != 'pivot_anchored'` |
| **GREEN** (unit + i18n) | `.venv/bin/pytest -q --tb=short tests/unit/test_audit_fixes_and_new_indicators.py tests/unit/test_audit_p1_portfolio_and_charts.py tests/unit/test_chart_semantics_multiseries_and_options.py tests/unit/test_per_curve_readout_breakdown.py tests/unit/test_pure_signals_and_tech_turnover.py tests/unit/test_tech_dividend_barbell.py tests/unit/test_full_design_and_doc_consistency.py tests/unit/test_catalog.py tests/unit/test_v2_clean_architecture_no_legacy.py tests/integration/test_i18n_and_dates.py` | `34 passed in 13s` (`EXIT=0`) |
| **GREEN** (audit + web/CLI) | `.venv/bin/pytest -q --tb=short tests/unit/test_v3_full_project_audit_contracts.py tests/integration/test_i18n_and_dates.py tests/integration/test_cli_and_web.py` | `10 passed in 1m35s` (`EXIT=0`) |
| **Real DB Probe** (`data/stock_monitor.db`, `as_of=2026-12-30`) | `DashboardEngine.compute_snapshot(scenario="live")` | `hist_len=1250`, `min=35.85%`, `max=110.01%`, **`21` historical sessions `> 100%`** (`0` `< 0%`), latest `tech=87.89%` + `div=12.11%` = `100.0%`, `axis_spec.mode='pivot_anchored'`, ref lines `[75.0, 82.0, 100.0]` |

## 4. Test Specification

| # | What is guaranteed | Test file / function | Test type | Result |
|---|---|---|---|---|
| 1 | Euler risk shares sum identically to `100.0%` (`active_tech_risk_contrib_pct + active_dividend_risk_contrib_pct == 100.0`) on baseline synthetic dataset | `tests/unit/test_audit_fixes_and_new_indicators.py::test_barbell_m534_m535_and_risk_parity_weight_basis` | unit | PASS |
| 2 | Negative-correlation regime ($\sigma_T=40\%, \sigma_D=10\%, \rho=-0.5$) produces uncapped `M5.35 > 100%` (`~107.69%`), negative `active_dividend_risk_contrib_pct` (`~-7.69%`), `pivot_anchored` axis spec with `100.0` hedge-offset ref line, and ZH/EN hedge-offset notes | `tests/unit/test_audit_fixes_and_new_indicators.py::test_m535_uncapped_euler_risk_share_negative_correlation_and_axis_spec` | unit | PASS |
| 3 | All 49 core indicators retain valid `AxisSpec` modes, catalog consistency, i18n rendering, clean architecture boundaries, and web/CLI contracts | `test_chart_semantics_multiseries_and_options.py`, `test_v3_full_project_audit_contracts.py`, `test_full_design_and_doc_consistency.py`, `test_catalog.py`, `test_i18n_and_dates.py`, `test_cli_and_web.py` | unit + integration | PASS |

## 5. Line-Budget & Quality Checks
- `src/stock_monitor/modules/barbell.py`: **597L** (`<= 710L`)
- `src/stock_monitor/domain/chart_spec.py`: **218L** (`<= 710L`)
- `src/stock_monitor/catalog/entries_m5_m6.py`: **440L** (`<= 710L`)
- `src/stock_monitor/i18n.py`: **668L** (`<= 710L`)
- Refactor applied before commit: rounded `div_rc_rounded = round(100.0 - tech_rc_rounded, 2)` to guarantee exact 2-decimal Euler sum conservation without IEEE-754 half-cent drift, and deduplicated `i18n.py` hedge-offset formatting into `_m535_hedge_note`.
