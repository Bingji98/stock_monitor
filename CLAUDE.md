# stock_monitor — China A-Share Quant Regime & Barbell Rotation Cockpit (V2)

## Project Overview
Local-first quantitative decision-support cockpit for China A-shares (`Broad Market Internals + Options/Futures Smart Money + Dual-Layer Broad Tech Offense [Official Broad Indices x 7 Zero-Overlap Tracks] + CSI Dividend Defense + Barbell Rotation Scissors & Liquidity Concentration Observatory`), featuring bilingual (`ZH | EN`) UI & formula encyclopedia (`/guide`), 6 interactive SVG hero charts + 39 orthogonal multi-series matrix cards, and zero-code runtime extensibility for custom sector baskets and watchlist stocks.

## Strict Architectural & Engineering Rules
1. **Inward Dependency & Zero-Legacy Rule**:
   - `web` / `cli` -> `engine/service.py` (`CockpitService`) -> `engine/runner.py` (`DashboardEngine`) -> `modules` & `factors` -> `operators` + `data` + `domain`
   - `data/sources/` (`live_source.py` + `live_calendar_policy.py` + `live_breadth_backfill.py` + `live_margin_sync.py` + `live_macro_sector_sync.py` + `live_monetary_sync.py` + `live_derivatives_sync.py` + `live_options_backfill.py` + `demo_source.py`) is strictly isolated behind `DashboardEngine` / `CockpitService`; indicator modules, `factors/`, and web routes MUST NEVER import upstream HTTP adapters or `catalog/` upward.
   - Canonical per-indicator metadata (`polarity`, `unit`, `default_weight`, `score_mode`, `promoted_to_panel`) lives in `domain/indicator_meta.py`; chart reference lines dynamically reflect `config/indicators.yaml`.
   - Zero backward-compatibility shims, dead dependencies, or legacy schema-rebuild branches are permitted; bump `SNAPSHOT_SCHEMA_VERSION` in `domain/signals.py` on contract changes.
2. **Causal Math & Zero Lookahead Bias**:
   - NEVER use full-sample `.rank()`, `.mean()`, `.std()`, `.bfill()`, or `center=True` in `data/`, `operators/`, or `factors/`. Use strictly causal rolling/expanding windows (`rolling_percentile_causal`, `rolling_zscore_causal`).
   - Price-limit flags (`limit-up/down`, `one-word locked`, `broken limit-up`) MUST be evaluated on `raw` unadjusted prices using board-specific rules (`Main ±10%`, `ST ±5%`, `STAR/ChiNext ±20%`, `BSE ±30%`, `IPO <=5d exempt`).
   - Multi-day trend/momentum indicators (`MA`, `LLT`, `RSRS`, `RRG`, `RS`) MUST use `adj_bwd` (backward-adjusted) prices so historical signals remain immutable across future dividends.
   - Cross-market series (`US SOXX/QQQ`, `HKEX HSTECH/HSAHP`, `SGX A50`, `USDCNH`) MUST align via UTC session-close timestamps (`target_close_utc >= source_close_utc`) so A-share Close `T` never sees `US[T]`.
3. **Numerical Safety & Canonical Units**:
   - Zero or near-zero denominators (`< 1e-12`) MUST return `np.nan` (never `inf` and never silent `0.0` for undefined ratios).
   - Insufficient history returns `SignalState.WARMUP` (`score=None`), never synthetic `50.0`.
   - Every indicator and sub-curve unit MUST be registered in `domain/unit_registry.py`; constituent sampling panels live in `domain/constituent_panels.py`.
4. **Pandas 3.0+ Compatibility**:
   - Environment runs Python 3.12 + Pandas 3.0+.
   - Copy-on-Write is active: NEVER chain-assign (`df["a"][mask] = x`); always use `df.loc[mask, "a"] = x` or functional returns.
   - Use `.ffill()` / `.bfill()` (never `.fillna(method=...)`) and `"ME"`, `"QE"`, `"YE"`, `"h"` frequency aliases.
5. **Code Quality & Security**:
   - Keep functions focused, every source file under `src/stock_monitor/` <= 710 lines (`< 800` hard cap), explicit type hints everywhere, immutable dataclasses for domain DTOs, zero hardcoded secrets, zero emojis in Python comments, and zero `innerHTML` in frontend JS (use `dom.js` `el()` / `svgEl()`).

## Commands
- Run tests: `.venv/bin/pytest`
- Run tests with 85%+ coverage gate: `.venv/bin/python scripts/check_coverage.py`
- Seed offline stress-test demo data: `.venv/bin/stock_monitor demo-init`
- Sync live multi-source market data & compute snapshot: `.venv/bin/stock_monitor sync`
- Backfill full ~5,200 A-share historical breadth & Pareto tiers: `.venv/bin/stock_monitor backfill-breadth`
- Launch Web Dashboard (auto-reload): `.venv/bin/stock_monitor serve --port 8050`
