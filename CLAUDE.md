# Stocks_index — China A-Share Quant Regime & Barbell Rotation Dashboard

## Project Overview
Extensible quantitative decision-support dashboard for China A-shares (`大盘总量 + 期货期权聪明钱 + 硬科技进攻[AI/算力/半导体] + 红利低波防守 + 哑铃轮动剪刀差`), with zero-code declarative extensibility for adding custom sectors/ETFs and individual watchlist stocks.

## Strict Architectural & Engineering Rules
1. **Inward Dependency Rule**:
   - `web` / `cli` -> `engine` -> `modules` & `factors` -> `operators` + `data` + `domain`
   - `data/sources/` is strictly isolated behind `IngestionService`; indicator modules and web routes MUST NEVER import upstream scrapers/adapters directly.
2. **Causal Math & Zero Lookahead Bias**:
   - NEVER use full-sample `.rank()`, `.mean()`, `.std()`, or `center=True` in `operators/` or `factors/`. Use strictly causal rolling/expanding windows (`rolling_pct_causal`, `rolling_zscore_causal`).
   - Price-limit flags (`涨跌停`/`一字板`/`炸板`) MUST be evaluated on `raw` unadjusted prices using board-specific rules (`Main ±10%`, `ST ±5%`, `STAR/ChiNext ±20%`, `BSE ±30%`, `IPO <=5d exempt`).
   - Multi-day trend/momentum indicators (`MA`, `LLT`, `RSRS`, `RRG`, `RS`) MUST use `adj_bwd` (backward-adjusted) prices so historical signals are immutable across future dividends.
   - Cross-market series (`US SOX/NDX`, `HKEX HSTECH/HSAHP`, `SGX A50`, `USDCNH`) MUST align via UTC session-close timestamps (`target_close_utc >= source_close_utc`) so A-share Close `T` never sees `US[T]`.
3. **Numerical Safety**:
   - Zero or near-zero denominators (`< 1e-12`) MUST return `np.nan` (never `inf` and never silent `0.0` for undefined ratios).
   - Insufficient history returns `SignalStatus.WARMUP` (`score=None`), never synthetic `50.0`.
4. **Pandas 3.0+ Compatibility**:
   - Environment runs Python 3.12 + Pandas 3.0+.
   - Copy-on-Write is active: NEVER chain-assign (`df["a"][mask] = x`); always use `df.loc[mask, "a"] = x` or functional returns.
   - Use `.ffill()` / `.bfill()` (never `.fillna(method=...)`).
   - Use `"ME"`, `"QE"`, `"YE"`, `"h"` frequency aliases.
5. **Code Quality**:
   - Keep functions focused (< 50 lines where practical), files < 800 lines, explicit type hints everywhere, immutable dataclasses for domain DTOs, zero hardcoded secrets, zero emojis in source code comments.

## Commands
- Run tests: `.venv/bin/pytest`
- Run tests with 80%+ coverage gate: `.venv/bin/python scripts/check_coverage.py`
- Initialize / seed demo data & compute snapshot: `.venv/bin/python -m stocks_index demo-init`
- Sync live AKShare data (when `akshare` installed): `.venv/bin/python -m stocks_index sync`
- Launch Web Dashboard: `.venv/bin/python -m stocks_index serve --port 8050`
