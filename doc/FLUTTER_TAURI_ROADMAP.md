# FlowCode Roadmap — External GUI Host Support: Flutter & Tauri

> **Status:** In progress (**FT-0** & **FT-T3.1** complete; Flutter/Tauri native adapters await SDKs).
> This document defines a pragmatic, dependency-ordered plan to support **Flutter** and **Tauri** as optional external GUI hosts alongside FlowCode's primary **C++20 / Slint 1.19.1** host.

---

## Policy & Scope Boundary

FlowCode's core repository policy keeps the compiler (`compiler_fc/`) and the 9 static Linux `x86_64` toolchain binaries (`bin/`) **zero-dependency** and free of Rust or Dart toolchains.

To support Flutter and Tauri cleanly without breaking that boundary:
1. **Slint (C++20)** remains the primary bundled GUI host for Flowork OS.
2. **Flutter (Dart)** and **Tauri (Rust + WebView)** live strictly as **opt-in external host adapters** (e.g., under `examples/apps/` or separate companion packages), consuming FlowCode via **stable public boundaries only**:
   - **Boundary 1 (Recommended first):** Native FlowCode worker binary communicating over **NDJSON Bridge v1** (`stdin`/`stdout` pipes, see `examples/phase4/task_counter/IPC_PROTOCOL.md`).
   - **Boundary 2 (High-throughput in-process):** Shared C ABI library implementing `doc/ffi-c/flowcode_ffi.h` (`tools/ffi_runtime/`).
   - **Boundary 3 (Zero-IPC pure logic):** WebAssembly modules emitted by self-hosted `bin/flow_wasm` (OS capabilities denied with `ERR_UNSUPPORTED_CAP = -101`).
3. **Security distinction:** Manifest capability checks and Ed25519 signature verification (`FLPK` v2) validate provenance and preflight intent; they are **not** an OS sandbox for native worker binaries.

---

## What Works Today vs. What Is Blocked

| Capability | Status Today | Unblocking Prerequisite |
|---|---|---|
| Linux `x86_64` FlowCode worker binary + NDJSON pipes | **Ready now** | None (reuse `examples/phase4/task_counter/IPC_PROTOCOL.md`) |
| Flutter Linux desktop calling FlowCode sidecar (FT-F1) | **Ready to implement** | Flutter SDK installed in developer/CI host |
| Tauri v2 Linux desktop calling FlowCode `externalBin` sidecar (FT-T1) | **Ready to implement** | Rust/Cargo + Tauri v2 + WebKitGTK in developer/CI host |
| Pure-compute WASM in Flutter Web / Tauri WebView (FT-F4 / FT-T3) | **Prototype-ready** | `bin/flow_wasm` works for core `i64`/`f64`/lists/maps/obj/GC |
| In-process C FFI library (`dart:ffi` / Rust crate, FT-F2 / FT-T2) | **Ready now (ABI v2)** | `tools/ffi_runtime/` builds `libflowcode_ffi.so.1.1.0` (`.so.1` soname) |
| FlowCode calling *back* into Dart/Rust/JS | **Deferred (`#029`)** | Batch B8 FFI syntax & host capability model |
| Android / iOS / macOS / Windows native targets | **Deferred (Phase 6)** | Native codegen & runtime syscall ports in `PORTABILITY_MATRIX.md` |

---

## Shared Foundation — Phase FT-0 (Host-Agnostic Core)

- [x] **FT-0.1 — Generalize Desktop Bridge v1 Spec:** published host-neutral [DESKTOP_BRIDGE_V1.md](./DESKTOP_BRIDGE_V1.md) extracting framing rules from `examples/phase4/task_counter/IPC_PROTOCOL.md` (safe integer `id`, max 32 in-flight, max 64 KiB line, `init`/`cancel`/`shutdown`, 2s graceful exit, caps mask `12`).
- [x] **FT-0.2 — Generalize `flowapp.toml` Host Field:** added optional `host = "slint" | "flutter" | "tauri"` (default `"slint"`) to `task_counter` & `reading_sessions` manifests and strict validation in `examples/phase4/task_counter_host/appctl.sh` (`5/5` positive/negative checks OK).
- [x] **FT-0.3 — Stabilize C Embedding ABI (`libflowcode_ffi`):** added `tools/ffi_runtime/Makefile` (`libflowcode_ffi.a`, versioned `libflowcode_ffi.so.1.1.0`, soname `.so.1`, symlink `.so`; upgraded cleanly from `1.0.0` in `PI-2`) and made `tools/ffi_runtime/build_and_test.sh` portable across `FlowCode/`/`FLOW-CODE/` (`FLOWCODE_FFI_EMBED=PASS`, `FLOWCODE_FFI_SHARED_SO=PASS`).
- [x] **FT-0.4 — Define Shared Conformance Harness:** added `scripts/check_desktop_bridge.py` verifying manifest schema, negative manifest rejection, native worker NDJSON correlation, `invalid_json`/`unknown_event` resilience, 64 KiB guard, `shutdown` exit `0`, and runaway exit `98` (`DESKTOP_BRIDGE_V1_CONFORMANCE=PASS`).

