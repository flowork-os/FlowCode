#!/bin/sh
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/../../.." && pwd)
flowc_bin=${FLOWC_BIN:-"$repo_root/bin/flowc"}
slint_sdk=${FLOWCODE_SLINT_SDK:-"$HOME/.local/slint-cpp/1.19.1"}
build_dir=${FLOWCODE_SLINT_BUILD_DIR:-"${XDG_CACHE_HOME:-$HOME/.cache}/flowcode/slint-host/1.19.1"}
host_bin=${FLOWCODE_SLINT_HOST_BIN:-}
app_dir=${FLOWCODE_APP_DIR:-${FLOWCODE_TASK_COUNTER_APP_DIR:-"$script_dir/../task_counter"}}
app_dir=$(CDPATH= cd -- "$app_dir" && pwd)
worker_src=${FLOWCODE_WORKER_SRC:-"$app_dir/worker.flow"}
ui_file=${FLOWCODE_UI_FILE:-"$app_dir/ui/app.slint"}
worker_bin=$(mktemp "${TMPDIR:-/tmp}/flowcode-task-counter.XXXXXX")
trap 'rm -f "$worker_bin"' EXIT HUP INT TERM

if [ ! -x "$flowc_bin" ]; then
  printf 'FlowCode compiler is not executable: %s\n' "$flowc_bin" >&2
  exit 1
fi
if [ ! -f "$worker_src" ] || [ ! -f "$ui_file" ]; then
  printf 'App is missing worker or UI files: %s\n' "$app_dir" >&2
  exit 1
fi
"$flowc_bin" build "$worker_src" -o "$worker_bin" --native
if [ -z "$host_bin" ]; then
  host_bin="$build_dir/flowcode_slint_host"
  if [ ! -f "$slint_sdk/lib/cmake/Slint/SlintConfig.cmake" ]; then
    printf 'Slint C++ SDK 1.19.1 was not found: %s\n' "$slint_sdk" >&2
    exit 1
  fi
  mkdir -p "$build_dir"
  cmake -S "$script_dir" -B "$build_dir" \
    -DCMAKE_PREFIX_PATH="$slint_sdk" \
    -DCMAKE_CXX_FLAGS="${CXXFLAGS:-}" \
    -DCMAKE_BUILD_TYPE=Release
  cmake --build "$build_dir" --parallel
fi
if [ ! -x "$host_bin" ]; then
  printf 'Slint host build did not produce an executable: %s\n' "$host_bin" >&2
  exit 1
fi
"$host_bin" "$worker_bin" "$ui_file"
