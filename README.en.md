# A-Share Live Quant Regime & Barbell Rotation Cockpit (`stock_monitor`)

**Language / 语言**: [简体中文](README.md) | **English**

---

`stock_monitor` is an extensible, local-first quantitative regime detection and portfolio allocation system for China A-shares. Built around an institutional **Barbell Allocation Strategy** (**Hard Tech Offense [Computing Infrastructure / Domestic Substitution / Semiconductor Cycle] × Dividend Low-Vol Defense × Treasury/Cash Buffer**), it synchronizes real-time multi-asset China market feeds and computes **42 quantitative indicator groups across 6 modules** to produce objective regime classifications and target weights.

---

## Key Capabilities

1. **Zero-Key Multi-Source Real-Time Market Sync**
   - Concurrently ingests **Tencent batch quotes & adjusted K-lines** (~5,200+ active A-shares real-time cross-section, core benchmarks, and mutually exclusive TMT sector indices), **Sina CFFEX/commodity/global futures, FX & SSE ETF Option Greeks**, **official CFFEX Top-20 member positioning XML**, and **EastMoney macro Treasury yields & margin trading balances**.
2. **6 Modules, 42 Institutional Quantitative Indicator Groups**
   - Spans broad market valuation & microstructure, futures/bond/commodity/option smart money, hard-tech crowding & JdK Relative Rotation Graphs (`RRG`), explicit 5-rule Dividend entry/exit checklists, Barbell return scissors & inverse-volatility risk-parity benchmarks, plus 3-level stock resonance & Wilder `2×ATR` trailing stops.
3. **Smart SQLite Cache & Dynamic Breakpoint Resume**
   - **Intraday Anti-Burst TTL (`30s`)**: During A-share trading hours (`09:15–11:35`, `12:55–15:05` CST), browser reloads within 30 seconds serve the cached SQLite snapshot instantly (`< 30ms`) to prevent upstream rate-limiting.
   - **Off-Hours / Post-Close Instant Load**: During lunch break, post-close evenings (once the `15:00` session close is stored), and weekends, opening or refreshing the page loads directly from SQLite in `< 30ms` with zero redundant 5,200-stock HTTP requests.
   - **Manual Force Refresh (`↻ Refresh Live Data`)**: Clicking the top-right button (`POST /api/v1/sync`) always bypasses TTL/off-hours cache and pulls fresh live quotes on demand.
   - **`MAX(trade_date)` Dynamic Breakpoint Resume**: Queries SQLite `MAX(trade_date)` automatically — pulling only `lmt=2` bars intraday while reusing stored adjustment factors, or computing exact missing weekday sessions after multi-day/weekly gaps (`lmt=3..420`).
4. **Unified Modular Chart Interaction Engine & Bilingual UI**
   - Built on a clean **ES Module frontend architecture** (`src/stock_monitor/web/static/js/`), every chart on the page (**JdK RRG 4-Quadrant Graph**, **Barbell 20D Return Scissors**, and **all 40 Indicator Mini-Sparklines**) runs on the two-stage `chart_engine.js` framework: **hover to preview exact session date & metrics, leave to instantly reset to initial state, and click to pin/unpin in place**.
   - Full **`中文 | EN`** switcher, historical trading-date replay selector, and synchronized **`7D / 30D / 60D`** lookback window toggle.

---

## Overview of the 6 Quantitative Modules

| Module | IDs | Core Quantitative Dimensions |
| :--- | :--- | :--- |
| **1. Broad Market & Breadth** | `M1.01 – M1.10` | All-A Equity Risk Premium (`ERP`), limit-lock-adjusted turnover `Log-TRIN` & 10D geometric mean, `MA20/60/200` breadth matrix, size-normalized `McClellan` Oscillator & Summation Index (`MSI`), `Zweig` Breadth Thrust (`ZBT`), `60D/250D NH-NL%`, free-float turnover & `Amihud ILLIQ`, Top 5% turnover concentration & pairwise correlation, margin buy ratio & broken limit-up heat, Huatai Vol/Turnover Bull-Bear ratio |
| **2. Futures & Option Smart Money** | `M2.09 – M2.17` | CFFEX `IH/IF/IC/IM` annualized basis, far-minus-front term slope, `OI × Price × Basis` 3D resonance, Top-20 member net short ratio & `Vol/OI` speculation, `CSI 300 vs 30Y Treasury (TL)` double-kill guard & yield curve regime, Industrial/Gold ratio + commodity `Backwardation %` + `HC/RB`, `300ETF` Option `iVIX / PCR / 25D Skew`, offshore `SGX A50 / HSTECH / USD-CNH` lead, China-US 10Y yield spread (`CN10Y - Causal US10Y`) |
| **3. Hard Tech Offense Radar** | `M3.17 – M3.24` | **Computing Infrastructure / Domestic Substitution / Semiconductor Cycle** (zero-overlap 3-way split): TMT 4-sector turnover share (`>38.5%` red crowding alert), internal `MA20/MA60` breadth & narrow-leadership divergence, excess `RS` vs CSI 300 & `20D BIAS`, sign-safe right-skewed `RSRS` & `LLT` low-lag trend slope, `JdK RRG` 4-quadrant coordinates & `20D` Sharpe ranking, `STAR 50` Option call skew, UTC-causal `US SOX` + GFEX Silicon (`SI`), `20D` volume-price correlation (`VPC`) & return dispersion |
| **4. Dividend Low-Vol Defense** | `M4.24 – M4.31` | CSI Dividend yield minus `CN10Y / CN30Y` dual spreads, Dividend turnover share of All-A, `20D` realized vol spike & `RSI(14)` top divergence, internal `MA20` shrinkage & `Stable vs Cyclical` split, `JM/J/SC` coal & crude breakdown trap guard, Hang Seng `HSAHP` AH-premium index, seasonal dividend window, `250D` "Golden Pit" drawdown & `60D` bond beta, plus an explicit **5-Rule Entry/Exit Checklist** |
| **5. Barbell & Master Cockpit** | `M5.31 – M5.35` | `Tech - Dividend` 20D/60D return scissors, TMT/Dividend turnover crowding ratio, `IM/IH + 30Y TL` derivatives style compass, `0–100` 3D Master Cockpit regime engine, **Inverse-Volatility Risk-Parity Benchmark & Active Risk-Contribution Share %** |
| **6. Dynamic Sectors & Watchlist** | `M6.35 – M6.36` | Zero-code runtime synthesis for custom thematic baskets (breadth, crowding, `RRG`, `RSRS`) and individual stock **3-Level Resonance (`Broad × Sector × Stock`)** + Wilder `2×ATR(14)` trailing stops |

