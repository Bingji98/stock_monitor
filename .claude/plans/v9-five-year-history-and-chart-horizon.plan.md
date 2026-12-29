# Plan: v9 5-Year Selectable History, Graceful Partial-History Clamping & High-Density Chart Performance

**Source Request**: Expand selectable cockpit horizon and Trading Date range (`#window-select`, zoom modal, and `#asof-select` / `available_dates`) from 3 years (`750` sessions) to **5 years (`1,250` trading sessions)**, ensure any series/instrument lacking full 5-year history cleanly clamps to its earliest available valid date (never fabricating leading zeros or empty left-side voids), keep rendering fast via O(1)-DOM batched SVG bar paths for long windows, verify every single chart on real 5-year live data, and ship via `ecc:plan -> ecc:tdd-workflow -> ecc:code-review`.
**Complexity**: Medium-Large (Config + 5Y multi-chunk live ingestion & backfill + Backend snapshot/delta expansion + Frontend 5Y selector, partial-history clamping, and batched high-density bar paths)

## Summary
Decouple **chart & storage horizon** (`chart_history_days: 1250`, `default_lookback_days: 1350`) from the **3-year causal statistical normalization window** (`percentile_lookback: 750`) so existing `percentile_3y` / `zscore_3y` scoring thresholds remain 100% mathematically invariant while every hero chart, indicator matrix card, sector RRG/return view, watchlist stock, and Trading Date selector supports full 5-year history (`~2021-12` to `2026-12`). Eliminate leading-zero fabrication in `liquidity_pipeline.py`, unify leading-null trimming across all frontend chart modules via a shared `window_slice.js` helper, and optimize high-density (`> 400` sessions) bar rendering in `turnover_chart.js` and `indicator_chart.js` into single-`<path>` vector strokes so 5-year rendering stays instant with exact daily hover fidelity.

## Patterns to Mirror
| Category | Source | Pattern |
|---|---|---|
| Config windows | `config/indicators.yaml:1-15`, `config/settings.yaml:4-8` | Declarative YAML window/lookback keys consumed via `cfg.windows.get(...)` and `cfg.ingest.get(...)` |
| Snapshot contract | `src/stock_monitor/domain/signals.py:119,156-196` | Bump `SNAPSHOT_SCHEMA_VERSION` (`18 -> 19`) on payload contract changes so stale 3Y cached snapshots invalidate cleanly |
| Multi-chunk QQ K-line | `src/stock_monitor/data/sources/live_breadth_backfill.py:398-425` | Backward date-range chunking on `newfqkline/get` stopping when `first_dt <= target_start` or upstream returns empty |
| Window telemetry & deltas | `src/stock_monitor/factors/scoring.py:100-110,188-225`, `src/stock_monitor/web/static/js/charts/curve_readout.js:38-60` | Emit `delta_<N>d` / `ret_<N>d_pct` (`None` when `len < N+1`), with frontend `pickWindowDelta` falling back to earliest finite value inside sliced window |
| Modularity budget | `tests/unit/test_v2_clean_architecture_no_legacy.py:73-76` | Every `.py`, `.js`, `.html`, `.css` under `src/stock_monitor/` strictly `<= 710` lines; zero `innerHTML` in JS; zero emojis in Python comments |
| Frontend JS tests | `tests/unit/test_curve_hover_tooltip.py`, `tests/unit/test_liquidity_charts_and_architecture.py` | Node ESM harness executing real chart renderers with stub DOM and asserting SVG coordinates, hover tooltips, and DOM invariants |

