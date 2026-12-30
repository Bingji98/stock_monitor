# ECC Local Code Review — v19 (`M2.19` CU/AU 20D MA Overlay)

- **Reviewed**: 2026-12-30
- **Reviewer**: Independent `code-reviewer` subagent (`8e4e4d83-0819-433a-88bd-357eb9d97066`)
- **Commit range reviewed**: `72379cc..21979e5`
- **Decision**: **APPROVE WITH COMMENTS** (0 CRITICAL · 0 HIGH · 0 MEDIUM · 3 LOW)

## Findings & Resolutions
1. **[LOW] Mixed `1dp`/`2dp` precision & `-0.0%` near MA20** (`_learning_indicators.py`, `i18n.py`)
   - **Resolution**: Standardized `CU/AU` and `MA20` display to `:.2f` (matching `decimals=2` for unit `"x"`), formatted spread to `:+.2f%`, and clamped `abs(diff_pct) < 0.005` to `0.0` so `-0.00%` never appears.
2. **[LOW] Test branch coverage** (`tests/unit/test_v19_m219_cu_au_ma20_overlay.py`)
   - **Resolution**: Added assertions for the `<MA20` `WARNING` branch, ZH `"倍"` same-axis unit parity, EN curve semantic labels, and `i18n` `None`/`0.0`/`NaN`/`Inf` `context_note == ""` guards.
3. **[LOW] `i18n.py` line budget headroom**: Currently `704L <= 710L` (noted for future context-note helper extraction if further modules are added).
