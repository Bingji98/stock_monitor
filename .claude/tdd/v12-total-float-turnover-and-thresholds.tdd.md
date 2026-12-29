# TDD Report — v12: Total Float Turnover Naming & LTSZ Threshold Recalibration

- **Date**: 2026-12-29
- **Plan**: `.claude/plans/v12-total-float-turnover-and-thresholds.plan.md`
- **Base Commit**: `88fef19`
- **RED Checkpoint Commit**: `6e55dae`

## Scope
1. Rename user-facing `M1.06`, `M1.09`, `M1.12`, `broad_market.py`, `README.md`, `README.en.md`, and `docs/architecture.md` from `流通市值换手率` / `Float Turnover` to **`总流通市值换手率`** / **`Total Float Turnover`**.
2. Recalibrate `config/indicators.yaml` thresholds `turnover_ice: 1.6 -> 1.0` and `turnover_overheat: 4.8 -> 2.8` to match the real `LTSZ` 3Y/5Y empirical distribution (5Y: P10=1.01%, P95=2.79%; 3Y: P10=1.01%, P90=2.74%) and eliminate the v10 `1.4%–1.6%` overlap.
3. Make `src/stock_monitor/domain/chart_spec.py` dynamically derive `M1.06` `RefLineSpec` values from `cfg.thresholds["broad"]` (`turnover_ice` / `turnover_overheat`) with updated defaults `1.0` / `2.8`.
4. Keep DB column / API field `free_float_turnover_pct`, live data sources (`LTSZ` / `p[44]`), and `entries_m5_m6.py` `free_float_mv` descriptions strictly frozen.

## RED Evidence
Command: `.venv/bin/pytest -v --tb=line tests/unit/test_v10_float_turnover_caliber.py` (before production edits, commit `6e55dae`):
- `4 failed in 0.66s`:
  - `test_v12_thresholds_calibrated_to_ltsz_and_api_field_preserved`: `assert 1.6 == 1.0`
  - `test_v12_catalog_m106_m109_m112_use_total_float_turnover_without_overlap`: `'全A流通市值换手率 & Amihud非流动性冲击' != '全A总流通市值换手率 & Amihud非流动性冲击'`
  - `test_v12_broad_market_m106_name_and_interpretations_use_total_float_turnover`: `'All-A Float Turnover & Amihud Illiquidity' != 'All-A Total Float Turnover & Amihud Illiquidity'`
  - `test_v12_docs_aligned_to_total_float_turnover`: missing `'总流通市值换手'` in `README.md`

## GREEN Edits
- `config/indicators.yaml`: `turnover_ice: 1.0`, `turnover_overheat: 2.8`.
- `src/stock_monitor/domain/chart_spec.py`: updated `M1.06` default `RefLineSpec` to `1.0` (`1%地量` / `1% Dry`) and `2.8` (`2.8%高换手` / `2.8% Hot`), added dynamic `if indicator_id == "M1.06":` branch in `get_indicator_axis_spec`.
- `src/stock_monitor/catalog/entries_m1.py`: updated `M1.06` name, tagline, meaning, signals, `M1.09` data_source, and `M1.12` meaning to `总流通市值换手率` / `Total Float Turnover` (retaining `券商狭义自由流通换手率` / `broker narrow free-float turnover` contrast notes).
- `src/stock_monitor/modules/broad_market.py`: updated `M1.06` comment, `name`, 3 `liq_txt` strings, fallback `cur_turn` `2.5 -> 1.45`, and `M1.09` comment.
- `README.md`, `README.en.md`, `docs/architecture.md`: aligned `流通市值换手` / `float turnover` -> `总流通市值换手` / `total float turnover`.
- `tests/unit/test_full_design_and_doc_consistency.py`: updated hardcoded M1.06 ref-line contract from `1.6 / 4.8` to `1.0 / 2.8`.
- `tests/unit/test_v10_float_turnover_caliber.py`: tightened `test_v12_broad_market_m106_name_and_interpretations_use_total_float_turnover` to assert `0.95 -> BULLISH_ENTRY`, `1.36 -> NEUTRAL_HOLD`, and `2.85 -> WARNING` at median `amihud_illiq`.

## GREEN Evidence
Command: `.venv/bin/pytest -v --tb=short tests/unit/test_v10_float_turnover_caliber.py tests/unit/test_catalog.py tests/unit/test_broad_and_smart_money.py tests/unit/test_full_design_and_doc_consistency.py tests/unit/test_v2_clean_architecture_no_legacy.py tests/unit/test_full_indicator_units_dedup_and_panels.py tests/integration/test_cli_and_web.py tests/integration/test_i18n_and_dates.py`
- **Result**: `22 passed, 2 warnings in 21.34s` (RC=0)

## Line Budgets & Hygiene
- `src/stock_monitor/catalog/entries_m1.py`: `700` lines (`<= 710`)
- `src/stock_monitor/modules/broad_market.py`: `656` lines (`<= 710`)
- `src/stock_monitor/domain/chart_spec.py`: `217` lines (`<= 710`)
- Stray term scan (`流通市值换手` without `总`, `float turnover` without `total`, `1.6%地量`/`4.8%高换手`): `0` hits.
