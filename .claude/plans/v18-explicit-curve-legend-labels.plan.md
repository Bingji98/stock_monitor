# Plan: v18 — Explicit Subject-Qualified Multi-Curve Legend Labels (`M3.19` & Full-Dashboard Audit)

**Complexity**: Small (surgical legend/copy clarification across 6 multi-curve indicators + schema bump)
**Loop**: `ecc:plan` → `ecc:tdd-workflow` → `ecc:code-review` → push `origin/main` → restart `http://127.0.0.1:8050/`

## 1. Requirements Restatement
- **Primary user bug**: On `M3.19`, three curves explicitly name their index (`泛科技超额RS`, `A股科技RS`, `港股恒科RS`), while the fourth curve is ambiguously labeled `"20日乖离率"` / `"20D BIAS"`, leaving users unable to tell which index (or RS curve) it measures without reading `tech_offense.py`. Rename to **`"泛科技20日乖离率"`** / **`"Broad Tech 20D BIAS"`** and clarify in `M3.19` catalog & trace descriptions.
- **Full 49-indicator legend audit**: Simultaneously tighten the other 5 subject-ambiguous multi-curve legends found across the dashboard:
  - `M1.06` (`turnover`): `"换手率"` / `"Turnover"` → `"全A流通换手率"` / `"All-A Float Turnover"`
  - `M3.20` (`rsrs`, `llt_slope`): `"右偏RSRS"` / `"LLT 5日斜率"` → `"泛科技右偏RSRS"` / `"泛科技LLT 5日斜率"` (`"Broad Tech RSRS (z)"` / `"Broad Tech LLT 5D %"`)
  - `M3.24` (`vpc`): `"20日量价相关性"` → `"泛科技20日量价相关性"` (`"Broad Tech 20D VPC"`)
  - `M4.26` (`rvol`, `rsi`): `"20日波动率"` / `"RSI(14)"` → `"红利20日波动率"` / `"红利RSI(14)"` (`"Div 20D Vol"` / `"Div RSI(14)"`)
  - `M5.35` (`rp_tech`): `"等波倒数比"` / `"Inv-Vol %"` → `"等波科技占比"` / `"Inv-Vol Tech %"`
- Bump `SNAPSHOT_SCHEMA_VERSION = 22` in `domain/signals.py` so cached live snapshots automatically refresh with the clarified legend labels.

## 2. Files to Change
- `src/stock_monitor/modules/tech_offense.py` (`M3.19`, `M3.20`, `M3.24`)
- `src/stock_monitor/modules/broad_market.py` (`M1.06`)
- `src/stock_monitor/modules/dividend_defense.py` (`M4.26`)
- `src/stock_monitor/modules/barbell.py` (`M5.35`)
- `src/stock_monitor/domain/signal_label_traces.py` (`M3.19/bias` text alignment)
- `src/stock_monitor/catalog/entries_m3_m4.py` (`M3.19` BIAS subject clarification)
- `src/stock_monitor/domain/signals.py` (`SNAPSHOT_SCHEMA_VERSION = 22`)
- `tests/unit/test_v18_explicit_curve_legend_labels.py` (RED/GREEN contract test)
