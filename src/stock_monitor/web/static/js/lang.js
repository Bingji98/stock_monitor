/**
 * Shared Bilingual Language State & Cross-Tab Synchronization (`js/lang.js`)
 * Keeps `/` (Cockpit) and `/guide` (Indicator Encyclopedia) 100% synchronized.
 */

const STORAGE_KEY = "stock_monitor_lang";

export function getLang() {
  const raw = (localStorage.getItem(STORAGE_KEY) || "zh").toLowerCase();
  return raw === "en" ? "en" : "zh";
}

export function setLang(lang) {
  const norm = lang === "en" ? "en" : "zh";
  localStorage.setItem(STORAGE_KEY, norm);
  applyDocumentLang(norm);
  return norm;
}

export function applyDocumentLang(lang) {
  document.documentElement.lang = lang === "zh" ? "zh-CN" : "en";
  const zhBtn = document.getElementById("lang-zh-btn");
  const enBtn = document.getElementById("lang-en-btn");
  if (zhBtn) zhBtn.classList.toggle("active", lang === "zh");
  if (enBtn) enBtn.classList.toggle("active", lang === "en");
}

export function bindLangSwitcher(onSwitch) {
  const zhBtn = document.getElementById("lang-zh-btn");
  const enBtn = document.getElementById("lang-en-btn");
  if (zhBtn) {
    zhBtn.addEventListener("click", () => {
      if (getLang() !== "zh") onSwitch(setLang("zh"));
    });
  }
  if (enBtn) {
    enBtn.addEventListener("click", () => {
      if (getLang() !== "en") onSwitch(setLang("en"));
    });
  }
  window.addEventListener("storage", (ev) => {
    if (ev.key === STORAGE_KEY) {
      const next = getLang();
      applyDocumentLang(next);
      onSwitch(next);
    }
  });
}
