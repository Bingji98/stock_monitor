# Plan: v19 — Plot `CU/AU 20D MA` Same-Axis Curve & Surface MA20 Numeric Comparison on `M2.19`

**Complexity**: Small (focused single-indicator visual & diagnostic parity upgrade)
**Loop**: `ecc:plan` → `ecc:tdd-workflow` → `ecc:code-review` → push `origin/main` → restart `http://127.0.0.1:8050/`

## 1. Requirements Restatement
- **What the backend already does**: `build_m219_macro_commodity_clock()` (`modules/_learning_indicators.py`) computes `cu_au_ma20 = cu_au_s.rolling(20, min_periods=10).mean()` and compares `cur_ratio` against `ratio_ma20` to emit `BULLISH_ENTRY` / `WARNING` / `NEUTRAL_HOLD`.
- **What was missing on the frontend**: `sub_series` omitted the `cu_au_ma20` curve, and neither EN/ZH interpretations nor `extra` printed the numeric `MA20` level (`vs MA20 xxx`), making it impossible to see on the chart whether `CU/AU` is above or below its 20D moving average.
- **v19 Deliverables ("后台拿什么判，前台就画什么")**:
  1. Export `cu_au_ma20` (`铜金比 20D均线` / `CU/AU 20D MA`, `unit="x"`, color `#fb7185`) right beside `cu_au` (`unit="x"`, color `#f59e0b`) in `M2.19` `sub_series` so `indicator_chart.js` plots both on the exact same left `x` Y-axis.
  2. Export `extra["cu_au_ma20"]` (2dp, `None` during `<10` warmup), attach explicit `cu_au` signal (`> MA20` bullish, `< MA20` warning, else neutral/warmup) and `cu_au_ma20` anchor signal (`neutral_hold`/`warmup`), and include `vs MA20 {ratio_ma20:.1f}x` in EN `interpretation`.
  3. Surface `vs 20D均线 {ma20:.1f}倍` / `vs MA20 {ma20:.1f}x` in `i18n.py` (`_fmt_zh_reading`, `_fmt_zh_context_note`, `_fmt_en_context_note`).
  4. Add bespoke trace labels for `("M2.19", "cu_au")` and `("M2.19", "cu_au_ma20")` in `domain/signal_label_traces.py`.
  5. Update `M2.19` catalog formula in `catalog/entries_learning.py` to include `MA20_t = SMA_20(CopperGold)_t` and bump `SNAPSHOT_SCHEMA_VERSION = 23` in `domain/signals.py`.

## 2. Files to Change
- `src/stock_monitor/modules/_learning_indicators.py`
- `src/stock_monitor/domain/signal_label_traces.py`
- `src/stock_monitor/i18n.py` (keep `<= 710L`; currently `688L`, add `<= 14L`)
- `src/stock_monitor/catalog/entries_learning.py`
- `src/stock_monitor/domain/signals.py` (`SNAPSHOT_SCHEMA_VERSION = 23`)
- `tests/unit/test_v19_m219_cu_au_ma20_overlay.py`
