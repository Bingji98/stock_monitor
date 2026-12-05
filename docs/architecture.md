# System Architecture: China A-Share Quantitative Regime & Barbell Rotation Dashboard

## 1. Design Philosophy & Open-Source Inspirations

`stock_monitor` synthesizes four battle-tested open-source quantitative engineering patterns into a lightweight, zero-ops local decision cockpit:

1. **DataProvider & Calendar Decoupling (`Microsoft Qlib`)**: Indicator modules query canonical panels through a unified `DataProvider` interface with explicit `as_of` and UTC session-close alignment, never touching upstream HTTP/AKShare APIs directly.
2. **Pure Vectorized Operator Kernel (`mpquant/MyTT`)**: `src/stock_monitor/operators/` contains stateless, pure `numpy`/`pandas` vectorized math functions (`LLT`, `RSRS`, `RRG`, `Log-TRIN`, `McClellan`, `Amihud ILLIQ`, causal rolling percentiles) with strict `NaN` and zero-denominator guards.
3. **Layered Canonical Panels (`CNEquity`)**: SQLite WAL storage (with pluggable DuckDB analytical store) organizes market history into domain-shaped canonical tables (`equity_bars`, `index_bars`, `futures_bars`, `futures_positions`, `option_metrics`, `macro_series`, `etf_flows`, `market_breadth_daily`, `factor_snapshots`) rather than per-sector tables.
4. **Standardized Factor & Regime Synthesis (`QuantsPlaybook`)**: Every raw metric is converted into a standardized `IndicatorReading` carrying `raw_value`, causal rolling 3-year percentile (`0-100`), Z-score, 5d/20d marginal deltas, polarity-aware `SignalState`, and human-readable Chinese investment guidance.

---

## 2. Layered Dependency Architecture

```mermaid
flowchart TD
    UI["Web Terminal (6 Hero Panels + 39 Orthogonal Matrix Cards) & Click CLI"] --> Engine["Engine Runner (Sync -> Compute -> Snapshot v13)"]
    Engine --> Modules["Decision Modules 1-6 (Broad, SmartMoney, Tech, Dividend, Scissors/Regime, Watchlist)"]
    Engine --> LiqPipe["LiquidityPipeline (All-A, Tech, Pareto Top1/5/10/Bot50 & Cap/Board Tiers 750D Series)"]
    Modules --> Factors["Capability-Driven Pipelines (BasketPipeline, EquityPipeline, Scoring)"]
    LiqPipe --> Ops["Vectorized Operators (Trend, Regression, Breadth, Microstructure, Derivatives, Norm)"]
    Factors --> Ops
    Factors --> Prov["DataProvider + BasketSynthesizer + UTC Calendar Aligner"]
    LiqPipe --> Prov
    Prov --> Store["Canonical Storage (SQLite WAL Store — Live/Demo Physically Isolated)"]
    Ingest["LiveMarketSource Facade (CalendarPolicy + BreadthBackfill + MarginSync + DerivativesSync)"] --> Store
    Ops --> Domain["Domain Schemas, UnitRegistry, ConstituentPanels, PromotedHeroPanels & Contract Validator"]
    Ingest --> Domain
    Prov --> Domain
```

**Strict Boundary & Modularity Invariants**:
1. `modules/`, `factors/`, and `web/` never import ingestion implementation mixins directly; web endpoints read pre-computed snapshots and time-series slices in `< 30ms`.
2. **Contract-Driven Snapshot Validation (`domain/signals.py`)**: `validate_snapshot_contract` dynamically cross-checks `SNAPSHOT_SCHEMA_VERSION`, `turnover_summary.history`, `trigger_summary`, and `100%` of `core_indicator` IDs in `INDICATORS_CATALOG`, auto-invalidating stale SQLite snapshots whenever new indicators are registered.
3. **Sub-800-Line File Discipline**: Every Python, JS, HTML, and CSS source file under `src/` is modularized below 800 lines (`live_source.py` composed of `live_calendar_policy`, `live_breadth_backfill`, `live_margin_sync`, `live_derivatives_sync`; `catalog/` split into `entries_m1..m5_m6`; frontend split into `hero_panel.js`, `chart_engine.js`, and `charts/{turnover,rrg,time_series,sparkline}_chart.js` served via `NoCacheStaticFiles`).

---

## 3. Zero-Code Extensibility Contract (Adding Sectors, ETFs & Individual Stocks)

Adding a new sector (e.g., `SECTOR:ROBOTICS`, `SECTOR:BIOTECH`), a thematic ETF, or an individual stock (`688981.SH`, `300308.SZ`, `600900.SH`) requires **zero Python changes**:

1. **Declarative Catalog + Runtime Overrides (`UniverseStore`)**:
   - Base definitions live in `config/universe.yaml`.
   - Dynamic user additions via CLI (`python -m stock_monitor universe add ...`) or Web UI (`POST /api/v1/universe`) persist to SQLite `universe_overrides` and merge cleanly over base YAML.
2. **Automatic `BasketSynthesizer`**:
   - Custom `sector_basket` entries without a dedicated exchange index automatically synthesize price, turnover, free-float market-cap, and internal `MA20`/`MA60` breadth series from their constituent members (`equal`, `free_float_mv`, or `turnover` weighted).
3. **Capability-Driven Pipelines**:
   - **Any `sector_basket` or `index`** automatically receives: Turnover Crowding % & 3Y Percentile, Internal `MA20`/`MA60` Breadth & Shrinkage Divergence, Relative Strength (`RS` vs Benchmark) & `20d BIAS`, Right-Skewed `RSRS` + `LLT` Trend, `20d Sharpe Momentum`, and **JdK RRG 4-Quadrant Rotation Coordinates** (`Leading`, `Weakening`, `Lagging`, `Improving`).
   - **Any `equity` or `etf` (`barbell_role: watchlist`)** automatically receives a **3-Level Resonance Diagnostic Card**:
     - Level 1: Broad Market Regime Gate (`Module 1 + Module 2` score)
     - Level 2: Parent Sector Crowding & Trend Gate (prevents chasing a leader when its sector hits 95%+ crowding)
     - Level 3: Stock-Specific Alpha & Risk (`RS` vs CSI300 & vs Parent Sector, `RSRS`, `LLT`, `MA20/60/200` alignment, `20d BIAS`, `RSI(14)`, `Amihud ILLIQ`, Turnover Percentile, and `2x ATR(14)` volatility stop reference).
   - Setting `include_in_barbell: false` keeps exploratory sectors and individual stocks cleanly isolated from corrupting the core Tech-vs-Dividend Barbell composite.

---

## 4. Complete 6-Module Quantitative Indicator Matrix (42 Indicator Groups)

