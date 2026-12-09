// Profile: my info, change password (policy enforced), sign out everywhere.
import { api, auth } from "../api.js";
import { LANGS, lang, otherLang, setLang, t, tr } from "../i18n.js";
import { badge, esc, fmtDateTime, formModal, pill, toast } from "../ui.js";

export default async function profile(view) {
  const [u, cfg, deps, locs] = await Promise.all([
    api("/auth/me"), api("/auth/settings"), api("/departments"), api("/locations"),
  ]);
  const n = (l, id) => l.find(x => x.id === id)?.name || "—";
  const local = u.auth_source === "local";
  view.innerHTML = `<div class="grid two-col">
    <div class="card"><h3>${t("My account")}</h3><ul class="list">
      <li><span class="muted">${t("Name")}</span><b>${esc(u.full_name)}</b></li>
      <li><span class="muted">${t("Email")}</span><b>${esc(u.email)}</b></li>
      <li><span class="muted">${t("Role")}</span>${badge(u.role)}</li>
      <li><span class="muted">${t("Department")}</span><span>${esc(n(deps, u.department_id))}</span></li>
      <li><span class="muted">${t("Location")}</span><span>${esc(n(locs, u.location_id))}</span></li>
      <li><span class="muted">${t("Sign-in")}</span>${pill(local ? "local account" : "LDAP directory", local ? "gray" : "purple")}</li>
      <li><span class="muted">${t("Last sign-in")}</span><span>${u.last_login_at ? fmtDateTime(u.last_login_at) : "—"}</span></li>
      <li><span class="muted">${t("Language")}</span><span>${LANGS[lang()]} <button class="btn sm ghost" id="langPick">🌐 ${LANGS[otherLang()]}</button></span></li></ul>
      <div class="toolbar" style="margin-top:12px">
        ${local ? `<button class="btn" id="pw">${t("Change password")}</button>` : `<span class="muted small">${t("Change your password in the company directory.")}</span>`}
        <button class="btn danger" id="out">${t("Sign out on all devices")}</button></div></div>
    <div class="card"><h3>${t("Session security")}</h3><ul class="list">
      <li><span class="muted">${t("Automatic sign-out")}</span><span>${t("after {n} min inactivity", { n: cfg.idle_timeout_minutes })}</span></li>
      <li><span class="muted">${t("Password policy")}</span><span>${esc(tr(cfg.password_policy))}</span></li>
      <li><span class="muted">${t("Wrong passwords")}</span><span>${t("account locks for a short time after 5 attempts")}</span></li></ul>
      <p style="margin-top:12px"><b>vlab InventoryPro</b> v1.3 — ${t("IT asset & stock control.")}<br>
      <span class="muted">vlab.ge · ${t("Virtual IT Laboratory")} · ${t("API docs")}: <a href="/docs" target="_blank">/docs</a> · <a href="#/guide">${t("Guide")}</a></span></p></div></div>`;
  view.querySelector("#langPick").onclick = () => setLang(otherLang());
  view.querySelector("#out").onclick = () => auth.logout("You were signed out on all devices.");
  view.querySelector("#pw")?.addEventListener("click", () => formModal("Change password", [
    { name: "old_password", label: "Current password", type: "password", required: true },
    { name: "new_password", label: "New password", type: "password", required: true, hint: cfg.password_policy },
  ], async v => {
    auth.save(await api("/auth/me/password", { method: "PATCH", body: v }));  // other devices are signed out
    toast("Password changed — other sessions were signed out");
  }));
}
