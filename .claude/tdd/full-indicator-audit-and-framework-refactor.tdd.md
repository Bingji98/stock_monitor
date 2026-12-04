# TDD Execution Report: Full-Volume Indicator Unit Remediation, Big/Small Chart Deduplication & Stratified Constituent Panels

- **Date**: 2026-12-04
- **Plan Reference**: `.claude/plans/full-indicator-audit-and-framework-refactor.plan.md`
- **Test File**: `tests/unit/test_full_indicator_units_dedup_and_panels.py`
- **Snapshot Contract Version**: `SNAPSHOT_SCHEMA_VERSION = 12`

## 1. RED -> GREEN Cycle Summary

1. **RED Phase**:
   - Authored `tests/unit/test_full_indicator_units_dedup_and_panels.py` with three end-to-end tests covering:
     1. `test_unit_registry_and_full_snapshot_bilingual_units` (all 51 cataloged entries + all 44 live/demo indicators + sub-series units across EN & ZH + missing companion curves).
     2. `test_big_chart_curve_migration_and_matrix_deduplication` (`PROMOTED_HERO_PANELS`, `turnover_summary.history` multi-MA series, Node ESM rendering of `#all-a-turnover-chart`, `#tech-turnover-chart`, `#scissors-chart`, and `filterMatrixReadings` leaving exactly 40 matrix cards).
     3. `test_constituent_panels_significance_and_pairwise_corr_freshness` (stratified panel cardinality floors + dynamic 40D `pairwise_corr` computation in `backfill_full_market_breadth`).
   - Verified RED failure (`3 failed`: `ModuleNotFoundError` for `unit_registry`, `PROMOTED_HERO_PANELS`, and `constituent_panels`).

2. **GREEN & REFACTOR Phase**:
   - Implemented `src/stock_monitor/domain/unit_registry.py` (`100.0%` coverage) and wired `catalog/schema.py`, `domain/chart_spec.py`, and `i18n.py` to localize every primary, sub-curve, and axis unit without Pinyin (`yi`) or unlocalized English (`yuan`, `pts`, `ratio`, `corr`, `sharpe`, `flag`, `beta`) leaks.
   - Remediated physical units (`M3.23` `USD` & `RMB/t`, `M4.28` `RMB/t` & `RMB/bbl`, `M5.33` `x` & `RMB`, `M3.22` `pp`, `M1.06` `%/100M`, `M5.34` `score`, `M6.B` `RMB`) and added promised companion traces (`M1.08` `broad_etf_flow`, `M2.17` `usdcnh`, `M3.24` `dispersion`, `M4.27` `stable_cyclical_spread`, `M4.30` `realized_div_60d`).
   - Promoted `M1.12`, `M3.17`, `M3.21`, and `M5.31` extra curves into `#all-a-turnover-chart`, `#tech-turnover-chart`, `#rrg-chart` + `#sector-table`, and `#scissors-chart`, hiding the 4 duplicate cards from `#indicator-cards` via `filterMatrixReadings`.
   - Implemented `src/stock_monitor/domain/constituent_panels.py` (`100.0%` coverage) upgrading `000922.CSI` (`16+16=32`), TMT breadth (`16×4=64`), All-A daily breadth (`120`), HK Tech breadth (`20`), `HSAHP` (`20` pairs + `hkHSAHP` fallback), and Broad ETFs (`8`), plus dynamic 40D `pairwise_corr` in `live_breadth_backfill.py` and `latest_date` delta update in `live_margin_sync.py`.

## 2. Verification & Coverage Gate Evidence

- **Targeted TDD Suite**: `3 passed` (`tests/unit/test_full_indicator_units_dedup_and_panels.py`)
- **Full Pytest + Coverage Gate (`scripts/check_coverage.py`)**: `105 passed, 0 failed`, total statement coverage `92.3%+` (`>= 85.0%` gate; `unit_registry.py` `100.0%`, `constituent_panels.py` `100.0%`, `liquidity_pipeline.py` `100.0%`).
- **JS Syntax & Security Audit**: `node --check` passed on all frontend `.js` files; `0` occurrences of `innerHTML`; every file under `src/` `< 800` lines (max `728` lines).
- **Live SQLite Verification**: Recomputed `data/stock_monitor.db` (`schema_version = 12`, `validate_snapshot_contract == True`). Note: `.git` index writes are restricted by the workspace sandbox (`Operation not permitted` on `.git/index.lock`), so changes remain cleanly staged in the working tree for user git commit if desired.
