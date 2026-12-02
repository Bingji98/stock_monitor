# Plan: Modular Chart Architecture, Semantic Y-Axes, Multi-Series Switchers, Option/Master Curve Backfill & Universal Fullscreen Zoom

**Date**: 2026-12-02  
**Complexity**: Large  
**Workflow**: `ecc:plan` → `ecc:tdd-workflow` (`RED` → `GREEN` → `Refactor` + `.tdd.md`) → `ecc:code-review`

---

## 1. Requirements Restatement & Framework Boundary Redesign

### 1.1 User Functional Requirements
1. **Modular, Flexible Framework Boundaries**: Audit and cleanly separate domain semantics, data backfills, factor serialization, and UI chart/modal components so every module has a single clear responsibility (`< 800` lines per file) and adding/modifying an indicator's sub-series or Y-axis takes 1 declarative entry.
2. **Physical Semantic Y-Axes & Reference Lines (`Requirement #1`)**:
   - Every standalone chart window displays explicit Y-axis upper/anchor/lower tick labels and unit.
   - Replace blind `[min, max]` full-height stretching with physical axis modes:
     - `zero_centered` (anchors `0` baseline explicitly: `M1.04, M1.05, M2.09, M2.10, M2.11, M2.13, M3.20, M3.21, M3.24, M4.30, M5.31`),
     - `bounded_pct` (`[0%, 100%]`-aware breadth/concentration/variance shares with threshold lines & `min_span` anti-distortion: `M1.03, M1.07, M1.10, M3.17, M3.18, M4.27, M5.35`),
     - `pivot_anchored` (anchors physical equilibrium `1.00x`, `50 pts`, `125 idx`: `M1.02, M2.15 PCR, M2.16, M3.22 PCR, M4.29, M5.34`),
     - `level_band` (valuation yields, spreads, turnover, IV, prices with indicator-specific `min_span` & threshold reference lines so tiny horizontal drifts never look like crashes).
3. **Multi-Series Overlay + Clickable Switcher Buttons (`Requirement #2`)**:
   - Every indicator card representing 2+ metrics (`M1.01, M1.02, M1.03, M1.05, M1.06, M1.07, M1.08, M1.10, M1.11, M1.12, M2.09, M2.12, M2.13, M2.14, M2.15, M2.16, M2.17, M3.17, M3.18, M3.19, M3.20, M3.21, M3.22, M3.23, M3.25, M4.24, M4.26, M4.27, M4.28, M4.31, M5.31, M5.33, M5.34, M5.35`) plots all constituent curves together on one chart (`[全部 / All]` default: shared Y-axis when units match; Left + Right dual semantic Y-axes when units differ) AND renders clickable pill buttons (`[全部] [MA20] [MA60] [MA200]`, etc.) to switch/isolate individual curves on demand.
4. **Complete Historical Curves for `M2.15`, `M3.22`, and `M5.34` (`Requirement #3`)**:
   - Eliminate all remaining single-dot (`pts <= 1`) charts across the 43 indicators:
     - **`M2.15` (CSI 300 Options iVIX / PCR / 25D Skew)**: Backfill 850 sessions from official CFFEX daily settlement CSVs (`http://www.cffex.com.cn/sj/hqsj/rtj/..._1.csv`, `IO` CSI 300 Index Options with exchange `Delta`, settlement price, volume & OI -> exact Black-Scholes IV, PCR, and 25D Skew) chained seamlessly into live SSE `510300` Greeks; also backfill `MO` (`M2.16`) `volume_pcr` & `oi_pcr`.
     - **`M3.22` (STAR 50 ETF `588000` Options iVIX / PCR / 25D Call Skew)**: Backfill real historical option daily K-lines (`~155` trading sessions across listed `588000` option contracts via Sina `StockOptionDaylineService` + `sh588000` spot K-lines -> exact Black-Scholes IV, analytical Delta, PCR, and 25D Call Skew).
     - **`M5.34` (Master 3D Composite Score)**: Compute exact 750-session causal time series of `Master_Score(t)` and all 4 underlying module scores (`Broad`, `SmartMoney`, `Tech`, `Dividend`) from the causal rolling percentiles of module readings, anchored at `t = latest` to exact live module & cockpit scores.
