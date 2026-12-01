# Plan: China A-Share Quantitative Regime & Barbell Rotation Dashboard

**Selected Milestone**: Full v1.0 Architecture, 36-Group Indicator Engine, Extensible Sector/Stock Watchlist, CLI & Web Cockpit
**Complexity**: Large

## Summary
Build a modular, local-first quantitative decision-support system for China A-shares (`Broad Market Internals + Futures/Options Smart Money + Hard Tech Offense [AI/Computing/Semiconductors] + Dividend Low-Vol Defense + Barbell Rotation Scissors`), backed by SQLite WAL canonical panels, pure vectorized operators, causal rolling normalization, and zero-code declarative extensibility for adding custom sectors/ETFs and individual watchlist stocks.

## Patterns & Invariants to Enforce
| Category | Source | Pattern |
|---|---|---|
| Dependency Flow | `docs/architecture.md` | `web/cli -> engine -> modules/factors -> operators/data/domain`; `data/sources/` isolated |
| Causal Math | `CLAUDE.md` | Only `rolling_*_causal` / `expanding_*_causal`; Truncated-Future Invariance verified |
| Price Adjustment | `CLAUDE.md` | `raw` prices for board-aware limit-up/down flags; `adj_bwd` (`hfq`) for multi-day trends |
| Cross-Market Time | `CLAUDE.md` | UTC close timestamps (`target_close_utc >= source_close_utc`) prevent `US[T]` -> `CN[T]` leak |
| Pandas 3.0+ | `CLAUDE.md` | Functional or `.loc` assignment only; `.ffill()`/`.bfill()`; `"ME"`/`"YE"` aliases |
| Tests | `tests/` | Strict TDD (`RED -> GREEN -> REFACTOR`) with Git checkpoints and >= 85% coverage |

## User Journeys
1. **Journey 1 (Macro & Broad Market Timing)**: As an A-share investor, I want to inspect Broad Market Internals (`ERP`, A-share adjusted `Log-TRIN`, `MA20/60/200` breadth, normalized `McClellan`, `NH-NL%`, `Amihud ILLIQ`, Top 5% concentration, pairwise correlation, margin buy ratio, ETF flows, and limit-up/broken stats) alongside CFFEX/SHFE/Option smart-money signals so I know my overall equity exposure cap and avoid systemic double-kill crashes.
2. **Journey 2 (Hard Tech Offense Rotation)**: As a tech-focused investor, I want to monitor `TMT` & sub-sector (`Semiconductor`, `Computing/Optical`, `AI`) turnover crowding, internal breadth divergence, `RS` vs CSI300, right-skewed `RSRS`, `LLT`, `RRG` 4-quadrant coordinates, `STAR50 Option` sentiment, and `SOX` mapping so I ride tech uptrends and exit before crowding collapses.
3. **Journey 3 (Dividend Defense Entry & Exit)**: As a barbell investor, I want explicit Dividend entry/exit signals driven by `Dividend Yield - CN10Y/CN30Y` spreads, dividend turnover crowding, `20D` realized vol spikes, `RSI` divergence, internal breadth shrinkage, stable-vs-cyclical split, `JM/J/SC` coal/oil futures value-trap guards, `HSAHP` AH-premium, and seasonal dividend calendar windows.
4. **Journey 4 (Barbell Master Cockpit)**: As a portfolio decision-maker, I want a unified 3D Master Cockpit (`0-100` scores for Broad Market, Tech Offense, and Dividend Defense) plus Tech-vs-Dividend return scissors, crowding ratio, and `IM/IH + TL` style compass producing clear regime allocation guidance.
5. **Journey 5 (Zero-Code Sector & Individual Stock Expansion)**: As an evolving investor, I want to add a new sector basket/ETF (e.g., Robotics or Biotech) or an occasional individual stock (e.g., SMIC `688981.SH` or InnoLight `300308.SZ`) via `config/universe.yaml`, CLI, or Web UI without modifying any Python code, automatically getting full sector analytics or 3-level stock resonance diagnostics (`Broad x Sector x Stock` + `ATR` stop).

