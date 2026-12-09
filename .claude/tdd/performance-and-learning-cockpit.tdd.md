# TDD Evidence Report: Performance Optimization, Data Hardening & Market-Learning Cockpit

- **Source Plan**: `.claude/plans/performance-and-learning-cockpit.plan.md`
- **Test Runner**: `.venv/bin/pytest`
- **Coverage Gate**: `.venv/bin/python scripts/check_coverage.py` (`>= 85.0%`)

## User Journeys
1. **Fast Cockpit Computation**: `compute_snapshot()` drops from `4,374.1 ms` to `1,059.1 ms` (**4.1x faster**, even after adding 2 new multi-series indicators) with exact numerical equivalence on causal operators.
2. **Fast Dashboard Loading**: `/api/v1/cockpit` serves GZip-compressed payloads (`2.23 MB -> 532 KB`, **76.1% reduction**), caches localized payloads in memory with bounded eviction (16 entries), and supports `ETag / 304 Not Modified` with automatic invalidation on sync or universe changes.
3. **Resilient Data Sync**: CFFEX endpoints upgraded to `https://`; official CSIndex PE_TTM valuations expanded in parallel to cover `000016.SH`, `000905.SH`, `000852.SH`, and `000688.SH`.
4. **Progressive Market Learning**: Added `M1.13` (A-Share Cap & Style Spectrum), `M2.19` (Macro Copper/Gold & NHCI Reflation Clock), extended `config/universe.yaml` (`000016.SH`, `000905.SH`, `399006.SZ`, `513630.SH`), and implemented the `L1 Daily Core` / `All (L1+L2)` UI learning tier switcher.

## Task Report (RED -> GREEN Evidence)

| Phase | Summary | RED Evidence | GREEN Evidence |
|---|---|---|---|
| Phase 1 | Vectorized `rolling_percentile_causal`, `winsorize_mad_causal`, `_series_to_date_map`; SQLite thread-local reuse & `trade_date` indexes; `MarketDataProvider` memoization; `runner.py` sector reuse | `pytest tests/unit/test_v5_performance_and_learning.py`: **5 failed** (`3.23ms`, `12.66ms`, missing indexes, 2x basket synth, 15 vs 8 sector evals) | **5 passed**; live `compute_snapshot()` `4374.1ms -> 1004.7ms` (4.4x) |
| Phase 2 | Added `GZipMiddleware`, `ETag / 304`, and bounded in-memory localized payload cache with invalidation | `pytest -k "gzip or caches_localized"`: **2 failed** (`content-encoding=None`, `2 localize calls`) | **7 passed**; warm `get_cockpit_payload` `169.6ms -> 36.6ms`; GZip `2.23MB -> 532KB` |
| Phase 3 | Upgraded CFFEX URLs to HTTPS and expanded parallel CSIndex valuation fetches | `pytest -k "https or official_valuations"`: **2 failed** (`http://www.cffex.com.cn`, missing `000016`) | **9 passed** |
| Phase 4 | Added `learning_tier` (`L1`/`L2`), `M1.13`, `M2.19`, extended `universe.yaml`, bumped `SNAPSHOT_SCHEMA_VERSION = 17`, added L1/All UI toggle | `pytest -k "learning_tier or extended_style or m113 or frontend_exposes"`: **4 failed** | **13 passed**; full suite **136 passed** |

## Test Specification

| # | What is guaranteed | Test target | Type | Result |
|---|---|---|---|---|
| 1 | `rolling_percentile_causal` matches reference to `1e-9` on ties/NaNs and runs `< 2.5ms` | `tests/unit/test_v5_performance_and_learning.py::test_rolling_percentile_causal_exact_equivalence_and_speed` | unit | PASS |
| 2 | `winsorize_mad_causal` matches reference to `1e-9` and runs `< 12ms` | `tests/unit/test_v5_performance_and_learning.py::test_winsorize_mad_causal_exact_equivalence_and_speed` | unit | PASS |
| 3 | `SQLiteStore` creates `trade_date` indexes and reuses thread-local connections | `tests/unit/test_v5_performance_and_learning.py::test_sqlite_store_reuses_connections_and_creates_trade_date_indexes` | unit | PASS |
| 4 | `MarketDataProvider` memoizes basket synthesis within a snapshot | `tests/unit/test_v5_performance_and_learning.py::test_provider_memoizes_asset_bars_and_baskets_within_snapshot` | unit | PASS |
| 5 | `DashboardEngine.compute_snapshot` evaluates each sector basket at most once | `tests/unit/test_v5_performance_and_learning.py::test_engine_compute_snapshot_avoids_duplicate_sector_basket_evaluation` | unit | PASS |
| 6 | `/api/v1/cockpit` serves GZip + ETag + 304 and invalidates on universe mutation | `tests/unit/test_v5_performance_and_learning.py::test_web_cockpit_api_supports_gzip_and_etag_304` | integration | PASS |
| 7 | `CockpitService` serves repeat localized calls from in-memory cache | `tests/unit/test_v5_performance_and_learning.py::test_cockpit_service_caches_localized_payload_in_memory` | integration | PASS |
| 8 | Zero insecure `http://www.cffex.com.cn` URLs remain in data sources | `tests/unit/test_v5_performance_and_learning.py::test_data_sources_use_https_for_cffex_endpoints` | unit | PASS |
| 9 | Official CSIndex valuation sync covers `000016`, `000905`, `000852`, `000688` | `tests/unit/test_v5_performance_and_learning.py::test_live_source_official_valuations_include_extended_broad_benchmarks` | unit | PASS |
| 10 | `M1.13` & `M2.19` registered with `L1` tier; secondary indicators classified `L2` | `tests/unit/test_v5_performance_and_learning.py::test_learning_tier_metadata_and_new_indicators_registered` | unit | PASS |
| 11 | `config/universe.yaml` registers `000016.SH`, `000905.SH`, `399006.SZ`, `513630.SH` | `tests/unit/test_v5_performance_and_learning.py::test_universe_contains_extended_style_and_hk_dividend_benchmarks` | unit | PASS |
| 12 | `M1.13` & `M2.19` emit valid multi-series data and Chinese labels in snapshots | `tests/unit/test_v5_performance_and_learning.py::test_m113_and_m219_computed_in_snapshot_with_learning_tier` | integration | PASS |
| 13 | Frontend exposes L1/All learning tier toggle with zero `innerHTML` | `tests/unit/test_v5_performance_and_learning.py::test_frontend_exposes_l1_l2_learning_tier_toggle_without_innerhtml` | unit | PASS |

## Coverage & Known Gaps
- Command: `.venv/bin/python scripts/check_coverage.py`
- Result: **PASS: Coverage 92.1% >= 85.0%** (`6,893 / 7,485` statements; new modules `_learning_indicators.py` and `entries_learning.py` at **100.0%**).
- Note: Git checkpoint commits were not created automatically because `.git/index.lock` is write-protected in the sandbox; all changes remain cleanly staged/unstaged in the working tree for user review and commit.
