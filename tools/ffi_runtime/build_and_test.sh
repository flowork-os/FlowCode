#!/usr/bin/env bash
set -euo pipefail

# Auto-detect FlowCode repo root (works under FlowCode/ or FLOW-CODE/ checkouts).
REPO_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
FFI_DIR="$REPO_DIR/tools/ffi_runtime"
FFI_SRC="$FFI_DIR/flowcode_ffi.c"
TEST_SRC="$FFI_DIR/test_embed.c"
OUT_DIR="$(mktemp -d /tmp/flowcode_ffi_build.XXXXXX)"
trap 'rm -rf "$OUT_DIR"' EXIT

# Build static & versioned shared libraries strictly warning-free under C11
make -s -C "$FFI_DIR" OUT_DIR="$OUT_DIR" all
test -f "$OUT_DIR/libflowcode_ffi.a"
test -f "$OUT_DIR/libflowcode_ffi.so.1.1.0"
test -L "$OUT_DIR/libflowcode_ffi.so.1"
test -L "$OUT_DIR/libflowcode_ffi.so"

# Build ASan/UBSan test executable linked directly against source
gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror -fsanitize=address,undefined \
  "$FFI_SRC" "$TEST_SRC" -o "$OUT_DIR/test_embed_asan"

# Build test executable dynamically linked against versioned libflowcode_ffi.so
gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror \
  "$TEST_SRC" -L"$OUT_DIR" -Wl,-rpath,"$OUT_DIR" -lflowcode_ffi -o "$OUT_DIR/test_embed_so"

# Emit real FLWC v1, FLWC v2, BIT_PROCESS, and NDJSON worker artifacts using active bin/flowc
FLOWC_BIN="$REPO_DIR/bin/flowc"
export FLOW_BIN_DIR="$REPO_DIR/bin"
"$FLOWC_BIN" "$REPO_DIR/examples/phase1/01-hello.flow" "$OUT_DIR/hello.flowc"
"$FLOWC_BIN" "$REPO_DIR/examples/phase3/01-enum-match.flow" "$OUT_DIR/enum.flowc"
"$FLOWC_BIN" "$REPO_DIR/examples/phase4/task_counter/worker.flow" "$OUT_DIR/worker.flowc"
cat > "$OUT_DIR/proc.flow" << 'EOF'
use io
use sys

@main
    ["/bin/true"] -> cmd
    cmd -> sys.run -> _
    "ok" -> io.show
EOF
"$FLOWC_BIN" "$OUT_DIR/proc.flow" "$OUT_DIR/proc.flowc"

"$OUT_DIR/test_embed_asan" "$OUT_DIR/hello.flowc" "$OUT_DIR/enum.flowc" "$OUT_DIR/proc.flowc" "$OUT_DIR/worker.flowc"
LD_LIBRARY_PATH="$OUT_DIR" "$OUT_DIR/test_embed_so" "$OUT_DIR/hello.flowc" "$OUT_DIR/enum.flowc" "$OUT_DIR/proc.flowc" "$OUT_DIR/worker.flowc" >/dev/null
echo "FLOWCODE_FFI_SHARED_SO=PASS"
