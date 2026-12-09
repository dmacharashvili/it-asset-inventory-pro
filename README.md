# vlab InventoryPro — IT Asset & Stock Control

**vlab.ge · Virtual IT Laboratory** — exam project 2 · version **1.3**

| Folder | What |
| --- | --- |
| `backend/` | FastAPI REST API · PostgreSQL · SQLAlchemy 2.0 · Alembic · Pydantic v2 · JWT · LDAP (ldap3) · pytest |
| `frontend/` | Responsive web UI (HTML + CSS + vanilla JS, no build step) for PC, tablet and phone |
| `deploy/` | Ubuntu setup (Docker), auto-update from GitHub, Nginx config |
| `docker-compose.yml` | API + Nginx containers (PostgreSQL runs on the host) |

## Features

**Languages and help (v1.3)**
- Full **Georgian (ქართული)** and English UI: menu, pages, forms, buttons, statuses, toasts, server errors and notifications; dates as dd.mm.yyyy
- Switch with **🌐 KA / EN** in the top bar, on the sign-in page or in Profile; the choice is saved in the browser
- Translations live in `frontend/js/i18n.ka.js` (English text = key); `python3 tools/i18n_check.py` lists texts missing a translation
- In-app **❓ Guide** page (by role) with the correct processes: add stock vs refill, register asset units, assign / change owner / hand over, requests
- Same SKU again in **+ Product** offers to **refill** the existing product (IN movement) instead of failing
- **Users → 💻 Assets**: see one person's assets, change the owner of a unit or hand everything over

**Stock and assets**
- Stock items with `in` / `out` / `adjustment` movements in one DB transaction (row lock); units: pcs, box, pack, set, roll, ream, m
- Two thresholds: **reorder level** (warning) and **minimum level** (critical); low-stock alerts via `BackgroundTasks`
- Supplier **auto-reorder toggle**: ON → purchase order sent automatically; OFF → only stock managers notified
- Units from a fixed list (pcs, box, pack, set, pair, kit, roll, ream, m); optional **pack** (1 box = 10 pcs) so movements can be entered in packs and are converted to stock units
- **Change unit** with a conversion (10 pcs = 1 box): stock, levels and price are recalculated and the change is logged as a movement
- IT assets as individual **units** (tag, serial, owner, location, warranty, depreciation); register many units at once with automatic tags (`LAP-0013`, `LAP-0014` …)
- **Owner switching**: Change owner straight from one person to another (or back to stock), owner field in Edit, and **Hand over all assets** of a person in one step
- **Summary** tab: units per model — total / in stock / assigned / in repair / retired

**Movement log (v1.1)**
- One log for stock and assets. Asset assign, return, location transfer and status change are logged **automatically**
- Managers add movements, edit the comment (old value kept in audit log) and **reverse** a wrong stock movement

**Requests**
- Stock, new asset, custom asset, repair / change and **purchase requests** (what, quantity, estimated cost, vendor, link, justification)
- Approval workflow (multi-stage ready); fulfilling assigns the unit and logs the movement

**Users and security (v1.1)**
- Three ways to create users: **manually**, **CSV import** (with preview), **LDAP / Active Directory sync**
- Password policy: **9+ characters, uppercase, number, symbol**; bcrypt hashing; temporary passwords must be changed at first sign-in
- Sessions: 15-min access tokens, refresh rotation, **sign out on all devices**, tokens revoked on password / role / status change
- Account lockout after 5 wrong passwords, idle sign-out after 15 min, security headers, login audit log

## Run locally (Windows, VS Code)

