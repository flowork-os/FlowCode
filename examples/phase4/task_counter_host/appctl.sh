#!/bin/sh
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/../../.." && pwd)
flow_bin=${FLOW_BIN:-"$repo_root/bin/flow"}
package_verifier=${FLOWCODE_PACKAGE_VERIFIER:-"$repo_root/tools/flpk_crypto/flowpkg_ed25519"}
: "${HOME:?HOME must be set}"
app_home=${FLOWCODE_APP_HOME:-"$HOME/.local/share/flowcode/apps"}
trust_db=${FLOWCODE_TRUST_DB:-}
app_dir=
stage=
app_name=
app_worker=
app_ui=

usage() {
  printf 'usage: %s install <package.flowpkg> | launch [app_name] | uninstall [app_name]\n' "$0" >&2
  exit 2
}

fail() {
  printf 'FlowCode app: %s\n' "$1" >&2
  exit 1
}

cleanup_stage() {
  if [ -n "$stage" ] && [ -d "$stage" ]; then
    rm -rf -- "$stage"
  fi
}

validate_app() {
  python3 - "$1" "$2" <<'PY'
import pathlib
import re
import sys
import tomllib

root = pathlib.Path(sys.argv[1])
expected_name = sys.argv[2]
manifest_path = root / "flowapp.toml"
try:
    manifest = tomllib.loads(manifest_path.read_text(encoding="utf-8"))
except (OSError, UnicodeError, tomllib.TOMLDecodeError) as error:
    print(f"invalid app manifest: {error}", file=sys.stderr)
    raise SystemExit(1)

name = manifest.get("name")
if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", name):
    print("invalid app name", file=sys.stderr)
    raise SystemExit(1)
if expected_name and name != expected_name:
    print(f"manifest app name does not match package name {expected_name!r}", file=sys.stderr)
    raise SystemExit(1)

root = root.resolve(strict=True)
paths = {}
for key in ("entry", "worker", "ui"):
    value = manifest.get(key)
    if (
        not isinstance(value, str)
        or not value
        or value.startswith("/")
        or "\\" in value
        or any(part in ("", ".", "..") for part in value.split("/"))
        or not re.fullmatch(r"[A-Za-z0-9_./-]+", value)
    ):
        print(f"invalid app {key} path", file=sys.stderr)
        raise SystemExit(1)
    candidate = root.joinpath(*value.split("/"))
    current = root
    for part in value.split("/"):
        current = current / part
        if current.is_symlink():
            print(f"app {key} path must not contain symlinks", file=sys.stderr)
            raise SystemExit(1)
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root)
    except (OSError, ValueError):
        print(f"app {key} path escapes the package or does not exist", file=sys.stderr)
        raise SystemExit(1)
    if not resolved.is_file():
        print(f"app {key} path is not a regular file", file=sys.stderr)
        raise SystemExit(1)
    paths[key] = value

capabilities = manifest.get("capabilities")
if not isinstance(capabilities, list) or any(not isinstance(value, str) for value in capabilities):
    print("invalid app capabilities list", file=sys.stderr)
    raise SystemExit(1)
if len(set(capabilities)) != len(capabilities):
    print("duplicate app capability", file=sys.stderr)
    raise SystemExit(1)
available = {"stdin", "stdout"}
requested = set(capabilities)
unsupported = sorted(requested - available)
missing = sorted(available - requested)
for capability in unsupported + missing:
    print(f"unsupported_capability:{capability}", file=sys.stderr)
if unsupported or missing:
    raise SystemExit(1)

host = manifest.get("host", "slint")
if not isinstance(host, str) or host not in ("slint", "flutter", "tauri"):
    print(f"invalid app host: {host!r}", file=sys.stderr)
    raise SystemExit(1)
if host != "slint":
    print(f"unsupported_host:{host}", file=sys.stderr)
    raise SystemExit(1)

print("\t".join((name, paths["worker"], paths["ui"])))
PY
}

is_installed_app() {
  [ -d "$app_dir" ] \
    && [ ! -L "$app_dir" ] \
    && [ -f "$app_dir/.flowcode-install" ] \
    && grep -Fqx 'flowcode-app-v1' "$app_dir/.flowcode-install" \
    && [ "$(sed -n '2p' "$app_dir/.flowcode-install")" = "$app_name" ]
}

[ "$#" -ge 1 ] || usage
command=$1
shift

