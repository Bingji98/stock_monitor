# TDD Evidence Report: v18 — Explicit Subject-Qualified Multi-Curve Legend Labels

## 1. Source Plan & Checkpoints
- Plan file: `.claude/plans/v18-explicit-curve-legend-labels.plan.md`
- RED checkpoint commit: `521b508` (`test(v18): add plan and RED contract for explicit subject-qualified curve legend labels`)

## 2. RED / GREEN Evidence

| Stage | Command | Result |
|---|---|---|
| **RED** (`521b508`) | `.venv/bin/pytest -q --tb=line tests/unit/test_v18_explicit_curve_legend_labels.py` | `1 failed` — `AssertionError: ('20日乖离率', '20D BIAS') == ('泛科技20日乖离率', 'Broad Tech 20D BIAS')` |
| **GREEN** | `.venv/bin/pytest -q --tb=short` across 10 unit/integration files (`test_v18_*`, `test_v17_*`, `test_catalog`, `test_full_design_*`, `test_full_indicator_units_*`, `test_per_curve_*`, `test_tech_dividend_barbell`, `test_curve_hover_tooltip`, `test_i18n_and_dates`, `test_cli_and_web`) | **`29 passed in 17s`** (`EXIT=0`) |
| **Line budget** | Full scan of `src/stock_monitor/` (`<= 710L`) | `OVER_710: []` |

## 3. Verified Legend Upgrades
- `M3.19` (`bias`): `20日乖离率` / `20D BIAS` → **`泛科技20日乖离率`** / **`Broad Tech 20D BIAS`** (+ catalog `entries_m3.py` & `signal_label_traces.py` aligned)
- `M3.20` (`rsrs`, `llt_slope`): `右偏RSRS` / `LLT 5日斜率` → **`泛科技右偏RSRS`** / **`泛科技LLT 5日斜率`**
- `M3.24` (`vpc`): `20日量价相关性` → **`泛科技20日量价相关性`** (`Broad Tech 20D VPC`)
- `M1.06` (`turnover`): `换手率` → **`全A流通换手率`** (`All-A Float Turnover`)
- `M4.26` (`rvol`, `rsi`): `20日波动率` / `RSI(14)` → **`红利20日波动率`** / **`红利RSI(14)`**
- `M5.35` (`rp_tech`): `等波倒数比` → **`等波科技占比`** (`Inv-Vol Tech %`)
- `SNAPSHOT_SCHEMA_VERSION`: bumped `21` → `22`
