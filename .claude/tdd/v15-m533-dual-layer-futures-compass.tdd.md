# TDD Report — v15: Dual-Layer First-Principles Refactor of M5.33 (Futures Style & Duration Compass)

- **Date**: 2026-12-30
- **Plan**: `.claude/plans/v15-m533-dual-layer-futures-compass.plan.md`
- **Base Commit**: `b355ad7`
- **RED Checkpoint Commit**: `30c5d62`

## Scope Delivered
1. **Far-Quarter Basis Series Export** (`src/stock_monitor/modules/smart_money.py`, `708L <= 710L`):
   - Exported `im_ih_far_basis_series` (`IM_far - IH_far`) and `mkt_far_basis_series` (`0.5 * (IM_far + IH_far)`) in `meta`, preserving legacy `ih_im_basis_spread`, `ih_im_basis_series`, and `tl_10d_up` for backward compatibility (`dividend_defense.py` untouched).
2. **Dual-Layer M5.33 Compass** (`src/stock_monitor/modules/barbell.py`, `591L <= 710L`):
   - Extracted pure, unit-testable `evaluate_futures_style_compass(...)`:
     - **F1**: `IM/IH` spot price ratio (`spot_price`, falling back to `front_price`) vs `SMA20` (eliminates monthly front-contract roll jump).
     - **F2**: `RelBasis = IM_far - IH_far` 5D vs 20D mean (5.6x less expiry noise; cancels dividend-calendar & hedge-stock drift via differencing).
     - **F3**: Roll-adjusted 30Y `TL` (seamless fallback to 10Y `T` when `TL < 60` bars): `> SMA20 & > SMA60` votes Defense; `< SMA20` votes Growth (prevents bond-bear misclassification as dividend bull).
     - **Layer 2 Veto Gate**: `MktBasis = 0.5 * (IM_far + IH_far)`, causal 1Y rolling percentile (`window=250, min_periods=60`) `<= 20%` (or `<= 25%` and `SMA5 < SMA20`) vetoes `Growth`, outputting `Defensive / Systemic Hedge Stress` (`SignalState.WARNING`) or `Balanced` (`SignalState.NEUTRAL_HOLD`).
   - Upgraded `M5.33` `sub_series` to `im_ih` (`x`), `im_ih_far_basis` (`pp`), `mkt_far_basis` (`%`), and `tl30` (`RMB`), with explicit domain trace signals and full diagnostic `extra`.
3. **Trace Spec, Catalog & Bilingual i18n**:
   - `src/stock_monitor/domain/trace_spec.py` (`344L`), `src/stock_monitor/catalog/entries_m5_m6.py` (`439L`), and `src/stock_monitor/i18n.py` (`650L`) updated for all 4 states including `Defensive / Systemic Hedge Stress`.
4. **Out of Scope (Preserved)**:
   - `M2.09` / `M2.10` near-month DTE≤2 roll logic untouched.
   - `dividend_defense.py` `DIV_ENTRY_TECH_ROTATION` checklist untouched.

## RED Evidence (`30c5d62`)
- Command: `.venv/bin/pytest -v --tb=line tests/unit/test_v15_m533_dual_layer_compass.py`
- Result: `5 failed in 0.43s` (missing `evaluate_futures_style_compass`, old `2.5pp`/`5.0pp` formula in catalog).

## GREEN Evidence
- Targeted regression suite (`test_v15`, `test_full_design_and_doc_consistency`, `test_full_indicator_units_dedup_and_panels`, `test_audit_p1_portfolio_and_charts`, `test_tech_dividend_barbell`, `test_broad_and_smart_money`, `test_catalog`, `test_v2_clean_architecture_no_legacy`): **`27 passed in 10.61s`** (RC=0).
- Full repository `pytest -q --tb=short`: **`191 passed, 2 warnings in 3m39s`** (RC=0, 0 failures across every unit + integration test in the repo).
- All modified files strictly `<= 710` lines.
