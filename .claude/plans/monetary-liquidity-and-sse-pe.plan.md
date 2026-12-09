# Plan: SSE Composite PE, Domestic Monetary Corridor (DR007/Policy/NCD), PBOC Net Liquidity & CNH HIBOR

**Source Request**: User requested 6 enhancements (SSE PE in M1.01 with percentile, standalone DR007 + accurate PBOC policy rate anchor + 1Y AAA NCD indicator, standalone PBOC OMO/Outright Reverse Repo/MLF net injection/withdrawal chart, and CNH HIBOR in the most appropriate module), preceded by an architecture impact check, executed via `ecc:plan` -> `ecc:tdd-workflow` -> `ecc:code-review`, including `README.md` / `README.en.md` updates.
**Complexity**: Medium-Large (zero breaking framework changes; additive data adapter + 3 indicators + 1 net-bar chart renderer)

## Architecture Impact Assessment
- **No core framework rewrite required**:
  - `SQLiteStore`: `index_bars` already stores `pe_ttm` per symbol (`000001.SH` fits cleanly), and `macro_offshore_daily` already stores arbitrary `(series_id, calendar, trade_date, value)` daily series (`DR007`, `PBOC_POLICY_RATE`, `NCD_1Y_AAA`, `PBOC_OMO_NET_YI`, `PBOC_OUTRIGHT_NET_YI`, `PBOC_MLF_NET_YI`, `PBOC_TOTAL_NET_YI`, `CNH_HIBOR_ON`, `CNH_HIBOR_1W`, `CNH_HIBOR_3M`). Zero schema migrations needed!
  - `data/sources/`: Add a focused mixin `src/stock_monitor/data/sources/live_monetary_sync.py` (keeping all files `<= 710` lines) wired into `LiveMarketSource`.
  - `modules/`: Add `src/stock_monitor/modules/_monetary_indicators.py` for `M1.14`, `M1.15`, `M2.20` and extend `M1.01` in `modules/broad_market.py` with `000001.SH` `PE_TTM` (including causal 3Y percentile & multi-curve telemetry).
  - `web/static/js/charts/indicator_chart.js`: Add lightweight `chart_style: "net_bar"` support (green positive net injection bars vs red negative net withdrawal bars around zero axis + cumulative/20D net flow overlay) for `M1.15`.
  - `domain/signals.py`: Bump `SNAPSHOT_SCHEMA_VERSION` from `17` to `18` (`49` core indicators / `56` catalog items / `44` matrix cards).

## Verified Live Data Sources & Policy Rate Anchor
1. **SSE Composite PE_TTM (`000001.SH`)**: Official CSIndex `https://www.csindex.com.cn/csindex-home/perf/index-perf?indexCode=000001&...` (`peg` field).
2. **DR007 (`DR007`)**: Official CFETS ChinaMoney `https://www.chinamoney.com.cn/r/cms/www/chinamoney/data/currency/prr-chrt.csv` + `prr-md.json` (col 7 = DR007 weighted rate).
3. **1Y AAA NCD (`NCD_1Y_AAA`)**: Official CFETS ChinaMoney `https://www.chinamoney.com.cn/ags/ms/cm-u-bk-currency/ClsYldCurvHis?bondType=CYCC41B&termId=1&...` (`yearTermStr == "1.0"`).
4. **PBOC Policy Rate Anchor (`PBOC_POLICY_RATE`)**:
   - Verified statutory timeline including both recent framework reforms:
     - `2023-06-13`: `1.90%` (OMO 7D)
     - `2023-08-15`: `1.80%` (OMO 7D)
     - `2024-07-22`: `1.70%` (OMO 7D fixed-rate quantity tender; MLF de-emphasized as primary anchor)
     - `2024-09-27`: `1.50%` (OMO 7D cut 20bp)
     - `2025-05-08`: `1.40%` (OMO 7D cut 10bp)
     - `2026-11-02`: `1.25%` (**Framework Anchor Switch**: PBOC switched primary short-term policy rate from 7D OMO to **Overnight Reverse Repo O/N at 1.25%**; 7D OMO moved to quantity-fixed multi-price auction)
   - Dynamically updated from live PBOC `公开市场业务交易公告` HTML parsing so future cuts automatically propagate without code changes!
