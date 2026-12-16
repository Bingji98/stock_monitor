# Plan: v8 Real-Time Refresh Architecture, Multi-Host Sync DAG & Zero-Drift Compute Optimization

**Source Request**: Eliminate the 30–60s latency when clicking "刷新实时行情" (`POST /api/v1/sync`) across both framework architecture and data/indicator calculation logic, while guaranteeing **100% bit/value-identical snapshot computation results** (pure efficiency optimization, zero semantic drift).
**Complexity**: Large (End-to-end optimization across ASGI/Service facade, multi-source HTTP sync DAG, incremental SQLite I/O, `MarketDataProvider` bulk panel preloading, and causal tail rolling statistics)

## Summary
Empirical profiling of `data/stock_monitor.db` (59 MB + 18 MB WAL, 875 trading sessions, ~178 equities) and full trace simulation of `LiveMarketSource.sync_all(fast_incremental=True)` + `DashboardEngine.compute_snapshot("live")` revealed **four compounding architectural bottlenecks** that turn a 2-bar incremental refresh into **423–605+ HTTP requests across ~150+ sequential network waves (35–65s)** followed by **~2.05s (5.42M Python function calls & 86 N+1 SQLite queries)** of local snapshot computation and JSON stamping. Restructuring `sync_all` into a 2-wave topological multi-host DAG, eliminating 5 perpetual/duplicate historical re-download traps, preloading bulk wide panels in `MarketDataProvider`, and replacing full-series rolling ranks with exact `O(W)` causal tail evaluators reduces end-to-end refresh latency by **~15x–20x** while preserving **100% exact snapshot output parity**.

## Forensic Root-Cause Diagnosis (Why Refresh Took 30–60s)

### A. Live Ingestion Waterfall & Connection Pool Starvation (`data/sources/live_*.py`)
1. **12-Stage Strictly Sequential Network Waterfall (`live_source.py:332-652`)**:
   All 12 stages (`All-A Snapshot -> Benchmarks -> CSIndex Valuations -> 16 Index K-lines -> ~178 Equity K-lines -> ETF Shares -> TMT Sectors -> Macro/Offshore/HSAHP -> Monetary/PBOC/NCD/HIBOR -> Breadth/Market Margin -> Equity Margin -> Futures -> Options`) execute sequentially even though they query 11 independent upstream hosts.
2. **Undersized HTTP Pool & Single-Threaded Inner Loops (`live_source.py:196, 393, 614`; `live_derivatives_sync.py:337, 474, 496`)**:
   - `httpx.Limits(max_keepalive_connections=6, max_connections=12)` caps total concurrency across all hosts.
   - Stage 2c fetches 15 index K-lines + 3 ETF MVs one-by-one in a `for` loop.
   - Stage 3 fetches ~178 equities with `max_workers=6` (~30 sequential RTT waves).
   - Stage 7 (`_ingest_all_futures`) runs **20 sequential outer loops** (`4` index futures + `3` bond futures + `13` commodities), making **78 HTTP requests across ~25 sequential waves** and re-fetching `sh000016/000300/000905/000852` spot K-lines already pulled in Stage 2c.

### B. Five Perpetual / Duplicate Re-Download Traps on Incremental Sync (`fast_incremental=True`)
1. **PBOC Announcement Re-Download Bug (`live_monetary_sync.py:638`)**:
   `skip_urls=done_urls if need_pboc_3y else None` passes `None` once the 3.5Y ledger (`1,237` URLs) is warm, causing every manual refresh to re-download all ~60 immutable PBOC announcement HTML pages listed on the 3 index pages.
2. **Perpetual EastMoney `RPT_FUND_SCALELIST` Loop (`live_macro_sector_sync.py:61-101`)**:
   EastMoney `RPT_FUND_SCALELIST` only publishes periodic scale reports (9–11 rows per ETF in SQLite, never 60 daily rows). Checking `counts.get(sym, 0) < 60` permanently triggers 8 sequential EastMoney HTTP requests on every click forever.
3. **50-Day Sequential Pagination on `chinamoney.com.cn` for `NCD_1Y_AAA` (`live_monetary_sync.py:411-443, 627`)**:
   Hardcoding `lookback_days=50` forces 2 chunks x ~5 sequential pages (~10 sequential slow requests across all tenors) even when `NCD_1Y_AAA` already has 976 rows through `T-1`.