Requirements: Python 3.12+, PostgreSQL 16/17 installed on Windows, Git.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env          # edit DATABASE_URL if needed
```

Create the databases once (psql or pgAdmin):

```sql
CREATE USER inventory WITH PASSWORD 'inventory';
CREATE DATABASE inventorypro_db OWNER inventory;
CREATE DATABASE inventorypro_test OWNER inventory;
```

```powershell
alembic upgrade head            # create / upgrade tables
python -m scripts.seed_demo     # admin + demo data (safe to run again)
uvicorn app.main:app --reload   # start
```

Open **http://localhost:8000** (web UI) and **http://localhost:8000/docs** (Swagger).

| Demo user | Password | Role |
| --- | --- | --- |
| admin@vlab.ge | Admin123! | Admin (Global Administrator) |
| manager@vlab.ge | Demo1234! | Manager (Stock Admin) — Nino Beridze, IT |
| staff@vlab.ge | Demo1234! | Staff (Asset Owner) — Giorgi Kapanadze, Finance |
| mariam.lomidze@vlab.ge, levan.tsiklauri@vlab.ge, ana.gelashvili@vlab.ge, ketevan.abashidze@vlab.ge, sandro.chkheidze@vlab.ge, tamar.japaridze@vlab.ge, irakli.mamaladze@vlab.ge, nika.gogoladze@vlab.ge | Demo1234! | Staff / Manager in HR, Sales, Operations (Batumi) |

Demo data: 11 users in 5 departments and 2 sites, 20 asset units (15 assigned, 5 free in IT Storage), 5 stock items, 3 open requests.

## Debug prints (live demo)

Set `DEBUG_PRINT=true` in `backend/.env` (or use the F5 launch config). Every business step is printed, e.g.:

```
[12:04:11] movement_service.create_movement -> stock calculated type='out' qty=8 previous=12 new=4
[12:04:15] movement_service.log_asset_movement -> asset movement logged tag='LAP-0002' type='assign' user='None->4'
```

Logs: `backend/logs/inventorypro.log`. Each response has an `X-Request-ID` header; the UI shows it on errors.

## Tests

```powershell
cd backend
pytest -v        # 70 tests: stock, assets, movements, security, CSV import, LDAP (mock server)
```

## Deploy to Ubuntu Server with Docker

PostgreSQL runs on the host; the API and Nginx run in Docker. Code is bind-mounted, so a `git pull` is live at once.

```bash
# fresh server
curl -O https://raw.githubusercontent.com/dmacharashvili/it-asset-inventory-pro/main/deploy/setup_server.sh
sudo bash setup_server.sh

# upgrade a v1.0 server (systemd) to v1.1 (Docker) - keeps database and .env
sudo -u inventorypro git -C /opt/inventorypro pull
sudo bash /opt/inventorypro/deploy/setup_server.sh
```

After setup the server checks GitHub **every 2 minutes** and applies new commits by itself
(`inventorypro-update.timer`). Update immediately: `sudo inventorypro-update`.

| Task | Command (on the server, in /opt/inventorypro) |
| --- | --- |
| Status | `docker compose ps` |
| Live logs | `docker compose logs -f api` |
| Demo data | `docker compose exec api python -m scripts.seed_demo` |
| Debug prints on | set `DEBUG_PRINT=true` in `backend/.env`, then `docker compose up -d --force-recreate api` |
| Auto-update log | `journalctl -u inventorypro-update -n 50` |
| Stop auto-update | `sudo systemctl disable --now inventorypro-update.timer` |

## Project structure

```
backend/app/
  main.py            app, middleware (request log + security headers), routers
  config.py          settings from .env (incl. session security + LDAP)
  core/              security (JWT, token revocation, roles), passwords (policy), pagination
  models/            SQLAlchemy tables
  schemas/           Pydantic request / response models
  services/          movements, notifications, expiry, audit, ldap_service, user_import_service
  routers/           auth, users, products, movements, assets, requests, suppliers, locations, admin
backend/alembic/     migrations (0001 initial, 0002 v1.1, 0003 v1.2 pack units)
backend/scripts/     create_admin.py, seed_demo.py
backend/tests/       pytest
backend/Dockerfile   API image · docker-entrypoint.sh (wait for DB, migrate, start)
frontend/            index.html (login), app.html, css/, js/, img/logo.svg
deploy/              setup_server.sh, deploy.sh (update), docker/nginx.conf, systemd/ (auto-update timer)
```
