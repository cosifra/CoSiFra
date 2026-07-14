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
timeout_value = os.environ.get("COSIFRA_WAIT_TIMEOUT", "180")
if not timeout_value or timeout_value.startswith("${COSIFRA_WAIT_TIMEOUT"):
    timeout_value = "180"
timeout = float(timeout_value)
print(f"Waiting up to {timeout:g}s per service for dependencies...", flush=True)

for service in services:
    host, port = service.rsplit(":", 1)
    port = int(port)
    deadline = time.monotonic() + timeout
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
