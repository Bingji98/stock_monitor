# TDD Evidence Report: Modular Chart Semantics, Multi-Series Switchers, Option/Master Backfill & Fullscreen Zoom

**Plan**: `.claude/plans/chart-semantics-multiseries-options-and-zoom.plan.md`  
**Test Suite**: `tests/unit/test_chart_semantics_multiseries_and_options.py` (+ full 91-test suite)  
**Statement Coverage**: **91.4%** (`5,009 / 5,483` statements, `>= 85.0%` gate passed)

---

## Task -> Test -> RED -> GREEN Mapping

| Task | Test Function | RED Evidence | GREEN Evidence |
|---|---|---|---|
| **1. Declarative Physical Y-Axis Specs (`domain/chart_spec.py`)** | `test_domain_chart_spec_covers_all_43_indicators_with_semantic_modes` | `ModuleNotFoundError: No module named 'stock_monitor.domain.chart_spec'` | `PASSED` — All 43 core indicators covered with `zero_centered`, `bounded_pct`, `pivot_anchored`, or `level_band`, `min_span > 0`, and bilingual `ref_lines`. |
| **2. Historical Option Backfill (`live_options_backfill.py`)** | `test_options_bs_iv_inversion_and_cffex_sina_historical_backfill` | `ModuleNotFoundError: No module named 'stock_monitor.data.sources.live_options_backfill'` | `PASSED` — Exact Black-Scholes round-trip (`< 0.05%` vol error) + 65-session backfill across `510300.SH` (`IO`), `000852.SH` (`MO`), and `588000.SH` (`Sina option K-lines`). |
| **3. Full Curves (`M2.15, M3.22, M5.34`) & Multi-Series Alignment (`scoring.py` + `modules/*.py`)** | `test_all_43_indicators_have_full_curves_and_multiseries_traces_including_m215_m322_m534` | `AssertionError: Missing axis_spec on M1.01` (`M5.34` had `0` points) | `PASSED` — Zero single-dot charts across all 43 indicators; `M1.03` (`[ma20, ma60, ma200]`), `M2.15/M3.22` (`[ivix, pcr, skew]`), `M5.34` (`[master, broad, smart, tech, div]`), and `>= 25` multi-series cards verified. |
| **4. Frontend Semantic Y-Axes, Pill Switcher & Fullscreen Zoom Modal (`axis_scale.js`, `indicator_chart.js`, `chart_modal.js`)** | `test_frontend_semantic_axis_multiseries_switcher_and_fullscreen_zoom_modal` | `ERR_MODULE_NOT_FOUND: axis_scale.js` | `PASSED` (`FRONTEND_SEMANTIC_MULTISERIES_MODAL_OK`) — Verified `zero_centered` zero-inclusion, `min_span` anti-distortion, 3-curve overlay + solo pill toggle on `M1.03`, and `#chart-zoom-modal` (`viewBox >= 1020`, `Escape` close). |
| **5. `< 800`-Line Modular File Ceiling** | `test_strict_800_line_modular_bound_preserved` | Baseline check | `PASSED` — Every `.py`, `.js`, `.css`, `.html` file under `src/` is `<= 800` lines. |
