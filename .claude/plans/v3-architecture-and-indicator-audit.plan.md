# Implementation Plan: Full-Project Architecture Optimization & 51-Indicator / Live-Feed Remediation (`v2.1.0`, Schema `v15`)

## 1. Objectives & Audit Synthesis

Following a 3-track deep forensic audit (Architecture & Extensibility, All 51 Cataloged Indicators & Operators, and Live Upstream Parsers & `data/stock_monitor.db`), this plan resolves **all** identified architectural boundary leaks, metadata/threshold drifts, lookahead biases, roll-gap distortions, and live upstream feed defects under a clean `SNAPSHOT_SCHEMA_VERSION = 15` contract.

---

## 2. Track A — Clean Architecture, Strict Layering & Zero-Drift Extensibility

1. **Enforce Strict Inward Dependency Rule (`CLAUDE.md` Rule 1)**:
   - Move pure trading-session & live cache TTL policy (`is_a_share_trading_session`, `latest_completed_trading_day`, `evaluate_live_cache_policy`) from `data/sources/live_calendar_policy.py` into `data/calendar.py`.
   - Remove `web/app.py -> data/sources/live_source` direct import and delete unused re-export shims in `data/sources/live_source.py`.
   - Create `src/stock_monitor/engine/service.py` (`CockpitService` — fulfilling the documented `IngestionService` / application service boundary):
     - Centralizes `_bootstrap` (`load_app_config` + `SQLiteStore` + `UniverseStore` + `DashboardEngine`),
     - Centralizes `get_or_sync_live_snapshot`, `get_cockpit_payload`, and dynamic universe mutations (`add_sector`, `add_stock`, `remove_asset`) so `web/app.py` and `cli.py` become thin HTTP/CLI adapters without duplicating `AssetSpec` construction or reaching into `SQLiteStore` internals.
   - Decouple `data/universe_store.py` from `config.AppConfig` by accepting `base_assets: Sequence[AssetSpec]` (with optional `AppConfig` convenience extraction in `engine/service.py`).
2. **Invert `factors -> catalog` & Unify Per-Indicator Metadata (`domain/indicator_meta.py`)**:
   - Create `src/stock_monitor/domain/indicator_meta.py` holding canonical `PolarityKind`, `IndicatorMeta` (`indicator_id`, `module_id`, `category`, `polarity`, `unit`, `default_weight`, `score_mode`, `invert_direction`, `promoted_to_panel`), and `INDICATOR_META_BY_ID`.
   - Update `factors/scoring.py` to import `INDICATOR_META_BY_ID` from `domain/indicator_meta.py` (eliminating the upward `factors -> catalog` import).
   - Parameterize `domain/chart_spec.py` (`get_indicator_axis_spec(indicator_id, cfg=None)`) from `cfg.thresholds` so reference lines (`10.8%` `margin_buy_hot`, `82.0%` `ma20_breadth_overheat`, `17.5%` `tmt_crowding_ice_pct`, `-12.0%` `basis_deep_discount`) never drift from `config/indicators.yaml`.
   - Wire `cfg.windows` (`ma_short`, `ma_mid`, `ma_long`, `realized_vol_window`, `atr_window`, `rsi_window`, `sharpe_window`, `llt_period`, `rsrs_ols_window`, `rsrs_zscore_window`) and `cfg.server` / `cfg.ingest` across modules/pipelines/CLI, and remove dead YAML keys (`pe_bearish_min_pct`, `commodity_back_bullish_pct`, `storage.backend`).
3. **Eliminate Module Two-Pass Boilerplate & Frontend Hardcoding**:
   - Add `compute_series_stats(...) -> SeriesStats` in `factors/scoring.py` and shared helpers in `factors/common.py` (`extract_causal_margin_summary`, `compute_horizon_returns`, `last_finite`), removing all 10 throwaway `*_tmp` `build_indicator_reading` calls across Modules 1–5.
   - Emit `ui_meta` (`expected_schema_version`, `non_tick_units`, `thresholds`) from `/api/v1/cockpit` and compute module tab counts dynamically in `web/static/js/main.js` (`filterMatrixReadings(mod.readings).length`), eliminating hardcoded `EXPECTED_SCHEMA_VERSION`, `NON_TICK_UNITS`, and static tab counts.

---

## 3. Track B — Live Data Source & Upstream Parser Fixes

