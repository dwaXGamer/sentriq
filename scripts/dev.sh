#!/usr/bin/env bash
# Starts everything for local work. Stop with Ctrl+C.
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose up -d --wait
cd backend
.venv/bin/alembic upgrade head
trap 'kill 0' EXIT
.venv/bin/celery -A app.workers.celery_app:celery worker -B -s storage/beat-schedule -c 2 -l warning &
.venv/bin/uvicorn app.main:app --port 8900 --reload --reload-dir app &
(cd ../frontend && npm run ${WEB:-dev}) &
echo "Open http://localhost:3900 . Emails are saved in backend/storage/outbox"
wait
