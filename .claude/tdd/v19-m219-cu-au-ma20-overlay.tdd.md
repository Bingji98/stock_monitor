# TDD Evidence Report: v19 — `M2.19` CU/AU 20D MA Same-Axis Overlay & MA20 Readout

## 1. Source Plan & Checkpoints
- Plan file: `.claude/plans/v19-m219-cu-au-ma20-overlay.plan.md`
- RED checkpoint commit: `cd49cb2` (`test(v19): add plan and RED contracts for M2.19 CU/AU 20D MA same-axis overlay`)

## 2. RED / GREEN Evidence

| Stage | Command | Result |
|---|---|---|
| **RED** (`cd49cb2`) | `.venv/bin/pytest -q --tb=line tests/unit/test_v19_m219_cu_au_ma20_overlay.py` | `2 failed` — `KeyError: 'cu_au_ma20'` |
| **GREEN** | `.venv/bin/pytest -q --tb=short` across 10 test files (`test_v19_*`, `test_v18_*`, `test_v17_*`, `test_v5_*`, `test_v7_*`, `test_options_smart_money_*`, `test_broad_and_smart_money`, `test_catalog`, `test_i18n_and_dates`, `test_cli_and_web`) | **`42 passed in 22s`** (`EXIT=0`) |
| **Real DB Probe** (`data/stock_monitor.db`, `as_of=2026-12-30`) | `build_m219_macro_commodity_clock` + `localize_snapshot` | `CU/AU = 116.33x` vs `MA20 = 115.17x (+1.0%)`, `cu_au` & `cu_au_ma20` share unit `倍`/`x`, `cu_au = 站上20D均线`, `cu_au_ma20 = 20D均线锚`, `nhci_ret20 = 工业品走弱` |
| **Line budget** | Full scan of `src/stock_monitor/` (`<= 710L`) | `OVER_710: []` (`i18n.py`: 702L, `signal_label_traces.py`: 584L, `_learning_indicators.py`: 238L) |
