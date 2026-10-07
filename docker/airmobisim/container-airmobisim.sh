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
SERVICE_NAME="airmobisim"
CONTAINER_NAME="airmobisim_translator"
TARGET_DIR="/workspace/co_sim_framework/federates/airmobisim"

if ! command -v podman-compose >/dev/null 2>&1; then
  echo "Error: podman-compose is not installed or not in PATH."
  echo "Install it first, then retry."
  exit 1
fi

MODE="${1:-shell}"



case "$MODE" in
  shell)
    # Ensure service container exists and is running.
    if ! podman ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
      echo "Starting '$SERVICE_NAME' service..."
      podman-compose -f "$COMPOSE_FILE" up -d "$SERVICE_NAME"
    fi

    echo "Opening shell in running container '$CONTAINER_NAME'..."
    exec podman exec -it "$CONTAINER_NAME" /bin/bash -lc "cd '$TARGET_DIR' && exec /bin/bash"
    ;;

  manual)
    echo "Opening one-off manual shell for '$SERVICE_NAME'..."
    # Starts a throwaway container with service config but no default CMD.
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
