#!/usr/bin/env bash

#
# Copyright (C) 2026 Touhid Hossain Pritom <pritom.touhid@gmail.com>
#
# Documentation for these modules is at https://www.cms-labs.org/research/software/cosifra/
#
# SPDX-License-Identifier: GPL-2.0-or-later
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
#

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_FILE="$SCRIPT_DIR/../docker-compose.yml"
SERVICE_NAME="veins_server"
CONTAINER_NAME="veins_translator"
TARGET_DIR="/workspace/co_sim_framework/federates/omnet"

if ! command -v podman-compose >/dev/null 2>&1; then
  echo "Error: podman-compose is not installed or not in PATH."
  echo "Install it first, then retry."
  exit 1
fi

MODE="${1:-manual}"

show_help() {
  cat <<'EOF'
Usage:
  ./container-veins-server.sh [manual|shell|help]

Modes:
  manual  Open a one-off interactive shell container (without starting the
          default CMD). Useful if you want to launch the translator manually.

  shell   Open an interactive shell without auto-starting the translator. If a
          veins_server container is already running, attach to it; otherwise
          start a one-off shell container.

  help    Show this help.

Inside container, translator can be launched manually with:
  poetry --directory /workspace/co_sim_framework run python \
    omnet_protocol_translator.py -p 50052

To force a rebuild of veins_server C++:
  rm -rf /workspace/co_sim_framework/lib/veins_server/out
  cd /workspace/co_sim_framework/lib/veins_server && python3 configure && make -j$(nproc)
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
    exit 1
    ;;
esac