5. **PBOC Open Market Operations (`PBOC_OMO_NET_YI`, `PBOC_OUTRIGHT_NET_YI`, `PBOC_MLF_NET_YI`, `PBOC_TOTAL_NET_YI`)**:
   - Official PBOC HTTPS announcements:
     - Daily OMO (`https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/125475/index.html`)
     - Outright Reverse Repo (`https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/5492845/index.html`)
     - MLF (`https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125440/125838/index.html`)
   - Exact causal daily net liquidity = `gross_injection(t) - scheduled_maturities(t)` computed from operation dates + tenors (O/N=1 trading day, 7D=7 cal days next trading day, 14D=14 cal days, 3M=91d, 6M=182d, 1Y=365d).
6. **CNH HIBOR (`CNH_HIBOR_ON`, `CNH_HIBOR_1W`, `CNH_HIBOR_3M`)**:
   - Eastmoney `RPT_IMP_INTRESTRATEN` (`MARKET_CODE="005"`, `CURRENCY_CODE="CNH"`, `INDICATOR_ID` in `{"001": O/N, "101": 1W, "203": 3M}`).
   - Placed in **Module 2 (`smart_money`) as `M2.20` (`L1`)** right alongside `M2.17` (Offshore HSTECH/A50/USDCNH) and `M2.18` (CN10Y-US10Y Spread).

## Files to Change
| File | Action | Why |
|---|---|---|
| `src/stock_monitor/data/sources/live_monetary_sync.py` | CREATE | Live sync mixin for DR007, 1Y AAA NCD, PBOC Policy Rate, PBOC OMO/Outright/MLF net injection, and CNH HIBOR |
| `src/stock_monitor/data/sources/live_source.py` | UPDATE | Wire `LiveMonetarySyncMixin`, add `000001.SH` to `_INDEX_QQ_MAP` & `_fetch_official_valuations` (`000001`) |
| `src/stock_monitor/data/sources/demo_source.py` | UPDATE | Seed synthetic `000001.SH` PE_TTM, `DR007`, `PBOC_POLICY_RATE`, `NCD_1Y_AAA`, PBOC OMO/Outright/MLF net flows, and `CNH_HIBOR_*` for offline tests |
| `config/universe.yaml` | UPDATE | Register `000001.SH` (SSE Composite Index) as benchmark |
| `src/stock_monitor/modules/_monetary_indicators.py` | CREATE | Compute `M1.14` (DR007 + Policy Rate + 1Y AAA NCD), `M1.15` (PBOC OMO/Outright/MLF Net Liquidity), `M2.20` (CNH HIBOR O/N, 1W, 3M) |
| `src/stock_monitor/modules/broad_market.py` | UPDATE | Add `000001.SH` PE_TTM curve + 3Y percentile into `M1.01`, append `M1.14` & `M1.15` |
| `src/stock_monitor/modules/smart_money.py` | UPDATE | Append `M2.20` (CNH HIBOR) |
| `src/stock_monitor/domain/indicator_meta.py` | UPDATE | Register `M1.14`, `M1.15`, `M2.20` (all `L1`) |
| `src/stock_monitor/domain/chart_spec.py` | UPDATE | Add `AxisSpec` for `M1.14`, `M1.15`, `M2.20` |
| `src/stock_monitor/domain/signals.py` | UPDATE | Bump `SNAPSHOT_SCHEMA_VERSION = 18` |
| `src/stock_monitor/catalog/entries_learning.py` | UPDATE | Add bilingual encyclopedia specs for `M1.14`, `M1.15`, `M2.20` |
| `src/stock_monitor/web/static/js/charts/indicator_chart.js` | UPDATE | Support `chart_style: "net_bar"` (green/red bidirectional zero-axis bars + 20D cumulative line) for `M1.15` |
| `src/stock_monitor/web/static/js/main.js` | UPDATE | Update `DEFAULT_EXPECTED_SCHEMA_VERSION = 18` |
| `README.md` & `README.en.md` | UPDATE | Document v5/v6 upgrades: 49 indicators, SSE PE in M1.01, DR007/Policy/NCD, PBOC Net Liquidity, CNH HIBOR, L1/L2 view, GZip/perf speedups |
| `tests/unit/test_v6_monetary_and_sse_pe.py` | CREATE | Full TDD unit & integration suite covering all 6 requirements |

## Validation
```bash
.venv/bin/pytest -q
.venv/bin/python scripts/check_coverage.py
.venv/bin/stock_monitor sync
```
