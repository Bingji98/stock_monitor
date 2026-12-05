# Plan: Dual Liquidity Concentration Hero Charts (Pareto Top-X% & Index Cap/Board Tiers — Plan A)

**Complexity**: Medium-Large  
**Target Schema Version**: `SNAPSHOT_SCHEMA_VERSION = 13`

## Summary
Add a second synchronized two-panel row to the Top Liquidity Observatory (**Plan A**):
1. **Left Hero Panel (`#pareto-conc-chart`)**: *All-A Pareto Turnover Concentration & Systemic Sync* — plots `Top 1%` (~52 leaders), `Top 5%` (~260 core), `Top 10%` (~520 active), and `Bottom 50%` (~2,600 tail stocks) cumulative turnover shares (`%`) in the upper pane (with `48%` Top-5% crowding alert line) and `40D Mean Pairwise Stock Correlation (ρ)` in the lower pane, promoting `[M1.07]` out of the bottom card matrix to eliminate duplication.
2. **Right Hero Panel (`#index-tier-chart`)**: *All-A Cap-Tier & Growth-Board Turnover Destination* — ingests `000016.SH` (SSE 50), `000905.SH` (CSI 500), `399006.SZ` (ChiNext), and `899050.BJ` (BSE 50) alongside existing `000300.SH` (CSI 300), `000852.SH` (CSI 1000), `000688.SH` (STAR 50), and `000922.CSI` (CSI Dividend) to plot the mutually exclusive 4-tier market-cap turnover partition (`CSI 300 [incl. SSE 50]`, `CSI 500`, `CSI 1000`, `Micro-Cap Residual = 100% - (300+500+1000)`) plus `20cm / 30cm` growth-board shares (`ChiNext`, `STAR 50`, `BSE 50`) with hover readouts in both `%` and `100M RMB (亿元)`.

## Patterns to Mirror
| Category | Source | Pattern |
|---|---|---|
| SQLite Schema Migration | `src/stock_monitor/data/sqlite_store.py:216-228` | Nullable `REAL` columns added via idempotent `PRAGMA table_info` + `ALTER TABLE` |
| Live Cross-Section & Backfill | `src/stock_monitor/data/sources/live_breadth_backfill.py:187-189,432-438` | Single-pass sorted/partitioned `amt` slices for `Top 1% / 5% / 10%` and `Bottom 50%` |
| Promotion & Deduplication | `src/stock_monitor/domain/chart_spec.py:16-21`, `scoring.py:137` | Register `"M1.07": "pareto-conc-chart"` in `PROMOTED_HERO_PANELS`; `filterMatrixReadings` hides duplicate card |
| Two-Stage SVG Chart Engine | `src/stock_monitor/web/static/js/charts/turnover_chart.js:110-506` | `mountInteractiveChart` + interactive legend toggles + 2D curve snapping + `chart_modal.js` fullscreen zoom |
| TDD & Node ESM Tests | `tests/unit/test_full_indicator_units_dedup_and_panels.py:163-262` | Pytest + embedded Node ESM DOM harness + `scripts/check_coverage.py` (`>= 85%`) |

