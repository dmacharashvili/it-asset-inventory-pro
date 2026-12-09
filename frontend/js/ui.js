// Reusable UI helpers: escaping, toasts, modal forms, tables, badges, pagination.
// Every text that passes through these helpers is translated with t() (see i18n.js).
import { locale, t, tr } from "./i18n.js";

export const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export const $ = (sel, root = document) => root.querySelector(sel);
// dates: Georgian style dd.mm.yyyy, English dd/mm/yyyy; time 24h
const pad = n => String(n).padStart(2, "0");
const dmy = x => `${pad(x.getDate())}${locale() === "ka-GE" ? "." : "/"}${pad(x.getMonth() + 1)}${locale() === "ka-GE" ? "." : "/"}${x.getFullYear()}`;
export const fmtDate = d => d ? dmy(new Date(d)) : "—";
export const fmtDateTime = d => { if (!d) return "—"; const x = new Date(d); return `${dmy(x)} ${pad(x.getHours())}:${pad(x.getMinutes())}`; };
export const money = v => v === null || v === undefined ? "—" : `₾${Number(v).toFixed(2)}`;
export const label = s => String(s ?? "").replace(/_/g, " ");

// ---------- toast ----------
export function toast(message, type = "success", ms = 4000) {
  const box = $("#toasts");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = tr(message);
  box.appendChild(el);
  setTimeout(() => el.remove(), ms);
}
export const showError = e => toast(e.requestId ? `${tr(e.message)} (ref ${e.requestId})` : tr(e.message), "error");

// ---------- badges ----------
const BADGE = {
  ok: "green", in_stock: "green", approved: "blue", fulfilled: "green", received: "green", active: "green",
  low: "amber", expiring: "amber", pending: "amber", draft: "gray", sent: "blue", assigned: "blue", in: "green",
  critical: "red", out: "red", expired: "red", rejected: "red", cancelled: "gray", retired: "gray",
  in_repair: "amber", adjustment: "purple", blocked: "red", admin: "purple", manager: "blue", staff: "gray",
  high: "red", normal: "gray",
  created: "gray", assign: "blue", return: "green", transfer: "purple", status: "amber", purchase: "purple",
  login: "green", login_failed: "amber", locked: "red", logout: "gray", reset_password: "amber", import: "blue", sync: "purple",
};
export const badge = v => `<span class="badge ${BADGE[v] || "gray"}">${esc(t(label(v)))}</span>`;

