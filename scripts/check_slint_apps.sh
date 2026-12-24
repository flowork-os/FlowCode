#!/bin/sh
set -eu

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
flow_bin=${FLOW_BIN:-"$repo_root/bin/flow"}
flowc_bin=${FLOWC_BIN:-"$repo_root/bin/flowc"}
flow_fmt_bin=${FLOW_FMT_BIN:-"$repo_root/bin/flow_fmt"}
package_verifier=${FLOWCODE_PACKAGE_VERIFIER:-"$repo_root/tools/flpk_crypto/flowpkg_ed25519"}
host_src="$repo_root/examples/phase4/task_counter_host"
slint_sdk=${FLOWCODE_SLINT_SDK:-"$HOME/.local/slint-cpp/1.19.1"}
tmp_dir=$(mktemp -d "${TMPDIR:-/tmp}/flowcode-slint-apps.XXXXXX")
trap 'rm -rf -- "$tmp_dir"' EXIT HUP INT TERM
gui_test=0
if [ -n "${DISPLAY:-}" ] && command -v xdotool >/dev/null 2>&1 \
  && command -v xdpyinfo >/dev/null 2>&1 \
  && xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
  gui_test=1
fi

for tool in "$flow_bin" "$flowc_bin" "$flow_fmt_bin"; do
  if [ ! -x "$tool" ]; then
    printf 'required FlowCode tool is not executable: %s\n' "$tool" >&2
    exit 1
  fi
done
if [ ! -x "$package_verifier" ]; then
  printf 'required FLPK signature verifier is not executable: %s\n' "$package_verifier" >&2
  exit 1
fi
if [ ! -f "$slint_sdk/lib/cmake/Slint/SlintConfig.cmake" ]; then
  printf 'Slint C++ SDK 1.19.1 was not found: %s\n' "$slint_sdk" >&2
  exit 1
fi

cmake -S "$host_src" -B "$tmp_dir/host-build" \
  -DCMAKE_PREFIX_PATH="$slint_sdk" \
  -DCMAKE_CXX_FLAGS="${CXXFLAGS:-}" \
  -DCMAKE_BUILD_TYPE=Release
cmake --build "$tmp_dir/host-build" --parallel
host_bin="$tmp_dir/host-build/flowcode_slint_host"

release_private="$tmp_dir/release.priv"
release_public="$tmp_dir/release.pub"
untrusted_private="$tmp_dir/untrusted.priv"
untrusted_public="$tmp_dir/untrusted.pub"
trust_db="$tmp_dir/trust.db"
revoked_trust_db="$tmp_dir/revoked-trust.db"
release_key_info=$("$package_verifier" keygen 1 "$release_private" "$release_public")
release_key_id=$(printf '%s\n' "$release_key_info" | sed -n 's/.*key_id=\([0-9a-f]*\).*/\1/p')
[ -n "$release_key_id" ]
[ "$(stat -c '%a' "$release_private")" = 600 ]
printf 'do-not-overwrite\n' > "$tmp_dir/existing.priv"
if "$package_verifier" keygen 1 "$tmp_dir/existing.priv" "$tmp_dir/existing.pub" >/dev/null 2>&1; then
  printf 'keygen overwrote an existing private-key path\n' >&2
  exit 1
fi
printf 'do-not-overwrite\n' > "$tmp_dir/existing.expected"
cmp "$tmp_dir/existing.expected" "$tmp_dir/existing.priv"
"$package_verifier" keygen 1 "$untrusted_private" "$untrusted_public" >/dev/null
[ "$(stat -c '%a' "$untrusted_private")" = 600 ]
"$package_verifier" trust-add "$trust_db" "$release_public" "test-release-key" >/dev/null
cp "$trust_db" "$revoked_trust_db"
"$package_verifier" trust-revoke "$revoked_trust_db" "$release_key_id" >/dev/null

mock_host="$tmp_dir/mock-host"
cat > "$mock_host" <<'SH'
#!/bin/sh
set -eu
[ "$#" -eq 2 ]
[ -x "$1" ]
[ -f "$2" ]
printf '%s\n' "$2" >> "$FLOWCODE_HOST_TEST_LOG"
SH
chmod +x "$mock_host"

