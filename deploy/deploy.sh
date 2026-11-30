#!/usr/bin/env bash
# Pull latest code from GitHub and restart.  Run as the app user:
#   sudo -u inventorypro bash /opt/inventorypro/deploy/deploy.sh
set -euo pipefail
APP_DIR="${APP_DIR:-/opt/inventorypro}"
BRANCH="${BRANCH:-main}"

cd "$APP_DIR"
echo "==> git pull ($BRANCH)"
git fetch origin && git checkout "$BRANCH" && git pull --ff-only origin "$BRANCH"
git log -1 --oneline

cd backend
echo "==> requirements"
.venv/bin/pip install -q -r requirements.txt
echo "==> migrations"
.venv/bin/alembic upgrade head
echo "==> restart service"
sudo systemctl restart inventorypro
sleep 2
curl -fsS http://127.0.0.1:8000/api/v1/health && echo -e "\n==> Deployed OK"
