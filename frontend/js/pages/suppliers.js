// Suppliers (with auto-reorder toggle + contracts) and purchase orders.
import { api } from "../api.js";
import { t } from "../i18n.js";
import { badge, esc, fmtDate, fmtDateTime, formModal, modal, opts, showError, table, toast } from "../ui.js";

let tab = "suppliers";

export default async function suppliers(view) {
  view.innerHTML = `<div class="tabs"><button data-t="suppliers">${t("Suppliers")}</button><button data-t="orders">${t("Purchase orders")}</button></div><div id="tab"></div>`;
  view.querySelectorAll(".tabs button").forEach(b => {
    b.classList.toggle("active", b.dataset.t === tab);
    b.onclick = () => { tab = b.dataset.t; suppliers(view); };
  });
  const box = view.querySelector("#tab");
  return tab === "suppliers" ? supplierTab(box) : ordersTab(box);
}

const supplierFields = [
  { name: "name", label: "Company name", required: true, full: true },
  { name: "contact_name", label: "Contact person" },
  { name: "email", label: "Email", type: "email" },
  { name: "phone", label: "Phone" },
  { name: "auto_reorder", label: "Auto-reorder", type: "checkbox", hint: "Ask supplier for invoice automatically when stock is critical" },
];

async function supplierTab(box) {
  const list = await api("/suppliers");
  box.innerHTML = `<div class="toolbar"><span class="muted small">${t("Toggle ON: when stock drops to the minimum level the supplier is asked for an invoice automatically. OFF: only stock managers are notified.")}</span>
    <span class="spacer"></span><button class="btn primary" id="add">+ ${t("Supplier")}</button></div>` +
    table([
      { title: "Name", render: s => `<b>${esc(s.name)}</b>` },
      { title: "Contact", render: s => `${esc(s.contact_name || "")}<br><small class="muted">${esc(s.email || "")} ${esc(s.phone || "")}</small>` },
      { title: "Auto-reorder", render: s => `<label class="switch"><input type="checkbox" data-toggle="${s.id}" ${s.auto_reorder ? "checked" : ""}><span></span></label>` },
      { title: "", render: s => `<div class="actions"><button class="btn sm ghost" data-edit="${s.id}">${t("Edit")}</button><button class="btn sm" data-con="${s.id}">${t("Contracts")}</button></div>` },
    ], list, "No suppliers yet");

  const reload = () => supplierTab(box);
  box.querySelector("#add").onclick = () => formModal("New supplier", supplierFields,
    async v => { await api("/suppliers", { method: "POST", body: v }); toast("Supplier added"); reload(); });
  box.querySelectorAll("[data-toggle]").forEach(i => i.onchange = async () => {
    try { await api(`/suppliers/${i.dataset.toggle}/auto-reorder`, { method: "PATCH", body: { auto_reorder: i.checked } });
      toast(i.checked ? "Auto-reorder ON" : "Auto-reorder OFF"); } catch (e) { showError(e); i.checked = !i.checked; }
  });
  box.querySelectorAll("[data-edit]").forEach(b => b.onclick = () => {
    const s = list.find(x => x.id === Number(b.dataset.edit));
    formModal(t("Edit {name}", { name: s.name }), supplierFields, async v => { await api(`/suppliers/${s.id}`, { method: "PUT", body: { ...v, is_active: true } }); toast("Saved"); reload(); }, s);
  });
  box.querySelectorAll("[data-con]").forEach(b => b.onclick = () => contracts(list.find(x => x.id === Number(b.dataset.con))));
}

async function contracts(s) {
  const rows = await api(`/suppliers/${s.id}/contracts`);
  const m = modal(t("Contracts — {name}", { name: s.name }), table([
    { title: "No.", key: "contract_no" },
    { title: "Start", render: c => fmtDate(c.start_date) },
    { title: "End", render: c => fmtDate(c.end_date) },
    { title: "Notes", render: c => esc(c.notes || "") },
  ], rows, "No contracts") + `<div class="form-actions"><button class="btn primary" id="addC">+ ${t("Contract")}</button></div>`, { wide: true });
  m.el.querySelector("#addC").onclick = () => {
    m.close();
    formModal("New contract", [
      { name: "contract_no", label: "Contract number", required: true },
      { name: "start_date", label: "Start date", type: "date" },
      { name: "end_date", label: "End date", type: "date" },
      { name: "warning_days", label: "Warn days before end", type: "number", default: 30 },
      { name: "file_url", label: "Document link" },
      { name: "notes", label: "Notes", type: "textarea" },
    ], async v => { await api(`/suppliers/${s.id}/contracts`, { method: "POST", body: v }); toast("Contract added"); contracts(s); });
  };
}

async function ordersTab(box) {
  const [orders, sups, products] = await Promise.all([
    api("/purchase-orders"), api("/suppliers"), api("/products", { params: { page_size: 100 } }).then(d => d.items),
  ]);
  const n = (l, id) => l.find(x => x.id === id)?.name || `#${id}`;
  box.innerHTML = `<div class="toolbar"><span class="spacer"></span><button class="btn primary" id="add">+ ${t("Replenishment order")}</button></div>` +
    table([
      { title: "PO", render: o => `<b>#${o.id}</b>` },
      { title: "Created", render: o => fmtDateTime(o.created_at) },
      { title: "Supplier", render: o => esc(n(sups, o.supplier_id)) },
      { title: "Product", render: o => esc(n(products, o.product_id)) },
      { title: "Qty", key: "quantity" },
      { title: "Status", render: o => badge(o.status) },
      { title: "Invoice", render: o => esc(o.invoice_no || "—") },
      { title: "", render: o => `<div class="actions">
        ${o.status === "draft" ? `<button class="btn sm" data-a="send" data-id="${o.id}">${t("Send to supplier")}</button>` : ""}
        ${["draft", "sent"].includes(o.status) ? `<button class="btn sm" data-a="receive" data-id="${o.id}">${t("Receive")}</button>
          <button class="btn sm danger" data-a="cancel" data-id="${o.id}">${t("Cancel")}</button>` : ""}</div>` },
    ], orders, "No purchase orders");

  const reload = () => ordersTab(box);
  box.querySelector("#add").onclick = () => formModal("Replenishment order", [
    { name: "supplier_id", label: "Supplier", type: "select", required: true, options: opts(sups), int: true },
    { name: "product_id", label: "Product", type: "select", required: true, options: products.map(p => ({ value: p.id, label: `${p.name} (${t("stock")} ${p.current_stock})` })), int: true },
    { name: "quantity", label: "Quantity", type: "number", required: true, min: 1 },
    { name: "note", label: "Note" },
  ], async v => { await api("/purchase-orders", { method: "POST", body: v }); toast("Draft order created"); reload(); });
  box.querySelectorAll("[data-a]").forEach(b => b.onclick = async () => {
    const id = b.dataset.id;
    try {
      if (b.dataset.a === "send") { await api(`/purchase-orders/${id}/send`, { method: "POST" }); toast("Sent to supplier"); reload(); }
      if (b.dataset.a === "cancel" && confirm(t("Cancel order?"))) { await api(`/purchase-orders/${id}/cancel`, { method: "POST" }); reload(); }
      if (b.dataset.a === "receive") formModal(t("Receive PO #{id}", { id }), [
        { name: "invoice_no", label: "Invoice number" },
        { name: "received_quantity", label: "Received quantity (empty = ordered)", type: "number", min: 1 },
      ], async v => { await api(`/purchase-orders/${id}/receive`, { method: "POST", body: v }); toast("Received — stock updated"); reload(); }, {}, "Receive");
    } catch (e) { showError(e); }
  });
}