---

## Track A — Flutter Support

### FT-F1 — Sidecar Worker Bridge (Linux Desktop, Fastest Path)
*Prerequisite: FT-0.1, Flutter SDK (Linux desktop).*
- [ ] **FT-F1.1 — Create `flowcode_bridge` Dart package:** wrap `Process.start` to launch a compiled native FlowCode worker binary over `stdin`/`stdout` NDJSON with typed `Stream`/`Future` request correlation (`id` mapping), 32 in-flight cap, line-length guard (`64 KiB`), request cancellation, and 2-second graceful `shutdown` + SIGTERM/SIGKILL fallback.
- [ ] **FT-F1.2 — Build Reference App (`examples/apps/flutter-task-counter/`):** port the `task_counter` state UI (`total`, `done`, `remaining`, `summary`, `error`, `Add`, `Complete`, `Close`) to Flutter while keeping 100% of business logic inside existing FlowCode source files.
- [ ] **FT-F1.3 — Verify Edge & Negative Cases:** pass invalid JSON, unknown event, worker crash/restart, runaway loop (`exit 98`), and missing/invalid binary path tests without freezing the Flutter UI thread.

### FT-F2 — In-Process `dart:ffi` Bindings (High Performance)
*Prerequisite: FT-0.3 (`libflowcode_ffi.so`).*
- [ ] **FT-F2.1 — Ship `dart:ffi` / `ffigen` Bindings:** bind `flow_engine_new_from_artifact`, `flow_engine_call_main`, `flow_engine_last_error`, `flow_buffer_free`, and `flow_engine_free` with Dart `Finalizer` safety and explicit error-status mapping.
- [ ] **FT-F2.2 — Isolate-Per-Handle Wrapper:** enforce ABI threading rule (`1 FlowEngineHandle *` per Dart `Isolate`) so heavy `.flowc` calls never drop Flutter frames (60/120 Hz budget).
- [ ] **FT-F2.3 — Benchmark vs. Sidecar:** measure cold startup, per-call latency, and RSS memory between FT-F1 (NDJSON pipe) and FT-F2 (`dart:ffi`) on identical `task_counter` and numeric workloads, recording results in `TEST_RESULTS.md`.

### FT-F3 — Multi-Platform Flutter Targets (Windows, macOS, Android, iOS)
*Prerequisite: Phase 6 portability ports (`PORTABILITY_MATRIX.md`) + FT-0.3.*
- [ ] **FT-F3.1 — Target-Triple Native Builds:** add compiler backends / syscall layers for `aarch64-linux-android`, `x86_64/aarch64-apple-darwin`, `x86_64-pc-windows-msvc`, and `aarch64-apple-ios` (static library mode where iOS disallows spawning subprocesses).
- [ ] **FT-F3.2 — Flutter Plugin Bundling:** integrate native assets / CMake / Gradle / CocoaPods packaging so each Flutter target ships the matching signed FlowCode artifact or `libflowcode_ffi` binary.

### FT-F4 — Flutter Web via `flow_wasm`
*Prerequisite: `bin/flow_wasm` (already available for core ops).*
- [ ] **FT-F4.1 — Dart JS-Interop Loader:** load `.wasm` modules emitted by `bin/flow_wasm` via `dart:js_interop`, wiring `env.print_i64`, `env.print_str`, `env.print_f64`, and mapping `env.unsupported_cap` (`-101`) to typed Dart exceptions.
- [ ] **FT-F4.2 — Pure-Logic Web Demo:** run a shared FlowCode business-logic module identically on Flutter Linux (native sidecar) and Flutter Web (`flow_wasm`).

---

## Track B — Tauri Support

