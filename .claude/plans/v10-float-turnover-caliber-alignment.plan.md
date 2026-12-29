# Plan: v10 Float Turnover Caliber Alignment (Plan A — Minimal Naming & Docs Sync)

**Source Request**: Verify that `M1.06` (`free_float_turnover_pct`) is computed from total **float market cap** (EastMoney `LTSZ` / Tencent `p[44]`, NOT excluding >5% locked shareholder stakes) and align all user-facing indicator titles, formulas, explanations, module text, and docs to **流通市值换手率 / Float Turnover** while keeping thresholds (`turnover_ice: 1.6`, `turnover_overheat: 4.8`), DB column names, API field names (`free_float_turnover_pct`), data ingestion, and scoring logic strictly unchanged.
**Complexity**: Small (5 source/doc files + 1 contract test file, zero breaking changes)

## Verification of Diagnosis
- `src/stock_monitor/data/sources/live_margin_sync.py:168,229` computes `100.0 * tot_mkt / ltsz_causal` from EastMoney `RPTA_RZRQ_LSHJ` `LTSZ` (total float market cap).
- `src/stock_monitor/data/sources/live_breadth_backfill.py:247` pulls Tencent `p[44]` (total float market cap).
- Live 5Y SQLite distribution (`data/stock_monitor.db`, 1,350 sessions):
  - `P0=0.73%`, `P25=1.19%`, `P50=1.45%`, `P75=1.91%`, `P90=2.45%`, `P100=4.42%` (latest `2026-12-29`: `1.359%`).
  - `<= 1.6%` (`turnover_ice`): **61.0%** of sessions; `>= 4.8%` (`turnover_overheat`): **0.0%**.
  - `[1.4%, 2.3%]` captures **41.7%** of sessions (vs `[2.2%, 3.8%]` only **16.0%**).

## Files to Change
| File | Action | Scope |
|---|---|---|
| `src/stock_monitor/catalog/entries_m1.py` | UPDATE | `M1.06` title/tagline/data_source/meaning/formula/signals (`1.4%~2.3%`, ~0.5x note, `LTSZ / p[44]`, `Float_Turnover_t`); `M1.09` data_source & formula symbol; `M1.12` meaning references |
| `src/stock_monitor/modules/broad_market.py` | UPDATE | `M1.06` `name`, 3 `liq_txt` messages, and comment; `M1.09` comment (logic & thresholds untouched) |
| `README.md` | UPDATE | Module 1 table: `自由流通换手` -> `流通市值换手` |
| `README.en.md` | UPDATE | Module 1 table: `free-float turnover` -> `float turnover` |
| `docs/architecture.md` | UPDATE | Module 1 table: `free-float turnover` -> `float turnover` |
| `tests/unit/test_v10_float_turnover_caliber.py` | CREATE | TDD contract tests verifying aligned wording, unchanged thresholds/field names, and zero stale `自由流通换手`/`free-float turnover` copy in `entries_m1.py`, `broad_market.py`, `README*.md`, `docs/architecture.md` |

## Explicitly Out of Scope
- `config/indicators.yaml` (`turnover_ice: 1.6`, `turnover_overheat: 4.8`)
- DB column / API field `free_float_turnover_pct` and live ingestion code
- `free_float_mv` basket-weighting descriptions (`entries_m5_m6.py`, etc.)
