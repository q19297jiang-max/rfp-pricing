#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "$ROOT_DIR"

echo "[POC] Starting services with Docker Compose..."
docker compose up --build -d

echo "[POC] Waiting for backend health endpoint..."
for i in {1..30}; do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo "[POC] App URLs:"
echo "- Frontend: http://127.0.0.1:3000"
echo "- Backend API: http://127.0.0.1:8000"
echo "- API Docs: http://127.0.0.1:8000/docs"
