# TDD Evidence Report: v6 SSE Composite PE, Domestic Monetary Corridor, PBOC Net Liquidity & CNH HIBOR

- **Source Plan**: `.claude/plans/monetary-liquidity-and-sse-pe.plan.md`
- **Test Runner**: `.venv/bin/pytest`
- **Coverage Gate**: `.venv/bin/python scripts/check_coverage.py` -> **PASS: 92.1% >= 85.0%** (143/143 tests)

## RED -> GREEN Summary
- **RED**: `tests/unit/test_v6_monetary_and_sse_pe.py` (5/5 failed: missing `live_monetary_sync`, missing `sse_pe_ttm` in `M1.01`, missing `M1.14`/`M1.15`/`M2.20`, missing `net_bar` in `indicator_chart.js`).
- **GREEN**: 5/5 passed + full 143-test suite GREEN (`92.1%` coverage).
- **Live Verification (`2026-12-09`, Schema v18)**:
  - `M1.01` SSE Composite PE: `14.56x` (`63.0th` 3Y pct, 850 official CSIndex daily bars)
  - `M1.14` Monetary Corridor: `DR007 1.268%` vs `PBOC Policy Rate 1.25%` (post-2026-11-02 O/N anchor switch, `+1.8bp`) & `1Y AAA NCD 1.384%` (CFETS `CYCC41B`, 41 daily bars)
  - `M1.15` PBOC Net Liquidity: Daily `+570 Yi`, 20D Cumulative `+12,425 Yi` (official PBOC HTTPS announcements)
  - `M2.20` CNH HIBOR: `O/N 1.344%`, `1W 1.430%`, `3M 1.690%` (250 daily bars)
