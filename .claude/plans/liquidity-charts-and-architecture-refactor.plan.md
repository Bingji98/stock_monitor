# Plan: Interactive All-A / Tech (TMT) Liquidity Charts & Framework Architectural Refactoring

**Date**: 2026-12-02  
**Complexity**: Medium-Large  
**Workflow**: `ecc:plan` → `ecc:tdd-workflow` (`RED` → `GREEN` → `Refactor` + `.tdd.md`) → `ecc:code-review`

---

## 1. Requirements Restatement & Architectural Diagnosis

### 1.1 User Feature Requirements
1. **Preserve Hero Text Chips Untouched**: Keep the existing `#turnover-pulse-bar` (`📊 全A成交...`) and `#tech-turnover-bar` (`🔬 科技(TMT)成交...`) summary rows in `#hero-banner` exactly as designed.
2. **Add Dedicated Interactive Visual Charts for All-A & Tech (TMT) Turnover**:
   - Render interactive SVG visual charts immediately beneath `#hero-banner` (`#liquidity-charts-grid`) synchronized with:
     - Global **Lookback Window (`最近区间`: `7天 / 30天 / 90天 / 180天 / 一年 / 三年`)**
     - Historical **Trading Date Replay (`基准交易日`: `asof-select`)**
     - Bilingual **`中文 | EN`** switch
     - Two-stage `chart_engine.js` (`mountInteractiveChart`): 60fps `requestAnimationFrame` hover scanline, viewport-aware tooltip, mouseleave reset, and click-to-pin.
   - **Panel A (`#all-a-turnover-chart`)**: Daily All-A Turnover (`万亿元` / `Tn RMB`) bars with overlaid inner Tech (TMT) Turnover bars on the exact same `万亿元` scale, plus All-A `20D` moving-average line and `1.0 / 1.5 / 2.0 万亿` horizontal liquidity reference lines.
   - **Panel B (`#tech-turnover-chart`)**: Dual-zone SVG combining (top) **TMT Turnover Share of All-A (`%`)** with `38.5%` crowding red line & `18.0%` ice-bottom green line, and (bottom) **TMT Daily Turnover (`亿元` / `B RMB`)** bars + `20D` moving-average line.

### 1.2 Architectural Refactoring Identified After 10+ Iterative Evolution Rounds
Across 10+ rounds of rapid iteration (audit remediation, 3-layer `T+1` margin, 5,204-stock breadth backfill, All-A turnover, removal of prescriptive portfolio weights, and Tech turnover), five structural smells emerged:

| # | Architectural Pain Point | Current State (Evidence) | Target Clean Design |
|---|---|---|---|
| **R1** | **Monolithic Live Data Source (`>800` line ceiling violation)** | `src/stock_monitor/data/sources/live_source.py` grew to **2,326 lines** mixing calendar/TTL math, CFFEX/Sina derivatives, EastMoney `T+1` margin, and 5,204-stock `hfq` breadth backfill. | Decompose into 5 single-responsibility modules under `data/sources/` (`live_calendar_policy.py`, `live_breadth_backfill.py`, `live_margin_sync.py`, `live_derivatives_sync.py`, and lean `<480`-line `live_source.py` facade with 100% backwards-compatible re-exports & mixins). |
| **R2** | **Oversized Catalog Entry Files (`>800` line ceiling violation)** | `catalog/entries_m3_m6.py` (**1,576 lines**) and `catalog/entries_m1_m2.py` (**1,208 lines**) exceed the 800-line maintainability bound. | Split into per-module files (`entries_m1.py`, `entries_m2.py`, `entries_m3.py`, `entries_m4.py`, `entries_m5_m6.py` — every Python file `< 700` lines) while preserving `ENTRIES_M1_M2` / `ENTRIES_M3_M6` re-exports. |
| **R3** | **Scattered Ad-Hoc Snapshot Cache Validation** | `web/app.py:150` hardcodes `"M1.11"`, `"M1.12"`, `"M3.25"`, while `cli.py:64` hardcodes `schema_version != 5`. Adding a future indicator requires editing 3 files or risks serving stale SQLite snapshots. | Centralize `validate_snapshot_contract(payload, required_indicator_ids=...)` in `domain/signals.py` (`SNAPSHOT_SCHEMA_VERSION = 6`), dynamically cross-checked against `INDICATORS_CATALOG` across both Web (`live` + `demo`) and CLI. |
| **R4** | **Frontend Controller Bloat & Manual `?v=modX` Churn** | `js/main.js` (**638 lines**) mixes Hero DOM, Universe CRUD, and Matrix tabs; every UI update required editing `?v=modX` across 8 HTML/JS files; `styles.css` is **989 lines**. | Extract `js/hero_panel.js` & `js/charts/turnover_chart.js` (keeping `main.js < 380` lines), split chart/guide CSS into `styles_charts.css` (all CSS files `< 750` lines), and add `NoCacheStaticMiddleware` / `Cache-Control: no-cache` headers on `/static/*` in `web/app.py` so ES module imports stay clean without manual `?v=modX` edits. |
| **R5** | **Legacy Robo-Advisor Enum Naming (`RegimeAllocation`)** | System is now a pure objective Signal & Liquidity Observatory (zero portfolio weight advice), yet `domain/enums.py` still only names `RegimeAllocation` (`runner.py` also inlines turnover dict building). | Introduce primary `MarketRegime` enum (keeping `RegimeAllocation = MarketRegime` alias for 100% backwards compatibility) and extract `factors/liquidity_pipeline.py` (`build_liquidity_summary`) to keep `runner.py` a thin orchestrator. |

---

## 2. Patterns to Mirror

| Category | Source | Pattern |
|---|---|---|
| Interactive SVG Charts | `src/stock_monitor/web/static/js/charts/time_series_chart.js:12-195` & `chart_engine.js:1-432` | Two-stage `mountInteractiveChart(host, { draw, hitTest, describeHit })`, `pointer-events: none` on SVG layers, `el()`/`svgEl()` XSS-safe DOM builders, `resolveSessionDate` paired `1:1` with `dates`. |
| Pure Factor Pipelines | `src/stock_monitor/factors/basket_pipeline.py:1-211` | Stateless pure DataFrame/Series pipelines taking `(provider, cfg, ...)` and returning JSON-safe typed dicts with `round(..., N)` and `None` (never `NaN`) on missing bars. |
| Bilingual Dictionary | `src/stock_monitor/web/static/js/i18n.js:19-275` | Parallel `zh` (`亿元` / `万亿`) and `en` (`B RMB` = `yi / 10`, `T RMB`) formatters using `zhWinSpan(n)` / `enWinSpan(n)`. |
| Tests & Coverage | `tests/unit/test_pure_signals_and_tech_turnover.py` & `scripts/check_coverage.py` | Isolated `tmp_path` SQLite fixtures, causal truncation invariance checks, and `>= 85%` statement coverage gate. |

---

## 3. Files to Change

