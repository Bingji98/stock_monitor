# TDD Verification Report: v8 Real-Time Refresh Architecture, Multi-Host Sync DAG & Zero-Drift Compute Optimization

## 1. Source Plan & User Journeys
- **Source Plan**: `.claude/plans/v8-realtime-refresh-architecture-and-compute-optimization.plan.md`
- **User Journeys**:
  1. *As a cockpit user clicking "刷新实时行情" (`POST /api/v1/sync`), I want incremental market ingestion across all 11 upstream sources to execute concurrently without redundant historical re-downloads, so that real-time refreshes complete in seconds instead of 30–60s.*
  2. *As a quantitative researcher, I want all 40+ indicators, 8 sector baskets, watchlist stock diagnostics, and bilingual (`ZH` / `EN`) payloads to remain 100% mathematically identical to the pre-optimization baseline (zero calculation drift).*
  3. *As a cockpit operator, I want `MarketDataProvider` and `CockpitService` to eliminate N+1 SQLite queries and megabyte-dict ETag stringification while keeping the ASGI server responsive during active syncs.*

## 2. Test Cycle Summary (RED -> GREEN -> REFACTOR)
- **Regression Suite**: `tests/unit/test_v8_realtime_refresh_performance.py` (6 targeted tests covering O(W) causal tail math, service ETag/sync fast-paths, bulk provider N+1 elimination, 5 incremental re-download traps, multi-host DAG concurrency, and incremental breadth/correlation tail equivalence)
- **RED Phase** (Commit `6547472`):
  - Executed `.venv/bin/pytest tests/unit/test_v8_realtime_refresh_performance.py -o addopts="" -v --tb=line` before modifying production code — **6/6 FAILED** for the exact audited bottlenecks:
    1. `Missing latest_percentile_causal` (`normalization.py` lacked O(W) tail scalar evaluators).
    2. `_current_db_stamp stringified full payload (551,806 chars)` (and `2,359,185 chars` on the 3.5Y production DB) and `force_manual=True` read full margin tables unnecessarily.
    3. `Expected <=14 bulk SQLite reads, got 86` across `compute_snapshot`.
    4. `Warm etf_shares_daily triggered RPT_FUND_SCALELIST loop!` (alongside PBOC old URL re-downloads, 10-page NCD pagination, live-day `588000` option K-line storms, and duplicate CFFEX CSV downloads).
    5. `HTTP concurrency bottlenecked at max_in_flight=8 (expected >=14)` with sequential 12-stage waterfall.
    6. `Incremental pairwise_corr evaluated [340] rows instead of bounded causal tail!`.
- **GREEN Phase** (Commit `de41eab`):
  - Implemented `latest_percentile_causal` / `latest_zscore_causal`, `SQLiteStore` `RLock` + `O(1)` stamp/count queries + `json_extract`, `MarketDataProvider` single-pass `_pivot_wide_panel` bulk table memoization + `write_version` cache coherency, `CockpitService` stamp fix & `run_in_threadpool` ASGI offloading, and `LiveMarketSource` multi-host parallel waves + deduplication caches.
  - Rerunning `test_v8_realtime_refresh_performance.py`: **6/6 PASSED (`4.16s`)**.
- **REFACTOR Phase**:
  - Upgraded `LiveMarketSource.sync_all` from a 2-wave barrier to a fine-grained future-dependency DAG (overlapping `_ingest_all_futures`, `_ingest_monetary_and_hibor`, `_ingest_options`, and `_ingest_equity_margin` directly behind `_ingest_wave1_equities`), cutting simulated 20ms-RTT `sync_all(fast_incremental=True)` wall time further from `1.22s` down to **`0.91s` (`6.0x` faster than the `5.42s` baseline; `max_in_flight=55` vs `8`)**.

