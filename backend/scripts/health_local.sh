#!/usr/bin/env bash
set -euo pipefail

HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"
BASE_URL="http://${HOST}:${PORT}"
TIMEOUT="${TIMEOUT:-5}"

echo "Checking backend at ${BASE_URL}"

if curl --silent --show-error --max-time "${TIMEOUT}" "${BASE_URL}/docs" >/dev/null; then
  echo "OK: service reachable (${BASE_URL}/docs)"
else
  echo "ERROR: service not reachable at ${BASE_URL}" >&2
  exit 1
fi

if [[ -n "${HEALTH_TOKEN:-}" ]]; then
  echo "Checking authenticated chat health endpoint..."
  RESPONSE="$(curl --silent --show-error --max-time "${TIMEOUT}" \
    -H "Authorization: Bearer ${HEALTH_TOKEN}" \
    "${BASE_URL}/api/v1/chat/health")"

  PYTHON_BIN="${PYTHON_BIN:-/Users/stevenjiang/workspace/ai/.venv-1/bin/python}"
  if [[ ! -x "${PYTHON_BIN}" ]]; then
    PYTHON_BIN="python3"
  fi

  "${PYTHON_BIN}" -c "import json,sys; p=json.loads(sys.argv[1]); print('service_build=' + str(p.get('service_build'))); print('llm_provider_effective=' + str(p.get('llm_provider_effective'))); print('runtime_config_loaded=' + str(p.get('runtime_config_loaded'))); print('issues=' + str(len(p.get('issues') or [])))" "${RESPONSE}"
else
  echo "Skipping /api/v1/chat/health (set HEALTH_TOKEN to enable authenticated probe)."
fi
