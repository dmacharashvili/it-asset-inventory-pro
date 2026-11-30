// Requests: create (who for, what, how many, why), approve / reject / fulfil, take out stock.
import { api, auth } from "../api.js";
import { badge, esc, fmtDateTime, formModal, opts, pager, showError, table, toast } from "../ui.js";

let state = { page: 1, status: "" };

export default async function requests(view, args = []) {
  const mgr = auth.isManager();
  const [cats, products, users, myAssets] = await Promise.all([
    api("/categories"), api("/products", { params: { page_size: 100 } }).then(d => d.items),
    mgr ? api("/users/lookup") : Promise.resolve([]), api("/assets/my"),
  ]);
  const uname = id => id === auth.user.id ? "Me" : (users.find(u => u.id === id)?.full_name || `#${id}`);

  view.innerHTML = `
    <div class="toolbar">
      <select id="st"><option value="">All statuses</option>${["pending", "approved", "rejected", "fulfilled", "cancelled"].map(s =>
        `<option ${state.status === s ? "selected" : ""}>${s}</option>`).join("")}</select>
      <span class="spacer"></span><button class="btn primary" id="new">+ New request</button>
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

  const load = async () => {
    const data = await api("/requests", { params: { ...state, page_size: 15 } });
    const box = view.querySelector("#list");
    box.innerHTML = table([
      { title: "#", key: "id" },
      { title: "Date", render: r => fmtDateTime(r.created_at) },
      { title: "Type", render: r => badge(r.type) },
      { title: "Requested by / for", render: r => `${esc(uname(r.requested_by))} → ${esc(uname(r.requested_for))}` },
      { title: "What", render: r => `${r.product_id ? `<b>${esc(products.find(p => p.id === r.product_id)?.name || "")}</b> × ${r.quantity}<br>` : ""}${esc(r.description)}` },
      { title: "Priority", render: r => badge(r.priority) },
      { title: "Status", render: r => badge(r.status) },
      { title: "", render: r => `<div class="actions">${actions(r)}</div>` },
    ], data.items, "No requests");
    box.appendChild(pager(data, p => { state.page = p; load(); }));
    box.querySelectorAll("[data-act]").forEach(b => b.onclick = () => act(b.dataset.act, data.items.find(x => x.id === Number(b.dataset.id))));
  };

  const actions = r => {
    const b = (act, text, cls = "") => `<button class="btn sm ${cls}" data-act="${act}" data-id="${r.id}">${text}</button>`;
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
        formModal(`${what === "approve" ? "Approve" : "Reject"} request #${r.id}`, [{ name: "comment", label: "Comment" }],
          async v => { await api(`/requests/${r.id}/${what}`, { method: "POST", body: v }); toast(`Request ${what}d`); load(); }, {}, what === "approve" ? "Approve" : "Reject");
      }
      if (what === "fulfil") {
        const needsAsset = ["new_asset", "custom"].includes(r.type);
        const free = needsAsset ? (await api("/assets", { params: { status: "in_stock", page_size: 100 } })).items : [];
        formModal(`Fulfil request #${r.id}`, [
          ...(needsAsset ? [{ name: "asset_id", label: "Asset to give", type: "select", options: free.map(a => ({ value: a.id, label: `${a.asset_tag} — ${a.name}` })), int: true }] : []),
          { name: "comment", label: "Comment" },
        ], async v => { await api(`/requests/${r.id}/fulfil`, { method: "POST", body: v }); toast("Request fulfilled"); load(); }, {}, "Fulfil");
      }
      if (what === "take") {
        await api("/movements", { method: "POST", body: { product_id: r.product_id, movement_type: "out", quantity: r.quantity, request_id: r.id, reason: `Request #${r.id}` } });
        toast("Stock taken out"); load();
      }
      if (what === "cancel" && confirm("Cancel this request?")) {
        await api(`/requests/${r.id}/cancel`, { method: "POST" }); toast("Request cancelled"); load();
      }
    } catch (e) { showError(e); }
  };

  view.querySelector("#st").onchange = e => { state.status = e.target.value; state.page = 1; load(); };
  view.querySelector("#new").onclick = newRequest;
  await load();
  if (args[0] === "new") newRequest();
}
