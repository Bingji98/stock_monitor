"""Regression tests for curve-specific hover tooltips on multi-curve, solo-selected, and single-curve charts."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_indicator_hover_tooltip_shows_curve_name_and_snaps_to_hovered_curve() -> None:
    """Hovering solo-selected or multi-curve charts must show the curve's own name & color, not the parent indicator header."""
    node_script = r"""
import { renderIndicatorStage } from "./src/stock_monitor/web/static/js/charts/indicator_chart.js";
import { renderScissorsChart } from "./src/stock_monitor/web/static/js/charts/scissors_chart.js";
import { I18N } from "./src/stock_monitor/web/static/js/i18n.js";

class FakeClassList {
  constructor(el) { this.el = el; this.set = new Set(); }
  _sync() { this.el._className = Array.from(this.set).join(" "); }
  add(...names) { names.forEach((n) => n && this.set.add(n)); this._sync(); }
  remove(...names) { names.forEach((n) => this.set.delete(n)); this._sync(); }
  toggle(n, force) {
    const on = force !== undefined ? !!force : !this.set.has(n);
    if (on) this.set.add(n); else this.set.delete(n);
    this._sync();
    return on;
  }
  contains(n) { return this.set.has(n); }
}

class FakeNode {
  constructor(tag) {
    this.tagName = String(tag).toLowerCase();
    this.children = [];
    this.attrs = {};
    this.style = {};
    this.listeners = {};
    this._className = "";
    this.classList = new FakeClassList(this);
    this._textContent = "";
    this.offsetWidth = 260;
    this.offsetHeight = 148;
  }
  get className() { return this._className; }
  set className(v) {
    this._className = String(v || "");
    this.classList.set = new Set(this._className.split(/\s+/).filter(Boolean));
  }
  get textContent() {
    if (this.children.length === 0) return this._textContent;
    return this._textContent + this.children.map((c) => c.textContent).join("");
  }
  set textContent(v) {
    this.children = [];
    this._textContent = String(v ?? "");
  }
  appendChild(c) { this.children.push(c); return c; }
  replaceChildren(...nodes) { this.children = [...nodes]; }
  setAttribute(k, v) {
    this.attrs[k] = String(v);
    if (k === "class") this.className = String(v);
  }
  getAttribute(k) { return this.attrs[k] ?? null; }
  addEventListener(ev, fn) {
    if (!this.listeners[ev]) this.listeners[ev] = [];
    this.listeners[ev].push(fn);
  }
  dispatch(ev, payload = {}) {
    (this.listeners[ev] || []).forEach((fn) => fn({
      stopPropagation() {},
      preventDefault() {},
      ...payload,
    }));
  }
  getBoundingClientRect() {
    const w = Number(this.attrs.width) || 380;
    const h = Number(this.attrs.height) || 96;
    return { left: 0, top: 0, width: w, height: h, right: w, bottom: h };
  }
  queryAll(pred, out = []) {
    if (pred(this)) out.push(this);
    this.children.forEach((c) => c.queryAll(pred, out));
    return out;
  }
}

let rafQueue = [];
globalThis.window = { innerWidth: 1440, innerHeight: 900 };
globalThis.requestAnimationFrame = (cb) => {
  rafQueue.push(cb);
  return rafQueue.length;
};
globalThis.cancelAnimationFrame = () => { rafQueue = []; };
function flushRaf() {
  while (rafQueue.length) {
    const fn = rafQueue.shift();
    fn();
  }
}
globalThis.document = {
  body: new FakeNode("body"),
  createElement: (t) => new FakeNode(t),
  createElementNS: (_ns, t) => new FakeNode(t),
  addEventListener: () => {},
};

const dates = ["2026-12-01", "2026-12-02", "2026-12-03"];
const ctx = {
  L: I18N.zh,
  lang: "zh",
  lookbackWin: 30,
  availableDates: dates,
  selectedAsOf: "2026-12-03",
};

const m209 = {
  indicator_id: "M2.09",
  name: "中金所 IH/IF/IC/IM 分红修正年化基差率",
  raw_value: -7.74,
  unit: "%",
  signal: "neutral_hold",
  extra: {
    history_dates: dates,
    history_values: [-12.0, -17.77, -7.74],
    axis_spec: { mode: "zero_centered", unit: "%", min_span: 6.0, pivot: 0.0 },
    series_list: [
      { key: "im", label: "IM基差", unit: "%", color: "#38bdf8", values: [-12.0, -17.77, -7.74] },
      { key: "ic", label: "IC基差", unit: "%", color: "#34d399", values: [-8.2, -10.50, -5.80] },
      { key: "if", label: "IF基差", unit: "%", color: "#f59e0b", values: [-2.1, -3.20, -1.40] },
      { key: "ih", label: "IH基差", unit: "%", color: "#a78bfa", values: [1.2, 0.85, 2.40] },
    ],
    curve_summaries: [
      { key: "im", label: "IM基差", unit: "%", raw_value: -7.74, percentile_3y: 35, signal: "neutral_hold" },
      { key: "ic", label: "IC基差", unit: "%", raw_value: -5.80, percentile_3y: 42, signal: "neutral_hold" },
      { key: "if", label: "IF基差", unit: "%", raw_value: -1.40, percentile_3y: 55, signal: "neutral_hold" },
      { key: "ih", label: "IH基差", unit: "%", raw_value: 2.40, percentile_3y: 78, signal: "bullish_entry" },
    ],
  },
};

const m109 = {
  indicator_id: "M1.09",
  name: "华泰牛熊指标（20日波动率 / 20日换手率比值）",
  raw_value: 8.42,
  unit: "ratio",
  signal: "bullish_entry",
  percentile_3y: 18,
  extra: {
    history_dates: dates,
    history_values: [9.10, 8.75, 8.42],
    axis_spec: { mode: "level_band", unit: "ratio", min_span: 1.0 },
    curve_summaries: [
      { key: "primary", label: "波动/换手比值", unit: "ratio", raw_value: 8.42, percentile_3y: 18, signal: "bullish_entry" },
    ],
  },
};

function getTooltipState(host) {
  const tip = host.queryAll((n) => n.classList.contains("chart-tooltip"))[0];
  if (!tip) return null;
  const titleEl = tip.queryAll((n) => n.classList.contains("chart-tooltip-title"))[0];
  const dotEl = titleEl.children[0];
  const titleTxt = titleEl.children[1].textContent;
  const rows = tip
    .queryAll((n) => n.classList.contains("chart-tooltip-row") && n.style.display !== "none")
    .map((r) => [r.children[0].textContent, r.children[1].textContent]);
  return {
    display: tip.style.display,
    borderColor: tip.style.borderColor,
    dotBg: dotEl.style.background,
    title: titleTxt,
    rows,
  };
}

// 1. Multi-curve M2.09: click "IC基差" pill -> solo-selected curve -> hover must show "IC基差", NOT "[M2.09] ..."
const host209 = new FakeNode("div");
renderIndicatorStage(host209, m209, ctx);
const pills209 = host209.queryAll((n) => n.tagName === "button" && n.classList.contains("series-pill"));
const icBtn = pills209.find((b) => b.textContent.includes("IC基差"));
icBtn.dispatch("click");

const svgSolo = host209.queryAll((n) => n.tagName === "svg")[0];
svgSolo.dispatch("mousemove", { clientX: 210, clientY: 48 });
flushRaf();
const soloTip = getTooltipState(host209);

// 2. Additive 2-curve selection ("IC基差" + "IH基差"): vertical mouse movement snaps between the two curves!
const pillsAfterSolo = host209.queryAll((n) => n.tagName === "button" && n.classList.contains("series-pill"));
const ihBtn = pillsAfterSolo.find((b) => b.textContent.includes("IH基差"));
ihBtn.dispatch("click");

const svgDual = host209.queryAll((n) => n.tagName === "svg")[0];
const dualPolys = svgDual.queryAll((n) => n.tagName === "polyline" && n.classList.contains("series-curve"));
const lastPtY = dualPolys.map((p) => {
  const pairs = p.getAttribute("points").trim().split(/\s+/);
  const [xStr, yStr] = pairs[pairs.length - 1].split(",");
  return { x: Number(xStr), y: Number(yStr), stroke: p.getAttribute("stroke") };
});

svgDual.dispatch("mousemove", { clientX: lastPtY[0].x, clientY: lastPtY[0].y });
flushRaf();
const tipNearFirst = getTooltipState(host209);

svgDual.dispatch("mousemove", { clientX: lastPtY[1].x, clientY: lastPtY[1].y });
flushRaf();
const tipNearSecond = getTooltipState(host209);

svgDual.dispatch("mouseleave", {});
const opacitiesAfterLeave = dualPolys.map((p) => p.getAttribute("opacity") || "1");

// 3. Single-curve M1.09: hover shows concise curve label ("波动/换手比值"), not redundant "[M1.09] ..."
const host109 = new FakeNode("div");
renderIndicatorStage(host109, m109, ctx);
const svg109 = host109.queryAll((n) => n.tagName === "svg")[0];
svg109.dispatch("mousemove", { clientX: 210, clientY: 45 });
flushRaf();
const tip109 = getTooltipState(host109);

// 4. Scissors hero chart (#scissors-chart): shows exact plotted 20D spread curve label, not "[M5.31] ... 20日 / 60日 ..."
const hostSc = new FakeNode("div");
renderScissorsChart(hostSc, {
  readings: [{
    indicator_id: "M5.31",
    name: "科技减红利 20日 / 60日 收益率剪刀差",
    percentile_3y: 64,
    extra: {
      history_dates: dates,
      history_values: [2.1, 3.8, 4.5],
      series_list: [
        { key: "sp20", label: "泛科技20D剪刀差", color: "#f59e0b", values: [2.1, 3.8, 4.5], percentile_3y: 64 },
        { key: "sp60", label: "泛科技60D剪刀差", color: "#38bdf8", values: [-2.0, -1.2, -0.6], percentile_3y: 42 },
      ],
    },
  }],
}, ctx);
const svgSc = hostSc.queryAll((n) => n.tagName === "svg")[0];
svgSc.dispatch("mousemove", { clientX: 240, clientY: 80 });
flushRaf();
const tipSc = getTooltipState(hostSc);

// 5. Leading warmup-null gap on companion curve (M5.31 at idx=0 where 60D is null): must snap to plotted 20D curve
const hostWarm = new FakeNode("div");
renderIndicatorStage(hostWarm, {
  indicator_id: "M5.31",
  name: "科技减红利 20日 / 60日 收益率剪刀差",
  raw_value: 4.5,
  unit: "%",
  signal: "neutral_hold",
  extra: {
    history_dates: dates,
    history_values: [-0.4, 3.8, 4.5],
    axis_spec: { mode: "zero_centered", unit: "%", min_span: 5.0, pivot: 0.0 },
    series_list: [
      { key: "sp20", label: "20日剪刀差", unit: "%", color: "#f59e0b", values: [-0.4, 3.8, 4.5] },
      { key: "sp60", label: "60日剪刀差", unit: "%", color: "#38bdf8", values: [null, 1.2, 1.9] },
    ],
    curve_summaries: [
      { key: "sp20", label: "20日剪刀差", unit: "%", raw_value: 4.5, signal: "neutral_hold" },
      { key: "sp60", label: "60日剪刀差", unit: "%", raw_value: 1.9, signal: "neutral_hold" },
    ],
  },
}, ctx);
const svgWarm = hostWarm.queryAll((n) => n.tagName === "svg")[0];
svgWarm.dispatch("mousemove", { clientX: 42, clientY: 10 });
flushRaf();
const tipWarm = getTooltipState(hostWarm);

console.log(JSON.stringify({
  soloTip,
  lastPtY,
  tipNearFirst,
  tipNearSecond,
  opacitiesAfterLeave,
  tip109,
  tipSc,
  tipWarm,
}));
"""
    res = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    out = json.loads(res.stdout.strip())

    # 1. Solo-selected curve ("IC基差") must show curve name & curve color, NOT "[M2.09] ..."
    assert out["soloTip"]["title"] == "IC基差"
    assert "[M2.09]" not in out["soloTip"]["title"]
    assert out["soloTip"]["borderColor"] == "#34d399"

    # 2. Dual-selected curves ("IC基差" + "IH基差"): hovering near curve 0 vs curve 1 shows that exact curve's name & color
    assert abs(out["lastPtY"][0]["y"] - out["lastPtY"][1]["y"]) > 5.0
    assert out["tipNearFirst"]["title"] == "IC基差"
    assert out["tipNearFirst"]["borderColor"] == "#34d399"
    assert out["tipNearSecond"]["title"] == "IH基差"
    assert out["tipNearSecond"]["borderColor"] == "#a78bfa"

    # 3. Mouseleave restores full opacity on all curves
    assert all(op == "1" for op in out["opacitiesAfterLeave"])

    # 4. Single-curve M1.09 shows its curve summary label ("波动/换手比值") without repeating card header "[M1.09] ..."
    assert out["tip109"]["title"] == "波动/换手比值"
    assert "[M1.09]" not in out["tip109"]["title"]

    # 5. Scissors chart shows the plotted 20D spread label rather than the dual "20日 / 60日" indicator header
    assert "[M5.31]" not in out["tipSc"]["title"]
    assert "60日" not in out["tipSc"]["title"]

    # 6. Warmup-null companion curve at idx=0 never steals snap from the plotted curve
    assert out["tipWarm"]["title"] == "20日剪刀差"