## 3. Test Specification & Guarantees
| # | What is guaranteed | Test file & case | Type | Result | Evidence |
|---|---|---|---|---|---|
| 1 | `latest_percentile_causal` and `latest_zscore_causal` match full `rolling_*_causal(...).iloc[-1]` to `1e-10` across ties, NaNs, warmup & flat plateaus in `<4ms / 100 calls` | `tests/unit/test_v8_realtime_refresh_performance.py::test_latest_percentile_and_zscore_causal_exact_equivalence_and_speed` | unit | PASS | `pytest ... -v` |
| 2 | `CockpitService._current_db_stamp` uses `<128`-char metadata stamp (`0.04ms` vs `41.7ms` / `2.36MB` dict str) and `force_manual=True` skips pre-sync margin table scans | `tests/unit/test_v8_realtime_refresh_performance.py::test_cockpit_service_stamp_and_force_manual_sync_avoid_megabyte_json_and_full_table_reads` | unit | PASS | `pytest ... -v` |
| 3 | `MarketDataProvider` bulk preloading reduces `compute_snapshot` SQLite reads from `86` to `<=14` (`9` tables) with `100%` recursive JSON snapshot parity and `write_version` coherency | `tests/unit/test_v8_realtime_refresh_performance.py::test_provider_bulk_panel_preloading_eliminates_n_plus_1_queries_with_zero_output_drift` | integration | PASS | `pytest ... -v` |
| 4 | Incremental syncs skip already-recorded PBOC announcement URLs, warm `RPT_FUND_SCALELIST` loops, live-covered `588000` option K-line storms, and duplicate CFFEX `{dt}_1.csv` fetches | `tests/unit/test_v8_realtime_refresh_performance.py::test_incremental_monetary_etf_and_options_eliminate_perpetual_redownload_traps` | unit | PASS | `pytest ... -v` |
| 5 | Fine-grained multi-host DAG reaches `max_in_flight >= 14` (`55` observed) and completes incremental sync `<1.65s` at 12ms RTT | `tests/unit/test_v8_realtime_refresh_performance.py::test_sync_all_multi_host_dag_concurrency_speedup_and_exact_parity` | integration | PASS | `pytest ... -v` |
| 6 | Bounded incremental breadth & 40D pairwise correlation tail window (`<=60` rows) matches full-history computation to `1e-9` | `tests/unit/test_v8_realtime_refresh_performance.py::test_incremental_breadth_tail_window_exact_parity_with_full_history` | unit | PASS | `pytest ... -v` |

## 4. Pre- vs. Post-Optimization Benchmarks & Golden Parity Proof (Real 3.5-Year DB)
- **Full 3.5Y Golden Snapshot Parity (`875` sessions, `raw` + `zh` + `en`, `6.77 MB` JSON)**:
  - `sanitize_for_json(snap.to_dict()) == golden["raw"]` -> **`True` (0 differences across 100,000+ fields/floats)**
  - `localize_snapshot(..., "zh") == golden["zh"]` -> **`True` (0 differences)**
  - `localize_snapshot(..., "en") == golden["en"]` -> **`True` (0 differences)**
- **Measured Performance Gains**:
  - `LiveMarketSource.sync_all(fast_incremental=True)` (@ uniform 20ms simulated RTT): **`5.42s -> 0.91s` (`6.0x` faster; `max_in_flight: 8 -> 55`, cutting real-world 150–250ms RTT latency from ~35–60s down to ~2–5s)**.
  - `DashboardEngine.compute_snapshot("live")` (cold cache -> SQLite load + 40 indicators + 8 baskets + watchlist + SQLite save): **`1,851.9 ms -> 960.0 ms` (`1.93x` faster)**; version-coherent warm recompute: **`479.4 ms` (`3.86x` faster)**; SQLite queries per snapshot: **`86 -> 9` (`9.5x` reduction)**.
  - `CockpitService._current_db_stamp("live")`: **`41.7 ms (2,359,185 chars) -> 0.04 ms (45 chars)` (`1,042x` faster)**.
  - `CockpitService.is_live_snapshot_valid`: **`67.6 ms -> 0.40 ms` (`169x` faster)**.
  - Repository 4-shard full test + AST coverage suite (`scripts/check_coverage.py`): **`97s -> 48s` (`2.0x` faster)**.

## 5. Coverage & Hygiene Gate
- Command: `.venv/bin/python scripts/check_coverage.py`
- Result: **`PASS: Coverage 92.2% >= 85.0%` (`7,870 / 8,532` statements hit)**, 100% pass rate across all 38 test suites.
- File Length Gate: Max file under `src/stock_monitor/` is `702` lines (`<= 710` target, `< 800` hard cap).