| File | Action | Why |
|---|---|---|
| `src/stock_monitor/factors/liquidity_pipeline.py` | CREATE | Pure causal builder `build_liquidity_summary(...)` producing Hero summary + `750`-session `history` (`dates`, `all_a_turnover_tn`, `all_a_ma20_tn`, `tech_turnover_yi`, `tech_ma20_yi`, `tmt_share_pct`, `star50_turnover_yi`). |
| `src/stock_monitor/domain/enums.py` | UPDATE | Introduce `MarketRegime` enum with `RegimeAllocation = MarketRegime` compatibility alias. |
| `src/stock_monitor/domain/signals.py` | UPDATE | Bump `SNAPSHOT_SCHEMA_VERSION = 6`; add `validate_snapshot_contract(...)` verifying version, `turnover_summary.history`, `trigger_summary`, and dynamic catalog indicator IDs. |
| `src/stock_monitor/engine/runner.py` | UPDATE | Delegate liquidity summary + `750`-session history construction to `build_liquidity_summary`. |
| `src/stock_monitor/data/sources/live_calendar_policy.py` | CREATE | Extracted contract roll, session calendar, incremental window, and live cache policy functions (`< 260` lines). |
| `src/stock_monitor/data/sources/live_breadth_backfill.py` | CREATE | Extracted 5,204-stock `hfq` breadth backfill & live cross-section mixin (`< 450` lines). |
| `src/stock_monitor/data/sources/live_margin_sync.py` | CREATE | Extracted breadth, `T+1` market/equity margin, TMT sector, ETF share & macro sync mixin (`< 620` lines). |
| `src/stock_monitor/data/sources/live_derivatives_sync.py` | CREATE | Extracted CFFEX CSV/XML, Sina futures & SSE ETF option sync mixin (`< 560` lines). |
| `src/stock_monitor/data/sources/live_source.py` | UPDATE | Lean `< 450`-line `LiveMarketSource` facade composing mixins and re-exporting all helper symbols. |
| `src/stock_monitor/catalog/entries_m1.py` .. `entries_m5_m6.py` | CREATE | Modularized per-module bilingual indicator catalog specs (each `< 680` lines), re-exported via `entries_m1_m2.py` & `entries_m3_m6.py`. |
| `src/stock_monitor/web/app.py` & `src/stock_monitor/cli.py` | UPDATE | Use unified `validate_snapshot_contract` and add `Cache-Control: no-cache` headers on `/static/*` responses. |
| `src/stock_monitor/web/static/js/charts/turnover_chart.js` | CREATE | Interactive SVG renderers `renderAllATurnoverChart` and `renderTechTurnoverChart` synced to `lookbackWin` & `chart_engine.js`. |
| `src/stock_monitor/web/static/js/hero_panel.js` | CREATE | Extracted Hero Status, Triggers & All-A/Tech Turnover Chips renderer. |
| `src/stock_monitor/web/static/js/main.js`, `i18n.js`, `index.html`, `styles.css`, `styles_charts.css` | UPDATE / CREATE | Mount `#liquidity-charts-grid` (`#all-a-turnover-chart` + `#tech-turnover-chart`) right under `#hero-banner`, wire window/lang/date updates, keep all source files `< 800` lines. |
| `tests/unit/test_liquidity_charts_and_architecture.py` | CREATE | Comprehensive TDD suite for 750D causal liquidity history, intraday U-curve last-bar consistency, dynamic contract validation, `<800`-line file bounds, and `live_source` mixin compatibility. |
| `docs/architecture.md` | UPDATE | Sync architecture documentation with the modularized `data/sources/`, `factors/liquidity_pipeline.py`, `catalog/`, and frontend `charts/turnover_chart.js`. |

---

## 4. Risks & Mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| Existing tests monkeypatching `LiveMarketSource` methods or importing private helpers from `live_source.py` | Medium | Keep `LiveMarketSource` inheriting the new mixins and explicitly re-export all helper functions (`_active_cffex_contracts`, `compute_incremental_lmt`, `evaluate_live_cache_policy`, `_parse_qq_kline_payload`, etc.) in `live_source.py`. |
| Intraday partial turnover causing an artificial visual cliff on the rightmost bar of `#all-a-turnover-chart` / `#tech-turnover-chart` | Medium | Use `effective_tn_series` (where today's bar is U-curve projected during `09:15–14:59` CST and exact after `15:00` CST) and annotate `[盘中预计]` in tooltip when `is_intraday_projected=True`. |
| Browser serving stale ES modules without `?v=modX` query strings | Low | Add ASGI response header `Cache-Control: no-cache` on `/static/*` in `web/app.py` (instant 304 ETag check on localhost, zero stale JS/CSS) while stamping `SNAPSHOT_SCHEMA_VERSION` on HTML entrypoints. |

---

## 5. Validation Commands
- `.venv/bin/pytest tests/unit/test_liquidity_charts_and_architecture.py -v`
- `.venv/bin/python scripts/check_coverage.py` (`>= 85.0%` statement coverage)
- `node --check` on every `.js` file under `src/stock_monitor/web/static/js/`
