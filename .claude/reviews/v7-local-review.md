# ECC Local Code Review Report: v7 Deep Forensic Audit, 3.5Y Backfill & Math/UI Fixes

- **Reviewer**: `code-reviewer` (`e047d5ef-329d-4f26-80ba-d991568641fd`)
- **Final Verdict**: **APPROVED** (0 CRITICAL, 0 HIGH, 0 MEDIUM, 0 LOW open findings)

## 1. Initial Review Findings & Remediations Verified in Pass 2
1. **`[HIGH -> FIXED]` Outright Reverse Repo `3个月（91天）` / `6个月（182天）` tenor parsing** (`src/stock_monitor/data/sources/live_monetary_sync.py:165-211`):
   - Prioritized explicit `(M天)` day counts across `<tr>` and prose matchers, mapped `{3: 91, 6: 182}` when day counts are omitted, and attached `maturity_date` across all branches. Verified in live `data/stock_monitor.db` (`2025-09-04`/`2025-09-05` `PBOC_OUTRIGHT_NET_YI == 0.0`, eliminating the `±10,000 Yi` rollover mismatch).
2. **`[HIGH -> FIXED]` Incremental `PBOC_POLICY_RATE` persistence** (`src/stock_monitor/data/sources/live_monetary_sync.py:591-657`):
   - Persisted `{"ops", "policy_rates", "fetched_urls"}` in `data/pboc_ops_ledger.json` (`958` policy-rate observations) and merged `cached_rates` + `fresh_rates` prior to `build_pboc_policy_rate_series`. Covered by `test_incremental_policy_rate_persists_in_pboc_ledger_across_subsequent_syncs`.
3. **`[HIGH -> FIXED]` Full backfill pagination, `trust_env=False`, and `id="zoom"` DOM validation** (`src/stock_monitor/data/sources/live_monetary_sync.py:481-568`):
   - Removed page-skipping shortcut, scanned pages `1..52` OMO / `1..3` Outright / `1..8` MLF, passed `trust_env=False` on rotating client batches, and gated `fetched_urls` strictly on HTTP 200 + `id="zoom"` DOM presence (`1,230` verified URLs, `1,108` deduplicated operations).
4. **`[MEDIUM -> FIXED]` Pre-Sept-2024 combined OMO + MLF announcements** (`src/stock_monitor/data/sources/live_monetary_sync.py:233-277`):
   - Added 2-column table & `"1年期"` support plus unconditional non-crossing MLF prose fallback (`[^。，、和及；\d]{0,16}`), recovering all 12 months of 2023 MLF (`12`) and 13 operations of 2024 MLF (`13`).
5. **`[MEDIUM -> FIXED]` Backfill POST retries & min-date span gates** (`src/stock_monitor/data/sources/live_monetary_sync.py:294-310, 362-380, 581-589`):
   - Added 2-attempt retry loops to `_fetch_fdr007_backfill` and `_fetch_chinabond_aaa_1y_backfill` plus `min_dt_by_sid > "2023-06-15"` span checks.
6. **`[LOW -> FIXED]` Shared causal helper & UI/i18n polish**:
   - Shared `align_level_to_sse_causal` in `src/stock_monitor/data/calendar.py:277-290`; formatted `abs(raw)` for negative `M1.15` `"净回笼"` in `src/stock_monitor/i18n.py:168-173`; passed `w1_s` directly for `M2.20` warmup in `src/stock_monitor/modules/_monetary_indicators.py:188-190`.

## 2. Hard Invariant Gates
- **Architecture & Layer Boundaries**: PASS (0 AST import violations)
- **Causality & Pandas 3.0 CoW**: PASS (0 `.bfill()`, 0 lookahead, `p.val >= 0` SVG bidirectional bar coloring)
- **Security**: PASS (HTTPS endpoints, safe DOM nodes without `innerHTML`, bounded timeouts)
- **File Length & Hygiene**: PASS (all files `<= 705` lines `<= 710` cap; 0 emojis in Python comments)
- **Tests & Coverage**: PASS (`6/6` in `test_v7_audit_3y_and_math_fixes.py`; `91.9% >= 85.0%` total coverage)
