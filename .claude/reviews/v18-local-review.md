# ECC Local Code Review — v18 (Explicit Subject-Qualified Curve Legends)

- **Reviewed**: 2026-12-30
- **Reviewer**: Independent `code-reviewer` subagent (`af1bbbdf-8ed5-4b35-9ec9-91b2f014009f`)
- **Commit range reviewed**: `80192cf..9da1fa6`
- **Decision**: **APPROVE WITH COMMENTS** (0 CRITICAL · 0 HIGH · 1 MEDIUM · 4 LOW — all actionable items resolved below)

## Findings & Resolutions

### MEDIUM
1. **Stale warmup fallback `SINGLE_CURVE_LABELS["M3.24"]`** (`src/stock_monitor/domain/trace_spec.py:19`)
   - **Resolution**: Updated `M3.24` to `("泛科技20日量价相关性", "Broad Tech 20D VPC")` and `M4.31` to `("红利250日回撤", "Div 250D Drawdown")`.

### LOW
2. **Asymmetric legends on closely related cards** (`tech_offense.py`, `dividend_defense.py`)
   - **Resolution**: Qualified `M3.22` (`科创成交PCR`/`STAR Vol PCR`, `科创25D偏度`/`STAR 25D Skew`), `M3.25` (`5D Tech Net Buy`), and `M4.31` (`Div 250D Drawdown`, `红利60日长债Beta`/`Div 60D Bond Beta`).
3. **Trace copy & plan filename consistency** (`signal_label_traces.py`, `.claude/plans/v18-*.plan.md`)
   - **Resolution**: Qualified `("M3.20", "llt_slope")` with `泛科技` / `Broad Tech`, fixed plan path to `entries_m3.py`, and expanded `test_v18_explicit_curve_legend_labels.py` to assert EN catalog text, `signal_labels` `M3.19/bias`, and `get_single_curve_labels` fallbacks.
