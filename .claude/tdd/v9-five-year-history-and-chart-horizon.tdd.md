# TDD Evidence Report: v9 5-Year Selectable Horizon & Graceful Partial-History Clamping

- **Source Plan**: `.claude/plans/v9-five-year-history-and-chart-horizon.plan.md`
- **Active Branch**: `main`
- **Checkpoint Sequence**:
  - **RED**: `12e465f` — `test: add v9 TDD reproducer suite for 5Y horizon and partial-history clamping` (6/7 failed on intended missing v9 assertions)
  - **GREEN**: `1044eaf` — `feat(v9): support 5Y selectable horizon, partial-history clamping, and batched long-window bars` (166/166 tests passing across entire suite)
  - **REFACTOR + AUDIT FIX**: PBOC pre-ledger zero-free clamping (`live_monetary_sync.py`, RED -> GREEN verified), ultra-long 5Y RRG trail opacity refinement (`rrg_chart.js`), and full 5-year live backfill + 238-chart render audit

## User Journeys Covered
1. As a quant trader, I want to select up to **5 Years (`1250` sessions / `五年`)** in `#window-select`, zoom modals, and `#asof-select` (`available_dates`), without altering the 3-year causal percentile scoring baseline (`percentile_lookback = 750`).
2. As a user viewing newer instruments (`IM`/`MO` futures & options from `2022-07`, `TL` from `2023-04`, `BSE 50` from `2022-04`, `PBOC` ledger from `2022-11`, `588000` options), I want every chart to cleanly clamp to its earliest available valid date instead of plotting synthetic leading zeros (`0.0`) or empty left-side voids.
3. As a user switching to `五年`, I want high-density bar charts (`All-A Turnover`, `Tech Turnover`, `M1.15 PBOC Net Flow`) to stay instant via O(1)-DOM batched `<path>` strokes while preserving exact single-day peaks and hover tooltips.
4. As a user replaying historical dates back to 2022 in `#asof-select`, I want early dates where newer derivatives did not yet exist to render cleanly (`WARMUP`, zero crashes, strict RFC 8259 JSON).

## Task & RED/GREEN Execution Summary
| Task | Execution Summary | Validation Command | RED -> GREEN Evidence |
|---|---|---|---|
| Config & Schema Decoupling | Set `default_lookback_days: 1350`, `chart_history_days: 1250`, kept `percentile_lookback: 750`, bumped `SNAPSHOT_SCHEMA_VERSION = 19` | `.venv/bin/pytest tests/unit/test_v9_five_year_horizon_and_clamping.py -k config` | RED: `assert 850 == 1350` -> GREEN: PASS |
| Backend 5Y History & Deltas | Expanded `scoring.py`, `liquidity_pipeline.py`, `basket_pipeline.py`, `equity_pipeline.py` to `chart_history_days=1250`, added `delta_1250d` & `ret_1250d_pct`, removed fake leading `0.0` in `liquidity_pipeline.py` | `.venv/bin/pytest tests/unit/test_v9_five_year_horizon_and_clamping.py tests/integration/test_i18n_and_dates.py` | RED: `assert 750 == 1250` -> GREEN: PASS |
| Multi-Chunk 5Y Ingestion & PBOC Clamping | Added `fetch_qq_kline_chunked` (`live_calendar_policy.py`), 4-chunk `live_breadth_backfill.py`, 5Y cold thresholds (`live_margin_sync.py`, `live_macro_sector_sync.py`, `live_monetary_sync.py`), 2020-2022 PBOC policy rate steps, and clamped `PBOC_*_NET_YI` to `>= earliest_op_date` | `.venv/bin/pytest tests/unit/test_v9_five_year_horizon_and_clamping.py -k multichunk` | RED: `assert abs(2.0 - 2.2) < 1e-6` & `assert '2022-01-05' >= '2023-06-05'` -> GREEN: PASS |
| Frontend 5Y UI, Clamping & Batched Bars | Added `1250` option (`index.html`, `i18n.js`, `chart_modal.js`, `main.js`, `curve_readout.js`), created shared `charts/window_slice.js`, clamped leading nulls across all 6 hero charts & indicator cards, batched `>400` bar charts into O(1) `<path>` strokes, softened `>500` RRG trails | `.venv/bin/pytest tests/unit/test_v9_five_year_horizon_and_clamping.py -k frontend` | RED: `assert 'value="1250"' in html` -> GREEN: `ALL_V9_NODE_CHECKS_PASSED` |
| Live 5Y Backfill & Every-Chart Audit | Ran `stock_monitor sync` (24.1s) + `stock_monitor backfill-breadth --workers 32` (90.1s, 1,364 sessions × 5,210 A-shares), audited all 6 hero charts × 7 windows (42 renders), all 49 indicator cards × 2 windows × compact/expanded (196 renders), 5 historical `as_of` replays (`2022-03-15`..`2026-12-29`), and visual PNG contact sheet | Live SQLite audit + Node ESM SVG verifier + `qlmanage` visual inspection | `TOTAL ERRORS: 0`; `pareto_errors=0`, `tier_errors=0`; 39/49 indicators full 1,250 sessions, 10/49 cleanly clamped to real launch dates |

