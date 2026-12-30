/**
 * Bilingual Indicator Encyclopedia & Formula Guide Controller (`js/guide.js`)
 * Renders structured calculation formulas, economic intuition, live snapshot readings,
 * and actionable thresholds from `GET /api/v1/catalog` using XSS-safe DOM helpers.
 */

import { el, fmtNum } from "./dom.js";
import { GUIDE_I18N } from "./guide_i18n.js";
import { applyDocumentLang, bindLangSwitcher, getLang } from "./lang.js";

let currentLang = getLang();
let catalogPayload = null;
let activeModule = "all";
let activePolarity = "all";
let searchQuery = "";

function g() {
  return GUIDE_I18N[currentLang] || GUIDE_I18N.zh;
}

function sigLabel(sig) {
  const L = g();
  return (L.signals && L.signals[sig]) || String(sig || "");
}

function polarityBadgeClass(pol) {
  switch (pol) {
    case "momentum_up":
      return "pol-badge pol-momentum";
    case "contrarian_value":
      return "pol-badge pol-value";
    case "inverse_risk":
      return "pol-badge pol-risk";
    case "sweet_spot":
      return "pol-badge pol-sweet";
    default:
      return "pol-badge pol-compass";
  }
}

function applyStaticHeader() {
  const L = g();
  applyDocumentLang(currentLang);
  document.title = `${L.pageTitle} | A-Share Quant Cockpit`;
  document.getElementById("guide-title").textContent = L.pageTitle;
  document.getElementById("guide-subtitle").textContent = L.pageSubtitle;
  document.getElementById("back-cockpit-link").textContent = L.backCockpit;
  document.getElementById("hdr-methodology").textContent = L.hdrMethodology;
  document.getElementById("guide-search-input").placeholder = L.searchPh;
  if (catalogPayload) {
    document.getElementById("guide-asof-badge").textContent = L.asOfBadgeFmt(catalogPayload.as_of_date);
  }
}

function renderMethodology(pillars) {
  const host = document.getElementById("methodology-grid");
  host.replaceChildren();
  (pillars || []).forEach((p) => {
    const box = el("div", "method-card");
    box.appendChild(el("h4", "method-title", p.title));
    box.appendChild(el("p", "ind-interp", p.body));
    host.appendChild(box);
  });
}

function populatePolaritySelect(polarities) {
  const L = g();
  const sel = document.getElementById("guide-polarity-select");
  sel.replaceChildren();
  const optAll = el("option", "", L.allPolarities);
  optAll.value = "all";
  sel.appendChild(optAll);
  Object.entries(polarities || {}).forEach(([k, label]) => {
    const opt = el("option", "", label);
    opt.value = k;
    sel.appendChild(opt);
  });
  sel.value = activePolarity;
}

function renderModuleFilterTabs(modules, indicators) {
  const L = g();
  const bar = document.getElementById("guide-module-tabs");
  bar.replaceChildren();

  const totalCount = (indicators || []).length;
  const allBtn = el("button", activeModule === "all" ? "tab-btn active" : "tab-btn", `${L.allModules} (${totalCount})`);
  allBtn.type = "button";
  allBtn.addEventListener("click", () => {
    activeModule = "all";
    renderModuleFilterTabs(modules, indicators);
    renderCatalogList();
  });
  bar.appendChild(allBtn);

  (modules || []).forEach((m) => {
    const cnt = (indicators || []).filter((x) => x.module_id === m.module_id).length;
    const shortTitle = m.title.split("：")[0].split(":")[0];
    const btn = el(
      "button",
      activeModule === m.module_id ? "tab-btn active" : "tab-btn",
      `${shortTitle} (${cnt})`
    );
    btn.type = "button";
    btn.addEventListener("click", () => {
      activeModule = m.module_id;
      renderModuleFilterTabs(modules, indicators);
      renderCatalogList();
    });
    bar.appendChild(btn);
  });
}

function matchesFilter(item) {
  if (activeModule !== "all" && item.module_id !== activeModule) return false;
  if (activePolarity !== "all" && item.polarity !== activePolarity) return false;
  if (!searchQuery) return true;
  const q = searchQuery.toLowerCase();
  const hay = [
    item.indicator_id,
    item.name,
    item.tagline,
    item.data_source,
    item.meaning,
    item.formula,
    item.signals.bullish,
    item.signals.neutral,
    item.signals.bearish,
    item.signals.pitfall,
  ]
    .join(" ")
    .toLowerCase();
  return hay.includes(q);
}

