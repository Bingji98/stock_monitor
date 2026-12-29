# TDD Report — v13: 5Y Broad ETF Backfill, Mutually Exclusive Bars, Modal Drag-Box Zoom & English Architecture Blueprint

- **Date**: 2026-12-30
- **Plan**: `.claude/plans/v13-etf-5y-bar-exclusivity-zoom-arch.plan.md`
- **Base Commit**: `05cf651`
- **RED Checkpoint Commit**: `71badbf`

## Scope Delivered
1. **5Y Broad-Base ETF Historical Share Backfill & Full Sync Audit**:
   - Replaced broken EastMoney `RPT_FUND_SCALELIST` (`code: 9501`) with official SSE exchange daily archive (`COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L`) + Tencent raw unadjusted close prices in `src/stock_monitor/data/sources/live_etf_backfill.py`.
   - Fixed `live_margin_sync.py` so incremental syncs merge via `combine_first` instead of overwriting freshly computed `broad_etf_net_flow_yi` with stale `NULL`s; bumped `RPT_ECONOMY_CURRENCY_SUPPLY` `pageSize` from `60` to `72` in `live_macro_sector_sync.py`.
   - Executed live 5Y SSE ETF backfill into `data/stock_monitor.db`: **8,067 rows inserted in 22.0s**, expanding `market_breadth_daily.broad_etf_net_flow_yi` from `19 / 1,364` to **`1,363 / 1,364`** (`2021-05-20 .. 2026-12-29`, min `-876.8亿`, median `+1.8亿`, max `+629.0亿`, zero split artifacts).
   - Updated `M1.08` catalog `data_source` (ZH/EN) to document the 6 SSE ETFs 5Y archive + 2 SZSE ETFs live-only from Dec 2026.
2. **Mutually Exclusive Bar Series Rendering (`M1.15` & Generic Contract)**:
   - Tagged all 4 PBOC net flow series (`total_net`, `omo_net`, `outright_net`, `mlf_net`) with `"render_as": "net_bar"` and `roll20_net` with `"render_as": "line"` in `src/stock_monitor/modules/_monetary_indicators.py`.
   - Updated `src/stock_monitor/web/static/js/charts/indicator_chart.js` with `getDefaultVisibleKeys` and `toggleTraceWithBarExclusion`: default renders primary `net_bar` + companion `line`s only; selecting another bar series swaps the active bar cleanly (never coexisting or coercing bars into lines); isolating a `line` renders a polyline (never bars).
3. **Expanded Modal Drag-Box Zoom + Range Button Reset**:
   - Created `src/stock_monitor/web/static/js/charts/zoom_brush.js` (`sliceDateRange` + `attachDragZoomBrush`).
   - Wired horizontal drag-box zoom, `Reset Zoom` button, date-span subtitle, and automatic zoom reset on ANY range pill (`7D..5Y`) across `chart_modal.js`, `indicator_chart.js`, `turnover_chart.js`, `concentration_chart.js`, `scissors_chart.js`, `main.js`, `i18n.js`, and `styles.css`.
4. **All-English Interactive Architecture & Module Boundary Blueprint**:
   - Created offline-ready, 100% English `docs/architecture_guide.html` (interactive inward-only DAG, searchable/filterable module boundary cards, candid over-design & technical-debt audit grounded in AST metrics, persistent boundary verification checklist), served live at `/architecture` via `web/app.py` and linked from `docs/architecture.md`.

## RED Evidence (`71badbf`)
Command: `.venv/bin/pytest -v --tb=line tests/unit/test_v13_etf_bar_and_zoom.py`
- Result: `5 failed in 0.93s` (missing `live_etf_backfill.py`, stale incremental `etf_unrev`, missing `render_as` in `_monetary_indicators.py`, missing `zoom_brush.js`, missing `docs/architecture_guide.html`).

## GREEN Evidence
1. Full repository coverage & regression gate:
   - Command: `.venv/bin/python scripts/check_coverage.py`
   - Result: **`PASS: Coverage 92.4% >= 85.0%`** (`8,226 / 8,903` lines, RC=0, all unit + integration shards green, including `test_v13_etf_bar_and_zoom.py` 6/6 with full DOM-shimmed Node ESM test for `M1.15` bar exclusivity + brush zoom + `30D` reset, `test_v5`, `test_v8`, `test_v9`).
2. Line-budget audit (`CLAUDE.md` `<= 710` lines for all files under `src/stock_monitor/`):
   - **`0` violations** (`provider.py`: 707L, `styles_charts.css`: 705L, `styles.css`: 702L, `smart_money.py`: 702L, `live_derivatives_sync.py`: 702L, `entries_m1.py`: 700L, `turnover_chart.js`: 665L, `concentration_chart.js`: 662L, `indicator_chart.js`: 657L, `chart_modal.js`: 286L, `zoom_brush.js`: 133L, `live_etf_backfill.py`: 214L).
