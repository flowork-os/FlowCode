# FlowCode Slint Host

This directory contains the reusable Linux desktop adapter for FlowCode apps. The host is C++20 and uses the Slint C++ interpreter SDK to load a package's `.slint` UI at runtime. App business logic and the NDJSON worker remain FlowCode programs; Rust is not used.

## Requirements

- Linux x86-64
- CMake 3.21 or newer
- A C++20 compiler
- Slint C++ SDK 1.19.1, installed at `$HOME/.local/slint-cpp/1.19.1` by default
- The FlowCode `bin/flow` and `bin/flowc` tools

Override the SDK path with `FLOWCODE_SLINT_SDK`. The host build uses the SDK's CMake package and shared runtime library.

## Shared UI and worker contract

Each app manifest names its FlowCode worker and Slint UI. The UI exports these properties:

- `total`, `done`: integer state values
- `summary`, `error`: string state and diagnostic values

It also declares `add_task`, `complete_task`, and `close_app` callbacks. The host maps those callbacks to worker events and owns worker startup, NDJSON request correlation, property updates, and graceful shutdown. Workers return the response/state envelope described in [`../task_counter/IPC_PROTOCOL.md`](../task_counter/IPC_PROTOCOL.md). Apps can present their own labels and summary text while implementing this stable bridge v1.

## Run and install

From the repository root, run an app directly with a graphical session:

```sh
env -u LD_PRELOAD FLOWC_BIN=./bin/flowc \
  examples/phase4/task_counter_host/run.sh
```

`run.sh` compiles the worker to a temporary native executable and builds the C++ host under `${XDG_CACHE_HOME:-$HOME/.cache}/flowcode/slint-host/1.19.1`. Set `FLOWCODE_APP_DIR`, `FLOWCODE_WORKER_SRC`, and `FLOWCODE_UI_FILE` to run a different app.

Packages use `flowapp.toml` fields `name`, `entry`, `worker`, and `ui`, and must declare exactly `stdin` and `stdout` for this bridge. Installation requires a signed FLPK v2 package and a configured trust database; unsigned, untrusted, or revoked signers are rejected. Set up a release key and add its public key to the local trust database through a trusted channel:

```sh
verifier=tools/flpk_crypto/flowpkg_ed25519
trust_db="$HOME/.config/flowcode/trust.db"
umask 077
mkdir -p "$(dirname "$trust_db")"
"$verifier" keygen 1 "$HOME/.config/flowcode/release.priv" "$HOME/.config/flowcode/release.pub"
"$verifier" trust-add "$trust_db" "$HOME/.config/flowcode/release.pub" "flowcode-release-v1"

./bin/flow pkg pack examples/phase4/task_counter -o /tmp/task_counter.flowpkg \
  --name task_counter --version 0.1.0 --entry flowapp.toml --caps 12
"$verifier" sign-key "$HOME/.config/flowcode/release.priv" \
  /tmp/task_counter.flowpkg /tmp/task_counter-signed.flowpkg
FLOWCODE_TRUST_DB="$trust_db" FLOWCODE_PACKAGE_VERIFIER="$verifier" \
  examples/phase4/task_counter_host/appctl.sh install /tmp/task_counter-signed.flowpkg
env -u LD_PRELOAD examples/phase4/task_counter_host/appctl.sh launch task_counter
examples/phase4/task_counter_host/appctl.sh uninstall task_counter
```

Keep the private signing key secret and back up the trust database securely. `keygen` creates a new private-key file with mode `0600` and refuses to overwrite an existing key path; protect its parent directory as well. The trust database must be populated with publisher keys obtained through a trusted out-of-band process; do not add a package's public key to the trust database merely because it was shipped beside that package. Set `FLOWCODE_TRUST_DB` and, when needed, `FLOWCODE_PACKAGE_VERIFIER` for every installation.

The controller verifies signature and signer trust before inspection and again while unpacking a private staging copy. It rejects unsigned downgrades and untrusted or revoked signers. Package/manifest/capability checks are still preflight validation, not privilege isolation or an OS sandbox: native workers execute with the user's permissions. Only install trusted packages and use OS-level isolation for untrusted code.

## Acceptance

Run `scripts/check_slint_apps.sh` to build the host and verify both the task-counter and reading-sessions apps: FlowCode formatting, `flow check` and VM output, native worker builds, dynamic Slint loading, callback dispatch, NDJSON state updates, graceful shutdown, trusted signed-package install, rejection of unsigned/untrusted/revoked packages and invalid capability declarations, launch/relaunch/uninstall, and package-metadata-selected UI paths.
