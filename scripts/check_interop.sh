#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"

make -s -C "$REPO_ROOT/examples/interop/c" test
python3 "$REPO_ROOT/examples/interop/python/test_interop.py"
node "$REPO_ROOT/examples/interop/node/test_bridge.mjs"
FLOWCODE_FFI_LIB="/tmp/flowcode_c_interop/libflowcode_ffi.so" PYTHONPATH="$REPO_ROOT/bindings/python/src" python3 -m unittest discover -s "$REPO_ROOT/bindings/python/tests" -q

echo "FLOWCODE_PI1_INTEROP=PASS"
echo "FLOWCODE_PI3_PYTHON=PASS"
