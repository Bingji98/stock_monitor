# A-Share Live Quant Regime & Barbell Rotation Cockpit (`stock_monitor`)

**Language / 语言**: [简体中文](README.md) | **English**

---

`stock_monitor` is an extensible, local-first quantitative signal, rule-trigger, and liquidity observatory for China A-shares. Built around an objective **Tech-vs-Dividend Barbell Observatory** (**Dual-Layer Broad Tech Offense [Official Broad Indices `000993/000994/399808/513180` × 7 Zero-Overlap Rotation Tracks] × CSI Dividend Defense [`000922` Price / `H00922` Total-Return Separation]**), it synchronizes real-time multi-asset China market feeds and computes **51 cataloged items across 6 modules (44 core indicators + 5 Dividend checklist rules + 2 synthesis pipelines)** with zero subjective portfolio weight prescriptions.

---

## Key Capabilities

1. **Zero-Key Multi-Source Real-Time Sync (Point-in-Time Causal & Split-Adjusted)**
   - Concurrently ingests **official CSIndex `perf/index-perf` feeds** (`000985` CSI All-Share, `000922` CSI Dividend Price, `H00922` CSI Dividend Total Return, and mutually exclusive `000993 + 000994` TMT indices), **Tencent batch quotes, Broad ETF circulating shares & `qfq`/`hfq` K-lines** (~5,200+ active A-shares), **Sina dated CFFEX & `01/05/09` commodity contracts + SSE ETF Options**, **official CFFEX daily CSV + Top-20 member XML (including `MO` CSI 1000 Options)**, and **EastMoney Treasury yields & margin net buy**.
2. **6 Modules, 46 Quantitative Indicator Groups (44 Core Indicators + 2 Synthesis Models, Zero Fake Backfills)**
   - Spans broad market valuation & microstructure (including full 5,200+ A-share historical breadth/concentration backfill & empirical U-curve intraday full-day turnover projection), options volatility surfaces / VRP / futures smart money, hard-tech crowding & JdK Relative Rotation Graphs (`RRG`), explicit 5-rule CSI Dividend checklists, Barbell return scissors & exact Euler covariance risk contribution (`w_i (Σw)_i / (w^T Σ w)`), plus 3-level stock resonance & `qfq`-anchored RMB `2×ATR` volatility references. Unobserved historical option/limit-up metrics are stored explicitly as `NULL` rather than synthetic formulas.
3. **Physical Live/Demo SQLite Isolation & Safe Slice Sync**
   - **Physical Scenario Isolation**: Offline stress-test scenarios write exclusively to isolated `stock_monitor_demo_<scenario>.db` files, never mutating live `stock_monitor.db` tables.
   - **Strict Incremental Slice Writes**: Incremental sync reads warmup history for rolling windows while writing strictly within fetched `target_dates` and preserving previously recorded live cross-sectional observations.
   - **Intraday Anti-Burst TTL (`30s`) & Off-Hours Instant Load**: Serves cached snapshots in `< 30ms` within 30s intraday or post-close, with manual **`↻ Sync Live Data`** override (`POST /api/v1/sync`).