case "$command" in
  install)
    [ "$#" -eq 1 ] || usage
    [ -x "$flow_bin" ] || fail "FlowCode CLI is not executable: $flow_bin"
    [ -n "$trust_db" ] || fail "set FLOWCODE_TRUST_DB to a configured package trust database"
    case "$trust_db" in
      /*) ;;
      *) fail "FLOWCODE_TRUST_DB must be an absolute path" ;;
    esac
    [ -f "$trust_db" ] && [ -r "$trust_db" ] \
      || fail "package trust database is missing or unreadable: $trust_db"
    [ -x "$package_verifier" ] \
      || fail "FLPK signature verifier is not executable: $package_verifier"
    case "$app_home" in
      /*) ;;
      *) fail "FLOWCODE_APP_HOME must be an absolute path" ;;
    esac
    [ "$app_home" != "/" ] || fail "refusing to use / as FLOWCODE_APP_HOME"
    mkdir -p "$app_home"
    app_home=$(CDPATH= cd -- "$app_home" && pwd -P)
    stage=$(mktemp -d "$app_home/.flowcode-install.XXXXXX")
    trap cleanup_stage EXIT
    trap 'exit 129' HUP
    trap 'exit 130' INT
    trap 'exit 143' TERM
    package_copy="$stage/package.flowpkg"
    unpack_dir="$stage/unpacked"
    cp -- "$1" "$package_copy" || fail "cannot copy package into private staging area"
    "$flow_bin" pkg verify "$package_copy" \
      --trust "$trust_db" --verifier "$package_verifier"
    package_info=$(
      "$flow_bin" pkg inspect "$package_copy" \
        --trust "$trust_db" --verifier "$package_verifier"
    )
    app_name=$(printf '%s\n' "$package_info" | sed -n 's/^name: //p')
    [ -n "$app_name" ] || fail "package metadata has no app name"
    case "$app_name" in
      [a-z]*) ;;
      *) fail "invalid package app name: $app_name" ;;
    esac
    printf '%s\n' "$app_name" | grep -Eq '^[a-z][a-z0-9_]{0,62}$' \
      || fail "invalid package app name: $app_name"
    app_dir="$app_home/$app_name"
    if [ -e "$app_dir" ] || [ -L "$app_dir" ]; then
      fail "$app_name is already installed; uninstall it before replacing"
    fi
    printf '%s\n' "$package_info" | grep -Eq '^format: FLPK v[12] .*caps=12\)$' \
      || fail "unsupported_capability:package_caps"
    mkdir "$unpack_dir"
    "$flow_bin" pkg unpack "$package_copy" "$unpack_dir" \
      --trust "$trust_db" --verifier "$package_verifier"
    app_info=$(validate_app "$unpack_dir" "$app_name") \
      || fail "package failed manifest or capability validation"
    app_info_ifs=$(printf '\t')
    IFS=$app_info_ifs read -r app_name app_worker app_ui <<EOF
$app_info
EOF
    printf 'flowcode-app-v1\n%s\n' "$app_name" > "$unpack_dir/.flowcode-install"
    mv -- "$unpack_dir" "$app_dir"
    rm -- "$package_copy"
    rmdir -- "$stage"
    stage=
    printf 'installed %s -> %s\n' "$app_name" "$app_dir"
    ;;
  launch)
    [ "$#" -le 1 ] || usage
    app_name=${1:-task_counter}
    printf '%s\n' "$app_name" | grep -Eq '^[a-z][a-z0-9_]{0,62}$' \
      || fail "invalid app name: $app_name"
    [ -d "$app_home" ] || fail "no installed applications at $app_home"
    app_home=$(CDPATH= cd -- "$app_home" && pwd -P)
    app_dir="$app_home/$app_name"
    is_installed_app || fail "$app_name is not installed by this controller"
    app_info=$(validate_app "$app_dir" "$app_name") \
      || fail "installed app failed manifest or capability validation"
    app_info_ifs=$(printf '\t')
    IFS=$app_info_ifs read -r app_name app_worker app_ui <<EOF
$app_info
EOF
    FLOWCODE_APP_DIR="$app_dir" \
      FLOWCODE_WORKER_SRC="$app_dir/$app_worker" \
      FLOWCODE_UI_FILE="$app_dir/$app_ui" \
      FLOWC_BIN=${FLOWC_BIN:-"$repo_root/bin/flowc"} \
      exec "$script_dir/run.sh"
    ;;
  uninstall)
    [ "$#" -le 1 ] || usage
    app_name=${1:-task_counter}
    printf '%s\n' "$app_name" | grep -Eq '^[a-z][a-z0-9_]{0,62}$' \
      || fail "invalid app name: $app_name"
    [ -d "$app_home" ] || fail "no installed applications at $app_home"
    app_home=$(CDPATH= cd -- "$app_home" && pwd -P)
    app_dir="$app_home/$app_name"
    is_installed_app || fail "$app_name is not installed by this controller"
    rm -rf -- "$app_dir"
    printf 'uninstalled %s from %s\n' "$app_name" "$app_dir"
    ;;
  *)
    usage
    ;;
esac
