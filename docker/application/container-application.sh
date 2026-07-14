#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_FILE="$SCRIPT_DIR/../docker-compose.yml"
SERVICE_NAME="application"
CONTAINER_NAME="application_translator"
TARGET_DIR="/workspace/co_sim_framework/lib/application_sim"

if ! command -v podman-compose >/dev/null 2>&1; then
  echo "Error: podman-compose is not installed or not in PATH."
  echo "Install it first, then retry."
  exit 1
fi

MODE="${1:-manual}"

show_help() {
  cat <<'EOF'
Usage:
  ./container-application.sh [manual|shell|help]

Modes:
  manual  Open a one-off interactive shell container without starting the
          default application translator command.

  shell   Open a shell in the running application container, or start a one-off
          shell if it is not running.

  help    Show this help.

Inside container, application translator can be launched manually with:
  poetry run python application_protocol_translator.py
EOF
}

case "$MODE" in
  shell)
    if podman ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
      echo "Opening shell in running container '$CONTAINER_NAME'..."
      exec podman exec -it "$CONTAINER_NAME" /bin/bash -lc "cd '$TARGET_DIR' && exec /bin/bash"
    fi

    echo "No running '$CONTAINER_NAME' found. Opening one-off shell without starting translator..."
    exec podman-compose -f "$COMPOSE_FILE" run --rm --entrypoint /bin/bash "$SERVICE_NAME" -lc "cd '$TARGET_DIR' && exec /bin/bash"
    ;;

  manual)
    echo "Opening one-off manual shell for '$SERVICE_NAME'..."
    exec podman-compose -f "$COMPOSE_FILE" run --rm --entrypoint /bin/bash "$SERVICE_NAME" -lc "cd '$TARGET_DIR' && exec /bin/bash"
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
