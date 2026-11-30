#!/usr/bin/env bash
# =====================================================================
#  vlab InventoryPro v1.1 - Ubuntu Server setup with Docker
#  (Ubuntu 24.04 / 26.04 LTS, run as root or with sudo)
#
#  What it does
#    1. updates the system, installs base tools
#    2. installs Docker Engine + compose plugin (official Docker repository)
#    3. installs PostgreSQL on the HOST (not in Docker), creates DB + user
#    4. clones / updates the GitHub repository in /opt/inventorypro
#    5. creates backend/.env (kept if it already exists)
#    6. stops the old v1.0 systemd service + host Nginx (if present)
#    7. builds and starts the containers (api + web)
#    8. creates the first admin, enables auto-update from GitHub (every 2 min)
#
#  Fresh install:
#    curl -O https://raw.githubusercontent.com/dmacharashvili/it-asset-inventory-pro/main/deploy/setup_server.sh
#    sudo bash setup_server.sh
#  Upgrade an existing v1.0 server:
#    sudo -u inventorypro git -C /opt/inventorypro pull && sudo bash /opt/inventorypro/deploy/setup_server.sh
#
#  Options (environment variables): REPO_URL, BRANCH, APP_DIR, DB_NAME, DB_USER, DB_PASS,
#    AUTO_UPDATE=yes|no (default yes), UPDATE_INTERVAL=2min, APP_RELOAD=true|false
# =====================================================================
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/dmacharashvili/it-asset-inventory-pro.git}"
BRANCH="${BRANCH:-main}"
APP_DIR="${APP_DIR:-/opt/inventorypro}"
APP_USER="${APP_USER:-inventorypro}"
DB_NAME="${DB_NAME:-inventorypro_db}"
DB_USER="${DB_USER:-inventory}"
DB_PASS="${DB_PASS:-$(openssl rand -hex 16)}"
ADMIN_EMAIL="${ADMIN_EMAIL:-admin@vlab.ge}"
ADMIN_PASSWORD="${ADMIN_PASSWORD:-Vlab$(openssl rand -hex 4)!A}"   # meets the password policy
AUTO_UPDATE="${AUTO_UPDATE:-yes}"
UPDATE_INTERVAL="${UPDATE_INTERVAL:-2min}"
APP_RELOAD="${APP_RELOAD:-true}"

log() { echo -e "\n\033[1;34m==> $*\033[0m"; }
[[ $EUID -eq 0 ]] || { echo "Run with sudo"; exit 1; }
export DEBIAN_FRONTEND=noninteractive

log "1/8 System update + base packages"
apt-get update -y && apt-get upgrade -y
apt-get install -y ca-certificates curl git gnupg openssl postgresql postgresql-contrib fail2ban
systemctl enable --now fail2ban postgresql

log "2/8 Docker Engine + compose plugin"
if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  . /etc/os-release
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${UBUNTU_CODENAME:-$VERSION_CODENAME} stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update -y
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
systemctl enable --now docker
docker --version && docker compose version

log "3/8 PostgreSQL (on the host) - database and user"
NEW_DB_PASS=""
if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='${DB_USER}'" | grep -q 1; then
  sudo -u postgres psql -c "CREATE USER ${DB_USER} WITH PASSWORD '${DB_PASS}';"
  NEW_DB_PASS="$DB_PASS"
fi
sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='${DB_NAME}'" | grep -q 1 || \
  sudo -u postgres psql -c "CREATE DATABASE ${DB_NAME} OWNER ${DB_USER};"

log "4/8 App user + repository"
id -u "$APP_USER" &>/dev/null || useradd --system --create-home --shell /bin/bash "$APP_USER"
if [[ -d "$APP_DIR/.git" ]]; then
  sudo -u "$APP_USER" git -C "$APP_DIR" pull --ff-only origin "$BRANCH"
else
  mkdir -p "$APP_DIR" && chown "$APP_USER":"$APP_USER" "$APP_DIR"
  sudo -u "$APP_USER" git clone -b "$BRANCH" "$REPO_URL" "$APP_DIR"
fi
mkdir -p "$APP_DIR/backend/logs" && chown -R "$APP_USER":"$APP_USER" "$APP_DIR/backend/logs"