4. **4x–5x Duplicate CFFEX `{yyyymmdd}_1.csv` Downloads (`live_derivatives_sync.py:80-199, 441`)**:
   `IH`, `IF`, `IC`, `IM` sequentially probe today's XML (404 intraday), fall back to `T-1`, and each independently downloads and parses the identical `{T-1}_1.csv` settlement file (plus `_ingest_options` again).
5. **185-Request Historical `588000` Option K-Line Storm on Live Session `T` (`live_options_backfill.py:456-458`)**:
   On the first intraday sync of session `T`, `T` is not yet in `options_daily`, causing `_backfill_missing_options_history` to call `_fetch_sse_588000_history(client, [T])` — firing ~185 Sina option daily K-line requests for an unfinished session already covered by `live_opt = _fetch_sse_options_live(client)`.

### C. Incremental Sync Full-History SQLite Reads & Discarded Rolling Matrix Math
1. **`_ingest_breadth_and_margin` (`live_margin_sync.py:57-113, 428-430`)**:
   Loads all 105,000 rows (`875d x 120 stocks`) and runs 40-day rolling `120x120` pairwise correlation over all 875 days, then filters `mb_out` down to `target_dates` (the last `lmt=2` rows). On incremental runs with full warmup, `ma200`/`nh250` on `target_dates` only depend on `target_dates + 255` trailing bars and `pairwise_corr(window=40)` only depends on `target_dates + 45` trailing bars.
2. **`_ingest_tmt_sectors` (`live_macro_sector_sync.py:145-158`)**:
   Computes `ma20`/`ma60` over all 875 days of 64 TMT equities even when `is_inc=True` only persists `tgt_dts` (needs only `lmt + 65` trailing bars), and re-fetches `sh000993`/`sh000994` already fetched in Stage 2c.
3. **`_ingest_equity_margin` (`live_margin_sync.py:451-452`)**:
   Reads and parses all **83,313 rows** of `margin_equity_daily` into Pandas solely to compute `symbol.value_counts()`.
4. **`live_source.py:372-391`**:
   `_stored_idx_series` re-scans `ex_idx_df` (`14,480` rows) and runs `pd.to_datetime(...).dt.strftime(...)` 33 times inside the index loop instead of pre-indexing `ex_idx_df` once by `symbol`.

### D. Snapshot Compute, N+1 SQLite Queries & Service Serialization (`provider.py`, `scoring.py`, `service.py`, `app.py`)
1. **`_current_db_stamp` 2.36 MB Dict Stringification Bug (`engine/service.py:216-221`)**:
   `f"{meta[0]}:{meta[2].isoformat()}:{self._cache_generation}"` stringifies the entire 2.1 MB deserialized snapshot dict (`meta[0]`) instead of `meta[1]` (`as_of_date`), loading & parsing 2.1 MB of JSON twice per request (`84 ms` wasted).
2. **Redundant Pre-Sync Validation & JSON Re-Parsing (`engine/service.py:171, 185-192`; `sqlite_store.py:441-450`)**:
   - `get_or_sync_live(force_manual=True)` loads the full old snapshot JSON and reads all 84,823 rows of `margin_market` + `margin_equities` before discarding the result on `if force_manual:`.
   - `is_live_snapshot_valid` reads full margin DataFrames instead of `O(1)` SQL row-count checks.
   - `save_cockpit_snapshot` reads & `json.loads` the existing 2.1 MB `payload_json` just to check `schema_version` instead of `SELECT json_extract(payload_json, '$.schema_version')`.
   - `snap.to_dict()` is constructed twice on every sync (`runner.py:197` and `service.py:192`).
3. **86 N+1 SQLite Queries & 84 `.pivot()` Calls in `MarketDataProvider` (`data/provider.py`)**:
   `compute_snapshot` issues 86 individual SQLite queries (`15` `read_equity_bars`, `12` `read_margin_equities`, `17+` `read_index_bars`, `18+` `read_macro_series`, `10+` `read_futures/options`) and 84 DataFrame `.pivot()` calls across overlapping constituent panels. Bulk-loading each table once into `self._cache` and pre-pivoting wide universe equity & margin matrices eliminates ~77 SQLite round-trips and ~75 `.pivot()` calls while preserving exact per-basket row masks before `.ffill(limit=3)`.
