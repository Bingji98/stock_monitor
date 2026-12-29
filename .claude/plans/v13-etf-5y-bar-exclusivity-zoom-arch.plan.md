# Plan — v13: 5Y Broad ETF Backfill, Mutually Exclusive Bars, Modal Drag-Box Zoom & Architecture Blueprint HTML

- **Date**: 2026-12-30
- **Base Commit**: `05cf651`
- **Loop**: `ecc:plan` → `ecc:tdd-workflow` (RED → GREEN → Refactor) → `ecc:code-review` → push `origin/main` → live 5Y ETF backfill + snapshot recompute + restart `http://127.0.0.1:8050/`

## 1. Root Causes Identified
1. **Broad ETF Flow (`broad_etf_net_flow_yi`) only has 19 rows (`2026-12-03..2026-12-29`)**:
   - `live_macro_sector_sync.py:80` calls dead EastMoney report `RPT_FUND_SCALELIST` (`code: 9501, 报表配置不存在`), silently returning `[]`.
   - `live_macro_sector_sync.py:67` short-circuits forever when `counts[sym] >= 5`.
   - `live_margin_sync.py:311-318` overwrites recomputed `etf_flow_s` with existing `NULL` values during incremental syncs.
   - `live_macro_sector_sync.py:115` `RPT_ECONOMY_CURRENCY_SUPPLY` `pageSize=60` lacks headroom above 5Y (bump to `72`).
   - Verified replacement: **SSE official archive** (`query.sse.com.cn`, `COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L`) covers all 6 flagship SSE broad ETFs (`510050.SH`, `510300.SH`, `510310.SH`, `510500.SH`, `512100.SH`, `588000.SH`) back 5 full years (`2021-06-08+`), matching DB `2026-12-29` `shares` to the exact unit (`TOT_VOL * 10,000`). SZSE only exposes current-day snapshots; live daily accumulation continues for `159845.SZ` / `159915.SZ` from `2026-12-02+` with zero seam jump because daily flow computes `diff()` per symbol independently.
2. **Multi-bar coercion bug (`M1.15` PBOC Net Liquidity & generic `net_bar` charts)**:
   - `indicator_chart.js:359-379` only rendered `tIdx === 0` as bars, coercing `omo_net`, `outright_net`, and `mlf_net` into overlapping polylines and forcing `roll20_net` (a line) into red/green bars when selected alone.
   - Solution: Explicit per-series `"render_as": "net_bar" | "line"` in `_monetary_indicators.py`, default view = primary `net_bar` (`total_net`) + companion `line` (`roll20_net`), and strict mutual exclusion among `net_bar` pills in `indicator_chart.js` (never render two bar series simultaneously; never coerce a bar series to a line or a line series to bars).
3. **5Y zoomed modal lacks drag-box zoom & reset**:
   - Add `src/stock_monitor/web/static/js/charts/zoom_brush.js` (`<= 140L`) providing horizontal drag-selection zoom for expanded modal time-series charts (`indicator_chart.js`, `turnover_chart.js`, `concentration_chart.js`, `scissors_chart.js`) with date-range persistence in `chart_modal.js`.
   - Clicking any range button (`7D..5Y`) or `Reset Zoom` clears `zoomRange` and restores the selected horizon cleanly.
4. **Missing English Architecture & Module Boundary HTML Blueprint**:
   - Create standalone all-English `docs/architecture_guide.html` (zero external CDN, interactive layer dependency SVG graph, searchable/filterable module boundary cards with line-budget health, candid architecture & over-design review, and interactive boundary verification checklist), also served at `/architecture` if `web/app.py` fits cleanly.

## 2. Files to Create / Edit
- Create:
  - `src/stock_monitor/data/sources/live_etf_backfill.py` (SSE 5Y official ETF share archive + Tencent raw close backfill)
  - `src/stock_monitor/web/static/js/charts/zoom_brush.js` (drag-box zoom + `sliceDateRange` helper)
  - `docs/architecture_guide.html` (100% English interactive architecture & boundary guide)
  - `tests/unit/test_v13_etf_bar_and_zoom.py` (Python + Node ESM contract tests)
- Edit:
  - `src/stock_monitor/data/sources/live_macro_sector_sync.py` (replace dead `RPT_FUND_SCALELIST` with SSE official backfill helper; log warning on failures; bump M1/M2 `pageSize` to `72`; preserve warm-cache skip for `test_v8`)
  - `src/stock_monitor/data/sources/live_margin_sync.py` (prevent incremental sync from overwriting newly computed non-null `broad_etf_net_flow_yi` with stale `NULL`)
  - `src/stock_monitor/modules/_monetary_indicators.py` (explicit `render_as` per series: `net_bar` on 4 flow series, `line` on `roll20_net`)
  - `src/stock_monitor/catalog/entries_m1.py` (note 6 SSE ETFs 5Y archive + 2 SZSE ETFs live-only in `M1.08`, keep `<= 710L`)
  - `src/stock_monitor/web/static/js/charts/indicator_chart.js` (mutual-exclusion bar selection, per-series `render_as`, expanded drag-box zoom)
  - `src/stock_monitor/web/static/js/chart_modal.js` (`zoomRange` state, `Reset Zoom` button, clear zoom on any window button click, subtitle date range)
  - `src/stock_monitor/web/static/js/charts/turnover_chart.js` (support `modalState` drag-box zoom in expanded mode)
  - `src/stock_monitor/web/static/js/charts/concentration_chart.js` (support `modalState` drag-box zoom in expanded mode)
  - `src/stock_monitor/web/static/js/charts/scissors_chart.js` (support `modalState` drag-box zoom in expanded mode)
  - `src/stock_monitor/web/static/js/main.js` (pass `modalState` into expanded hero chart renderers)
  - `src/stock_monitor/web/static/js/i18n.js` (`zoomReset`, `zoomBrushHint` ZH/EN strings)
  - `src/stock_monitor/web/static/styles.css` (brush rectangle + reset button styles; keep `<= 710L`, leave `styles_charts.css` untouched)
  - `src/stock_monitor/web/app.py` (serve `/architecture` -> `docs/architecture_guide.html`, optional read-only)
  - `docs/architecture.md` (link to `docs/architecture_guide.html`)

## 3. Acceptance Criteria
1. `data/stock_monitor.db` `etf_shares_daily` covers full 5Y for all 6 SSE broad ETFs (`510050.SH`, `510300.SH`, `510310.SH`, `510500.SH`, `512100.SH`, `588000.SH`) and `market_breadth_daily.broad_etf_net_flow_yi` is populated across `~1,340+` sessions with zero fake split spikes.
2. `test_v8_realtime_refresh_performance.py` still passes (warm refresh makes zero redundant historical ETF requests).
3. `M1.15` defaults to `total_net` bars + `roll20_net` line; clicking `omo_net` / `outright_net` / `mlf_net` switches the active bar series without coercing any bar to a line; clicking `roll20_net` alone renders a line (never bars).
4. Dragging a rectangle on any expanded modal time-series chart zooms to `[startDate, endDate]`; clicking any range button (`7D..5Y`) or `Reset Zoom` restores the full range cleanly.
5. `docs/architecture_guide.html` is 100% English, offline-ready, accurate to actual repo files/line counts, and includes a candid architecture/over-design review + interactive boundary checklist.
6. All modified `src/stock_monitor/` files stay `<= 710` lines, zero `innerHTML`, zero emojis in Python comments, full test suite + independent `code-reviewer` pass.
