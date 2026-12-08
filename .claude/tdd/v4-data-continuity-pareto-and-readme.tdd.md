# TDD Evidence Report: V4 Zero-Cliff Data Continuity Engine, 100%-Partition Pareto Chart & Visual README

## 1. Source Plan
- Plan file: [`.claude/plans/v4-data-continuity-pareto-and-readme.plan.md`](../plans/v4-data-continuity-pareto-and-readme.plan.md)

## 2. User Journeys Verified
1. **Journey 1 — Non-Destructive SQLite Upserts & Fidelity Monotonicity**: Incremental syncs returning `NULL`/`NaN` on lagging `T+1` columns (`pe_ttm`, `div_yield_ttm`, `top20_long`, `top20_short`, `seat_obs_date`, `volume_pcr`, `oi_pcr`, `skew_25d`, `prev_limit_up_prem_pct`) never erase stored non-null values; lower-rank `stratified_120` rows never downgrade `full_all_a` or `live_all_a` cross-sectional metrics while still merging `T+1` margin enrichments.
2. **Journey 2 — Framework-Wide Zero-Cliff Continuity (`DataContinuityEngine`)**:
   - Causal price-ratio scaling bridges `T+0` index closes against `T+1` official `CSIndex` `pe_ttm` / `div_yield_ttm` and stored `free_float_mv` with zero hardcoded fallback cliffs.
   - Incremental `equity_bars` window stitching preserves true `prev_close` from stored SQLite closes instead of overwriting seam bars with `open`, and auto-expands `lmt` when stored warmup `< 260` bars.
   - Active All-A snapshot deduplication merges pre-migration BSE `43/83/87` ticker aliases into migrated `920xxx` tickers and filters zero-turnover tickers.
   - Empirical-Bayes directional shrinkage prevents 120-stock sample `NH-NL` deltas from whipsawing against full-market `adv_count - dec_count` direction; `daily_limit_up_roster` computes next-day `prev_limit_up_prem_pct` in `O(1)`.
   - `MarketDataProvider.effective_as_of_ts` clips post-midnight `T+1` offshore bars (`SGX A50`, `FX24 USDCNH`) even when `as_of_date=None`.
   - `588000.SH` backfills missing incremental option dates regardless of existing row count (`len(have_588) < 30` cap removed), and settled CFFEX `IO`/`MO` (`510300.SH` / `000852.SH`) option PCR is never clobbered by front-month ETF PCR.
3. **Journey 3 — Complete 100%-Partition Pareto Concentration (`Schema v16`)**: `#pareto-conc-chart` and `M1.07` render exact head-to-tail curves `前5%` (`top5`), `前10%` (`top10`), `10%-50%` (`mid10_50`), and `后50%长尾` (`bot50`) + `40D个股相关性ρ` (`corr`) where `Top 10% + 10%-50% + Bottom 50% == 100.0%`, with `前1%` completely removed and 2D per-curve hover snapping verified in Node ESM.
4. **Journey 4 — Visual SVG Architecture Showcase**: `docs/assets/architecture-overview.svg`, `docs/assets/zero-cliff-continuity.svg`, and `docs/assets/barbell-quant-edge.svg` parse as valid XML SVGs and are embedded in redesigned `README.md` and `README.en.md` alongside Mermaid pipelines and framework/indicator advantage matrices.

## 3. RED → GREEN Task Execution Evidence

- **RED Validation Command**:
  `.venv/bin/pytest tests/unit/test_v4_data_continuity_and_pareto_partition.py -v --tb=short`
  - **RED Output Excerpt**:
    `collected 7 items — tests/unit/test_v4_data_continuity_and_pareto_partition.py FFFFFFF (7 failed in 0.38s)`
    Confirmed deterministic failures across `INSERT OR REPLACE` `pe_ttm=None` wipe, missing `mid10_50_conc_pct`, missing `stock_monitor.data.continuity`, missing `effective_as_of_ts`, blocked `588000.SH` backfill (`called_588_dates == []`), `SNAPSHOT_SCHEMA_VERSION == 15 < 16`, and missing `docs/assets/*.svg`.
- **GREEN & Full-Suite Coverage Command**:
  `.venv/bin/python scripts/check_coverage.py`
  - **GREEN Output Excerpt**:
    `TOTAL 7274 stmts, 6692 covered -> 92.0%`
    `PASS: Coverage 92.0% >= 85.0%`

## 4. Test Specification Matrix

| # | What is guaranteed | Test file / function | Type | Result | Evidence |
|---|--------------------|----------------------|------|--------|----------|
| 1 | Partial `NaN` incremental upserts preserve stored `pe_ttm`, `div_yield_ttm`, `top20_long/short`, `seat_obs_date`, and option PCR/Skew | `tests/unit/test_v4_data_continuity_and_pareto_partition.py::test_sqlite_non_destructive_upsert_preserves_nullable_enrichment_columns` | unit/db | PASS | `pytest` + `check_coverage.py` |
| 2 | `stratified_120` never downgrades `full_all_a` cross-sectional breadth while still merging `T+1` margin enrichments | `tests/unit/test_v4_data_continuity_and_pareto_partition.py::test_sqlite_breadth_source_fidelity_rank_monotonicity` | unit/db | PASS | `pytest` + `check_coverage.py` |
| 3 | Incremental `prev_close` seam stitching, BSE `920xxx` alias deduplication, directional `NH-NL` shrinkage, and `O(1)` limit-up roster premium | `tests/unit/test_v4_data_continuity_and_pareto_partition.py::test_data_continuity_engine_equity_prev_close_bse_dedup_and_shrunk_breadth` | unit | PASS | `pytest` + `check_coverage.py` |
| 4 | Post-midnight `T+1` offshore bars (`A50`) are clipped to SSE `effective_as_of_ts` even when `as_of_date=None` | `tests/unit/test_v4_data_continuity_and_pareto_partition.py::test_provider_clips_post_midnight_t_plus_1_offshore_bars_even_when_as_of_none` | unit | PASS | `pytest` + `check_coverage.py` |
| 5 | `588000.SH` backfills missing recent sessions past 30 rows and settled CFFEX `IO` `oi_pcr` is not overwritten by front-month SSE ETF PCR | `tests/unit/test_v4_data_continuity_and_pareto_partition.py::test_options_588000_incremental_backfill_not_blocked_by_30_row_cap_and_io_homogeneity` | unit | PASS | `pytest` + `check_coverage.py` |
| 6 | `Schema v16` Pareto `Top 10% + 10%-50% + Bottom 50% == 100%` conservation and head-to-tail ES Module rendering (`前5% / 前10% / 10%-50% / 后50% / 40Dρ`, zero `前1%`) | `tests/unit/test_v4_data_continuity_and_pareto_partition.py::test_pareto_100_percent_partition_schema_v16_and_frontend_head_to_tail_curves` | integration/js | PASS | `pytest` + Node ESM |
| 7 | Custom SVG diagrams parse as valid XML and are embedded in `README.md` and `README.en.md` | `tests/unit/test_v4_data_continuity_and_pareto_partition.py::test_visual_readme_svg_diagrams_exist_valid_xml_and_referenced_bilingually` | contract | PASS | `pytest` |

## 5. Coverage & Architectural Gates
- Total package line coverage: **`92.0%`** (gate `>= 85.0%`).
- Zero files `> 710` lines across `src/stock_monitor/`.
- Zero `ALTER TABLE` legacy shims in `sqlite_store.py`, zero `.bfill()` in `data/` & `operators/`, zero `innerHTML` in frontend JS.