## Files to Create
| File | Action | Why |
|---|---|---|
| `pyproject.toml` | CREATE | Package metadata, CLI entry point, pytest config, optional `akshare`/`duckdb` extras |
| `config/universe.yaml` | CREATE | Declarative benchmarks, tech sectors (`AI`/`Computing`/`Semi`), `Dividend`, futures, options, sample stocks |
| `config/indicators.yaml` | CREATE | Indicator windows, crowding/spread thresholds, RSRS/LLT/RRG parameters, checklist weights |
| `config/settings.yaml` | CREATE | SQLite DB path, web server host/port, sync & staleness config |
| `src/stock_monitor/domain/*.py` | CREATE | Typed immutable enums, universe specs, canonical bar schemas, signal/cockpit DTOs |
| `src/stock_monitor/config.py` | CREATE | YAML loader and schema validation |
| `src/stock_monitor/operators/*.py` | CREATE | Vectorized math: trend (`MA/EMA/LLT/RS/RRG/Sharpe`), `RSRS`, breadth (`Log-TRIN/McClellan/NH-NL`), microstructure (`ILLIQ/Concentration/Corr`), derivatives (`Basis/OI/Skew`), causal normalization |
| `src/stock_monitor/data/*.py` | CREATE | UTC calendar aligner, SQLite WAL canonical store, `UniverseStore`, `BasketSynthesizer`, `DataProvider`, `DemoScenarioSource` & `AKShareSource` |
| `src/stock_monitor/factors/*.py` | CREATE | Capability-driven `BasketPipeline`, `EquityPipeline` (3-level stock resonance + ATR), polarity-aware scoring |
| `src/stock_monitor/modules/*.py` | CREATE | Modules 1–5 (`broad_market`, `smart_money`, `tech_offense`, `dividend_defense`, `barbell`) |
| `src/stock_monitor/engine/runner.py` | CREATE | End-to-end orchestrator (`ingest -> compute -> snapshot -> query`) |
| `src/stock_monitor/web/*.py` | CREATE | Starlette REST API + Plotly figure builders + responsive Institutional Quant Terminal SPA |
| `src/stock_monitor/cli.py` | CREATE | Click CLI (`demo-init`, `sync`, `compute`, `status`, `universe`, `serve`) |
| `tests/unit/*.py` & `tests/integration/*.py` | CREATE | Comprehensive unit, edge-case, causal invariance, extensibility, API & CLI tests |

## Phased Tasks (Strict TDD Execution)

### Task 1: Domain Models, Config & Vectorized Operators (Slice 1)
- **Action**: Write failing unit tests for domain board limit rules, `LLT`, `RSRS`, `RRG`, `Log-TRIN` ex-limit, `McClellan`, `Amihud ILLIQ`, `Top 5%` concentration, derivatives basis/OI states, and causal rolling percentiles (including `NaN` warmups, zero-denominator guards, and truncated-future invariance). Confirm RED, commit, implement `domain/`, `config.py`, and `operators/`, confirm GREEN, commit.
- **Validate**: `.venv/bin/pytest tests/unit/test_domain_and_config.py tests/unit/test_operators.py`

### Task 2: Storage, UTC Calendar Alignment, Universe & Data Providers (Slice 2)
- **Action**: Write failing unit & integration tests for UTC cross-market calendar alignment (`US[T]` never leaks to `CN[T]`, holiday return handling), SQLite WAL idempotent upserts, runtime `UniverseStore` sector/stock overrides, `BasketSynthesizer`, deterministic multi-regime `DemoScenarioSource`, and `AKShareSource` adapter mapping. Confirm RED, commit, implement `data/`, confirm GREEN, commit.
- **Validate**: `.venv/bin/pytest tests/unit/test_calendar.py tests/integration/test_storage_and_provider.py`

