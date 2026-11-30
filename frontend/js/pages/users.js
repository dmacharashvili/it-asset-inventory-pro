// Users (admin): create manually / import CSV / sync LDAP, roles, block, reset password; identity sources; audit log.
import { api, auth } from "../api.js";
import { badge, esc, fmtDateTime, formModal, modal, opts, pager, pill, showError, table, toast } from "../ui.js";

let tab = "users";

export default async function users(view) {
  view.innerHTML = `<div class="tabs"><button data-t="users">Users</button><button data-t="identity">Identity sources</button>
    <button data-t="audit">Audit log</button></div><div id="tab"></div>`;
  view.querySelectorAll(".tabs button").forEach(b => {
    b.classList.toggle("active", b.dataset.t === tab);
    b.onclick = () => { tab = b.dataset.t; users(view); };
  });
  const box = view.querySelector("#tab");
  if (tab === "identity") return identityTab(box);
  if (tab === "audit") return auditTab(box, 1);
  return usersTab(box);
}

// one-time display of generated passwords
function showResult(title, r) {
  const rows = [
    ...r.created.map(x => ({ ...x, result: "created" })),
    ...(r.updated || []).map(x => ({ ...x, result: "updated", note: (x.changes || []).join(", ") })),
    ...r.skipped.map(x => ({ ...x, result: "skipped", note: x.reason })),
    ...(r.deactivated || []).map(x => ({ ...x, result: "deactivated" })),
    ...r.errors.map(x => ({ email: x.email || x.dn || `line ${x.line}`, result: "error", note: x.reason })),
  ];
  modal(title, `${r.dry_run ? `<p>${pill("Preview only — nothing was saved", "amber")}</p>` : ""}
    ${r.created.some(x => x.temp_password) ? '<p class="muted">Temporary passwords are shown <b>only now</b>. Hand them over securely; users must change them at first sign-in.</p>' : ""}` +
    table([
      { title: "User", render: x => `<b>${esc(x.email)}</b>${x.full_name ? `<br><small class="muted">${esc(x.full_name)}</small>` : ""}` },
      { title: "Result", render: x => pill(x.result, { created: "green", updated: "blue", error: "red", deactivated: "amber" }[x.result] || "gray") },
      { title: "Role", render: x => esc(x.role || "") },
      { title: "Temporary password", render: x => x.temp_password ? `<span class="mono">${esc(x.temp_password)}</span>` : "" },
      { title: "Note", render: x => esc([x.note, x.warning].filter(Boolean).join("; ")) },
    ], rows, "Nothing to do"), { wide: true });
}

async function usersTab(box) {
  const [list, deps, locs] = await Promise.all([api("/admin/users"), api("/departments"), api("/locations")]);
  const n = (l, id) => l.find(x => x.id === id)?.name || "—";
  box.innerHTML = `<div class="toolbar"><span class="muted small">Staff = Asset Owner · Manager = Stock Admin · Admin = Global Administrator</span>
    <span class="spacer"></span><button class="btn" id="csv">⇪ Import CSV</button><button class="btn primary" id="add">+ User</button></div>` + table([
    { title: "Name", render: u => `<b>${esc(u.full_name)}</b><br><small class="muted">${esc(u.email)}</small>` },
    { title: "Source", render: u => pill(u.auth_source, u.auth_source === "ldap" ? "purple" : "gray") },
    { title: "Department", render: u => esc(n(deps, u.department_id)) },
    { title: "Location", render: u => esc(n(locs, u.location_id)) },
    { title: "Role", render: u => u.id === auth.user.id ? badge(u.role) :
      `<select data-role="${u.id}">${["staff", "manager", "admin"].map(r => `<option ${u.role === r ? "selected" : ""}>${r}</option>`).join("")}</select>` },
    { title: "Status", render: u => u.id === auth.user.id ? badge("active") :
      `<label class="switch"><input type="checkbox" data-status="${u.id}" ${u.is_active ? "checked" : ""}><span></span> ${u.is_active ? "Active" : "Blocked"}</label>`
      + (u.locked_until && new Date(u.locked_until) > new Date() ? `<br>${pill("locked", "red")}` : "")
      + (u.must_change_password ? `<br><small class="muted">must change password</small>` : "") },
    { title: "Last sign-in", render: u => u.last_login_at ? fmtDateTime(u.last_login_at) : "never" },
    { title: "", render: u => `<div class="actions"><button class="btn sm ghost" data-edit="${u.id}">Edit</button>
      ${u.auth_source === "local" && u.id !== auth.user.id ? `<button class="btn sm" data-reset="${u.id}">Reset password</button>` : ""}</div>` },
  ], list);

  const reload = () => usersTab(box);
  box.querySelector("#add").onclick = () => formModal("New user", [
    { name: "full_name", label: "Full name", required: true },
    { name: "email", label: "Email", type: "email", required: true },
    { name: "role", label: "Role", type: "select", required: true, options: ["staff", "manager", "admin"].map(r => ({ value: r, label: r })) },
    { name: "department_id", label: "Department", type: "select", options: opts(deps), int: true },
    { name: "location_id", label: "Location", type: "select", options: opts(locs), int: true },
    { name: "password", label: "Initial password (empty = generate)", type: "password",
      hint: "9+ characters, uppercase, number, symbol. The user must change it at first sign-in." },
  ], async v => {
    const u = await api("/admin/users", { method: "POST", body: v });
    if (u.temp_password) showResult("User created", { created: [{ ...u, temp_password: u.temp_password }], skipped: [], errors: [] });
    else toast("User created");
    reload();
  }, {}, "Create");

  box.querySelector("#csv").onclick = () => { const m = formModal("Import users from CSV", [
    { name: "file", label: "CSV file", type: "file", accept: ".csv,text/csv", required: true, full: true },
    { name: "dry_run", label: "Preview only", type: "checkbox", hint: "Check the file without creating users", default: true },
  ], async v => {
    const r = await api("/admin/users/import", { method: "POST", file: v.file, params: { dry_run: v.dry_run } });
    showResult(v.dry_run ? "CSV preview" : "CSV import result", r);
    if (!v.dry_run) reload();
  }, { dry_run: true }, "Upload", {
    intro: `Columns: <span class="mono">email, full_name, role, department, location, password</span>.
      Empty password → temporary one is generated. <a href="#" id="tpl">Download template</a>`,
  });
  m.el.querySelector("#tpl").onclick = e => {
    e.preventDefault();
    const text = "email,full_name,role,department,location,password\neka.beridze@vlab.ge,Eka Beridze,staff,Finance,Room 204 - Finance,\n";
    Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([text], { type: "text/csv" })), download: "users_template.csv" }).click();
  }; };

  box.querySelectorAll("[data-edit]").forEach(b => b.onclick = () => {
    const u = list.find(x => x.id === Number(b.dataset.edit));
    formModal(`Edit ${u.full_name}`, [
      { name: "full_name", label: "Full name", required: true },
      { name: "department_id", label: "Department", type: "select", options: opts(deps), int: true },
      { name: "location_id", label: "Location", type: "select", options: opts(locs), int: true },
    ], async v => { await api(`/admin/users/${u.id}`, { method: "PUT", body: v }); toast("Saved"); reload(); }, u);
  });
  box.querySelectorAll("[data-reset]").forEach(b => b.onclick = async () => {
    const u = list.find(x => x.id === Number(b.dataset.reset));
    if (!confirm(`Reset password of ${u.full_name}? Their open sessions end immediately.`)) return;
    try {
      const r = await api(`/admin/users/${u.id}/reset-password`, { method: "POST" });
      showResult("Password reset", { created: [{ ...r, temp_password: r.temp_password }], skipped: [], errors: [] });
      reload();
    } catch (e) { showError(e); }
  });
  box.querySelectorAll("[data-role]").forEach(s => s.onchange = async () => {
    try { await api(`/admin/users/${s.dataset.role}/role`, { method: "PATCH", body: { role: s.value } }); toast("Role changed — user must sign in again"); }
    catch (e) { showError(e); reload(); }
  });
  box.querySelectorAll("[data-status]").forEach(i => i.onchange = async () => {
    try { await api(`/admin/users/${i.dataset.status}/status`, { method: "PATCH", body: { is_active: i.checked } }); toast(i.checked ? "User activated" : "User blocked and signed out"); reload(); }
    catch (e) { showError(e); i.checked = !i.checked; }
  });
}

