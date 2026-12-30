# Sentriq

Security checks and data protection readiness for businesses. A Digital Mindset product.

## Run it on your computer

    ./scripts/dev.sh

Open http://localhost:3900. Use `localhost`, not `127.0.0.1`. Emails are not sent in development. They are saved in `backend/storage/outbox`.

First time on a new computer:

    python3 -m venv backend/.venv
    backend/.venv/bin/pip install -r backend/requirements.txt
    (cd frontend && npm ci)

| Part | Where | Port |
|---|---|---|
| Web app (Next.js) | `frontend` | 3900 |
| API (FastAPI) | `backend/app/api` | 8900, docs at `/api/docs` |
| Scan worker (Celery) | `backend/app/workers` | none |
| PostgreSQL, Redis | `docker-compose.yml` | 55443, 63790 |

## Login with Google

1. In https://console.cloud.google.com create a project, then an OAuth client of type "Web application".
2. Add this authorised redirect address: `http://localhost:3900/api/v1/auth/google/callback`. When Sentriq is online, add the same path on the real domain.
3. Copy `backend/.env.example` to `backend/.env`, fill in the two Google values, then restart `dev.sh`.

Until then the button explains that the keys are missing. In production it is hidden without them. `backend/.env` is never committed.

## Automatic checks

`dev.sh` also runs the clock (Celery beat) that starts scheduled checks. It only works while Sentriq is running. In production run exactly one clock: `-B` on a single worker, or a separate `celery beat`.

## Tests

    (cd backend && .venv/bin/pytest -q)
    docker exec sentriq-pg createdb -U sentriq sentriq_test   # only once, before the first run
    (cd frontend && npx next build) && ./scripts/e2e.sh       # stop dev.sh first, does one real scan

## Make someone a platform admin

    (cd backend && .venv/bin/python -m app.cli make-admin person@example.com)

They must turn on two-step login in Settings before `/admin` opens.

## Rules that keep scanning safe

- Every HTTP and TLS connection goes through `backend/app/scanner/net.py`. Never call `httpx` or `socket` anywhere else in the scanner.
- Nothing is scanned until ownership is proven by DNS. The worker checks this again before each scan.
- Only the verified domain and its `www` address are in scope, on ports 80 and 443.
- A check that could not run is `UNKNOWN`. It never counts as a weakness.
- When you change points or weights in `services/scoring.py`, raise `VERSION`.

## Before going live

- Set `SENTRIQ_ENV=production`, `SENTRIQ_SECRET_KEY`, `SENTRIQ_DATABASE_URL`, `SENTRIQ_REDIS_URL`, `SENTRIQ_WEB_ORIGIN` and the `SENTRIQ_SMTP_*` values. The API refuses to start in production without a safe key, https and email.
- Run the worker in its own container, with no route to private networks, and with memory and CPU limits. This is not set up yet.
- Changing `SENTRIQ_SECRET_KEY` logs everyone out and breaks saved two-step login.
- Have the question set in `backend/app/frameworks/zw-cdpa.json` reviewed by a data protection professional.
- Check scores against a range of real sites whose owners agreed, then adjust the weights.
- Plan limits in `backend/app/core/plans.py` are placeholders.