5. **Universal Fullscreen / Full-Page Chart Zoom Modal (`Requirement #4`)**:
   - Every visual curve/trajectory chart on the page — all **4 top analytical panels** (`#all-a-turnover-chart`, `#tech-turnover-chart`, `#rrg-chart`, `#scissors-chart`) AND all **43 indicator cards** (`M1.01 .. M5.35`) — gets a dedicated `⛶ 放大 / Zoom` action (plus double-click shortcut) opening a full-viewport interactive modal (`#chart-zoom-modal`) with in-modal Lookback Window pills (`7D / 30D / 90D / 180D / 1Y / 3Y`), sub-series switcher buttons, full gridlines, X/Y ticks, `ESC` / backdrop close, and 60fps crosshair + pin tooltip.

---

### 1.2 Architectural Module Boundaries (Clean 4-Layer Decoupling)

| Layer | Module | Single Responsibility | Boundary Rule |
|---|---|---|---|
| **1. Declarative Visual Domain** | `src/stock_monitor/domain/chart_spec.py` *(NEW)* | Pure declarative `AxisSpec`, `RefLineSpec`, and `INDICATOR_AXIS_SPECS` registry for all 43 indicators & sub-series modes (`zero_centered`, `bounded_pct`, `pivot_anchored`, `level_band`, `min_span`, thresholds). | Zero pandas, zero SQLite, zero DOM/SVG. Single file to edit any indicator's Y-axis behavior. |
| **2. Isolated Option Backfill Source** | `src/stock_monitor/data/sources/live_options_backfill.py` *(NEW)* | Black-Scholes IV/Delta solver + concurrent CFFEX `IO`/`MO` daily CSV backfill + Sina `588000` ETF option daily K-line backfill (`LiveOptionsBackfillMixin`). | Keeps `live_derivatives_sync.py` lean (`< 650` lines); pure data-ingestion responsibility. |
| **3. Standardized Multi-Series Factor Builder** | `src/stock_monitor/factors/scoring.py` & `src/stock_monitor/i18n.py` | `build_indicator_reading(..., sub_series=...)` aligns primary + secondary causal `pd.Series` onto a shared 750-session date index, attaches `axis_spec`, and `i18n.py` localizes trace & reference labels (`zh`/`en`). `SNAPSHOT_SCHEMA_VERSION = 7`. | `modules/*.py` only compute math `pd.Series` and pass `sub_series` dicts; zero UI formatting in factor modules. |
| **4. Frontend Axis, Multi-Series & Modal Engine** | `js/axis_scale.js` *(NEW)*, `js/charts/indicator_chart.js` *(NEW)*, `js/chart_modal.js` *(NEW)* | `axis_scale.js`: pure math domain/ticks/ref-lines; `indicator_chart.js`: card & fullscreen SVG multi-series chart + switcher pills; `chart_modal.js`: reusable full-page zoom modal for both top panels and all 43 cards. | `sparkline_chart.js` stays a thin adapter; `main.js` only wires containers; zero inline styles or `innerHTML`. |

---

## 2. Files to Create / Update

