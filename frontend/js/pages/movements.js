// Movement history (ledger) with filters.
import { api } from "../api.js";
import { badge, esc, fmtDateTime, pager, table } from "../ui.js";

let state = { page: 1, movement_type: "", date_from: "", date_to: "" };

export default async function movements(view) {
  const products = (await api("/products", { params: { page_size: 100, is_active: "" } })).items;
  const pName = id => products.find(p => p.id === id)?.name || `#${id}`;

  view.innerHTML = `
    <div class="toolbar">
      <select id="type"><option value="">All types</option>${["in", "out", "adjustment"].map(t => `<option ${state.movement_type === t ? "selected" : ""}>${t}</option>`).join("")}</select>
      <input type="date" id="from" value="${state.date_from}" aria-label="From date">
      <input type="date" id="to" value="${state.date_to}" aria-label="To date">
    </div><div id="list"></div>`;

  const load = async () => {
    const data = await api("/movements", { params: { ...state, page_size: 20 } });
    const box = view.querySelector("#list");
    box.innerHTML = table([
      { title: "#", key: "id" },
      { title: "Date", render: m => fmtDateTime(m.created_at) },
      { title: "Product", render: m => `<b>${esc(pName(m.product_id))}</b>` },
      { title: "Type", render: m => badge(m.movement_type) },
      { title: "Qty", key: "quantity" },
      { title: "Stock", render: m => `${m.previous_stock} → <b>${m.new_stock}</b>` },
      { title: "Reason", render: m => esc(m.reason || "—") },
      { title: "By (user id)", key: "performed_by" },
    ], data.items, "No movements");
    box.appendChild(pager(data, p => { state.page = p; load(); }));
  };
  const set = (k, v) => { state[k] = v; state.page = 1; load(); };
  view.querySelector("#type").onchange = e => set("movement_type", e.target.value);
  view.querySelector("#from").onchange = e => set("date_from", e.target.value);
  view.querySelector("#to").onchange = e => set("date_to", e.target.value);
  await load();
}
