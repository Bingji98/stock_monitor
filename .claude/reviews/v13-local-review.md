# Code Review — v13 (`git diff 05cf651..e857028`)

- **Reviewer**: Independent `code-reviewer` subagent (`15c6b7ef-13c6-432e-b9e3-2c7afb007639`)
- **Initial Verdict**: `REQUEST_CHANGES` (0 CRITICAL, 1 HIGH, 1 MEDIUM, 4 LOW)
- **Final Status**: **ALL 6 FINDINGS RESOLVED & RE-VERIFIED**

## Findings & Resolutions
1. **HIGH — `onHighlight` drew `<polyline>` over `net_bar` traces on hover** (`src/stock_monitor/web/static/js/charts/indicator_chart.js`):
   - Stored `drawAsBar` on each `traceCoords` item and guarded `onHighlight` with `focusTc && focusTc.polyEl && !focusTc.drawAsBar && focusTc.pts.length >= 2`, keeping `activePath.style.display = "none"` when hovering bar traces.
   - Added DOM hover regression assertion in `tests/unit/test_v13_etf_bar_and_zoom.py`.
2. **MEDIUM — Share-only `rel_chg < 0.25` split guard dropped genuine rescue creation surges** (`src/stock_monitor/data/sources/live_etf_backfill.py`):
   - Upgraded split detection to require a compensating inverse raw-price jump (`>= 22%` on day `t` or `t+1`), preserving all 10 genuine institutional creation surges (e.g., `2024-02-05` National Team rescue `+215.6亿` across `510500.SH` + `512100.SH`, `2026-10-15` `+187.9亿`, `2026-11-20` `+216.7亿`) while continuing to block true unit consolidations (`510310.SH` `2024-09-20` `-48.8%` / `+100.9%` next-day close).
   - Added dedicated unit test `test_v13_etf_flow_split_guard_preserves_rescue_surges_and_masks_consolidations` and recomputed `market_breadth_daily.broad_etf_net_flow_yi`.
3. **LOW — Removed `self.__dict__` inspection in `live_macro_sector_sync.py`**:
   - Added `Referer: https://www.sse.com.cn/` for `query.sse.com.cn` inside `LiveMarketSource._get_with_retry` (`live_source.py`) and unconditionally routed SSE backfill through `http_get=lambda u: self._get_with_retry(client, u, retries=1)`.
4. **LOW — Suppressed `zoomBrushHint` subtitle on non-brushable RRG modal** (`chart_modal.js`, `main.js`):
   - Added `supportsBrushZoom = true` option to `openChartModal` and set `supportsBrushZoom: false` on `zoom-rrg-btn`.
5. **LOW — Fixed `zoom_brush.js` `pointerdown` guard ordering**:
   - Checked `ev.clientX === undefined` before reading `getBoundingClientRect()` / computing SVG coordinates.
6. **LOW — Corrected exact metrics in `docs/architecture_guide.html`**:
   - Updated indicator count to `56 (51 core + 5 learning)` and `data/sources/` LOC/wording (`~5,485L`, `6 sync mixins + 5 collaborators/adapters`).