4. **185+ Full-Series Rolling Ranks Where Only `.iloc[-1]` Is Read (`factors/scoring.py`, `factors/basket_pipeline.py`)**:
   `build_indicator_reading`, `_compute_trace_telemetry`, `compute_series_stats`, and `evaluate_sector_basket` run 875-bar rolling ranks & z-scores only to read `.iloc[-1]`. Exact `O(W)` causal tail evaluators (`latest_percentile_causal`, `latest_zscore_causal`) reduce 185 rolling passes to `O(W)` NumPy tail slices with identical `method="average"` tie-breaking and `ddof=1` variance.
5. **ASGI Event-Loop Blocking & Concurrent Double-Click Stampede (`web/app.py`, `engine/service.py`)**:
   Offload blocking sync/compute calls in `web/app.py` via `run_in_threadpool` and serialize manual live syncs with a service lock so health/static endpoints stay responsive and double-clicks coalesce safely.

## Patterns to Mirror
| Category | Source | Pattern |
|---|---|---|
| Architecture | `CLAUDE.md:7-14` | Strict inward dependency: `web/cli -> CockpitService -> DashboardEngine -> modules/factors -> operators/data/domain` |
| Causality | `src/stock_monitor/operators/normalization.py:74-98` | Strictly causal trailing windows (`min_periods`, `method="average"` tie ranks, `< 1e-12 -> np.nan`, zero `.bfill()`) |
| Continuity | `src/stock_monitor/data/continuity.py:1-120` | Exact seam stitching for incremental `adj_factor`, `prev_close`, valuation tails, and breadth deltas |
| Storage | `src/stock_monitor/data/sqlite_store.py:85-116` | Thread-local WAL SQLite connections with parameterized SQL and `_ALLOWED_TABLES` identifier validation |
| File Hygiene | `CLAUDE.md:27-29` | Every file under `src/stock_monitor/` `<= 710` lines, explicit type hints, zero emojis in Python comments |
| Tests | `tests/unit/test_v5_performance_and_learning.py:61-160` | Exact numerical equivalence (`atol=1e-9` / deep snapshot dict equality) paired with hard latency & call-count assertions |

## Files to Change
| File | Action | Why |
|---|---|---|
| `src/stock_monitor/operators/normalization.py` | UPDATE | Add exact `O(W)` causal tail scalar helpers `latest_percentile_causal` and `latest_zscore_causal` |
| `src/stock_monitor/factors/scoring.py` | UPDATE | Use `latest_percentile_causal` / `latest_zscore_causal` for scalar readings & trace telemetry; fast timestamp-aligned trace mapping |
| `src/stock_monitor/factors/basket_pipeline.py` | UPDATE | Use `latest_percentile_causal` for scalar `crowd_pct` and `sec_mrg_pct3y` |
| `src/stock_monitor/data/sqlite_store.py` | UPDATE | Add `RLock` write guard, `load_latest_cockpit_snapshot_stamp`, `has_min_rows` / `get_margin_equity_counts`, `min_trade_date` filter on `read_equity_bars`, and `json_extract` version check in `save_cockpit_snapshot` |
| `src/stock_monitor/data/provider.py` | UPDATE | Bulk-preload & memoize tables (`index_bars`, `macro`, `futures`, `options`, `margin_market`) and pre-pivoted wide universe `equity_bars` / `margin_equities` matrices in `self._cache` |
| `src/stock_monitor/engine/runner.py` | UPDATE | Cache/pass serialized snapshot dict on `compute_snapshot` if needed or avoid redundant `to_dict()` work while preserving public `BarbellCockpitSnapshot` return contract |
| `src/stock_monitor/engine/service.py` | UPDATE | Fix `_current_db_stamp` 2.36 MB dict stringification bug, fast-path `get_or_sync_live(force_manual=True)`, use `O(1)` margin count checks in `is_live_snapshot_valid`, add sync lock |
| `src/stock_monitor/web/app.py` | UPDATE | Execute blocking `CockpitService` sync/cockpit calls via Starlette `run_in_threadpool` |
| `src/stock_monitor/data/sources/live_source.py` | UPDATE | Expand `httpx.Limits` (`48/64`), add per-sync `_fetch_qq_kline` memoization, batch ETF float MVs, pre-index `ex_idx_df`, parallelize Stage 2c + Wave 1 (`index_bars` / `equity_bars` / `etf_shares`) + Wave 2 (7 downstream `_ingest_*` stages) |
| `src/stock_monitor/data/sources/live_macro_sector_sync.py` | UPDATE | Cap `_backfill_etf_shares_from_eastmoney` `min_rows=5` (parallelized), slice incremental TMT breadth window (`lmt + 65`), parallelize `_ingest_macro_and_offshore` fetches |
| `src/stock_monitor/data/sources/live_monetary_sync.py` | UPDATE | Pass `skip_urls=done_urls` unconditionally, size incremental `NCD_1Y_AAA` `lookback_days` dynamically, fetch DR007/NCD/HIBOR/PBOC concurrently |
| `src/stock_monitor/data/sources/live_margin_sync.py` | UPDATE | Bound incremental `_ingest_breadth_and_margin` causal warmup slice (`lmt + 260` bars for MA200/NH250, `lmt + 45` bars for 40D pairwise corr), replace 83k-row margin read with `store.get_margin_equity_counts` |
| `src/stock_monitor/data/sources/live_derivatives_sync.py` | UPDATE | Batch-parallelize all continuous & dated Sina futures + concurrent CFFEX Top-20 XMLs with per-sync memoized `{dt}_1.csv`; pass live option coverage into option backfill |
| `src/stock_monitor/data/sources/live_options_backfill.py` | UPDATE | Share memoized CFFEX `{dt}_1.csv` text and skip 185-contract historical `588000` K-line pull when `missing_588` only contains the live session already covered by `live_opt` |
| `tests/unit/test_v8_realtime_refresh_performance.py` | CREATE | Comprehensive TDD suite testing exact numerical/snapshot parity, request deduplication, DAG concurrency speedup, N+1 query elimination, and `_current_db_stamp` efficiency |
| `tests/unit/test_audit_p1_data_and_derivatives.py` | UPDATE | Mock remaining live hooks in `test_a5` and `test_c3_c4_c6` so unit tests never leak real outbound HTTP retries in offline sandboxes |

