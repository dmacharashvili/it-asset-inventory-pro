#!/bin/sh
# Container start: wait for PostgreSQL (on the host), apply migrations, start the API.
set -e

echo "==> waiting for database"
i=0
until python -c "from sqlalchemy import create_engine, text; from app.config import settings; create_engine(settings.DATABASE_URL).connect().execute(text('SELECT 1'))" 2>/dev/null; do
  i=$((i + 1))
  [ "$i" -ge 30 ] && echo "database not reachable - check DATABASE_URL in backend/.env" && exit 1
  sleep 2
done

echo "==> alembic upgrade head"
alembic upgrade head

HOST="${API_HOST:-0.0.0.0}"
PORT="${API_PORT:-8000}"
if [ "${APP_RELOAD:-true}" = "true" ]; then
  # watches the bind-mounted code: git pull -> API restarts by itself within a second
  echo "==> uvicorn (auto-reload on code change) on $HOST:$PORT"
  exec uvicorn app.main:app --host "$HOST" --port "$PORT" --proxy-headers --reload --reload-dir /app/app
else
  echo "==> uvicorn (${WORKERS:-2} workers) on $HOST:$PORT"
  exec uvicorn app.main:app --host "$HOST" --port "$PORT" --proxy-headers --workers "${WORKERS:-2}"
fi
