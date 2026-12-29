# Local Code Review: v11 Fix `bj920xxx` Prefix Bug & Exact Limit-Up / Broken-Limit-Rate Parity

**Reviewed**: 2026-12-29
**Reviewer**: Independent `code-reviewer` subagent
**Branch**: `main`
**Decision**: **APPROVE** (0 CRITICAL, 0 HIGH; MEDIUM/LOW polish applied)

## Findings & Resolutions
- **[MEDIUM] Dead `high_ret` allocation** (`live_breadth_backfill.py:529`): removed (~65 MB freed per 5Y backfill).
- **[MEDIUM] Secondary chunk failure log level** (`live_breadth_backfill.py:432`): escalated to `logger.warning(...)` for truncation visibility.
- **[MEDIUM] Direct unit tests for `_recompute_corporate_factors` `p_ref`**: added `test_v11_recompute_corporate_factors_p_ref_and_zero_price_guard`.
- **[LOW] `compute_exact_limit_masks` `raw_close > 0` / `raw_high > 0` guard** (`continuity.py`): added defensive check.
- **[LOW] `_recompute_corporate_factors` anomalous `closes[i-1] <= d_i` & empty df `p_ref`** (`live_breadth_backfill.py`): emits `np.nan` on anomalous split/div and initializes `p_ref` column on empty df.
- **Exhaustive rounding proof**: 1.2M cases (`0.01..2000.00` × `±10%/±20%/±30%`) gave **0 mismatches** vs `Decimal` `ROUND_HALF_UP`.

## Validation
- `pytest`: v11 + breadth + audit + continuity + architecture tests all PASS; `live_breadth_backfill.py` = 696L (`<= 710L`), `continuity.py` = 297L.
- Live 5Y DB audit: `5,570 / 5,570` scanned (`0` missing), `0` jumps `>= 50`, `2026-12-29` live vs backfill exact match (`zt=60 / dt=16 / broken=23.08%`).
