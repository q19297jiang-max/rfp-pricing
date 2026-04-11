#!/usr/bin/env bash
set -euo pipefail

PORT="${PORT:-8000}"

PIDS="$(lsof -ti tcp:${PORT} 2>/dev/null || true)"

if [[ -z "${PIDS}" ]]; then
  echo "No process is listening on port ${PORT}."
  exit 0
fi

echo "Stopping process(es) on port ${PORT}: ${PIDS}"
echo "${PIDS}" | xargs kill -9
echo "Backend stopped."
