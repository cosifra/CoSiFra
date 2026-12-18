#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Universite Bourgogne Europe (UBOU) - 6G-TWIN project
# Regenerate the Python gRPC stubs (protoc_generated/) from coSim.proto.
# Re-run whenever coSim.proto changes; the Docker build runs it too.
#
#   ./compile_proto.sh [path/to/coSim.proto [output_dir]]
#
# Needs `grpcio-tools` for the interpreter in $PYTHON (default: python3).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROTO="${1:-$HERE/coSim.proto}"
OUT="${2:-$HERE/protoc_generated}"
PYTHON="${PYTHON:-python3}"

mkdir -p "$OUT"
"$PYTHON" -m grpc_tools.protoc \
    -I "$(dirname "$PROTO")" \
    --python_out="$OUT" \
    --grpc_python_out="$OUT" \
    "$PROTO"

# protoc emits `import coSim_pb2 as ...` in *_pb2_grpc.py, which cannot be
# resolved from inside a package; make it a package-relative import.
for f in "$OUT"/*_pb2_grpc.py; do
    sed -i.bak -E 's/^import ([A-Za-z0-9_]+_pb2) as /from . import \1 as /' "$f"
    rm -f "$f.bak"
done
touch "$OUT/__init__.py"

echo "Generated stubs in $OUT:"
ls -1 "$OUT" | grep -v __pycache__ | sed 's/^/  /'
