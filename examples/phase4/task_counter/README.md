# FlowCode Task Counter (Phase 4 Example)

This Flowork OS app keeps its manifest, FlowCode logic, native worker, and Slint UI in one package:

- `flowapp.toml`: app name, logic entry point, worker/UI paths, and required `stdin`/`stdout` capabilities.
- `main.flow`: task-counter state and business logic.
- `worker.flow`: NDJSON worker used by the native host.
- `ui/app.slint`: Slint UI with Add, Complete, Close, and worker-error controls.
- `../task_counter_host/`: reusable C++20/Slint host and manifest-driven package lifecycle controller.

The native GUI host is a separate C++20 adapter using the Slint C++ interpreter SDK 1.19.1. It is not part of FlowCode's eight static binaries and does not add Rust to the app workflow.

From the repository root, build a package with the capability mask for stdin (bit 2) and stdout (bit 3), then install and launch it:

```sh
./bin/flow pkg pack examples/phase4/task_counter -o /tmp/task_counter.flowpkg \
  --name task_counter --version 0.1.0 --entry flowapp.toml --caps 12
examples/phase4/task_counter_host/appctl.sh install /tmp/task_counter.flowpkg
env -u LD_PRELOAD examples/phase4/task_counter_host/appctl.sh launch
```

Close the window and run `appctl.sh launch task_counter` again to verify a restart. Uninstall with:

```sh
examples/phase4/task_counter_host/appctl.sh uninstall task_counter
```

The installer verifies and safely unpacks the archive, validates its name and exact capability mask alongside the manifest paths and declarations, and installs under `$HOME/.local/share/flowcode/apps/task_counter` by default. Set `FLOWCODE_APP_HOME` to use a different absolute directory. These checks are a preflight contract, not an OS sandbox.

Only install packages from trusted sources. FLPK integrity checks and this sample's capability preflight do not authenticate the publisher or restrict the native worker's OS privileges.

The Slint C++ SDK 1.19.1 and build requirements, shared bridge contract, and reusable launcher are documented in [`../task_counter_host/README.md`](../task_counter_host/README.md). `bridge.mjs` remains the deterministic IPC test.