---

## Modular Architecture

```text
stock_monitor/
├── config/
│   ├── settings.yaml              # Lookback windows, thresholds & default live source config
│   └── universe.yaml              # Core benchmarks, offense/defense baskets & initial watchlist
├── src/stock_monitor/
│   ├── domain/                    # Domain entities, enums, board limit rules & signal models
│   ├── operators/                 # Pure vectorized math operators (breadth, derivatives, RSRS, LLT, RRG)
│   ├── data/
│   │   ├── sqlite_store.py        # SQLite WAL persistence, snapshot metadata & breakpoint queries
│   │   ├── provider.py            # Canonical MarketDataProvider, BasketSynthesizer & UTC causal alignment
│   │   └── sources/
│   │       ├── live_source.py     # Concurrent live ingestion + Smart TTL/off-hours cache + MAX(trade_date) resume
│   │       └── demo_source.py     # Offline stress-test scenario generator for CLI verification
│   ├── modules/                   # Evaluators for Modules 1–5
│   ├── catalog/                   # ★ Single-source-of-truth Bilingual Indicator Encyclopedia
│   │   ├── schema.py              # Typed doc specs, signal playbooks & live YAML threshold interpolation
│   │   ├── entries_m1_m2.py       # Bilingual formulas & intuition for Modules 1–2
│   │   └── entries_m3_m6.py       # Bilingual formulas & intuition for Modules 3–6 & Checklist rules
│   ├── engine/runner.py           # DashboardEngine snapshot orchestrator
│   ├── i18n.py                    # Backend EN/ZH localization engine (derived from catalog)
│   └── web/
│       ├── app.py                 # Starlette ASGI REST API (/guide & /api/v1/catalog)
│       └── static/
│           ├── index.html         # Responsive Quant Cockpit shell with #anchor deep-links
│           ├── guide.html         # ★ Bilingual Indicator Encyclopedia & Formula Guide (/guide)
│           ├── styles.css         # Dark terminal styling & GPU-composited tooltip classes
│           └── js/                # ★ Modular ES-Module Frontend
│               ├── dom.js         # XSS-safe DOM/SVG builders & session-date resolvers
│               ├── lang.js        # Shared cross-page / cross-tab ZH|EN language state bus
│               ├── i18n.js        # Bilingual UI, chart & encyclopedia dictionary
│               ├── chart_engine.js        # ★ Two-stage interactive SVG framework (Draw + Interact)
│               ├── charts/
│               │   ├── rrg_chart.js       # 2D multi-trajectory JdK RRG module
│               │   ├── time_series_chart.js # Reusable 1D time-series & Barbell Scissors module
│               │   └── sparkline_chart.js # Interactive mini-sparkline module for all 40 indicators
│               ├── guide.js       # Encyclopedia search, polarity filter & hash highlight controller
│               └── main.js        # State coordinator, API client & panel renderers
└── tests/                         # Unit & end-to-end integration tests (>92% statement coverage)
```

> **Adding New Interactive Charts**: Create a module under `src/stock_monitor/web/static/js/charts/` calling `mountInteractiveChart(host, { draw, hitTest, describeHit })`. Stage 1 (`draw`) renders static SVG primitives; Stage 2 (`hitTest` + `describeHit`) automatically gains 60fps `requestAnimationFrame` hover tracking, viewport-aware edge-flipping tooltips, click-to-pin locking, and instant `mouseleave` reset.

---

## Quick Start

### 1. Launch the Live Interactive Web Cockpit
```bash
.venv/bin/stock_monitor serve --host 127.0.0.1 --port 8050
```
Open **http://127.0.0.1:8050** in your browser, or click **📖 Indicator Guide** (**http://127.0.0.1:8050/guide**, also deep-linked from every indicator card) to browse the bilingual formula & threshold encyclopedia across all 47 indicators, checklist rules, and synthesis models.

### 2. Sync & Inspect via CLI
```bash
.venv/bin/stock_monitor sync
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
