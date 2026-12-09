// Stock (products): search, filter, CRUD, register movements, request items.
import { api, auth } from "../api.js";
import { t, tr } from "../i18n.js";
import { UNITS, UNIT_NAMES, badge, unitChoices, unitWord, esc, fmtDateTime, formModal, modal, money, opts, pager, showError, table, toast } from "../ui.js";

let state = { page: 1, search: "", category_id: "", low_stock: false };

export default async function products(view) {
  const [cats, suppliers, locations] = await Promise.all([
    api("/categories"),
    auth.isManager() ? api("/suppliers") : Promise.resolve([]),
    api("/locations"),
  ]);
  const catName = id => cats.find(c => c.id === id)?.name || "—";

  view.innerHTML = `
    <div class="toolbar">
      <input id="q" type="search" placeholder="${t("Search name or SKU…")}" value="${esc(state.search)}">
      <select id="cat"><option value="">${t("All categories")}</option>${cats.map(c => `<option value="${c.id}" ${String(c.id) === String(state.category_id) ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select>
      <label class="switch"><input type="checkbox" id="low" ${state.low_stock ? "checked" : ""}><span></span> ${t("Low stock only")}</label>
      <span class="spacer"></span>
      ${auth.isManager() ? `<button class="btn ghost" id="addCat">+ ${t("Category")}</button><button class="btn primary" id="add">+ ${t("Product")}</button>` : ""}
    </div>
    <div id="list"></div>`;

  const fields = [
    { name: "name", label: "Name", required: true, full: true },
    { name: "sku", label: "SKU (product code)", required: true },
    { name: "category_id", label: "Category", type: "select", options: opts(cats), required: true, int: true },
    { name: "unit", label: "Stock unit", type: "select", required: true, default: "pcs",
      options: UNITS.map(u => ({ value: u, label: UNIT_NAMES[u] })), hint: "Stock is counted in this unit (whole numbers)" },
    { name: "pack_unit", label: "Pack unit (optional)", type: "select",
      options: UNITS.map(u => ({ value: u, label: UNIT_NAMES[u] })), hint: "e.g. box — lets you receive / issue whole packs" },
    { name: "pack_size", label: "Units per pack", type: "number", min: 2, int: true, hint: "e.g. 10 → 1 box = 10 pcs" },
    { name: "price", label: "Price (₾)", type: "number", step: "0.01", min: 0 },
    { name: "reorder_level", label: "Reorder level (warning)", type: "number", default: 10, min: 0 },
    { name: "min_stock_level", label: "Minimum level (critical)", type: "number", default: 5, min: 0 },
    { name: "supplier_id", label: "Supplier", type: "select", options: opts(suppliers), int: true },
    { name: "location_id", label: "Storage location", type: "select", options: opts(locations), int: true },
    { name: "expiry_date", label: "Expiry date", type: "date" },
    { name: "warning_days", label: "Warn days before expiry", type: "number", default: 30, min: 0 },
    { name: "description", label: "Description", type: "textarea", full: true },
  ];

  const load = async () => {
    const data = await api("/products", { params: { ...state, low_stock: state.low_stock || "", page_size: 15 } });
    const box = view.querySelector("#list");
    box.innerHTML = table([
      { title: "SKU", render: p => `<span class="mono">${esc(p.sku)}</span>` },
      { title: "Name", render: p => `<b>${esc(p.name)}</b>` },
      { title: "Category", render: p => esc(catName(p.category_id)) },
      { title: "Stock", render: p => `<b>${p.current_stock}</b> ${esc(unitWord(p.unit))} ${badge(p.stock_status)}`
        + (p.pack_unit ? `<br><small class="muted">1 ${esc(unitWord(p.pack_unit))} = ${p.pack_size} ${esc(unitWord(p.unit))}</small>` : "") },
      { title: "Min", key: "min_stock_level" },
      { title: "Price", render: p => money(p.price) },
      { title: "", render: p => `<div class="actions">
          <button class="btn sm ghost" data-act="hist" data-id="${p.id}">${t("History")}</button>
          ${auth.isManager() ? `<button class="btn sm" data-act="move" data-id="${p.id}">⇅ ${t("Move")}</button>
             <button class="btn sm ghost" data-act="edit" data-id="${p.id}">${t("Edit")}</button>
             <button class="btn sm ghost" data-act="unit" data-id="${p.id}">${t("Change unit")}</button>` :
             `<button class="btn sm" data-act="req" data-id="${p.id}">${t("Request")}</button>`}
          ${auth.isAdmin() ? `<button class="btn sm danger" data-act="del" data-id="${p.id}">${t("Delete")}</button>` : ""}</div>` },
    ], data.items, "No products found");
    box.appendChild(pager(data, p => { state.page = p; load(); }));
    box.querySelectorAll("[data-act]").forEach(b => b.onclick = () => act(b.dataset.act, data.items.find(x => x.id === Number(b.dataset.id))));
  };

  const act = async (what, p, preset = {}) => {
    if (what === "edit") {
      // with stock on hand the unit is changed through "Change unit" (converts the stock)
      const editFields = fields.filter(f => f.name !== "sku").map(f => f.name === "unit" && p.current_stock > 0
        ? { ...f, options: [{ value: p.unit, label: UNIT_NAMES[p.unit] || p.unit }], hint: "Use “Change unit” to convert existing stock" } : f);
      formModal(t("Edit {name}", { name: p.name }), editFields, async v => {
        await api(`/products/${p.id}`, { method: "PUT", body: { ...v, is_active: true } }); toast("Product updated"); load();
      }, p);
    }
    if (what === "unit") {
      formModal(t("Change unit — {name}", { name: p.name }), [
        { name: "unit", label: t("New unit (now {u})", { u: unitWord(p.unit) }), type: "select", required: true,
          options: UNITS.filter(u => u !== p.unit).map(u => ({ value: u, label: UNIT_NAMES[u] })) },
        { name: "old_units", label: t("How many {u}…", { u: unitWord(p.unit) }), type: "number", required: true, default: 1, min: 1 },
        { name: "new_units", label: "…make how many of the new unit", type: "number", required: true, default: 1, min: 1 },
        { name: "reason", label: "Reason", full: true },
      ], async v => {
        const r = await api(`/products/${p.id}/unit`, { method: "POST", body: v });
        toast(t("Unit changed: {a} → {b} (logged in Movements)", { a: `${p.current_stock} ${unitWord(p.unit)}`, b: `${r.current_stock} ${unitWord(r.unit)}` }), "success", 6000); load();
      }, {}, "Convert", { intro: t("Example: 10 pcs make 1 box → enter 10 and 1. Stock ({s}), levels and price are recalculated; stock must become a whole number.", { s: `${p.current_stock} ${esc(unitWord(p.unit))}` }) });
    }
    if (what === "move") {
      formModal(t("Stock movement — {name} (now {s})", { name: p.name, s: `${p.current_stock} ${unitWord(p.unit)}` }), [
        { name: "movement_type", label: "Type", type: "select", required: true, options: [
          { value: "in", label: "IN — received" }, { value: "out", label: "OUT — issued" }, { value: "adjustment", label: "ADJUSTMENT — set exact count" }] },
        { name: "quantity", label: "Quantity", type: "number", required: true, min: 0 },
        { name: "unit", label: "Unit", type: "select", required: true, options: unitChoices(p) },
        { name: "reason", label: "Reason / comment", hint: "Required for adjustment" },
      ], async v => {
        const m = await api("/movements", { method: "POST", body: { ...v, product_id: p.id } });
        toast(t("Stock {a} → {b}", { a: m.previous_stock, b: `${m.new_stock} ${unitWord(p.unit)}` })); load();
        setTimeout(() => window.dispatchEvent(new Event("app:refresh-bell")), 800);
      }, { movement_type: "in", unit: p.unit, ...preset }, "Register");
    }
    if (what === "req") {
      formModal(t("Request {name}", { name: p.name }), [
        { name: "quantity", label: "Quantity", type: "number", required: true, default: 1, min: 1 },
        { name: "priority", label: "Priority", type: "select", required: true, options: ["normal", "low", "high"].map(x => ({ value: x, label: x })) },
        { name: "description", label: "Why do you need it?", type: "textarea", required: true },
      ], async v => { await api("/requests", { method: "POST", body: { ...v, type: "stock", product_id: p.id } }); toast("Request sent"); }, {}, "Send request");
    }
    if (what === "hist") {
      const h = await api(`/products/${p.id}/movements`, { params: { page_size: 50 } });
      modal(t("Movements — {name}", { name: p.name }), table([
        { title: "Date", render: m => fmtDateTime(m.created_at) },
        { title: "Type", render: m => badge(m.movement_type) },
        { title: "Qty", key: "quantity" },
        { title: "Stock", render: m => `${m.previous_stock} → <b>${m.new_stock}</b>` },
        { title: "Reason", render: m => esc(tr(m.reason || "")) },
      ], h.items, "No movements"), { wide: true });
    }
    if (what === "del" && confirm(t("Deactivate {name}?", { name: p.name }))) {
      try { await api(`/products/${p.id}`, { method: "DELETE" }); toast("Product deactivated"); load(); } catch (e) { showError(e); }
    }
  };

  let timer;
  view.querySelector("#q").oninput = e => { clearTimeout(timer); timer = setTimeout(() => { state.search = e.target.value; state.page = 1; load(); }, 300); };
  view.querySelector("#cat").onchange = e => { state.category_id = e.target.value; state.page = 1; load(); };
  view.querySelector("#low").onchange = e => { state.low_stock = e.target.checked; state.page = 1; load(); };
  view.querySelector("#add")?.addEventListener("click", () => formModal("New product", [...fields,
    { name: "initial_stock", label: "Initial stock", type: "number", default: 0, min: 0, hint: "Creates an IN movement" }],
    async v => {
      try { await api("/products", { method: "POST", body: v }); toast("Product created"); load(); }
      catch (e) {
        if (e.message !== "SKU already exists") throw e;
        // same product again = refill: offer an IN movement on the existing product instead of a duplicate
        const found = (await api("/products", { params: { search: v.sku, page_size: 20 } })).items.find(x => x.sku.toLowerCase() === String(v.sku).toLowerCase());
        if (!found || !confirm(t("SKU {sku} already exists ({name}, stock {s}). Refill this product instead?", { sku: found.sku, name: found.name, s: `${found.current_stock} ${unitWord(found.unit)}` }))) throw e;
        setTimeout(() => act("move", found, { quantity: v.initial_stock || "", reason: t("Refill") }), 0);
      }
    }));
  view.querySelector("#addCat")?.addEventListener("click", () => formModal("New category", [
    { name: "name", label: "Name", required: true },
    { name: "kind", label: "Kind", type: "select", required: true, options: [{ value: "consumable", label: "Consumable stock" }, { value: "asset", label: "Tracked asset" }] },
    { name: "description", label: "Description", type: "textarea" },
  ], async v => { await api("/categories", { method: "POST", body: v }); toast("Category created"); products(view); }));

  await load();
}