## Files to Change
| File | Action | Why |
|---|---|---|
| `config/settings.yaml` | UPDATE | Raise `ingest.default_lookback_days` from `850` to `1350` (~5.5 trading years for full 1,250-session display + warmup) |
| `config/indicators.yaml` | UPDATE | Add `windows.chart_history_days: 1250` while keeping `windows.percentile_lookback: 750` intact |
| `src/stock_monitor/domain/signals.py` | UPDATE | Bump `SNAPSHOT_SCHEMA_VERSION` from `18` to `19` |
| `src/stock_monitor/engine/runner.py` | UPDATE | Raise fallback `default_lookback_days` from `850` to `1350` |
| `src/stock_monitor/factors/scoring.py` | UPDATE | Use `chart_history_days` (`1250`) for `tail_s`, add `delta_1250d` to primary/sub-trace telemetry and empty warmup payload |
| `src/stock_monitor/factors/liquidity_pipeline.py` | UPDATE | Read `chart_history_days` (`1250`) instead of `percentile_lookback`; replace `.ffill().fillna(0.0)` with nullable series (`None` for leading pre-history dates) on TMT/STAR/All-A turnover histories so missing early data never plots as fake `0.0` |
| `src/stock_monitor/factors/basket_pipeline.py` | UPDATE | Read `chart_history_days` (`1250`) for `rrg_trail_*` and `rs_history_*`; compute `ret_1250d_pct` (`None` if `< 1251` bars) |
| `src/stock_monitor/factors/equity_pipeline.py` | UPDATE | Read `chart_history_days` (`1250`) for `history_dates`/`history_close`/`history_llt`; compute `ret_1250d_pct` (`None` if `< 1251` bars) |
| `src/stock_monitor/data/sources/live_calendar_policy.py` | UPDATE | Update default `lookback_bars=1350` and add reusable QQ K-line backward chunk URL builder helper (keeps `live_source.py <= 710` lines) |
| `src/stock_monitor/data/sources/live_source.py` | UPDATE | Default `lookback_bars=1350`; enable multi-chunk backward pagination in `_fetch_qq_kline` when `bars_n > 640` (max 4 chunks, stops gracefully at IPO/empty) |
| `src/stock_monitor/data/sources/live_breadth_backfill.py` | UPDATE | Generalize `_pull_two_chunk` into multi-chunk backward loop (up to 4 chunks) to cover full 5Y + 200D MA warmup across ~5,200 A-shares |
| `src/stock_monitor/data/sources/live_margin_sync.py` | UPDATE | Extend cold equity margin lookback (`2050` cal days) and cold market margin pages (`4` pages) for 5Y coverage |
| `src/stock_monitor/data/sources/live_macro_sector_sync.py` | UPDATE | Extend cold EastMoney HSAHP/macro pages (`4` pages) for 5Y coverage |
| `src/stock_monitor/data/sources/live_monetary_sync.py` | UPDATE | Add `2020-03-30 (2.20%)` and `2022-01-17 (2.10%)` to `PBOC_POLICY_RATE_SCHEDULE`; extend DR007 (`1900d`), NCD (`6` yearly spans), CNH HIBOR (`10` pages) 5Y cold backfill with non-perpetual completion guards |
| `src/stock_monitor/data/sources/live_derivatives_sync.py` | UPDATE | Update default `lmt: int = 1350` in `_ingest_options` |
| `src/stock_monitor/web/static/index.html` | UPDATE | Add `<option value="1250">五年</option>` to `#window-select` |
| `src/stock_monitor/web/static/js/i18n.js` | UPDATE | Add `1250` (`五年` / `5 Years` / `5Y`) to `WINDOW_VALUES`, `winLabel`, and `winOptions` |
| `src/stock_monitor/web/static/js/chart_modal.js` | UPDATE | Add `1250` to `WINDOW_CHOICES` and fallback `winMap` |
| `src/stock_monitor/web/static/js/main.js` | UPDATE | Handle `lookbackWin === 1250` in `getWinRet` |
| `src/stock_monitor/web/static/js/charts/window_slice.js` | CREATE | Shared pure ES module: `trimLeadingEmptySlots(dates, arrays)` for graceful partial-history clamping + `buildBatchedBarPath(...)` for O(1)-DOM high-density bar rendering when `n > 400` |
| `src/stock_monitor/web/static/js/charts/turnover_chart.js` | UPDATE | Clamp leading nulls per chart (All-A vs Tech TMT independently), skip null inner Tech bars instead of plotting `0`, and use batched `<path>` bars when `n > 400` (stays `<= 710` lines) |
| `src/stock_monitor/web/static/js/charts/concentration_chart.js` | UPDATE | Use `trimLeadingEmptySlots` on both Pareto and Index Tier charts so partial history starts at earliest available valid date |
| `src/stock_monitor/web/static/js/charts/scissors_chart.js` | UPDATE | Use `trimLeadingEmptySlots` across all scissors traces |
| `src/stock_monitor/web/static/js/charts/indicator_chart.js` | UPDATE | Trim leading all-null slots in `sliceTraces`, use batched `<path>` for `net_bar` when `count > 400` |
| `src/stock_monitor/web/static/js/charts/curve_readout.js` | UPDATE | Map `1250: "delta_1250d"` in `pickWindowDelta` (retains earliest-valid fallback when `< 1251` points) |
| `tests/unit/test_v9_five_year_horizon_and_clamping.py` | CREATE | Comprehensive TDD unit + Node ESM SVG suite verifying 5Y backend slices, `delta_1250d`/`ret_1250d_pct`, nullable leading liquidity history, multi-chunk QQ pagination, partial-history clamping across ALL 6 hero charts + indicator cards, batched high-density bar paths, and early-date `as_of` replay safety |
| `tests/integration/test_i18n_and_dates.py` | UPDATE | Extend contract assertions to include `ret_1250d_pct` and `delta_1250d` |

