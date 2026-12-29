# System Architecture: China A-Share Quantitative Regime & Barbell Rotation Cockpit (V2)

> **Interactive English Architecture & Module-Boundary Blueprint**: Open [`docs/architecture_guide.html`](architecture_guide.html) directly in a browser (or visit `/architecture` when running `stock_monitor serve`) for the interactive layer dependency diagram, complete module boundary specs, candid over-design audit, and boundary verification checklist.

## 1. Design Philosophy & Open-Source Inspirations

`stock_monitor` synthesizes four battle-tested open-source quantitative engineering patterns into a lightweight, zero-ops local decision cockpit:

1. **DataProvider & Calendar Decoupling (`Microsoft Qlib`)**: Indicator modules query canonical panels through a unified `MarketDataProvider` interface with explicit `as_of` and UTC session-close alignment, never touching upstream HTTP APIs directly.
2. **Pure Vectorized Operator Kernel (`mpquant/MyTT`)**: `src/stock_monitor/operators/` contains stateless, pure `numpy`/`pandas` vectorized math functions (`LLT`, `RSRS`, `RRG`, `Log-TRIN`, `McClellan`, `Amihud ILLIQ`, causal rolling percentiles) with strict `NaN` and zero-denominator guards.
3. **Layered Canonical Panels (`CNEquity`)**: Clean V2 SQLite WAL storage organizes market history into domain-shaped canonical tables (`equity_bars`, `index_bars`, `futures_daily`, `options_daily`, `etf_shares_daily`, `macro_offshore_daily`, `sw_sector_daily`, `margin_market_daily`, `margin_equity_daily`, `market_breadth_daily`, `cockpit_snapshots`, `universe_overrides`) rather than per-sector tables.
4. **Standardized Factor & Regime Synthesis (`QuantsPlaybook`)**: Every raw metric is converted into a standardized `IndicatorReading` carrying `raw_value`, canonical bilingual physical unit (`domain/unit_registry.py`), causal rolling 3-year percentile (`0-100`), Z-score, 5d/20d marginal deltas, polarity-aware `SignalState`, and bilingual actionable guidance.

---

## 2. Layered Dependency Architecture

```mermaid
flowchart TD
    UI["Web Terminal (6 Hero Panels + 39 Orthogonal Matrix Cards) & Click CLI"] --> Svc["CockpitService (engine/service.py: TTL Policy, Universe CRUD & ui_meta)"]
    Svc --> Engine["DashboardEngine (engine/runner.py: Sync -> Compute -> Snapshot v16)"]
    Engine --> Modules["Decision Modules 1-6 (Broad, SmartMoney, Tech, Dividend, Scissors/Regime, Watchlist)"]
    Engine --> LiqPipe["LiquidityPipeline (All-A, Tech, 100%-Partition Pareto 5/10/10-50/Bot50 & Cap/Board Tiers 750D Series)"]
    Modules --> Factors["Capability-Driven Pipelines (BasketPipeline, EquityPipeline, Scoring)"]
    LiqPipe --> Ops["Vectorized Operators (Trend, Regression, Breadth, Microstructure, Derivatives, Norm)"]
    Factors --> Ops
    Factors --> Prov["DataProvider + BasketSynthesizer + UTC Calendar Aligner + Midnight Ceiling"]
    LiqPipe --> Prov
    Prov --> Store["Non-Destructive SQLite WAL Store (ON CONFLICT COALESCE + Source Fidelity Rank)"]
    Ingest["LiveMarketSource Facade + DataContinuityEngine (Price-Ratio Scaling, Seam Stitch, 920 Dedup)"] --> Store
    Ops --> Domain["Domain Schemas, IndicatorMeta, UnitRegistry, ConstituentPanels & Contract Validator"]
    Ingest --> Domain
    Prov --> Domain
```

**Strict Boundary & Modularity Invariants**:
1. `modules/`, `factors/`, and `web/` never import ingestion implementation mixins directly (`web/app.py` and `cli.py` act as thin HTTP/CLI adapters over `CockpitService`), and `factors/scoring.py` depends strictly inward on `domain/indicator_meta.py` (never upward on `catalog/`).
2. **Contract-Driven Snapshot Validation (`domain/signals.py`)**: `validate_snapshot_contract` dynamically cross-checks `SNAPSHOT_SCHEMA_VERSION` (`16`), `turnover_summary.history` (including `mid10_50_conc_pct`), `trigger_summary`, and `100%` of `core_indicator` IDs in `CORE_INDICATOR_IDS`, auto-invalidating older SQLite snapshots whenever the schema advances while monotonically guarding against stale-process downgrades.
3. **Sub-710-Line File Discipline**: Every Python, JS, HTML, and CSS source file under `src/stock_monitor/` is modularized at or below 710 lines (`live_source.py` composed of `live_calendar_policy`, `live_breadth_backfill`, `live_margin_sync`, `live_macro_sector_sync`, `live_derivatives_sync`, `live_options_backfill`; `catalog/` split into `entries_m1..m5_m6`; frontend split into `hero_panel.js`, `chart_engine.js`, `i18n.js` + `guide_i18n.js`, and `charts/{turnover_chart,concentration_chart,rrg_chart,scissors_chart,indicator_chart,curve_readout}.js` served via `NoCacheStaticFiles`).

