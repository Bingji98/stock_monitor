# ECC Implementation Plan: V4 Zero-Cliff Data Continuity Engine, 100%-Partition Pareto Chart & Visual Architecture README

## 1. Requirements & Forensic Root-Cause Diagnosis

### Requirement 1 — Framework-Wide Zero-Cliff Data Continuity (Eliminate All Synthetic Fallbacks & Incremental Seam Jumps)
Our full forensic audit across all 12 SQLite tables in `data/stock_monitor.db` and `src/stock_monitor/data/` uncovered **7 structural seam mechanisms** that could create artificial data cliffs or misleading signals:

1. **Destructive `INSERT OR REPLACE` Row Clobbering (`sqlite_store.py:216`)**:
   - `INSERT OR REPLACE INTO {table}` deletes existing rows before inserting. Whenever an incremental sync runs while a `T+1` or evening-settled source (`CSIndex` `pe_ttm`/`div_yield_ttm`, `EastMoney` `margin_*`, `CFFEX` `top20_long`/`top20_short`, `SSE/CFFEX` `options_daily`, or `prev_limit_up_prem_pct`) returns `NULL`/`NaN` or times out, previously persisted authoritative values are wiped out.
   - Lower-fidelity `stratified_120` breadth rows can overwrite higher-fidelity `live_all_a` or `full_all_a` rows if an incremental date window overlaps without SQL-level source-rank protection.
2. **Incremental `equity_bars.prev_close` Boundary Overwrite (`live_source.py:566-568`)**:
   - On `lmt = 4..10` incremental syncs, `prev_c.iloc[0] = float(raw_k["open"].iloc[0])` overwrote `prev_close` on the first day of every incremental window (`T - lmt + 1`) with that day's `open`, corrupting single-day return checks on seam dates (`2026-12-03`, `2026-12-04`).
3. **All-A Universe Seam Between `full_all_a` (`5,206`) and `live_all_a` (`5,573`) (`live_breadth_backfill.py:44-61, 204-263`)**:
   - `_build_all_a_candidate_qq_codes()` scans both legacy Beijing Stock Exchange codes (`430xxx`, `83xxxx`, `87xxxx`) and migrated `920xxx` codes; Tencent `qt.gtimg.cn` returns active quotes for both aliases, double-counting ~265+ BSE stocks in `live_all_a` (`total_count: 5206 -> 5573`) and skewing quantile cutoffs (`k5`, `k10`, `kb50`).
4. **Unshrunk 120-Stock Incremental `NH-NL` Whipsaw & Missing Live `prev_limit_up_prem_pct` (`live_margin_sync.py:338-365`)**:
   - Adding 100% of a noisy 120-stock large-cap sample `d_nh60` / `d_nh250` onto `prior_full` caused `nh60_nl60_pct` to jump `+9.17%` on a 3,882-stock down day (`2026-12-07`) and drop `-7.50%` on a 5,230-stock rally day (`2026-12-08`), while `prev_limit_up_prem_pct` fell to `NaN` on incremental syncs.
5. **Option Source Inhomogeneity (`510300.SH` `oi_pcr` `0.858 -> 0.648`) & Disabled `588000.SH` Incremental Backfill (`live_options_backfill.py:456`, `live_derivatives_sync.py:196, 682-689`)**:
   - `if len(have_588) < 30 and missing_588:` permanently disabled `588000.SH` daily option K-line backfill once the DB had `>= 30` rows, leaving `588000.SH` missing `2026-12-08`.
   - `_fetch_sse_options_live` queried only 1 front expiry (`_active_option_yymm()`) and unconditionally overwrote settled CFFEX `IO` (`510300.SH`) all-expiry `oi_pcr` (`0.858`) on `latest_date` with front-month SSE `510300` ETF option `oi_pcr` (`0.648`).
6. **Hardcoded Synthetic Magic-Number Fallbacks (`live_source.py`, `live_breadth_backfill.py`, `live_derivatives_sync.py`)**:
   - `div_yield_est` (`3.60..6.8` / `5.05`), `live_all_a_pe = 16.5`, `fallback_mv = 3.95e10` / `5.5e13`, and futures `oi.fillna(180000.0)` / `fillna(120000.0)` create step discontinuities whenever an upstream endpoint lags by 1 session.
7. **Post-Midnight Offshore/FX `T+1` Date Leak (`provider.py:36-47`)**:
   - After `00:00 CST`, `A50` (`SGX`) and `USDCNH` (`FX24`) emit tomorrow's calendar date (`2026-12-09`) while SSE `as_of_date` is `2026-12-08`. `MarketDataProvider` must enforce an automatic `effective_as_of_ts` ceiling across all readers even when `as_of_date=None`.