## Tasks (TDD Execution Sequence)

### Task 1 (RED): Failing TDD Reproducer Suite
- **Action**: Create `tests/unit/test_v9_five_year_horizon_and_clamping.py` covering all 7 user journeys:
  1. Config & schema: `default_lookback_days == 1350`, `chart_history_days == 1250`, `percentile_lookback == 750`, `SNAPSHOT_SCHEMA_VERSION >= 19`.
  2. Backend 5Y history + `delta_1250d` + `ret_1250d_pct` emitted for 1,350-session series, while partial-history series (< 1,250 sessions) cleanly emit only valid dates and `delta_1250d = None` / `ret_1250d_pct = None` without crashing.
  3. `liquidity_pipeline.py` emits `None` (never fake `0.0`) on early dates before TMT/STAR data starts, and preserves full 1,250-session tails.
  4. Multi-chunk QQ K-line pagination fetches > 640 bars across backward chunks and terminates cleanly at IPO date without infinite loops; `PBOC_POLICY_RATE_SCHEDULE` returns `2.20%` in 2021 and `2.10%` in 2022-02.
  5. Early-date `as_of` historical replay (where newer options/futures/ETF-shares tables are empty on that date) completes cleanly with `WARMUP` instead of errors.
  6. Frontend HTML/JS 5Y selector (`1250` in `index.html`, `i18n.js`, `chart_modal.js`, `curve_readout.js`) + Node ESM render verification of ALL 6 hero charts (`All-A Turnover`, `Tech Turnover`, `Pareto Concentration`, `Index Tier`, `RRG`, `Scissors`) and `IndicatorChart` (`line` + `net_bar`) at `lookbackWin=1250` with both full 1,250-day series and partial 180-day / leading-null series: zero `NaN` in SVG attributes, start date clamped to earliest finite date, O(1)-DOM batched bar paths (`< 20` bar elements instead of `3,750`).
  7. Line-budget guard (`<= 710` lines for all `src/stock_monitor/` files).
- **Validate**: Run `.venv/bin/pytest tests/unit/test_v9_five_year_horizon_and_clamping.py` -> confirm RED for intended missing features -> checkpoint commit (`test: add v9 TDD reproducer suite for 5Y horizon and partial-history clamping`).

