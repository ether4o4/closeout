#!/usr/bin/env sh
set -e

# Run database migrations (safe/idempotent), then start the API + in-process worker.
echo "[closeout] running migrations…"
alembic upgrade head || echo "[closeout] alembic upgrade skipped/failed (will rely on create_all)"

echo "[closeout] starting API on :8000"
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers "${CLOSEOUT_UVICORN_WORKERS:-1}"
