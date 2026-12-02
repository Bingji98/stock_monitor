# Plan: Stock Monitor Audit Remediation (A1–D8)

**Baseline Commit**: `6dca6fc` (auditing `73f9308` + RRG lock)
**Complexity**: Large

## Summary
Forensic verification against `data/stock_monitor.db`, source code, and upstream APIs (CSIndex, CFFEX, Sina Futures/Options, Tencent Quotes) confirmed all 4 P0 issues (`A1`, `A2`, `D1`, `D3`) and 19 P1/P2 defects (`A3–A5`, `B1–B5`, `C1–C6`, `D2`, `D4–D8`). This plan remediates every verified defect in three TDD batches while pragmatically handling free public API boundaries (eliminating formula-fabricated historical series in favor of `NULL`/warmup + real accumulated observations, and deferring new fundamental/earnings database features in Section 四 to future roadmap).

## Audit Triage Matrix
| Item | Verdict | Grounded Decision |
|---|---|---|
| `A1 · P0` | **Valid** | Isolate demo scenarios into a separate SQLite database (`<stem>_demo.db`) so browsing/switching demo scenarios never writes to live market tables. |
| `A2 · P0` | **Valid** | Read warmup bars for rolling math, never `.bfill()` short incremental fetches across history, preserve existing real observations, and slice `upsert_*` strictly to fetched `target_dates`. |
| `D1 · P0` | **Valid** | Switch `000922.CSI` (`CSI Dividend / 中证红利`) to `AssetClass.INDEX` using official CSIndex `H00922` total-return OHLC returns + 100-stock `000922` valuation/turnover; keep `sub_bucket_map` strictly for `M4.27` sub-bucket spread. |
| `D3 · P0` | **Valid** | Compute technical signals/returns on `adj_bwd`, while reporting `close`, `atr_14`, and 20D Chandelier `2xATR` volatility reference in unadjusted RMB (`price_mode="raw"`). |
| `A3 · P1` | **Adjust** | Assign `HSTECH` to `HKEX` (16:00 close) and `A50` to offshore session; prevent pre-16:00 unsettled HK bars from masquerading as EOD settled bars; record explicit observation/lag dates on Margin (`T-1`) and CFFEX XML (`obs_date` never stamped onto mismatched bar without lag metadata). |
| `A4 · P1` | **Valid** | Add Mainland China statutory holiday table (2023–2027) + empirical DB session check in `calendar.py` & `live_source.py`; roll CFFEX 3rd Friday and ETF Option 4th Wednesday forward across holidays. |
| `A5 · P1` | **Adjust** | Always fetch `hfq` on incremental equity pulls so ex-dividend days get exact `adj_factor`; parse `is_st` from live stock name. Document constant-share historical `free_float_mv` approximation under free APIs. |
| `B1 · P1` | **Adjust** | Enforce strict conservation `0 <= adv + dec <= total_count` (removing double `.clip(lower=100)`); retry failed live quote chunks and include BSE (`bj`) or explicit SH+SZ coverage metadata; label historical 72-stock breadth as `72-Stock Sample`. |
| `B2 · P1` | **Valid** | Remove `39.5 + 0.09*(ma20-50)` synthetic `top5_conc_pct` history (`NULL` when unobserved, preserve live observations); score against static `48%` threshold during warmup and remove duplicate `ma20` weighting. |
| `B3 · P1` | **Valid** | Standardize Amihud ILLIQ to cross-sectional median `% return per 100M RMB`; set unobserved historical limit-up/broken-rate/premium to `NULL` instead of synthetic return multiples; `touched_cnt == 0` yields `NULL` broken rate. |
| `B4 · P1` | **Valid** | Rename `RZJME` field/display to `Margin Net Buy (100M RMB / 亿元)` (fixing 10x `亿` vs `bn` error); separately track genuine Broad ETF Share Net Flow (`510300/510500/512100/588000/159915` live `ΔShares × Close`). |
| `B5 · P1` | **Valid** | Compute total TMT turnover share from mutually-exclusive CSIndex `000993 (全指信息) + 000994 (全指通信)` over `000985 (中证全指)`; fetch standalone CSIndex `930651/930652/931160/399971` without `0.22` floor clipping; compute distinct sector `ma20_pct` per sector group. |
| `C1 · P1` | **Valid** | Fetch CFFEX daily settlement `{yyyymmdd}_1.csv` alongside `{product}.xml` (or match front contract `instrumentId` to front OI) so `top20_long` & `top20_short` match `total_oi` over the exact same contracts (`0 <= top20 <= total_oi`); remove `.bfill()`. |
| `C2 · P1` | **Valid** | Pull historical dated quarterly CFFEX contracts (`2306..2706`) on Sina so every date pairs actual active front & far contract prices, OI, DTE, and distinct `front_div` vs `far_div`. |
| `C3 · P1` | **Valid** | Pull dated `01/05/09` commodity contracts (`CU, RB, AL, TA, SC, M`) on Sina for genuine `front_price > far_price` backwardation breadth (removing `0.99/1.01` multiplier); chain `NHCI` continuously from stored SQLite close on incremental syncs. |
| `C4 · P1` | **Valid** | Use CFFEX `MO` (CSI 1000 Index Option) from `{yyyymmdd}_1.csv` for `000852.SH` PCR (fixing `510500` mismatch); rename live IV to `Front-Month Near-ATM IV`; replace fake `0.95` historical option rows with `NULL` so percentiles never rank against constant placeholders. |
| `C5 · P1` | **Valid** | Reconstruct `HSAHP` from 10 liquid dual-listed A+H pairs (`601398/01398`, `601939/00939`, `601288/01288`, `601988/03988`, `601857/00857`, `601088/01088`, `601318/02318`, `600036/03968`, `601899/02899`, `688981/00981`) + `USDCNH`/`HKDCNY` without full-table `.bfill()` overwrite. |
| `C6 · P1` | **Valid** | Classify yield curve steepening/flattening from `CN30Y - CN10Y` yield changes; align `M2.16` module score contribution with the 5D offshore return composite. |
| `D2 · P1` | **Adjust** | Label `H00922/000922` trailing realized dividend yield accurately (`全收益实现股息率`) and flag fallback estimates (`is_estimated`). |
| `D4 · P1` | **Valid** | Replace every numeric `x or 50.0` with explicit `None`/`NaN` handling so legitimate `0.0` scores and `0.0`th percentiles are preserved. |
| `D5 · P1` | **Valid** | Add explicit Dual-Overheat (`tmt_overcrowded and div_exit`) defensive cash/bond de-risking regime (`15% Tech / 25% Div / 60% Cash-Bond`), include `IH-IM` basis spread in `M5.33` vote, and compute real historical `M5.34` series for genuine percentiles/deltas. |
| `D6 · P1` | **Valid** | Replace `w_i σ_i / Σ w_j σ_j` with exact covariance-aware marginal risk contribution `w_i (Σw)_i / (w^T Σ w)` using 20D realized return covariance. |
| `D7 · P2` | **Valid** | Emit 1:1 paired `history_dates` and `history_values` (up to 750) across `scoring.py`, `charts.py`, and frontend JS; require `>= 751` bars for `750D` return/delta (`None` otherwise). |
| `D8 · P1` | **Valid** | Compute `tech_composite_close` from daily equal-weighted basket returns `(1 + mean_ret).cumprod()` to eliminate start-date weight drift; document static-constituent and intraday High/Low caveats and calibrate overconfident catalog wording. |
| `Sec 四` | **Skip (2–6)** | Wire Item #1 (live Broad ETF share tracking); defer Items #2–#6 (fundamental financial statements, earnings surprise DB, walk-forward bootstrap engine) as separate future features. |

