# ECC Local Code Review Report: v8 Real-Time Refresh Architecture, Multi-Host Sync DAG & Zero-Drift Compute Optimization

- **Reviewer**: `code-reviewer` (`2119df11-eb44-4a8e-8911-cd3a2b0c80af`)
- **Final Verdict**: **APPROVED** (0 CRITICAL, 0 HIGH, 0 MEDIUM, 0 LOW open findings)

## 1. Initial Review Findings (Pass 1) & Remediations Verified in Pass 2
1. **`[HIGH -> FIXED]` TOCTOU `_payload_cache` poisoning & unsynchronized shared state under `run_in_threadpool`** (`src/stock_monitor/engine/service.py:80-83, 195-286, 359-379`, `src/stock_monitor/web/app.py:171, 191, 215, 229`, `src/stock_monitor/data/provider.py:39, 56-85, 150-663`):
   - Added `_cache_generation`, `_cache_lock = threading.RLock()`, and `_sync_lock = threading.RLock()` with strict `_sync_lock -> _cache_lock` ordering; verified `self._cache_generation == pre_gen and new_stamp == stamp` before inserting into `_payload_cache`; offloaded all universe list/CRUD endpoints via `run_in_threadpool`; wrapped `MarketDataProvider` public getters in re-entrant `self._lock`.
2. **`[HIGH -> FIXED]` `_fetch_cffex_rtj_text` lazy lock initialization & bound-method/client ABA key safety** (`src/stock_monitor/data/sources/live_source.py:108-110, 681-684`, `src/stock_monitor/data/sources/live_options_backfill.py:280-352`):
   - Eagerly initialized `_rtj_text_cache`, `_rtj_inflight`, and `_rtj_text_lock` in `LiveMarketSource.__init__` with `_RTJ_INIT_LOCK` fallback in the mixin; keyed on `self.__dict__.get("_get_with_retry")` paired with `weakref.ref` ABA guards (`_ref_token`/`_ref_matches`), a 256-entry FIFO cap, and guaranteed `finally:` event signaling.
3. **`[HIGH -> FIXED]` `SQLiteStore.write_version` incremented strictly post-commit** (`src/stock_monitor/data/sqlite_store.py:319-322, 389-395, 548-560`):
   - Moved `self.write_version += 1` outside `with self._connect() as conn:` (while holding `self._write_lock`) so failed commits never advance `write_version`.
4. **`[MEDIUM -> FIXED]` Mixed ISO-8601 `trade_date` parsing** (`src/stock_monitor/data/sqlite_store.py:369, 614`):
   - Switched `pd.to_datetime(..., format="%Y-%m-%d")` to `format="ISO8601"` so timestamps carrying time components are never silently coerced to `NaT`.
5. **`[MEDIUM -> FIXED]` Single-flight event wait budget** (`src/stock_monitor/data/sources/live_source.py:254`, `src/stock_monitor/data/sources/live_options_backfill.py:326`):
   - Raised follower `ev.wait(...)` timeout from `15.0s` to `max(30.0, float(timeout) * 3.5)` so followers outlive owner HTTP retry backoffs.
6. **`[MEDIUM -> FIXED]` `UniverseStore` N+1 `load_universe_overrides()` & empty-margin fallback queries** (`src/stock_monitor/data/universe_store.py:20-38`, `src/stock_monitor/data/provider.py:46-55, 138, 633`):
   - Cached merged `UniverseStore` catalog by `store.write_version` under `RLock` (cutting `load_universe_overrides` per snapshot from `281` to `<=2`) and used `{"present": pd.DataFrame()}` empty-panel sentinels to eliminate `10` fallback queries when `margin_equity_daily` is empty.
7. **`[MEDIUM -> FIXED]` SQLite table/column whitelist enforcement in `_read_table_by_key`** (`src/stock_monitor/data/sqlite_store.py:358-360`):
   - Enforced `table in _ALLOWED_TABLES` and `_IDENT_RE.match(key_col)` before building parameterized `IN (...)` queries.
8. **`[LOW -> FIXED]` Test coverage additions & `_rtj_text_cache` value type annotation** (`tests/unit/test_v8_realtime_refresh_performance.py:532-693`, `src/stock_monitor/data/sources/live_source.py:108`):
   - Added 3 unit/integration tests covering `last_valid=True`, ISO-8601 + whitelist rejection, concurrent `_fetch_cffex_rtj_text` single-flight, `CockpitService` TOCTOU protection, and `UniverseStore` / empty-margin query counts; aligned `_rtj_text_cache` type annotation with `LiveOptionsBackfillMixin`.

## 2. Hard Invariant Gates
- **Zero Result Drift (3.5Y Golden Snapshot Parity)**: PASS (`raw`, `zh`, and `en` 6.77 MB snapshots match pre-optimization baseline `100.000%` — `True / True / True`, 0 field/float diffs)
- **Architecture & Layer Boundaries**: PASS (0 AST import violations)
- **Causality & Pandas 3.0 CoW**: PASS (0 `.bfill()`, 0 lookahead, 0 Pandas CoW warnings under `-W default`)
- **Security**: PASS (`_ALLOWED_TABLES` + `_IDENT_RE` SQL guards, bounded timeouts, safe JSON serialization)
- **File Length & Hygiene**: PASS (all files `<= 707` lines `<= 710` cap; 0 emojis in Python comments)
- **Tests & Coverage**: PASS (`9/9` in `test_v8_realtime_refresh_performance.py`; `92.2% >= 85.0%` total repository coverage)
