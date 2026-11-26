#!/bin/bash
set -euo pipefail

export FRONTEND_URL="${FRONTEND_URL:-${RENDER_EXTERNAL_URL:?Set the public HTTPS URL}}"
alembic upgrade head
python -m scripts.create_admin --from-env

uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers &
api_pid=$!
celery -A app.workers.celery:celery worker --loglevel=INFO --pool=solo --concurrency=1 \
  --beat --schedule=/tmp/signalbase-beat &
worker_pid=$!
node /srv/frontend/server.js &
web_pid=$!

stop_services() {
  kill "$web_pid" "$api_pid" "$worker_pid" 2>/dev/null || true
  wait "$web_pid" "$api_pid" "$worker_pid" 2>/dev/null || true
}

trap 'stop_services; exit 0' TERM INT
wait -n "$web_pid" "$api_pid" "$worker_pid" || status=$?
stop_services
exit "${status:-1}"