### Task 2 (GREEN): Minimal Implementation Across Backend, Data Sources & Frontend
- **Action**: Implement all planned changes cleanly across config, backend factors/domain/engine, multi-chunk live sources, and frontend UI/charts (`window_slice.js` + chart modules).
- **Validate**: Run targeted v9 tests + existing unit/integration tests + `test_v2_clean_architecture_no_legacy.py` -> confirm GREEN -> checkpoint commit (`feat(v9): support 5Y selectable horizon, partial-history clamping, and batched long-window bars`).

### Task 3 (REFACTOR & TDD EVIDENCE): Coverage, Cleanup & `.claude/tdd/` Report
- **Action**: Refactor any duplication, verify every modified file `<= 710` lines, run coverage & full relevant suite, and write `.claude/tdd/v9-five-year-history-and-chart-horizon.tdd.md` with exact RED/GREEN command evidence and test guarantee table -> checkpoint commit.

### Task 4 (LIVE DATA BACKFILL & EVERY-CHART AUDIT): Real 5Y Data Sync & Verification
- **Action**: Run `.venv/bin/stock_monitor sync` and `.venv/bin/stock_monitor backfill-breadth` to backfill real 5Y market data into `data/stock_monitor.db`. Then run an automated end-to-end audit script against the live server + Node ESM renderer checking **every single one of the 6 hero charts, all 49 indicator cards, all 8 sectors, all watchlist stocks, and early 2022 `as_of` replay**:
  - Verify actual date spans (5Y for full-history series; exact listing-date clamping for `IM`, `MO`, `588000`, `etf_shares`).
  - Verify zero `NaN`/`Infinity`, zero leading-zero artifacts, valid finite y-ranges, valid tooltips, and crisp SVG output at `window=1250`.

### Task 5 (`ecc:code-review`): Full Local Code Review, Fix Loop & Approval
- **Action**: Invoke `code-reviewer` subagent over full v9 diff against `CLAUDE.md` and ECC checklist (security, correctness, causal math, performance, modularity `<= 710L`, zero `innerHTML`). Fix any CRITICAL/HIGH/MEDIUM findings with TDD verification, record `.claude/reviews/v9-local-review.md`, push to `origin/main`, and restart local server on `http://127.0.0.1:8050/`.

## Risks & Mitigations
| Risk | Likelihood | Mitigation |
|---|---|---|
| Tencent/CFFEX/EastMoney/PBOC rate limiting during 5Y live backfill | Medium | Respect existing retry/worker caps; guard incremental sync against perpetual re-downloads when upstream starts after 2021-12 |
| File exceeding 710-line cap (`turnover_chart.js` 690L, `live_source.py` 692L, `live_monetary_sync.py` 689L) | High | Extract shared frontend helper `charts/window_slice.js` and place QQ chunk builder helper in `live_calendar_policy.py` (200L) |
| Fake `0.0` filled before partial-history series start (especially TMT turnover / STAR50 / Pareto) | High | Replace `.ffill().fillna(0.0)` with nullable series in `liquidity_pipeline.py` and trim leading all-null slots in `window_slice.js` |
| Stale v18 cached 3Y snapshot served after upgrade | Medium | Bump `SNAPSHOT_SCHEMA_VERSION = 19` in `domain/signals.py` |
| Changing `percentile_lookback` unintentionally drifts existing 3Y score calibration | Low | Keep `windows.percentile_lookback: 750` unchanged; add separate `windows.chart_history_days: 1250` |

## Acceptance
- [ ] `#window-select` and zoom modal support `五年` / `5 Years` (`1250`), and `#asof-select` lists ~5 years of selectable trading dates
- [ ] Every chart with `< 5Y` history cleanly clamps to its earliest available valid date with zero fake leading zeros or empty left dead-space
- [ ] All 6 hero charts + 49 indicator cards verified on real 5Y backfilled data with zero `NaN`/broken SVGs
- [ ] Every source file under `src/stock_monitor/` `<= 710` lines; full test suite passes
- [ ] `.claude/plans/`, `.claude/tdd/`, and `.claude/reviews/` artifacts recorded; pushed to `origin/main`; `http://127.0.0.1:8050/` restarted and verified live
