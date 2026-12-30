# Plan: v17 — Per-Indicator Semantic Signal Labels & Multi-Curve Attribution Fixes

**Complexity**: Medium–Large (49 indicators + multi-curve trace registry + 5 cross-curve attribution fixes + frontend badge wiring)
**Loop**: `ecc:plan` → `ecc:tdd-workflow` → `ecc:code-review` → push `origin/main` → restart `http://127.0.0.1:8050/`

## 1. Requirements Restatement
1. **Eliminate global one-size-fits-all signal labels**: Stop mapping every `warning` (and `bullish_entry` / `neutral_hold` / `bearish_exit`) across all 49 indicators to global `"局部过热或背离预警"` / `"Overheat / Divergence"` / `"积极入场"`. Every indicator — and every multi-curve sub-series whose financial semantics differ from its card's primary series — must carry its own domain-accurate bilingual (`ZH` / `EN`) short badge (`signal_short`) and descriptive label (`signal_text`).
2. **Fix `M4.28` Commodity Trap Guard (`JM / J / SC`) double bug & peer cross-curve blame bugs**:
   - In `M4.28`, each commodity (`JM`, `J`, `SC`) must be colored strictly by its own breakdown/trend state (`< MA20` and `20D < -6%` → `WARNING`, `<= -12%` → `BEARISH_EXIT`; `>= MA20` and `20D >= 0%` → `BULLISH_ENTRY`; else `NEUTRAL_HOLD`), never blaming calm `JM` for `SC`'s `-10.8%` drop and never labeling a crashing `SC` as `BULLISH_ENTRY` merely because its 3Y percentile is `>= 65%`. Fix the missing `len(broken_comms) == 1` interpretation branch in `dividend_defense.py:230-234`.
   - Fix identical primary-inherits-subcurve-trigger bugs audited across the full codebase:
     - `M1.15` (`_monetary_indicators.py`): separate `total_net` (single-day OMO flow) from `roll20_net` (20D cumulative trigger) so `total_net` stops falsely taking blame when `roll20_net <= -2000亿`.
     - `M1.08` (`broad_market.py`): separate `margin_buy` from `broken_rate` (aligned with `broken_limit_warn` config) so `margin_buy` stops falsely taking blame when only `broken_rate` triggers.
     - `M5.33` (`barbell.py`): pass explicit Factor 1 (`im_ih`) and Factor 3 (`tl30`) signals matching the v15 dual-layer compass votes instead of `im_ih` inheriting card `WARNING` or `tl30` falling back to 3Y percentile.
     - `M2.19` (`_learning_indicators.py`): pass explicit `nhci_ret20` signal alongside `cu_au` so both legs reflect their real trend states.
3. **Wire per-indicator semantic badges end-to-end**:
   - Backend: `domain/signal_labels.py` (single source of truth) → `factors/scoring.py` (card & trace defaults) → `i18n.py` (ZH/EN card & trace localization + ZH interpretation hint) → `catalog/__init__.py` (forward `signal_short` / `signal_text` on `live`).
   - Frontend: `main.js` (card header pill uses `r.extra.signal_short` + tooltip `r.extra.signal_text`), `curve_readout.js` (already uses `cs.signal_text`), `guide.js` (uses `lv.signal_short` + tooltip `lv.signal_text`), `web/static/js/i18n.js` (replace generic overheat fallback with neutral `"局部风险或结构预警"` / `"Risk / Structural Warning"`).
   - Bump `SNAPSHOT_SCHEMA_VERSION = 21` in `domain/signals.py` to auto-invalidate v20 cached snapshots.

