# TDD Evidence Report: v10 Plan A — Float Turnover Caliber Alignment

- **Source Plan**: `.claude/plans/v10-float-turnover-caliber-alignment.plan.md`
- **Active Branch**: `main`
- **Checkpoint Sequence**:
  - **RED**: `d5c8d18` — `test(v10): add TDD contract tests for float turnover caliber alignment` (3/4 failed on old `Free-Float Turnover` wording, 1/4 passed confirming untouched thresholds & DB field)
  - **GREEN**: exact minimal wording alignment across `entries_m1.py`, `broad_market.py`, `README.md`, `README.en.md`, `docs/architecture.md`

## Forensic Verification Against Live Data
- `live_margin_sync.py:168,229` uses EastMoney `RPTA_RZRQ_LSHJ` **`LTSZ`** (total float market cap).
- `live_breadth_backfill.py:247` uses Tencent **`p[44]`** (total float market cap).
- Live 5Y distribution (`data/stock_monitor.db`, 1,350 sessions): `P0=0.73%`, `P25=1.19%`, `P50=1.45%`, `P75=1.91%`, `P90=2.45%`, `P100=4.42%` (latest `2026-12-29`: `1.359%`).
- `<= 1.6%` (`turnover_ice`): **61.0%** of sessions; `>= 4.8%` (`turnover_overheat`): **0.0%**; `[1.4%, 2.3%]`: **41.7%** (vs old `[2.2%, 3.8%]`: **16.0%**).

## Test Specification Table
| # | What is guaranteed | Test file | Result |
|---|---|---|---|
| 1 | `turnover_ice: 1.6`, `turnover_overheat: 4.8`, and `free_float_turnover_pct` field remain strictly unchanged | `tests/unit/test_v10_float_turnover_caliber.py::test_v10_thresholds_and_api_field_remain_unchanged` | PASS |
| 2 | `M1.06`, `M1.09`, `M1.12` catalog entries (ZH/EN) use Float Turnover, `LTSZ / p[44]`, `Float_Turnover_t`, ~0.5x note, `1.4%~2.3%` range | `tests/unit/test_v10_float_turnover_caliber.py::test_v10_catalog_m106_m109_m112_aligned_to_float_turnover` | PASS |
| 3 | `evaluate_broad_market_module` emits `All-A Float Turnover & Amihud Illiquidity` and `Float turnover` interpretations | `tests/unit/test_v10_float_turnover_caliber.py::test_v10_broad_market_m106_name_and_interpretations_use_float_turnover` | PASS |
| 4 | `README.md`, `README.en.md`, `docs/architecture.md` aligned to 流通市值换手 / float turnover | `tests/unit/test_v10_float_turnover_caliber.py::test_v10_docs_aligned_to_float_turnover` | PASS |
| 5 | Affected regression suite (`test_catalog.py`, `test_broad_and_smart_money.py`, `test_full_design_and_doc_consistency.py`, `test_v2_clean_architecture_no_legacy.py`, `test_cli_and_web.py`, `test_i18n_and_dates.py`) | `pytest` (18/18 prior + 4/4 v10 = 22/22) | PASS |

## Line Budget Check
- `src/stock_monitor/catalog/entries_m1.py`: **700 lines** (`<= 710`)
- `src/stock_monitor/modules/broad_market.py`: **656 lines** (`<= 710`)
