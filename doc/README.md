# FlowCode Documentation

User-facing specifications, roadmap, completion archive, feature matrix, and verification logs for **FlowCode**, the self-hosted native programming language for Flowork OS.

## Index

| Document | Purpose |
|---|---|
| [../LICENSE](../LICENSE) | Repository license (MIT) |
| [REQUIREMENT.md](./REQUIREMENT.md) | **Mandatory developer prerequisites & install steps** (core host, QEMU, EDK2 OVMF, `nasm`, `gcc`, `node`, `rustc`/`cargo` + `wasm32`) |
| [ROADMAP.md](./ROADMAP.md) | **Open `[ ]` items only** (`27` deferred inventory entries + open Phase 5, 8 & 11 work) |
| [DONE.md](./DONE.md) | Completed milestones and `197` `SUPPORTED` features |
| [RELEASE_MANIFEST.md](./RELEASE_MANIFEST.md) | Active **9-binary** SHA-256 manifest (`2,267,036` B) and verification summary |
| [TEST_RESULTS.md](./TEST_RESULTS.md) | Verification runs, conformance checks, and memory measurements |
| [FEATURE_MATRIX.md](./FEATURE_MATRIX.md) | Canonical 224-entry feature audit (`197` Supported · `1` Partial · `26` Deferred) |
| [FLOWCODE_V1_SPEC.md](./FLOWCODE_V1_SPEC.md) | FlowCode v1 language and standard-library contract |
| [RUNTIME_ABI_V1.md](./RUNTIME_ABI_V1.md) | `.flowc` (`FLWC` v1/v2) artifact wire format and VM runtime ABI |
| [NATIVE_ABI_V1.md](./NATIVE_ABI_V1.md) | Linux `x86_64` ELF64 W^X ABI, calling convention, and GC internals |
| [FFI_ABI_V1.md](./FFI_ABI_V1.md) | C11 embedding ABI v1/v2 and partial native Linux x86-64 reverse C FFI (`#029`) |
| [PORTABILITY_MATRIX.md](./PORTABILITY_MATRIX.md) | Target OS/arch syscall audit and WASM/ARM64/Windows porting matrix |
| [FREESTANDING_SPEC.md](./FREESTANDING_SPEC.md) | Bare-metal `@no_std` / `@kernel` specification (Phase 7D) |
| [SELF_HOSTING.md](./SELF_HOSTING.md) | Self-hosting fixed-point rebuild and verification guide |
| [THREAT_MODEL_V1.md](./THREAT_MODEL_V1.md) | Security scope, boundaries, and operational guidance |
| [IP_SHIELD_SPEC.md](./IP_SHIELD_SPEC.md) | Locked v1.0 execution blueprint for selective IP Shield & anti-clone protection (Phase 10) |
| [POLYGLOT_INTEROP_ROADMAP.md](./POLYGLOT_INTEROP_ROADMAP.md) | **Zero-Dep Core, Polyglot Boundary** technical roadmap (C/C++, Rust, Python, Go, Dart/Flutter, JS/TS/Tauri) |
| [FLUTTER_TAURI_ROADMAP.md](./FLUTTER_TAURI_ROADMAP.md) | Phased roadmap for opt-in external **Flutter** & **Tauri** GUI host adapters (sidecar, C FFI, WASM) |
| [DESKTOP_BRIDGE_V1.md](./DESKTOP_BRIDGE_V1.md) | Host-agnostic NDJSON Desktop Bridge v1 contract & `flowapp.toml` manifest schema (Slint, Flutter, Tauri) |
| [B6_MEMORY_TRAITS_RFC.md](./B6_MEMORY_TRAITS_RFC.md) | Draft 3-tier RFC splitting Batch B6 (memory, traits, `Drop`, `Arc`) |
| [WAVE52_025_CLOSURES.md](./WAVE52_025_CLOSURES.md) | Waves 52–121 `#025` closure implementation history and current supported boundary |

## Quick Verification

From `FLOW-CODE/`:

```sh
./bin/flow version
./bin/flow run examples/phase1/11-task-summary.flow
./bin/flow check examples/phase2/08-queues.flow --no-warnings
./bin/flow fmt examples/phase1/01-hello.flow --check
./bin/flow test examples/phase1/01-hello.flow --json
./bin/flow pkg pack examples/phase4/task_counter -o /tmp/app.flowpkg --name task_counter --version 0.1.0 --entry flowapp.toml --caps 12
./bin/flow pkg verify /tmp/app.flowpkg
./bin/flow freestanding examples/kernel/boot.flow /tmp/kernel.elf
sh scripts/verify.sh
python3 scripts/conformance.py
python3 scripts/test-fo2-localhost.py
```

The FO-2 localhost test builds FlowCode server/client binaries, exercises two
independent clients on an ephemeral loopback port, round-trips embedded-NUL and
multibyte UTF-8 payloads, and verifies that native TCP/UDP send and receive
reject invalid UTF-8 with structured errors. It also checks accept-timeout and
invalid-port failures. This is host-side prototype evidence, not QEMU,
Unix-domain-socket, or partial-I/O acceptance.

## Product Direction

1. **Daily native CLI & toolchain (`bin/`):** complete (**9 static W^X binaries**: `flow`, `flowc`, `flow_fmt`, `flow_test`, `flow_debug`, `flow_lsp`, `flow_pkg`, `flow_freestanding`, `flow_wasm`).
2. **Desktop / GUI applications (Phase 4 & 11):** the bundled C++20/Slint host lifecycle is verified; optional external **Flutter**, **Tauri**, and polyglot hosts connect via [DESKTOP_BRIDGE_V1.md](./DESKTOP_BRIDGE_V1.md), `libflowcode_ffi.so`, and `bin/flow_wasm`.
3. **Hardening & security (Phase 5):** audited Ed25519 signature verification is integrated into `bin/flow_pkg`; hosted AFL++ fuzz CI and aggregate memory limits remain open.
4. **Portability, interop, kernel & backend (Phases 6–8, 11):** `bin/flow_wasm` and backward-compatible C11 host ABI v2 (`libflowcode_ffi.so.1.1.0`, `flow_engine_call_fn`) are implemented. Reverse FFI (`#029`) has a partial Linux x86-64 subset for zero-argument or one-`int`-argument imports from `libc.so.6`, with argument-type and exact call-arity checks; the broader ABI/capability boundary, external language packages (`PI-3`), cross-OS ports, and Phase 8 optimizations remain open in [ROADMAP.md](./ROADMAP.md). This subset is not a FloworkOS or Slint integration path.

## Safety Note

FlowCode v1 is **not** a complete OS-level sandbox for untrusted programs. See [THREAT_MODEL_V1.md](./THREAT_MODEL_V1.md) for current bounds and [ROADMAP.md](./ROADMAP.md) for remaining hardening work.
