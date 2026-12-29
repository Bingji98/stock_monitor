/**
 * Universal Full-Page Chart Zoom Modal (`chart_modal.js`)
 * ========================================================
 * Provides a viewport-filling interactive inspection modal (`#chart-zoom-modal`)
 * with one-click `100vw × 100vh` True Maximize / Fullscreen (`F` key) toggle
 * for ALL dashboard curve & trajectory charts (4 top panels + 43 indicator cards).
 */

import { el } from "./dom.js";

const WINDOW_CHOICES = [7, 30, 90, 180, 250, 750, 1250];

let modalRefs = null;
let keyBound = false;
let activeRenderFn = null;
let activeCloseFn = null;
let isMaximized = false;

export function computeModalCanvasDims(maximized = false, stageEl = null) {
  if (stageEl && Number(stageEl.clientWidth) > 300 && Number(stageEl.clientHeight) > 240) {
    return {
      width: Math.round(stageEl.clientWidth),
      height: Math.max(420, Math.round(stageEl.clientHeight - 40)),
      maximized: Boolean(maximized),
      stageMeasured: true,
    };
  }
  const vw = (typeof window !== "undefined" && window.innerWidth) ? window.innerWidth : 1440;
  const vh = (typeof window !== "undefined" && window.innerHeight) ? window.innerHeight : 900;
  if (maximized) {
    return {
      width: Math.max(780, Math.round(vw * 0.97)),
      height: Math.max(480, Math.round(vh * 0.85)),
      maximized: true,
    };
  }
  return {
    width: Math.max(760, Math.round(vw * 0.92)),
    height: Math.max(440, Math.round(vh * 0.74)),
    maximized: false,
  };
}

export function closeChartModal() {
  if (!modalRefs) return;
  const closeCb = activeCloseFn;
  activeRenderFn = null;
  activeCloseFn = null;
  modalRefs.root.hidden = true;
  modalRefs.root.classList.remove("open", "maximized");
  isMaximized = false;
  modalRefs.stage.replaceChildren();
  if (document.body && document.body.classList) {
    document.body.classList.remove("modal-scroll-lock");
  }
  if (typeof document !== "undefined" && document.fullscreenElement && typeof document.exitFullscreen === "function") {
    document.exitFullscreen().catch(() => {});
  }
  if (typeof closeCb === "function") {
    closeCb();
  }
}

export function ensureChartModal(L = {}) {
  const existing = document.getElementById("chart-zoom-modal");
  if (existing && modalRefs && modalRefs.root === existing) {
    return modalRefs;
  }

  const root = el("div", "chart-zoom-modal");
  root.id = "chart-zoom-modal";
  root.hidden = true;
  root.setAttribute("role", "dialog");
  root.setAttribute("aria-modal", "true");

  const backdrop = el("div", "chart-zoom-backdrop");
  backdrop.addEventListener("click", () => closeChartModal());

  const dialog = el("div", "chart-zoom-dialog");
  const header = el("div", "chart-zoom-header");

  const titleWrap = el("div", "chart-zoom-titles");
  const titleEl = el("h2", "chart-zoom-title", "");
  const subEl = el("span", "muted-meta chart-zoom-sub", "");
  titleWrap.appendChild(titleEl);
  titleWrap.appendChild(subEl);

  const actions = el("div", "chart-zoom-actions");
  const winBar = el("div", "chart-zoom-winbar");
  const docLink = el("a", "ind-doc-link chart-zoom-doc", L.cardDocLink || "指标原理 ↗");
  const resetZoomBtn = el("button", "btn-zoom-reset", L.zoomReset || "↩ Reset Zoom");
  resetZoomBtn.type = "button";
  resetZoomBtn.hidden = true;
  const maxBtn = el("button", "btn-modal-max", L.zoomMax || "⤢ 铺满全屏 (F)");
  maxBtn.type = "button";
  maxBtn.addEventListener("click", () => {
    if (modalRefs && typeof modalRefs.toggleMax === "function") {
      modalRefs.toggleMax();
    }
  });
  const closeBtn = el("button", "btn-modal-close", L.zoomClose || "✕ 关闭");
  closeBtn.type = "button";
  closeBtn.addEventListener("click", () => closeChartModal());

  actions.appendChild(winBar);
  actions.appendChild(resetZoomBtn);
  actions.appendChild(docLink);
  actions.appendChild(maxBtn);
  actions.appendChild(closeBtn);

  header.appendChild(titleWrap);
  header.appendChild(actions);

  const stage = el("div", "chart-zoom-stage");
  dialog.appendChild(header);
  dialog.appendChild(stage);

  root.appendChild(backdrop);
  root.appendChild(dialog);
  document.body.appendChild(root);

  if (!keyBound) {
    keyBound = true;
    document.addEventListener("keydown", (ev) => {
      if (!ev || !modalRefs || modalRefs.root.hidden) return;
      const tag = ev.target && ev.target.tagName ? String(ev.target.tagName).toUpperCase() : "";
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (ev.key === "Escape") {
        closeChartModal();
      } else if ((ev.key === "f" || ev.key === "F") && !ev.metaKey && !ev.ctrlKey && !ev.altKey) {
        if (modalRefs.toggleMax) modalRefs.toggleMax();
      }
    });
    document.addEventListener("fullscreenchange", () => {
      if (!document.fullscreenElement && isMaximized && modalRefs && !modalRefs.root.hidden) {
        isMaximized = false;
        if (typeof modalRefs.syncMax === "function") modalRefs.syncMax();
        if (typeof activeRenderFn === "function") activeRenderFn();
      }
    });
    if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
      window.addEventListener("resize", () => {
        if (modalRefs && !modalRefs.root.hidden && typeof activeRenderFn === "function") {
          activeRenderFn();
        }
      });
    }
  }

  modalRefs = { root, dialog, titleEl, subEl, winBar, resetZoomBtn, docLink, maxBtn, closeBtn, stage, toggleMax: null, syncMax: null };
  return modalRefs;
}

