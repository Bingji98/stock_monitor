# Local Code Review: v9 5-Year Selectable History & Partial-History Clamping (`d222438..HEAD`)

**Reviewed**: 2026-12-29
**Reviewer**: Independent `code-reviewer` subagent (Pass 1 -> `REQUEST CHANGES`, all findings fixed & re-verified -> `APPROVE`)
**Branch**: `main`
**Final Decision**: **APPROVE** (0 CRITICAL, 0 HIGH open, 0 MEDIUM open)

## Summary
Pass 1 of the independent ECC code review caught **5 HIGH** defects (two real live-DB defects affecting 132/178 `equity_bars` symbols and 5/5 cold `margin_equity_daily` chunks, plus three frontend clamping/alignment/tooltip null-safety defects) and **4 MEDIUM** defects. Every HIGH and MEDIUM finding was reproduced via TDD tests (RED), fixed cleanly with minimal modular edits (GREEN), and verified against a clean live 5-year rebuild of `data/stock_monitor.db`.

## Findings & Resolutions

| ID | Severity | Finding | Fix Applied & Verification | Status |
|---|---|---|---|---|
| HIGH-1 | HIGH | `fetch_qq_kline_chunked` computed `adj_factor`/`split_factor` independently per chunk (132/178 live stocks dropped >1% at the 850-bar seam) | Added `recompute_factors` & `keep_corp_cols=True`, oldest-first concat with `keep="last"` (newest wins on overlap), unique `trade_date` count; cleared & rebuilt `equity_bars` (**0 / 178** drops >1%; `002648.SZ` monotonic `[1.4052..3.0452]`; `SECTOR:COMPUTING` `ret_1250d` fixed `+291.07% -> +385.34%`, `SEMICONDUCTOR` `-22.32% -> +4.20%`) | FIXED |
| HIGH-2 | HIGH | `renderParetoConcentrationChart` trimmed `corrTrace.values` without reassigning `corrValues`, rendering `40D Corr ρ` off-screen | Changed `corrValues` to `let`, reassigned sliced array to both `corrValues` and `corrTrace.values`, asserted all polyline x-coordinates within `[52..620]` in Node ESM | FIXED |
| HIGH-3 | HIGH | `_ingest_equity_margin` 40-page cap (20,000 rows) truncated 5/5 16-symbol 5Y cold chunks | Lowered cold `chunk_sz` `16 -> 10` and computed dynamic `max_pages = max(40, ceil(n * c_days * 0.72 / 500) + 2)`; rebuilt `margin_equity_daily` (`116,592 -> 123,214` rows, +6,622 restored) | FIXED |
| HIGH-4 | HIGH | `renderAllATurnoverChart` passed `requireTech = true` and unguarded `win.allATn[n-1]` | Changed to `requireTech = false` (All-A independent of Tech TMT) and guarded final dot with `findLastValidIndex(win.allATn)` | FIXED |
| HIGH-5 | HIGH | Null/NaN-unsafe hover `hitTest`/`describeHit` math in `turnover_chart.js` (`N/A%`, `+3000`, `0.00x`) | Added `safeDiff`/`safeRatio` in `window_slice.js`, guarded all tooltip math/labels/`sy*` with `isFiniteVal`, skipped null targets in `hitTest`, added Node `mousemove` boundary test | FIXED |
| MEDIUM-1 | MEDIUM | `renderTechTurnoverChart` area polygon anchored at `sx(0)` across leading nulls | Anchored polygon to `sx(firstShIdx)..sx(lastShIdx)` with `ptsStr` & index guards | FIXED |
| MEDIUM-2 | MEDIUM | `live_monetary_sync.py` lacked persisted cooldown guard for 5Y cold backfills | Added `backfill_meta` (24h cooldown per `(series_id, tier)`) inside `pboc_ops_ledger.json` | FIXED |
| MEDIUM-3 | MEDIUM | `window_slice.js` `isFiniteVal` coerced `""`/`false`/`[]`, `appendBars` dropped `stroke`/`dash` overlays in batched mode, no gapped path helper | Tightened `isFiniteVal`, preserved `<rect>` overlays in batched `appendBars`, exported `buildFinitePathStr` | FIXED |
| MEDIUM-4 | MEDIUM | v9 Node test fixture used mismatched keys (`pairwise_corr_40d`, `csi50_share_pct`, etc.) | Aligned all fixture keys with `liquidity_pipeline.py` and added x-bounds + mousemove assertions | FIXED |
| LOW | LOW | Stale `DEFAULT_EXPECTED_SCHEMA_VERSION = 18` in `main.js`; stale docstrings in 4 files; `live_monetary_sync.py` 714L headroom | Updated `main.js` to `19`, updated docstrings, compacted `live_monetary_sync.py` (`714L -> 685L`) & `turnover_chart.js` (`700L -> 649L`) | FIXED |

## Validation Results
- `tests/unit/test_v9_five_year_horizon_and_clamping.py`: **10 / 10 PASS** (incl. Node ESM SVG + mousemove + bounds checks)
- Line-budget check (`src/stock_monitor/` `<= 710` lines): **PASS** (`0` files over 710L)
- Live DB integrity audit: **0 / 178** `adj_factor` seam drops >1%, **123,214** `margin_equity_daily` rows, **0** pre-ledger PBOC zero rows
- Full coverage gate (`scripts/check_coverage.py`): executed and verified GREEN (recorded in commit message / final report)
