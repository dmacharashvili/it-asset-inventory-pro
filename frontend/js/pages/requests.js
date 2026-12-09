// Requests: create (who for, what, how many, why), approve / reject / fulfil, take out stock.
import { api, auth } from "../api.js";
import { t } from "../i18n.js";
import { badge, esc, fmtDateTime, formModal, opts, pager, showError, table, toast } from "../ui.js";

let state = { page: 1, status: "" };

export default async function requests(view, args = []) {
  const mgr = auth.isManager();
  const [cats, products, users, myAssets] = await Promise.all([
    api("/categories"), api("/products", { params: { page_size: 100 } }).then(d => d.items),
    mgr ? api("/users/lookup") : Promise.resolve([]), api("/assets/my"),
  ]);
  const uname = id => id === auth.user.id ? t("Me") : (users.find(u => u.id === id)?.full_name || `#${id}`);

  view.innerHTML = `
    <div class="toolbar">
      <select id="st"><option value="">${t("All statuses")}</option>${["pending", "approved", "rejected", "fulfilled", "cancelled"].map(s =>
        `<option value="${s}" ${state.status === s ? "selected" : ""}>${t(s)}</option>`).join("")}</select>
      <span class="spacer"></span><button class="btn" id="new">+ ${t("New request")}</button>
      <button class="btn primary" id="buy">🛒 ${t("Request purchase")}</button>
    </div><div id="list"></div>`;

  const newRequest = () => formModal("New request", [
    { name: "type", label: "Request type", type: "select", required: true, options: [
      { value: "stock", label: "Stock item (from warehouse)" }, { value: "new_asset", label: "New asset (existing category)" },
      { value: "custom", label: "Custom asset (category not in list)" }, { value: "repair", label: "Repair my asset" },
      { value: "change", label: "Change / replace my asset" }] },
    { name: "priority", label: "Priority", type: "select", required: true, options: ["normal", "low", "high"].map(x => ({ value: x, label: x })) },
    ...(mgr ? [{ name: "requested_for", label: "For whom (default: me)", type: "select", options: opts(users, "full_name"), int: true }] : []),
    { name: "product_id", label: "Stock item (for stock requests)", type: "select", options: opts(products), int: true },
    { name: "category_id", label: "Category (for new asset)", type: "select", options: opts(cats), int: true },
    { name: "asset_id", label: "My asset (for repair / change)", type: "select", options: myAssets.map(a => ({ value: a.id, label: `${a.asset_tag} — ${a.name}` })), int: true },
    { name: "quantity", label: "Quantity", type: "number", required: true, default: 1, min: 1 },
    { name: "description", label: "Describe the need", type: "textarea", required: true, full: true,
      hint: "For a custom asset describe exactly what you need" },
  ], async v => { await api("/requests", { method: "POST", body: v }); toast("Request sent"); load(); }, {}, "Send request");

  const purchaseRequest = () => formModal("Request to purchase equipment", [
    { name: "title", label: "What should be bought?", required: true, full: true, hint: "e.g. Portable projector Epson EF-21" },
    { name: "category_id", label: "Category", type: "select", options: opts(cats), int: true },
    { name: "quantity", label: "Quantity", type: "number", required: true, default: 1, min: 1 },
    { name: "estimated_cost", label: "Estimated cost total (₾)", type: "number", step: "0.01", min: 0 },
    { name: "priority", label: "Priority", type: "select", required: true, options: ["normal", "low", "high"].map(x => ({ value: x, label: x })) },
    { name: "vendor", label: "Preferred vendor" },
    { name: "link", label: "Product link", hint: "https://…" },
    ...(mgr ? [{ name: "requested_for", label: "For whom (default: me)", type: "select", options: opts(users, "full_name"), int: true }] : []),
    { name: "description", label: "Why is it needed? (business justification)", type: "textarea", required: true, full: true },
  ], async v => {
    await api("/requests", { method: "POST", body: { ...v, type: "purchase", estimated_cost: v.estimated_cost === null ? null : String(v.estimated_cost) } });
    toast("Purchase request sent for approval"); load();
  }, {}, "Send purchase request");

  const load = async () => {
    const data = await api("/requests", { params: { ...state, page_size: 15 } });
    const box = view.querySelector("#list");
    box.innerHTML = table([
      { title: "#", key: "id" },
      { title: "Date", render: r => fmtDateTime(r.created_at) },
      { title: "Type", render: r => badge(r.type) },
      { title: "Requested by / for", render: r => `${esc(uname(r.requested_by))} → ${esc(uname(r.requested_for))}` },
      { title: "What", render: r => `${r.title ? `<b>${esc(r.title)}</b> × ${r.quantity}${r.estimated_cost ? ` · ₾${Number(r.estimated_cost).toFixed(2)}` : ""}<br>` : ""}${r.product_id ? `<b>${esc(products.find(p => p.id === r.product_id)?.name || "")}</b> × ${r.quantity}<br>` : ""}${esc(r.description)}${r.vendor ? `<br><small class="muted">${t("Vendor")}: ${esc(r.vendor)}</small>` : ""}${r.link && /^https?:\/\//.test(r.link) ? ` <a href="${esc(r.link)}" target="_blank" rel="noopener">${t("link")}</a>` : ""}` },
      { title: "Priority", render: r => badge(r.priority) },
      { title: "Status", render: r => badge(r.status) },
      { title: "", render: r => `<div class="actions">${actions(r)}</div>` },
    ], data.items, "No requests");
    box.appendChild(pager(data, p => { state.page = p; load(); }));
    box.querySelectorAll("[data-act]").forEach(b => b.onclick = () => act(b.dataset.act, data.items.find(x => x.id === Number(b.dataset.id))));
  };

  const actions = r => {
    const b = (act, text, cls = "") => `<button class="btn sm ${cls}" data-act="${act}" data-id="${r.id}">${t(text)}</button>`;
    let html = "";
    if (mgr && r.status === "pending") html += b("approve", "Approve") + b("reject", "Reject", "danger");
    if (mgr && r.status === "approved") html += b("fulfil", "Fulfil");
    if (!mgr && r.status === "approved" && r.type === "stock") html += b("take", "Take out");
    if (r.status === "pending" && r.requested_by === auth.user.id) html += b("cancel", "Cancel", "ghost");
    return html;
  };

  const act = async (what, r) => {
    try {
      if (what === "approve" || what === "reject") {
        formModal(t(what === "approve" ? "Approve request #{id}" : "Reject request #{id}", { id: r.id }), [{ name: "comment", label: "Comment" }],
          async v => { await api(`/requests/${r.id}/${what}`, { method: "POST", body: v }); toast(what === "approve" ? "Request approved" : "Request rejected"); load(); }, {}, what === "approve" ? "Approve" : "Reject");
      }
      if (what === "fulfil") {
        const needsAsset = ["new_asset", "custom", "purchase"].includes(r.type);
        const free = needsAsset ? (await api("/assets", { params: { status: "in_stock", page_size: 100 } })).items : [];
        formModal(t("Fulfil request #{id}", { id: r.id }), [
          ...(needsAsset ? [{ name: "asset_id", label: r.type === "purchase" ? "Bought unit to give (register it in Assets first)" : "Asset to give", type: "select", options: free.map(a => ({ value: a.id, label: `${a.asset_tag} — ${a.name}` })), int: true }] : []),
          { name: "comment", label: "Comment" },
        ], async v => { await api(`/requests/${r.id}/fulfil`, { method: "POST", body: v }); toast("Request fulfilled"); load(); }, {}, "Fulfil");
      }
      if (what === "take") {
        await api("/movements", { method: "POST", body: { product_id: r.product_id, movement_type: "out", quantity: r.quantity, request_id: r.id, reason: t("Request #{id}", { id: r.id }) } });
        toast("Stock taken out"); load();
      }
      if (what === "cancel" && confirm(t("Cancel this request?"))) {
        await api(`/requests/${r.id}/cancel`, { method: "POST" }); toast("Request cancelled"); load();
      }
    } catch (e) { showError(e); }
  };

  view.querySelector("#st").onchange = e => { state.status = e.target.value; state.page = 1; load(); };
  view.querySelector("#new").onclick = newRequest;
  view.querySelector("#buy").onclick = purchaseRequest;
  await load();
  if (args[0] === "new") newRequest();
  if (args[0] === "purchase") purchaseRequest();
}