async function identityTab(box) {
  const s = await api("/admin/identity-sources");
  const l = s.ldap;
  const row = (k, v) => `<li><span class="muted">${k}</span><span class="mono">${esc(v ?? "—") || "—"}</span></li>`;
  const last = l.last_sync ? `${fmtDateTime(l.last_sync.at)} · created ${l.last_sync.created}, updated ${l.last_sync.updated}, deactivated ${l.last_sync.deactivated}, errors ${l.last_sync.errors}` : "never";
  box.innerHTML = `<div class="grid two-col">
    <div class="card"><h3>Local accounts ${pill("enabled", "green")}</h3><ul class="list">
      ${row("Users", s.local.users)}${row("Password policy", s.local.password_policy)}
      ${row("Self-registration", s.local.self_register ? "on" : "off")}${row("Hashing", "bcrypt")}</ul>
      <p class="muted small">Created manually (+ User) or by CSV import on the Users tab.</p></div>
    <div class="card"><h3>LDAP / Active Directory ${pill(l.enabled ? "enabled" : "disabled", l.enabled ? "green" : "gray")}</h3><ul class="list">
      ${row("Server", l.server)}${row("Base DN", l.base_dn)}${row("Bind DN", l.bind_dn)}${row("User filter", l.user_filter)}
      ${row("Admin group", l.admin_group)}${row("Manager group", l.manager_group)}${row("Default role", l.default_role)}
      ${row("Auto sync", l.sync_hours ? `every ${l.sync_hours} h` : "manual")}${row("Directory users", l.users)}${row("Last sync", last)}</ul>
      <div class="toolbar" style="margin-top:12px">
        <button class="btn" id="test" ${l.enabled ? "" : "disabled"}>Test connection</button>
        <button class="btn" id="preview" ${l.enabled ? "" : "disabled"}>Preview sync</button>
        <button class="btn primary" id="sync" ${l.enabled ? "" : "disabled"}>Sync now</button></div>
      <p class="muted small">Settings live in <span class="mono">backend/.env</span> (LDAP_*). Directory users sign in with their
        directory password; it is never stored here. Users removed from the directory are deactivated.</p></div></div>`;
  const run = async (dry) => {
    try { showResult(dry ? "LDAP sync preview" : "LDAP sync result", await api("/admin/ldap/sync", { method: "POST", params: { dry_run: dry } })); if (!dry) identityTab(box); }
    catch (e) { showError(e); }
  };
  box.querySelector("#test").onclick = async () => {
    try { const r = await api("/admin/ldap/test", { method: "POST" }); toast(`Connected to ${r.server}: ${r.users_found} users found`); }
    catch (e) { showError(e); }
  };
  box.querySelector("#preview").onclick = () => run(true);
  box.querySelector("#sync").onclick = () => run(false);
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