// ---------- table (becomes cards on phones via data-label) ----------
export function table(columns, rows, empty = "Nothing here yet") {
  if (!rows.length) return `<div class="empty">${esc(t(empty))}</div>`;
  const head = columns.map(c => `<th>${esc(t(c.title))}</th>`).join("");
  const body = rows.map(r => `<tr>${columns.map(c =>
    `<td data-label="${esc(t(c.title))}">${c.render ? c.render(r) : esc(r[c.key])}</td>`).join("")}</tr>`).join("");
  return `<div class="table-wrap"><table class="table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

export function pager(data, onPage) {
  const pages = Math.max(1, Math.ceil(data.total / data.page_size));
  const el = document.createElement("div");
  el.className = "pager";
  el.innerHTML = `<span>${t("{n} total", { n: data.total })}</span>
    <button class="btn ghost sm" ${data.page <= 1 ? "disabled" : ""} data-p="${data.page - 1}">‹ ${t("Prev")}</button>
    <span>${t("Page {p} / {n}", { p: data.page, n: pages })}</span>
    <button class="btn ghost sm" ${data.page >= pages ? "disabled" : ""} data-p="${data.page + 1}">${t("Next")} ›</button>`;
  el.querySelectorAll("button").forEach(b => b.onclick = () => onPage(Number(b.dataset.p)));
  return el;
}

// ---------- modal ----------
export function modal(title, html, { wide = false, locked = false } = {}) {
  title = t(title);
  const wrap = document.createElement("div");
  wrap.className = "modal-backdrop";
  wrap.innerHTML = `<div class="modal ${wide ? "wide" : ""}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
    <header><h3>${esc(title)}</h3>${locked ? "" : '<button class="icon-btn" data-close aria-label="${t("Close")}">✕</button>'}</header>
    <div class="modal-body">${html}</div></div>`;
  const close = () => wrap.remove();
  wrap.addEventListener("click", e => { if ((e.target === wrap && !locked) || e.target.closest("[data-close]")) close(); });
  if (!locked) document.addEventListener("keydown", function k(e) { if (e.key === "Escape") { close(); document.removeEventListener("keydown", k); } });
  document.body.appendChild(wrap);
  wrap.querySelector("input,select,textarea,button:not([data-close])")?.focus();
  return { el: wrap, close };
}

/**
 * Modal with a generated form.
 * fields: [{name, label, type: text|number|email|password|date|select|textarea|checkbox, options:[{value,label}], required, step, hint}]
 * onSubmit(values) -> Promise. Modal closes on success.
 */
export function formModal(title, fields, onSubmit, values = {}, submitText = "Save", { locked = false, intro = "" } = {}) {
  title = t(title); submitText = t(submitText); intro = t(intro);
  const input = f => {
    const v = values[f.name] ?? f.default ?? "";
    const req = f.required ? "required" : "";
    if (f.type === "select") {
      return `<select name="${f.name}" ${req}>${f.required ? "" : '<option value="">—</option>'}${f.options.map(o =>
        `<option value="${esc(o.value)}" ${String(o.value) === String(v) ? "selected" : ""}>${esc(t(o.label))}</option>`).join("")}</select>`;
    }
    if (f.type === "textarea") return `<textarea name="${f.name}" rows="3" ${req}>${esc(v)}</textarea>`;
    if (f.type === "file") return `<input type="file" name="${f.name}" accept="${f.accept || ""}" ${req}>`;
    if (f.type === "checkbox") return `<label class="switch"><input type="checkbox" name="${f.name}" ${v ? "checked" : ""}><span></span> ${esc(t(f.hint || ""))}</label>`;
    return `<input type="${f.type || "text"}" name="${f.name}" value="${esc(v)}" ${req} ${f.step ? `step="${f.step}"` : ""} ${f.min !== undefined ? `min="${f.min}"` : ""}>`;
  };
  const html = `${intro ? `<p class="muted">${intro}</p>` : ""}<form class="form-grid">${fields.map(f =>
    `<label class="field ${f.full ? "full" : ""}"><span>${esc(t(f.label))}${f.required ? " *" : ""}</span>${input(f)}
     ${f.hint && f.type !== "checkbox" ? `<small>${esc(t(f.hint))}</small>` : ""}</label>`).join("")}
    <div class="form-actions full">${locked ? "" : `<button type="button" class="btn ghost" data-close>${t("Cancel")}</button>`}
    <button class="btn primary" type="submit">${esc(submitText)}</button></div></form>`;
  const m = modal(title, html, { wide: fields.length > 6, locked });
  const form = m.el.querySelector("form");
  form.onsubmit = async e => {
    e.preventDefault();
    const out = {};
    fields.forEach(f => {
      const el = form.elements[f.name];
      if (f.type === "checkbox") out[f.name] = el.checked;
      else if (f.type === "file") out[f.name] = el.files[0] || null;
      else if (el.value === "") out[f.name] = null;
      else if (f.type === "number" || f.int) out[f.name] = Number(el.value);
      else out[f.name] = el.value;
    });
    const btn = form.querySelector("[type=submit]");
    btn.disabled = true;
    try { await onSubmit(out); m.close(); } catch (err) { showError(err); } finally { btn.disabled = false; }
  };
  return m;
}

export function confirmBox(text) { return window.confirm(t(text)); }

export const opts = (rows, labelKey = "name") => rows.map(r => ({ value: r.id, label: r[labelKey] }));

export const UNITS = ["pcs", "box", "pack", "set", "pair", "kit", "roll", "ream", "m"];
export const UNIT_NAMES = {
  pcs: "pcs — pieces", box: "box", pack: "pack", set: "set", pair: "pair", kit: "kit",
  roll: "roll", ream: "ream (paper)", m: "m — metres",
};
// short unit word in the current language (pcs → ც)
export const unitWord = u => t(`unit:${u}`) === `unit:${u}` ? (u || "") : t(`unit:${u}`);
// units a movement can be entered in: the stock unit, plus the pack if the product has one
export const unitChoices = p => [{ value: p.unit, label: unitWord(p.unit) },
  ...(p.pack_unit ? [{ value: p.pack_unit, label: `${unitWord(p.pack_unit)} (= ${p.pack_size} ${unitWord(p.unit)})` }] : [])];
export const pill = (text, color = "gray") => `<span class="badge ${color}">${esc(t(text))}</span>`;
