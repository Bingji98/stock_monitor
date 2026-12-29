# Plan: v12 Total Float Turnover Naming & LTSZ-Calibrated Thresholds

**Source Request**: Follow up on v10 Plan A per independent review feedback:
1. Rename `M1.06` / `M1.09` / `M1.12` and docs from `流通市值换手率` / `Float Turnover` to **`总流通市值换手率`** / **`Total Float Turnover`** so readers never confuse it with broker narrow free-float turnover (`3%–5%`).
2. Recalibrate `config/indicators.yaml` `turnover_ice: 1.6 -> 1.0` and `turnover_overheat: 4.8 -> 2.8` based on real 3Y/5Y `LTSZ` distribution (`1.0%` ≈ `P10` [`8.8%` 3Y / `9.3%` 5Y]; `2.8%` ≈ `P91` 3Y / `P95` 5Y), fixing the `1.4%–1.6%` overlap noted in v10 review.
3. Make `domain/chart_spec.py` dynamically derive `M1.06` chart reference lines from `cfg.thresholds["broad"]` (matching `M1.03`, `M1.08`, `M3.17`).

## Live Empirical Distribution (`data/stock_monitor.db`)
- **3Y (`750d`)**: `P10=1.01%`, `P25=1.38%`, `P50=1.81%`, `P75=2.26%`, `P90=2.74%`, `P95=2.99%`, `P100=4.42%` (`ice=1.0%`: `8.8%`, `overheat=2.8%`: `8.8%`, `mid`: `82.4%`).
- **5Y (`1350d`)**: `P10=1.01%`, `P25=1.19%`, `P50=1.44%`, `P75=1.91%`, `P90=2.44%`, `P95=2.79%`, `P100=4.42%` (`ice=1.0%`: `9.3%`, `overheat=2.8%`: `4.9%`, `mid`: `85.9%`).
- Latest `2026-12-29`: `1.359%` → transitions cleanly from false `bullish_entry` (`≤ 1.6%`) to `neutral_hold` (`1.0% < 1.36% < 2.8%`).

## Files to Change
- `config/indicators.yaml`: `turnover_ice: 1.0`, `turnover_overheat: 2.8`
- `src/stock_monitor/domain/chart_spec.py`: dynamic `M1.06` `RefLineSpec` from `cfg.thresholds["broad"]` + `1.0`/`2.8` defaults
- `src/stock_monitor/catalog/entries_m1.py`: `总流通市值换手率` / `Total Float Turnover`
- `src/stock_monitor/modules/broad_market.py`: `All-A Total Float Turnover & Amihud Illiquidity` & `Total float turnover` messages; fallback `cur_turn` `2.5 -> 1.45`
- `README.md`, `README.en.md`, `docs/architecture.md`: sync `总流通市值换手` / `total float turnover`
- `tests/unit/test_v10_float_turnover_caliber.py`: update contract assertions to v12 spec (keeps single source of truth)

## Explicitly Out of Scope
- DB column / API field `free_float_turnover_pct` (kept for backward compatibility)
- Data sources (`LTSZ` / `p[44]`) and `entries_m5_m6.py` `free_float_mv` descriptions