function buildLiveReadingBadge(item) {
  const L = g();
  const lv = item.live;
  if (!lv || lv.raw_value === null || lv.raw_value === undefined) return null;
  const wrap = el("div", "guide-live-strip");
  if (item.category === "checklist_rule") {
    const statusTxt = lv.triggered ? (currentLang === "zh" ? "当前已触发" : "TRIGGERED") : (currentLang === "zh" ? "当前未触发" : "Inactive");
    wrap.appendChild(el("span", `pill pill-${lv.signal}`, statusTxt));
    return wrap;
  }
  const pctPart =
    typeof lv.percentile_3y === "number" ? ` · ${L.lblPct3y} ${fmtNum(lv.percentile_3y, 0)}%` : "";
  wrap.appendChild(
    el("span", "guide-live-val", `${L.lblLiveNow}: ${fmtNum(lv.raw_value, 2)} ${lv.unit || ""}${pctPart}`)
  );
  const livePill = el("span", `pill pill-${lv.signal}`, lv.signal_short || sigLabel(lv.signal));
  if (lv.signal_text) livePill.title = lv.signal_text;
  wrap.appendChild(livePill);
  return wrap;
}

function buildIndicatorGuideCard(item, polarities) {
  const L = g();
  const card = el("article", "guide-card");
  card.id = item.indicator_id;

  // Header row: ID + Title + Polarity + Live reading
  const head = el("div", "guide-card-head");
  const titleWrap = el("div", "guide-title-wrap");
  const idAnchor = el("a", "guide-id-badge", item.indicator_id);
  idAnchor.href = `#${encodeURIComponent(item.indicator_id)}`;
  idAnchor.title = L.copyAnchorTitle;
  titleWrap.appendChild(idAnchor);
  titleWrap.appendChild(el("h4", "guide-ind-name", item.name));
  head.appendChild(titleWrap);

  const metaRight = el("div", "guide-meta-right");
  if (item.category !== "core_indicator") {
    metaRight.appendChild(el("span", "cat-badge", L.catLabels[item.category] || item.category));
  }
  metaRight.appendChild(
    el("span", polarityBadgeClass(item.polarity), (polarities && polarities[item.polarity]) || item.polarity)
  );
  const liveNode = buildLiveReadingBadge(item);
  if (liveNode) metaRight.appendChild(liveNode);
  head.appendChild(metaRight);
  card.appendChild(head);

  // One-sentence Tagline + Data source
  card.appendChild(el("p", "guide-tagline", item.tagline));
  const srcRow = el("div", "guide-source-row");
  srcRow.appendChild(el("strong", "", `📡 ${L.lblSource}: `));
  srcRow.appendChild(el("span", "", item.data_source));
  card.appendChild(srcRow);

  // Two-column deep dive: Left = Meaning + Formula | Right = 3-Tier Signals + Pitfall
  const bodyGrid = el("div", "guide-body-grid");

  const leftCol = el("div", "guide-col");
  leftCol.appendChild(el("h5", "guide-subhdr", L.lblMeaning));
  const meaningBox = el("div", "guide-prose");
  item.meaning.split("\n").forEach((para) => {
    if (para.trim()) meaningBox.appendChild(el("p", "", para));
  });
  leftCol.appendChild(meaningBox);

  leftCol.appendChild(el("h5", "guide-subhdr", L.lblFormula));
  leftCol.appendChild(el("pre", "guide-formula-box", item.formula));
  bodyGrid.appendChild(leftCol);

  const rightCol = el("div", "guide-col");
  rightCol.appendChild(el("h5", "guide-subhdr", L.lblSignals));
  const sigStack = el("div", "guide-sig-stack");

  const bullBox = el("div", "sig-box sig-bull");
  bullBox.appendChild(el("strong", "sig-box-title", L.lblBull));
  bullBox.appendChild(el("p", "", item.signals.bullish));
  sigStack.appendChild(bullBox);

  const neutBox = el("div", "sig-box sig-neut");
  neutBox.appendChild(el("strong", "sig-box-title", L.lblNeut));
  neutBox.appendChild(el("p", "", item.signals.neutral));
  sigStack.appendChild(neutBox);

  const bearBox = el("div", "sig-box sig-bear");
  bearBox.appendChild(el("strong", "sig-box-title", L.lblBear));
  bearBox.appendChild(el("p", "", item.signals.bearish));
  sigStack.appendChild(bearBox);

  const pitBox = el("div", "sig-box sig-pitfall");
  pitBox.appendChild(el("strong", "sig-box-title", L.lblPitfall));
  pitBox.appendChild(el("p", "", item.signals.pitfall));
  sigStack.appendChild(pitBox);

  rightCol.appendChild(sigStack);
  bodyGrid.appendChild(rightCol);

  card.appendChild(bodyGrid);
  return card;
}