launch_and_close() {
  name=$1
  title=$2
  host_mode=${3:-override}
  log="$tmp_dir/$name-gui.log"
  if [ "$host_mode" = build ]; then
    host_setting="FLOWCODE_SLINT_BUILD_DIR=$tmp_dir/runsh-build"
  else
    host_setting="FLOWCODE_SLINT_HOST_BIN=$host_bin"
  fi
  timeout 20 env -u LD_PRELOAD \
    FLOW_BIN="$flow_bin" FLOWC_BIN="$flowc_bin" \
    FLOWCODE_APP_HOME="$app_home" "$host_setting" \
    "$host_src/appctl.sh" launch "$name" > "$log" 2>&1 &
  launcher_pid=$!
  window_id=
  attempt=0
  while [ "$attempt" -lt 100 ]; do
    window_id=$(xdotool search --onlyvisible --name "^$title$" 2>/dev/null | head -n 1 || true)
    [ -n "$window_id" ] && break
    if ! kill -0 "$launcher_pid" 2>/dev/null; then
      break
    fi
    attempt=$((attempt + 1))
    sleep 0.1
  done
  if [ -z "$window_id" ]; then
    kill "$launcher_pid" 2>/dev/null || true
    wait "$launcher_pid" 2>/dev/null || true
    cat "$log" >&2
    printf 'GUI window did not appear for %s\n' "$name" >&2
    return 1
  fi
  geometry=$(xdotool getwindowgeometry --shell "$window_id")
  window_width=$(printf '%s\n' "$geometry" | sed -n 's/^WIDTH=//p')
  window_height=$(printf '%s\n' "$geometry" | sed -n 's/^HEIGHT=//p')
  click_x=$((window_width * 85 / 100))
  click_y=$((window_height * 78 / 100))
  xdotool windowactivate --sync "$window_id"
  xdotool mousemove --window "$window_id" "$click_x" "$click_y" click 1
  if ! wait "$launcher_pid"; then
    cat "$log" >&2
    printf 'GUI app failed to close cleanly: %s\n' "$name" >&2
    return 1
  fi
}