## 2. Files to Create / Update
| File | Action | Purpose |
|---|---|---|
| `src/stock_monitor/domain/signal_labels.py` | CREATE | Pure-domain registry (`INDICATOR_SIGNAL_LABELS` for all 49 core IDs + `TRACE_SIGNAL_LABELS` for divergent sub-series + `resolve_signal_label()`) |
| `src/stock_monitor/domain/signals.py` | UPDATE | Bump `SNAPSHOT_SCHEMA_VERSION = 21` |
| `src/stock_monitor/domain/trace_spec.py` | UPDATE | Remove contradictory `p >= 65 -> BULLISH_ENTRY` fallback on `M4.28` |
| `src/stock_monitor/factors/scoring.py` | UPDATE | Populate card-level `extra["signal_short"]` / `extra["signal_text"]` and trace-level semantic labels via `resolve_signal_label()` |
| `src/stock_monitor/i18n.py` | UPDATE | Localize card & trace `signal_short`/`signal_text` and ZH interpretation `hint` via `resolve_signal_label()`; neutralize generic `SIGNAL_HINT_ZH["warning"]` |
| `src/stock_monitor/catalog/__init__.py` | UPDATE | Forward `signal_short` / `signal_text` in `_extract_live_map()` |
| `src/stock_monitor/modules/dividend_defense.py` | UPDATE | Per-commodity `JM/J/SC` explicit signals + fix `len(broken_comms) == 1` interpretation copy |
| `src/stock_monitor/modules/_monetary_indicators.py` | UPDATE | Separate `M1.15` `total_net` vs `roll20_net` explicit trace signals |
| `src/stock_monitor/modules/broad_market.py` | UPDATE | Separate `M1.08` `margin_buy` vs `broken_rate` explicit trace signals |
| `src/stock_monitor/modules/barbell.py` | UPDATE | Explicit `M5.33` `im_ih` and `tl30` trace signals matching F1/F3 compass votes |
| `src/stock_monitor/modules/_learning_indicators.py` | UPDATE | Explicit `M2.19` `nhci_ret20` trace signal |
| `src/stock_monitor/web/static/js/main.js` | UPDATE | Render indicator-specific `r.extra.signal_short` on card header pill (with `signal_text` title) |
| `src/stock_monitor/web/static/js/guide.js` | UPDATE | Render indicator-specific `lv.signal_short` on catalog live strip |
| `src/stock_monitor/web/static/js/i18n.js` | UPDATE | Neutralize generic fallback `signalHints.warning` (`局部风险或结构预警` / `Risk / Structural Warning`) |
| `tests/unit/test_v17_semantic_signal_labels_and_attribution.py` | CREATE | Comprehensive RED/GREEN unit & contract tests |

## 3. Risks & Mitigations
- **Line budget (`<= 710L` per file under `src/stock_monitor/`)**: Keep `domain/signal_labels.py` compact (`~400L` via concise tuple/helper builder) and check every edited file stays `<= 710L` (`i18n.py` is currently `673L` — keep additions `<= 15L`).
- **UI pill width**: Keep `short_zh` to 4–6 Chinese characters (`破位警戒`, `持续净回笼`, `方差主导`, `小盘走弱`) so card header pills never wrap or clip.
- **No `innerHTML` / zero regressions**: Use `el()` + `textContent` / `.title` in JS; preserve `SignalState` enum values and CSS `pill-${signal}` color classes unchanged.

## 4. Validation Plan
1. Run RED test suite (`tests/unit/test_v17_semantic_signal_labels_and_attribution.py`) and commit RED checkpoint.
2. Implement all files, verify GREEN across new tests + existing unit/integration suites + full line-budget check (`<= 710L`), write `.claude/tdd/v17-semantic-signal-labels-and-attribution.tdd.md`, commit GREEN.
3. Run independent `code-reviewer` subagent on `aa2cbed..HEAD`, resolve findings, write `.claude/reviews/v17-local-review.md`, commit polish.
4. Push `origin/main`, restart `http://127.0.0.1:8050/`, and verify live `M4.28`, `M1.15`, `M1.13`, `M2.19`, `M5.33`, `M5.35` across `/api/v1/cockpit?lang=zh|en` and `/api/v1/catalog?lang=zh|en`.
