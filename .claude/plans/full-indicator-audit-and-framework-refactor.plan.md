# Plan: Full-Volume Indicator Unit Remediation, Big/Small Chart Deduplication & Stratified Constituent Panel Upgrade

**Date**: 2026-12-04
**Complexity**: Large
**Workflow**: `ecc:plan` -> `ecc:tdd-workflow` (`RED` -> `GREEN` -> `Refactor` + `.tdd.md`) -> `ecc:code-review`

---

## 1. Requirements & Architectural Diagnosis

1. **Framework & Directory Refactoring**:
   - Create `src/stock_monitor/domain/unit_registry.py`: Canonical `UnitSpec` registry mapping internal unit codes (`%`, `pp`, `bp`, `x`, `Tn`, `yi`, `USD`, `RMB`, `RMB/t`, `RMB/bbl`, `CNH`, `%/100M`, `idx`, `pts`, `score`, `z`, `corr`, `sharpe`, `beta`, `flag`) to exact English & Chinese display strings, axis-merging groups, and formatting precision.
   - Create `src/stock_monitor/domain/constituent_panels.py`: Single source of truth for all stratified representative stock/ETF baskets with minimum sample-size invariants and automatic wiring into `LiveMarketSource` `needed_equities`.
   - Introduce `PROMOTED_HERO_PANELS` in `domain/chart_spec.py` (`promoted_to_panel` metadata injected via `scoring.py`) and bump `SNAPSHOT_SCHEMA_VERSION = 12` in `domain/signals.py`.
   - Modularize indicator builder helpers in `modules/*.py` while keeping all source files `< 800` lines.

2. **Task 1 — Full-Volume Unit & Physical Semantics Remediation**:
   - `M3.23`: US `SOXX` & `QQQ` ETFs -> `USD` (`美元`), GFEX `SI` Industrial Silicon -> `RMB/t` (`元/吨`); align `demo_source.py` `SOX`/`NDX` to realistic ETF USD prices (`~$215` / `~$510`) instead of `5100`/`20950` index points.
   - `M4.28`: DCE `JM` Coking Coal & `J` Coke -> `RMB/t` (`元/吨`); INE `SC` Crude Oil -> `RMB/bbl` (`元/桶`).
   - `M5.33`: `IM/IH` price ratio -> `x` (`倍`); CFFEX 30Y Treasury Futures `TL` (100-par clean price) -> `RMB` (`元`).
   - `M3.22`: `25D Call Skew` (`IV_Call - IV_Put`) -> `pp`.
   - `M1.06`: `Amihud ILLIQ` (`100 * Median(|Ret| / 100M RMB)`) -> `%/100M` (`%/亿`).
   - `M1.08 / M1.11 / M3.25`: English localization of `'yi'` -> `100M` (never raw Pinyin `'yi'`), Chinese `'亿'`; `'Tn'` -> EN `Tn`, ZH `万亿`.
   - Complete companion traces matching card titles: `M1.08` (`broad_etf_flow`), `M2.17` (`usdcnh` in `CNH`), `M3.24` (`dispersion` in `%`), `M4.27` (`stable_cyclical_spread` in `pp`), `M4.30` (`realized_div_60d` in `%`), and localize all statistical units in `i18n.py` & `M6.B` (`RMB`).

3. **Task 2 — Top Big Charts vs Bottom Small Matrix Cards Deduplication**:
   - `#all-a-turnover-chart` absorbs `M1.12` (`5D Avg` + `20D Avg` + `60D Avg` interactive toggles & vol ratios); `M1.12` promoted out of bottom matrix.
   - `#tech-turnover-chart` absorbs `M3.17` (`Broad Tech Share %`, `TMT Share 20D/60D Mean`, `Tech Turnover 60D MA`, sub-sector shares); `M3.17` promoted out of bottom matrix.
   - `#rrg-chart` + `#sector-table` absorb `M3.21` (`20D Sharpe` column, leader badge & tooltip); `M3.21` promoted out of bottom matrix.
   - `#scissors-chart` upgraded to multi-series chart absorbing `M5.31` (`Broad 20D Scissors`, `Broad 60D Scissors`, `A-Tech 20D Scissors` + `80D/60D` medium-horizon toggle); `M5.31` promoted out of bottom matrix.

4. **Task 3 — Constituent Representativeness & Calculation Logic Upgrade**:
   - `M4.27` & `000922.CSI`: Upgrade from `2+2=4` sub-bucket stocks (`8` matched breadth stocks) to **32 stratified CSI Dividend constituents (`16 Stable` + `16 Cyclical`)** across hydro/nuclear/banks/telecom/toll-roads vs coal/oil/metals/steel/cement/chemicals/shipping.
   - `M3.18` & `sw_sector_daily`: Upgrade `_TMT_SECTOR_SAMPLE_MAP` from `25` overlapping mega-caps (`5` in Media!) to **64 stratified TMT stocks (`16` per Shenwan sector across Large/Mid/Small caps)**.
   - `M1.07` & `_BREADTH_SAMPLE_TICKERS`: Fix `live_margin_sync.py` bug overwriting `latest_date` `pairwise_corr` with `prev_dt`; compute true full-market `~5,200`-stock 40D `pairwise_corr` in `backfill_full_market_breadth`; expand daily incremental sample from `72` to **120 stratified A-shares (`40 Large + 40 Mid + 40 Small`)**.
   - `SECTOR:HK_TECH` (`513180.SH`): Expand `_HK_TECH_BREADTH_CODES` from `10` to **20 Hang Seng Tech constituents (>90% index weight)**.
   - `M4.29` (`HSAHP`): Fetch official `hkHSAHP` K-line first, backed by **20 cross-industry A+H dual-listed pairs** (up from 10).
   - `M1.08` (`_BROAD_ETF_SHARE_CODES`): Expand from `5` to **8 flagship broad-base ETFs** (`510050`, `510300`, `510310`, `510500`, `512100`, `159845`, `588000`, `159915`).

## 2. Validation Gates
- `.venv/bin/pytest tests/unit/test_full_indicator_units_dedup_and_panels.py -v`
- `.venv/bin/python scripts/check_coverage.py` (`>= 85.0%` coverage)
- `node --check` on all JS modules under `src/stock_monitor/web/static/js/`