4. **Unified Modular Chart Engine, Hero/Matrix Deduplication & Canonical Unit Registry**
   - The **6 Top Hero Charts** (**All-A Turnover & 5D/20D/60D MAs**, **Tech TMT & Broad Tech Share Corridor + 20D/60D MAs**, **All-A Pareto Top 1%/5%/10% & Bottom 50% Siphon + 40D Pairwise Corr**, **All-A Cap-Tier [300(50)/500/1000/Micro] & ChiNext/STAR50/BSE50 Destination**, **JdK RRG 4-Quadrant Graph + 20D Sharpe**, and **Multi-Horizon 20D/60D/A-Tech Scissors**) absorb all curves from overlapping small cards, leaving **39 orthogonal detail indicator cards** in the bottom matrix (while keeping all 44 core indicators active in backend scoring and `/guide`). Every chart supports **additive/subtractive multi-curve toggling**, **2D curve-snapping hover tooltips (`%` + `RMB` volume)**, and **one-click `⛶ Zoom` + `⤢ Fullscreen (F)`**.
   - `domain/unit_registry.py` enforces exact bilingual physical units (`USD / 美元`, `RMB/t / 元/吨`, `RMB/bbl / 元/桶`, `RMB / 元`, `x / 倍`, `pp`, `%/100M / %/亿`), while `domain/constituent_panels.py` provides stratified statistically significant constituent panels (120-stock All-A breadth, 4×16=64 TMT breadth, 16+16=32 Dividend Stable/Cyclical breadth, 20-stock HK Tech breadth, 20-pair A+H `HSAHP`, 8 Broad ETFs).
   - Full **`中文 | EN`** switcher, historical trading-date replay selector, and **`7D / 30D / 90D / 180D / 1Y / 3Y`** lookback window selector.

---

## Overview of the 6 Quantitative Modules

| Module | IDs | Core Quantitative Dimensions |
| :--- | :--- | :--- |
| **1. Broad Market & Breadth** | `M1.01 – M1.12` | All-A Equity Risk Premium (`ERP`), limit-lock-adjusted turnover `Log-TRIN` & 10D geometric mean, `MA20/60/200` breadth matrix, size-normalized `McClellan` Oscillator & Summation Index (`MSI`), `Zweig` Breadth Thrust (`ZBT`), `60D/250D NH-NL%`, free-float turnover & `Amihud ILLIQ`, Top 5% turnover concentration & pairwise correlation, margin buy flow & broken limit-up heat, Huatai Vol/Turnover Bull-Bear ratio, All-A Margin Balance / Circulating Cap Ratio (`RZYEZB`, strictly `T+1` causal) & 5D net flow, **All-A Daily Turnover (Trillion RMB, with intraday U-curve full-day projection) & 5D/20D Volume Ratio** |
| **2. Options & Futures Smart Money** | `M2.09 – M2.18` | **Streamlined 3-Card Index Futures Core** (`IH/IF/IC/IM` dividend-adjusted annualized basis, far-minus-front term slope `pp`, unified `OI × Price × Basis` resonance + Top-20 seat net short & `Vol/OI`) + **4-Pillar Options Suite** (`CSI 300 IO/510300` ATM iVIX / OI & Vol PCR / 25D Skew, `CSI 1000 MO` small-cap ATM IV / OI & Vol PCR / 25D Skew, **Option Volatility Risk Premium `VRP = IV - RV20`**, **Small-vs-Large Option IV Scissors & Skew Divergence `MO - IO`**) + **Cross-Asset & Offshore Guards** (`CSI 300 vs 30Y TL` double-kill guard, offshore `SGX A50 / HSTECH / USD-CNH` lead, `CN10Y - Causal US10Y` spread) |
| **3. Dual-Layer Broad Tech & 7 Tracks** | `M3.17 – M3.25` | **Survivorship-Bias-Free Official Broad Tech Composite** (`45% 000993 InfoTech + 20% 000994 Comm + 20% 399808 New Energy + 15% 513180 HK Tech ETF`) + **7 Zero-Overlap Rotation Tracks** (Computing Infra / Domestic Sub / Semiconductor / AI Software / Robotics & EV / New Energy Tech / HK Hang Seng Tech, 60 A-shares w/ `15%` single-stock cap + 10-stock HK internal breadth): TMT & Broad-Tech turnover share (`>38.5%` TMT red line preserved), TMT & 7-track `MA20/MA60` breadth, separated `Broad Tech / Pure A-Share Tech / HK Tech` excess `RS` & `20D BIAS`, sign-safe right-skewed `RSRS` & `LLT`, 7-track `JdK RRG` & Leader Sharpe, `STAR 50` Option call skew, UTC-causal `US SOXX + US QQQ/NDX` + GFEX Silicon (`SI`), `20D` `VPC` & 7-track dispersion, **60-Stock Margin Crowding & Leverage-Chasing Divergence** |
| **4. CSI Dividend Defense** | `M4.24 – M4.31` | CSI Dividend realized total-return yield (`H00922/000922`) minus `CN10Y / CN30Y` dual spreads, Dividend turnover share of All-A, `20D` realized vol spike & `RSI(14)` top divergence, internal `MA20` shrinkage & `Stable vs Cyclical` split, `JM/J/SC` coal & crude breakdown guard, dual-listed A/H premium index (`HSAHP`), seasonal dividend window, `250D` "Golden Pit" total-return drawdown & `60D` bond beta, plus an explicit **5-Rule Entry/Exit Checklist** |
| **5. Tech-Dividend Scissors & Regime** | `M5.31 – M5.35` | `Official Broad Tech / Pure A-Share Tech - CSI Dividend (H00922 total-return)` 20D/60D scissors, TMT & Broad-Tech / Dividend turnover crowding ratio, 3-factor `IM/IH + 30Y TL` compass, 5-state objective regime & rule-trigger synthesizer (no prescriptive portfolio weights), and **1:1 Equal-Capital Euler Variance Share $(\sigma_T^2 + \rho\sigma_T\sigma_D) / (\sigma_T^2 + \sigma_D^2 + 2\rho\sigma_T\sigma_D)$** |
| **6. Dynamic Sectors & Watchlist** | `M6.A – M6.B` | Zero-code runtime synthesis for custom thematic baskets (breadth, crowding, `RRG`, `RSRS`) and individual stock **3-Level Resonance (`Broad × Sector × Stock`)** + `qfq`-anchored RMB Wilder `2×ATR(14)` volatility references |

