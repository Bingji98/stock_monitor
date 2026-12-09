# Plan: v7 Deep Forensic Audit — 3.5-Year Full History Backfills, Exact PBOC Maturity Accounting, Causal Alignment & UI/i18n Fixes

**Source Request**: High-rigor audit of all newly added indicators, data sources, history lengths (3-year view broken on several new indicators), and calculation accuracy.
**Complexity**: Large (9 concrete defects identified across data ingestion, maturity accounting, causal date alignment, SVG rendering, and Chinese localization)

## Forensic Audit Findings (9 Root Causes Identified)
1. **`indicator_chart.js:360` (`CRITICAL`)**: `net_bar` checked `p.v >= 0`, but `traceCoords` stores `p.val`. Because `undefined >= 0` is `false`, **every positive net injection bar rendered red**!
2. **`_monetary_indicators.py:112` (`HIGH`)**: `M1.15` plotted `roll20_net` (`±15,000` Yi) in `"100M"` on the same left Y-axis as daily `total_net` (`±2,000` Yi), squashing daily bars. Converting 20D cumulative flow to `"Tn"` (`万亿元`) gives it an independent Right Axis automatically.
3. **`live_monetary_sync.py` (`CRITICAL`)**: `M1.15` PBOC Net Liquidity had 4 compounding flaws:
   - Fetched only 1 page (18–30 items, ~3 weeks) of `125475`, filling the prior 72 days of a 90-day slice with fake `0.0`s and omitting pre-window maturities (creating a bogus `+12,425 Yi` 20D sum).
   - Double-counted 7D OMO operations that appeared in both `5492845` (tender notice) and `125475` (executed result), causing fake `+6,010 / -11,910 Yi` spikes.
   - Missed the official MLF channel (`125446/125873` `中期借贷便利工作信息`) and Oct 2024–May 2025 monthly Outright Repo notices (`125469`), leaving `PBOC_MLF_NET_YI` all zeros.
   - Missed 2023–2024 HTML table OMO format (`7 天 20 亿元 1.90%`).
4. **`live_monetary_sync.py` (`CRITICAL`)**: `DR007` only pulled `prr-chrt.csv` (62 days), truncating `M1.14` to 2.5 months instead of 3.5 years (856 trading days) and distorting its 3Y percentile.
   - **Fix**: Backfill 3.6 years (`2023-05..2026-12`) via CFETS `POST /ags/ms/cm-u-bk-currency/FrrHis` (`FDR007`, monthly chunks in parallel when DB `< 750` rows), overlaid with `prr-chrt.csv` weighted `DR007`.
5. **`live_monetary_sync.py` (`CRITICAL`)**: `NCD_1Y_AAA` only pulled 41 days (`ClsYldCurvHis` only serves recent 90 days).
   - **Fix**: Backfill 3.6 years (`2023-05..2026-12`) via ChinaBond `POST https://yield.chinabond.com.cn/cbweb-pbc-web/pbc/historyQuery` (`qxId='syyhsylqx'`, `1年` column, 4 parallel 1Y requests when DB `< 750` rows), overlaid with CFETS `CYCC41B` 1Y AAA NCD.
6. **`live_monetary_sync.py` (`HIGH`)**: `CNH_HIBOR` pulled 4 unfiltered pages across 8 tenors = only 250 days (1 year) and was not causally aligned from `HKEX` to `SSE` calendar.
   - **Fix**: Filter `INDICATOR_ID in ("001","101","203")` across 6 pages on cold backfill -> `1,000+` days (`2022-11..2026-12`), and align via `provider.get_macro_aligned(...)`.
7. **`_learning_indicators.py:146` (`CRITICAL`)**: `m1m2_raw.reindex(cu_au_s.index).ffill()` silently dropped any monthly `CN_M1_M2_SPREAD` release date falling on a weekend (e.g., Sunday `2026-11-15`, dropping `-2.7%` and showing stale October `-4.0%`).
   - **Fix**: Use causal union-reindex helper `_align_step_series_causal(raw_s, target_idx)` across `M2.19`, `M1.14`, and `M1.15`.
8. **`i18n.py` (`HIGH`)**: Missing Chinese `_fmt_zh_reading` branches for `M1.13`, `M1.14`, `M1.15`, `M2.19`, `M2.20`, and `M1.01` Chinese text omitted `上证指数PE` and its 3Y percentile.
9. **`live_source.py` & `live_macro_sector_sync.py` (`MEDIUM`)**: Add `"513630.SH": "sh513630"` to `_INDEX_QQ_CODES` (and `demo_source.py`), and remove the broken `RPT_FUND_SCALELIST` call that timed out during live sync.

## Validation
```bash
.venv/bin/pytest -q
.venv/bin/python scripts/check_coverage.py
.venv/bin/stock_monitor sync
```