## Tasks
### Task 1: Exact Causal Tail Operators & Snapshot Compute Acceleration
- **Action**: Implement `latest_percentile_causal` and `latest_zscore_causal` in `operators/normalization.py`, adopt them in `factors/scoring.py` and `factors/basket_pipeline.py`, and speed up date-aligned trace construction in `scoring.py`.
- **Mirror**: `src/stock_monitor/operators/normalization.py:74-98`
- **Validate**: `.venv/bin/pytest tests/unit/test_v8_realtime_refresh_performance.py tests/unit/test_v5_performance_and_learning.py -q`

### Task 2: SQLite O(1) Metadata, Bulk Panel `MarketDataProvider` & `CockpitService` Stamp Fix
- **Action**: Add `RLock` write serialization, `load_latest_cockpit_snapshot_stamp`, `get_margin_equity_counts`, `has_margin_warmup_rows`, `min_trade_date` filter, and `json_extract` version check in `sqlite_store.py`; implement bulk table/wide-panel memoization in `provider.py`; fix `_current_db_stamp` and `get_or_sync_live(force_manual=True)` in `service.py`; wrap blocking calls with `run_in_threadpool` in `web/app.py`.
- **Mirror**: `src/stock_monitor/data/provider.py:182-269, 545-584`
- **Validate**: `.venv/bin/pytest tests/unit/test_v8_realtime_refresh_performance.py tests/integration -q`

### Task 3: 2-Wave Multi-Host Live Sync DAG & Elimination of 5 Incremental Re-Download Traps
- **Action**: Upgrade `LiveMarketSource` connection pool and orchestrate Wave 0 -> Wave 1 -> Wave 2 topological concurrency while preserving every `_ingest_*` and `_fetch_*` method contract; eliminate redundant PBOC detail re-downloads, perpetual `RPT_FUND_SCALELIST` retries, 50-day NCD sequential pagination, 4x duplicate CFFEX CSV fetches, sequential Sina futures loops, full-875d incremental breadth/corr recomputation, and live-day `588000` historical K-line storms.
- **Mirror**: `src/stock_monitor/data/sources/live_source.py:318-659`
- **Validate**: `.venv/bin/pytest tests/unit/test_v8_realtime_refresh_performance.py tests/unit/test_live_source.py tests/unit/test_v6_monetary_and_sse_pe.py tests/unit/test_v7_audit_3y_and_math_fixes.py -q`