function renderCatalogList() {
  if (!catalogPayload) return;
  const L = g();
  const root = document.getElementById("guide-catalog-root");
  root.replaceChildren();

  const allInds = catalogPayload.indicators || [];
  const filtered = allInds.filter(matchesFilter);
  document.getElementById("guide-count-badge").textContent = L.countFmt(filtered.length, allInds.length);

  if (!filtered.length) {
    root.appendChild(el("div", "panel guide-empty", L.emptySearch));
    return;
  }

  (catalogPayload.modules || []).forEach((mod) => {
    const modItems = filtered.filter((x) => x.module_id === mod.module_id);
    if (!modItems.length) return;

    const sec = el("section", "panel guide-module-panel");
    sec.id = `mod-${mod.module_id}`;

    const modHdr = el("div", "guide-module-hdr");
    modHdr.appendChild(el("h3", "", mod.title));
    modHdr.appendChild(el("p", "guide-mod-summary", mod.summary));
    const modFormula = el("div", "guide-mod-formula");
    modFormula.appendChild(el("strong", "", L.lblModFormula));
    modFormula.appendChild(el("span", "", mod.scoring_formula));
    modHdr.appendChild(modFormula);
    sec.appendChild(modHdr);

    const listWrap = el("div", "guide-card-list");
    modItems.forEach((item) => {
      listWrap.appendChild(buildIndicatorGuideCard(item, catalogPayload.polarities));
    });
    sec.appendChild(listWrap);
    root.appendChild(sec);
  });
}

function focusHashTarget() {
  const rawHash = decodeURIComponent((window.location.hash || "").replace(/^#/, "").trim());
  if (!rawHash) return;
  // Ensure filters do not hide the deep-linked indicator
  const targetEl = document.getElementById(rawHash);
  if (!targetEl && (activeModule !== "all" || activePolarity !== "all" || searchQuery)) {
    activeModule = "all";
    activePolarity = "all";
    searchQuery = "";
    document.getElementById("guide-search-input").value = "";
    document.getElementById("guide-polarity-select").value = "all";
    renderModuleFilterTabs(catalogPayload.modules, catalogPayload.indicators);
    renderCatalogList();
  }
  const resolved = document.getElementById(rawHash);
  if (resolved) {
    resolved.scrollIntoView({ behavior: "smooth", block: "start" });
    resolved.classList.remove("guide-card-highlight");
    void resolved.offsetWidth;
    resolved.classList.add("guide-card-highlight");
  }
}

async function fetchCatalog() {
  applyStaticHeader();
  const res = await fetch(`/api/v1/catalog?lang=${encodeURIComponent(currentLang)}`);
  if (!res.ok) return;
  catalogPayload = await res.json();
  applyStaticHeader();
  renderMethodology(catalogPayload.methodology);
  populatePolaritySelect(catalogPayload.polarities);
  renderModuleFilterTabs(catalogPayload.modules, catalogPayload.indicators);
  renderCatalogList();
  focusHashTarget();
}

// --- Event Bindings ---
bindLangSwitcher(async (nextLang) => {
  currentLang = nextLang;
  await fetchCatalog();
});

document.getElementById("guide-search-input").addEventListener("input", (ev) => {
  searchQuery = String(ev.target.value || "").trim();
  renderCatalogList();
});

document.getElementById("guide-polarity-select").addEventListener("change", (ev) => {
  activePolarity = ev.target.value || "all";
  renderCatalogList();
});

window.addEventListener("hashchange", focusHashTarget);

fetchCatalog();
