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

Packages use `flowapp.toml` fields `name`, `entry`, `worker`, and `ui`, and must declare exactly `stdin` and `stdout` for this bridge. Install, launch, relaunch, or uninstall by app name:

```sh
./bin/flow pkg pack examples/phase4/task_counter -o /tmp/task_counter.flowpkg \
  --name task_counter --version 0.1.0 --entry flowapp.toml --caps 12
examples/phase4/task_counter_host/appctl.sh install /tmp/task_counter.flowpkg
env -u LD_PRELOAD examples/phase4/task_counter_host/appctl.sh launch task_counter
examples/phase4/task_counter_host/appctl.sh uninstall task_counter
```

The controller's package and manifest checks are preflight validation only. They are not publisher authentication, privilege isolation, or an OS sandbox. Only install packages from trusted sources.

## Acceptance

Run `scripts/check_slint_apps.sh` to build the host and verify both the task-counter and reading-sessions apps: FlowCode formatting, `flow check` and VM output, native worker builds, dynamic Slint loading, callback dispatch, NDJSON state updates, graceful shutdown, package install/launch/relaunch/uninstall, and package-metadata-selected UI paths.
