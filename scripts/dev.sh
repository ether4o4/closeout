#!/usr/bin/env bash
# CLOSEOUT local development: runs the FastAPI worker (SQLite) + Next.js web dev server.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORKER="$ROOT/services/worker"
WEB="$ROOT/apps/web"

export CLOSEOUT_SECRET_KEY="${CLOSEOUT_SECRET_KEY:-dev-insecure-secret-key-change-me}"
export CLOSEOUT_DATA_DIR="${CLOSEOUT_DATA_DIR:-$ROOT/.closeout-data}"
export CLOSEOUT_DATABASE_URL="${CLOSEOUT_DATABASE_URL:-sqlite:///$CLOSEOUT_DATA_DIR/closeout.db}"
export BACKEND_URL="${BACKEND_URL:-http://localhost:8000}"

echo "==> CLOSEOUT dev  (data dir: $CLOSEOUT_DATA_DIR)"
mkdir -p "$CLOSEOUT_DATA_DIR"

# --- worker ---
cd "$WORKER"
if [ ! -d ".venv" ]; then
  echo "==> creating Python venv + installing deps"
  python3 -m venv .venv
  . .venv/bin/activate
  pip install --upgrade pip -q
  pip install -r requirements.txt -q
else
  . .venv/bin/activate
fi
echo "==> running migrations"
alembic upgrade head || true
echo "==> starting worker on :8000"
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
WORKER_PID=$!

# --- web ---
cd "$WEB"
if [ ! -d "node_modules" ]; then
  echo "==> installing web deps"
  npm install
fi
echo "==> starting web on :3000"
npm run dev &
WEB_PID=$!

cleanup() { echo; echo "==> stopping"; kill "$WORKER_PID" "$WEB_PID" 2>/dev/null || true; }
trap cleanup EXIT INT TERM

echo ""
echo "  CLOSEOUT is starting:"
echo "    Web:    http://localhost:3000"
echo "    API:    http://localhost:8000/api/health"
echo "    Docs:   http://localhost:8000/docs"
echo ""
wait
