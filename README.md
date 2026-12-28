<div align="center">

# FlowCode

**A Fast, Readable, Self-Hosted Native Programming Language for Linux x86-64 & Flowork OS**

Static W^X ELF64 binaries · Conservative Mark-Sweep GC · Deterministic `.flowc` Bytecode · `FLPK` v2 Packaging · Built-in LSP & Debugger · Bare-Metal Multiboot2 Kernel Mode

[![Platform](https://img.shields.io/badge/platform-Linux%20x86--64-0f172a?style=flat-square)](#quick-start)
[![Toolchain](https://img.shields.io/badge/toolchain-self--hosted%20native-2563eb?style=flat-square)](#toolchain-overview)
[![Binaries](https://img.shields.io/badge/ELF64-static%20W%5EX%20%C2%B7%200%20deps-059669?style=flat-square)](#why-flowcode)
[![Conformance](https://img.shields.io/badge/features-197%2F224%20supported-7c3aed?style=flat-square)](#verification--conformance)
[![Packaging](https://img.shields.io/badge/package-FLPK%20v2-ea580c?style=flat-square)](#deterministic-packaging)
[![Kernel Mode](https://img.shields.io/badge/bare--metal-Multiboot2%20%2F%20--flat-dc2626?style=flat-square)](#freestanding-bare-metal-mode)

[Quick Start](#quick-start) · [Language Tour](#language-tour) · [Toolchain](#toolchain-overview) · [Architecture](./ARCHITECT.md) · [Documentation](./doc/README.md) · [Roadmap](./doc/ROADMAP.md) · [License](./LICENSE)

</div>

---

**FlowCode** is an indentation-based, statically checked, **self-hosted native programming language** engineered for **Flowork OS**. It compiles directly to standalone **static W^X Linux x86-64 ELF64 executables** with zero external linkers or runtime dependencies, ships a complete daily developer toolchain inside `bin/`, and includes an isolated `@no_std` **bare-metal kernel compiler** targeting Multiboot2 and flat binaries.

> Looking for systems programming without heavy external build chains? FlowCode gives you readable pipelines (`->`), explicit error handling (`Option`/`Result` + `| propagate`), tagged-union enums with exhaustive `match`, deterministic packaging (`FLPK` v2 with v1 compatibility), and a self-hosted compiler that rebuilds itself byte-for-byte.

## Table of Contents

- [Why FlowCode?](#why-flowcode)
- [Language Tour](#language-tour)
- [Toolchain Overview](#toolchain-overview)
- [Quick Start](#quick-start)
- [Deterministic Packaging](#deterministic-packaging)
- [Freestanding Bare-Metal Mode](#freestanding-bare-metal-mode)
- [Verification & Conformance](#verification--conformance)
- [Repository Map](#repository-map)
- [Documentation](#documentation)
- [Security & Scope](#security--scope)
- [Roadmap](#roadmap)
- [License](#license)

---

## Why FlowCode?

| Capability | What FlowCode Delivers |
|---|---|
| **Self-hosted native compiler** | `bin/flowc` compiles itself (`compiler_fc/flowc.flow`) to a byte-identical fixed point (`1,560,773` B). |
| **W^X ELF64 output** | Default output is a two-segment static `PF_R\|PF_X` + `PF_R\|PF_W` binary with direct Linux syscalls. The partial `#029` native x86-64 C-import subset links to `libc.so.6`, accepts zero args or one `int` arg, and checks argument type and call arity. |
| **Linux system poweroff** | Native Linux x86-64 `sys.poweroff` requests the fixed `POWER_OFF` operation; the kernel enforces `CAP_SYS_BOOT`. Use only in an authorized system or disposable guest, as a privileged host process can power off its host. |
| **Conservative Mark-Sweep GC** | 12 segregated free lists + immediate `munmap` reclamation for large allocations (`> 4096` B) keep RSS flat under heavy churn. |
| **Readable, explicit syntax** | Significant 4-space indentation, left-to-right data pipelines (`->`), explicit `Option`/`Result` handling, no hidden ambient exceptions. |
| **Complete daily toolchain** | Unified CLI (`flow`) bundling compiler, formatter, test runner, VM/debugger, JSON-RPC 2.0 LSP server, `FLPK` packager, and kernel compiler. |
| **Deterministic by design** | Reproducible `.flowc` (`FLWC` v1/v2) artifacts and `FLPK` v2 packages with SHA-256 digests, crypto-agile signature slots, legacy v1 compatibility, and safe extraction checks. |
| **Bare-metal ready** | `@no_std` / `@kernel` emits Multiboot2 ELF64, UEFI PE32+, or raw `--flat` binaries with zero hosted OS syscalls. |

---

## Language Tour

### Functions, Pipelines & String Interpolation

```flow
use io

@greet name:string
    "Hello, $name!" -> io.show

@main
    "FlowCode" -> greet
```

### Tagged-Union Enums & Exhaustive `match`

```flow
use io

#ResultCode
    Ok value:int
    Missing

@render code:#ResultCode
    code -> match
        Ok v ->
            v -> back
        Missing ->
            0 -> back

@main
    ResultCode.Ok 27 -> code
    code -> render -> io.show
```

### Collections & Explicit Error Propagation

```flow
use collections
use io
use option

@find_item items:list<int> target:int
    items -> collections.find target | propagate
    items -> collections.find target -> back

@main
    [10, 20, 30] -> find_item 20 -> option.unwrap -> io.show
```

Native Linux x86-64 programs can use `fs.sync_filesystem(path)` to flush the
filesystem containing a directory. It returns `Result<unit, IoError>`, blocks
until the kernel operation completes, and does not imply that every mounted
filesystem was flushed. See the [verified filesystem-sync example](./examples/phase2/fs-sync-filesystem.flow).

Native Linux x86-64 programs can use `sys.run_inherit_timeout(argv, timeout_ms)`
to launch a process without a shell while inheriting stdin, stdout, and stderr
for live I/O. It enforces the bounded process timeout and reaps the child;
`ProcessOutput.stdout` and `.stderr` are empty because those streams were
inherited. See the [inherited-stdio example](./examples/phase2/120-sys-inherited-stdio.flow).

---

## Toolchain Overview

All **9 static W^X ELF64 tool binaries** ship prebuilt in `bin/` (total **`2,276,915` bytes**, verified by `bin/SHA256SUMS`):

| Binary | Size | Responsibility |
|---|---:|---|
| `bin/flow` | 17,819 B | Unified CLI driver (`build`, `run`, `check`, `emit`, `fmt`, `test`, `debug`, `pkg`, `lsp`, `freestanding`, `version`) |
| `bin/flowc` | 1,566,952 B | Self-hosted compiler, `.flowc` v1/v2 emitter, native x86-64 ELF64 codegen with partial Linux `#[extern("C")]` zero-arg/one-`int`-arg imports from `libc.so.6` and argument-type/call-arity checks (`#029`), fixed-command Linux `sys.poweroff` (`CAP_SYS_BOOT`), conservative mark-sweep GC, Linux `fs.sync_filesystem(path)` and `fs.mount(...)` runtimes, bounded `sys.run_inherit_timeout(argv, timeout_ms)` with inherited live stdio and child reaping, strict UTF-8 validation on native TCP/UDP send and receive, native `net.poll_readable` and `net.poll_readable_many` readiness APIs (up to 63 descriptors, bounded timeout, capability-denied in WASM), structural closure checks including primitive lists through depth four, scalar `Option<float>` and selected `Result<float,#RangeError>`, nested `Option<list<T>>` returns through depth four, and selected `Result<list<T>,#BoundsError>` returns through list depth four for primitive payloads, homogeneous closure-list growth and list/map retrieval with structural callback type propagation through local aliases, homogeneous map/list closure storage and alias tracking, generation-checked revocable file handles, and WASM typed callback passing after aliased list/map storage |
| `bin/flow_fmt` | 17,227 B | Deterministic 4-space source formatter (`--check`, `--write`, `--stdout`) |
| `bin/flow_test` | 25,147 B | Native test runner with `#[test]` / `@test_*` discovery, `--flowc`, and `--json` output |
| `bin/flow_debug` | 284,068 B | Bytecode inspector, disassembler, `FLWC` v1/v2 VM runner (41/41 opcodes; callback ops, `Option<struct>`, `Option<list<T>>`, float Option/Result unwrap and expect, float `math.clamp`, map initialization, and float closure-value transport), and interactive debugger (`bt`, `locals`, breakpoints); explicitly rejects native-only C imports |
| `bin/flow_lsp` | 60,837 B | Zero-dependency JSON-RPC 2.0 Language Server over stdio (diagnostics, symbols, hover, definition, completion, formatting) |
| `bin/flow_pkg` | 56,753 B | Deterministic `FLPK` v2 package tool with SHA-256, audited Ed25519 signature verification (`--pubkey`/`--trust`/`--verifier`), legacy v1 compatibility, and tamper rejection |
| `bin/flow_freestanding` | 106,380 B | Bare-metal `@no_std` / `@kernel` compiler emitting Multiboot2 ELF64, UEFI PE32+, raw `--flat` binaries, fixed-address globals, raw-memory primitives, and full Step 7D.2 selftests (`idt`/`pmm`/`paging`/`sched`/`kcap`/`pic`/`pit`/`pci`/`ring3`/`preempt`/`ps2`/`rtc`/`ata`) |
| `bin/flow_wasm` | 141,732 B | Self-hosted WebAssembly v1 compiler with moved `int`/`float` captures, typed callbacks and closure list/map storage, GC-managed closure environments, bounded automatic roots for closure locals before collection, and explicit `wasm_gc.root_push` roots for manual lifetime control |

Structural callback returns support primitive lists through depth four, scalar `Option<int|float|string|bool>`, and `Option<list<T>>` payloads through list depth four for `int`, `string`, `bool`, and `float`, plus `Result<int,string>`, `Result<int,#RangeError>`, `Result<int,#MathError>`, the selected scalar `Result<float,#RangeError>`, and selected `Result<list<T>,#BoundsError>` payloads through list depth four for the same primitive types, with native/VM parity. Depth-five lists, depth-five Option/Result-list aggregates, and other unsupported Result payload combinations are rejected explicitly. Branches returning different `Result` payload types are rejected; same-payload branches are supported.

The selected `Result<float,#RangeError>` callback also has native/VM lifecycle coverage through a growing list and alias plus an aliased map; retained closures are invoked after allocation churn on both Ok and Err paths, and a stored callback with a mismatched Result payload is rejected. Structural callback typing now remains available after a `set` list alias even when the same caller also uses a map alias.

---

## Quick Start

Requirements: **Linux `x86_64`**. No external compiler, linker, or runtime package is needed to run `bin/flow`.

```sh
# Check toolchain version
./bin/flow version

# Run an end-to-end FlowCode program
./bin/flow run examples/phase1/11-task-summary.flow

# Pass explicit CLI arguments after --
./bin/flow run examples/phase2/25-cli-args.flow -- alpha --beta 42

# Type-check while suppressing non-fatal warnings
./bin/flow check examples/phase2/08-queues.flow --no-warnings

# Build a standalone static W^X Linux x86-64 ELF64 binary
./bin/flow build examples/phase1/01-hello.flow -o /tmp/flowcode-hello --native
/tmp/flowcode-hello

# Format and run tests
./bin/flow fmt examples/phase1/01-hello.flow --check
./bin/flow test examples/phase1/01-hello.flow --json

# Inspect or debug bytecode
./bin/flow debug --help
```

### Start a CLI Application

The [FlowCode CLI starter](./examples/apps/cli-starter/README.md) demonstrates
an application project, unit tests, native build, and deterministic packaging.
Run its complete acceptance workflow from the repository root:

```sh
sh scripts/check_cli_starter.sh
```

### Rebuild the Self-Hosted Compiler (Fixed Point)

```sh
./bin/flowc build compiler_fc/flowc.flow -o /tmp/flowc_new1 --native
/tmp/flowc_new1 build compiler_fc/flowc.flow -o /tmp/flowc_new2 --native
cmp /tmp/flowc_new1 /tmp/flowc_new2 && sha256sum /tmp/flowc_new2
```

---

## Deterministic Packaging

`flow pkg` bundles FlowCode applications into reproducible **`FLPK` v2** archives with zero timestamps, sorted relative paths, SHA-256 package digests, audited Ed25519 signature verification (`--pubkey`/`--trust`/`--verifier`), capability bitmasks, and safe extraction checks. It can also read legacy v1 archives:

```sh
./bin/flow pkg pack examples/phase4/task_counter \
  -o /tmp/task_counter.flowpkg \
  --name task_counter \
  --version 0.1.0 \
  --entry flowapp.toml \
  --caps 12

./bin/flow pkg inspect /tmp/task_counter.flowpkg
./bin/flow pkg verify /tmp/task_counter.flowpkg
./bin/flow pkg unpack /tmp/task_counter.flowpkg /tmp/task_counter_out
```

---

## Freestanding Bare-Metal Mode

Compile `@no_std` / `@kernel` FlowCode programs into bootable **Multiboot2 ELF64** images, UEFI PE32+ applications, or raw **`--flat`** binaries with **zero hosted OS syscalls**:

```sh
# Emit Multiboot2 ELF64 kernel (COM1 serial 0x3F8 + VGA 0xB8000)
./bin/flow freestanding examples/kernel/boot.flow /tmp/kernel.elf

# Emit raw flat binary with hardware port/MMIO/CPU intrinsics
./bin/flow freestanding examples/kernel/io_probe.flow /tmp/io_probe.bin --flat
```

Freestanding mode provides port I/O, volatile MMIO, x86-64 control/barrier/cache instructions, and checked pointer arithmetic. See the [freestanding specification](./doc/FREESTANDING_SPEC.md) for the complete supported list and restrictions.

---

## Verification & Conformance

Run the full automated verification and conformance suites:

```sh
sh scripts/verify.sh
python3 scripts/conformance.py
```

Current verified status:

- **`scripts/verify.sh`:** `SHA256SUMS` (`9/9 OK`), W^X static ELF64 headers (`9/9 OK`), fixed-point `flowc` rebuild, CLI, Phase 1/2/3, GC, formatter/test runner, debugger/LSP, freestanding compiler, and `FLPK` package checks. See [doc/TEST_RESULTS.md](./doc/TEST_RESULTS.md) for the dated suite details.
- **`scripts/conformance.py`:** **`SUPPORTED_197_CONFORMANCE=OK`** (`197/197` covered; feature matrix `total=224 supported=197 partial=1 deferred=26`), including positive/negative/integration cases for partial native reverse C FFI `#029`, filesystem sync/mount, capability-gated system poweroff, `WASM_SELFHOSTED=OK`, GC, VM parity, and freestanding checks. See [doc/TEST_RESULTS.md](./doc/TEST_RESULTS.md).

Full release checksums and logs live in [doc/RELEASE_MANIFEST.md](./doc/RELEASE_MANIFEST.md) and [doc/TEST_RESULTS.md](./doc/TEST_RESULTS.md).

---

## Repository Map

```text
FLOW-CODE/
├── bin/            9 prebuilt static W^X ELF64 binaries + SHA256SUMS
├── compiler_fc/    self-hosted FlowCode compiler & toolchain source (76,059 lines)
├── examples/       phase1..phase4 demos, kernel/ (boot & io_probe), wasm/, ffi-c/
├── doc/            English user-facing specs, ROADMAP, DONE, FEATURE_MATRIX.md, logs
├── skill/          contributor & agent playbook (SKILL.md, RULES.md, HANDOFF.md)
├── scripts/        verify.sh, conformance.py, fuzz_smoke.py, fuzz_afl.py, gen-flowc.py, push-github.sh
├── .github/        local fuzz workflow source; hosted GitHub Actions execution is not yet verified
├── editors/        VS Code grammar, language configuration, and commands
├── dashboard/      optional local developer explorer UI (127.0.0.1)
├── tools/          project upload & handoff utilities
├── archive/        frozen historical bootstrap snapshot (outside active build)
├── ARCHITECT.md    deep technical architecture and ABI specification
├── AGENTS.md       guide for AI coding assistants installing & writing FlowCode
└── README.md       project overview and quick start
```

---

## Documentation

| Document | Purpose |
|---|---|
| [ARCHITECT.md](./ARCHITECT.md) | Deep system architecture, module metrics, GC layout, ABI, and pipelines |
| [doc/FLOWCODE_V1_SPEC.md](./doc/FLOWCODE_V1_SPEC.md) | FlowCode v1 language and standard-library contract |
| [doc/RUNTIME_ABI_V1.md](./doc/RUNTIME_ABI_V1.md) | `.flowc` (`FLWC` v1/v2) artifact wire format and VM runtime ABI |
| [doc/NATIVE_ABI_V1.md](./doc/NATIVE_ABI_V1.md) | Linux x86-64 ELF64 W^X ABI, calling convention, and GC internals |
| [doc/FFI_ABI_V1.md](./doc/FFI_ABI_V1.md) | C11 embedding ABI v1/v2 and partial native Linux x86-64 reverse C FFI (`#029`) |
| [doc/POLYGLOT_INTEROP_ROADMAP.md](./doc/POLYGLOT_INTEROP_ROADMAP.md) | Zero-Dep Core, Polyglot Boundary roadmap (C/C++, Rust, Python, Go, Dart/Flutter, JS/TS/Tauri) |
| [doc/FLUTTER_TAURI_ROADMAP.md](./doc/FLUTTER_TAURI_ROADMAP.md) | Opt-in external Flutter & Tauri GUI host roadmap |
| [doc/DESKTOP_BRIDGE_V1.md](./doc/DESKTOP_BRIDGE_V1.md) | Host-agnostic NDJSON Desktop Bridge v1 contract |
| [doc/FREESTANDING_SPEC.md](./doc/FREESTANDING_SPEC.md) | Bare-metal `@no_std` / `@kernel` specification |
| [doc/THREAT_MODEL_V1.md](./doc/THREAT_MODEL_V1.md) | Security scope, boundaries, and operational guidance |
| [doc/FEATURE_MATRIX.md](./doc/FEATURE_MATRIX.md) | Canonical 224-entry feature audit (`197` Supported · `1` Partial · `26` Deferred) |
| [doc/RELEASE_MANIFEST.md](./doc/RELEASE_MANIFEST.md) | Active 9-binary release manifest (`2,270,736` B) and SHA-256 checksums |
| [doc/DONE.md](./doc/DONE.md) | Summary of completed milestones and `197` supported features |
| [doc/ROADMAP.md](./doc/ROADMAP.md) | Open work only (`27` deferred inventory entries and open Phase 5, 8 & 11 work) |

---

## License

FlowCode is distributed under the [MIT License](./LICENSE).

---

## Security & Scope

FlowCode v1 is **not an OS sandbox for untrusted code**. Native executables enforce W^X memory protection (`LOAD R E` + `LOAD RW`, no `RWE`), `O_NOFOLLOW` leaf-symlink checks on writes, FNV-1a64 corruption checks on `.flowc` and legacy `FLPK` v1 archives, SHA-256 digest verification and optional audited Ed25519 signature verification (`--pubkey`/`--trust`/`--verifier`) on `FLPK` v2, and path-traversal guards during `flow pkg unpack`, but run directly with the invoking user's OS privileges. Run untrusted programs inside a container or isolated account. See [doc/THREAT_MODEL_V1.md](./doc/THREAT_MODEL_V1.md).

---

## Roadmap

Active development tracks four priorities in [doc/ROADMAP.md](./doc/ROADMAP.md):

1. **27 deferred inventory entries:** `#025` closure lifecycle support is verified across its accepted native/VM/WASM subset; broader closure signatures and ownership models are separate future work, not an open prerequisite. The remaining language inventory is tracked in Batches B6–B8 in [doc/ROADMAP.md](./doc/ROADMAP.md).
2. **Phase 5:** publish and confirm hosted AFL++ fuzz CI and complete aggregate multi-task memory limits.
3. **Phase 8:** finish general SSA/LICM, linear-scan register allocation, SoA layouts, and loop auto-vectorization.
4. **Phase 11 (Polyglot Interop & External Hosts):** keep `compiler_fc/` and `bin/` zero-dependency while expanding C/C++, Rust, Python, Go, Dart/Flutter, and JS/TS/Tauri support via `libflowcode_ffi.so`, Desktop Bridge v1, and `bin/flow_wasm` ([doc/POLYGLOT_INTEROP_ROADMAP.md](./doc/POLYGLOT_INTEROP_ROADMAP.md)).

---

*Built as an independent self-hosted native language for Flowork OS.*
