# TDD Evidence Report: A-Share Quant Cockpit Audit Remediation

- **Date**: 2026-12-02
- **Plan Reference**: `.claude/plans/audit-remediation.plan.md`
- **Workflow**: `ecc:plan` → `ecc:tdd-workflow` (RED → GREEN → REFACTOR) → `ecc:code-review`

## 1. RED → GREEN Verification Ledger

| Batch | RED Commit | GREEN Commit | Test Suite | Defects Covered | Runtime RED Proof | GREEN Result |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Batch 1 (P0)** | `dcb66ff` | `beccca2` | `tests/unit/test_audit_p0.py` | `A1` demo/live SQLite isolation, `A2` incremental slice safety & live observation preservation, `D1` `000922.CSI` price vs `H00922.CSI` total-return separation, `D3` `qfq`-anchored RMB `price` & `2×ATR` volatility reference | `4 failed` (runtime `AssertionError` on overwritten live bars, mutated historical margin/turnover, conflated total-return vs price return, and `3149.19` inflated `hfq` stop price) | `4 passed` |
| **Batch 2 (P1 Data & Derivatives)** | `b362bce` | `2c00fbd` | `tests/unit/test_audit_p1_data_and_derivatives.py` | `A3` Mainland holidays + `HKEX/SGX` macro session alignment, `A4` always-fetch `hfq` on incremental equity pulls, `A5` live `is_st` detection, `B1` strict `0 <= adv + dec <= total` conservation, `B2` `NULL` unobserved historical cross-sections/options (`allow_static_signal`), `B3` `margin_net_buy_yi` vs `etf_shares_daily` separation, `B4` Amihud cross-sectional median, `B5` mutually exclusive `000993+000994` TMT turnover & 4 distinct sector `ma20_pct`, `C1` CFFEX contract-matched OI (`0 <= top20 <= total_oi`), `C2` dated CFFEX & `01/05/09` commodity contracts + holiday-rolled expiry, `C3` chained NHCI, `C4` `CN30Y-CN10Y` curve slope, `C5` `M2.16` 5D offshore composite score, `C6` 10-pair dual-listed `HSAHP` | `9 failed` (runtime `AssertionError` on holiday inclusion, pre-close `HSTECH` leakage, `top20 > total_oi`, constant `0.95` PCR, duplicate TMT sector breadth, and mismatched `M2.16` score) | `9 passed` |
| **Batch 3 (P1/P2 Portfolio, Charts & Catalog)** | `ca640e0` | `3d563b1` | `tests/unit/test_audit_p1_portfolio_and_charts.py` | `D2` `H00922/000922` trailing realized dividend yield wording, `D4` `0.0` vs `None` explicit guards, `D5` 3-factor basis vote + `DUAL_OVERHEAT_DEFENSE` (`15/25/60`) + honest `None` `M5.34` percentiles, `D6` exact Euler covariance risk contribution $w_i(\Sigma w)_i / (w^\top \Sigma w)$, `D7` `>=751`-bar `ret_750d_pct` gate + `1:1` `series_dates` / `rrg_trail_dates` pairing, `D8` daily equal-weighted tech returns `(1 + mean_ret).cumprod()`, `Sec 三` calibrated `000922` / catalog / volatility-reference wording | `6 failed` (runtime `AssertionError` on inverse-vol ignoring correlation `ρ=-0.6`, dual-overheat allocating 55% into crowded dividend, `ret_750d_pct` masquerading 120 bars as 3Y, `iloc[0]` weight drift, and uncalibrated wording) | `6 passed` |
| **Batch 4 (`ecc:code-review` Hardening)** | `f122660` | *(Code-Review GREEN commit)* | `tests/unit/test_code_review_regressions.py` | `CR1` legacy SQLite `NOT NULL` table-rebuild migration, `CR2` consistent front-contract CFFEX `total_oi` scale across incremental/full syncs, `CR3` `hfq` transient failure preserving prior `adj_factor`, `CR4` `active_scenario` reset to `live` + intraday `000922` chaining onto `H00922`, `CR5` `lmt < lookback_bars` cutoff + `latest_date` observation preservation + `H00922` EOD `open/high/low` fill | `4 failed` (`IntegrityError` on legacy `NOT NULL` schema, `+83%` CFFEX OI jump, `adj_factor` reset to `1.0`, missing intraday `H00922` tail) | `4 passed` |

## 2. Regression & Coverage Gate

- **Total Pytest Suite**: `66 passed, 0 failed`
- **Frontend JS Syntax Check**: `9/9 ES modules passed node --check`
- **Coverage Gate (`scripts/check_coverage.py`)**: Verified `>= 85%` statement coverage across `src/stock_monitor`.