## Test Specification Table
| # | What is guaranteed | Test file / target | Type | Result | Evidence |
|---|---|---|---|---|---|
| 1 | 5Y `default_lookback_days=1350`, `chart_history_days=1250`, invariant `percentile_lookback=750`, `SNAPSHOT_SCHEMA_VERSION>=19` | `tests/unit/test_v9_five_year_horizon_and_clamping.py::test_v9_config_and_schema_decouple_5y_chart_horizon_from_3y_percentile` | unit | PASS | `pytest` |
| 2 | `build_indicator_reading` emits 1,250 paired points + `delta_1250d` and safely clamps 320-day partial series | `tests/unit/test_v9_five_year_horizon_and_clamping.py::test_v9_scoring_emits_1250d_history_and_delta_1250d_with_partial_history_safety` | unit | PASS | `pytest` |
| 3 | `build_liquidity_summary` emits 1,250 sessions and emits `None` (never `0.0`) before TMT/STAR start | `tests/unit/test_v9_five_year_horizon_and_clamping.py::test_v9_liquidity_pipeline_emits_1250d_and_never_zero_fills_missing_early_tmt` | unit | PASS | `pytest` |
| 4 | Sector & stock pipelines emit 1,250 RRG/RS/price sessions + `ret_1250d_pct` (`None` for short IPOs) | `tests/unit/test_v9_five_year_horizon_and_clamping.py::test_v9_basket_and_equity_pipelines_emit_1250d_history_and_ret_1250d_pct` | unit | PASS | `pytest` |
| 5 | Multi-chunk QQ K-line pulls 1,350 bars, stops at IPO, PBOC schedule covers 2021-2022, and PBOC net flows never emit pre-ledger `0.0` | `tests/unit/test_v9_five_year_horizon_and_clamping.py::test_v9_live_source_multichunk_qq_kline_and_pboc_5y_schedule` | unit | PASS | `pytest` |
| 6 | Early `as_of` replay with absent options/IM/ETF-shares produces valid schema v19 JSON without NaN/crash | `tests/unit/test_v9_five_year_horizon_and_clamping.py::test_v9_early_asof_replay_handles_missing_newer_instruments_gracefully` | integration | PASS | `pytest` |
| 7 | All 6 hero charts + indicator cards clamp leading nulls to earliest finite date, batch `>400` bars into O(1) paths, zero `NaN` attrs | `tests/unit/test_v9_five_year_horizon_and_clamping.py::test_v9_frontend_5y_selector_partial_clamping_and_batched_bars_in_node` | unit (Node ESM) | PASS | `pytest` + `node` |
| 8 | API HTML & JSON contracts expose `1250`, `ret_1250d_pct`, `delta_1250d` | `tests/integration/test_i18n_and_dates.py` | integration | PASS | `pytest` |
| 9 | Every file under `src/stock_monitor/` strictly `<= 710` lines; zero legacy fallbacks | `tests/unit/test_v2_clean_architecture_no_legacy.py` | unit | PASS | `pytest` |

## Coverage & Gaps
- **Command**: `.venv/bin/python scripts/check_coverage.py`
- **Result**: **`PASS: Coverage 92.3% >= 85.0%`** (`8,021 / 8,694` executable lines across full suite; zero failures).
- **Known/Intentional Boundaries**: Newer real-world instruments (`IM`/`MO` launched `2022-07`, `TL` launched `2023-04`, `BSE 50` launched `2022-04`, `PBOC` HTML archive from `2022-11`, `588000` Sina option series from `2026-04`) naturally begin on their earliest available real trading date rather than synthetic backfills.