1. **Exact Corporate-Action `adj_factor` & Split-Safe `free_float_mv` (`live_source.py`, `live_breadth_backfill.py`)**:
   - Parse Tencent raw K-line corporate action records `r[6]` (`FHcontent` / `fh_sh`: cash dividend per 10 shares + bonus/transfer shares per 10 shares) directly from full 850+ bar unadjusted K-lines (`fqt=""`):
     - Eliminates the 640-bar `hfqday` truncation flatline (`212` frozen bars in 2023–2024),
     - Eliminates Tencent additive `hfq` return attenuation on high-dividend stocks (`601398.SH`, `600519.SH`),
     - Separates pure share-split multiplier `split_factor` from dividend reinvestment so historical `free_float_mv` (`cur_mv * (raw_close / split_cum_to_now) / last_px`) is 100% split-invariant (fixing BYD `002594.SZ` 3-for-1 split).
   - Expand `_build_all_a_candidate_qq_codes` to include `001400–001999`, `689009`, and BSE `bj43*/83*/87*/92*` codes, and populate `index_bars.free_float_mv` from Tencent `parts[44]` instead of synthetic `tot_amt * 38.0`.
2. **Fix `HSAHP` (`M4.29`) Raw A/H Parity & Full FX Coverage (`live_source.py`, `live_macro_sector_sync.py`)**:
   - In `_fetch_qq_kline`, when `market == "hk"` and `fqt == ""`, query `app/kline/kline?param={qq_code},day,,,{bars_n}` (raw unadjusted HKD closes) rather than forcing `,qfq`.
   - Fetch `max(lmt + 400, 1300)` FX calendar bars for `fx_susdcnh` so `USDCNH` covers the entire 3.5-year A-share window (`2023-05..present`) without leading `NaN -> 85.0` clipping, and weight pairs by split-adjusted A-share float market cap.
3. **Fix EastMoney Market Margin (`RPTA_RZRQ_LSHJ`) & Strict `T+1` Causal `M1.08` (`live_margin_sync.py`)**:
   - Switch broken `RPT_RZRQ_LSHJ` (`code 9501`) to live `RPTA_RZRQ_LSHJ`.
   - Lag `margin_buy_ratio_pct` and `margin_net_buy_yi` in `market_breadth_daily` strictly to `T+1` causal (`obs_dt < session_dt`, matching `M1.11` & `entries_m1.py`), and allow `is_incremental=True` to update newly disclosed `T-1` / `T` margin rows instead of freezing stale pre-disclosure values.
4. **Live Black-Scholes Option Surface (`CON_OP_` + Intraday CFFEX `P_OP_mo`) (`live_derivatives_sync.py`, `live_options_backfill.py`)**:
   - Compute live SSE ETF option (`510300.SH`, `588000.SH`) ATM IV and 25D Call/Put Skew directly from live `CON_OP_` mid/last prices + strike (`CON_SO_[13]`) using `_bs_iv` & `_bs_delta` with underlying dividend yield `q` (`0.026` for `510300`/`IO`, `0.011` for `000852`/`MO`, `0.005` for `588000`), eliminating reliance on Sina's frozen `CON_SO_` Greeks.
   - Add live intraday CFFEX `MO` (`000852.SH`) option chain quotes via `hq.sinajs.cn/list=P_OP_mo{yymm}{C|P}{strike}` across strikes around CSI 1000 spot (`step=100` / `50`), and never insert all-`NULL` placeholder rows into `options_daily`.
5. **Futures Roll-Safe Returns, `AU` `06/12` Main Cycle & Structured Logging (`live_derivatives_sync.py`, `live_calendar_policy.py`)**:
   - Use `06/12` main contract cycle for `AU` (Gold), check HTTP status in `_get_with_retry`, add structured `logging` across `data/sources/`, and guard against overwriting valid SQLite rows with degraded fallback constants on transient timeouts.

---

## 4. Track C — Mathematical Formula, Causality & Catalog Consistency Fixes

1. **Purge All `.bfill()` & Synthetic Constant Percentile Poisoning**:
   - Remove `.bfill()` and synthetic `.fillna(50.0 / 0.30 / 0.04 / 8.5 / 0.5)` across `live_margin_sync.py`, `live_breadth_backfill.py`, `live_derivatives_sync.py`, `provider.py`, and `smart_money.py` so unobserved warmup bars remain `NaN` (`NULL`) and never bias 750D empirical percentiles.
   - Project intraday `M1.06` `free_float_turnover_pct` via U-curve `compute_intraday_cum_fraction(now_cst)` on live intraday sessions so midday half-day volume never triggers false washed-out `BULLISH_ENTRY` signals.
2. **Roll-Gap-Safe Futures Return Operator (`operators/derivatives.py`)**:
   - Add `compute_roll_safe_futures_returns(df)` clipping/neutralizing single-day contract-switch basis jumps (when `front_dte` jumps upward at roll) so `M2.16` (`40D` stock-bond correlation & `tl_10d`), `M3.23` (`SI` 20D return), `M4.28` (`JM/J/SC` 20D trend & SMA20), `M4.31` (`60D` `TL` bond beta), and `DIV_ENTRY_TECH_ROTATION` (`TL > SMA20`) are immune to quarterly/`01-05-09` roll gaps.