log "5/8 Configuration (.env files)"
ENV_FILE="$APP_DIR/backend/.env"
if [[ ! -f "$ENV_FILE" ]]; then
  [[ -n "$NEW_DB_PASS" ]] || { echo "DB user exists but backend/.env is missing - run with DB_PASS=<existing password>"; exit 1; }
  sed -e "s#^ENV=.*#ENV=prod#" \
      -e "s#^DATABASE_URL=.*#DATABASE_URL=postgresql+psycopg2://${DB_USER}:${DB_PASS}@localhost:5432/${DB_NAME}#" \
      -e "s#^SECRET_KEY=.*#SECRET_KEY=$(openssl rand -hex 32)#" \
      -e "s#^DEBUG_PRINT=.*#DEBUG_PRINT=false#" \
      -e "s#^SERVE_FRONTEND=.*#SERVE_FRONTEND=false#" \
      -e "s#^ADMIN_EMAIL=.*#ADMIN_EMAIL=${ADMIN_EMAIL}#" \
      -e "s#^ADMIN_PASSWORD=.*#ADMIN_PASSWORD=${ADMIN_PASSWORD}#" \
      -e "/^TEST_DATABASE_URL=/d" \
      "$APP_DIR/backend/.env.example" > "$ENV_FILE"
  echo "Generated $ENV_FILE"
else
  echo "Keeping existing $ENV_FILE"
  ADMIN_PASSWORD="(unchanged - existing admin)"
fi
grep -q "^CORS_ORIGINS=" "$ENV_FILE" || echo "CORS_ORIGINS=http://$(hostname -I | awk '{print $1}')" >> "$ENV_FILE"
chown "$APP_USER":"$APP_USER" "$ENV_FILE" && chmod 600 "$ENV_FILE"

# variables for docker compose (run containers as the app user, so files stay owned by it)
cat > "$APP_DIR/.env" <<EOF
APP_UID=$(id -u "$APP_USER")
APP_GID=$(id -g "$APP_USER")
APP_RELOAD=${APP_RELOAD}
EOF

log "6/8 Retire v1.0 setup (systemd service + host Nginx) if present"
if systemctl list-unit-files | grep -q '^inventorypro.service'; then
  systemctl disable --now inventorypro || true
  rm -f /etc/systemd/system/inventorypro.service /etc/sudoers.d/inventorypro
  systemctl daemon-reload
  echo "old inventorypro.service removed"
fi
if systemctl is-active --quiet nginx 2>/dev/null; then
  systemctl disable --now nginx || true
  echo "host Nginx stopped (Nginx now runs in Docker)"
fi

log "7/8 Build and start containers"
cd "$APP_DIR"
docker compose up -d --build
echo -n "waiting for API "
for _ in $(seq 1 40); do
  curl -fsS http://127.0.0.1:8000/api/v1/health >/dev/null 2>&1 && break
  echo -n "."; sleep 3
done
echo
curl -fsS http://127.0.0.1:8000/api/v1/health && echo
docker compose exec -T api python -m scripts.create_admin

log "8/8 Auto-update from GitHub"
ln -sf "$APP_DIR/deploy/deploy.sh" /usr/local/bin/inventorypro-update   # symlink: always the latest version
if [[ "$AUTO_UPDATE" == "yes" ]]; then
  sed "s#__APP_DIR__#${APP_DIR}#g" "$APP_DIR/deploy/systemd/inventorypro-update.service" \
    > /etc/systemd/system/inventorypro-update.service
  sed "s#__INTERVAL__#${UPDATE_INTERVAL}#g" "$APP_DIR/deploy/systemd/inventorypro-update.timer" \
    > /etc/systemd/system/inventorypro-update.timer
  systemctl daemon-reload
  systemctl enable --now inventorypro-update.timer
  echo "server checks GitHub every ${UPDATE_INTERVAL} and applies new commits automatically"
fi

IP=$(hostname -I | awk '{print $1}')
cat <<EOF

=====================================================================
 InventoryPro v1.1 is running in Docker
   Website      : http://${IP}/
   API / docs   : http://${IP}:8000/docs
   Admin        : ${ADMIN_EMAIL} / ${ADMIN_PASSWORD}
 $( [[ -n "$NEW_DB_PASS" ]] && echo "  DB password  : ${NEW_DB_PASS}  (stored in ${ENV_FILE})" )
   Containers   : docker compose -f ${APP_DIR}/docker-compose.yml ps
   Logs         : docker compose -f ${APP_DIR}/docker-compose.yml logs -f api
   Update now   : sudo inventorypro-update
   Auto-update  : systemctl status inventorypro-update.timer   (journalctl -u inventorypro-update)
   Demo data    : docker compose -f ${APP_DIR}/docker-compose.yml exec api python -m scripts.seed_demo
=====================================================================
EOF
