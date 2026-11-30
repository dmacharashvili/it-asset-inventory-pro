// Assets: list, create/edit, assign/return, history; staff can request repair/change.
import { api, auth } from "../api.js";
import { badge, esc, fmtDate, fmtDateTime, formModal, modal, money, opts, pager, table, toast } from "../ui.js";

let state = { page: 1, search: "", status: "", expiring_only: false };

export default async function assets(view) {
  const mgr = auth.isManager();
  const [cats, locations, departments, users, suppliers] = await Promise.all([
    api("/categories"), api("/locations"), api("/departments"),
    mgr ? api("/users/lookup") : Promise.resolve([]), mgr ? api("/suppliers") : Promise.resolve([]),
  ]);
  const assetCats = cats.filter(c => c.kind === "asset");
  const name = (list, id, key = "name") => list.find(x => x.id === id)?.[key] || "—";

  view.innerHTML = `
    <div class="toolbar">
      <input id="q" type="search" placeholder="Search tag, name, serial…" value="${esc(state.search)}">
      <select id="st"><option value="">All statuses</option>${["in_stock", "assigned", "in_repair", "retired"].map(s =>
        `<option value="${s}" ${state.status === s ? "selected" : ""}>${s.replace("_", " ")}</option>`).join("")}</select>
      <label class="switch"><input type="checkbox" id="exp" ${state.expiring_only ? "checked" : ""}><span></span> Expiring only</label>
      <span class="spacer"></span>
      ${mgr ? `<button class="btn primary" id="add">+ Asset</button>` : `<button class="btn primary" id="reqNew">+ Request new asset</button>`}
    </div><div id="list"></div>`;

  const fields = [
    { name: "name", label: "Name / model", required: true, full: true },
    { name: "asset_tag", label: "Asset tag", required: true },
    { name: "serial_number", label: "Serial number" },
    { name: "category_id", label: "Category", type: "select", options: opts(assetCats.length ? assetCats : cats), required: true, int: true },
    { name: "status", label: "Status", type: "select", required: true, options: ["in_stock", "assigned", "in_repair", "retired"].map(s => ({ value: s, label: s.replace("_", " ") })) },
    { name: "location_id", label: "Location", type: "select", options: opts(locations), int: true },
    { name: "department_id", label: "Department", type: "select", options: opts(departments), int: true },
    { name: "supplier_id", label: "Supplier", type: "select", options: opts(suppliers), int: true },
    { name: "purchase_date", label: "Purchase date", type: "date" },
    { name: "purchase_price", label: "Purchase price (₾)", type: "number", step: "0.01", min: 0 },
    { name: "depreciation_months", label: "Depreciation (months)", type: "number", min: 1 },
    { name: "warranty_end", label: "Warranty end", type: "date" },
    { name: "expiry_date", label: "Expiry / end of life", type: "date" },
    { name: "warning_days", label: "Warn days before", type: "number", default: 30, min: 0 },
    { name: "notes", label: "Notes", type: "textarea", full: true },
  ];

  const load = async () => {
    const data = await api("/assets", { params: { ...state, expiring_only: state.expiring_only || "", page_size: 15 } });
    const box = view.querySelector("#list");
    box.innerHTML = table([
      { title: "Tag", render: a => `<span class="mono">${esc(a.asset_tag)}</span>` },
      { title: "Name", render: a => `<b>${esc(a.name)}</b><br><small class="muted">${esc(a.serial_number || "")}</small>` },
      { title: "Status", render: a => badge(a.status) },
      { title: "Owner", render: a => esc(mgr ? name(users, a.owner_id, "full_name") : (a.owner_id ? "Me" : "—")) },
      { title: "Location", render: a => esc(name(locations, a.location_id)) },
      { title: "Warranty", render: a => `${fmtDate(a.warranty_end)} ${badge(a.expiry_status)}` },
      { title: "Value", render: a => money(a.current_value ?? a.purchase_price) },
      { title: "", render: a => `<div class="actions">
        <button class="btn sm ghost" data-act="hist" data-id="${a.id}">History</button>
        ${mgr ? `<button class="btn sm ghost" data-act="edit" data-id="${a.id}">Edit</button>
          ${a.owner_id ? `<button class="btn sm" data-act="return" data-id="${a.id}">Return</button>`
                       : `<button class="btn sm" data-act="assign" data-id="${a.id}">Assign</button>`}`
              : `<button class="btn sm" data-act="repair" data-id="${a.id}">Repair / change</button>`}</div>` },
    ], data.items, mgr ? "No assets" : "No assets assigned to you");
    box.appendChild(pager(data, p => { state.page = p; load(); }));
    box.querySelectorAll("[data-act]").forEach(b => b.onclick = () => act(b.dataset.act, data.items.find(x => x.id === Number(b.dataset.id))));
  };

  const act = async (what, a) => {
    if (what === "edit") formModal(`Edit ${a.asset_tag}`, fields.filter(f => f.name !== "asset_tag"),
      async v => { await api(`/assets/${a.id}`, { method: "PUT", body: v }); toast("Asset updated"); load(); }, a);
    if (what === "assign") formModal(`Assign ${a.name}`, [
      { name: "user_id", label: "User", type: "select", required: true, options: opts(users, "full_name"), int: true },
      { name: "location_id", label: "New location", type: "select", options: opts(locations), int: true },
      { name: "note", label: "Note" },
    ], async v => { await api(`/assets/${a.id}/assign`, { method: "POST", body: v }); toast("Asset assigned"); load(); }, {}, "Assign");
    if (what === "return") formModal(`Return ${a.name} to stock`, [
      { name: "location_id", label: "Return to location", type: "select", options: opts(locations), int: true },
      { name: "note", label: "Note / condition" },
    ], async v => { await api(`/assets/${a.id}/return`, { method: "POST", body: v }); toast("Asset returned"); load(); }, {}, "Return");
    if (what === "repair") formModal(`Request for ${a.name}`, [
      { name: "type", label: "Type", type: "select", required: true, options: [{ value: "repair", label: "Repair" }, { value: "change", label: "Change / replace" }] },
      { name: "priority", label: "Priority", type: "select", required: true, options: ["normal", "low", "high"].map(x => ({ value: x, label: x })) },
      { name: "description", label: "Describe the problem", type: "textarea", required: true },
    ], async v => { await api("/requests", { method: "POST", body: { ...v, asset_id: a.id } }); toast("Request sent"); }, {}, "Send");
    if (what === "hist") {
      const h = await api(`/assets/${a.id}/history`);
      modal(`History — ${a.asset_tag}`, table([
        { title: "Date", render: x => fmtDateTime(x.created_at) },
        { title: "Action", render: x => badge(x.action) },
        { title: "From → To user", render: x => `${esc(name(users, x.from_user_id, "full_name"))} → ${esc(name(users, x.to_user_id, "full_name"))}` },
        { title: "Location", render: x => esc(name(locations, x.to_location_id)) },
        { title: "Note", render: x => esc(x.note || "") },
      ], h), { wide: true });
    }
  };

  let t;
  view.querySelector("#q").oninput = e => { clearTimeout(t); t = setTimeout(() => { state.search = e.target.value; state.page = 1; load(); }, 300); };
  view.querySelector("#st").onchange = e => { state.status = e.target.value; state.page = 1; load(); };
  view.querySelector("#exp").onchange = e => { state.expiring_only = e.target.checked; state.page = 1; load(); };
  view.querySelector("#add")?.addEventListener("click", () => formModal("New asset", [...fields,
    { name: "owner_id", label: "Assign to user", type: "select", options: opts(users, "full_name"), int: true }],
    async v => { await api("/assets", { method: "POST", body: v }); toast("Asset created"); load(); }, { status: "in_stock" }));
  view.querySelector("#reqNew")?.addEventListener("click", () => location.hash = "#/requests/new");
  await load();
}