---

## 3. Zero-Code Extensibility Contract (Adding Sectors, ETFs & Individual Stocks)

Adding a new sector (e.g., `SECTOR:ROBOTICS`, `SECTOR:BIOTECH`), a thematic ETF, or an individual stock (`688981.SH`, `300308.SZ`, `600900.SH`) requires **zero Python changes**:

1. **Declarative Catalog + Runtime Overrides (`UniverseStore`)**:
   - Base definitions live in `config/universe.yaml`.
   - Dynamic user additions via CLI (`stock_monitor universe add-sector` / `add-stock`) or Web UI (`POST /api/v1/universe/*`) persist to SQLite `universe_overrides` and merge cleanly over base YAML.
2. **Automatic `BasketSynthesizer`**:
   - Custom `sector_basket` entries without a dedicated exchange index automatically synthesize price, turnover, free-float market-cap, and internal `MA20`/`MA60` breadth series from their constituent members (`equal`, `free_float_mv`, or `turnover` weighted).
3. **Capability-Driven Pipelines**:
   - **Any `sector_basket` or `index`** automatically receives: Turnover Crowding % & 3Y Percentile, Internal `MA20`/`MA60` Breadth & Shrinkage Divergence, Relative Strength (`RS` vs Benchmark) & `20d BIAS`, Right-Skewed `RSRS` + `LLT` Trend, `20d Sharpe Momentum`, and **JdK RRG 4-Quadrant Rotation Coordinates** (`Leading`, `Weakening`, `Lagging`, `Improving`).
   - **Any `equity` or `etf` (`barbell_role: watchlist`)** automatically receives a **3-Level Resonance Diagnostic Card** (`Broad × Sector × Stock` + `qfq`-anchored RMB Wilder `2x ATR(14)` volatility reference).

---

## 4. Complete 6-Module Quantitative Catalog (51 Items: 44 Core Indicators + 5 Rules + 2 Pipelines)

| Module | IDs | Count | Quantitative Scope |
| :--- | :--- | :--- | :--- |
| **1. Broad Market & Liquidity** | `M1.01 – M1.12` | 12 (`10` matrix + `M1.07, M1.12` hero) | All-A `ERP`, limit-adjusted `Log-TRIN`, `MA20/60/200` breadth, `McClellan` & `ZBT`, `60D/250D NH-NL%`, total float turnover & `Amihud ILLIQ`, 100%-partition Pareto Top 5%/10%/10%-50%/Bottom 50% & `40D` pairwise correlation, margin buy / ETF flow / limit-up heat, Huatai Vol/Turn ratio, `T+1` `RZYEZB` margin/cap ratio, All-A daily turnover & cap/board destination shares |
| **2. Options & Futures Smart Money** | `M2.09 – M2.18` | 10 (`10` matrix) | `IH/IF/IC/IM` dividend-adjusted basis, term slope `pp`, `OI x Price x Basis` + Top-20 net short & `Vol/OI`, `CSI 300 IO/510300` IV/PCR/Skew, `CSI 1000 MO` IV/PCR/Skew, `VRP = IV - RV20`, `MO - IO` IV & skew scissors, `CSI 300 vs 30Y TL` double-kill guard, offshore `A50/HSTECH/USDCNH`, `CN10Y - Causal US10Y` spread |
| **3. Broad Tech & 7 Tracks** | `M3.17 – M3.25` | 9 (`7` matrix + `M3.17, M3.21` hero) | TMT & Broad-Tech share corridor (`38.5%` red alert), TMT & 7-track `MA20/60` breadth, `Broad / A-Tech / HK-Tech` excess `RS` & `20D BIAS`, right-skewed `RSRS` & `LLT`, 7-track `JdK RRG` & `20D Sharpe`, `STAR 50` option skew, causal `US SOXX + QQQ + GFEX SI`, `20D VPC` & track dispersion, 60-stock tech margin crowding |
| **4. CSI Dividend Defense** | `M4.24 – M4.31` + `5` Rules | 8 (`8` matrix) + `5` Checklist | Realized `H00922/000922` yield minus `CN10Y/CN30Y` spreads, Dividend turnover share, `20D RV` & `RSI(14)` divergence, `16 Stable vs 16 Cyclical` breadth split, `JM/J/SC` coal & crude guard, 20-pair `HSAHP` premium, dividend calendar seasonality, `250D` Golden Pit drawdown & `60D` bond beta |
| **5. Barbell Scissors & Regime** | `M5.31 – M5.35` | 5 (`4` matrix + `M5.31` hero) | Multi-horizon `20D / 60D / A-Tech 20D` excess scissors, `TMT & Broad-Tech / Dividend` crowding ratio, `IM/IH + 30Y TL` derivatives compass, 5-state objective `MarketRegime` & trigger synthesizer, 1:1 Euler covariance variance share |
| **6. Dynamic Sectors & Watchlist** | `M6.A – M6.B` | 2 Pipelines | Runtime custom thematic basket synthesis (`BasketSynthesizer`) & 3-level stock resonance + `2xATR(14)` risk engine |
