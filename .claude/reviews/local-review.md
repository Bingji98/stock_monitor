# Code Review Report: China A-Share Quantitative Regime & Barbell Cockpit

**Reviewed**: 2026-12-01
**Mode**: Local Comprehensive 7-Category Review (`ecc:code-review`)
**Decision**: **APPROVE** (after remediating all identified findings)

## Summary
Reviewed all 39 Python modules, configuration files, test suites, and static SPA assets across Correctness, Type Safety, Pattern Compliance, Security, Performance, Completeness, and Maintainability. Four issues (2 HIGH, 1 MEDIUM, 1 LOW) were identified during review, remediated immediately, and verified via regression tests and the coverage gate (`93.6%+`).

## Findings & Remediations

### CRITICAL
None.

### HIGH (Fixed & Verified)
1. **Inward Architectural Dependency Violation (`src/stock_monitor/web/app.py`, `src/stock_monitor/cli.py`)**
   - *Finding*: `web/app.py` and `cli.py` imported `DemoScenarioSource` / `AKShareSource` directly from `stock_monitor.data.sources`, bypassing `DashboardEngine`.
   - *Remediation*: Added `available_scenarios()` and `sync_live_and_compute()` methods on `DashboardEngine` and removed all `data.sources` imports from `web/` and `cli.py`. Verified `bad_imports == []` via AST audit.
2. **RFC 8259 `NaN` / `Inf` JSON Serialization Risk (`src/stock_monitor/data/sqlite_store.py`, `src/stock_monitor/web/app.py`)**
   - *Finding*: Standard `json.dumps` defaults to `allow_nan=True`, which emits non-standard `NaN`/`Infinity` tokens that break browser `JSON.parse()` if any indicator sub-metric contains `NaN`.
   - *Remediation*: Implemented recursive `sanitize_for_json()` + `allow_nan=False` in `SQLiteStore.save_cockpit_snapshot` and `SafeJSONResponse` in `web/app.py`. Added explicit regression test.

### MEDIUM (Fixed & Verified)
3. **SQL Identifier Whitelisting & HTTP Request Body Bounds (`src/stock_monitor/data/sqlite_store.py`, `src/stock_monitor/web/app.py`)**
   - *Finding*: `_upsert_df` interpolated table/column names without an explicit allowlist; `POST /api/v1/universe/*` did not cap request payload bytes or validate `tags` characters.
   - *Remediation*: Added `_ALLOWED_TABLES` + `_IDENT_RE` validation in `SQLiteStore._upsert_df`, 64KB `_MAX_BODY_BYTES` guard (`HTTP 413`), explicit `json.JSONDecodeError` handling (`HTTP 400`), and `_TAG_RE` validation in `web/app.py`. Added regression tests for all 4 cases.

### LOW (Fixed & Verified)
4. **Unused Variable & Non-PEP8 Helper Naming (`src/stock_monitor/modules/barbell.py`)**
   - *Finding*: Unused `synth_s` Series allocation and CamelCase `IndicatorReading_direct` helper with inline import.
   - *Remediation*: Removed dead `synth_s`, moved `IndicatorReading` import to module top, and renamed helper to `_make_master_reading`.

## Validation Results
| Check | Result |
|---|---|
| Architectural Boundary AST Audit | **Pass** (`0` violations, `0` files > 800 lines) |
| Language Audit (English-Only) | **Pass** (100% English across UI, CLI, configs, docs, and indicator outputs) |
| Unit & Integration Test Suite | **Pass** (`32/32` tests passing) |
| Statement Coverage Gate (`>=85%`) | **Pass** (`>93%` across `src/stock_monitor`) |
