#!/bin/sh
set -eu

root_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root_dir"

app_dir="examples/apps/cli-starter"
tmp_dir=$(mktemp -d)
trap 'rm -rf "$tmp_dir"' EXIT HUP INT TERM

./bin/flow fmt --check "$app_dir/src/main.flow"
./bin/flow fmt --check "$app_dir/src/task_summary.flow"
./bin/flow check "$app_dir/src/main.flow"
./bin/flow test "$app_dir/src/task_summary.flow" --json

expected='Tasks: 5 total, 2 complete, 3 remaining'
./bin/flow run "$app_dir/src/main.flow" -- 5 2 > "$tmp_dir/run.out"
printf '%s\n' "$expected" > "$tmp_dir/expected.out"
cmp "$tmp_dir/expected.out" "$tmp_dir/run.out"

./bin/flow build "$app_dir/src/main.flow" -o "$tmp_dir/task-summary" --native
"$tmp_dir/task-summary" 5 2 > "$tmp_dir/native.out"
cmp "$tmp_dir/expected.out" "$tmp_dir/native.out"

if "$tmp_dir/task-summary" 1 2 > "$tmp_dir/invalid.out" 2> "$tmp_dir/invalid.err"; then
  printf '%s\n' "invalid task counts unexpectedly succeeded" >&2
  exit 1
else
  status=$?
fi
test "$status" -eq 2
printf '%s\n' "expected 0 <= completed <= total" > "$tmp_dir/invalid.err.expected"
cmp "$tmp_dir/invalid.err.expected" "$tmp_dir/invalid.err"

if "$tmp_dir/task-summary" invalid 0 > "$tmp_dir/parse.out" 2> "$tmp_dir/parse.err"; then
  printf '%s\n' "invalid integer unexpectedly succeeded" >&2
  exit 1
else
  status=$?
fi
test "$status" -eq 2
printf '%s\n' "total must be a non-negative integer" > "$tmp_dir/parse.err.expected"
cmp "$tmp_dir/parse.err.expected" "$tmp_dir/parse.err"

./bin/flow pkg pack "$app_dir" -o "$tmp_dir/first.flowpkg" \
  --name task-summary --version 0.1.0 --entry src/main.flow --caps 88
./bin/flow pkg pack "$app_dir" -o "$tmp_dir/second.flowpkg" \
  --name task-summary --version 0.1.0 --entry src/main.flow --caps 88
cmp "$tmp_dir/first.flowpkg" "$tmp_dir/second.flowpkg"
./bin/flow pkg verify "$tmp_dir/first.flowpkg"
./bin/flow pkg unpack "$tmp_dir/first.flowpkg" "$tmp_dir/unpacked"
cmp "$app_dir/src/main.flow" "$tmp_dir/unpacked/src/main.flow"
cmp "$app_dir/src/task_summary.flow" "$tmp_dir/unpacked/src/task_summary.flow"

printf '%s\n' "CLI_STARTER_E2E=PASS"