### FT-T1 — Tauri v2 `externalBin` Sidecar (Linux Desktop, Fastest Path)
*Prerequisite: FT-0.1, Rust/Cargo + Tauri v2 + WebKitGTK (external adapter only — zero Rust added to `compiler_fc/` or `bin/`).*
- [ ] **FT-T1.1 — Create External Sidecar Adapter (`examples/apps/tauri-task-counter/`):** bundle the compiled FlowCode worker binary via `bundle.externalBin` (`tauri-plugin-shell`), managing process lifecycle inside Tauri's Rust host (spawn on startup, `init` handshake, request-response correlation, max 32 pending, `64 KiB` line limit, 2s graceful `shutdown` on `RunEvent::ExitRequested`).
- [ ] **FT-T1.2 — Scoped Tauri Commands & Capabilities:** expose only typed frontend commands (`flow_add_task`, `flow_complete_task`, `flow_get_state`) with minimal Tauri v2 ACL permissions (never expose arbitrary shell execution to WebView JS).
- [ ] **FT-T1.3 — Verify Edge & Negative Cases:** test malformed JSON, unknown event, worker exit `98`, worker crash recovery, blocked arbitrary command invocation, and clean sidecar reaping when the window closes.

### FT-T2 — In-Process `tauri-plugin-flowcode` via C FFI
*Prerequisite: FT-0.3 (`libflowcode_ffi.so`).*
- [ ] **FT-T2.1 — Thin Safe Rust Wrapper Crate:** build an external `tauri-plugin-flowcode` crate wrapping `flowcode_ffi.h` (`Drop` frees `FlowEngineHandle *` and `FlowCBuffer`; default-deny capabilities; configurable `step_budget`).
- [ ] **FT-T2.2 — Async Command Dispatch:** run engine invocations on `tauri::async_runtime::spawn_blocking` (one handle per worker thread) so the WebView UI remains responsive.
- [ ] **FT-T2.3 — Benchmark vs. Sidecar:** compare cold start, IPC latency, binary bundle size, and RSS memory between FT-T1 (sidecar) and FT-T2 (`libflowcode_ffi` plugin) and log results in `TEST_RESULTS.md`.

### FT-T3 — Zero-IPC WebView WASM Mode (`flow_wasm`)
*Prerequisite: `bin/flow_wasm` (already available for core ops).*
- [x] **FT-T3.1 — TypeScript WASM Runtime Adapter:** added `tools/wasm_adapter/flowcode_wasm.mjs`, `flowcode_wasm.d.ts`, and `test_adapter.mjs` reusing `bin/flow_wasm` conventions with typed `FlowWasmUnsupportedCapError` (`-101`). Verified live in Node (`WASM_ADAPTER_TEST=PASS hello=OK cap_deny=-101 strict_throw=OK`).
- [ ] **FT-T3.2 — Hybrid Pattern Example:** demonstrate pure validation/calculation running directly in WebView WASM while privileged file/network actions stay behind capability-gated FlowCode sidecar or Tauri commands.

### FT-T4 — Multi-OS Sidecar Packaging & Signed Releases
*Prerequisite: Phase 6 portability ports + FT-T1.*
- [ ] **FT-T4.1 — Target-Triple Sidecar Naming:** automate builds outputting `flow-worker-<target-triple>` (starting with `x86_64-unknown-linux-gnu`, extending to macOS/Windows once Phase 6 ports land).
- [ ] **FT-T4.2 — Verified Integrity & Updates:** pair `FLPK` v2 Ed25519 signature verification (`flowpkg_ed25519` / trust DB) with Tauri's signed updater bundle; fail closed on tampered or revoked worker artifacts.

---

## Recommended Execution Order

1. **FT-0.1 + FT-0.4** — Lock shared NDJSON Bridge v1 spec & host-agnostic test harness.
2. **FT-T1** or **FT-F1** — Ship the first working Linux desktop sidecar starter (no compiler changes required).
3. **FT-F4** + **FT-T3** — Ship pure-compute WASM demos reusing existing `bin/flow_wasm`.
4. **FT-0.3** — Promote `tools/ffi_runtime/flowcode_ffi.c` into versioned `libflowcode_ffi.so` with ASan/UBSan CI.
5. **FT-F2** + **FT-T2** — Add in-process `dart:ffi` and `tauri-plugin-flowcode` bindings and benchmark against sidecars.
6. **FT-F3** + **FT-T4** — Expand to Windows, macOS, Android, and iOS as Phase 6 portability completes.

---

## Gate Checklist (Before Closing Any FT-* Item)

- Core `compiler_fc/` and `bin/` remain free of Rust/Dart dependencies (`sha256sum -c bin/SHA256SUMS` `9/9 OK`, W^X static ELF64 intact).
- Every sample app ships with positive, negative, crash/timeout (`exit 98`), and clean shutdown tests.
- All performance claims compare identical outputs and record measured values in [TEST_RESULTS.md](./TEST_RESULTS.md).
- Regression gates pass: `scripts/verify.sh`, `scripts/conformance.py`, and `scripts/fuzz_smoke.py`.
