# Code Review — v12 (`git diff 88fef19..e98711f`)

- **Reviewer**: Independent `code-reviewer` subagent (`0d3dc5f4-65db-4eca-8c9d-97e5c8cae944`)
- **Verdict**: `APPROVE`
- **Summary**: 0 CRITICAL, 0 HIGH, 0 MEDIUM, 2 LOW (both resolved in follow-up polish commit).

## Findings & Resolutions
1. **LOW — Restored EN data-source parity, broker contrast note assertions, and regex guards** (`tests/unit/test_v10_float_turnover_caliber.py`):
   - Restored `LTSZ`/`p[44]` check on EN `M1.06`.
   - Restored positive checks for `券商狭义自由流通换手率` / `大股东长期锁仓` / `0.5` (ZH) and `broker narrow free-float turnover` / `>5%` / `0.5` (EN).
   - Added `自由流通市值换手` negative check and regex guards `(?<!总)流通市值换手` and `(?<!total )float turnover`.
   - Added exact threshold boundary assertions (`1.0 -> BULLISH_ENTRY`, `1.36 -> NEUTRAL_HOLD`, `2.8 -> WARNING`).
2. **LOW — Guarded non-dict `thresholds["broad"]` and tested fallback/labels** (`src/stock_monitor/domain/chart_spec.py`, `tests/unit/test_v10_float_turnover_caliber.py`):
   - Updated `M1.06` dynamic branch to `broad = th.get("broad") if isinstance(th.get("broad"), dict) else {}`.
   - Added assertions for `ref_lines` labels (`1%地量`/`1% Dry`, `2.8%高换手`/`2.8% Hot`, custom `1.15`/`2.65`), `broad=None` fallback, and omitted `cfg` fallback.

## Non-Blocking Notes (Out of Scope)
- `src/stock_monitor/data/sources/demo_source.py` retains legacy synthetic turnover fixtures (`2.6 ± 0.6`); left untouched per minimal scope.
- `src/stock_monitor/catalog/entries_m1.py` sits at `700` lines (`<= 710`, 10 lines remaining); consider splitting on future edits.
- Formula identifiers `Float_Turnover_t` / `Float_Turnover_%` in `entries_m1.py` remain paired with `Total_Float_MV_t`.

## Reviewer Verification
- Confirmed zero changes in frozen files (`sqlite_store.py`, `data/sources/`, `entries_m5_m6.py`, `microstructure.py`, `web/`, `signals.py`).
- Verified `data/stock_monitor.db` 3Y/5Y `free_float_turnover_pct` percentiles (`N=750`: P10=`1.01%`, P90=`2.74%`; `N=1350`: P10=`1.01%`, P95=`2.79%`; latest `2026-12-29`=`1.359%`).
- Zero stale `M1.06` `1.6`/`4.8` or unprefixed `流通市值换手`/`float turnover` references remain across repo.
- Reviewer pytest checks passed: `16 passed` + `6 passed` (`22` total).
