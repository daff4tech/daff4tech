#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PORT="${PORT:-8000}"

if [ ! -d ".venv" ]; then
  echo "[1/4] Membuat Python virtual environment (.venv)..."
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r backend/requirements.txt
fi

if [ ! -d "frontend/node_modules" ]; then
  echo "[2/4] Menginstall dependensi frontend..."
  (cd frontend && npm install)
fi

if [ ! -f "frontend/dist/index.html" ]; then
  echo "[3/4] Membangun React Studio UI..."
  (cd frontend && npm run build)
fi

echo "[4/4] AI Animation Studio aktif di:"
echo "      -> http://127.0.0.1:${PORT}"
exec .venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port "$PORT"