### Requirement 2 — Complete 100%-Partition Pareto Turnover Concentration (`前5%`, `前10%`, `10%-50%`, `后50%长尾`)
- Replace `#pareto-conc-chart` and `M1.07` curve set (`前1% / 前5% / 前10% / 后50%`) with the complete cross-sectional partition:
  - **`前5%核心(~260只)`** (`top5_conc_pct`, nested inside `前10%`)
  - **`前10%头部(~520只)`** (`top10_conc_pct`)
  - **`10%-50%中坚(~2080只)`** (`mid10_50_conc_pct = 100.0 - top10_conc_pct - bottom50_conc_pct`)
  - **`后50%长尾(~2600只)`** (`bottom50_conc_pct`)
  - Plus bottom sub-pane **`40D个股相关性ρ`** (`pairwise_corr`).
- Mathematical conservation law on every active date:
  $$\text{Top }10\% + \text{Mid }(10\%\text{–}50\%) + \text{Bottom }50\% \equiv 100.00\%$$
- Strict head-to-tail legend order: `全部` → `前5%` → `前10%` → `10%-50%` → `后50%长尾` → `40D个股相关性ρ`.

### Requirement 3 — Institutional-Grade Visual `README.md` & `README.en.md` Redesign
- Author 3 crisp, dark-terminal custom SVG diagrams in `docs/assets/` (`architecture-overview.svg`, `zero-cliff-continuity.svg`, `barbell-quant-edge.svg`) + Mermaid flowcharts.
- Rewrite `README.md` and `README.en.md` (and sync `docs/architecture.md`) to showcase:
  1. **Framework Architecture & Strict Layer Boundaries** (visualizing inward dependencies, module responsibilities, and zero-legacy cleanliness).
  2. **Framework Engineering Advantages** (Zero-Cliff Data Continuity Engine, Non-Destructive SQLite WAL Storage, UTC Causal Alignment, 60fps Zero-Dependency Two-Stage SVG Engine).
  3. **Quantitative Indicator Advantages** (side-by-side table contrasting naive retail traps vs. `stock_monitor` institutional formulations across all 6 modules).

---

## 2. User Journeys & Testable Guarantees (for `ecc:tdd-workflow`)

1. **Journey 1 (Non-Destructive Storage & Fidelity Protection)**: As a quant operator running frequent intraday/post-close incremental syncs, I want `NaN`/`NULL` fields from lagging `T+1` feeds or `stratified_120` runs to never overwrite existing `pe_ttm`, `div_yield_ttm`, `top20_long`, `ivix`, `prev_limit_up_prem_pct`, or `full_all_a` rows in SQLite.
2. **Journey 2 (Zero-Cliff Valuation, Equity `prev_close`, & Universe Continuity)**: As a user analyzing daily regime shifts, I want `T+0` price vs `T+1` fundamental/valuation series, incremental `equity_bars.prev_close`, BSE alias deduplication, shrunk direction-consistent `live_all_a` breadth deltas, live `prev_limit_up_prem_pct` from stored `T-1` limit-up rosters, homogeneous CFFEX `IO`/`MO` + Sina `588000` option surfaces, and post-midnight `as_of_date` clipping to have zero artificial cliffs.
3. **Journey 3 (100%-Partition Pareto Concentration Chart)**: As a user inspecting `#pareto-conc-chart`, I want the exact 4 curves (`前5%`, `前10%`, `10%-50%`, `后50%长尾`) in head-to-tail order where `前10% + 10%-50% + 后50% == 100%`, with `前1%` completely removed and 2D per-curve hover snapping preserved.
4. **Journey 4 (Visual Architecture Documentation Integrity)**: As a developer or researcher opening the GitHub repository, I want `README.md` and `README.en.md` to render valid embedded `docs/assets/*.svg` architecture/pipeline/indicator diagrams, clear module boundary maps, and accurate Schema `v16` specifications.

---

## 3. Architecture & File-Level Implementation Blueprint

All files in `src/stock_monitor/` strictly respect the **`<= 710` lines** hard cap, zero `.bfill()` in `data/` & `operators/`, zero `innerHTML` in JS, and zero emojis in Python `#` comments.

