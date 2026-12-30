#!/usr/bin/env bash
# Full browser test on its own database. Needs ports 8900 and 3900 free. Does one real scan of E2E_DOMAIN.
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose up -d --wait 2>/dev/null
docker exec sentriq-pg dropdb -U sentriq --if-exists --force sentriq_e2e
docker exec sentriq-pg createdb -U sentriq sentriq_e2e
docker exec sentriq-redis redis-cli -n 2 flushdb >/dev/null
export SENTRIQ_DATABASE_URL=postgresql+psycopg://sentriq:sentriq_dev_only@127.0.0.1:55443/sentriq_e2e
export SENTRIQ_REDIS_URL=redis://127.0.0.1:63790/2
export SENTRIQ_STORAGE_DIR=$(mktemp -d)
export SENTRIQ_MONITOR_TICK_SECONDS=2
export SENTRIQ_GOOGLE_CLIENT_ID= SENTRIQ_GOOGLE_CLIENT_SECRET=
export E2E_DOMAIN=${E2E_DOMAIN:-digitalmindset.co.zw}
pids=()
trap 'kill "${pids[@]}" 2>/dev/null || true' EXIT
cd backend
.venv/bin/alembic upgrade head
.venv/bin/celery -A app.workers.celery_app:celery worker -B -s "$SENTRIQ_STORAGE_DIR/beat" -c 1 -l warning >"$SENTRIQ_STORAGE_DIR/worker.log" 2>&1 & pids+=($!)
.venv/bin/uvicorn app.main:app --port 8900 --log-level warning >"$SENTRIQ_STORAGE_DIR/api.log" 2>&1 & pids+=($!)
cd ../frontend
node_modules/.bin/next start -p 3900 >"$SENTRIQ_STORAGE_DIR/web.log" 2>&1 & pids+=($!)
for _ in $(seq 40); do curl -sf localhost:3900/api/health >/dev/null && break; sleep .5; done
code=0; npx playwright test || code=$?
grep -hiE 'error|traceback|exception' "$SENTRIQ_STORAGE_DIR"/*.log | head -20 || true
exit $code
