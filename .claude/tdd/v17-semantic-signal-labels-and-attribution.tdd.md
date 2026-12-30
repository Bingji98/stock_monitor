# TDD Evidence Report: v17 — Per-Indicator Semantic Signal Labels & Multi-Curve Attribution Fixes

## 1. Source Plan
- Plan file: `.claude/plans/v17-semantic-signal-labels-and-attribution.plan.md`
- RED checkpoint commit: `f533348` (`test(v17): add plan and 6 RED contracts for per-indicator semantic signal labels and curve attribution`)

## 2. User Journeys
1. **Per-Indicator & Per-Trace Semantic Signal Labels**: Every one of the 49 core indicators — and every divergent sub-series curve — renders its own domain-accurate ZH/EN short badge (`signal_short`) and descriptive label (`signal_text`) across card headers, curve readouts, ZH interpretations, and catalog guide live strips, eliminating global `"局部过热或背离预警"` / `"Overheat / Divergence"` mislabeling.
2. **Accurate Multi-Curve Signal Attribution (`M4.28`, `M1.15`, `M1.08`, `M5.33`, `M2.19`)**:
   - `M4.28` evaluates `JM / J / SC` individually by their own `< MA20` & `20D < -6%` breakdown / trend rules (never blaming calm `JM` for `SC`'s drop, never labeling a breaking `SC` as `BULLISH_ENTRY`, and accurately describing single-commodity breakdown in `interpretation`).
   - `M1.15` separates single-day `total_net` from 20D cumulative `roll20_net` trigger.
   - `M1.08` separates `margin_buy` from `broken_rate` trigger (aligned with `broken_limit_warn`).
   - `M5.33` attaches explicit F1 (`im_ih`) and F3 (`tl30`) signals matching the dual-layer compass votes.
   - `M2.19` attaches explicit `nhci_ret20` signal alongside `cu_au`.

## 3. RED / GREEN Evidence

| Stage | Command | Observed Result |
|---|---|---|
| **RED** (`f533348`) | `.venv/bin/pytest -q --tb=line tests/unit/test_v17_semantic_signal_labels_and_attribution.py` | `6 failed` — missing `domain.signal_labels`, `M4.28` misattributed breakdown & falsely reported `"stable above breakdown thresholds"`, `M1.15` `roll20_net` stayed `neutral_hold`, `M1.08` blamed calm `margin_buy`, `M5.33` `tl30` rendered `"局部过热或背离预警"`, JS lacked `signal_short` |
| **GREEN** (unit + i18n) | `.venv/bin/pytest -q --tb=short` across 14 test files (`test_v17_*`, `test_audit_fixes_*`, `test_audit_p1_*`, `test_chart_semantics_*`, `test_per_curve_*`, `test_options_smart_money_*`, `test_full_indicator_units_*`, `test_pure_signals_*`, `test_tech_dividend_barbell`, `test_full_design_*`, `test_catalog`, `test_v2_clean_architecture_*`, `test_v9_*`, `test_i18n_and_dates`) | **`55 passed in 24s`** (`EXIT=0`) |
| **GREEN** (audit + web/CLI) | `.venv/bin/pytest -q --tb=short tests/unit/test_v3_full_project_audit_contracts.py tests/integration/test_cli_and_web.py` | **`9 passed in 1m31s`** (`EXIT=0`) |
| **Real DB Probe** (`data/stock_monitor.db`, `as_of=2026-12-30`) | `DashboardEngine.compute_snapshot(scenario="live")` + `localize_snapshot(..., "zh" / "en")` | All 49 indicators carry bespoke ZH/EN `signal_short` & `signal_text`; `LEGACY_GLOBAL_OVERHEAT_HITS = []`; `M4.28` (`破位警戒`) attributes `sc=warning (破位警戒)` while `jm/j=neutral_hold (震荡稳定)`; `M1.15` (`持续净回笼`) attributes `roll20_net=warning (20日净回笼)` while `total_net=bullish_entry (当日大额投放)`; `M5.33` `tl30=warning (债牛偏防守)` |

## 4. Test Specification

| # | What is guaranteed | Test location | Type | Result |
|---|---|---|---|---|
| 1 | All 49 `CORE_INDICATOR_IDS` define non-empty ZH/EN short & descriptive labels across all 4 active states; 22 non-overheat indicators never emit `"过热"` / `"Overheat"` on `warning`; trace overrides & warmup/fallback work cleanly | `tests/unit/test_v17_semantic_signal_labels_and_attribution.py::test_signal_labels_registry_covers_all_49_indicators_and_avoids_overheat_mislabeling` | unit | PASS |
| 2 | `M4.28` credits broken `SC` (`-11.5%` from 85th pct) with `warning` (`破位警戒`), keeps calm `JM` `neutral_hold`, healthy `J` `bullish_entry` (`景气稳健`), reports `SC` in card interpretation, and forwards semantic badge to `render_catalog` | `tests/unit/test_v17_semantic_signal_labels_and_attribution.py::test_m428_commodity_attribution_blames_broken_sc_not_calm_jm` | unit | PASS |
| 3 | `M1.15` attributes 20D OMO drain to `roll20_net` (`warning` / `20日净回笼`) while calm daily `total_net` stays `neutral_hold` | `tests/unit/test_v17_semantic_signal_labels_and_attribution.py::test_m115_pboc_omo_attributes_20d_drain_to_roll20_not_calm_daily_total` | unit | PASS |
| 4 | `M1.08` attributes `broken_limit_rate >= 45%` to `broken_rate` (`warning`) without blaming calm `margin_buy` | `tests/unit/test_v17_semantic_signal_labels_and_attribution.py::test_m108_broken_limit_warning_does_not_blame_calm_margin_buy` | unit | PASS |
| 5 | `M5.33` rising 30Y `TL` bond bull displays `债牛偏防守` (never `"局部过热"`) and `im_ih` stays independent | `tests/unit/test_v17_semantic_signal_labels_and_attribution.py::test_m533_tl30_bond_bull_semantic_label_not_overheat` | unit | PASS |
| 6 | Frontend `main.js` & `guide.js` read `signal_short`, and `web/static/js/i18n.js` removes global overheat fallback | `tests/unit/test_v17_semantic_signal_labels_and_attribution.py::test_frontend_js_uses_per_indicator_signal_short_and_no_global_overheat_fallback` | unit | PASS |

## 5. Line-Budget Compliance (`<= 710L` across all `src/stock_monitor/`)
- `OVER_710: []` across the entire `src/stock_monitor/` tree.
- Modified / new files: `signal_labels.py` (687L), `i18n.py` (678L), `broad_market.py` (672L), `barbell.py` (612L), `main.js` (609L), `scoring.py` (501L), `dividend_defense.py` (491L), `i18n.js` (478L), `trace_spec.py` (342L), `guide.js` (331L), `catalog/__init__.py` (286L), `_monetary_indicators.py` (237L), `_learning_indicators.py` (213L), `signals.py` (196L).
