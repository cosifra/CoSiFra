#!/usr/bin/env sh

set -e

if [ -f /opt/docker-env.sh ]; then
  . /opt/docker-env.sh
fi

if [ -n "${COSIFRA_WAIT_FOR_SERVICES:-}" ]; then
  python - <<'PY'
import os
import socket
import sys
import time

services = [
    item.strip()
    for item in os.environ["COSIFRA_WAIT_FOR_SERVICES"].split(",")
    if item.strip()
]
timeout = float(os.environ.get("COSIFRA_WAIT_TIMEOUT", "120"))
deadline = time.monotonic() + timeout

for service in services:
    host, port = service.rsplit(":", 1)
    port = int(port)
    while True:
        try:
            with socket.create_connection((host, port), timeout=2):
                print(f"{service} is reachable", flush=True)
                break
        except OSError as exc:
            if time.monotonic() >= deadline:
                print(f"Timed out waiting for {service}: {exc}", file=sys.stderr, flush=True)
                sys.exit(1)
            time.sleep(1)
PY
fi

exec "$@"
