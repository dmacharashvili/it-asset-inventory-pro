// Users (admin): create, change role, block/activate; audit log.
import { api, auth } from "../api.js";
import { badge, esc, fmtDate, fmtDateTime, formModal, opts, pager, showError, table, toast } from "../ui.js";

let tab = "users";

export default async function users(view) {
  view.innerHTML = `<div class="tabs"><button data-t="users">Users</button><button data-t="audit">Audit log</button></div><div id="tab"></div>`;
  view.querySelectorAll(".tabs button").forEach(b => {
    b.classList.toggle("active", b.dataset.t === tab);
    b.onclick = () => { tab = b.dataset.t; users(view); };
  });
  const box = view.querySelector("#tab");
  return tab === "users" ? usersTab(box) : auditTab(box, 1);
}

async function usersTab(box) {
  const [list, deps] = await Promise.all([api("/admin/users"), api("/departments")]);
  box.innerHTML = `<div class="toolbar"><span class="muted small">Staff = Asset Owner · Manager = Stock Admin · Admin = Global Administrator</span>
    <span class="spacer"></span><button class="btn primary" id="add">+ User</button></div>` + table([
    { title: "Name", render: u => `<b>${esc(u.full_name)}</b><br><small class="muted">${esc(u.email)}</small>` },
    { title: "Department", render: u => esc(deps.find(d => d.id === u.department_id)?.name || "—") },
    { title: "Role", render: u => u.id === auth.user.id ? badge(u.role) :
      `<select data-role="${u.id}">${["staff", "manager", "admin"].map(r => `<option ${u.role === r ? "selected" : ""}>${r}</option>`).join("")}</select>` },
    { title: "Status", render: u => u.id === auth.user.id ? badge("active") :
      `<label class="switch"><input type="checkbox" data-status="${u.id}" ${u.is_active ? "checked" : ""}><span></span> ${u.is_active ? "Active" : "Blocked"}</label>` },
    { title: "Created", render: u => fmtDate(u.created_at) },
  ], list);

  box.querySelector("#add").onclick = () => formModal("New user", [
    { name: "full_name", label: "Full name", required: true },
    { name: "email", label: "Email", type: "email", required: true },
    { name: "password", label: "Temporary password (min 8)", type: "password", required: true },
    { name: "role", label: "Role", type: "select", required: true, options: ["staff", "manager", "admin"].map(r => ({ value: r, label: r })) },
    { name: "department_id", label: "Department", type: "select", options: opts(deps), int: true },
  ], async v => { await api("/admin/users", { method: "POST", body: v }); toast("User created"); usersTab(box); });

  box.querySelectorAll("[data-role]").forEach(s => s.onchange = async () => {
    try { await api(`/admin/users/${s.dataset.role}/role`, { method: "PATCH", body: { role: s.value } }); toast("Role changed"); }
    catch (e) { showError(e); usersTab(box); }
  });
  box.querySelectorAll("[data-status]").forEach(i => i.onchange = async () => {
    try { await api(`/admin/users/${i.dataset.status}/status`, { method: "PATCH", body: { is_active: i.checked } }); toast(i.checked ? "User activated" : "User blocked"); usersTab(box); }
    catch (e) { showError(e); i.checked = !i.checked; }
  });
}

async function auditTab(box, page) {
  const data = await api("/admin/audit-log", { params: { page, page_size: 25 } });
  box.innerHTML = table([
    { title: "Time", render: a => fmtDateTime(a.created_at) },
    { title: "User id", key: "user_id" },
    { title: "Action", render: a => badge(a.action) },
    { title: "Entity", render: a => `${esc(a.entity)} #${a.entity_id ?? ""}` },
    { title: "Details", render: a => `<span class="mono small">${esc(a.details ? JSON.stringify(a.details) : "")}</span>` },
  ], data.items, "No audit entries");
  box.appendChild(pager(data, p => auditTab(box, p)));
}
