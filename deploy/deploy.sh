#!/usr/bin/env bash
# =====================================================================
#  vlab InventoryPro - update from GitHub (Docker)
#    sudo inventorypro-update                 (installed by setup_server.sh)
#    sudo bash /opt/inventorypro/deploy/deploy.sh
#  Also run every 2 minutes by inventorypro-update.timer.
#
#  - no new commits          -> exits quietly
#  - code / frontend changed -> git pull is enough: bind mounts + uvicorn --reload make it live
#  - requirements/Dockerfile -> image rebuilt, containers recreated
#  - new migrations          -> alembic upgrade head inside the container
# =====================================================================
set -euo pipefail
APP_DIR="${APP_DIR:-/opt/inventorypro}"
BRANCH="${BRANCH:-main}"
cd "$APP_DIR"
OWNER=$(stat -c %U "$APP_DIR")
# git always runs as the repository owner (avoids "dubious ownership" errors when run by root)
g() { if [[ "$(id -un)" == "$OWNER" ]]; then git -C "$APP_DIR" "$@"; else sudo -u "$OWNER" git -C "$APP_DIR" "$@"; fi; }

g fetch --quiet origin "$BRANCH"
OLD=$(g rev-parse HEAD)
NEW=$(g rev-parse "origin/$BRANCH")
if [[ "$OLD" == "$NEW" && "${FORCE:-no}" != "yes" ]]; then
  [[ -t 1 ]] && echo "Already up to date ($(g log -1 --oneline))"
  exit 0
fi

echo "==> $(date '+%F %T') updating ${OLD:0:7} -> ${NEW:0:7}"
g pull --ff-only --quiet origin "$BRANCH"
g log --oneline "${OLD}..${NEW}" | head -20
CHANGED=$(g diff --name-only "$OLD" "$NEW")

if echo "$CHANGED" | grep -qE '^(backend/requirements\.txt|backend/Dockerfile|backend/docker-entrypoint\.sh|docker-compose\.yml|deploy/docker/)' \
   || [[ "${FORCE:-no}" == "yes" ]]; then
  echo "==> dependencies / container config changed: rebuilding"
  docker compose up -d --build
else
  docker compose up -d   # make sure both containers run; code reloads by itself
fi

if echo "$CHANGED" | grep -q '^backend/alembic/versions/'; then
  echo "==> applying database migrations"
  sleep 3
  docker compose exec -T api alembic upgrade head
fi

for _ in $(seq 1 20); do
  curl -fsS http://127.0.0.1:8000/api/v1/health >/dev/null 2>&1 && break
  sleep 2
done
curl -fsS http://127.0.0.1:8000/api/v1/health && echo -e "\n==> Deployed OK: $(g log -1 --oneline)"
