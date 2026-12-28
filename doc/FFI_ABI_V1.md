# FlowCode C Embedding ABI (v1 / v2)

> **Status: ABI v2 implemented & verified (Linux `x86_64`, backward-compatible with v1).** [flowcode_ffi.h](./ffi-c/flowcode_ffi.h) (`FLOW_FFI_ABI_VERSION = 2u`) is implemented in `tools/ffi_runtime/flowcode_ffi.c` and builds both static (`libflowcode_ffi.a`) and versioned shared (`libflowcode_ffi.so.1.1.0`, soname `.so.1`) C11 libraries via `tools/ffi_runtime/Makefile`. All ABI v1 symbols remain intact. Run `bash tools/ffi_runtime/build_and_test.sh` to verify (`FLOWCODE_FFI_EMBED=PASS` under ASan/UBSan and `FLOWCODE_FFI_SHARED_SO=PASS` via runtime dynamic linking).
>
> **Scope note:** `flow_engine_call_fn` executes `"main"` directly and dispatches named `<fn_name>` events to Desktop Bridge v1 NDJSON workers via `stdin`/`stdout` (gated by `allow_stdin = true`). Raw native symbol-table export dispatch without NDJSON framing awaits future `bin/flowc` compiler work. Reverse FFI (`#029`) is **PARTIAL**: native Linux x86-64 imports from `libc.so.6` accept zero args or one `int` arg, with integer argument-type and exact call-arity checks; the raw `rax` result is interpreted as FlowCode `int` because C return types are not declared. This is separate from the C embedding ABI and does not provide a general ABI/capability boundary or a FloworkOS-compliant Slint path. The archived Rust stage-0 prototype under `archive/bootstrap-rust-stage0/` is separate and not part of the self-hosted toolchain.
>
> The host prerequisite check `python3 scripts/check-host-ffi-linker.py` confirms only that Linux x86_64 `gcc` can produce and run a dynamically linked ELF with a direct System V C ABI import. It is not, by itself, evidence for FlowCode `#029`; compiler integration evidence is tracked in [TEST_RESULTS.md](./TEST_RESULTS.md).

## Implemented Contract (ABI v1 & v2)

1. **Opaque handles only:** Callers hold `FlowEngineHandle *` and never inspect AST, internal `Value`, `IrModule`, or VM stack layouts.
2. **Ownership & lifetimes:**
   - `flow_engine_new_from_artifact` (v1, `allow_stdin = false`) and `flow_engine_new_from_artifact_v2` (v2, explicit `allow_stdin`) allocate an engine handle and store it in `*out_handle` on `FLOW_STATUS_OK`. Callers release it exactly once via `flow_engine_free(handle)`.
   - `flow_engine_call_main` populates caller-provided `FlowCBuffer` structs (`stdout`/`stderr`). `flow_engine_call_fn` additionally accepts `fn_name` and UTF-8 `args_json` (`<= 64 KiB`) and populates `out_result_json`, `out_stdout`, and `out_stderr`. Callers release each buffer exactly once via `flow_buffer_free(buf)`.
   - `flow_engine_last_error` returns a borrowed NUL-terminated UTF-8 string valid until the next call on `handle` or `flow_engine_free(handle)`.
3. **Default-deny capabilities:** Process execution (`sys.run`) is denied through this C ABI entry point. `stdout`, `stderr`, `stdin` (v2 only), `clock`, and `filesystem` are individually opt-in booleans, and `step_budget == 0` defaults to `1_000_000`.
4. **Error mapping:** Null pointers, invalid identifiers / UTF-8 paths or JSON, malformed/corrupt `.flowc` artifacts, payloads `> 64 KiB`, capability denials, missing `"error":null` NDJSON responses, runtime errors, cancellations, and step-budget exhaustion map to `FlowCStatus` without unwinding across the C boundary. Unavailable OS/host capabilities on web/sandboxed targets return `FLOW_STATUS_UNSUPPORTED_CAP` (`-101`, mapped to `Result.Err("unsupported_capability:<name>")` in FlowCode).
5. **Threading & re-entrancy:** A single `FlowEngineHandle *` must not be invoked concurrently from multiple threads without external synchronization. Hosts (C/C++, Rust, Python, Go, Dart `Isolate`, Node) may safely create separate handles per worker thread.
6. **Polyglot host compatibility:** Because this library exposes a clean C11 ABI (`extern "C"`), any language with C FFI (`C/C++`, `Rust`, `Python ctypes/cffi`, `Go cgo`, `Dart dart:ffi`, `Node koffi/N-API`, `C# P/Invoke`, etc.) can embed `.flowc` artifacts directly. See [POLYGLOT_INTEROP_ROADMAP.md](./POLYGLOT_INTEROP_ROADMAP.md).
7. **Relation to inventory items (`#029`, `#202`, `#203`, `#211–213`):**
   - `#[repr(C)]` (`#202`), `#[no_mangle]`/`#[export_name]` (`#203`), `cstr` (`#211`), `os_str` (`#212`), and LP64 C ABI scalar types (`#213`) are **`SUPPORTED`** (see [FEATURE_MATRIX.md](./FEATURE_MATRIX.md)).
   - Language-level foreign function calls (`#029`) are **`PARTIAL`**; see the native C-import boundary below. General ABI support and external-language callbacks remain open.

## Language-Level Reverse C FFI (`#029`, Partial)

- Source syntax: `#[extern("C")]` immediately before a function declaration such as `@getpid`. Imported declarations have no body, take no arguments, and use the initial `int` return convention.
- The native Linux x86-64 emitter resolves imports from `libc.so.6` through a system ELF interpreter. An executable with imports is dynamically linked; executables without imports remain static.
- `flow_debug` rejects execution of imported functions explicitly. VM, WASM, freestanding, non-Linux, and non-x86-64 backends do not support this slice.
- General parameter/return types, library selection, pointer/ownership rules, callbacks, capability gating, and structured loader errors are not implemented. This slice is not sufficient for Slint and must not be used to add libc or another host component to FloworkOS.
- Positive, negative, and integration cases are in `examples/phase2/121-c-ffi-getpid.flow` and `scripts/conformance.py::run_ffi_frontend_checks`.

## Separate C Interoperability & Crypto Harnesses

The examples under `examples/ffi-c/` demonstrate an archived Rust host calling a small C math library; they do not embed or call FlowCode. The separate `tools/flpk_crypto/` harness uses audited C libraries (`libsodium 1.0.18` + `liboqs 0.17.0`); `bin/flow_pkg` integrates the separately verified Ed25519 verifier helper (`flowpkg_ed25519`):
- `sig_alg_id = 1`: **Ed25519** (`crypto_sign_ed25519_*`, verified against RFC 8032 Section 7.1 Tests 1 & 2).
- `sig_alg_id = 2`: **Hybrid Ed25519 + ML-DSA-65 (FIPS 204)** (standalone harness).
- `sig_alg_id = 3`: **Hybrid Ed25519 + SLH-DSA-pure-SHA2-128s (FIPS 205)** (standalone harness).
- Symmetric / KDF / KEM: **ChaCha20-Poly1305-IETF (256-bit)**, **Argon2id**, and **Hybrid X25519 + ML-KEM-768 (FIPS 203)**.
- Constant-time / cleanup rules: all comparisons use `sodium_memcmp()` and all secret buffers are cleared via non-elidable `sodium_memzero()`. Native `@const_time` code generation is implemented; see [DONE.md](./DONE.md).
