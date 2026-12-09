// Locations tree (site > building > floor > room) and departments.
import { api, auth } from "../api.js";
import { t } from "../i18n.js";
import { badge, esc, formModal, opts, toast } from "../ui.js";

const ICON = { site: "🏢", building: "🏬", floor: "▤", room: "🚪", storage: "📦" };

export default async function locations(view) {
  const [tree, flat, deps] = await Promise.all([api("/locations/tree"), api("/locations"), api("/departments")]);
  const mgr = auth.isManager();

  const render = nodes => `<ul class="tree">${nodes.map(n => `<li>${ICON[n.type] || "•"} <b>${esc(n.name)}</b> ${badge(n.type)}
    ${n.address ? `<small class="muted">${esc(n.address)}</small>` : ""}
    ${n.latitude ? `<small class="muted mono"> ${n.latitude}, ${n.longitude}</small>` : ""}
    ${mgr ? `<button class="btn sm ghost" data-edit="${n.id}">${t("Edit")}</button>` : ""}
    ${n.children.length ? render(n.children) : ""}</li>`).join("")}</ul>`;

  view.innerHTML = `<div class="grid two-col">
    <div class="card"><h3>${t("Locations")}</h3>
      ${mgr ? `<div class="toolbar"><button class="btn primary sm" id="addLoc">+ ${t("Location")}</button></div>` : ""}
      ${tree.length ? render(tree).replace('class="tree"', 'class="tree root"') : `<p class='muted'>${t("No locations yet")}</p>`}
      <p class="muted small">${t("Latitude / longitude are stored for the future map view.")}</p></div>
    <div class="card"><h3>${t("Departments")}</h3>
      ${mgr ? `<div class="toolbar"><button class="btn primary sm" id="addDep">+ ${t("Department")}</button></div>` : ""}
      <ul class="list">${deps.map(d => `<li>${esc(d.name)}</li>`).join("") || `<li class='muted'>${t("None")}</li>`}</ul></div></div>`;

  const fields = [
    { name: "name", label: "Name", required: true },
    { name: "type", label: "Type", type: "select", required: true, options: Object.keys(ICON).map(x => ({ value: x, label: x })) },
    { name: "parent_id", label: "Inside (parent)", type: "select", options: opts(flat), int: true },
    { name: "address", label: "Address" },
    { name: "latitude", label: "Latitude", type: "number", step: "0.000001" },
    { name: "longitude", label: "Longitude", type: "number", step: "0.000001" },
  ];
  const reload = () => locations(view);
  view.querySelector("#addLoc")?.addEventListener("click", () => formModal("New location", fields,
    async v => { await api("/locations", { method: "POST", body: { ...v, is_active: true } }); toast("Location added"); reload(); }));
  view.querySelectorAll("[data-edit]").forEach(b => b.onclick = () => {
    const l = flat.find(x => x.id === Number(b.dataset.edit));
    formModal(t("Edit {name}", { name: l.name }), [...fields, { name: "is_active", label: "Active", type: "checkbox", default: true }],
      async v => { await api(`/locations/${l.id}`, { method: "PUT", body: v }); toast("Saved"); reload(); }, l);
  });
  view.querySelector("#addDep")?.addEventListener("click", () => formModal("New department", [{ name: "name", label: "Name", required: true }],
    async v => { await api("/departments", { method: "POST", body: { ...v, is_active: true } }); toast("Department added"); reload(); }));
}
