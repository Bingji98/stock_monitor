# TDD Evidence Report: v11 Fix `bj920xxx` Prefix Bug & Unify Limit-Up / Broken-Limit-Rate Parity

- **Source Plan**: `.claude/plans/v11-breadth-920-and-limit-parity.plan.md`
- **Active Branch**: `main`
- **Checkpoint Sequence**:
  - **RED**: `71b5608` — `test(v11): add TDD reproducers for bj920xxx prefix and limit-up/broken-rate parity` (3/3 failed: `ImportError` + `bj920001 in ['sh920001', ...]`)
  - **GREEN**: `9b879d0` — `fix(v11): map 920xxx tickers to bj and unify exact ROUND_HALF_UP limit-up/broken-rate parity` (24/24 passed)

## Live Backfill & Forensic Acceptance Results (`data/stock_monitor.db`, 1,364 sessions)
- **Stocks scanned**: `5,570 / 5,570` (`0` missing tickers)
- **`total_count` continuity**:
  - `2026-12-28`: `5,208` → **`5,568`**
  - `2026-12-29`: `5,570` → **`5,570`** (diff **`+2`**, eliminated `+362` cliff; **`0` jumps `>= 50`** across all 1,364 days)
- **Live vs Backfill exact parity on `2026-12-29`**:
  - Live quote snapshot: `zt=60`, `dt=16`, `broken=23.08%`
  - Historical backfill: **`zt=60`, `dt=16`, `broken=23.08%`** (exact match)
- **`broken_limit_rate_pct` 5Y distribution**:
  - Before: `mean=40.95%`, `median=40.16%`, `>=45%` = `29.8%`
  - After: **`mean=32.01%`**, **`median=31.07%`**, **`>=45%` = `9.1%`** (`P0=6.45%`, `P10=20.72%`, `P25=25.56%`, `P50=31.07%`, `P75=37.50%`, `P90=44.23%`, `P95=49.92%`, `P100=76.43%`)

## Test Specification Table
| # | Guarantee | Test | Result |
|---|---|---|---|
| 1 | `920xxx` / `4xxxxx` / `8xxxxx` -> `"bj"`, `6xxxxx` -> `"sh"`, else `"sz"` | `tests/unit/test_v11_breadth_920_and_limit_parity.py::test_v11_resolve_all_a_qq_prefix_maps_920_to_bj` | PASS |
| 2 | Exact `ROUND_HALF_UP` + `eps=0.004`; `+9.7%` non-touch excluded; `¥1.04->¥1.14` exact; ST, row-0, IPO first 5 days excluded | `tests/unit/test_v11_breadth_920_and_limit_parity.py::test_v11_exact_limit_masks_round_half_up_st_row0_and_ipo_5d` | PASS |
| 3 | Backfill routes `920001` as `bj920001`, applies ex-div/split `p_ref`, returns `NaN` when `touch_cnt == 0` | `tests/unit/test_v11_breadth_920_and_limit_parity.py::test_v11_backfill_routes_920_to_bj_and_uses_ex_div_p_ref_for_limits` | PASS |
| 4 | Existing breadth/audit/continuity/line-budget suites | `test_full_breadth_backfill.py`, `test_audit_p1_data_and_derivatives.py`, `test_v4_data_continuity_and_pareto_partition.py`, `test_v2_clean_architecture_no_legacy.py` (24/24 total) | PASS |

## Known Historical Limitation
- Tencent K-line payloads omit historical daily ST flags, so current `st_codes` is applied across history (documented in `live_breadth_backfill.py`).
- `config/indicators.yaml:35` (`broken_limit_warn: 45.0`) left unchanged pending user decision; note `45.0%` now sits cleanly at **~P91** (`9.1%` trigger rate).
