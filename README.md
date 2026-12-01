# A-Share Quant Regime & Barbell Rotation Cockpit (`stock-monitor`)

An extensible, local-first quantitative decision-support system for China A-shares built around an institutional **Barbell Allocation Strategy** (**42 quantitative indicator groups** across 6 modules):
- **Broad Market & Macro Anchor** (`Module 1`: `ERP`, A-share turnover-based `Log-TRIN` & geometric `TRIN_MA10` excluding limit-locked stocks, `MA20/60/200` breadth, normalized `McClellan`, `NH-NL%`, `Amihud ILLIQ`, Top 5% turnover concentration, pairwise correlation, margin buy ratio, broad ETF flows, limit-up/broken-board heat, **Huatai Vol/Turnover Bull-Bear Ratio**, and **Zweig Breadth Thrust (`ZBT`) & McClellan Summation Index (`MSI`)**).
- **Futures & Options Smart Money Radar** (`Module 2`: CFFEX `IH`/`IF`/`IC`/`IM` dividend-adjusted annualized basis, term-structure slope, `OI x Price x Basis` 3D resonance, Top-20 member net short ratio & `Vol/OI` speculation, `CSI300 vs 30Y Treasury (TL)` double-kill correlation guard & yield curve slope, SHFE/Nanhua industrial/gold ratio + commodity `Backwardation %` + `HC/RB`, ETF option `iVIX`/`PCR`/`25D Skew`, offshore `SGX A50` / `HKEX HSTECH` / `USD/CNH`, and **China-US 10Y Yield Spread (`CN10Y - Causal US10Y`)**).
- **Hard Tech Offense Radar** (`Module 3`: **AI, Computing Power/Optical & Semiconductors** — `TMT` & sub-sector turnover crowding, internal breadth & narrow-leadership divergence, excess `RS` vs CSI 300 & `20D BIAS`, sign-safe right-skewed `RSRS` + `LLT` low-lag trendline, JdK `RRG` 4-quadrant rotation coordinates & `20D Sharpe Momentum`, `STAR 50 Option (588000)` call skew, UTC-causal `US SOX` + GFEX Silicon mapping, and **20D Volume-Price Correlation (`VPC`) & Sub-Sector Dispersion**).
- **Dividend Low-Vol Defense & Entry/Exit Checklist** (`Module 4`: `CSI Dividend Yield - CN10Y/CN30Y` dual spreads, dividend turnover huddling share, `20D` realized vol spike & `RSI(14)` top-divergence, internal `MA20` shrinkage & `Stable vs Cyclical` sub-bucket split, `JM/J/SC` coal & crude futures value-trap guard, `HSAHP` AH-premium index, seasonal dividend calendar, **250D Peak Drawdown ("Golden Pit" Dip Gauge) & 60D Bond Beta**, and an explicit **5-Rule Entry/Exit Checklist Engine**).
- **Barbell Master Cockpit & Zero-Code Extensibility** (`Modules 5 & 6`: `Tech - Dividend` 20D/60D return scissors, crowding ratio, `IM/IH + 30Y TL` style compass, `0-100` 3D Master Cockpit scores, **Inverse-Volatility Risk-Parity Benchmark & Active Risk-Contribution Share %**, and zero-code runtime expansion for custom sectors/ETFs and individual watchlist stocks with 3-level resonance & Wilder `2xATR` risk stops).

---

## Quick Start

### 1. Seed Demo Market History & Inspect Cockpit in CLI
```bash
.venv/bin/python -m stock_monitor demo-init --scenario balanced
.venv/bin/python -m stock_monitor status
```

Switch across 5 built-in stress-test market regimes (`balanced`, `tech_boom_crowded`, `tech_ice_bottom`, `dividend_crowded_trap`, `double_kill_crisis`):
```bash
.venv/bin/python -m stock_monitor demo-init --scenario tech_boom_crowded
.venv/bin/python -m stock_monitor status --scenario tech_boom_crowded
```

### 2. Launch the Interactive Web Cockpit
```bash
.venv/bin/python -m stock_monitor serve --host 127.0.0.1 --port 8050
```
Open `http://127.0.0.1:8050` in your browser to inspect all 36 indicator groups, interactive JdK RRG 4-quadrant trails, Barbell Return Scissors, Dividend Entry/Exit checklists, and dynamic sector/stock forms.

### 3. Add New Sectors or Individual Stocks (Zero Code Changes)
Via CLI:
```bash
# Add a custom thematic sector basket
.venv/bin/python -m stock_monitor universe add-sector \
  --symbol SECTOR:ROBOTICS \
  --name "Humanoid Robotics" \
  --members "002050.SZ,603728.SH"

# Add an individual watchlist stock (isolated from polluting core Barbell weights)
.venv/bin/python -m stock_monitor universe add-stock \
  --symbol 603019.SH \
  --name "Sugon Information Industry" \
  --parent-sector SECTOR:COMPUTING

.venv/bin/python -m stock_monitor universe list
```
Or add/remove sectors and stocks directly from the Web UI forms or `config/universe.yaml`.

### 4. Live Market Sync (Optional AKShare Adapter)
```bash
uv pip install --python .venv/bin/python akshare
.venv/bin/python -m stock_monitor sync --start-date 20230101
```

### 5. Run Tests & Coverage Gate
```bash
.venv/bin/pytest -v
.venv/bin/python scripts/check_coverage.py
```

See [docs/architecture.md](docs/architecture.md) for full architectural details and causal alignment invariants.