### Phase A: Framework Layer (`data/continuity.py`, `data/sqlite_store.py`, `data/provider.py`)
1. **`src/stock_monitor/data/continuity.py` (NEW, ~220 lines)**:
   - `scale_lagging_valuation_tail(dates, closes, fresh_vals, stored_vals, *, inverse_price, anchor_close_lookup=None) -> np.ndarray | None`
   - `stitch_incremental_equity_prev_close(raw_k, prior_close, prior_date, existing_prev_map=None) -> pd.Series`
   - `deduplicate_active_all_a_snapshot(snap_a: pd.DataFrame) -> pd.DataFrame` (filters `close > 0 & amount > 0`, removes legacy `430/83/87` BSE duplicate aliases when `920xxx` exists or normalizes duplicate security names on BSE)
   - `anchor_incremental_breadth_delta(prior_val, sample_delta, net_adv_ratio, *, shrink, lo, hi) -> float`
   - `carry_forward_positive_series(raw_s: pd.Series, stored_s: pd.Series | None = None) -> pd.Series`
   - `compute_prev_limit_up_premium_from_roster(snap_a: pd.DataFrame, prev_zt_codes: Sequence[str]) -> float | None`
2. **`src/stock_monitor/data/sqlite_store.py`**:
   - Add `_TABLE_PK_COLS` and `_COALESCE_NULLABLE_COLS` registry + `_upsert_df` using `ON CONFLICT (...) DO UPDATE SET` with `COALESCE(excluded.col, {table}.col)` and `market_breadth_daily` `breadth_source` fidelity-rank monotonic guard (`full_all_a [3] >= live_all_a [2] >= stratified_120 [1]`).
   - Add `mid10_50_conc_pct REAL` column to `market_breadth_daily` DDL + idempotent `ALTER TABLE` migration & automatic `100 - top10 - bottom50` backfill on `init_schema()`.
   - Add `daily_limit_up_roster` table + `upsert_limit_up_roster` / `read_prev_limit_up_roster` and `get_equity_continuity_map` (returning latest `(trade_date, close, adj_factor, bar_count)` + boundary `prev_close` lookup).
3. **`src/stock_monitor/data/provider.py`**:
   - Resolve `effective_as_of_ts` (explicit `as_of_ts` or latest SSE date from `market_breadth_daily` / `000300.SH`), clipping all macro/offshore/futures/options/margin reads to `<= effective_as_of_ts`.
   - Delegate `000922.CSI` / `H00922.CSI` tail scaling to `continuity.scale_lagging_valuation_tail`.

### Phase B: Ingestion Mixins (`live_source.py`, `live_breadth_backfill.py`, `live_margin_sync.py`, `live_derivatives_sync.py`, `live_options_backfill.py`)
1. **`live_breadth_backfill.py`**:
   - Apply `deduplicate_active_all_a_snapshot(snap_a)` in `_fetch_all_a_realtime_snapshot` / `_compute_live_cross_section`.
   - Compute `mid10_50_conc_pct = round(max(0.0, 100.0 - top10_pct - bot50_pct), 2)` and return `zt_codes` (`sorted(active_snap.loc[is_zt & (~is_st), "code"].astype(str).tolist())`), removing synthetic `div_yield_est` and `16.5` PE fallback when empty (`median_pe: None`).
   - In `backfill_full_market_breadth`: compute `mid10_50_conc_pct` across all historical sessions and persist the latest session's `zt_codes` into `daily_limit_up_roster`.
2. **`live_source.py`**:
   - Use `scale_lagging_valuation_tail` for `pe_ttm`, `div_yield_ttm`, and stored `free_float_mv` fallback (no `16.5`, `3.95e10`, `5.5e13` cliffs).
   - Use `get_equity_continuity_map` + `stitch_incremental_equity_prev_close` in `_pull_equity`, auto-upgrading `sym_lmt` to `lookback_bars` if stored `bar_count < 260`.
   - Persist `live_metrics["zt_codes"]` for `latest_date` into `store.upsert_limit_up_roster` and compute `live_metrics["prev_limit_up_prem_pct"]` via `store.read_prev_limit_up_roster(latest_date)`.
3. **`live_margin_sync.py`**:
   - Include `"mid10_50_conc_pct"` in `pareto_cols`, populate `prev_limit_up_prem_pct` from `live_metrics`, and replace raw unshrunk `d_nh60`/`d_nh250`/`d_ma*` additions with `anchor_incremental_breadth_delta(...)`.
4. **`live_derivatives_sync.py` & `live_options_backfill.py`**:
   - Replace `.fillna(180000.0)` and `.fillna(120000.0)` with `carry_forward_positive_series` anchored on `existing_fut`.
   - Query all 4 listed SSE option expiry months (`_listed_sse_option_yymms()`) in `_fetch_sse_options_live`, accept `adj_flag in ("", "M", "A", "B")` (preferring `"M"` when present), keep settled CFFEX `IO`/`MO` authoritative for `510300.SH` and `000852.SH`, and remove `len(have_588) < 30` in `live_options_backfill.py` so `588000.SH` backfills any missing recent trading days automatically.

