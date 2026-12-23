# FlowCode Task Counter (Phase 4 Example)

This Flowork OS app keeps its manifest, FlowCode logic, native worker, and Slint UI in one package:

- `flowapp.toml`: app name, logic entry point, worker/UI paths, and required `stdin`/`stdout` capabilities.
- `main.flow`: task-counter state and business logic.
- `worker.flow`: NDJSON worker used by the native host.
- `ui/app.slint`: Slint UI with Add, Complete, Close, and worker-error controls.
- `../task_counter_host/`: reusable C++20/Slint host and manifest-driven package lifecycle controller.

The native GUI host is a separate C++20 adapter using the Slint C++ interpreter SDK 1.19.1. It is not part of FlowCode's eight static binaries and does not add Rust to the app workflow.

From the repository root, build and sign a package with the capability mask for stdin (bit 2) and stdout (bit 3), then install it using a configured trust database:

```sh
verifier=tools/flpk_crypto/flowpkg_ed25519
trust_db="$HOME/.config/flowcode/trust.db"
./bin/flow pkg pack examples/phase4/task_counter -o /tmp/task_counter.flowpkg \
  --name task_counter --version 0.1.0 --entry flowapp.toml --caps 12
"$verifier" sign-key "$HOME/.config/flowcode/release.priv" \
  /tmp/task_counter.flowpkg /tmp/task_counter-signed.flowpkg
FLOWCODE_TRUST_DB="$trust_db" FLOWCODE_PACKAGE_VERIFIER="$verifier" \
  examples/phase4/task_counter_host/appctl.sh install /tmp/task_counter-signed.flowpkg
env -u LD_PRELOAD examples/phase4/task_counter_host/appctl.sh launch
```

Close the window and run `appctl.sh launch task_counter` again to verify a restart. Uninstall with:

```sh
examples/phase4/task_counter_host/appctl.sh uninstall task_counter
```

The installer requires a signature from a key already trusted in `FLOWCODE_TRUST_DB`; it rejects unsigned, untrusted, or revoked packages. It safely unpacks the verified archive, validates its name and exact capability mask alongside the manifest paths and declarations, and installs under `$HOME/.local/share/flowcode/apps/task_counter` by default. Set `FLOWCODE_APP_HOME` to use a different absolute directory. These checks are a preflight contract, not an OS sandbox.

Initialize the trust database with publisher public keys obtained through a trusted out-of-band channel as documented in [`../task_counter_host/README.md`](../task_counter_host/README.md). Never install a package's public key into the trust database just because it arrived with the package. Signature verification authenticates package provenance but does not restrict the native worker's OS privileges.

The Slint C++ SDK 1.19.1 and build requirements, shared bridge contract, and reusable launcher are documented in [`../task_counter_host/README.md`](../task_counter_host/README.md). `bridge.mjs` remains the deterministic IPC test.
