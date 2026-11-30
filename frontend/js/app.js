// App shell: hash router, role-based menu, notification bell, theme.
import { api, auth } from "./api.js";
import { $, esc, fmtDateTime, showError } from "./ui.js";
import dashboard from "./pages/dashboard.js";
import products from "./pages/products.js";
import movements from "./pages/movements.js";
import assets from "./pages/assets.js";
import requests from "./pages/requests.js";
import suppliers from "./pages/suppliers.js";
import locations from "./pages/locations.js";
import users from "./pages/users.js";
import profile from "./pages/profile.js";

if (!auth.token) location.href = "index.html";

// route: [title, icon, page, minimum role, show in mobile bottom bar]
const ROUTES = {
  dashboard: ["Dashboard", "▦", dashboard, "staff", true],
  assets: ["Assets", "💻", assets, "staff", true],
  products: ["Stock", "📦", products, "staff", true],
  requests: ["Requests", "📝", requests, "staff", true],
  movements: ["Movements", "⇅", movements, "staff", false],
  suppliers: ["Suppliers", "🚚", suppliers, "manager", false],
  locations: ["Locations", "📍", locations, "staff", false],
  users: ["Users", "👥", users, "admin", false],
  profile: ["Profile", "👤", profile, "staff", true],
};
const LEVEL = { staff: 1, manager: 2, admin: 3 };
const allowed = r => LEVEL[auth.user?.role] >= LEVEL[ROUTES[r][3]];

function renderNav() {
  const links = Object.entries(ROUTES).filter(([k]) => allowed(k) && k !== "profile");
  $("#nav").innerHTML = links.map(([k, [t, i]]) => `<a href="#/${k}" data-r="${k}"><span class="ico">${i}</span>${t}</a>`).join("");
  $("#bottomNav").innerHTML = Object.entries(ROUTES).filter(([k, r]) => allowed(k) && r[4])
    .map(([k, [t, i]]) => `<a href="#/${k}" data-r="${k}"><span class="ico">${i}</span>${t}</a>`).join("");
  const u = auth.user;
  $("#userChip").innerHTML = `<span class="avatar">${esc(u.full_name.split(" ").map(p => p[0]).join("").slice(0, 2))}</span>
    <span class="uname">${esc(u.full_name)}</span>`;
}

async function route() {
  const [name, ...args] = (location.hash.replace(/^#\/?/, "") || "dashboard").split("/");
  const key = ROUTES[name] && allowed(name) ? name : "dashboard";
  const [title, , page] = ROUTES[key];
  document.title = `${title} · vlab InventoryPro`;
  $("#pageTitle").textContent = title;
  document.querySelectorAll("[data-r]").forEach(a => a.classList.toggle("active", a.dataset.r === key));
  $("#sidebar").classList.remove("open");
  const view = $("#view");
  view.innerHTML = `<div class="muted">Loading…</div>`;
  try { await page(view, args); } catch (e) { view.innerHTML = `<div class="empty">Could not load: ${esc(e.message)}</div>`; showError(e); }
  view.focus();
}

// ---------- bell ----------
async function loadBell() {
  try {
    const list = await api("/notifications");
    const unread = list.filter(n => !n.is_read).length;
    const c = $("#bellCount");
    c.textContent = unread; c.classList.toggle("hidden", !unread);
    $("#bellPanel").innerHTML = `<header><b>Notifications</b><button class="btn ghost sm" id="readAll">Mark all read</button></header>` +
      (list.length ? list.map(n => `<div class="note ${n.is_read ? "" : "unread"}" data-id="${n.id}" data-link="${esc(n.link || "")}">
        <b>${esc(n.title)}</b><p>${esc(n.message)}</p><small class="muted">${fmtDateTime(n.created_at)}</small></div>`).join("")
        : `<div class="empty">No notifications</div>`);
    $("#readAll").onclick = async () => { await api("/notifications/read-all", { method: "PATCH" }); loadBell(); };
    document.querySelectorAll(".note").forEach(el => el.onclick = async () => {
      await api(`/notifications/${el.dataset.id}/read`, { method: "PATCH" });
      if (el.dataset.link) location.hash = el.dataset.link.replace(/^#/, "");
      $("#bellPanel").classList.add("hidden"); loadBell();
    });
  } catch { /* ignore bell errors */ }
}

$("#bellBtn").onclick = e => { e.stopPropagation(); $("#bellPanel").classList.toggle("hidden"); };
document.addEventListener("click", e => { if (!e.target.closest(".bell-wrap")) $("#bellPanel").classList.add("hidden"); });
$("#menuBtn").onclick = () => $("#sidebar").classList.toggle("open");
$("#logoutBtn").onclick = () => auth.logout();
$("#themeBtn").onclick = () => {
  const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = t; localStorage.setItem("theme", t);
};

window.addEventListener("hashchange", route);
window.addEventListener("app:refresh-bell", loadBell);

(async () => {
  try { auth.setUser(await api("/auth/me")); } catch { return auth.logout(); }
  renderNav();
  route();
  loadBell();
  setInterval(loadBell, 60000);
})();
