/**
 * Universal Full-Page Chart Zoom Modal (`chart_modal.js`)
 * ========================================================
 * Provides a full-viewport interactive inspection modal (`#chart-zoom-modal`)
 * for ALL dashboard curve & trajectory charts (4 top panels + 43 indicator cards).
 */

import { el } from "./dom.js";

const WINDOW_CHOICES = [7, 30, 90, 180, 250, 750];

let modalRefs = null;
let keyBound = false;

export function closeChartModal() {
  if (!modalRefs) return;
  modalRefs.root.hidden = true;
  modalRefs.root.classList.remove("open");
  modalRefs.stage.replaceChildren();
  if (document.body && document.body.classList) {
    document.body.classList.remove("modal-scroll-lock");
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
  const closeBtn = el("button", "btn-modal-close", L.zoomClose || "✕ 关闭");
  closeBtn.type = "button";
  closeBtn.addEventListener("click", () => closeChartModal());

  actions.appendChild(winBar);
  actions.appendChild(docLink);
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
      if (ev && ev.key === "Escape" && modalRefs && !modalRefs.root.hidden) {
        closeChartModal();
      }
    });
  }

  modalRefs = { root, titleEl, subEl, winBar, docLink, closeBtn, stage };
  return modalRefs;
}

/**
 * Open the full-page chart zoom modal.
 *
 * @param {Object} opts
 * @param {string} opts.title - Modal chart title
 * @param {string} [opts.subtitle] - Subtitle / latest value summary
 * @param {string} [opts.docHref] - Optional `/guide#...` link
 * @param {number} [opts.initialWin=30] - Starting lookback window
 * @param {boolean} [opts.showWindowSelector=true] - Show 7D..3Y window buttons
 * @param {Object} opts.L - Active i18n dictionary
 * @param {function} opts.renderBody - `(stageEl, activeWin) => void`
 */
export function openChartModal(opts) {
  const {
    title,
    subtitle = "",
    getSubtitle = null,
    docHref = "",
    initialWin = 30,
    showWindowSelector = true,
    L = {},
    renderBody,
  } = opts;

  const refs = ensureChartModal(L);
  let modalWin = Number(initialWin) || 30;
  refs.titleEl.textContent = title || "";
  refs.subEl.textContent = typeof getSubtitle === "function" ? getSubtitle(modalWin) : (subtitle || "");
  refs.closeBtn.textContent = L.zoomClose || "✕ 关闭";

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
    const winMap = L.winOptions || { 7: "7D", 30: "30D", 90: "90D", 180: "180D", 250: "1Y", 750: "3Y" };
    WINDOW_CHOICES.forEach((w) => {
      const btn = el("button", w === modalWin ? "series-pill active" : "series-pill", winMap[w] || `${w}D`);
      btn.type = "button";
      btn.addEventListener("click", () => {
        modalWin = w;
        if (typeof getSubtitle === "function") {
          refs.subEl.textContent = getSubtitle(modalWin);
        }
        drawWindowPills();
        refs.stage.replaceChildren();
        renderBody(refs.stage, modalWin);
      });
      refs.winBar.appendChild(btn);
    });
  }

  drawWindowPills();
  refs.stage.replaceChildren();
  refs.root.hidden = false;
  refs.root.classList.add("open");
  if (document.body && document.body.classList) {
    document.body.classList.add("modal-scroll-lock");
  }
  renderBody(refs.stage, modalWin);
}