| File | Action | Purpose & Line Budget (`<= 800`) |
|---|---|---|
| `src/stock_monitor/domain/chart_spec.py` | CREATE | Typed `AxisMode`, `AxisSpec`, `INDICATOR_AXIS_SPECS` covering `M1.01..M5.35` (`~240` lines). |
| `src/stock_monitor/domain/signals.py` | UPDATE | Bump `SNAPSHOT_SCHEMA_VERSION = 7`; verify `M2.15, M3.22, M5.34` have `>= 2` history points & `axis_spec` in `validate_snapshot_contract` (`~180` lines). |
| `src/stock_monitor/data/sources/live_options_backfill.py` | CREATE | Exact BS IV/Delta solver + CFFEX `IO`/`MO` CSV backfill + Sina `588000` K-line backfill (`~290` lines). |
| `src/stock_monitor/data/sources/live_derivatives_sync.py` & `live_source.py` | UPDATE | Delegate historical option backfill to `LiveOptionsBackfillMixin` (`< 650` lines). |
| `src/stock_monitor/data/sources/demo_source.py` | UPDATE | Ensure Demo scenarios also populate full `ivix`, `volume_pcr`, `oi_pcr`, `skew_25d` curves (`< 560` lines). |
| `src/stock_monitor/factors/scoring.py` | UPDATE | Support `sub_series` alignment (`series_list` + `axis_spec`) & `reconstruct_module_score_history` (`~230` lines). |
| `src/stock_monitor/modules/broad_market.py`, `smart_money.py`, `tech_offense.py`, `dividend_defense.py`, `barbell.py` | UPDATE | Wire `sub_series` across all composite indicators and compute 750D `M5.34` Master + 4 Module score curves (each `< 680` lines). |
| `src/stock_monitor/i18n.py` | UPDATE | Localize `series_list[].label` and `axis_spec.ref_lines[].label` for `zh` / `en` (`< 450` lines). |
| `src/stock_monitor/web/static/js/axis_scale.js` | CREATE | Pure semantic Y-axis domain, tick generator & compact formatter (`~150` lines). |
| `src/stock_monitor/web/static/js/charts/indicator_chart.js` | CREATE | Multi-series SVG renderer (shared-Y & dual-Y, switcher buttons, semantic ticks, card + fullscreen modes, `~360` lines). |
| `src/stock_monitor/web/static/js/charts/sparkline_chart.js` | UPDATE | Clean facade delegating to `indicator_chart.js` (`~35` lines). |
| `src/stock_monitor/web/static/js/chart_modal.js` | CREATE | Full-page chart zoom modal controller (`openChartModal`, window switcher, `ESC`/backdrop close, `~210` lines). |
| `src/stock_monitor/web/static/js/charts/turnover_chart.js`, `rrg_chart.js`, `time_series_chart.js`, `main.js`, `i18n.js`, `index.html`, `styles_charts.css` | UPDATE | Wire `⛶ 放大` buttons on all 4 top panels + 43 indicator cards, add `#chart-zoom-modal` root & responsive styles (all `< 700` lines). |
| `tests/unit/test_chart_semantics_multiseries_and_options.py` | CREATE | Python + Node ESM TDD suite testing BS IV inversion, CFFEX `IO` & Sina `588000` backfill, `M5.34` 750D curve, `sub_series` alignment, `axis_scale.js` invariants, switcher pills, and fullscreen zoom modal. |

---

## 3. Risks & Mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| CFFEX `rtj` historical fetch latency on cold backfill | Low-Medium | Only fetch dates where `options_daily.ivix IS NULL` using `ThreadPoolExecutor(max_workers=24)` (~10s once; `<0.2s` on subsequent incremental syncs). |
| Mixed-unit multi-series (`%` vs `亿元`) flattening one curve in `[全部]` view | High (if naive) | Automatically detect distinct units in `series_list`: same-unit traces share one physical Y-axis; mixed-unit traces render primary on Left Y-axis (solid) and secondary on Right Y-axis (dashed with right-hand ticks), while clicking any single trace pill switches to a pure single-axis view with its own physical `AxisSpec`. |
| Deep-ITM / ultra-tiny-vega option prices producing unstable IV | Medium | Filter strictly to active front-month (`DTE >= 4`), intrinsic-value check (`price > intrinsic + 1e-4`), vega floor, and clamp valid IV to `[4%, 140%]`. |
| File size exceeding 800-line maintainability ceiling | Medium | Dedicated `domain/chart_spec.py`, `live_options_backfill.py`, `axis_scale.js`, `indicator_chart.js`, and `chart_modal.js` keep every file comfortably `< 700` lines; enforce `< 800` assertion in unit test. |

---

## 4. Validation Criteria
1. All 43 core indicators (`including M2.15, M3.22, M5.34`) have `len(history_values) >= 60` in both `demo` and `live` DB (`0` single-dot charts remaining).
2. `axis_scale.js` enforces zero-inclusion on `zero_centered`, `min_span` anti-distortion on flat series, and exact pivot inclusion on `pivot_anchored`.
3. Clicking sub-series pill buttons updates rendered SVG polylines & Y-axis ticks without network roundtrips; clicking `⛶ 放大` opens full-page `#chart-zoom-modal` for all 4 top panels and all 43 indicator cards (`ESC` / close button restores page cleanly).
4. Full `pytest` suite + Node ESM frontend DOM tests pass (`0` failures) and `code-reviewer` returns `APPROVE`.
