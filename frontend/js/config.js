// Backend API base URL.
// Same server (FastAPI local run or Nginx on Ubuntu): keep "/api/v1".
// Frontend opened from another port (e.g. VS Code Live Server): use "http://localhost:8000/api/v1".
export const API_BASE = window.INVENTORY_API_BASE || "/api/v1";
export const ORG = { name: "vlab", full: "Virtual IT Laboratory", site: "vlab.ge" };
