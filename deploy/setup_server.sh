#!/usr/bin/env bash
# =====================================================================
#  vlab InventoryPro - one-time Ubuntu Server setup (24.04 LTS / newer)
#  Usage:
#     curl -O https://raw.githubusercontent.com/<you>/<repo>/main/deploy/setup_server.sh
#     sudo REPO_URL=https://github.com/<you>/<repo>.git DOMAIN=_ bash setup_server.sh
#  Private repo: use REPO_URL=git@github.com:<you>/<repo>.git and add a deploy key first.
# =====================================================================
set -euo pipefail

REPO_URL="${REPO_URL:?Set REPO_URL=https://github.com/<you>/<repo>.git}"
BRANCH="${BRANCH:-main}"
APP_DIR="${APP_DIR:-/opt/inventorypro}"
APP_USER="${APP_USER:-inventorypro}"
DOMAIN="${DOMAIN:-_}"                     # "_" = any host / server IP
DB_NAME="${DB_NAME:-inventorypro_db}"
DB_USER="${DB_USER:-inventory}"
DB_PASS="${DB_PASS:-$(openssl rand -hex 16)}"
ADMIN_EMAIL="${ADMIN_EMAIL:-admin@vlab.ge}"
ADMIN_PASSWORD="${ADMIN_PASSWORD:-$(openssl rand -base64 12)}"

log() { echo -e "\n\033[1;34m==> $*\033[0m"; }
[[ $EUID -eq 0 ]] || { echo "Run with sudo"; exit 1; }

log "1/9 System update + base packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y && apt-get upgrade -y
apt-get install -y git curl ufw fail2ban build-essential libpq-dev \
  python3 python3-venv python3-pip python3-dev postgresql postgresql-contrib nginx openssl

log "2/9 Firewall (SSH + HTTP/HTTPS)"
ufw allow OpenSSH
ufw allow 'Nginx Full'
ufw --force enable
systemctl enable --now fail2ban

log "3/9 PostgreSQL database and user"
systemctl enable --now postgresql
sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='${DB_USER}'" | grep -q 1 || \
  sudo -u postgres psql -c "CREATE USER ${DB_USER} WITH PASSWORD '${DB_PASS}';"
sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='${DB_NAME}'" | grep -q 1 || \
  sudo -u postgres psql -c "CREATE DATABASE ${DB_NAME} OWNER ${DB_USER};"

log "4/9 App user + clone repository"
id -u "$APP_USER" &>/dev/null || useradd --system --create-home --shell /bin/bash "$APP_USER"
if [[ -d "$APP_DIR/.git" ]]; then
  sudo -u "$APP_USER" git -C "$APP_DIR" pull
else
  mkdir -p "$APP_DIR" && chown "$APP_USER":"$APP_USER" "$APP_DIR"
  sudo -u "$APP_USER" git clone -b "$BRANCH" "$REPO_URL" "$APP_DIR"
fi

log "5/9 Python virtualenv + requirements"
sudo -u "$APP_USER" python3 -m venv "$APP_DIR/backend/.venv"
sudo -u "$APP_USER" "$APP_DIR/backend/.venv/bin/pip" install --upgrade pip
sudo -u "$APP_USER" "$APP_DIR/backend/.venv/bin/pip" install -r "$APP_DIR/backend/requirements.txt"

log "6/9 .env configuration"
ENV_FILE="$APP_DIR/backend/.env"
if [[ ! -f "$ENV_FILE" ]]; then
  cat > "$ENV_FILE" <<EOF
ENV=prod
DATABASE_URL=postgresql+psycopg2://${DB_USER}:${DB_PASS}@localhost:5432/${DB_NAME}
SECRET_KEY=$(openssl rand -hex 32)
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=1
ALLOW_SELF_REGISTER=false
CORS_ORIGINS=http://${DOMAIN},https://${DOMAIN}
DEBUG_PRINT=false
LOG_LEVEL=INFO
SERVE_FRONTEND=false
EXPIRY_CHECK_HOURS=24
ADMIN_EMAIL=${ADMIN_EMAIL}
ADMIN_PASSWORD=${ADMIN_PASSWORD}
ADMIN_NAME=Global Administrator
EOF
  chown "$APP_USER":"$APP_USER" "$ENV_FILE" && chmod 600 "$ENV_FILE"
  echo "Generated $ENV_FILE"
fi

log "7/9 Database migrations + first admin"
cd "$APP_DIR/backend"
sudo -u "$APP_USER" .venv/bin/alembic upgrade head
sudo -u "$APP_USER" .venv/bin/python -m scripts.create_admin

log "8/9 systemd service + Nginx"
sed "s#__APP_DIR__#${APP_DIR}#g; s#__APP_USER__#${APP_USER}#g" \
  "$APP_DIR/deploy/systemd/inventorypro.service" > /etc/systemd/system/inventorypro.service
sed "s#__APP_DIR__#${APP_DIR}#g; s#__DOMAIN__#${DOMAIN}#g" \
  "$APP_DIR/deploy/nginx/inventorypro.conf" > /etc/nginx/sites-available/inventorypro
ln -sf /etc/nginx/sites-available/inventorypro /etc/nginx/sites-enabled/inventorypro
rm -f /etc/nginx/sites-enabled/default
chmod o+x "$(dirname "$APP_DIR")" "$APP_DIR"   # nginx must read frontend files
nginx -t
systemctl daemon-reload
systemctl enable --now inventorypro
systemctl reload nginx

# allow app user to restart its service from deploy.sh without a password
echo "${APP_USER} ALL=(root) NOPASSWD: /bin/systemctl restart inventorypro, /usr/bin/systemctl restart inventorypro" \
  > /etc/sudoers.d/inventorypro && chmod 440 /etc/sudoers.d/inventorypro

log "9/9 Health check"
sleep 3
curl -fsS http://127.0.0.1:8000/api/v1/health && echo

IP=$(hostname -I | awk '{print $1}')
cat <<EOF

=====================================================================
 InventoryPro is running:   http://${IP}/        (API docs: /docs)
 Admin login:  ${ADMIN_EMAIL}  /  ${ADMIN_PASSWORD}
 DB password:  ${DB_PASS}      (stored in ${ENV_FILE})
 Update later: sudo -u ${APP_USER} bash ${APP_DIR}/deploy/deploy.sh
 Logs:         journalctl -u inventorypro -f   |   ${APP_DIR}/backend/logs/
 HTTPS (domain needed): apt install certbot python3-certbot-nginx && certbot --nginx -d your.domain
=====================================================================
EOF
