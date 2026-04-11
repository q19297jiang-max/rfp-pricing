#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  cat <<'EOF'
Usage: ./scripts/backend_local.sh <start|stop|health>

Commands:
  start   Start backend with safe local defaults
  stop    Stop backend process on configured port (default 8000)
  health  Check backend reachability and optional authenticated chat health

Examples:
  ./scripts/backend_local.sh start
  ./scripts/backend_local.sh health
  HEALTH_TOKEN=<JWT> ./scripts/backend_local.sh health
  ./scripts/backend_local.sh stop
EOF
}

if [[ $# -lt 1 ]]; then
  usage
  exit 1
fi

case "$1" in
  start)
    exec "${SCRIPT_DIR}/start_local_backend.sh"
    ;;
  stop)
    exec "${SCRIPT_DIR}/stop_local_backend.sh"
    ;;
  health)
    exec "${SCRIPT_DIR}/health_local.sh"
    ;;
  -h|--help|help)
    usage
    ;;
  *)
    echo "Unknown command: $1" >&2
    usage
    exit 1
    ;;
esac
