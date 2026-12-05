# Plan: V2 Clean Repository Architecture & Complete Legacy Compatibility Purge

**Complexity**: Large  
**Target Release / Schema**: `version = "2.0.0"`, `SNAPSHOT_SCHEMA_VERSION = 14`

## Summary
Restructure `stock_monitor` around its current V2 design (`6` Top Interactive SVG Hero Charts + `39` Orthogonal Multi-Series Matrix Cards + Zero-Key Direct Multi-Source Live Feeds + Bilingual `ZH | EN` Cockpit & `/guide`) and **eradicate 100% of legacy backward-compatibility shims, dead dependencies (`plotly`, `akshare`, `duckdb`), obsolete re-export wrappers, legacy SQLite table-rebuild migrations, and pre-v13 frontend fallback code**. Every source file in `src/` will sit cleanly below `< 700` lines with crisp single-responsibility boundaries.

## Patterns to Mirror
| Category | Source | Pattern |
|---|---|---|
| Ingestion Mixin Composition | `src/stock_monitor/data/sources/live_source.py:82` | Focused `< 500`-line mixins composed on `LiveMarketSource` |
| Two-Stage SVG Chart Modules | `src/stock_monitor/web/static/js/chart_engine.js:76` | Dedicated `js/charts/*.js` modules calling `mountInteractiveChart` |
| Domain Single Source of Truth | `src/stock_monitor/domain/unit_registry.py`, `constituent_panels.py` | Immutable typed registries imported inward without aliases |

## Files to Delete, Create, and Update

### 1. Obsolete / Legacy Files to DELETE
| File | Reason |
|---|---|
| `src/stock_monitor/data/sources/akshare_source.py` | Dead v0.1 AKShare adapter (`adj_factor=1.0`), superseded by zero-key `LiveMarketSource` |
| `src/stock_monitor/web/charts.py` | Dead Plotly JSON builder (`go.Figure`); UI is 100% custom offline SVG |
| `src/stock_monitor/catalog/entries_m1_m2.py` | 9-line legacy re-export shim |
| `src/stock_monitor/catalog/entries_m3_m6.py` | 10-line legacy re-export shim |
| `src/stock_monitor/web/static/js/charts/sparkline_chart.js` | 19-line legacy facade around `indicator_chart.js` |
| `src/stock_monitor/web/static/js/charts/time_series_chart.js` | Legacy 1D chart + 1D Scissors fallback, replaced by `charts/scissors_chart.js` |
| Historical `.claude/{plans,tdd}/*` (`6` old plans + `6` old TDD logs) | Superseded incremental artifacts replaced by canonical V2 plan & TDD evidence |

### 2. Focused Modules to CREATE
| File | Responsibility |
|---|---|
| `tests/unit/test_v2_clean_architecture_no_legacy.py` | TDD RED->GREEN contract suite enforcing zero legacy files/aliases/shims, 1:1 module boundaries, `< 700`-line source cap, and `SNAPSHOT_SCHEMA_VERSION == 14` |
| `src/stock_monitor/data/sources/live_macro_sector_sync.py` | `LiveMacroSectorSyncMixin`: ETF shares, TMT sector partition & breadth, and Macro/Offshore/HSAHP ingestion (extracted from 736-line `live_margin_sync.py`) |
| `src/stock_monitor/web/static/js/charts/scissors_chart.js` | Pure multi-horizon Barbell Return Scissors SVG module (`Broad 20D`, `Broad 60D`, `A-Share Tech 20D`) |
| `src/stock_monitor/web/static/js/charts/curve_readout.js` | Per-curve tabular readout breakdown & metric formatting (extracted from 719-line `indicator_chart.js`) |
| `src/stock_monitor/web/static/js/guide_i18n.js` | Dedicated `/guide` bilingual dictionary (`GUIDE_I18N`), decoupling `/guide` strings from `/` Cockpit `i18n.js` |

### 3. Existing Files to UPDATE (Purging All Legacy Compatibility Code)
| File | Action |
|---|---|
| `pyproject.toml` | Bump `2.0.0`, remove `plotly`/`akshare`/`duckdb`, fix `package-data = ["web/static/**/*"]` |
| `src/stock_monitor/domain/enums.py`, `domain/__init__.py`, `modules/barbell.py` | Remove `RegimeAllocation` alias; use `MarketRegime` everywhere |
| `src/stock_monitor/domain/signals.py` | Bump `SNAPSHOT_SCHEMA_VERSION = 14` |
| `src/stock_monitor/catalog/__init__.py` | Import `ENTRIES_M1..ENTRIES_M5_M6` directly |
| `src/stock_monitor/data/sqlite_store.py` | Purge 115 lines of `ALTER TABLE` shims & `pre-2c00fbd` `rebuild_specs`; default `breadth_source = 'stratified_120'` |
| `src/stock_monitor/data/sources/{live_source,live_margin_sync,__init__}.py` | Wire `LiveMacroSectorSyncMixin`, remove `AKShareSource`, rename `'sample_72'` -> `'stratified_120'` |
| `src/stock_monitor/engine/runner.py`, `cli.py` | Remove `AKShareSource`, `sync_live_and_compute(start_date=...)`, and `--start-date` |
| `src/stock_monitor/web/app.py` | Remove `web.charts` imports and dead `"charts"` payload field from `/api/v1/cockpit` & `/api/v1/sync` |
| `src/stock_monitor/web/static/js/charts/{turnover_chart,concentration_chart,indicator_chart}.js` | Strip `sliceSeriesOrFallback`, `computeRollingMeanFallback`, `<v13` `m107Reading`/`schemaVersion` fallbacks, and `fallbackValues`/`fallbackDates`; export `renderIndicatorCard` |
| `src/stock_monitor/web/static/js/{main,guide,i18n}.js` | Import `scissors_chart.js`, `indicator_chart.js` (`renderIndicatorCard`), and `guide_i18n.js`; delete `staleServerNote` |
| `tests/**`, `CLAUDE.md`, `README.md`, `README.en.md`, `docs/architecture.md` | Update legacy assertions (`RegimeAllocation`, `AKShareSource`, `web.charts`, `sparkline_chart`, 1D `M5.31` fixture, `CR1` legacy migration) and sync all docs to V2 |

## Validation
- `.venv/bin/pytest tests/unit/test_v2_clean_architecture_no_legacy.py -v`
- `.venv/bin/python scripts/check_coverage.py` (`>= 85.0%` coverage + every `src/` file `< 700` lines)
- `node --check` on all frontend ES modules