---

## Modular Architecture

```text
stock_monitor/
├── config/
│   ├── settings.yaml              # Lookback windows, thresholds & default live source config
│   ├── indicators.yaml            # Indicator metadata & parameter registry
│   └── universe.yaml              # Core benchmarks, 7 tech tracks / dividend baskets & initial watchlist
├── src/stock_monitor/
│   ├── domain/                    # Domain DTOs, indicator_meta, unit_registry, constituent_panels & contract validator (v15)
│   ├── operators/                 # Pure vectorized math operators (breadth, roll-safe derivatives, RSRS, LLT, RRG, causal pct)
│   ├── factors/                   # Basket, Equity, Liquidity pipelines & polarity-exact score reconstruction
│   ├── data/
│   │   ├── calendar.py            # Exchange calendars, UTC causal alignment & 30s TTL / off-hours cache policy
│   │   ├── sqlite_store.py        # Clean SQLite WAL persistence (isolated live vs demo DBs + monotonic schema guard)
│   │   ├── provider.py            # Canonical MarketDataProvider, T-1 causal BasketSynthesizer & margin alignment
│   │   └── sources/
│   │       ├── live_source.py             # Concurrent multi-source live facade (exact corporate-action adj & split factors)
│   │       ├── live_calendar_policy.py    # Futures/options roll calendars & incremental window sizing
│   │       ├── live_breadth_backfill.py   # Full ~5,400 A-share breadth, Pareto Top 1%/5%/10%/Bottom 50% & 40D corr backfill
│   │       ├── live_margin_sync.py        # Live All-A snapshot, stratified daily breadth & T+1 RPTA_RZRQ_LSHJ margin sync
│   │       ├── live_macro_sector_sync.py  # Broad ETF shares, 4x16 TMT breadth & macro/offshore/raw-parity HSAHP feeds
│   │       ├── live_derivatives_sync.py   # CFFEX futures/options, live BS SSE ETF options & commodity futures
│   │       ├── live_options_backfill.py   # Dividend-adjusted Black-Scholes IV solver & intraday CFFEX MO option chain
│   │       └── demo_source.py             # Offline stress-test scenario generator
│   ├── modules/                   # Evaluators for Modules 1–5
│   ├── catalog/                   # ★ Single-source-of-truth Bilingual Indicator Encyclopedia (entries_m1..entries_m5_m6)
│   ├── engine/
│   │   ├── service.py             # Application service facade CockpitService (TTL policy, universe CRUD & ui_meta)
│   │   └── runner.py              # DashboardEngine snapshot orchestrator
│   ├── i18n.py                    # Backend EN/ZH localization engine (derived from catalog & unit_registry)
│   └── web/
│       ├── app.py                 # Starlette ASGI REST API (/guide & /api/v1/catalog)
│       └── static/
│           ├── index.html         # Responsive Quant Cockpit shell (6 Hero Panels + 39 Orthogonal Matrix Cards)
│           ├── guide.html         # Bilingual Indicator Encyclopedia & Formula Guide (/guide)
│           ├── styles.css         # Core dark terminal layout & component styling
│           ├── styles_charts.css  # Interactive SVG charts, zoom modal & encyclopedia styling
│           └── js/                # ★ Zero-Dependency ES-Module Frontend
│               ├── dom.js & lang.js        # XSS-safe DOM/SVG builders & cross-tab ZH|EN bus
│               ├── i18n.js & guide_i18n.js # Separated cockpit & encyclopedia bilingual dictionaries
│               ├── axis_scale.js           # Semantic Y-axis ticks & reference line engine
│               ├── chart_engine.js & chart_modal.js # Two-stage 60fps SVG engine & fullscreen zoom modal
│               ├── hero_panel.js           # Top regime banner & dual-row liquidity strip renderer
│               ├── charts/
│               │   ├── turnover_chart.js      # All-A Turnover MAs & Tech/Broad-Tech Share Corridor
│               │   ├── concentration_chart.js # All-A Pareto Siphon & Cap-Tier / Growth Board Share
│               │   ├── rrg_chart.js           # 2D multi-trajectory JdK RRG module
│               │   ├── scissors_chart.js      # Multi-horizon Barbell Return Scissors module
│               │   ├── indicator_chart.js     # 39-card multi-series renderer & modal stage
│               │   └── curve_readout.js       # 5-column per-curve telemetry breakdown table
│               ├── guide.js       # Encyclopedia search, polarity filter & hash highlight controller
│               └── main.js        # State coordinator, API client & panel renderers
└── tests/                         # Unit & integration tests (including V2 zero-legacy architecture gate, >90% coverage)
```

