# TDD Execution Log: V2 Clean Architecture & Complete Legacy Purge (`v2.0.0`, Schema `v14`)

## 1. RED Gate (`tests/unit/test_v2_clean_architecture_no_legacy.py`)
- Created `tests/unit/test_v2_clean_architecture_no_legacy.py` enforcing:
  1. Zero legacy files (`akshare_source.py`, `web/charts.py`, `catalog/entries_m1_m2.py`, `catalog/entries_m3_m6.py`, `sparkline_chart.js`, `time_series_chart.js`).
  2. `pyproject.toml` bumped to `2.0.0` with `plotly`, `akshare`, and `duckdb` purged from dependencies.
  3. `SNAPSHOT_SCHEMA_VERSION >= 14`, removal of `RegimeAllocation` alias, `DashboardEngine.sync_live_and_compute`, `SQLiteStore.init_schema` `ALTER TABLE` / `rebuild_specs` legacy migrations, and `sample_72` identifier.
  4. Every file under `src/stock_monitor/` strictly `<= 710` lines (`live_macro_sector_sync.py`, `scissors_chart.js`, `curve_readout.js`, `guide_i18n.js`).
  5. Zero `"charts"` Plotly JSON payload in `/api/v1/cockpit` and zero legacy fallback tokens (`m107Reading`, `staleServerNote`, `computeRollingMeanFallback`, `sliceSeriesOrFallback`, `fallbackValues`, `renderTimeSeriesChart`, `renderInteractiveSparkline`) across all JS files.
- Verified RED: `.venv/bin/pytest tests/unit/test_v2_clean_architecture_no_legacy.py` -> `3 failed`.

## 2. GREEN Implementation
- Purged all 6 legacy wrapper/adapter files, split `LiveMacroSectorSyncMixin` into `live_macro_sector_sync.py`, extracted `scissors_chart.js`, `curve_readout.js`, and `guide_i18n.js`, removed all Python/SQLite/JS fallback shims, bumped `SNAPSHOT_SCHEMA_VERSION = 14` & `version = "2.0.0"`, and updated tests & docs.
- Verified GREEN: `tests/unit/test_v2_clean_architecture_no_legacy.py` (`3 passed`), `node --check` (`JS_SYNTAX_OK`), full `scripts/check_coverage.py` suite (`110 passed`, `>= 90%` statement coverage), and live SQLite snapshot `v14` contract validation (`True`).
