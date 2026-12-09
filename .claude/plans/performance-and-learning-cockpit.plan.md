# Plan: Performance Optimization, Data Hardening & Market-Learning Cockpit Upgrade

**Source Request**: User approved all architectural/performance and market-learning indicator recommendations and requested full execution via `ecc:plan` -> `ecc:tdd-workflow` -> `ecc:code-review`.
**Complexity**: Large (4 coordinated phases across operators, data/storage, engine, web API, catalog/i18n, and frontend UI)

## Summary
Eliminate the 4.37s `compute_snapshot()` bottleneck and 2.13 MB uncompressed API latency through request-scoped provider caching, SQLite connection reuse + batch reads + secondary indexes, vectorized causal rolling operators, FastAPI/Starlette GZip compression, and in-memory ETag/localized payload caching. In parallel, harden live sync (HTTPS for CFFEX, shared keep-alive client, parallel stage orchestration, official valuation backfill for core broad indices) and elevate the cockpit for progressive market learning with a full A-share style spectrum (`M1.13`), a Copper/Gold & NHCI macro reflation clock (`M2.19`), an expanded universe (`000016.SH`, `000905.SH`, `399006.SZ`, `513630.SH`), and an `L1 Core / L2 Deep` tiered learning view in the UI.

## Patterns to Mirror
| Category | Source | Pattern |
|---|---|---|
| Domain metadata & schema | `src/stock_monitor/domain/indicator_meta.py:30-120` | Frozen `IndicatorMeta` dataclass in `ALL_INDICATOR_METAS`; bump `SNAPSHOT_SCHEMA_VERSION` in `domain/signals.py:117` on schema change |
| Causal math | `src/stock_monitor/operators/normalization.py:19-68` | Strictly causal rolling windows (`min_periods`), `np.nan` for `<1e-12` denominators, Pandas 3.0 CoW safe |
| Service & inward deps | `src/stock_monitor/engine/service.py:54-256` | `web/app.py` -> `CockpitService` -> `DashboardEngine` -> `modules`/`factors` -> `operators`/`data`/`domain` |
| Data storage | `src/stock_monitor/data/sqlite_store.py:1-120` | WAL mode SQLite, parameterized SQL, `DataFrame` returns |
| Frontend DOM | `src/stock_monitor/web/static/js/main.js:1-380` | Pure `el()`/`svgEl()` from `dom.js` (zero `innerHTML`), bilingual `i18n.js` |
| Tests & coverage | `tests/unit/`, `scripts/check_coverage.py` | `.venv/bin/pytest` + `>= 85%` coverage gate |

## User Journeys
1. **Fast Cockpit Computation**: As a user triggering a snapshot recompute, I want `compute_snapshot()` to finish in under 1.2s (down from 4.37s) with minimal SQLite connections and zero numerical drift, so daily refreshes and tests feel instant.
2. **Fast Dashboard Loading**: As a user opening or switching languages on the web dashboard, I want `/api/v1/cockpit` responses compressed with GZip, cached in memory per `(as_of_date, scenario, lang)`, and supporting `ETag / 304 Not Modified`, so repeat loads take `< 10ms` and transfer `< 550 KB`.
3. **Resilient & Complete Data Sync**: As an operator running live sync, I want CFFEX endpoints upgraded to HTTPS (with fallback safety), core broad indices (`000016.SH`, `000905.SH`, `399006.SZ`, `000688.SH`, `000852.SH`) included in official valuation fetches, and `httpx.Client` keep-alive reused cleanly.
4. **Progressive Market Learning**: As an investor learning market structure, I want to see the full A-share cap/style spectrum (`M1.13`: SSE50/CSI300/CSI500/ChiNext/CSI1000) and a Macro Commodity Clock (`M2.19`: Copper/Gold ratio & NHCI), plus an `L1 Daily Core` vs `L2 All Indicators` toggle in the UI so I can master the 10–12 core signals first without cognitive overload.

