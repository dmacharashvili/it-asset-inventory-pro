// Movements: one log for stock (in / out / adjustment) and assets (created / assign / return / transfer / status).
// Managers can add a movement, edit its comment, or reverse a wrong stock movement.
import { api, auth } from "../api.js";
import { badge, esc, fmtDateTime, formModal, label, opts, pager, showError, table, toast } from "../ui.js";

let state = { page: 1, kind: "", movement_type: "", date_from: "", date_to: "" };
const TYPES = { stock: ["in", "out", "adjustment"], asset: ["created", "assign", "return", "transfer", "status"] };

function change(m) {
  if (m.kind === "stock") return `${m.previous_stock} → <b>${m.new_stock}</b>`;
  const parts = [];
  if (m.from_user_name || m.to_user_name) parts.push(`👤 ${esc(m.from_user_name || "—")} → ${esc(m.to_user_name || "—")}`);
  if (m.from_location_name || m.to_location_name)
    if (m.from_location_name !== m.to_location_name) parts.push(`📍 ${esc(m.from_location_name || "—")} → ${esc(m.to_location_name || "—")}`);
  if (m.to_status && m.from_status !== m.to_status) parts.push(`${label(m.from_status || "—")} → ${label(m.to_status)}`);
  return parts.join("<br>") || "—";
}

export default async function movements(view) {
  const mgr = auth.isManager();
  view.innerHTML = `
    <div class="toolbar">
      <select id="kind"><option value="">Stock + assets</option><option value="stock" ${state.kind === "stock" ? "selected" : ""}>Stock only</option>
        <option value="asset" ${state.kind === "asset" ? "selected" : ""}>Assets only</option></select>
      <select id="type"><option value="">All types</option>${[...TYPES.stock, ...TYPES.asset].map(t =>
        `<option ${state.movement_type === t ? "selected" : ""}>${t}</option>`).join("")}</select>
      <input type="date" id="from" value="${state.date_from}" aria-label="From date">
      <input type="date" id="to" value="${state.date_to}" aria-label="To date">
      <span class="spacer"></span>
      ${mgr ? `<button class="btn primary" id="add">+ Movement</button>` : ""}
    </div><div id="list"></div>`;

  const load = async () => {
    const data = await api("/movements", { params: { ...state, page_size: 20 } });
    const box = view.querySelector("#list");
    box.innerHTML = table([
      { title: "#", key: "id" },
      { title: "Date", render: m => fmtDateTime(m.created_at) },
      { title: "Item", render: m => `<b>${esc(m.item_label)}</b>` },
      { title: "Type", render: m => badge(m.movement_type) + (m.reverses_id ? ` <small class="muted">reverses #${m.reverses_id}</small>` : "") },
      { title: "Qty", key: "quantity" },
      { title: "Change", render: change },
      { title: "Reason", render: m => esc(m.reason || "—") + (m.edited_at ? ` <small class="muted">(edited)</small>` : "") },
      { title: "By", render: m => esc(m.performed_by_name || "") },
      ...(mgr ? [{ title: "", render: m => `<div class="actions">
        <button class="btn sm ghost" data-act="edit" data-id="${m.id}">Edit</button>
        ${m.kind === "stock" && !m.reverses_id && !(m.reason || "").startsWith("Unit changed") ? `<button class="btn sm danger" data-act="rev" data-id="${m.id}">Reverse</button>` : ""}</div>` }] : []),
    ], data.items, "No movements");
    box.appendChild(pager(data, p => { state.page = p; load(); }));
    box.querySelectorAll("[data-act]").forEach(b => b.onclick = () => act(b.dataset.act, data.items.find(x => x.id === Number(b.dataset.id))));
  };

  const act = (what, m) => {
    if (what === "edit") formModal(`Edit movement #${m.id}`, [
      { name: "reason", label: "Reason / comment", required: true, full: true },
    ], async v => { await api(`/movements/${m.id}`, { method: "PATCH", body: v }); toast("Comment updated (old value kept in audit log)"); load(); },
    m, "Save", { intro: "Quantities can't be edited; use Reverse to correct a wrong stock movement." });
    if (what === "rev") formModal(`Reverse movement #${m.id}`, [
      { name: "reason", label: "Why is it reversed?", full: true },
    ], async v => {
      const r = await api(`/movements/${m.id}/reverse`, { method: "POST", body: v });
      toast(`Reversed — new movement #${r.id}, stock ${r.previous_stock} → ${r.new_stock}`); load();
    }, {}, "Reverse", { intro: `Creates the opposite movement for ${esc(m.item_label)}. History stays complete.` });
  };

  const add = async () => {
    const [products, assetsPage, users, locations] = await Promise.all([
      api("/products", { params: { page_size: 100 } }).then(d => d.items),
      api("/assets", { params: { page_size: 100 } }), api("/users/lookup"), api("/locations"),
    ]);
    const choice = formModal("New movement", [
      { name: "kind", label: "What moves?", type: "select", required: true,
        options: [{ value: "stock", label: "Stock item (quantity)" }, { value: "asset", label: "Asset unit (user / location / status)" }] },
    ], async v => {
      if (v.kind === "stock") formModal("Stock movement", [
        { name: "product_id", label: "Product", type: "select", required: true, int: true,
          options: products.map(p => ({ value: p.id, label: `${p.name} (stock ${p.current_stock} ${p.unit})` })) },
        { name: "movement_type", label: "Type", type: "select", required: true, options: [
          { value: "in", label: "IN — received" }, { value: "out", label: "OUT — issued" }, { value: "adjustment", label: "ADJUSTMENT — set exact count" }] },
        { name: "quantity", label: "Quantity", type: "number", required: true, min: 0 },
        { name: "unit", label: "Unit", type: "select", hint: "Stock unit, or the product's pack (e.g. box)",
          options: [...new Set(products.flatMap(p => [p.unit, p.pack_unit].filter(Boolean)))].map(u => ({ value: u, label: u })) },
        { name: "reason", label: "Reason", hint: "Required for adjustment", full: true },
      ], async b => { const r = await api("/movements", { method: "POST", body: b }); toast(`Stock ${r.previous_stock} → ${r.new_stock}`); load(); }, {}, "Register");
      else formModal("Asset movement", [
        { name: "asset_id", label: "Asset", type: "select", required: true, int: true,
          options: assetsPage.items.map(a => ({ value: a.id, label: `${a.asset_tag} — ${a.name} (${label(a.status)})` })) },
        { name: "user_id", label: "Give to user", type: "select", options: opts(users, "full_name"), int: true },
        { name: "clear_owner", label: "Return to stock", type: "checkbox", hint: "Remove current owner" },
        { name: "location_id", label: "New location", type: "select", options: opts(locations), int: true },
        { name: "status", label: "New status", type: "select", options: ["in_stock", "assigned", "in_repair", "retired"].map(s => ({ value: s, label: label(s) })) },
        { name: "note", label: "Reason / note", full: true },
      ], async b => {
        const { asset_id, ...body } = b;
        await api(`/assets/${asset_id}/transfer`, { method: "POST", body }); toast("Asset moved — logged"); load();
      }, {}, "Move");
    }, {}, "Next");
    return choice;
  };

  const set = (k, v) => { state[k] = v; state.page = 1; load(); };
  view.querySelector("#kind").onchange = e => set("kind", e.target.value);
  view.querySelector("#type").onchange = e => set("movement_type", e.target.value);
  view.querySelector("#from").onchange = e => set("date_from", e.target.value);
  view.querySelector("#to").onchange = e => set("date_to", e.target.value);
  view.querySelector("#add")?.addEventListener("click", () => add().catch(showError));
  await load();
}