> **Adding New Interactive Charts**: Create a module under `src/stock_monitor/web/static/js/charts/` calling `mountInteractiveChart(host, { draw, hitTest, describeHit })`. Stage 1 (`draw`) renders static SVG primitives; Stage 2 (`hitTest` + `describeHit`) automatically gains 60fps `requestAnimationFrame` hover tracking, viewport-aware edge-flipping tooltips, click-to-pin locking, and instant `mouseleave` reset.

---

## Quick Start

### 1. Launch the Live Interactive Web Cockpit
```bash
.venv/bin/stock_monitor serve --host 127.0.0.1 --port 8050
```
Open **http://127.0.0.1:8050** in your browser, or click **📖 Indicator Guide** (**http://127.0.0.1:8050/guide**, also deep-linked from every indicator card) to browse the bilingual formula & threshold encyclopedia across all 51 indicators, checklist rules, and synthesis models.

### 2. Sync & Inspect via CLI
```bash
.venv/bin/stock_monitor sync
# Optional one-time ~75s full-market (~5,200 A-shares) historical breadth & Top-5% concentration backfill:
.venv/bin/stock_monitor backfill-breadth
.venv/bin/stock_monitor status --scenario live
```

### 3. Add Custom Sectors or Watchlist Stocks (Zero Code Edits)
Use the inline forms on the Web UI or run:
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

### 4. Run Test Suite & Coverage Gate (`>= 85%`)
```bash
.venv/bin/pytest -v
.venv/bin/python scripts/check_coverage.py
```

See [docs/architecture.md](docs/architecture.md) for mathematical definitions and cross-market UTC causal alignment invariants.