for name in task_counter reading_sessions; do
  app_dir="$repo_root/examples/phase4/$name"
  worker="$tmp_dir/$name-worker"
  package="$tmp_dir/$name.flowpkg"
  unsigned_package="$tmp_dir/$name-unsigned.flowpkg"
  bad_package="$tmp_dir/$name-no-stdio.flowpkg"
  untrusted_package="$tmp_dir/$name-untrusted.flowpkg"
  app_home="$tmp_dir/apps"
  ui="$app_dir/ui/app.slint"
  if [ "$name" = task_counter ]; then
    window_title="FlowCode Task Counter"
  else
    window_title="FlowCode Reading Sessions"
  fi

  "$flow_fmt_bin" --check "$app_dir/main.flow"
  "$flow_fmt_bin" --check "$app_dir/worker.flow"
  "$flow_bin" check "$app_dir/main.flow"
  "$flow_bin" run "$app_dir/main.flow" > "$tmp_dir/$name-run.out"
  if [ "$name" = task_counter ]; then
    expected="total=2 done=1 remaining=1"
  else
    expected="sessions=2 finished=1 remaining=1"
  fi
  printf '%s\n' "$expected" > "$tmp_dir/$name-expected.out"
  cmp "$tmp_dir/$name-expected.out" "$tmp_dir/$name-run.out"
  "$flowc_bin" build "$app_dir/worker.flow" -o "$worker" --native
  env -u LD_PRELOAD "$host_bin" --ui-smoke "$worker" "$ui"

  "$flow_bin" pkg pack "$app_dir" -o "$unsigned_package" \
    --name "$name" --version 0.1.0 --entry flowapp.toml --caps 12
  "$package_verifier" sign-key "$release_private" "$unsigned_package" "$package" >/dev/null
  bad_unsigned="$tmp_dir/$name-no-stdio-unsigned.flowpkg"
  "$flow_bin" pkg pack "$app_dir" -o "$bad_unsigned" \
    --name "$name" --version 0.1.0 --entry flowapp.toml --caps 0
  "$package_verifier" sign-key "$release_private" "$bad_unsigned" "$bad_package" >/dev/null
  "$package_verifier" sign-key "$untrusted_private" "$unsigned_package" "$untrusted_package" >/dev/null

  if FLOWCODE_APP_HOME="$app_home" "$host_src/appctl.sh" install "$package"; then
    printf 'controller accepted installation without an explicit trust database: %s\n' "$name" >&2
    exit 1
  fi
  if FLOWCODE_TRUST_DB="$trust_db" FLOWCODE_PACKAGE_VERIFIER="$package_verifier" \
    FLOWCODE_APP_HOME="$app_home" "$host_src/appctl.sh" install "$unsigned_package"; then
    printf 'controller accepted an unsigned downgrade: %s\n' "$name" >&2
    exit 1
  fi
  if FLOWCODE_TRUST_DB="$trust_db" FLOWCODE_PACKAGE_VERIFIER="$package_verifier" \
    FLOWCODE_APP_HOME="$app_home" "$host_src/appctl.sh" install "$untrusted_package"; then
    printf 'controller accepted a package from an untrusted signer: %s\n' "$name" >&2
    exit 1
  fi
  if FLOWCODE_TRUST_DB="$revoked_trust_db" FLOWCODE_PACKAGE_VERIFIER="$package_verifier" \
    FLOWCODE_APP_HOME="$app_home" "$host_src/appctl.sh" install "$package"; then
    printf 'controller accepted a package signed by a revoked key: %s\n' "$name" >&2
    exit 1
  fi
  if FLOWCODE_TRUST_DB="$trust_db" FLOWCODE_PACKAGE_VERIFIER="$package_verifier" \
    FLOWCODE_APP_HOME="$app_home" "$host_src/appctl.sh" install "$bad_package"; then
    printf 'controller accepted a package without required pipe capabilities: %s\n' "$name" >&2
    exit 1
  fi
  [ ! -e "$app_home/$name" ]
  FLOWCODE_TRUST_DB="$trust_db" FLOWCODE_PACKAGE_VERIFIER="$package_verifier" \
    FLOWCODE_APP_HOME="$app_home" sh "$host_src/appctl.sh" install "$package"
  grep -Fqx "flowcode-app-v1" "$app_home/$name/.flowcode-install"
  grep -Fqx "$name" "$app_home/$name/.flowcode-install"

  : > "$tmp_dir/launches"
  FLOW_BIN="$flow_bin" FLOWC_BIN="$flowc_bin" \
    FLOWCODE_APP_HOME="$app_home" FLOWCODE_SLINT_HOST_BIN="$mock_host" \
    FLOWCODE_HOST_TEST_LOG="$tmp_dir/launches" \
    sh "$host_src/appctl.sh" launch "$name"
  FLOW_BIN="$flow_bin" FLOWC_BIN="$flowc_bin" \
    FLOWCODE_APP_HOME="$app_home" FLOWCODE_SLINT_HOST_BIN="$mock_host" \
    FLOWCODE_HOST_TEST_LOG="$tmp_dir/launches" \
    sh "$host_src/appctl.sh" launch "$name"
  [ "$(wc -l < "$tmp_dir/launches")" -eq 2 ]
    ui_rel=$(sed -n 's/^ui = "\(.*\)"$/\1/p' "$app_dir/flowapp.toml")
    printf '%s\n%s\n' "$app_home/$name/$ui_rel" "$app_home/$name/$ui_rel" \
      > "$tmp_dir/expected-launches"
    cmp "$tmp_dir/expected-launches" "$tmp_dir/launches"

    if [ "$gui_test" -eq 1 ]; then
      launch_and_close "$name" "$window_title" build
      launch_and_close "$name" "$window_title"
    fi

    FLOWCODE_APP_HOME="$app_home" sh "$host_src/appctl.sh" uninstall "$name"
    [ ! -e "$app_home/$name" ]
done

if [ "$gui_test" -eq 1 ]; then
    printf 'SLINT_GUI_LIVE_TEST=PASS apps=2 graceful_close_relaunch=verified\n'
else
    printf 'SLINT_GUI_LIVE_TEST=SKIP no accessible display or xdotool\n'
fi
printf 'SLINT_APPS_E2E=PASS apps=2 launch_relaunch_install_uninstall=verified\n'