## Patterns to Mirror
| Category | Source | Pattern |
|---|---|---|
| Store Access | `src/stock_monitor/data/sqlite_store.py:192` | Parameterized batch `executemany` upserts with explicit schema migration columns |
| Provider | `src/stock_monitor/data/provider.py:52` | `MarketDataProvider.get_asset_bars(symbol, price_mode="adj_bwd" \| "raw")` |
| Scoring | `src/stock_monitor/factors/scoring.py:25` | `build_indicator_reading` emitting `WARMUP` cleanly when `raw is None or pct_val is None` |
| Tests | `tests/unit/test_web_and_live_cache.py:1` | Isolated `tmp_path` SQLite fixtures + Starlette `TestClient` + deterministic pandas panels |

## Tasks
### Batch 1 (P0): Isolation, Incremental Safety, Raw Stop Scale & `000922.CSI` Separation (`A1`, `A2`, `D1`, `D3`)
- **Action**: Add failing tests in `tests/unit/test_audit_p0.py`, then isolate demo store in `web/app.py` & `engine/runner.py`, slice incremental writes & preserve historical observations in `live_source.py`, separate `raw` vs `adj_bwd` in `equity_pipeline.py`, and convert `000922.CSI` to official `H00922` total-return index + `000922` valuation in `universe.yaml`, `live_source.py`, `demo_source.py`, and `provider.py`.
- **Validate**: `.venv/bin/pytest tests/unit/test_audit_p0.py`

### Batch 2 (P1): Calendar, Breadth Conservation, Honest `NULL` History & Real Dated Derivatives (`A3–A5`, `B1–B5`, `C1–C6`)
- **Action**: Add failing tests in `tests/unit/test_audit_p1_data_and_derivatives.py`, then implement Mainland holiday calendar & HKEX alignment, incremental `hfq` + `is_st`, strict breadth conservation, removal of formula-fabricated history (`B2/B3/C4`), Margin vs ETF flow separation (`B4`), mutually-exclusive TMT turnover & sector `ma20` (`B5`), CFFEX `{yyyymmdd}_1.csv` + `{product}.xml` contract-matched OI (`C1`), dated quarterly CFFEX contracts (`C2`), dated `01/05/09` commodity contracts + chained `NHCI` (`C3`), 10-pair A/H `HSAHP` (`C5`), and `CN30Y-CN10Y` curve + `M2.16` score alignment (`C6`).
- **Validate**: `.venv/bin/pytest tests/unit/test_audit_p1_data_and_derivatives.py`

### Batch 3 (P1/P2): Falsy-Zero, Barbell Dual-Exit & Covariance Math, 1:1 Chart Dates & Catalog Calibration (`D2`, `D4–D8`, Sec 三)
- **Action**: Add failing tests in `tests/unit/test_audit_p1_portfolio_and_charts.py`, then fix all `or 50.0` falsy-zero bugs (`D4`), add Dual-Overheat barbell state + `M5.33` basis vote + real `M5.34` historical series (`D5`), implement exact `w_i(Σw)_i/(w^T Σ w)` in `M5.35` (`D6`), align 1:1 `history_dates`/`history_values` & strict `751`-bar `750D` gate (`D7`), fix daily equal-weight `tech_composite_close` (`D8`), and update bilingual `i18n`, `catalog/`, `README.md`, and `README.en.md`.
- **Validate**: `.venv/bin/pytest && .venv/bin/python scripts/check_coverage.py`