export function openChartModal(opts) {
  const {
    title,
    subtitle = "",
    getSubtitle = null,
    docHref = "",
    initialWin = 30,
    showWindowSelector = true,
    supportsBrushZoom = true,
    L = {},
    onClose = null,
    renderBody,
  } = opts;

  const refs = ensureChartModal(L);
  activeCloseFn = typeof onClose === "function" ? onClose : null;
  let modalWin = Number(initialWin) || 30;
  let zoomRange = null;
  refs.titleEl.textContent = title || "";
  refs.closeBtn.textContent = L.zoomClose || "✕ 关闭";

  function syncSubtitle() {
    const baseSub = typeof getSubtitle === "function" ? getSubtitle(modalWin) : (subtitle || "");
    if (zoomRange && zoomRange.startDate && zoomRange.endDate) {
      refs.subEl.textContent = `${zoomRange.startDate} ~ ${zoomRange.endDate}${baseSub ? ` · ${baseSub}` : ""}`;
    } else if (supportsBrushZoom && L.zoomBrushHint) {
      refs.subEl.textContent = baseSub ? `${baseSub} · ${L.zoomBrushHint}` : L.zoomBrushHint;
    } else {
      refs.subEl.textContent = baseSub;
    }
  }

  function syncMaxButtonLabel() {
    refs.maxBtn.textContent = isMaximized
      ? (L.zoomRestore || "⤡ 还原窗口 (F)")
      : (L.zoomMax || "⤢ 铺满全屏 (F)");
    refs.root.classList.toggle("maximized", isMaximized);
  }
  refs.syncMax = syncMaxButtonLabel;

  function syncResetButton() {
    refs.resetZoomBtn.textContent = L.zoomReset || "↩ Reset Zoom";
    refs.resetZoomBtn.hidden = !zoomRange;
  }

  function invokeStageRender() {
    refs.stage.replaceChildren();
    renderBody(
      refs.stage,
      modalWin,
      computeModalCanvasDims(isMaximized, refs.stage),
      {
        zoomRange,
        onZoom(nextRange) {
          zoomRange = nextRange;
          syncSubtitle();
          syncResetButton();
          drawWindowPills();
          invokeStageRender();
        },
        resetZoom() {
          if (!zoomRange) return;
          zoomRange = null;
          syncSubtitle();
          syncResetButton();
          drawWindowPills();
          invokeStageRender();
        },
      }
    );
  }
  activeRenderFn = invokeStageRender;
  refs.resetZoomBtn.onclick = () => {
    zoomRange = null;
    syncSubtitle();
    syncResetButton();
    drawWindowPills();
    invokeStageRender();
  };

  refs.toggleMax = () => {
    isMaximized = !isMaximized;
    syncMaxButtonLabel();
    if (isMaximized && refs.dialog && typeof refs.dialog.requestFullscreen === "function") {
      refs.dialog.requestFullscreen().catch(() => {});
    } else if (!isMaximized && typeof document !== "undefined" && document.fullscreenElement && typeof document.exitFullscreen === "function") {
      document.exitFullscreen().catch(() => {});
    }
    invokeStageRender();
  };

  if (docHref) {
    refs.docLink.href = docHref;
    refs.docLink.textContent = L.cardDocLink || "指标原理 ↗";
    refs.docLink.hidden = false;
  } else {
    refs.docLink.hidden = true;
  }

  function drawWindowPills() {
    refs.winBar.replaceChildren();
    if (!showWindowSelector) {
      refs.winBar.hidden = true;
      return;
    }
    refs.winBar.hidden = false;
    const winMap = L.winOptions || { 7: "7D", 30: "30D", 90: "90D", 180: "180D", 250: "1Y", 750: "3Y", 1250: "5Y" };
    WINDOW_CHOICES.forEach((w) => {
      const isAct = !zoomRange && w === modalWin;
      const btn = el("button", isAct ? "series-pill active" : "series-pill", winMap[w] || `${w}D`);
      btn.type = "button";
      btn.addEventListener("click", () => {
        zoomRange = null;
        modalWin = w;
        syncSubtitle();
        syncResetButton();
        drawWindowPills();
        invokeStageRender();
      });
      refs.winBar.appendChild(btn);
    });
  }

  syncSubtitle();
  syncMaxButtonLabel();
  syncResetButton();
  drawWindowPills();
  refs.root.hidden = false;
  refs.root.classList.add("open");
  if (document.body && document.body.classList) {
    document.body.classList.add("modal-scroll-lock");
  }
  invokeStageRender();
}
