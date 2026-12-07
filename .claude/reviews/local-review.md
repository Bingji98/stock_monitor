# ECC Code Review — V3 Full-Project Architecture & 51-Indicator Audit

**Date**: 2026-12-07
**Verdict**: `APPROVE` (Iteration 2 — 0 CRITICAL, 0 HIGH, 0 MEDIUM, 0 LOW remaining)
**Coverage**: `92.0% >= 85.0%` (`6435 / 6998` executable lines across 33 test modules)

## Summary of Loop Iterations

### Iteration 1 -> Fixed in Full
1. **[CRITICAL] Incremental Equity `adj_factor` Preservation**: `SQLiteStore.get_latest_equity_adj_map` updated to return per-symbol latest `(trade_date_str, adj_factor)` via `GROUP BY symbol` + `MAX(trade_date) <= ?`, matching `LiveMarketSource.sync_all` unpacking; `sanitize_for_json` moved to `domain/signals.py`.
2. **[HIGH 1] `_vectorized_crowding_score` Parity**: Aligned 1:1 with `score_crowding_regime_0_100` breakpoints (`<=15`, `15..78` by 20D trend, `78..88`, `>88`).
3. **[HIGH 2] Roll-Safe Futures Guards**: `compute_roll_safe_futures_returns` & `compute_roll_adjusted_futures_close` mask non-positive placeholder prices to `NaN`, compute Pandas 3.0+ missing-bar-safe returns, and guard nullable `front_contract` transitions.
4. **[MEDIUM 1] Pure `CockpitService` Layering**: Removed all `stock_monitor.data.*` and `stock_monitor.engine.runner` imports from `web/app.py` and `cli.py`, routing catalog, demo-seed, status, sync, and breadth-backfill through `CockpitService`.
5. **[MEDIUM 2] 51-Item `IndicatorMeta` Parity**: Reconciled `INDICATOR_META_BY_ID` 1:1 with `INDICATORS_CATALOG` and `UNIT_REGISTRY` across all 44 core indicators, 5 checklist rules, and 2 M6 synthesis items.
6. **[MEDIUM 3] Config Threshold Wiring**: Propagated `cfg=cfg` across all 47 indicator reading builders in `modules/*.py`, wired `atr_w` & `win_pct` in `factors/equity_pipeline.py`, and wired `micro_cap_crowded` in `factors/liquidity_pipeline.py`.
7. **[MEDIUM 4] Derivatives Sync & `M5.33` `TL` Roll Adjustment**: Deduplicated `trade_date` before indexing dated futures frames, stored `0.0`/`far_dte=0` for unobserved commodity far contracts (`NOT NULL` safe), added `logger.debug` telemetry, and applied `compute_roll_adjusted_futures_close` to `M5.33` `TL`.
8. **[LOW] Empty K-Line Guards & Catalog Copy**: Guarded empty `sh_k`/`sz_k` fallback in `live_source.py`, removed dead `scale` variable in `data/provider.py`, aligned `M3.18`/`M3.22` signal thresholds in `catalog/entries_m3.py`, and locked all contracts in `tests/unit/test_v3_full_project_audit_contracts.py`.

### Iteration 2 -> Approved
- Zero actionable issues remaining across `CRITICAL`, `HIGH`, `MEDIUM`, and `LOW` severities.
