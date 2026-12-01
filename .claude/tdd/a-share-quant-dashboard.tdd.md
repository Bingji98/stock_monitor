# TDD Evidence Report: China A-Share Quantitative Regime & Barbell Cockpit

**Source Plan**: `.claude/plans/a-share-quant-dashboard.plan.md`
**Test Runner**: `.venv/bin/pytest` (`pytest 9.1.1` on Python `3.12.3`)
**Coverage Runner**: `.venv/bin/python scripts/check_coverage.py` (Python 3.12 `sys.monitoring` AST statement coverage)

## 1. User Journeys Covered
1. **Journey 1 (Macro & Broad Market Timing)**: Evaluates `M1.01–M1.08` Broad Market Internals and `M2.09–M2.16` Futures/Options Smart Money signals, including A-share turnover-based `Log-TRIN` ex-limit-locked stocks and `CSI300 vs 30Y Treasury (TL)` double-kill detection.
2. **Journey 2 (Hard Tech Offense Rotation)**: Evaluates `M3.17–M3.23` across AI, Computing Power/Optical, and Semiconductors, flagging `TMT` crowding extremes (`>38.5%`) and ranking sub-sectors via JdK `RRG` quadrants and `20D Sharpe Momentum`.
3. **Journey 3 (Dividend Defense Entry & Exit)**: Evaluates `M4.24–M4.30` and 4 explicit Entry/Exit Checklist rules combining `Dividend Yield - CN10Y/30Y` spreads, turnover huddling, `20D` vol spikes, `Stable vs Cyclical` shrinkage, `JM/J/SC` coal/oil trap guards, `HSAHP`, and seasonality.
4. **Journey 4 (Barbell Master Cockpit)**: Synthesizes `M5.31–M5.34` return scissors, crowding ratio, derivatives style compass, and `0-100` 3D Master Cockpit scores into actionable portfolio weights summing to `100%`.
5. **Journey 5 (Zero-Code Sector & Stock Expansion)**: Dynamically registers custom sector baskets and individual watchlist equities via YAML, CLI, or REST API with zero Python edits while keeping watchlist items isolated from core Barbell weights.

## 2. Strict RED -> GREEN Git Checkpoint Sequence
- **Slice 1**:
  - RED Commit: `6e7f9da` (`test: add reproducer for domain schemas, config, and vectorized operators`)
  - GREEN Commit: `daabe1d` (`feat: implement domain schemas, config loader, and vectorized operators`)
- **Slice 2**:
  - RED Commit: `25ffa86` (`test: add reproducer for UTC calendar aligner, SQLite store, universe, and providers`)
  - GREEN Commit: `fa66def` (`feat: implement UTC causal calendar, SQLite store, UniverseStore, and data providers`)
- **Slice 3**:
  - RED Commit: `20f44ca` (`test: add reproducer for capability pipelines, broad market, and smart money modules`)
  - GREEN Commit: `f873b20` (`feat: implement capability pipelines and broad/smart-money modules`)
- **Slice 4**:
  - RED Commit: `8fd1500` (`test: add reproducer for tech, dividend, barbell modules, and extensible engine`)
  - GREEN Commit: `adc3b55` (`feat: implement tech, dividend, barbell modules, causal as_of, and extensible engine`)
- **Slice 5**:
  - RED Commit: `9b7d034` (`test: add reproducer for Click CLI, Plotly charts, and Starlette Web API`)
  - GREEN Validated: All 31 tests PASS (`93.5%` statement coverage across `src/stock_monitor`).

## 3. Test Specification & Guarantees
| # | What Is Guaranteed | Test File | Type | Result |
|---|---|---|---|---|
| 1 | Board-aware raw price limit flags (`Main ±10%`, `ST ±5%`, `STAR/ChiNext ±20%`, `BSE ±30%`, `IPO <=5d exempt`, halted `vol=0`) | `tests/unit/test_domain_and_config.py` | unit | PASS |
| 2 | `LLT` recovers across interior `NaN` halts; `RSI`, `Sharpe`, `RSRS`, `TRIN`, `Amihud ILLIQ`, and `DTE=0` basis never emit `Inf` | `tests/unit/test_operators.py` | unit | PASS |
| 3 | `winsorize_mad_causal`, `rolling_percentile_causal`, and `rolling_zscore_causal` satisfy Truncated-Future Invariance | `tests/unit/test_operators.py` | unit | PASS |
| 4 | UTC session-close aligner prevents `US[T]` (`21:00 UTC`) from leaking into `SSE[T]` (`07:00 UTC`) and captures holiday cumulative moves | `tests/unit/test_calendar.py` | unit | PASS |
| 5 | SQLite WAL idempotent upserts, `UniverseStore` overrides, `BasketSynthesizer`, `DemoScenarioSource`, and `AKShareSource` mapping | `tests/integration/test_storage_and_provider.py` | integration | PASS |
| 6 | Generic `BasketPipeline` & `EquityPipeline` (`3-Level Resonance` + `2xATR` stop) work on custom sectors and stocks | `tests/unit/test_pipelines.py` | unit | PASS |
| 7 | Modules 1–2 (`M1.01–M2.16`) detect capitulation bottoms and Stock-Bond Double-Kill crises | `tests/unit/test_broad_and_smart_money.py` | unit | PASS |
| 8 | Modules 3–5 (`M3.17–M5.34`) trigger TMT crowding red lights, Dividend Entry/Exit checklists, coal/oil trap guards, and cash defense | `tests/unit/test_tech_dividend_barbell.py` | unit | PASS |
| 9 | Zero-code custom sector/stock expansion + Full-Pipeline Truncated-Future Invariance on mutated future crash data | `tests/integration/test_extensibility_and_invariance.py` | integration | PASS |
| 10 | Click CLI (`demo-init`, `universe add-sector/add-stock/list`, `status`), Plotly specs, Starlette REST CRUD, and XSS input rejection (`HTTP 400`) | `tests/integration/test_cli_and_web.py` | integration | PASS |

## 4. Coverage Summary
- **Command**: `.venv/bin/python scripts/check_coverage.py`
- **Result**: **31 passed**, **`2101 / 2247` executable statements covered (`93.5%` >= `85.0%` gate)**
- **Known Intentional Gaps**: `src/stock_monitor/__main__.py` (`if __name__ == "__main__": cli()`, 3 lines) and live `uvicorn.run` / live network `import akshare` branches when running in offline test mode.