### Task 4: Golden Snapshot Bit/Value-Parity Audit, 85%+ Coverage Gate & Code Review Loop
- **Action**: Verify zero diff against the pre-optimization golden snapshot on full 3.5-year live DB data and demo scenarios, verify all files `<= 710` lines, run `scripts/check_coverage.py`, and run `code-reviewer` until zero CRITICAL/HIGH/MEDIUM/LOW issues remain.
- **Validate**: `.venv/bin/python scripts/check_coverage.py`

### Task 5: Loop Iteration 2 — Code-Review Concurrency Hardening & `UniverseStore` N+1 Elimination
- **Action**: Remediate all 8 `code-reviewer` Pass 1 findings via TDD:
  1. Guard `CockpitService._payload_cache` / state with `_cache_lock`, prevent TOCTOU stale-payload poisoning via generation check + `invalidate_payload_cache()`, add double-checked locking in `get_or_sync_live`, lock `_refresh_after_universe_change`, and offload `add_sector`/`add_stock`/`remove_asset` via `run_in_threadpool`.
  2. Initialize `_rtj_text_lock` / `_rtj_text_cache` / `_rtj_inflight` in `LiveMarketSource.__init__`, replace transient bound-method `id(getattr(...))` with stable `self.__dict__.get("_get_with_retry")`, and align single-flight wait timeouts (`>= 3.5 * timeout`) with retry budgets.
  3. Increment `SQLiteStore.write_version` strictly *after* inner `with self._connect() as conn:` transaction `COMMIT`, validate `_ALLOWED_TABLES` / `_IDENT_RE` in `_read_table_by_key`, and use `format="ISO8601"` in `pd.to_datetime`.
  4. Cache `UniverseStore._merged_map()` keyed on `store.write_version` (eliminating ~300 `load_universe_overrides` queries per snapshot), guard `MarketDataProvider` cache with `RLock`, and use non-empty sentinel dict for empty `equity_bars` / `margin_equity_daily` tables.
- **Validate**: `.venv/bin/pytest tests/unit/test_v8_realtime_refresh_performance.py -v && .venv/bin/python scripts/check_coverage.py`

## Validation
```bash
.venv/bin/pytest -q
.venv/bin/python scripts/check_coverage.py
```

## Risks
| Risk | Likelihood | Mitigation |
|---|---|---|
| Subtle floating-point or `.ffill(limit=3)` index drift when pre-pivoting wide panels | Medium | Filter each basket's wide slice to `present_mask[cols].any(axis=1)` *before* `.ffill(limit=3)` / `pct_change()`, making `.index` and `.columns` 100% isomorphic to `raw.pivot(...)`; enforce recursive golden-snapshot equality test |
| Concurrent SQLite writes across Wave 1 / Wave 2 worker threads causing `SQLITE_BUSY` | Medium | Guard all `SQLiteStore` write methods with `threading.RLock()` on top of thread-local WAL connections, and enforce Wave 1 completion barrier before Wave 2 starts |
| Existing unit tests monkeypatching `_ingest_*` or `_fetch_*` methods on `LiveMarketSource` | High | Preserve every `_ingest_*` and `_fetch_*` method signature and dispatch through `self.<method>` (checking `"_fetch_qq_kline" not in self.__dict__` or wrapping inside the method itself) so all test mocks intercept identically |
| Upstream rate-limiting if per-host concurrency is unbounded | Low | Use bounded per-pool worker counts (`max_workers=16..20` for QQ, `12` for Sina, `6..8` for EastMoney/PBOC/CFFEX, `9` for CSIndex) within `httpx.Limits(48, 64)` |

## Acceptance
- [ ] Zero output difference on full `BarbellCockpitSnapshot.to_dict()` and localized `ZH`/`EN` payloads (100% parity)
- [ ] Simulated `sync_all(fast_incremental=True)` wall time cut by >= 4x–6x and redundant HTTP requests cut from 423+ to < 290 (0 redundant PBOC detail pages, 0 warm `RPT_FUND_SCALELIST` retries, 1x CFFEX CSV per date)
- [ ] `compute_snapshot` SQLite query count reduced from 86 to <= 12 and wall time reduced from ~1.85s to < 0.60s on 3.5Y dataset
- [ ] `_current_db_stamp("live")` reduced from 2.36 MB string / ~42 ms to < 128 chars / < 1 ms
- [ ] All source files under `src/stock_monitor/` strictly `<= 710` lines and coverage `>= 85.0%`