| Module | ID | Quantitative Indicator Group | Role |
| :--- | :--- | :--- | :--- |
| **1. Broad Market** | `M1.01` | Rolling Equity Risk Premium (`ERP = 100/PE - CN10Y`) 3Y Percentile & Z-Score | Position Anchor |
| **1. Broad Market** | `M1.02` | A-Share Adjusted `Log-TRIN` & Geometric `TRIN_MA10` (Turnover-based, ex-limit) | Short-Term Contrarian |
| **1. Broad Market** | `M1.03` | Multi-Horizon Breadth Matrix (`MA20`, `MA60`, `MA200` % above MA) | Ice/Overheat & Bull/Bear |
| **1. Broad Market** | `M1.04` | Size-Normalized `McClellan Oscillator` & 5D Slope Divergence Detector | Breadth Momentum |
| **1. Broad Market** | `M1.05` | `60D` & `250D` Net New Highs minus New Lows (`NH-NL %`) | Breakout Thrust |
| **1. Broad Market** | `M1.06` | All-A Free-Float Turnover % & `Amihud ILLIQ` Fragility Spike | Liquidity & Orderbook |
| **1. Broad Market** | `M1.07` | Top 5% Turnover Concentration & Mean Pairwise Stock Correlation | Crowding & Systemic Beta |
| **1. Broad Market** | `M1.08` | Margin Buy % of Total Turnover + Broad ETF Net Flow + Limit-Up/Broken/Premium | Leverage & Speculative Heat |
| **1. Broad Market** | `M1.09` | Huatai Kernel Bull-Bear Ratio (`20D Realized Vol / 20D Mean Turnover`) | Scale-Invariant Friction |
| **1. Broad Market** | `M1.10` | `Zweig Breadth Thrust (ZBT)` 10D EMA & `250D McClellan Summation Index (MSI)` | Regime Ignition Thrust |
| **2. Smart Money** | `M2.09` | CFFEX `IH`/`IF`/`IC`/`IM` Dividend-Adjusted Annualized Basis % | Hedging Discount/Squeeze |
| **2. Smart Money** | `M2.10` | Index Futures Term Structure Slope (`Far Quarter - Front Month`) | Horizon Sentiment |
| **2. Smart Money** | `M2.11` | `OI x Price x Basis` 3D Resonance State Machine | Capitulation vs Squeeze |
| **2. Smart Money** | `M2.12` | CFFEX Top-20 Member `NetShortRatio` Percentile & Speculation (`Vol/OI`) | Institutional Positioning |
| **2. Smart Money** | `M2.13` | `Corr(CSI300, TL 30Y Bond)` Regime Switch & `TL-TS` Yield Curve Slope | Double-Kill Guard & Macro |
| **2. Smart Money** | `M2.14` | `Industrial/Gold Ratio`, `CU/AU`, Commodity `Backwardation %` & `HC/RB` | Real Economy High-Freq |
| **2. Smart Money** | `M2.15` | CSI300/CSI1000 ETF Option `iVIX`, Volume/OI `PCR` & `25D Skew` | Crash Fear vs FOMO |
| **2. Smart Money** | `M2.16` | Offshore `SGX A50`, `HKEX HSTECH` & `USD/CNH` FX Regime | Cross-Session Lead |
| **2. Smart Money** | `M2.17` | China-US 10Y Yield Spread (`CN10Y - Causal US10Y`) & Discount Rate Anchor | Global Liquidity & FX |
| **3. Hard Tech** | `M3.17` | `TMT Total Turnover Share` + Electronics/Comms/Computer/Media Percentiles | Tech Escape/Bottom Gate |
| **3. Hard Tech** | `M3.18` | Sub-Sector (`Semiconductor`, `Computing/Optical`, `AI`) `MA20/60` Breadth & Divergence | Narrow-Leadership Trap |
| **3. Hard Tech** | `M3.19` | Excess Relative Strength (`RS = Tech / CSI300`) & `20D BIAS` | Alpha Confirmation |
| **3. Hard Tech** | `M3.20` | Sign-Safe Right-Skewed `RSRS` Z-Score & `LLT` Low-Lag Trendline Slope | Right-Side Trend |
| **3. Hard Tech** | `M3.21` | JdK `RRG` 4-Quadrant Coordinates & `20D Sharpe Momentum` Ranking | Intra-Tech 3-Pick-1 |
| **3. Hard Tech** | `M3.22` | `STAR50 ETF Option (588000)` `iVIX`, `PCR` & Call Skew | Hard-Tech Option Heat |
| **3. Hard Tech** | `M3.23` | US `SOX` Semiconductor (UTC-causal) + GFEX Silicon (`SI`) Mapping | Global Supply Chain |
| **3. Hard Tech** | `M3.24` | Tech `20D Volume-Price Correlation (VPC)` & Sub-Sector Return Dispersion | Accumulation vs Distribution |
| **4. Dividend** | `M4.24` | CSI Dividend Yield minus `CN10Y` & `CN30Y` Dual Spreads (3Y Percentile) | Strategic Entry/Exit Anchor |
| **4. Dividend** | `M4.25` | Dividend Turnover Share % of All-A & Relative Turnover Ratio | Crowding Exit / Cold Entry |
| **4. Dividend** | `M4.26` | `20D Realized Volatility` Spike Percentile & `RSI(14)` Top-Divergence | Low-Vol Breakdown Exit |
| **4. Dividend** | `M4.27` | Dividend Internal `MA20` Shrinkage & `Stable vs Cyclical` Sub-Bucket Split | Huddling Fragility |
| **4. Dividend** | `M4.28` | `JM/J` Coking Coal & `SC` Crude Futures Trend Guard | Cyclical Value-Trap Filter |
| **4. Dividend** | `M4.29` | Hang Seng `HSAHP` AH-Premium Index & After-Tax Dividend Edge | A-Share vs HK Dividend |
| **4. Dividend** | `M4.30` | Dividend Calendar Seasonality Window + Explicit **5-Rule Entry/Exit Checklist** | Actionable Buy/Sell Gate |
| **4. Dividend** | `M4.31` | `250D Peak Drawdown ("Golden Pit" Dip Gauge)` & `60D Beta to 30Y Bond (TL)` | Pullback Dip-Buy Timing |
| **5. Barbell** | `M5.31` | `Tech - Dividend` `20D` & `60D` Return Scissors Percentile | Style Mean-Reversion |
| **5. Barbell** | `M5.32` | `TMT / Dividend` Turnover Crowding Ratio Balance | Risk-Appetite Pendulum |
| **5. Barbell** | `M5.33` | `IM/IH` Futures Price Ratio + `IH-IM` Basis Spread + `TL` Bond Compass | Derivatives Style Vote |
| **5. Barbell** | `M5.34` | 3D Master Cockpit Scores (`0-100`) & Symmetric Barbell Allocation Engine | Portfolio Guidance |
| **5. Barbell** | `M5.35` | Inverse-Volatility Risk-Parity Split & Active Risk-Budget Contribution % | Volatility Risk Budgeting |
| **6. Extensible** | `M6.35` | Dynamic Custom Sector Pipeline (active-weight renormalized) | Custom Sector Expansion |
| **6. Extensible** | `M6.36` | Individual Stock 3-Level Resonance & Wilder `2xATR` Risk Diagnostic Engine | Watchlist Stock Guidance |