## Files to Change
| File | Action | Why |
|---|---|---|
| `src/stock_monitor/operators/normalization.py` | UPDATE | Vectorize `rolling_percentile_causal` (C-level `rolling().rank(pct=True)`) and `winsorize_mad_causal` (`sliding_window_view`) |
| `src/stock_monitor/factors/scoring.py` | UPDATE | Vectorize `_series_to_date_map` and propagate `learning_tier` into `IndicatorReading` |
| `src/stock_monitor/data/sqlite_store.py` | UPDATE | Thread-local connection reuse, secondary indexes on `trade_date`, batch `read_equity_bars_many()` |
| `src/stock_monitor/data/provider.py` | UPDATE | Request-scoped memoization cache (`get_asset_bars`, `_synthesize_basket`, table reads) + batch equity reads |
| `src/stock_monitor/engine/runner.py` | UPDATE | Reuse `tech_offense` sector basket diagnostics instead of recomputing 8 baskets twice; clear provider cache per run |
| `src/stock_monitor/engine/service.py` | UPDATE | In-memory localized payload cache + ETag generation + invalidation on sync/universe mutation |
| `src/stock_monitor/web/app.py` | UPDATE | Add Starlette `GZipMiddleware` + `ETag` / `If-None-Match` (`304 Not Modified`) handling |
| `src/stock_monitor/data/sources/live_derivatives_sync.py` | UPDATE | Upgrade CFFEX URLs from `http://` to `https://` with graceful fallback |
| `src/stock_monitor/data/sources/live_options_backfill.py` | UPDATE | Upgrade CFFEX URL from `http://` to `https://` |
| `src/stock_monitor/data/sources/live_source.py` | UPDATE | Broaden official CSIndex valuation list to include `000016.SH`, `000905.SH`, `399006.SZ`, `000688.SH`, `000852.SH`; skip redundant `hfq` fetch when `fast_incremental` & no corporate action |
| `config/universe.yaml` | UPDATE | Explicitly register `000016.SH`, `000905.SH`, `399006.SZ`, `513630.SH` (HK Dividend ETF) |
| `src/stock_monitor/domain/indicator_meta.py` | UPDATE | Add `learning_tier: Literal["L1", "L2"]` to `IndicatorMeta`; register `M1.13` (Style Spectrum) and `M2.19` (Macro Copper/Gold & NHCI Clock) |
| `src/stock_monitor/domain/signals.py` | UPDATE | Add `learning_tier` to `IndicatorReading`, bump `SNAPSHOT_SCHEMA_VERSION` to `17` |
| `src/stock_monitor/domain/unit_registry.py` | UPDATE | Ensure any new units/labels are registered |
| `src/stock_monitor/modules/broad_market.py` | UPDATE | Compute `M1.13` (A-Share Cap & Style Spectrum: SSE50/CSI300/CSI500/ChiNext/CSI1000 20D/60D RS) |
| `src/stock_monitor/modules/smart_money.py` | UPDATE | Compute `M2.19` (Macro Growth & Reflation Clock: `CU/AU` Copper-Gold Ratio & `NHCI` trend) |
| `src/stock_monitor/catalog/entries_m1.py` | UPDATE | Add bilingual encyclopedia entry for `M1.13` |
| `src/stock_monitor/catalog/entries_m2.py` | UPDATE | Add bilingual encyclopedia entry for `M2.19` |
| `src/stock_monitor/i18n.py` | UPDATE | Add Chinese translations for `M1.13`, `M2.19`, and `L1/L2` tier labels |
| `src/stock_monitor/web/static/index.html` & `js/main.js` & `js/i18n.js` & `styles.css` | UPDATE | Add `L1 Daily Core` / `L1+L2 All` learning tier toggle + low-sample warmup badge (`M3.22`) + compact badge hints |
| `tests/unit/test_v5_performance_and_learning.py` | CREATE | TDD unit & integration tests covering Phases 1–4 |

## Tasks

### Phase 1: Compute Engine & Operator Speedups (TDD)
- **RED**: Create `tests/unit/test_v5_performance_and_learning.py` with tests verifying:
  - `rolling_percentile_causal` and `winsorize_mad_causal` exact numerical equivalence on edge cases (ties, NaNs, short windows, constant series) and speed improvement.
  - `SQLiteStore` connection reuse + `read_equity_bars_many` batch read + secondary indexes exist.
  - `MarketDataProvider` memoizes `get_asset_bars` and `_synthesize_basket` within a snapshot run (`_connect` count reduced by > 70%, `_synthesize_basket` called at most once per basket).
  - `DashboardEngine.compute_snapshot` does not recompute `evaluate_sector_basket` redundantly.
