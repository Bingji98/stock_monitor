# TDD Verification Report: v7 Deep Forensic Audit, 3.5Y Backfill & Math/UI Fixes

## 1. Test Cycle Summary (RED -> GREEN -> REFACTOR)
- **Regression Suite**: `tests/unit/test_v7_audit_3y_and_math_fixes.py` (5 targeted regression tests covering all 9 forensic defects)
- **RED Phase**: Executed `.venv/bin/pytest tests/unit/test_v7_audit_3y_and_math_fixes.py -v` before code edits — **5/5 FAILED** for the exact audited defects:
  1. `test_net_bar_svg_renders_green_for_positive_and_red_for_negative_in_node_esm`: Failed because `indicator_chart.js` checked `p.v >= 0` (`undefined >= 0 -> false`) instead of `p.val >= 0`, rendering positive net injection bars red (`#f43f5e`).
  2. `test_pboc_parser_handles_2023_html_tables_mlf_and_never_double_counts_7d_tender`: Failed because 2023–2024 HTML table OMO format was ignored, 7D OMO tender notices in channel `5492845` were double-counted alongside executed `125475` ops, and `125873` MLF operations / 1Y maturities were missing.
  3. `test_weekend_monthly_m1_m2_release_is_never_dropped_by_causal_reindex`: Failed because `.reindex(daily_idx).ffill()` dropped monthly releases falling on weekends (such as Sunday `2026-11-15`, leaving `CN_M1_M2_SPREAD` stale at `-4.0%` instead of `-2.7%`).
  4. `test_3y_historical_backfill_parsers_for_fdr007_chinabond_ncd_and_filtered_cnh_hibor`: Failed because 3.6Y CFETS `FrrHis` (`FDR007`), ChinaBond `historyQuery` (`syyhsylqx` 1Y AAA), and tenor-filtered Eastmoney `CNH_HIBOR` (`001/101/203`) backfills did not exist.
  5. `test_m115_right_axis_tn_and_full_chinese_i18n_for_all_new_indicators`: Failed because `M1.15` `roll20_net` shared the left `"100M"` axis (compressing daily bars) and `i18n.py` lacked Chinese reading formatters for `M1.13`, `M1.14`, `M1.15`, `M2.19`, `M2.20`, and `M1.01` `上证指数PE`.
- **GREEN Phase**: Implemented all fixes across `live_monetary_sync.py`, `_monetary_indicators.py`, `_learning_indicators.py`, `indicator_chart.js`, `i18n.py`, `live_source.py`, `demo_source.py`, `live_macro_sector_sync.py`, and `entries_learning.py`. All **5/5 tests PASSED** (`2.13s`).
- **Full Coverage & Architecture Gate**:
  - `.venv/bin/python scripts/check_coverage.py` -> **PASS (`91.8% >= 85.0%`)**, 100% test pass rate across all unit, integration, architecture, and Node ESM suites.
  - All files under `src/stock_monitor/` strictly `<= 702` lines (`<= 710` target / `< 800` hard cap).

## 2. Live 3.5-Year Database & Snapshot Verification (`2026-12-09`)
- `DR007`: `908` rows (`2023-04-19 .. 2026-12-09`) -> `750/750` in `3Y` mode (`1.2685%` vs `1.25%` O/N Policy Anchor, `+1.8bp`).
- `NCD_1Y_AAA`: `972` rows (`2023-01-16 .. 2026-12-09`) -> `750/750` in `3Y` mode (`1.3844%`).
- `CNH_HIBOR_ON / 1W / 3M`: `1,000` rows each (`2022-11-08 .. 2026-12-08`) -> `750/750` in `3Y` mode (`1W = 1.4297%`, `O/N = 1.3442%`, `3M = 1.6903%`).
- `PBOC_OMO_NET_YI / PBOC_OUTRIGHT_NET_YI / PBOC_MLF_NET_YI / PBOC_TOTAL_NET_YI`: `856` SSE trading sessions (`2023-05-31 .. 2026-12-09`) backed by `1,094` deduplicated PBOC operations (`2022-11 .. 2026-12-09`) -> `750/750` in `3Y` mode (`Daily +570 Yi`, `20D Cum +555 Yi`).
- `M1.01`: `000001.SH` `PE_TTM = 14.56x` (`63.0%` 3Y percentile, `850` non-null sessions) -> `750/750` in `3Y` mode.
- `M2.19`: `CU/AU = 115.46x`, `NHCI 20D = -1.66%`, `CN_M1_M2_SPREAD = -2.7%` (Sunday `2026-11-15` release preserved) -> `750/750` in `3Y` mode.
- `513630.SH`: `727` rows (`2023-12-08 .. 2026-12-09`).
