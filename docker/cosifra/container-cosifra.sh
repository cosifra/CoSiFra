#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_FILE="$SCRIPT_DIR/../docker-compose.yml"
SERVICE_NAME="cosifra"
CONTAINER_NAME="cosifra_middleware"
TARGET_DIR="/workspace/co_sim_framework"

if ! command -v podman-compose >/dev/null 2>&1; then
  echo "Error: podman-compose is not installed or not in PATH."
  echo "Install it first, then retry."
  exit 1
fi

MODE="${1:-shell}"

show_help() {
  cat <<'EOF'
Usage:
  ./container-cosifra.sh [manual|shell|help]

Modes:
  manual  Open a one-off interactive shell container without starting the
          default middleware command or dependent services.

  shell   Open a shell in the running middleware container, or start a one-off
          shell if it is not running.

  help    Show this help.

Inside container, middleware can be launched manually with:
  poetry --directory /workspace/co_sim_framework run python \
    run_middleware.py --config example/simpleCoSimulation/sim_config.json
EOF
}

case "$MODE" in
  shell)
    if podman ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
      echo "Opening shell in running container '$CONTAINER_NAME'..."
      exec podman exec -it "$CONTAINER_NAME" /bin/bash -lc "cd '$TARGET_DIR' && exec /bin/bash"
    fi

    echo "No running '$CONTAINER_NAME' found. Opening one-off shell without starting middleware..."
    exec podman-compose -f "$COMPOSE_FILE" run --rm --no-deps --entrypoint /bin/bash "$SERVICE_NAME" -lc "cd '$TARGET_DIR' && exec /bin/bash"
    ;;

  manual)
    echo "Opening one-off manual shell for '$SERVICE_NAME'..."
    exec podman-compose -f "$COMPOSE_FILE" run --rm --no-deps --entrypoint /bin/bash "$SERVICE_NAME" -lc "cd '$TARGET_DIR' && exec /bin/bash"
    ;;

  help|-h|--help)
    show_help
    ;;

  *)
    echo "Unknown mode: $MODE"
    show_help
    exit 2
    ;;
esac
