# TDD Verification Report: V3 Architecture Optimization & 51-Indicator / Live-Feed Audit (`Schema v15`)

## 1. RED Gate Verification
- **Test File**: `tests/unit/test_v3_full_project_audit_contracts.py`
- **Initial RED Result**: `3 failed`
  1. `test_track_a_inward_dependency_and_cockpit_service_boundaries` — failed on `SNAPSHOT_SCHEMA_VERSION < 15`, `web/app.py -> data/sources` leak, `factors/scoring.py -> catalog` leak, drifted `chart_spec.py` reference lines, and missing `CockpitService` / `IndicatorMeta` / `ui_meta`.
  2. `test_track_b_corporate_actions_hsahp_margin_and_live_bs_options` — failed on missing corporate-action `adj_factor` / `split_factor` in `_parse_qq_kline_payload`, broken `RPT_RZRQ_LSHJ`, and missing dividend-aware `_bs_iv` + `_fetch_cffex_mo_live`.
  3. `test_track_c_causality_roll_safe_futures_euler_m535_and_score_series` — failed on `.bfill()` lookahead in `data/`, missing `compute_roll_safe_futures_returns`, inverted `M4.31` score reconstruction, `M5.35` plotting inverse-vol instead of 1:1 Euler variance share, and `M4.30` realized 60D dividend yield fallback bug.

## 2. GREEN Gate & Coverage Verification
- **Contract Suite**: `.venv/bin/pytest tests/unit/test_v3_full_project_audit_contracts.py -v` -> `3 passed` (`100%`).
- **Full Repository Test Suite**: `33 / 33` test files (`unit` + `integration`) -> `100% PASS` (`0` failures).
- **Frontend ESM Syntax Check**: `node --check` across all JS modules -> `ALL JS OK`.
- **Coverage Gate**: `.venv/bin/python scripts/check_coverage.py` -> **`91.5% >= 85.0%` PASS** (`6,370 / 6,963` executable statements covered).
- **Modular File Size Gate**: `0` files in `src/stock_monitor/` exceed `710` lines.
