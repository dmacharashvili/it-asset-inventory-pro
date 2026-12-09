// Internationalisation: English (en) and Georgian (ka).
// English text is the key: t("Save") → "შენახვა" when Georgian is on; unknown keys fall back to English.
// {name} placeholders are filled from vars: t("Edit {name}", { name: "LAP-0001" }).
// Server messages (errors, notifications) are translated by tr(): exact match first, then regex PATTERNS.
import { KA, KA_FIELDS, KA_PATTERNS } from "./i18n.ka.js";

export const LANGS = { en: "English", ka: "ქართული" };
// saved choice, else the browser language (Georgian browsers start in Georgian)
let current = localStorage.getItem("lang") || ((navigator.language || "").toLowerCase().startsWith("ka") ? "ka" : "en");
if (!LANGS[current]) current = "en";

export const lang = () => current;
export const locale = () => (current === "ka" ? "ka-GE" : "en-GB");

const fill = (text, vars) => vars ? text.replace(/\{(\w+)\}/g, (m, k) => (vars[k] ?? m)) : text;

export function t(text, vars) {
  if (text === null || text === undefined || text === "") return text ?? "";
  const s = String(text);
  return fill(current === "ka" && KA[s] !== undefined ? KA[s] : s, vars);
}

// translate free text coming from the server (may contain names, numbers)
export function tr(text) {
  if (current !== "ka" || !text) return text ?? "";
  const s = String(text);
  if (KA[s] !== undefined) return KA[s];
  // "a; b; c" lists (validation errors) — translate each part
  if (s.includes("; ")) return s.split("; ").map(tr).join("; ");
  for (const [re, out] of KA_PATTERNS) {
    const m = s.match(re);
    if (m) return typeof out === "function" ? out(m) : s.replace(re, out);
  }
  // validation error "field: message" (FastAPI / Pydantic)
  const v = s.match(/^(\w+): (?:Value error, )?(.+)$/);
  if (v) return `${KA_FIELDS[v[1]] || v[1]}: ${tr(v[2])}`;
  return s;
}

export function setLang(l) {
  if (!LANGS[l]) return;
  localStorage.setItem("lang", l);
  location.reload();
}
export const otherLang = () => (current === "ka" ? "en" : "ka");

// static HTML: data-i18n (text), data-i18n-ph (placeholder), data-i18n-aria (aria-label), data-i18n-title
export function applyStatic(root = document) {
  document.documentElement.lang = current;
  root.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });
  root.querySelectorAll("[data-i18n-ph]").forEach(el => { el.placeholder = t(el.dataset.i18nPh); });
  root.querySelectorAll("[data-i18n-aria]").forEach(el => { el.setAttribute("aria-label", t(el.dataset.i18nAria)); });
  root.querySelectorAll("[data-i18n-title]").forEach(el => { el.title = t(el.dataset.i18nTitle); });
}
