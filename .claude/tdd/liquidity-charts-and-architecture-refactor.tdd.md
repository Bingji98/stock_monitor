# TDD Evidence Report: Interactive All-A / Tech (TMT) Liquidity Charts & Framework Refactoring

**Date**: 2026-12-02  
**Source Plan**: `.claude/plans/liquidity-charts-and-architecture-refactor.plan.md`  
**Workflow**: `ecc:plan` → `ecc:tdd-workflow` → `ecc:code-review`

---

## 1. User Journeys & Architectural Guarantees

1. **As an experienced discretionary A-share investor**, I want to retain the concise All-A & Tech (TMT) turnover text strips in `#hero-banner` while viewing synchronized interactive All-A & Tech (TMT) turnover charts right beneath them that follow my selected `最近区间` (`7D / 30D / 90D / 180D / 1Y / 3Y`) and `基准交易日`.
2. **As a maintainer extending indicators over time**, I want `validate_snapshot_contract` to dynamically cross-check `SNAPSHOT_SCHEMA_VERSION`, `turnover_summary.history`, `trigger_summary`, and `100%` of `core_indicator` IDs in `INDICATORS_CATALOG` so adding new indicators automatically invalidates stale SQLite snapshots without manual glue code.
3. **As an engineer maintaining the codebase**, I want every source file in `src/` kept strictly `<= 800` lines (decomposing `live_source.py` from `2,326` lines into 5 focused modules, `catalog/` into per-module files, and frontend JS/CSS into clean modules served via `NoCacheStaticFiles`).

---

## 2. Task & Checkpoint Evidence

- **RED Checkpoint (`5144c62`)**:
  - Command: `.venv/bin/pytest tests/unit/test_liquidity_charts_and_architecture.py -v`
  - Result: `4 failed in 1.06s` (missing `turnover_summary.history`, `#all-a-turnover-chart`/`#tech-turnover-chart`, `validate_snapshot_contract`, and files exceeding 800 lines).
- **GREEN + Refactor Validation**:
  - Command: `.venv/bin/pytest tests/unit/test_liquidity_charts_and_architecture.py -v` -> `4 passed in 3.15s`
  - Full Suite & Coverage Command: `.venv/bin/python scripts/check_coverage.py` -> `PASS: Coverage 92.9% >= 85.0%` (`4560 / 4909` statements, all 80 tests green).
  - JS Syntax Validation: `node --check src/stock_monitor/web/static/js/**/*.js` -> `11 / 11` files passed with `0` errors.

---

## 3. Test Specification Matrix

| # | What is Guaranteed | Test File & Function | Type | Result |
|---|---|---|---|---|
| 1 | `turnover_summary.history` aligns `dates`, `all_a_turnover_tn`, `all_a_ma20_tn`, `tech_turnover_yi`, `tech_ma20_yi`, `tmt_share_pct`, `star50_turnover_yi` 1:1 with strict causal `as_of_date` replay and intraday U-curve final-bar projection | `tests/unit/test_liquidity_charts_and_architecture.py::test_liquidity_history_payload_causal_replay_and_intraday_projection` | Unit | PASS |
| 2 | `index.html` preserves `#turnover-pulse-bar` & `#tech-turnover-bar` and mounts `#all-a-turnover-chart` & `#tech-turnover-chart` beneath them; `/static/*` serves `Cache-Control: no-cache` | `tests/unit/test_liquidity_charts_and_architecture.py::test_html_mounts_dual_liquidity_charts_while_preserving_hero_chips_and_no_cache_static` | Integration | PASS |
| 3 | `validate_snapshot_contract` dynamically invalidates snapshots missing any `INDICATORS_CATALOG` `core_indicator` or `turnover_summary.history` | `tests/unit/test_liquidity_charts_and_architecture.py::test_contract_driven_snapshot_validator_auto_invalidates_missing_catalog_indicator_or_history` | Unit | PASS |
| 4 | Every `.py`, `.js`, `.html`, and `.css` file under `src/` is `<= 800` lines (`max = 692`), `MarketRegime` aliases `RegimeAllocation`, and `LiveMarketSource` mixins preserve all public & helper imports | `tests/unit/test_liquidity_charts_and_architecture.py::test_codebase_modularization_enforces_800_line_ceiling_and_backwards_compatible_exports` | Unit | PASS |

---

## 4. Coverage & Known Gaps
- **Statement Coverage**: **`92.9%`** (`>= 85.0%` threshold; `liquidity_pipeline.py` `92.0%`, `i18n.py` `100.0%`, `web/app.py` `92.4%`).
- **Known Follow-ups**: Interactive SVG hover/pin behavior in `turnover_chart.js` is verified structurally via `node --check`, static asset integration tests, and shared `chart_engine.js` contracts.
