// Dashboard: KPI cards, low stock, expiring assets, activity chart.
import { api, auth } from "../api.js";
import { badge, esc, fmtDate, unitWord } from "../ui.js";
import { t } from "../i18n.js";

const kpi = (num, lbl, cls = "", href = "") =>
  `<a class="card kpi ${cls}" ${href ? `href="${href}"` : ""} style="color:inherit"><span class="num">${num}</span><span class="lbl">${t(lbl)}</span></a>`;

export default async function dashboard(view) {
  const [low, myAssets, reqs] = await Promise.all([
    api("/products/low-stock"), api("/assets/my"), api("/requests", { params: { page_size: 5 } }),
  ]);

  if (!auth.isManager()) {
    const expiring = myAssets.filter(a => a.expiry_status !== "ok");
    view.innerHTML = `
      <div class="grid kpis">
        ${kpi(myAssets.length, "My assets", "", "#/assets")}
        ${kpi(reqs.items.filter(r => r.status === "pending").length, "My pending requests", "warn", "#/requests")}
        ${kpi(expiring.length, "Expiring / expired", expiring.length ? "bad" : "good", "#/assets")}
      </div>
      <div class="grid two-col">
        <div class="card"><h3>${t("My assets")}</h3><ul class="list">${myAssets.map(a =>
          `<li><span><b>${esc(a.name)}</b><br><small class="mono muted">${esc(a.asset_tag)}</small></span>${badge(a.expiry_status)}</li>`).join("") || `<li class='muted'>${t("No assets assigned")}</li>`}</ul></div>
        <div class="card"><h3>${t("Recent requests")}</h3><ul class="list">${reqs.items.map(r =>
          `<li><span>#${r.id} ${esc(r.description.slice(0, 50))}</span>${badge(r.status)}</li>`).join("") || `<li class='muted'>${t("No requests yet")}</li>`}</ul>
          <a class="btn primary sm" href="#/requests">+ ${t("New request")}</a></div>
      </div>`;
    return;
  }

  const s = await api("/admin/stats");
  const expiring = (await api("/assets", { params: { expiring_only: true, page_size: 10 } })).items;
  const max = Math.max(1, ...s.movements_per_day.map(d => d.count));
  view.innerHTML = `
    <div class="grid kpis">
      ${kpi(s.total_products, "Stock items", "", "#/products")}
      ${kpi(s.total_assets, "IT assets", "", "#/assets")}
      ${kpi(s.low_stock, "Low stock", s.low_stock ? "bad" : "good", "#/products")}
      ${kpi(s.expiring_assets, "Expiring assets", s.expiring_assets ? "warn" : "good", "#/assets")}
      ${kpi(s.pending_requests, "Pending requests", s.pending_requests ? "warn" : "", "#/requests")}
      ${kpi(s.movements_today, t("Movements today · {n} this week", { n: s.movements_week }), "", "#/movements")}
    </div>
    <div class="grid two-col">
      <div class="card"><h3>${t("Low stock")}</h3><ul class="list">${low.map(p =>
        `<li><span><b>${esc(p.name)}</b><br><small class="mono muted">${esc(p.sku)}</small></span>
         <span>${p.current_stock} ${esc(unitWord(p.unit))} / ${t("min")} ${p.min_stock_level} ${badge(p.stock_status)}</span></li>`).join("") || `<li class='muted'>${t("All stock levels OK")}</li>`}</ul></div>
      <div class="card"><h3>${t("Expiring warranty / expiry")}</h3><ul class="list">${expiring.map(a =>
        `<li><span><b>${esc(a.name)}</b><br><small class="mono muted">${esc(a.asset_tag)}</small></span>
         <span>${fmtDate(a.warranty_end || a.expiry_date)} ${badge(a.expiry_status)}</span></li>`).join("") || `<li class='muted'>${t("Nothing expiring soon")}</li>`}</ul></div>
      <div class="card"><h3>${t("Movements, last 7 days")}</h3>
        <div class="bars">${s.movements_per_day.map(d =>
          `<div><span>${d.count}</span><i style="height:${(d.count / max) * 110}px"></i><span>${d.day.slice(5)}</span></div>`).join("") || `<span class='muted'>${t("No movements yet")}</span>`}</div></div>
      <div class="card"><h3>${t("Most moved (30 days)")}</h3><ul class="list">${s.top_products.map(x =>
        `<li><span>${esc(x.name)} <small class="mono muted">${esc(x.sku)}</small></span><b>${t("{m} moves · {q} units", { m: x.moves, q: x.quantity })}</b></li>`).join("") || `<li class='muted'>${t("No data")}</li>`}</ul></div>
    </div>`;
}
