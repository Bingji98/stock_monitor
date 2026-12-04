# ECC Local Code Review Report (`ecc:code-review`)

- **Date**: 2026-12-04
- **Reviewer**: `code-reviewer` subagent + Lead Agent Remediation Pass
- **Scope**: All 35 modified/added files across `src/stock_monitor/`, `config/universe.yaml`, `tests/unit/test_full_indicator_units_dedup_and_panels.py`, and docs.

## 1. Security & Architecture Invariants

- **XSS / DOM Safety**: PASS — Zero `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, or `eval` across all `.js` and `.html` files; all DOM construction uses `el()` / `svgEl()` + `textContent`.
- **SQL Injection & Secrets**: PASS — Parameterized bindings exclusively; zero hardcoded credentials or tokens.
- **File Modularity (`< 800` lines)**: PASS — Maximum file length in `src/` is `728` lines (`live_margin_sync.py`); maximum JS file is `719` lines (`indicator_chart.js`).
- **Python Comment Discipline**: PASS — Zero emojis in Python source comments.

## 2. Findings Identified & Remediated

| Severity | Location | Finding | Resolution |
| :--- | :--- | :--- | :--- |
| **HIGH** | `src/stock_monitor/data/sources/live_breadth_backfill.py:474` | `.bfill()` on newly added 40D rolling `pairwise_corr` backfilled post-warmup correlation onto warmup days `0..38`. | Removed `.bfill()` (`pd.Series(pcorr_merged).ffill().fillna(0.30).to_numpy()`) and added warmup `iloc[0] == 0.30` regression assertion. |
| **MEDIUM** | `unit_registry.py:32-33`, `indicator_chart.js:38,48`, `axis_scale.js:19` | English `"100M"` treated as tight/tick suffix produced fused strings like `"50.00100M"` and `"50.0100M"`. | Set `tight_suffix=False, show_on_axis_tick=False` for `"yi"`/`"100M"`, removed `"100M"` from `tightUnits`, and added `"100M"` to `NON_TICK_UNITS` (tested in Node ESM). |
| **MEDIUM** | `time_series_chart.js:215-236,385` | Multi-curve `renderScissorsChart` lacked empty `values` guard, mis-sliced `allDates` when `allDates.length > totalLen`, and checked `!== null` instead of `Number.isFinite(...)`. | Added `if (totalLen === 0)` guard, right-aligned shorter trace arrays, sliced `allDates.slice(-effN)`, and guarded `Number.isFinite(focusTc.yAtIdx[idx])`. |
| **MEDIUM** | `src/stock_monitor/modules/tech_offense.py:437-441` | `std(axis=1, ddof=0)` emitted synthetic `0.0` dispersion on historical dates with only 1 active track. | Masked rows with `.where(ret_mat.notna().sum(axis=1) >= 2)` before `.dropna()`. |
| **LOW** | `src/stock_monitor/modules/dividend_defense.py:289` | `tr_c / tr_c.shift(60)` lacked `safe_denom(...)` zero-denominator protection. | Wrapped shifted denominators with `safe_denom(...)`. |
| **LOW** | `turnover_chart.js:36-46,66` & `i18n.py:204,342,475` | Empty array `[]` truthiness on MA fallbacks, unused `subShares` property, and `%` instead of `pp` in `M4.27` spread text. | Checked `.length` explicitly, removed unused `subShares`, and updated `M4.27` spread text to `pp`. |

## 3. Final Verdict

- **CRITICAL**: `0`
- **HIGH (Unresolved)**: `0` (1 fixed & regression-tested)
- **MEDIUM (Unresolved)**: `0` (3 fixed & regression-tested)
- **LOW (Unresolved)**: `0` (2 fixed)
- **Verdict**: **APPROVE**