### Task 3: Capability Pipelines & Modules 1–2 (Broad Market & Smart Money) (Slice 3)
- **Action**: Write failing tests for generic `BasketPipeline` & `EquityPipeline` plus Module 1 (`M1.01–M1.08` Broad Market) and Module 2 (`M2.09–M2.16` Futures & Options Smart Money, including double-kill guard and OI-price-basis resonance). Confirm RED, commit, implement `factors/` + `modules/broad_market.py` + `modules/smart_money.py`, confirm GREEN, commit.
- **Validate**: `.venv/bin/pytest tests/unit/test_pipelines.py tests/unit/test_broad_and_smart_money.py`

### Task 4: Modules 3–6 (Hard Tech, Dividend Entry/Exit, Barbell Cockpit & Watchlist Extensibility) (Slice 4)
- **Action**: Write failing tests for Module 3 (`M3.17–M3.23` Tech Offense), Module 4 (`M4.24–M4.30` Dividend Defense + Entry/Exit Checklist Engine + coal/oil futures trap guard), Module 5 (`M5.31–M5.34` Barbell Scissors & 3D Cockpit), and Module 6 (`M6.35–M6.36` zero-code custom sector & individual stock 3-level resonance diagnostics). Confirm RED, commit, implement modules + `engine/runner.py`, confirm GREEN, commit.
- **Validate**: `.venv/bin/pytest tests/unit/test_tech_dividend_barbell.py tests/integration/test_extensibility.py`

### Task 5: CLI, Plotly Chart Builders & Starlette Web Dashboard (Slice 5)
- **Action**: Write failing integration tests for Click CLI commands (`demo-init`, `status`, `universe add-sector`, `universe add-stock`) and Starlette REST endpoints (`/`, `/api/v1/cockpit`, `/api/v1/modules/{id}`, `/api/v1/assets`, `/api/v1/assets/{symbol}`, `POST/DELETE /api/v1/universe`, `/api/v1/scenarios/{name}`). Confirm RED, commit, implement `cli.py` and `web/` (including interactive dark-mode Quant Terminal SPA with Plotly charts), confirm GREEN, commit.
- **Validate**: `.venv/bin/pytest && .venv/bin/python scripts/check_coverage.py`

### Task 6: Code Review (`ecc:code-review`), Remediation & Final Verification
- **Action**: Run independent `code-reviewer` and `silent-failure-hunter` subagents across the full codebase, fix any CRITICAL/HIGH/MEDIUM issues, re-run full test suite + coverage gate + live HTTP smoke test, and publish `.claude/tdd/` and `.claude/reviews/` evidence reports.
- **Validate**: `.venv/bin/pytest && .venv/bin/python scripts/check_coverage.py`

## Validation
```bash
.venv/bin/pytest -v
.venv/bin/python scripts/check_coverage.py
```

## Risks
| Risk | Likelihood | Mitigation |
|---|---|---|
| Lookahead bias in rolling percentiles or US/CN alignment | Medium | Enforce causal rolling helpers + UTC session close timestamps + Truncated-Future Invariance test |
| Division by zero on flat/halted/0-attempt market days | Medium | Guard denominators `< 1e-12` to return `np.nan`; test flat & limit-locked edge fixtures |
| Pandas 3.0 Copy-on-Write or removed API errors | High | Enforce `.loc` / functional style and `.ffill()`/`.bfill()` across all modules |
| Offline execution when AKShare or network unavailable | High | Ship rich multi-regime `DemoScenarioSource` + lazy-imported `AKShareSource` with full mock coverage |

## Acceptance
- [ ] All 36 indicator groups across Modules 1–6 implemented and verified
- [ ] Zero-code custom sector and individual stock watchlist extensibility proven via integration tests
- [ ] Strict TDD RED/GREEN Git checkpoint trail preserved
- [ ] >= 85% statement coverage across `src/stock_monitor`
- [ ] Code review completed with zero CRITICAL or HIGH findings remaining
