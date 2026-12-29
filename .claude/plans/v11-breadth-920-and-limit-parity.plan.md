# Plan: v11 Fix `bj920xxx` Historical Prefix Bug & Unify Limit-Up / Broken-Limit-Rate Parity

**Source Request**: Execute `ecc:plan -> ecc:tdd-workflow -> ecc:code-review` loop to fix two verified bugs in `src/stock_monitor/data/sources/live_breadth_backfill.py`:
1. `total_count` jumps `+362` from `5,208` (`2026-12-28`) to `5,570` (`2026-12-29`) because line 387 mapped `920xxx` (BSE) to `"sh"` instead of `"bj"`.
2. Historical `broken_limit_rate_pct` (mean `40.95%`, median `40.16%`, `>=45%` = `29.8%`) diverges from real-time (`23.08%`) due to loose fixed ratios (`0.096/0.195/0.294/0.048`), unexcluded ST stocks, row-0 `prev_close = open`, and unmasked IPO first-5-day no-limit sessions.
**Complexity**: Medium (Pure helper extraction in `continuity.py` + surgical update in `live_breadth_backfill.py` + unit tests + full 5Y breadth backfill & verification)

## Files to Change
| File | Action | Why |
|---|---|---|
| `src/stock_monitor/data/continuity.py` | UPDATE | Add `resolve_all_a_qq_prefix(code)` (`("4","8","92") -> "bj"`, `"6" -> "sh"`, else `"sz"`) and vectorized `compute_exact_limit_masks(...)` (`ROUND_HALF_UP`, `eps=0.004`, ST exclusion, row-0/first-bar guard, IPO first-5-day exemption) |
| `src/stock_monitor/data/sources/live_breadth_backfill.py` | UPDATE | Use `resolve_all_a_qq_prefix` & `compute_exact_limit_masks`, preserve unadjusted raw `close`/`high` + ex-div/split `p_ref` strictly for limit-up/down/broken masks (keeping `adj_bwd` for MA/NH-NL/returns), fix `_pull_two_chunk` overlap order (`reversed(frames_q)`), log `len(snap_a)`/`len(pulled)`/missing prefix diagnostics, maintain `np.nan` when `touch_cnt == 0`, document ST historical limitation |
| `tests/unit/test_v11_breadth_920_and_limit_parity.py` | CREATE | TDD unit tests for `920xxx -> bj`, exact `ROUND_HALF_UP` `zt_px/dt_px`, `+9.7%` non-touch exclusion, `¥1.04 -> ¥1.14` rounding, ex-div `p_ref` safety, ST/row-0/IPO-5D exclusion, and `touch_cnt == 0 -> NaN` |

## Acceptance Criteria
1. `total_count` jump between `2026-12-28` and `2026-12-29` collapses from `+362` to single digits (0 jumps `>= 50` across entire 5Y table).
2. Historical `broken_limit_rate_pct` matches real-time exact exchange-price formula (ST excluded, `ROUND_HALF_UP`, `eps=0.004`, IPO 5D exempt) and we report before vs after 5Y distribution.
3. All existing breadth tests (`test_full_breadth_backfill.py`, `test_audit_p1_data_and_derivatives.py`, `test_v4_data_continuity_and_pareto_partition.py`) + new v11 tests pass; every file under `src/stock_monitor/` `<= 710` lines.
4. `config/indicators.yaml:35` (`broken_limit_warn: 45.0`) stays untouched pending post-fix quantile inspection.
