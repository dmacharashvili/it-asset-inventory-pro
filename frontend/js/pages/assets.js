// Assets: "Units" tab (every physical item) and "Summary" tab (how many of each model, by status).
// Every assign / return / transfer / status change is logged as a movement by the backend.
import { api, auth } from "../api.js";
import { t, tr } from "../i18n.js";
import { badge, esc, fmtDate, fmtDateTime, formModal, label, modal, money, opts, pager, table, toast } from "../ui.js";

let state = { page: 1, search: "", status: "", expiring_only: false, name: "" };
let tab = "units";
const STATUSES = ["in_stock", "assigned", "in_repair", "retired"];

export default async function assets(view) {
  const mgr = auth.isManager();
  const [cats, locations, departments, users, suppliers] = await Promise.all([
    api("/categories"), api("/locations"), api("/departments"),
    mgr ? api("/users/lookup") : Promise.resolve([]), mgr ? api("/suppliers") : Promise.resolve([]),
  ]);
  const ctx = { mgr, cats, locations, departments, users, suppliers };

  view.innerHTML = `${mgr ? `<div class="tabs"><button data-t="units">${t("Units")}</button><button data-t="summary">${t("Summary")}</button></div>` : ""}<div id="tab"></div>`;
  view.querySelectorAll(".tabs button").forEach(b => {
    b.classList.toggle("active", b.dataset.t === tab);
    b.onclick = () => { tab = b.dataset.t; assets(view); };
  });
  const box = view.querySelector("#tab");
  return mgr && tab === "summary" ? summaryTab(box, view) : unitsTab(box, ctx);
}

// ---------------------------------------------------------------- Summary
async function summaryTab(box, view) {
  const s = await api("/assets/summary");
  const tot = s.totals;
  box.innerHTML = `
    <div class="grid kpis">
      <div class="card kpi"><span class="num">${tot.total}</span><span class="lbl">${t("Units total")}</span></div>
      <div class="card kpi good"><span class="num">${tot.in_stock}</span><span class="lbl">${t("In stock (free)")}</span></div>
      <div class="card kpi"><span class="num">${tot.assigned}</span><span class="lbl">${t("Assigned")}</span></div>
      <div class="card kpi warn"><span class="num">${tot.in_repair}</span><span class="lbl">${t("In repair")}</span></div>
      <div class="card kpi"><span class="num">${tot.retired}</span><span class="lbl">${t("Retired")}</span></div>
    </div>` + table([
    { title: "Model", render: m => `<b>${esc(m.name)}</b>` },
    { title: "Category", render: m => esc(m.category) },
    { title: "Total", render: m => `<b>${m.total}</b>` },
    { title: "In stock", render: m => m.in_stock ? `<span class="badge green">${m.in_stock}</span>` : "0" },
    { title: "Assigned", key: "assigned" },
    { title: "In repair", key: "in_repair" },
    { title: "Retired", key: "retired" },
    { title: "", render: m => `<button class="btn sm ghost" data-model="${esc(m.name)}">${t("Show units")}</button>` },
  ], s.items, "No assets yet");
  box.querySelectorAll("[data-model]").forEach(b => b.onclick = () => {
    state = { ...state, page: 1, name: b.dataset.model, search: "" }; tab = "units"; assets(view);
  });
}