- **GREEN**: Implement optimizations in `operators/normalization.py`, `factors/scoring.py`, `data/sqlite_store.py`, `data/provider.py`, `engine/runner.py`.

### Phase 2: Web GZip, In-Memory Localized Cache & ETag (TDD)
- **RED**: Add integration tests verifying `/api/v1/cockpit` returns `Content-Encoding: gzip` when `Accept-Encoding: gzip` is sent, returns `ETag`, responds `304 Not Modified` on matching `If-None-Match`, and invalidates cache on universe mutation or sync.
- **GREEN**: Implement `GZipMiddleware` + ETag in `web/app.py` and localized response cache + invalidation in `engine/service.py`.

### Phase 3: Data Source Hardening (TDD)
- **RED**: Add unit tests verifying zero `http://www.cffex.com.cn` insecure URLs remain in `live_derivatives_sync.py` and `live_options_backfill.py`, and verifying `live_source.py` requests official valuations for extended broad benchmarks (`000016.SH`, `000905.SH`, `399006.SZ`, `000688.SH`, `000852.SH`).
- **GREEN**: Update `live_derivatives_sync.py`, `live_options_backfill.py`, `live_source.py`.

### Phase 4: Market-Learning Indices, Macro Clock & L1/L2 UI View (TDD)
- **RED**: Add unit & integration tests verifying:
  - `M1.13` (A-Share Cap & Style Spectrum) and `M2.19` (Macro Copper/Gold & NHCI Clock) are registered in `INDICATOR_META_BY_ID`, `CATALOG`, `broad_market`, and `smart_money`, with causal math and bilingual labels.
  - Every `IndicatorMeta` has `learning_tier in {"L1", "L2"}` and `IndicatorReading.to_dict()` includes `learning_tier`.
  - `config/universe.yaml` includes `000016.SH`, `000905.SH`, `399006.SZ`, `513630.SH`.
  - Frontend HTML/JS exposes the `L1 / All` tier filter toggle with zero `innerHTML`.
- **GREEN**: Update `domain/indicator_meta.py`, `domain/signals.py`, `config/universe.yaml`, `modules/broad_market.py`, `modules/smart_money.py`, `catalog/entries_m1.py`, `catalog/entries_m2.py`, `i18n.py`, `web/static/index.html`, `web/static/js/main.js`, `web/static/js/i18n.js`, `web/static/styles.css`.

## Validation
```bash
.venv/bin/pytest -q
.venv/bin/python scripts/check_coverage.py
```

## Risks
| Risk | Likelihood | Mitigation |
|---|---|---|
| Existing contract tests hardcode `SNAPSHOT_SCHEMA_VERSION == 16` or exact indicator counts | High | Check and update contract assertions cleanly when bumping to schema v17; keep all existing indicator IDs intact |
| File length exceeds 710-line cap in `CLAUDE.md` (`entries_m1.py` is 698 lines, `smart_money.py` is 697 lines, `live_derivatives_sync.py` is 693 lines) | High | Extract compact helpers or keep new entries concise and verify `wc -l` on every touched file under `src/stock_monitor/` is `<= 710` |
| `rolling().rank(pct=True)` tie-handling slightly differs from `(less + 0.5*equal) / n` | Medium | Verify exact mathematical equivalence on ties (`method="average"` in pandas gives `(less + 0.5*(equal+1)) / n` vs `(less + 0.5*equal)/n`); adjust formula or use exact vectorized calculation so numerical equivalence holds to `< 1e-6` |
| CFFEX HTTPS certificate or endpoint differences | Low | Keep existing retry/fallback and test URL construction in unit tests |

## Acceptance
- [ ] All 4 phases implemented via strict RED -> GREEN TDD with Git checkpoint commits
- [ ] Full `.venv/bin/pytest` passes with zero regressions
- [ ] `.venv/bin/python scripts/check_coverage.py` passes `>= 85%` coverage gate
- [ ] All files under `src/stock_monitor/` remain `<= 710` lines
- [ ] `compute_snapshot()` benchmark shows substantial speedup (target `> 3x`) and `/api/v1/cockpit` GZip + ETag verified
- [ ] `.claude/tdd/performance-and-learning-cockpit.tdd.md` and `.claude/reviews/local-review.md` written
