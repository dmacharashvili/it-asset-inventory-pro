// Profile: my info, change password, theme, sign out.
import { api, auth } from "../api.js";
import { badge, esc, formModal, toast } from "../ui.js";

export default async function profile(view) {
  const u = await api("/auth/me");
  view.innerHTML = `<div class="grid two-col">
    <div class="card"><h3>My account</h3><ul class="list">
      <li><span class="muted">Name</span><b>${esc(u.full_name)}</b></li>
      <li><span class="muted">Email</span><b>${esc(u.email)}</b></li>
      <li><span class="muted">Role</span>${badge(u.role)}</li></ul>
      <div class="toolbar" style="margin-top:12px">
        <button class="btn" id="pw">Change password</button>
        <button class="btn danger" id="out">Sign out</button></div></div>
    <div class="card"><h3>About</h3><p><b>vlab InventoryPro</b> v1.0 — IT asset &amp; stock control.<br>
      <span class="muted">vlab.ge · Virtual IT Laboratory</span></p>
      <p class="muted small">API documentation: <a href="/docs" target="_blank">/docs</a></p></div></div>`;
  view.querySelector("#out").onclick = () => auth.logout();
  view.querySelector("#pw").onclick = () => formModal("Change password", [
    { name: "old_password", label: "Current password", type: "password", required: true },
    { name: "new_password", label: "New password (min 8)", type: "password", required: true },
  ], async v => { await api("/auth/me/password", { method: "PATCH", body: v }); toast("Password changed"); });
}