// ---------------------------------------------------------------- Units
async function unitsTab(box, { mgr, cats, locations, departments, users, suppliers }) {
  const assetCats = cats.filter(c => c.kind === "asset");
  const name = (list, id, key = "name") => list.find(x => x.id === id)?.[key] || "—";

  box.innerHTML = `
    <div class="toolbar">
      <input id="q" type="search" placeholder="${t("Search tag, name, serial…")}" value="${esc(state.search)}">
      <select id="st"><option value="">${t("All statuses")}</option>${STATUSES.map(s =>
        `<option value="${s}" ${state.status === s ? "selected" : ""}>${t(label(s))}</option>`).join("")}</select>
      <label class="switch"><input type="checkbox" id="exp" ${state.expiring_only ? "checked" : ""}><span></span> ${t("Expiring only")}</label>
      ${state.name ? `<button class="btn sm" id="clearModel">${t("Model")}: ${esc(state.name)} ✕</button>` : ""}
      <span class="spacer"></span>
      ${mgr ? `<button class="btn" id="reassign">⇄ ${t("Hand over all assets")}</button><button class="btn primary" id="add">+ ${t("Units")}</button>`
            : `<button class="btn" id="reqNew">${t("Request asset")}</button><button class="btn primary" id="reqBuy">${t("Request purchase")}</button>`}
    </div><div id="list"></div>`;

  const detailFields = [
    { name: "name", label: "Name / model", required: true, full: true },
    { name: "category_id", label: "Category", type: "select", options: opts(assetCats.length ? assetCats : cats), required: true, int: true },
    { name: "status", label: "Status", type: "select", required: true, options: STATUSES.map(s => ({ value: s, label: label(s) })) },
    { name: "location_id", label: "Location", type: "select", options: opts(locations), int: true },
    { name: "department_id", label: "Department", type: "select", options: opts(departments), int: true },
    { name: "supplier_id", label: "Supplier", type: "select", options: opts(suppliers), int: true },
    { name: "purchase_date", label: "Purchase date", type: "date" },
    { name: "purchase_price", label: "Price per unit (₾)", type: "number", step: "0.01", min: 0 },
    { name: "depreciation_months", label: "Depreciation (months)", type: "number", min: 1 },
    { name: "warranty_end", label: "Warranty end", type: "date" },
    { name: "expiry_date", label: "Expiry / end of life", type: "date" },
    { name: "warning_days", label: "Warn days before", type: "number", default: 30, min: 0 },
    { name: "notes", label: "Notes", type: "textarea", full: true },
  ];

  const load = async () => {
    const data = await api("/assets", { params: { ...state, expiring_only: state.expiring_only || "", page_size: 15 } });
    const list = box.querySelector("#list");
    list.innerHTML = table([
      { title: "Tag", render: a => `<span class="mono">${esc(a.asset_tag)}</span>` },
      { title: "Name", render: a => `<b>${esc(a.name)}</b><br><small class="muted">${esc(a.serial_number || "")}</small>` },
      { title: "Status", render: a => badge(a.status) },
      { title: "Owner", render: a => esc(mgr ? name(users, a.owner_id, "full_name") : (a.owner_id ? t("Me") : "—")) },
      { title: "Location", render: a => esc(name(locations, a.location_id)) },
      { title: "Warranty", render: a => `${fmtDate(a.warranty_end)} ${badge(a.expiry_status)}` },
      { title: "Value", render: a => money(a.current_value ?? a.purchase_price) },
      { title: "", render: a => `<div class="actions">
        <button class="btn sm ghost" data-act="hist" data-id="${a.id}">${t("History")}</button>
        ${mgr ? `<button class="btn sm primary" data-act="owner" data-id="${a.id}">👤 ${t(a.owner_id ? "Change owner" : "Assign")}</button>
          <button class="btn sm" data-act="move" data-id="${a.id}">⇄ ${t("Move")}</button>
          <button class="btn sm ghost" data-act="edit" data-id="${a.id}">${t("Edit")}</button>`
              : `<button class="btn sm" data-act="repair" data-id="${a.id}">${t("Repair / change")}</button>`}</div>` },
    ], data.items, mgr ? "No assets" : "No assets assigned to you");
    list.appendChild(pager(data, p => { state.page = p; load(); }));
    list.querySelectorAll("[data-act]").forEach(b => b.onclick = () => act(b.dataset.act, data.items.find(x => x.id === Number(b.dataset.id))));
  };

  const act = async (what, a) => {
    if (what === "edit") formModal(t("Edit {name}", { name: a.asset_tag }), [
      { name: "owner_id", label: "Owner", type: "select", options: opts(users, "full_name"), int: true, hint: "Empty = in stock (nobody)" },
      { name: "serial_number", label: "Serial number" }, ...detailFields,
    ], async v => {
      const { owner_id, ...details } = v;
      await api(`/assets/${a.id}`, { method: "PUT", body: details });
      if ((owner_id || null) !== (a.owner_id || null)) {   // owner switched in the edit form
        await api(`/assets/${a.id}/owner`, { method: "POST", body: { user_id: owner_id || null, move_to_user_location: false, note: "Changed in edit form" } });
      }
      toast("Saved — changes logged in Movements"); load();
    }, a);
    if (what === "owner") formModal(`${t(a.owner_id ? "Change owner" : "Assign")} — ${a.asset_tag} ${a.name}`, [
      { name: "user_id", label: "New owner", type: "select", int: true, hint: "Empty = take back to stock",
        options: users.filter(u => u.id !== a.owner_id).map(u => ({ value: u.id, label: `${u.full_name}${u.location_id ? " · " + name(locations, u.location_id) : ""}` })) },
      { name: "move_to_user_location", label: "Location", type: "checkbox", default: true, hint: "Move the asset to the new owner's location" },
      { name: "note", label: "Reason / note", full: true },
    ], async v => {
      const r = await api(`/assets/${a.id}/owner`, { method: "POST", body: { ...v, user_id: v.user_id || null } });
      toast(r.owner_id ? t("{tag} now belongs to {name}", { tag: a.asset_tag, name: name(users, r.owner_id, "full_name") }) : t("{tag} returned to stock", { tag: a.asset_tag }));
      load();
    }, {}, a.owner_id ? "Change owner" : "Assign", { intro: t("Current owner: <b>{name}</b>. The change is written to the movement log.", { name: esc(name(users, a.owner_id, "full_name")) }) });
    if (what === "move") formModal(t("Move {name}", { name: `${a.asset_tag} — ${a.name}` }), [
      { name: "user_id", label: t("Give to user (now: {v})", { v: name(users, a.owner_id, "full_name") }), type: "select", options: opts(users, "full_name"), int: true },
      { name: "clear_owner", label: "Return to stock", type: "checkbox", hint: "Remove current owner" },
      { name: "location_id", label: t("New location (now: {v})", { v: name(locations, a.location_id) }), type: "select", options: opts(locations), int: true },
      { name: "status", label: t("New status (now: {v})", { v: t(label(a.status)) }), type: "select", options: STATUSES.map(s => ({ value: s, label: label(s) })) },
      { name: "note", label: "Reason / note", full: true },
    ], async v => {
      await api(`/assets/${a.id}/transfer`, { method: "POST", body: v });
      toast("Moved — logged in Movements"); load();
    }, {}, "Move", { intro: "Fill only what changes. Every change is written to the movement log." });
    if (what === "repair") formModal(t("Request for {name}", { name: a.name }), [
      { name: "type", label: "Type", type: "select", required: true, options: [{ value: "repair", label: "Repair" }, { value: "change", label: "Change / replace" }] },
      { name: "priority", label: "Priority", type: "select", required: true, options: ["normal", "low", "high"].map(x => ({ value: x, label: x })) },
      { name: "description", label: "Describe the problem", type: "textarea", required: true },
    ], async v => { await api("/requests", { method: "POST", body: { ...v, asset_id: a.id } }); toast("Request sent"); }, {}, "Send");
    if (what === "hist") {
      const h = await api(`/assets/${a.id}/history`);
      modal(t("History — {name}", { name: a.asset_tag }), table([
        { title: "Date", render: x => fmtDateTime(x.created_at) },
        { title: "Movement", render: x => badge(x.movement_type) },
        { title: "User", render: x => `${esc(x.from_user_name || "—")} → ${esc(x.to_user_name || "—")}` },
        { title: "Location", render: x => `${esc(x.from_location_name || "—")} → ${esc(x.to_location_name || "—")}` },
        { title: "Status", render: x => x.to_status ? `${t(label(x.from_status || "—"))} → ${t(label(x.to_status))}` : "" },
        { title: "Note", render: x => esc(tr(x.reason || "")) },
        { title: "By", render: x => esc(x.performed_by_name || "") },
      ], h, "No movements"), { wide: true });
    }
  };

  let timer;
  box.querySelector("#q").oninput = e => { clearTimeout(timer); timer = setTimeout(() => { state.search = e.target.value; state.page = 1; load(); }, 300); };
  box.querySelector("#st").onchange = e => { state.status = e.target.value; state.page = 1; load(); };
  box.querySelector("#exp").onchange = e => { state.expiring_only = e.target.checked; state.page = 1; load(); };
  box.querySelector("#clearModel")?.addEventListener("click", () => { state.name = ""; state.page = 1; unitsTab(box, { mgr, cats, locations, departments, users, suppliers }); });
  box.querySelector("#reassign")?.addEventListener("click", () => formModal("Hand over all assets of a person", [
    { name: "from_user_id", label: "From (current owner)", type: "select", required: true, int: true, options: opts(users, "full_name") },
    { name: "to_user_id", label: "To (new owner)", type: "select", int: true, options: opts(users, "full_name"), hint: "Empty = everything back to stock" },
    { name: "location_id", label: "Return location (when back to stock)", type: "select", int: true, options: opts(locations) },
    { name: "note", label: "Reason", full: true, hint: "e.g. employee left, role change" },
  ], async v => {
    const moved = await api("/assets/reassign", { method: "POST", body: v });
    toast(t("{n} asset(s) handed over: {list}", { n: moved.length, list: moved.map(a => a.asset_tag).join(", ") }), "success", 6000); load();
  }, {}, "Hand over", { intro: "Every asset of the person moves in one step; each unit gets its own movement record." }));
  box.querySelector("#reqNew")?.addEventListener("click", () => location.hash = "#/requests/new");
  box.querySelector("#reqBuy")?.addEventListener("click", () => location.hash = "#/requests/purchase");
  box.querySelector("#add")?.addEventListener("click", () => formModal("Register new units", [
    { name: "quantity", label: "How many units", type: "number", required: true, default: 1, min: 1 },
    { name: "tag_prefix", label: "Tag prefix (auto numbers)", hint: "LAP → LAP-0013, LAP-0014 …", default: "LAP" },
    ...detailFields.filter(f => f.name !== "status"),
    { name: "serials", label: "Serial numbers (optional, one per line)", type: "textarea", full: true },
    { name: "owner_id", label: "Assign to user (only when quantity = 1)", type: "select", options: opts(users, "full_name"), int: true },
  ], async v => {
    const { serials, ...body } = v;
    body.serial_numbers = (serials || "").split(/\r?\n/).map(s => s.trim()).filter(Boolean);
    body.status = "in_stock";
    const created = await api("/assets", { method: "POST", body });
    toast(t("{n} unit(s) created: {list}", { n: created.length, list: created.map(a => a.asset_tag).join(", ") }), "success", 6000);
    load();
  }, { status: "in_stock" }, "Create units"));
  await load();
}
