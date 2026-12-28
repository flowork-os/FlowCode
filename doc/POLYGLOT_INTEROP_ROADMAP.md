# FlowCode Polyglot Interoperability Roadmap — "Zero-Dep Core, Polyglot Boundary"

> **Status:** Active Execution Blueprint (`PI-0`, `PI-1` & `PI-2` complete · `PI-3`–`PI-4` open).
> This document defines the technical architecture and phased execution plan for making FlowCode seamlessly usable from **C/C++, Rust, Python, Go, Dart/Flutter, JS/TS/Node/Tauri, and any other language** — without adding external language dependencies to the core compiler or its 9 static binaries.

---

## Core Architecture Principle

1. **Zero-Dep Core (`compiler_fc/` & `bin/`):** The self-hosted compiler and the 9 static W^X ELF64 binaries (`2,108,657` B total) remain **zero-dependency** and free of Rust, Python, Dart, Go, or Node toolchains.
2. **Polyglot Boundary (External Hosts & Bindings):** Any host language integrates with FlowCode strictly through **three stable public boundaries**:

| Boundary | Transport | Best For | Languages Unlocked | Current Status |
|---|---|---|---|---|
| **1. C Embedding ABI (`libflowcode_ffi.so.1.1.0`)** | In-process C11 ABI (`doc/ffi-c/flowcode_ffi.h`, soname `.so.1`) | Low-latency embedding, tight loops, native plugins | **C/C++**, **Rust** (`extern "C"`), **Python** (`ctypes`/`cffi`), **Go** (`cgo`), **Dart/Flutter** (`dart:ffi`), **Node** (`koffi`/N-API), **C#** (P/Invoke), **Java** (Panama/JNI) | **ABI v2 Implemented & Passing** (`FLOWCODE_FFI_EMBED=PASS`, `FLOWCODE_FFI_SHARED_SO=PASS`) |
| **2. Desktop Bridge v1 (NDJSON Sidecar)** | Child `stdin`/`stdout` pipes (`doc/DESKTOP_BRIDGE_V1.md`) | Crash isolation, watchdog (`exit 98`), GUI workers, polyglot microservices | **Every language** with subprocess + pipe I/O (Rust/Tauri, Python, Go, Node, Dart/Flutter, Java, C#, Ruby, PHP) | **Implemented & Passing** (`DESKTOP_BRIDGE_V1_CONFORMANCE=PASS`) |
| **3. WebAssembly (`bin/flow_wasm`)** | `.wasm` v1 binary (`tools/wasm_adapter/`) | Pure compute in browsers, WebViews, edge sandboxes (`-101` deny) | **JS/TS/Node/Deno/Bun**, **Tauri WebView**, **Flutter Web**, **Wasmtime/Wasmer** hosts | **Implemented & Passing** (`WASM_ADAPTER_TEST=PASS`) |

> **Security note:** Capability flags, `FLPK` v2 Ed25519 signatures, and manifest preflight validate provenance and intent. Only process isolation / containers / WASM provide execution boundaries; native worker binaries and in-process FFI callers must treat untrusted code accordingly (see [THREAT_MODEL_V1.md](./THREAT_MODEL_V1.md)).

---

## Technical Execution Plan

### Phase `PI-0` — Shared Foundations *(Completed — archived in [DONE.md](./DONE.md))*
- [x] `DESKTOP_BRIDGE_V1.md` host-agnostic NDJSON spec (`id`, `<= 32` in-flight, `<= 64 KiB` line, `shutdown` 2s, caps mask `12`).
- [x] `tools/ffi_runtime/Makefile` building `libflowcode_ffi.a` + versioned `libflowcode_ffi.so.1.1.0` (`.so.1` soname).
- [x] `scripts/check_desktop_bridge.py` host-agnostic NDJSON conformance harness.
- [x] `tools/wasm_adapter/flowcode_wasm.mjs` + `.d.ts` reusable ESM/TS WASM loader.

### Phase `PI-1` — Runnable Starter Bindings *(Completed — archived in [DONE.md](./DONE.md))*
*Goal: prove zero-friction interop with runnable positive + negative tests using only tools already available in standard Linux dev hosts (`gcc`, `python3`, `node`).*
- [x] **PI-1.1 — Python `ctypes` Binding Sample (`examples/interop/python/`):** `flowcode_py.py` (`FlowEngine` + `DesktopBridgeClient`) and `test_interop.py` verified live (`INTEROP_PYTHON=PASS ctypes_v1=OK ctypes_v2=OK call_fn=OK neg=3/3 sidecar=OK`).
- [x] **PI-1.2 — Standalone C11 Host Sample (`examples/interop/c/`):** `host.c` + `Makefile` linking versioned `libflowcode_ffi.so` plus ASan/UBSan check verified live (`INTEROP_C11=PASS`).
- [x] **PI-1.3 — Node/TS Sidecar Client (`examples/interop/node/`):** `desktop_bridge.mjs` + `.d.ts` + `test_bridge.mjs` verified live (`INTEROP_NODE=PASS bridge=OK neg=2/2 frame_guard=OK runaway_exit=98`). Run all three via `scripts/check_interop.sh` (`FLOWCODE_PI1_INTEROP=PASS`).

### Phase `PI-2` — C Embedding ABI v2: Named-Function / Event Dispatch *(Completed — archived in [DONE.md](./DONE.md))*
*Backward-compatible ABI v2 additions in `doc/ffi-c/flowcode_ffi.h` (`FLOW_FFI_ABI_VERSION = 2u`, all v1 symbols preserved, shared library `libflowcode_ffi.so.1.1.0` with `.so.1` soname).*

```c
#define FLOW_FFI_ABI_VERSION 2u

FlowCStatus flow_engine_new_from_artifact_v2(
    const char *artifact_path,
    uint64_t step_budget,
    bool allow_stdout,
    bool allow_stderr,
    bool allow_stdin,
    bool allow_clock,
    bool allow_filesystem,
    FlowEngineHandle **out_handle
);

FlowCStatus flow_engine_call_fn(
    FlowEngineHandle *handle,
    const char *fn_name,
    const uint8_t *args_json_ptr,
    size_t args_json_len,
    FlowCBuffer *out_result_json,
    FlowCBuffer *out_stdout,
    FlowCBuffer *out_stderr
);
```
- **Current dispatch contract:** `"main"` executes the artifact directly and trims `stdout` into `out_result_json`. Any non-`"main"` `fn_name` requires `allow_stdin = true` (`FLOW_STATUS_CAPABILITY_DENIED` otherwise) and dispatches a compact Desktop Bridge v1 NDJSON event (`{"id":1,"event":"<fn_name>","payload":<args_json>}`) followed by `shutdown`, returning the first JSON response line in `out_result_json`. *(Raw native symbol-table export dispatch without NDJSON framing remains future compiler work gated on a native `bin/flowc` rebuild.)*
- **Ownership contract:** caller retains ownership of `args_json_ptr`; runtime allocates `out_result_json`, `out_stdout`, `out_stderr`; caller releases each once with `flow_buffer_free`.
- **Error mapping:** unknown event (missing `"error":null`) → `FLOW_STATUS_RUNTIME_ERROR` with descriptive `flow_engine_last_error`; invalid `fn_name` / non-UTF-8 JSON → `FLOW_STATUS_INVALID_UTF8`; `> 64 KiB` args → `FLOW_STATUS_RUNTIME_ERROR`; step-budget exhaustion (`exit 98`) → `FLOW_STATUS_BUDGET_EXCEEDED`; denied OS cap → `FLOW_STATUS_CAPABILITY_DENIED` or `FLOW_STATUS_UNSUPPORTED_CAP` (`-101`).
- **Threading rule:** `1 FlowEngineHandle *` per thread / `Isolate` / `spawn_blocking` worker; never share a handle concurrently without external locking.
- **Tasks:**
  - [x] **PI-2.1 — Lock ABI v2 header & error codes** (`FLOW_FFI_ABI_VERSION = 2u`, `flow_engine_new_from_artifact_v2`, `flow_engine_call_fn`).
  - [x] **PI-2.2 — Implement `flow_engine_call_fn` in `tools/ffi_runtime/flowcode_ffi.c`** with UTF-8, identifier, `64 KiB`, and capability guards; verified under ASan/UBSan and shared `.so.1.1.0` (`FFI_V2_CALL_FN=OK`, `FLOWCODE_FFI_EMBED=PASS`, `FLOWCODE_FFI_SHARED_SO=PASS`).
  - [x] **PI-2.3 — Expose `allow_stdin` & `call_fn` in Python `ctypes` bindings** and verify positive + negative calls (`INTEROP_PYTHON=PASS ctypes_v1=OK ctypes_v2=OK call_fn=OK neg=3/3 sidecar=OK`).

### Phase `PI-3` — Official Thin External Language Packages *(Outside Core `bin/`)*
*All packages live outside `compiler_fc/` and consume only `libflowcode_ffi.so` / Desktop Bridge v1 / `bin/flow_wasm`.*
- [ ] **PI-3.1 — Rust (`flowcode-rs`):** thin safe crate (`extern "C"` over `flowcode_ffi.h`, `Drop` cleanup, `Result<T, FlowError>`, zero `unsafe` leaked to callers). Directly serves as the foundation for **`FT-T2` (`tauri-plugin-flowcode`)**.
- [ ] **PI-3.2 — Python (`flowcode-py`):** zero-C-build wheel or `ctypes`/`cffi` package supporting both in-process `libflowcode_ffi.so` and NDJSON sidecar worker mode.
- [ ] **PI-3.3 — Dart / Flutter (`flowcode_dart`):** `dart:ffi` bindings (`Finalizer` + `Isolate`-per-handle) + NDJSON sidecar (`FT-F1`, `FT-F2`) + JS-interop WASM loader (`FT-F4`).
- [ ] **PI-3.4 — Go (`flowcode-go`):** thin `cgo` wrapper + pure-Go NDJSON sidecar client (no `cgo` required for sidecar mode).

### Phase `PI-4` — Reverse Direction: FlowCode Calling Foreign Code (`#029`, Batch B8)
*Status: zero-argument and one-`int`-argument imports are verified on native Linux x86-64 by fixed-point rebuild, full verification, and conformance; argument type and exact arity are checked, while other typed ABI and capability-scoped imports remain open.*

The partial `#[extern("C")]` slice accepts zero-argument functions or functions with one FlowCode `int` argument from `libc.so.6`, checks that the argument is an integer literal or `int`-typed local and enforces exact call arity, and explicitly rejects VM execution. The raw return word is interpreted as FlowCode `int`; C return types are not declared. It does not provide a general capability boundary and is not sufficient for Slint or FloworkOS.

- [ ] **PI-4.1 — Foreign Declaration Syntax & Capability Gate:** extend the initial syntax to typed parameters/returns and define capability-scoped imports (strictly outside Safe Core unless explicitly allowed by host manifest).
- [ ] **PI-4.2 — Verified Native & ABI Boundary Tests:** extend positive/negative conformance for primitive C types (`#213`), `cstr` (`#211`), `#[repr(C)]` (`#202`), null-pointer guards, and callback error propagation without unwinding across ABI boundaries.

---

## Companion Docs
- Flutter & Tauri host tracks: [FLUTTER_TAURI_ROADMAP.md](./FLUTTER_TAURI_ROADMAP.md)
- Host-agnostic NDJSON IPC: [DESKTOP_BRIDGE_V1.md](./DESKTOP_BRIDGE_V1.md)
- C Embedding ABI v1 status & contract: [FFI_ABI_V1.md](./FFI_ABI_V1.md)
- Cross-OS target ports (ARM64/macOS/Windows): [PORTABILITY_MATRIX.md](./PORTABILITY_MATRIX.md)
