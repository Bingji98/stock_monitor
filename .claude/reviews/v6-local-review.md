# Local Code Review Report: v6 Monetary Corridor, PBOC Net Liquidity, SSE PE & CNH HIBOR

**Reviewed**: 2026-12-10
**Decision**: **APPROVE**

## Findings
- **CRITICAL**: None.
- **HIGH**: None.
- **MEDIUM** *(resolved during live verification)*:
  1. `src/stock_monitor/web/static/js/charts/indicator_chart.js`: Fixed `reading.extra` reference inside `renderIndicatorStage` for `net_bar` rendering.
  2. `src/stock_monitor/data/sources/live_monetary_sync.py`: Fixed `store.upsert_macro_series(...)` method name and bounded CFETS `ClsYldCurvHis` queries to `pageSize=50` + `<= 25d` chunks to avoid CFETS 403 WAF rejection.

## Validation
- `.venv/bin/pytest -q`: **143/143 PASS**
- `.venv/bin/python scripts/check_coverage.py`: **PASS (92.1% >= 85.0%)**
- Max source file under `src/stock_monitor/`: **705 lines** (`<= 710` cap)
- Live sync & real CFETS/PBOC/CSIndex/Eastmoney verification: **PASS (Schema v18)**
