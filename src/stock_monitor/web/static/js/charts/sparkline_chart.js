/**
 * Modular Chart 3 Facade (`sparkline_chart.js`)
 * Delegates indicator card rendering to the semantic Y-axis & multi-series `indicator_chart.js`.
 */

import { el } from "../dom.js";
import { openIndicatorZoomModal, renderIndicatorStage } from "./indicator_chart.js";

export { openIndicatorZoomModal };

export function renderInteractiveSparkline(reading, values, ctx, seriesDates = []) {
  const wrap = el("div", "sparkline-host");
  renderIndicatorStage(wrap, reading, ctx, {
    expanded: false,
    fallbackValues: values,
    fallbackDates: seriesDates,
  });
  return wrap;
}
