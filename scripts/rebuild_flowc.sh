#!/bin/sh
# Deterministic double fixed-point rebuild for FlowCode's self-hosted bin/flowc.
# Intended for native Linux x86_64 hosts or GitHub Actions CI where unpatched
# bootstrap compilation does not hit gVisor O(n^2.3) timeout limits.
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
REPO_ROOT="$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT"

if [ ! -x bin/flowc ]; then
    echo "error: bin/flowc is missing or not executable" >&2
    exit 1
fi

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/flowc-fp.XXXXXX")"
trap 'rm -rf "$WORK_DIR"' EXIT HUP INT TERM

echo "[1/6] Regenerating compiler_fc/flowc.flow..."
python3 scripts/gen-flowc.py

echo "[2/6] Building stage 1 (/tmp/.../flowc_s1)..."
./bin/flowc build compiler_fc/flowc.flow -o "$WORK_DIR/flowc_s1" --native

echo "[3/6] Building stage 2 (/tmp/.../flowc_s2)..."
"$WORK_DIR/flowc_s1" build compiler_fc/flowc.flow -o "$WORK_DIR/flowc_s2" --native

echo "[4/6] Checking byte-for-byte fixed-point equality and W^X static ELF64..."
cmp "$WORK_DIR/flowc_s1" "$WORK_DIR/flowc_s2"
if LC_ALL=C readelf -lW "$WORK_DIR/flowc_s2" | grep -q 'RWE'; then
    echo "error: rebuilt flowc has RWE segment" >&2
    exit 1
fi
if ! LC_ALL=C readelf -dW "$WORK_DIR/flowc_s2" 2>&1 | grep -q 'There is no dynamic section'; then
    echo "error: rebuilt flowc is not statically linked" >&2
    exit 1
fi

echo "[5/6] Installing bin/flowc, rebuilding bin/flow_debug and bin/flow_wasm, and updating bin/SHA256SUMS..."
cp "$WORK_DIR/flowc_s2" bin/flowc
chmod +x bin/flowc
bin/flowc build compiler_fc/flow_debug.flow -o bin/flow_debug --native
chmod +x bin/flow_debug
bin/flowc build compiler_fc/flow_wasm.flow -o bin/flow_wasm --native
chmod +x bin/flow_wasm
sha256sum \
    bin/flow \
    bin/flowc \
    bin/flow_fmt \
    bin/flow_test \
    bin/flow_debug \
    bin/flow_lsp \
    bin/flow_pkg \
    bin/flow_freestanding \
    bin/flow_wasm > bin/SHA256SUMS
sha256sum -c bin/SHA256SUMS

echo "[6/6] Running verification gates..."
env -i PATH=/usr/bin:/bin sh scripts/verify.sh
env -i PATH=/usr/bin:/bin python3 scripts/conformance.py
echo "FLOWC_FIXEDPOINT_REBUILD=PASS"
