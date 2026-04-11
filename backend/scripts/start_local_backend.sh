#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
PROJECT_DIR="$(cd "${BACKEND_DIR}/.." && pwd)"

PYTHON_BIN="${PYTHON_BIN:-/Users/stevenjiang/workspace/ai/.venv-1/bin/python}"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"
LEGACY_DB_PATH="${BACKEND_DIR}/rfp_pricing.db"
FALLBACK_DB_PATH="/tmp/rfp-pricing-platform/rfp_pricing.db"

if [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "Python not found at ${PYTHON_BIN}. Set PYTHON_BIN to your interpreter path." >&2
  exit 1
fi

export CHAT_RUNTIME_CONFIG_FILE="${CHAT_RUNTIME_CONFIG_FILE:-${BACKEND_DIR}/config/chat_runtime_config.json}"
export CHAT_SKILLS_ROOT="${CHAT_SKILLS_ROOT:-${PROJECT_DIR}/skills}"

mkdir -p /tmp/rfp-pricing-platform

if [[ -z "${DATABASE_URL:-}" ]]; then
  if [[ -f "${LEGACY_DB_PATH}" && -w "${LEGACY_DB_PATH}" ]]; then
    export DATABASE_URL="sqlite:///${LEGACY_DB_PATH}"
  else
    export DATABASE_URL="sqlite:////tmp/rfp-pricing-platform/rfp_pricing.db"
  fi
fi

if [[ "${DATABASE_URL}" == "sqlite:////tmp/rfp-pricing-platform/rfp_pricing.db" ]]; then
  if [[ -f "${LEGACY_DB_PATH}" && ! -f "${FALLBACK_DB_PATH}" ]]; then
    cp "${LEGACY_DB_PATH}" "${FALLBACK_DB_PATH}" || true
  fi
fi

# Free the port if occupied.
(lsof -ti tcp:"${PORT}" | xargs kill -9) 2>/dev/null || true

cd "${BACKEND_DIR}"
echo "Starting backend on ${HOST}:${PORT}"
echo "DATABASE_URL=${DATABASE_URL}"
echo "CHAT_RUNTIME_CONFIG_FILE=${CHAT_RUNTIME_CONFIG_FILE}"

exec "${PYTHON_BIN}" -m uvicorn app.main:app --host "${HOST}" --port "${PORT}"