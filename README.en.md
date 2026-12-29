<div align="center">

# `stock_monitor` · A-Share Live Quant Regime & Barbell Rotation Cockpit

**Local-First Zero-Key Multi-Asset Quant Observatory · Zero-Cliff Data Continuity Engine · 6 Modules / 56 Institutional Indicators & Rules (with L1 Core / L2 Deep Learning Tiers)**

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-38bdf8?style=flat-square&logo=python&logoColor=white)](pyproject.toml)
[![Zero API Keys](https://img.shields.io/badge/Data_Feeds-100%25_Zero_Key_Live-10b981?style=flat-square)](#2-framework-engineering-advantages-zero-cliff-continuity--causal-storage)
[![Storage](https://img.shields.io/badge/Storage-SQLite_WAL_Non--Destructive-a78bfa?style=flat-square)](src/stock_monitor/data/sqlite_store.py)
[![Frontend](https://img.shields.io/badge/Frontend-Zero--Dep_60fps_SVG-f59e0b?style=flat-square)](src/stock_monitor/web/static/js/chart_engine.js)
[![Schema v16](https://img.shields.io/badge/Snapshot_Schema-v16-fb7185?style=flat-square)](src/stock_monitor/domain/signals.py)
[![Coverage >=85%](https://img.shields.io/badge/Line_Coverage-91%25%2B_(Gate_%E2%89%A585%25)-22c55e?style=flat-square)](scripts/check_coverage.py)

**Language / 语言**: [简体中文](README.md) · **English** &nbsp;|&nbsp;
[Quant Matrix](#1-design-philosophy--barbell-observatory-overview) · [Framework Edge](#2-framework-engineering-advantages-zero-cliff-continuity--causal-storage) · [Indicator Edge](#3-quantitative-indicator-advantages-institutional-fixes-for-retail-blind-spots) · [Architecture & Boundaries](#4-six-layer-clean-architecture--module-boundary-contracts) · [6-Module Catalog](#5-the-6-quantitative-modules--hero--matrix-topology) · [Quick Start](#6-quick-start--cli-playbook)

</div>

---

## 1. Design Philosophy & Barbell Observatory Overview

`stock_monitor` is an extensible, local-first quantitative signal, microstructure liquidity, and style-rotation observatory for China A-shares. It is structured around an objective **Dual-Layer Broad Tech Offense (`4 Official Survivorship-Bias-Free Broad Indices × 7 Zero-Overlap Hard-Tech Tracks`) × Total-Return CSI Dividend Defense (`000922` Price vs `H00922` Total-Return Separation)** Barbell framework:

- **Purely Objective Signals & Rule Triggers (Zero Prescriptive Portfolio Weights)**: Every metric is normalized into a standardized reading carrying `raw_value`, canonical physical unit (`domain/unit_registry.py`), causal rolling 3-year percentile (`0–100%`), robust `Z-Score`, 5D/20D marginal deltas, and a 5-state signal (`BULLISH_ENTRY` / `NEUTRAL_HOLD` / `WARNING` / `BEARISH_EXIT` / `WARMUP`).
- **Zero-Duplication Hero / Matrix Topology**: **6 Top Interactive Hero Observatories** consolidate macro liquidity, the TMT corridor, 100%-partition Pareto turnover structure, cap-tier destination shares, 2D `JdK RRG` rotation, and multi-horizon return scissors — leaving **39 orthogonal detail indicator cards** + an explicit **5-Rule Dividend Entry/Exit Checklist** below.

<p align="center">
  <img src="docs/assets/barbell-quant-edge.svg" alt="Barbell Quantitative Indicator Matrix and 100%-Partition Liquidity Observatory" width="100%"/>
</p>

---

## 2. Framework Engineering Advantages: Zero-Cliff Continuity & Causal Storage

Most ad-hoc quant dashboards suffer severe production artifacts when stitching **`T+0` real-time quotes** against **`T+1` evening/morning-settled valuations, margin balances, and exchange derivatives CSVs** — producing fake end-of-series cliffs, clobbered SQLite columns on partial timeouts, and cross-timezone lookahead leaks. `stock_monitor` solves this structurally through a dedicated **`DataContinuityEngine` (`data/continuity.py`)** paired with a **Non-Destructive SQLite WAL Upsert Engine**:

<p align="center">
  <img src="docs/assets/zero-cliff-continuity.svg" alt="Zero-Cliff Data Continuity Engine and Multi-Calendar Causal Alignment Pipeline" width="100%"/>
</p>

| Engineering Dimension | Typical Quant Script / Dashboard Failure | `stock_monitor` Framework-Level Solution |
| :--- | :--- | :--- |
| **Incremental Upsert Safety** | `INSERT OR REPLACE` deletes the entire row; if a lagging `T+1` endpoint (`PE_TTM`, `DivYield`, option Greeks, or CFFEX Top-20 seats) returns `NaN` or times out, previously persisted observations are wiped out. | **Atomic `ON CONFLICT DO UPDATE` + `COALESCE`**: Nullable enrichment columns update via `COALESCE(excluded.col, db.col)` inside SQLite, guaranteeing transient `NULL`s never erase stored authoritative data. |
| **Source-Fidelity Monotonicity** | Fast sample-based incremental syncs overwrite historical rows computed across all `5,200+` A-shares. | **SQL-Level Fidelity Rank Guard**: Enforces `full_all_a [Rank 3] > live_all_a [Rank 2] > stratified_120 [Rank 1]` monotonically while still allowing `T+1` margin and ETF share-flow enrichments to merge non-destructively. |
| **`T+0` Price vs `T+1` Valuation Lag** | Index closes update at `15:00 CST` while official fundamentals remain at `T-1`; falling back to static constants (`3.60%` yield or `16.5` PE) creates artificial cliff drops. | **Causal Price-Ratio Tail Scaling (Zero Magic Numbers)**: Automatically propagates `T+0` price moves from the latest valid anchor $t^*$ via $\text{DY}_t = \text{DY}_{t^*} \cdot (P_{t^*}/P_t)$ and $\text{PE}_t = \text{PE}_{t^*} \cdot (P_t/P_{t^*})$, converging seamlessly once `T+1` official settlement arrives. |
| **Incremental Seam Stitching** | Short `lmt=5` K-line pulls overwrite bar-0 `prev_close` with `open`, while migrated Beijing Stock Exchange (`43/83/87 → 920`) aliases double-count ~265 stocks in live snapshots. | **SQLite Anchor Stitching & BSE Alias Deduplication**: Stitches bar-0 `prev_close` & `adj_factor` from stored SQLite bars (auto-expanding `lmt` if warmup `< 260` bars) and deduplicates BSE `920xxx` aliases for 100% universe parity. |
| **Cross-Market Point-in-Time Causality** | Naively joining `US SOXX / US10Y` or post-midnight `SGX A50` by calendar date leaks future overnight closes into session `T`. | **UTC Session-Close Alignment + `effective_as_of_ts` Midnight Ceiling**: Enforces $\text{Close}_{\text{UTC}}(\text{src}) \le \text{Close}_{\text{UTC}}(\text{SSE})$, clips post-midnight `T+1` offshore bars automatically, and bans `.bfill()` across `data/` & `operators/` via unit tests. |
| **Frontend Performance & XSS Safety** | Heavy multi-megabyte charting bundles, sluggish multi-chart hover sync, and unsafe HTML string interpolation. | **Zero-Dependency Two-Stage 60fps SVG Engine (`mountInteractiveChart`)**: Static SVG geometry separated from `requestAnimationFrame` 2D `(x, y)` nearest-curve snapping, polyline dimming, and edge-flipping tooltips with **0 `innerHTML`**. |

```mermaid
flowchart LR
    Req["Web / CLI Request"] --> Gate{"30s Intraday TTL /<br/>Off-Hours Instant Policy"}
    Gate -- "Fresh Local Snapshot (<30ms)" --> Out["Schema v16 Bilingual Payload + 60fps SVG"]
    Gate -- "Cache Miss / Manual Sync" --> Fetch["6 Concurrent Zero-Key Feeds<br/>(CSIndex/Tencent/Sina/CFFEX/EastMoney)"]
    Fetch --> Cont["DataContinuityEngine<br/>(Price-Ratio Scaling · Seam Stitch · 920 Dedup)"]
    Cont --> DB[("SQLite WAL<br/>(ON CONFLICT COALESCE + Fidelity Rank)")]
    DB --> Prov["MarketDataProvider<br/>(UTC Causal Alignment + Midnight Ceiling)"]
    Prov --> Eval["Factors & Modules M1–M6<br/>(Pure Vectorized Operators · Polarity Scoring)"]
    Eval --> Out
```

---

## 3. Quantitative Indicator Advantages: Institutional Fixes for Retail Blind Spots

Standard textbook indicators break down in China A-shares due to **daily price limits (`10%/20%/30%`), clustered May–July ex-dividend drops, static-basket survivorship bias, and U-shaped intraday volume profiles**. Every indicator in `stock_monitor` is engineered for A-share market microstructure:

| Domain | Naive Retail Metric / Common Pitfall | `stock_monitor` Institutional Formulation |
| :--- | :--- | :--- |
| **1. Pareto Siphon & Tail Liquidity** (`#pareto-conc-chart` / `M1.07`) | Plotting a single head-crowding curve leaves the middle 40%–90% of the market invisible, obscuring whether leaders are draining mid-caps or lifting the whole market. | **Complete 100%-Partition Cross-Section (`Top 10% + 10%–50% Mid-Tier + Bottom 50% Tail ≡ 100%`, with `Top 5%` nested inside `Top 10%`) + `40D` Pairwise Corr $\rho$**: Tracks exact liquidity migration across head (~520), mid-tier (~2,080), and tail (~2,600) equities in both `%` and `RMB` volume. |
| **2. Cap-Tier Destination & Intraday Volume** (`#index-tier-chart` / `M1.12`) | Overlapping index shares (`CSI 300` + `ChiNext` + `STAR 50`) fail to sum to 100%, and linear intraday volume extrapolation severely misestimates full-day turnover at `10:00` or `14:00`. | **Mutually Exclusive 4-Tier Cap Identity (`CSI 300 [incl. SSE 50] + CSI 500 + CSI 1000 + Micro-Cap Residual ≡ 100%`) + Empirical A-Share U-Curve Intraday Projection**. |
| **3. Realized Dividend Yield & Golden Pit** (`M4.24` / `M4.31`) | Tracking `000922` price index mistakes May–July ex-dividend price drops for technical breakdowns and suffers static dividend-yield cliffs. | **`000922` Price × `H00922` Total-Return Dual-Series Separation**: Extracts exact 244-session realized cash dividend points, computes `DivYield - CN10Y/CN30Y` dual spreads and total-return `250D` Golden Pit drawdowns, and vetoes value traps via **`JM/J/SC` Coal & Crude Futures Breakdown Guards**. |
| **4. Broad Tech Benchmark & Track Rotation** (`M3.17 – M3.25`) | Backtesting today's AI winners over the past 3 years injects severe survivorship bias; single mega-cap spikes mask internal breadth decay. | **Dual-Layer Survivorship-Bias-Free Design**: Official 1,000+ stock composite (`45% 000993 + 20% 000994 + 20% 399808 + 15% 513180`) on top × **7 Zero-Overlap Hard-Tech Tracks** (`15%` single-stock float-cap cap) with internal `MA20/60` breadth, `JdK RRG`, and 60-stock margin divergence. |
| **5. Limit-Lock-Adjusted `Log-TRIN`** (`M1.02`) | Standard Arms Index (`TRIN`) spikes falsely on bullish limit-up waves because locked one-word limit-up stocks have near-zero turnover. | **One-Word Limit-Lock-Excluded `Log-TRIN`**: Excludes locked limit-up/down stocks from both count and turnover ratios and applies symmetric log scaling. |
| **6. True Futures Basis & Homogeneous Options** (`M2.09 – M2.15`) | Treating seasonal May–July dividend discounts on `IH/IF/IC/IM` as "institutional shorting"; mixing CFFEX `IO` and front-month ETF option PCRs. | **Seasonal Dividend-Adjusted Annualized Basis + Homogeneous CFFEX `IO/MO` & 4-Expiry `588000` Option Chains**: Combines roll-safe `OI × Price × Basis` resonance, Top-20 member net short ratios, and Volatility Risk Premium (`VRP = IV - RV20`). |
| **7. Sign-Safe Right-Skewed `RSRS`** (`operators/regression.py`) | Classic `Z * R² * β` multiplies negative `Z` by negative slope $\beta < 0$, flipping sign into a false bullish signal during steep crashes! | **Sign-Preserving `Z * R² * |β|`**: Preserves the directional sign of `Z` across all regimes while still rewarding high-$R^2$ right-tail breakouts. |
| **8. Barbell Risk Budgeting** (`M5.35`) | Assuming a `50/50` capital split between Tech and Dividend equals balanced risk (when high-vol Tech actually drives `80%+` of portfolio variance). | **Exact 1:1 Euler Covariance Variance Share**: Computes $\frac{\sigma_T^2 + \rho\sigma_T\sigma_D}{\sigma_T^2 + \sigma_D^2 + 2\rho\sigma_T\sigma_D}$ to reveal true ex-ante volatility concentration. |

---

## 4. Six-Layer Clean Architecture & Module Boundary Contracts

The repository enforces a strict **inward dependency graph** where every file in `src/stock_monitor/` is capped at **`<= 710` lines**, with zero circular imports and zero legacy compatibility shims:

<p align="center">
  <img src="docs/assets/architecture-overview.svg" alt="stock_monitor Six-Layer Clean Architecture and Module Boundaries" width="100%"/>
</p>

### Enforced Layer & Boundary Contract Matrix

| Layer | Package | Responsibility Boundary | Allowed Imports (Inward) | Strictly Forbidden (CI Contract Gate) |
| :--- | :--- | :--- | :--- | :--- |
| **L1 Delivery** | `web/` · `cli.py` | Starlette ASGI API, zero-dependency 60fps ES-Module SVG UI, Click CLI | `engine/service.py`, `catalog/`, `i18n.py` | Direct SQLite queries, upstream HTTP scrapers, or `innerHTML` in JS |
| **L2 Orchestration** | `engine/` · `i18n.py` | `CockpitService` (30s TTL / off-hours policy, runtime universe CRUD) & `DashboardEngine` | `modules/`, `factors/`, `data/`, `catalog/`, `domain/` | Scattered hardcoded thresholds (all injected from `config/*.yaml`) |
| **L3 Quant & Docs** | `modules/` · `catalog/` | Evaluators for Modules `M1–M5` & 51-item single-source bilingual formula encyclopedia | `factors/`, `operators/`, `data/provider.py`, `domain/` | Direct imports from `data/sources/*`; upward imports from `catalog/` |
| **L4 Factor Pipelines** | `factors/` | Basket synthesis, 3-level stock resonance, 750D liquidity history, polarity-exact scoring | `operators/`, `data/provider.py`, `domain/` | `scoring.py` depends strictly inward on `domain/indicator_meta.py` (never `catalog/`) |
| **L5 Math Kernel** | `operators/` | Stateless vectorized `numpy/pandas` operators (breadth, roll-safe futures, `RSRS`, `LLT/RRG`, causal pct) | `domain/` | **Zero I/O, zero network, zero global state, zero `.bfill()`** |
| **L6 Domain Core** | `domain/` | Immutable DTOs & `Schema v16` validator, `unit_registry`, `indicator_meta`, `constituent_panels` | Python stdlib only | Any database, web, or third-party networking dependency |
| **Orthogonal Data** | `data/` | 6 concurrent zero-key feeds, `DataContinuityEngine`, non-destructive SQLite WAL, UTC-causal `MarketDataProvider` | `operators/`, `domain/` | Mutating live `stock_monitor.db` from demo scenarios; any `.bfill()` |

---

## 5. The 6 Quantitative Modules & Hero / Matrix Topology

The system catalogs **56 items** (**49 core indicators** [5 promoted into the 6 Top Hero Observatories + 44 orthogonal detail cards, with **`L1 Core / All (L1+L2)`** tiered learning toggle] + **5 Dividend checklist rules** + **2 dynamic synthesis pipelines**):

| Module | IDs | Top Hero / Detail Matrix Layout | Quantitative Coverage |
| :--- | :--- | :--- | :--- |
| **1. Broad Market & Breadth** | `M1.01 – M1.15` | **3 Hero Charts** (All-A Volume MAs · 100%-Partition Pareto `5%/10%/10%–50%/50%` · Cap-Tier Destination) + **13 Cards** | All-A `ERP` + **SSE Composite `PE_TTM` & 3Y Pct**, limit-lock-adjusted `Log-TRIN`, `MA20/60/200` breadth, normalized `McClellan` & `ZBT`, `60D/250D NH-NL%`, total float turnover & `Amihud ILLIQ`, 100%-partition Pareto concentration & `40D` pairwise correlation, margin/ETF flows & limit-up heat, Huatai Vol/Turn ratio, `T+1` `RZYEZB`, U-curve projected turnover, **A-Share Cap & Style Spectrum (`M1.13`)**, **DR007 vs PBOC Policy Rate Anchor (2026-11 O/N 1.25% switch) & 1Y AAA NCD (`M1.14`)**, **PBOC Open Market Net Liquidity (`OMO / Outright Repo / MLF`) bidirectional bar chart (`M1.15`)** |
| **2. Options & Futures Smart Money** | `M2.09 – M2.20` | **12 Cards** (3 Index Futures + 4 Options Surface + 5 Cross-Asset & Offshore Macro) | `IH/IF/IC/IM` dividend-adjusted annualized basis, far-minus-front slope `pp`, `OI × Price × Basis` + Top-20 net short, `CSI 300 IO` & `CSI 1000 MO` ATM IV / PCR / 25D Skew, `VRP`, `MO - IO` IV & skew scissors, `CSI 300 vs 30Y TL` double-kill guard, offshore `A50/HSTECH/USDCNH`, `CN10Y - US10Y` spread, **Copper/Gold (`CU/AU`) + `NHCI` + `M1-M2` Macro Clock (`M2.19`)**, **Offshore RMB `CNH HIBOR` (O/N, 1W, 3M) (`M2.20`)** |
| **3. Dual-Layer Broad Tech & 7 Tracks** | `M3.17 – M3.25` | **2 Hero Charts** (TMT `38.5%` Share Corridor · 7-Track `JdK RRG` + 20D Sharpe) + **7 Cards** | Official Broad Tech Composite (`000993/000994/399808/513180`) × 7 Zero-Overlap Tracks (Computing / Domestic Sub / Semis / AI Software / Robotics & EV / New Energy / HK Tech): TMT share corridor, TMT & 7-track `MA20/60` breadth, `Broad / A-Tech / HK-Tech` excess `RS` & `20D BIAS`, sign-safe right-skewed `RSRS` & `LLT`, `STAR 50 (588000)` 25D skew, UTC-causal `SOXX + QQQ + GFEX SI`, `20D VPC` & dispersion, 60-stock tech margin divergence |
| **4. CSI Dividend Defense** | `M4.24 – M4.31` + `R1–R5` | **8 Cards** + **5-Rule Entry/Exit Checklist Panel** | Realized `H00922/000922` yield minus `CN10Y/CN30Y` dual spreads, Dividend turnover share, `20D RV` & `RSI(14)` top divergence, `16 Stable vs 16 Cyclical` breadth split, `JM/J/SC` coal & crude breakdown guard, 20-pair raw-parity `HSAHP` premium, dividend calendar seasonality, total-return `250D` Golden Pit drawdown & `60D` bond beta |
| **5. Barbell Scissors & Regime** | `M5.31 – M5.35` | **1 Hero Chart** (`20D / 60D / A-Tech` Return Scissors) + **4 Cards** | Multi-horizon Tech-minus-Dividend excess return scissors, `TMT / Dividend` crowding ratio, `IM/IH + 30Y TL` 3-factor compass, 5-state objective `MarketRegime` & trigger synthesizer, 1:1 equal-capital Euler covariance risk share |
| **6. Dynamic Sectors & Watchlist** | `M6.A – M6.B` | **Runtime Synthesis Panels** (Zero-Code Web & CLI CRUD) | Custom thematic basket synthesis (`BasketSynthesizer`: automatic breadth, crowding, `RRG` & `RSRS`) and individual stock **3-Level Resonance (`Broad × Sector × Stock`)** + `qfq`-anchored RMB Wilder `2×ATR(14)` volatility references |

---

## 6. Quick Start & CLI Playbook

### 1. Launch the Interactive Local Web Cockpit
```bash
.venv/bin/stock_monitor serve --host 127.0.0.1 --port 8050
```
- **Live Quant Cockpit**: Open **http://127.0.0.1:8050** (supports **`中文 | EN`** instant switching, `7D–3Y` synchronized lookback windows, historical session replay, multi-curve legend filtering, 2D nearest-curve hover snapping, and **`⛶ Zoom / ⤢ Fullscreen (F)`**).
- **Bilingual Formula Encyclopedia**: Open **http://127.0.0.1:8050/guide** (or click **`Guide ↗`** on any chart/card) for exact formulas, data sources, signal thresholds, and microstructure pitfalls across all 56 cataloged items.

### 2. Live Sync, Full-Market Historical Backfill & CLI Inspection
```bash
# Synchronize multi-source live market data and recompute the latest snapshot
.venv/bin/stock_monitor sync

# (Optional) One-time ~75s full-market (~5,200 active A-shares) 3.5Y breadth & 100% Pareto backfill
.venv/bin/stock_monitor backfill-breadth

# Print the latest objective regime state, 4-pillar scores, and rule triggers in terminal
.venv/bin/stock_monitor status --scenario live
```

### 3. Zero-Code Dynamic Sectors & Watchlist Stocks
Manage custom baskets or watchlist equities via the inline Web UI forms or CLI (persisted to SQLite `universe_overrides` without touching Python code):
```bash
.venv/bin/stock_monitor universe add-sector \
  --symbol SECTOR:ROBOTICS \
  --name "Humanoid Robotics" \
  --members "002050.SZ,603728.SH"

.venv/bin/stock_monitor universe add-stock \
  --symbol 603019.SH \
  --name "Sugon Information Industry" \
  --parent-sector SECTOR:COMPUTING

.venv/bin/stock_monitor universe list
```

### 4. Run Test Suite & Architecture / Coverage Gate (`>= 85%`)
```bash
.venv/bin/pytest -v
.venv/bin/python scripts/check_coverage.py
```

> **Further Reading**: See [docs/architecture.md](docs/architecture.md) for cross-market UTC causal alignment proofs, roll-safe futures operators, and full architectural invariants.
