// Tiny API client: adds JWT, refreshes it on 401, returns JSON or throws Error(detail).
import { API_BASE } from "./config.js";
import { lang } from "./i18n.js";

const store = sessionStorage;

export const auth = {
  get token() { return store.getItem("access_token"); },
  get user() { return JSON.parse(store.getItem("user") || "null"); },
  save(data) {
    store.setItem("access_token", data.access_token);
    store.setItem("refresh_token", data.refresh_token);
    store.setItem("user", JSON.stringify(data.user));
  },
  setUser(user) { store.setItem("user", JSON.stringify(user)); },
  logout(message) {
    const token = this.token;
    store.clear();
    if (message) store.setItem("login_message", message);
    // tell the server: all tokens of this user stop working (sign out everywhere)
    const go = () => { location.href = "index.html"; };
    if (token) fetch(`${API_BASE}/auth/logout`, { method: "POST", headers: { Authorization: `Bearer ${token}` } }).finally(go);
    else go();
  },
  clearLocal(message) { store.clear(); if (message) store.setItem("login_message", message); location.href = "index.html"; },
  isManager() { return ["manager", "admin"].includes(this.user?.role); },
  isAdmin() { return this.user?.role === "admin"; },
};

async function refresh() {
  const rt = store.getItem("refresh_token");
  if (!rt) return false;
  const r = await fetch(`${API_BASE}/auth/refresh`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: rt }),
  });
  if (!r.ok) return false;
  auth.save(await r.json());
  return true;
}

function errorText(body, status) {
  const d = body?.detail;
  if (Array.isArray(d)) return d.map(e => `${e.loc?.slice(-1)[0] ?? ""}: ${e.msg}`).join("; ");
  return d || `Request failed (${status})`;
}

export async function api(path, { method = "GET", body, params, form, file, retry = true } = {}) {
  let url = API_BASE + path;
  if (params) {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => { if (v !== "" && v !== null && v !== undefined) q.set(k, v); });
    if ([...q].length) url += "?" + q;
  }
  const headers = { "Accept-Language": lang() };
  if (auth.token) headers.Authorization = `Bearer ${auth.token}`;
  let payload;
  if (file) { payload = new FormData(); payload.append("file", file); }
  else if (form) { payload = new URLSearchParams(form); }
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }

  const r = await fetch(url, { method, headers, body: payload });
  if (r.status === 401 && retry && auth.token) {
    if (await refresh()) return api(path, { method, body, params, form, file, retry: false });
    auth.clearLocal("Your session has ended. Please sign in again.");
  }
  if (r.status === 204) return null;
  const data = await r.json().catch(() => null);
  if (r.status === 403 && data?.detail === "Password change required") {
    window.dispatchEvent(new Event("app:password-required"));
  }
  if (!r.ok) {
    const err = new Error(errorText(data, r.status));
    err.requestId = r.headers.get("X-Request-ID");
    throw err;
  }
  return data;
}
