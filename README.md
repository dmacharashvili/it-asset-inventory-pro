# vlab InventoryPro — IT Asset & Stock Control

**vlab.ge · Virtual IT Laboratory** — exam project 2.

| Folder | What |
| --- | --- |
| `backend/` | FastAPI REST API · PostgreSQL · SQLAlchemy 2.0 · Alembic · Pydantic v2 · JWT · pytest |
| `frontend/` | Responsive web UI (HTML + CSS + vanilla JS, no build step) for PC, tablet and phone |
| `deploy/` | Ubuntu server setup, deploy script, Nginx + systemd config |

## Features

- Stock items (consumables) with `in` / `out` / `adjustment` movements in one DB transaction (row lock)
- Two thresholds: **reorder level** (warning) and **minimum level** (critical)
- Low-stock alerts via FastAPI `BackgroundTasks` (terminal print + log file + in-app bell)
- Supplier **auto-reorder toggle**: ON → purchase order sent to supplier automatically; OFF → only stock managers notified
- IT assets with serial no., owner, location, warranty, expiry, depreciation and history
- Locations tree (site → building → floor → room) with lat/lng for a future map, departments
- Requests (stock / new asset / custom / repair / change) with approval (multi-stage ready)
- Purchase orders: replenishment form → send to supplier → receive (auto `in` movement)
- Expiry / warranty / contract warnings with configurable warning days (daily check)
- Roles: **Staff** (Asset Owner) · **Manager** (Stock Admin) · **Admin** (Global Administrator)
- Logging with request IDs, switchable debug prints, audit log

## Run locally (Windows, VS Code / Cursor)

Requirements: Python 3.12+, PostgreSQL 16 (installed, or `docker compose up -d`), Git.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env          # edit DATABASE_URL if needed
```

Create the databases (skip if you use docker compose):

```sql
CREATE USER inventory WITH PASSWORD 'inventory';
CREATE DATABASE inventorypro_db OWNER inventory;
CREATE DATABASE inventorypro_test OWNER inventory;
```

```powershell
alembic upgrade head            # create tables
python -m scripts.seed_demo     # admin + demo data
uvicorn app.main:app --reload   # start
```

Open **http://localhost:8000** (web UI) and **http://localhost:8000/docs** (Swagger).

| Demo user | Password | Role |
| --- | --- | --- |
| admin@vlab.ge | Admin123! | Admin |
| manager@vlab.ge | Demo1234! | Manager |
| staff@vlab.ge | Demo1234! | Staff |

In VS Code you can also press **F5** → "Backend: FastAPI (debug print ON)", or run the tasks in *Terminal → Run Task*.

## Debug prints (live demo)

Set `DEBUG_PRINT=true` in `backend/.env` (or use the F5 launch config). Every business step is printed:

```
[12:04:11] >>> movement_service.create_movement({})
[12:04:11] movement_service.create_movement -> product locked product_id=3 found=True
[12:04:11] movement_service.create_movement -> stock calculated type='out' qty=8 previous=12 new=4
[12:04:11] movement_service.create_movement -> transaction committed movement_id=17
============================================================
⚠ Low stock alert!
...
```

Logs: `backend/logs/inventorypro.log`. Each response has an `X-Request-ID` header, and the UI shows it on errors so you can find the line in the log.

## Tests

```powershell
cd backend
pytest -v
```

## Deploy to Ubuntu Server (24.04 LTS)

```bash
# on the server, once
curl -O https://raw.githubusercontent.com/<you>/<repo>/main/deploy/setup_server.sh
sudo REPO_URL=https://github.com/<you>/<repo>.git bash setup_server.sh

# every time you push changes to GitHub
sudo -u inventorypro bash /opt/inventorypro/deploy/deploy.sh
```

Workflow: code locally → `git commit` → `git push` → on server `deploy.sh` (git pull + migrations + restart).

## Project structure

```
backend/app/
  main.py            app, middleware (request log), routers, static frontend
  config.py          settings from .env
  database.py        engine, session, Base
  debug.py           debug_print() + @trace
  logging_config.py  console + rotating file log
  core/              security (JWT, bcrypt, role dependencies), pagination
  models/            SQLAlchemy tables
  schemas/           Pydantic request / response models
  services/          business logic (movements, notifications, expiry, audit)
  routers/           API endpoints
backend/alembic/     migrations
backend/scripts/     create_admin.py, seed_demo.py
backend/tests/       pytest
frontend/            index.html (login), app.html, css/, js/, img/logo.svg
deploy/              setup_server.sh, deploy.sh, nginx/, systemd/
```
