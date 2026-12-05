# ECC Local Code Review Report (`ecc:code-review` — Plan A Schema v13)

- **Date**: 2026-12-05
- **Reviewer**: `code-reviewer` subagent (`aa3b6250-cab3-41e8-8fde-d43885ee7ff1`) + Lead Agent Remediation Pass
- **Scope**: All 22 modified/added files for **Plan A: Dual Top Liquidity Concentration Hero Charts (`#pareto-conc-chart` & `#index-tier-chart`)**.

## 1. Security, Quant & Repository Invariants

- **Security**: PASS — Zero `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, or `eval`; parameterized SQL bindings and literal DDL migrations (`top1_conc_pct`, `top10_conc_pct`, `bottom50_conc_pct`).
- **Quant & Causal Math**: PASS — Exact single-pass ascending `np.sort` Pareto slicing (`Top 1% / 5% / 10%` & `Bottom 50%`); unobserved historical dates remain `NULL` (`None`); `micro_cap_share_pct` emits `None` whenever any constituent cap-tier index (`000300.SH`, `000905.SH`, `000852.SH`) is missing or zero.
- **File Modularity (`< 800` lines)**: PASS — Maximum file in `src/` is `736` lines (`live_margin_sync.py`); `concentration_chart.js` is `501` lines.
- **Bilingual EN/ZH Parity & Pandas 3.0+ CoW**: PASS — 100% key parity across `I18N.zh` / `I18N.en`, zero chained assignments, zero Python comment emojis.

## 2. Findings Identified & Remediated

| Severity | Location | Finding | Resolution |
| :--- | :--- | :--- | :--- |
| **LOW** | `src/stock_monitor/web/static/js/charts/concentration_chart.js:298,468` | `describeHit` defaulted tooltip verdict badge to "Balanced" when hovering an unobserved historical `null` session. | Added `hasParetoObs` / `hasTierObs` guards to display `L.signals.warmup` (`#94a3b8`) when all verdict metrics at `idx` are `null`. |

## 3. Final Validation & Verdict

- **Pytest & Coverage Gate (`scripts/check_coverage.py`)**: `108 passed, 0 failed`, coverage `92.4% >= 85.0%`.
- **JS Syntax (`node --check`)**: `15/15` modules passed.
- **CRITICAL / HIGH / MEDIUM / LOW (Unresolved)**: `0 / 0 / 0 / 0`
- **Verdict**: **APPROVE**
