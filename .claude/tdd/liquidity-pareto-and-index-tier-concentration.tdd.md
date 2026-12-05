# TDD Evidence Report: Dual Top Liquidity Concentration Hero Charts (Plan A — Schema v13)

- **Date**: 2026-12-05
- **Source Plan**: `.claude/plans/liquidity-pareto-and-index-tier-concentration.plan.md`
- **Test Target**: `tests/unit/test_liquidity_concentration_charts.py`

## 1. User Journeys Covered
1. As a quant trader, I want to see the daily turnover share absorbed by the `Top 1% / 5% / 10%` and `Bottom 50%` of all ~5,200 A-shares paired with `40D Mean Pairwise Stock Correlation (ρ)` in a top-level Hero chart (`#pareto-conc-chart`), so I can distinguish broad-based volume expansion from narrow leader siphoning without duplicating `M1.07` in the bottom matrix.
2. As a quant trader, I want to see where All-A turnover is concentrated across the mutually exclusive market-cap ladder (`CSI 300 [incl. SSE 50]`, `CSI 500`, `CSI 1000`, `Micro-Cap Residual`) and `20cm/30cm` growth boards (`ChiNext`, `STAR 50`, `BSE 50`) in `#index-tier-chart` with both `%` and `100M RMB (亿元)` hover readouts.

## 2. RED -> GREEN Task Evidence

- **RED Validation**:
  - Command: `.venv/bin/pytest tests/unit/test_liquidity_concentration_charts.py -v --tb=short`
  - Outcome: `3 failed` (`000016.SH` missing from `_INDEX_QQ_CODES`, `SNAPSHOT_SCHEMA_VERSION == 12 < 13`, and `ERR_MODULE_NOT_FOUND` for `concentration_chart.js`).
- **GREEN & Coverage Validation**:
  - Command: `.venv/bin/python scripts/check_coverage.py`
  - Outcome: `108 passed, 0 failed`, total statement coverage `92.4% >= 85.0%` (`liquidity_pipeline.py` `97.1%`, `broad_market.py` `97.5%`).

## 3. Test Specification Matrix

| # | Guarantee | Test | Type | Result |
|---|---|---|---|---|
| 1 | Single-pass Pareto sort yields exact `Top 1% / 5% / 10%` & `Bottom 50%` shares in both live cross-section and 850D backfill | `test_pareto_tiers_live_cross_section_and_backfill` | unit + db | PASS |
| 2 | `CSI 300 + CSI 500 + CSI 1000 + Micro-Cap == 100%`, missing cap-tier index safely emits `None` instead of false `>50%` spike, and `M1.07` promotes cleanly | `test_liquidity_pipeline_cap_tiers_null_safe_micro_and_m107_promotion` | integration | PASS |
| 3 | `#pareto-conc-chart` and `#index-tier-chart` render interactive SVGs, tolerate sparse single-point live observations, and leave `39` matrix cards | `test_concentration_charts_node_esm_rendering_and_sparse_safety` | Node ESM UI | PASS |