3. **Exact `reconstruct_module_score_series` (`M5.34`) & `M5.35` Primary Euler Variance Share**:
   - Rewrite `reconstruct_module_score_series` (`factors/scoring.py`) using `INDICATOR_META_BY_ID` (`default_weight`, `score_mode`, `invert_direction`):
     - `contrarian_value` (`M4.31` Golden Pit) -> `100 - pct_s` (`invert_direction=True`),
     - `crowding_sweet_spot` -> vectorized `score_crowding_regime_0_100(pct_s)`,
     - Respects exact indicator weights (excluding `0`-weight cards) without artificial `.iloc[-1]` step jumps.
   - Align `M5.35` (`barbell.py`, `chart_spec.py`, `trace_spec.py`): primary series = **1:1 Equal-Capital Euler Tech Variance Share (%)** (`~75%–90%`, warning `>= 82%`), with `Inv-Vol Tech Weight (%)`, `Tech 20D Vol (%)`, and `Div 20D Vol (%)` as companion curves.
4. **Module-by-Module Formula & Catalog Synchronization**:
   - `M1.06`: Unify Amihud scaling (`* 100` in `% / 100M RMB`) and `>= 92nd` exit threshold across operator, module, `trace_spec.py`, and `entries_m1.py`.
   - `M1.07` & `M1.08`: Include `pairwise_corr >= 0.60` warning in `M1.07`; align `M1.08` overheating check & `10.8%` chart line.
   - `M2.09`, `M2.10`, `M2.14`, `M2.15`, `M2.17`: Leave missing historical `far_price` as `NaN` instead of synthetic `-4.0%` carry; renormalize `M2.17` offshore weights when `A50` or `HSTECH` is on holiday; fix `{t_causal}` in `entries_m2.py` and `"rally_long_profit_taking"` in `i18n.py`.
   - `M3.22`, `M3.23`, `M3.24`: Score `M3.23` on `SOXX` 20D return momentum percentile rather than secular USD price level; score `M3.24` with `sweet_spot` rollover warning (`> 0.85`); synchronize `M3.18` / `M3.21` / `M3.22` thresholds with `entries_m3.py`.
   - `M4.24`, `M4.30`, `M4.31` & Checklist: Guard `live_source.py` `H00922` `d_pts` strictly to dates where both `H00922` and `000922` observed fresh bars (no `.ffill()` phantom dividends) and annualize `< 244`-bar window proportionally (`* 244 / count`); use exact multiplicative `100 * ((TR_t/TR_{t-60}) / (P_t/P_{t-60}) - 1)` on `M4.30` `realized_div_60d_s` with `allow_static_signal=True`; include `c_dip_trig` in `div_entry_triggered`; align `TL > SMA20` on Rule 3.
   - `M5.31`, `M5.32`, `M5.33`, `M5.34`, `M6.A`, `M6.B`: Fix `trace_spec.py` polarity on `scissors_60d` (`BULLISH_ENTRY` at `p <= 10`) and `tl30`; guard `M5.34` `DIVIDEND_DEFENSE` (`not div_exit`) & `TECH_OFFENSE` (`not tmt_overcrowded`); enforce `< 60`-bar `WARMUP` in `basket_pipeline.py`; synchronize `M6.B` macro veto (`35.0`) & leader criteria in `entries_m5_m6.py`.

---

## 5. Verification & Rollout Loop (`ecc:tdd-workflow` -> `ecc:code-review`)

1. **RED Gate**: Write `tests/unit/test_v3_full_project_audit_contracts.py` testing every Track A boundary/meta rule, Track B parser/corporate-action/HSAHP/BS-option/T+1-margin invariant, and Track C causality/roll-safe/Euler/score-reconstruction mathematical guarantee -> confirm deterministic **RED**.
2. **GREEN Implementation**: Implement Tracks A, B, and C cleanly keeping every file under `src/stock_monitor/` `<= 710` lines -> confirm **GREEN** + `>= 85.0%` coverage gate (`scripts/check_coverage.py`).
3. **Live SQLite Refresh**: Run full live sync (`stock_monitor sync`) to heal `equity_bars` (850-bar corporate-action `adj_factor`), `HSAHP`, `RPTA_RZRQ_LSHJ` T+1 margin, live BS `510300`/`588000` + intraday `MO` (`000852`) options, and `v15` snapshot in `data/stock_monitor.db`.
4. **Iterative `ecc:code-review` Loop**: Run `code-reviewer` subagent; fix all `CRITICAL`/`HIGH`/`MEDIUM`/`LOW` findings and re-run review until **0 actionable issues remain**, then commit & push to `origin/main`.
