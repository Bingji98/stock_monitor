# Plan — v15: Dual-Layer First-Principles Refactor of M5.33 (Futures Style & Duration Compass)

- **Date**: 2026-12-30
- **Base Commit**: `b355ad7`
- **Loop**: `ecc:plan` → `ecc:tdd-workflow` (RED → GREEN → Refactor) → `ecc:code-review` → push `origin/main` → recompute live snapshot & restart `http://127.0.0.1:8050/`

## 1. Independent Empirical Verification Summary (`data/stock_monitor.db`, 2022-07 ~ 2026-12, N=1,077)
- `IM` near-month (`front_dte <= 2` roll) daily basis diff std = **`11.74%`** vs far-quarter (`DTE 45..142`) = **`2.11%`** (5.6x noise reduction; `1,077/1,077` 100% valid).
- `IH` near-month daily basis diff std = **`8.61%`** vs far-quarter = **`1.41%`** (6.1x noise reduction; `1,077/1,077` 100% valid).
- Old `TL > SMA20 OR TL > TL[-10]` fire rate = **`69.3%`** vs strict `TL > SMA20 & > SMA60` = **`56.9%`** (bond weak `TL < SMA20` = `35.8%`).
- Monotonic 20D forward spread (`000993.CSI` TMT − `H00922.CSI` Dividend):
  - `Growth / Small-Cap Tech` (`27.5%`): **`+3.38%`** (`tech +4.29%`, `div +0.91%`)
  - `Balanced` (`13.3%`): **`+1.07%`**
  - `Defensive / Large-Cap Dividend` (`30.6%`): **`+0.07%`**
  - `Defensive / Systemic Hedge Stress` (`28.6%`): **`-2.11%`** (`tech -1.13%`, `div +0.98%`)

## 2. Scope & Explicit Boundaries
- **In scope**: Refactor `M5.33` to Dual-Layer design (Layer 1 orthogonal 3-factor style vote + Layer 2 causal 1Y market far-basis hedge stress veto gate) across `smart_money.py`, `barbell.py`, `trace_spec.py`, `entries_m5_m6.py`, `i18n.py`, and unit tests.
- **Explicitly out of scope (keep frozen)**:
  - `M2.09` / `M2.10` near-month roll policy (`DTE <= 2`) — `M5.33` switches directly to far-quarter contracts (`far_basis_map`) and is fully decoupled from near-month delivery noise.
  - `dividend_defense.py` `DIV_ENTRY_TECH_ROTATION` checklist (`smart_meta["tl_10d_up"]` remains preserved for backward compatibility).

## 3. Exact Design
### Layer 1: Three Orthogonal Style-Vote Factors
1. **F1 Price Style Trend**: `IM/IH` spot price ratio (`spot_price`, falling back to `front_price` if missing) vs `SMA20`: `> SMA20` → Growth (`+1`), `<= SMA20` → Defense (`+1`).
2. **F2 Far-Quarter Relative Basis Momentum**: `RelBasis = IM_far - IH_far` (unified direction: up = small-cap stronger), `SMA5(RelBasis)` vs `SMA20(RelBasis)`: `SMA5 > SMA20` (and NOT stressed) → Growth (`+1`), else → Defense (`+1`). Cancels dividend-calendar drift & structural hedge-stock drift automatically.
3. **F3 Long-Bond Duration Trend**: Roll-adjusted 30Y `TL` (falling back seamlessly to 10Y `T` when `TL` history < 60 bars): `> SMA20 & > SMA60` → Defense (`+1`); `< SMA20` → Growth (`+1`, bond-bear headwind for bond-proxy dividend); middle band → neutral (`0` to both).

### Layer 2: Market-Wide Far-Quarter Hedge Stress Gate (Absolute Risk Dimension)
- `MktBasis = 0.5 * (IM_far + IH_far)`, `MktBasis_5D = SMA5(MktBasis)`, `MktBasis_20D = SMA20(MktBasis)`.
- Causal 1Y rolling percentile `mkt_pct_1y = rolling_percentile_causal(MktBasis_5D, window=250, min_periods=60)`.
- `hedge_stress_gate = (mkt_pct_1y <= 20.0) or (mkt_pct_1y <= 25.0 and MktBasis_5D < MktBasis_20D)`.
- Decision table:
  - If `hedge_stress_gate`:
    - If `(not f1_growth) or def_votes >= 2` → **`Defensive / Systemic Hedge Stress`** (`SignalState.WARNING`)
    - Else → **`Balanced`** (`SignalState.NEUTRAL_HOLD`, blocks dead-cat-bounce Tech chase)
  - Else if `growth_votes >= 2 and def_votes <= 1 and f1_growth` → **`Growth / Small-Cap Tech`** (`SignalState.BULLISH_ENTRY`)
  - Else if `def_votes >= 2` → **`Defensive / Large-Cap Dividend`** (`SignalState.NEUTRAL_HOLD`)
  - Else → **`Balanced`** (`SignalState.NEUTRAL_HOLD`)

### Sub-Series & Localization
- `sub_series` on `M5.33`:
  1. `im_ih` (`IM/IH比价` / `IM/IH Ratio`, `x`, left axis)
  2. `im_ih_far_basis` (`IM-IH远季基差差(5D)` / `IM-IH Far Basis (5D)`, `pp`, right axis)
  3. `mkt_far_basis` (`全市场远季基差(5D)` / `Market Far Basis (5D)`, `%`, shares right axis `%`/`pp`)
  4. `tl30` (`30Y国债TL` / `30Y TL`, `RMB`, extra axis)
- Preserve `smart_money.py <= 710` lines (currently `702L`, add only `+4L` to export far-basis series in `meta`, keep pure compass logic in `barbell.py`).

## 4. Files to Edit / Create
- `src/stock_monitor/modules/smart_money.py` (export `im_ih_far_basis_series` & `mkt_far_basis_series` in `meta`, keep `<= 710L`)
- `src/stock_monitor/modules/barbell.py` (extract pure `evaluate_futures_style_compass` helper + wire new `M5.33` 4-state output, sub-series, and diagnostic `extra`)
- `src/stock_monitor/domain/trace_spec.py` (update `M5.33` trace signal rules for `im_ih_far_basis` and `mkt_far_basis`)
- `src/stock_monitor/catalog/entries_m5_m6.py` (update `M5.33` formula, data_source, meaning, signals)
- `src/stock_monitor/i18n.py` (add `Defensive / Systemic Hedge Stress` ZH/EN copy & factor diagnostic notes)
- `tests/unit/test_v15_m533_dual_layer_compass.py` (new 6-scenario TDD suite)
- `tests/unit/test_full_design_and_doc_consistency.py` & `tests/unit/test_full_indicator_units_dedup_and_panels.py` (align updated `M5.33` doc/unit assertions)