## Files to Change
| File | Action | Why |
|---|---|---|
| `tests/unit/test_liquidity_concentration_charts.py` | CREATE | TDD RED->GREEN test suite covering Pareto math, 4 new index ingestions, null-safe micro-cap residual, `M1.07` promotion, and Node ESM chart rendering |
| `src/stock_monitor/data/sqlite_store.py` | UPDATE | Add `top1_conc_pct`, `top10_conc_pct`, `bottom50_conc_pct` nullable columns & migrations to `market_breadth_daily` |
| `src/stock_monitor/data/sources/live_breadth_backfill.py` | UPDATE | Compute `top1_conc_pct`, `top5_conc_pct`, `top10_conc_pct`, `bottom50_conc_pct` in both realtime cross-section and 850D `hfq` backfill |
| `src/stock_monitor/data/sources/live_margin_sync.py` | UPDATE | Preserve & incrementally update `top1_conc_pct`, `top10_conc_pct`, `bottom50_conc_pct` in `market_breadth_daily` |
| `src/stock_monitor/data/sources/live_source.py` | UPDATE | Add `000016.SH`, `000905.SH`, `399006.SZ`, `899050.BJ` to `_INDEX_QQ_CODES` with CSIndex `tradingValue` fallback |
| `src/stock_monitor/data/sources/demo_source.py` | UPDATE | Seed realistic monotone Pareto tiers (`bottom50 < top1 < top5 < top10`) and `000016.SH`, `000905.SH`, `399006.SZ`, `899050.BJ` index turnover bars |
| `src/stock_monitor/domain/chart_spec.py` | UPDATE | Add `"M1.07": "pareto-conc-chart"` to `PROMOTED_HERO_PANELS` |
| `src/stock_monitor/domain/trace_spec.py` | UPDATE | Add per-curve signal rules for `top1`, `top10`, `bottom50` on `M1.07` |
| `src/stock_monitor/domain/signals.py` | UPDATE | Bump `SNAPSHOT_SCHEMA_VERSION = 13` and validate new concentration history keys in `validate_snapshot_contract` |
| `src/stock_monitor/modules/broad_market.py` | UPDATE | Enrich `M1.07` `sub_series` & `extra` with `top1`, `top5`, `top10`, `bottom50`, `corr` |
| `src/stock_monitor/catalog/entries_m1.py` | UPDATE | Update `M1.07` bilingual formula & guide entry to document multi-tier Pareto (`Top 1%/5%/10%` & `Bottom 50%`) |
| `src/stock_monitor/factors/liquidity_pipeline.py` | UPDATE | Emit aligned 750D Pareto arrays (`top1/5/10`, `bottom50`, `pairwise_corr`) & index-tier share arrays (`sse50`, `csi300`, `csi500`, `csi1000`, null-safe `micro_cap`, `chinext`, `star50`, `bse50`, `dividend`) |
| `src/stock_monitor/web/static/js/charts/concentration_chart.js` | CREATE | Dedicated `< 450`-line interactive SVG module exporting `renderParetoConcentrationChart` and `renderIndexTierShareChart` |
| `src/stock_monitor/web/static/index.html` | UPDATE | Add `#concentration-charts-grid` (`#pareto-conc-chart` + `#index-tier-chart` + zoom buttons + `/guide` deep-links) |
| `src/stock_monitor/web/static/js/i18n.js` | UPDATE | Add bilingual ZH/EN titles, legend pills, tooltips, badges, and updated matrix count (`39` detail cards + `5` promoted hero panels) |
| `src/stock_monitor/web/static/js/main.js` | UPDATE | Render both new hero charts in `renderAll()` and bind zoom/fullscreen handlers in `bindTopChartZoomHandlers()` |
| `tests/unit/test_full_indicator_units_dedup_and_panels.py` | UPDATE | Update `PROMOTED_HERO_PANELS` (`5` promoted panels -> `39` matrix cards) |
| `README.md`, `README.en.md`, `docs/architecture.md` | UPDATE | Sync documentation with Schema `v13` and the 6 Top Hero Charts + 39 Orthogonal Matrix Cards |

## Risks & Mitigations
| Risk | Likelihood | Mitigation |
|---|---|---|
| False `micro_cap_share_pct` spike (`>50%`) on legacy DB before `000905.SH` is synced | High | Compute `micro_cap_share_pct` ONLY on dates where `000300.SH`, `000905.SH`, and `000852.SH` all have positive `amount > 0`; emit `None` otherwise (zero synthetic backfill) |
| Historical `top1/top10/bottom50` are `NULL` in existing DB prior to re-backfill | High | Store unobserved historical values as `NULL` per `CLAUDE.md` and render sparse/single-point or full series gracefully in `concentration_chart.js` without throwing |
| `live_margin_sync.py` approaching 800-line ceiling (`728` lines) | Medium | Keep Pareto column preservation compact (~15 lines via loop over `("top1_conc_pct", "top5_conc_pct", "top10_conc_pct", "bottom50_conc_pct")`), keeping file `< 750` lines |
| BSE `899050.BJ` K-line format differences across providers | Medium | Query Tencent `bj899050` primary with automatic fallback to official CSIndex `perf/index-perf?indexCode=899050` (`tradingValue * 1e8`) |

## Validation
- `.venv/bin/pytest tests/unit/test_liquidity_concentration_charts.py -v`
- `.venv/bin/python scripts/check_coverage.py` (`>= 85.0%` coverage + `< 800` lines across all `src/` files)
- `node --check` across all frontend ES modules
