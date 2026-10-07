#!/usr/bin/env sh

set -e

if [ -f /opt/docker-env.sh ]; then
  . /opt/docker-env.sh
fi

exec "$@"