### Phase C: 100%-Partition Pareto Concentration Pipeline & UI (`Schema v16`)
1. **`domain/signals.py`**: Bump `SNAPSHOT_SCHEMA_VERSION = 16`.
2. **`factors/liquidity_pipeline.py` & `data/sources/demo_source.py`**:
   - Compute `mid10_50_conc_pct` (`100.0 - top10 - bottom50` when `mid10_50_conc_pct` is absent/null and both endpoints exist) and expose `mid10_50_conc_pct` in `turnover_summary.history` & `turnover_summary.concentration` (removing `top1_conc_pct` from `turnover_summary` chart contract).
3. **`modules/broad_market.py`, `domain/trace_spec.py`, `catalog/entries_m1.py`**:
   - Update `M1.07` sub-series, extra telemetry, and bilingual catalog documentation to `前5% / 前10% / 10%-50%中坚 / 后50%长尾` (`Top 5% / Top 10% / 10%–50% Mid-Tier / Bottom 50% Tail`) + `40D个股相关性ρ`.
4. **`web/static/js/charts/concentration_chart.js`, `web/static/js/i18n.js`, `web/static/index.html`**:
   - Render exact 4 Pareto share traces in head-to-tail order:
     1. `top5` (`前5%核心(~260只)` / `Top 5% (~260)`, `#38bdf8`)
     2. `top10` (`前10%头部(~520只)` / `Top 10% (~520)`, `#a78bfa`)
     3. `mid10_50` (`10%-50%中坚(~2080只)` / `10%–50% Mid (~2080)`, `#fb7185`)
     4. `bot50` (`后50%长尾(~2600只)` / `Bottom 50% (~2600)`, `#10b981`)
     + bottom pane `corr` (`40D个股相关性ρ` / `40D Corr ρ`, `#f59e0b`).

### Phase D: Custom SVG Architecture Diagrams & Editorial `README.md` / `README.en.md`
1. Create `docs/assets/architecture-overview.svg`, `docs/assets/zero-cliff-continuity.svg`, and `docs/assets/barbell-quant-edge.svg` (validated XML SVGs with rich typography, clear visual hierarchy, and GitHub-compatible rendering).
2. Rewrite `README.md`, `README.en.md`, and update `docs/architecture.md` to `Schema v16`.

### Phase E: Live SQLite Repair, Coverage Gate (`>= 85%`) & ECC Code-Review Loop
1. Repair `data/stock_monitor.db`:
   - Fix seam-corrupted `equity_bars.prev_close` rows (`prev_close = prior raw close` adjusted for splits where `prev_close == open` on seam dates),
   - Populate `mid10_50_conc_pct` across all 869 `market_breadth_daily` sessions,
   - Re-sync/repair `2026-12-07` & `2026-12-08` `market_breadth_daily` (`total_count`, `nh60_nl60_pct`, `nh250_nl250_pct`, `prev_limit_up_prem_pct`) and `options_daily` (`510300.SH` homogeneous CFFEX `IO` `oi_pcr` & `588000.SH` `2026-12-08` surface), and recompute `Schema v16` `live` snapshot.
2. Run full test suite + `scripts/check_coverage.py` (`>= 85%`) + `node --check` on all JS files.
3. Run `ecc:code-review` loop via `code-reviewer` subagent until `APPROVE` with **0 actionable findings**, write `.claude/tdd/...` and `.claude/reviews/local-review.md`.

---

## 4. Risks & Mitigations
- **Risk**: Existing unit tests (`test_liquidity_concentration_charts.py`, `test_curve_hover_tooltip.py`) assert the old `top1` legend pill on `#pareto-conc-chart`.
  - **Mitigation**: Update those test assertions cleanly to enforce the new 4-curve 100%-partition spec (`top5`, `top10`, `mid10_50`, `bot50`, `corr`) with zero legacy compatibility cruft.
- **Risk**: `SQLiteStore._upsert_df` `ON CONFLICT` must respect each table's exact composite primary key and preserve intentional updates (e.g., live quote updates to `close`/`amount`) while protecting nullable enrichment columns from `NULL` clobbering.
  - **Mitigation**: Explicitly map every table in `_ALLOWED_TABLES` to its exact primary-key tuple and separate `NOT NULL` core columns (always updated, subject to `breadth_source` rank on `market_breadth_daily`) from nullable enrichment columns (`COALESCE(excluded.col, {table}.col)`).
