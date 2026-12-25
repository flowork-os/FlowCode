# FlowCode Architecture Specification

This document is the authoritative technical architecture reference for **FlowCode**, a self-hosted native programming language and x86-64 toolchain built for **Flowork OS**. It details every subsystem, compiler source module, binary artifact, wire format, runtime ABI, memory manager, security boundary, and verification gate in the active repository.

For a user-facing overview and quick start, see [README.md](./README.md).

---

## 1. High-Level System Architecture

```text
                           FlowCode Source (.flow)
                                     |
                                     v
                         +------------------------+
                         |  bin/flow (CLI driver) |
                         +------------------------+
                           |   |   |   |   |   |
        +------------------+   |   |   |   |   +---------------------+
        |                      |   |   |   |                         |
        v                      v   |   v   v                         v
+---------------+   +-----------+  |  +-----------+        +-------------------+
|  bin/flowc    |   | flow_fmt  |  |  |  flow_lsp  |        | flow_freestanding |
| Self-Hosted   |   | Formatter |  |  | JSON-RPC  |        | @no_std /         |
| Compiler + GC |   +-----------+  |  | stdio LSP |        | @kernel          |
+---------------+                  |  +-----------+        +-------------------+
   |         |                     v                          |             |
   |         |               +-----------+                    v             v
   |         |               | flow_test |             Multiboot2 ELF64   --flat
   |         |               | #[test] & |             (0xE85250D6, 0     raw bin
   |         |               | --json    |              OS syscalls)
   |         |               +-----------+
   |         |
   |         +-------------------------------+
   v                                         v
FLWC v1/v2 Bytecode (.flowc)       Static W^X Linux x86-64 ELF64
   |                                  (PT_LOAD R E + PT_LOAD R W,
   v                                   direct Linux syscalls,
bin/flow_debug                         conservative mark-sweep GC)
(info, disasm, VM runner,                    |
 interactive bt/locals debugger)             v
                                     bin/flow_pkg (FLPK v2; v1 compatibility)
                                     (pack, inspect, verify, unpack)
```

### Design Pillars

1. **Zero runtime dependencies:** Every binary in `bin/` is a static two-segment W^X Linux `x86_64` ELF64 executable (`ET_EXEC`, `EM_X86_64`) with no dynamic linker, no `DT_NEEDED`, and no external libc dependency.
2. **Self-hosted fixed point:** `bin/flowc` compiles its own merged source (`compiler_fc/flowc.flow`, `2,387,345` B) into a byte-identical binary (`1,484,416` B).
3. **Explicit capabilities & failure semantics:** Side effects flow through explicit standard-library modules (`io`, `fs`, `sys`, `debug`). Errors and absence are represented explicitly via `Option<T>` and `Result<T, E>` with `| propagate` or lazy fallbacks.
4. **Strict freestanding isolation:** Hardware intrinsics (`port.*`, `mmio.*`, `cpu.*`) and fixed-address `@global` bindings exist exclusively inside `flow_freestanding`; hosted OS modules and syscalls are rejected at compile time. Global bindings alias caller-selected physical addresses and do not allocate or validate the kernel memory map.
5. **Deterministic outputs:** `.flowc` (`FLWC` v1/v2), formatted source (`flow_fmt`), and `.flowpkg` (`FLPK` v2 with v1 compatibility) use canonical encoding/order and integrity checks.

---

## 2. Active Repository & Module Inventory

### 2.1 Self-Hosted Sources (`compiler_fc/`, total `92,747` lines including generated `flowc.flow`)

| File | Lines | Size (B) | Responsibility |
|---|---:|---:|---|
| `compiler_fc/flow.flow` | 243 | 14,170 | Unified CLI dispatcher (`bin/flow`); resolves sibling tools and routes compiler, formatter, test, debugger, package, LSP, and freestanding commands. |
| `compiler_fc/flowc.flow` | 40,012 | 2,387,345 | Merged self-hosted compiler (`main.flow` + `native_x64.flow`) generated via `scripts/gen-flowc.py`. |
| `compiler_fc/main.flow` | 13,741 | 936,535 | Lexer, indentation-aware parser, module loader, type checker, compile-time preprocessing (including Waves 39–71 callback-closure lowering, structural callback specialization, exact `Option<int>` and supported `Result` return markers, concrete environment values, move-capture checks, and generic-aware callable-header splitting), and deterministic `FLWC v1`/`v2` bytecode emitter. Other structural Option/Result payloads remain explicitly unsupported. |
| `compiler_fc/native_x64.flow` | 25,681 | 1,432,194 | Native Linux `x86_64` ELF64 machine-code backend, runtime/GC emitter, optimization passes, execution-budget support, six-round closure return/error inference, structural callable scalar and primitive-list return validation through two list levels, and differing-Result-branch rejection. |
| `compiler_fc/flow_fmt.flow` | 288 | 8,854 | Deterministic 4-space indentation formatter. |
| `compiler_fc/flow_test.flow` | 267 | 9,840 | Native test runner for `#[test]` and `@test_*` functions. |
| `compiler_fc/flow_debug.flow` | 6,378 | 555,266 | `.flowc` inspector, disassembler, VM, interactive debugger, and symbolication; finite float constants now retain typed scalar/list/capture values and format consistently with native output. |
| `compiler_fc/flow_lsp.flow` | 1,419 | 60,438 | Zero-dependency JSON-RPC 2.0 Language Server over stdio. |
| `compiler_fc/flow_pkg.flow` | 1,126 | 41,161 | Deterministic `FLPK` v2 packager with SHA-256, crypto-agile signature slot, legacy v1 compatibility, and path guards. |
| `compiler_fc/flow_freestanding.flow` | 1,799 | 90,229 | Freestanding `@no_std` / `@kernel` compiler for Multiboot2, PVH, UEFI PE32+, raw `--flat`, fixed-address globals, and isolated raw-memory primitives. |
| `compiler_fc/flow_wasm.flow` | 1,915 | 123,094 | Self-hosted WebAssembly v1 compiler with objects, maps, and mark-sweep GC. |

### 2.2 Prebuilt Release Toolchain (`bin/`, total `2,144,767` B)

| Binary | Size (B) | SHA-256 |
|---|---:|---|
| `bin/flow` | 17,819 | `2f85256b37878a56ba9115fb6cec2878a0cf25b1e7d91d09d06f1333f4733fc3` |
| `bin/flowc` | 1,484,416 | `6cdaee408fdb87773ffae849a58ddb7aa0941bcdfc2f6570822ff7c9fe5f9d63` |
| `bin/flow_fmt` | 17,227 | `9c1a91ff8c708f0356b98e3d61413076552335c79a328933744d8eaae268c405` |
| `bin/flow_test` | 25,147 | `e6e3926febaacf114d0e71bb4faf0d83918cf5e8ad0e9fe7054acec016568a9e` |
| `bin/flow_debug` | 279,748 | `3c11968d3329bf58c9900eae4e0ddbd54d1e728e362f303ba657f725e2f847b0` |
| `bin/flow_lsp` | 60,837 | `0e10ca801f13148055fe570514756a39d65b2b917205b5d0d1465d86190329b0` |
| `bin/flow_pkg` | 56,753 | `ae9fc66ac8b73a8f834243b7f2a72a689a442326bbeb0cc7902f9872c879b17f` |
| `bin/flow_freestanding` | 106,380 | `65ba94318f442e9bf34e6538d896383bf87541a116ee6a64aa87ddbdba12f68b` |
| `bin/flow_wasm` | 96,440 | `a35e73c961d3b706b1a8f22b78010df175020f056fb1a2d7053eadbdb41e56a9` |

Checksums are verified continuously against `bin/SHA256SUMS`.

### 2.3 Supporting Directories

| Directory | Role |
|---|---|
| `examples/` | Runnable validation programs: `phase1/` (11 files), `phase2/` (90 `.flow` files + `50-module-import-alias/`), `phase3/01-enum-match.flow`, `apps/cli-starter/` (FlowCode-only CLI application with tests and native/package workflow), `phase4/task_counter/` and `phase4/reading_sessions/` (independent Slint UIs, FlowCode business logic and workers, and manifests implementing bridge v1), `phase4/task_counter_host/` (reusable C++20/Slint host plus manifest-driven install/launch/uninstall controller), `kernel/` (`boot.flow`, `io_probe.flow`), plus isolated `wasm/` and `ffi-c/` interoperability experiments. |
| `scripts/` | `verify.sh` (12-gate toolchain suite), `conformance.py` (103 examples + `193/193` Supported matrix coverage), `check_cli_starter.sh` (starter formatting, checking, tests, native execution, reproducible packaging, verification, and unpack), `check_slint_apps.sh` (two-app UI, signed-package trust policy, worker, and lifecycle acceptance), `bench.sh` (5-workload native benchmark baseline), `fuzz_smoke.py` (220-case deterministic harness), `fuzz_afl.py` (four AFL++ QEMU-mode parser campaigns), `gen-flowc.py`, `measure-memory.sh`, and `push-github.sh`. |
| `.github/workflows/` | Local `fuzz.yml` source defines deterministic smoke and scheduled/push/PR AFL++ QEMU-mode campaigns with artifact upload. Hosted GitHub Actions execution is not yet verified, and the workflow has not been confirmed present on the remote repository. |
| `doc/` | English user-facing specifications, `ROADMAP.md` (open items only), `DONE.md`, `RELEASE_MANIFEST.md`, `FEATURE_MATRIX.md` (221 entries), `TEST_RESULTS.md`, `FREESTANDING_SPEC.md`, `SELF_HOSTING.md`. |
| `skill/` | Agent and contributor execution playbook (`SKILL.md`, `RULES.md`, `HANDOFF.md`) separated from user-facing docs. |
| `editors/vscode/` | VS Code TextMate grammar, indentation rules, and commands invoking `bin/flow`. |
| `dashboard/` | Standalone local developer explorer web UI & Express backend bound to `127.0.0.1`. |
| `tools/upload/` | Auxiliary repository handoff and upload scripts. |
| `archive/` | Frozen historical bootstrap snapshot and legacy records (excluded from active build/runtime). |

The reusable native host in `examples/phase4/task_counter_host/` uses the Slint C++ interpreter SDK `1.19.1` to load each app's manifest-selected `.slint` file at runtime, runs a separately compiled FlowCode worker, and exchanges correlated NDJSON requests over non-blocking stdin/stdout pipes. Bridge v1 standardizes state properties and Add/Complete/Close callbacks while allowing app-specific labels and summaries. Worker errors are rendered in the window; closing the window or selecting **Close** sends `shutdown` and waits up to two seconds for graceful worker exit before reporting a forced stop. The installer requires a trust database and verifies a private package snapshot through the audited Ed25519 helper before inspect/unpack, then performs capability/manifest preflight. This authenticates publisher provenance only; it does not sandbox a native worker or restrict its OS privileges. This remains a narrow GUI adapter, not a general GUI framework.

---

## 3. Compilation Pipeline (Source → Artifact → Native ELF64)

1. **CLI Routing (`bin/flow`):** Parses subcommand, validates argument presence, and invokes the sibling tool inside `bin/`.
2. **Preprocessing & Module Loading (`flowc`):** Resolves local `.flow` imports relative to the entry project directory, rewrites `use module as alias` references, rejects import cycles and private (`_`-prefixed) member references, and runs the source prepasses. Waves 39–57 lower explicitly typed inline closures and local named reusable callback aliases for list and Option/Result operations; Wave 54 adds generated concrete environment structs and invokers for returned/stored closures. Waves 55–57 support typed closure parameters as list/Option/Result callbacks. Wave 60 specializes structural `fn(Args...) -> Return` callback parameters to concrete environment types and checks input arity/types; Waves 61–68 validate scalar, one-level primitive-list, and exact depth-two primitive-list returns. Waves 69–71 add `Option<int>` and selected `Result` callback returns, with explicit unsupported-payload diagnostics and rejection of differing-Result branches. Exact signature matching rejects unsupported nested and aggregate signatures. The generic-aware argument splitter preserves `->` in collection-valued callable signatures. The native prepass carries Result error-payload metadata through direct/forward returns and validates branch consistency. Closure bodies support multi-stage pipelines; typed `move` captures are forwarded, nested aliases forward calls/captures, and moved bindings are rejected. Native `filter_map` and `for_each` validate callback return types (`Option<T>` and `unit`). Other aggregate callable returns, broader storage, complete ownership semantics, VM float arithmetic/comparison, and WASM support remain open; no `.flowc` wire-format change has been introduced.
3. **Lexing & Parsing:** Converts UTF-8 source into positioned tokens with significant 4-space indentation blocks (`INDENT`/`DEDENT`), string interpolation segments (`$id`), struct/enum declarations, pipelines (`->`), and `#[test]` attributes.
4. **Static Checking & Diagnostics:** Validates symbol scopes, immutability, function/stdlib signatures, `#Enum`/`match` exhaustiveness and duplicate-arm absence, and emits non-fatal unused-result warnings (`--no-warnings` suppresses warnings only, never errors).
5. **Deterministic Bytecode Emission (`FLWC` v1/v2):** Emits `FLWC v1` for enum-free programs and `FLWC v2` (adds `enums` table and opcodes `39..41`) when enums are declared. All counts and tables are ordered deterministically with zero timestamps or host paths.
6. **Six-Round Native Type Pre-Pass (`native_x64.flow`):** Propagates nested closure return and Result error types through generated invokers and callback adapters, populating `en_field_tys`, `st_field_tys`, `fn_ret_tys`, and `fn_param_tys`; branch-payload consistency is checked on the final round. This does not alter the `.flowc` wire format.
7. **x86-64 Codegen & Linkless ELF64 Emission:** Emits machine code directly into a flat RX buffer, resolves packed `list<int>` fixups via bottom-up stable merge sort + dedup + linear merge (`O(P log P + N)`), attaches the conservative mark-sweep GC runtime helpers, and writes a two-segment static W^X ELF64 executable (`chmod 0755`).

---

## 4. `.flowc` (`FLWC` v1/v2) Binary Wire Format

All multi-byte integers are **little-endian**. Detailed contract: [doc/RUNTIME_ABI_V1.md](./doc/RUNTIME_ABI_V1.md).

- **Header (16 bytes):** `magic` (`"FLWC"`), `format_version` (`u16`: `1` or `2`), `abi_version` (`u16`: `1`), `capabilities` (`u32` bitmask `0..=6`), `entry` (`u32` function index).
- **Tables (canonical order):**
  1. `strings`: `u32 count`, UTF-8 byte-length-prefixed strings.
  2. `constants`: `u32 count`, tagged (`0=Unit`, `1=Int(i64)`, `2=Float(f64)`, `3=Bool(u8)`, `4=String`).
  3. `structs`: `u32 count`, `(name, field_names[])`.
  4. `enums` *(v2 only)*: `u32 count`, `(name, variants[(name, field_count)])`.
  5. `functions`: `u32 count`, `(name, param_count, local_count, local_names[], instructions[], spans[])`.
- **Trailer (8 bytes):** FNV-1a64 checksum (`offset=0xcbf29ce484222325`, `prime=0x0100000001b3`) over bytes `0..end-8` (accidental corruption detection only, not cryptographic authentication).
- **VM & Debugger Coverage (`bin/flow_debug`):** Executes `FLWC` v1/v2 including arithmetic/control flow, list/struct/enum (`5, 7, 39..41`), `Option`/`Result` (`23..30`), `Propagate` (`31`), `LoopEachInit`/`LoopEachNext` (`20..21`), callback opcodes `OptionResultCall` (including list `MapCall`), `FoldCall`, `FilterCall`, `FilterMapCall`, and `ForEachCall`, `text.*`, `math.*`, and `collections.*`, plus interactive `backtrace` and `locals` inspection. Finite float constants use a distinct VM value kind preserved through locals, captures, and lists, with native-compatible formatting; float arithmetic/comparison fail with an explicit unsupported-operation diagnostic.
- **Partial `#025` closure lowering (Waves 54–71):** named closures are lowered by `compiler_fc/main.flow` into generated concrete environment structs and invocation helpers. Native and VM support returned closures, invocation after maker return, explicit concrete-environment parameters, matching typed struct fields, homogeneous single-environment lists, and typed closure parameters across list/Option/Result callbacks. Structural callback parameters specialize by concrete environment and reject mismatched argument types/arity. Scalar, one-level primitive-list, depth-two primitive-list, `Option<int>`, and selected `Result` returns are validated with native/VM parity. Supported Result callback return signatures are `Result<int,string>`, `Result<int,#RangeError>`, and `Result<int,#MathError>`; other payload combinations are explicitly unsupported, and branches returning different Result payload types are rejected on the final inference pass. Float arithmetic/comparison remains explicitly unsupported in `flow_debug`; depth-three and deeper nested-list signatures are rejected. Other aggregate callable returns, broader collection storage, full ownership semantics, and `flow_wasm` support remain open. No artifact version or opcode is added; FLWC v1/v2 remains unchanged. See [doc/WAVE52_025_CLOSURES.md](./doc/WAVE52_025_CLOSURES.md).

---

## 5. Native Linux x86-64 ELF64 ABI & Conservative GC

Detailed contract: [doc/NATIVE_ABI_V1.md](./doc/NATIVE_ABI_V1.md).

### 5.1 W^X Segment Layout

| Program Header | Flags | Virtual Address | Contents |
|---|---|---|---|
| `PT_LOAD #1` | `PF_R \| PF_X` | `0x40_0000` | ELF64 header (64 B) + 2 PHDRs (112 B) + machine code + immutable rodata/string descriptors. Never writable. |
| `PT_LOAD #2` | `PF_R \| PF_W` | `page_align_up(0x40_0000 + rx_size)` | Zero-initialized 320-byte `.bss` state (`p_filesz=0`). Never executable. |

### 5.2 Calling Convention & Uniform 64-bit Value Word

- Every FlowCode value occupies **8 bytes** (`rax` return, stack locals at `[rbp - (slot+1)*8]`, args pushed left-to-right).
- Internal `_rt_*` runtime helpers follow System V register arguments (`rdi`, `rsi`, `rdx`, `rcx`) returning in `rax`.
- Representations:
  - `unit` / `bool` / `int`: immediate 64-bit words (`0`, `0|1`, signed `i64`).
  - `float`: IEEE-754 `f64` bit pattern processed via SSE2 instructions.
  - `string`: pointer to 16-byte immutable descriptor `{ ptr: u64, len: u64 }`.
  - `list<T>` / `set<T>`: pointer to `{ data_ptr, len }` with `[cap, filled_len]` prefix right before `data_ptr` for O(1)-amortized immutable `add`.
  - `map<string, T>`: pointer to `{ entries_ptr, len }` storing sorted UTF-8 `[key_desc, val]` pairs (copy-on-write on `put`).
  - `Option<T>` / `Result<T, E>`: pointer to 16-byte `{ tag: 0|1, payload }`.
  - `#Struct`: pointer to `field_count * 8` bytes.
  - `#Enum`: pointer to `(1 + payload_count) * 8` bytes (`[0]=variant_idx`).

### 5.3 Conservative Mark-Sweep Reclaiming GC

- **`.bss` layout (320 B):** `cur_ptr`, `end_ptr`, `init_argc`, `init_argv`, `stack_top`, `alloc_head`, `gc_bytes`, `gc_threshold`, `min_addr`, `max_addr`, **12 segregated `free_buckets`** (`+80..+175`), collection stats (`+176..+199`), `init_envp` (`+256`), and Phase 9 resource-budget slots: `fuel_remaining` (`+264`), `mem_budget_bytes` (`+272`), `mem_used_bytes` (`+280`), `deadline_ns` (`+288`), and `fuel_batch_ctr` (`+296`).
- **Block header (16 B):** `[next_alloc, meta]` encoding 16-byte aligned size and flags (`MARK=1`, `LARGE=2`, `FREE=4`).
- **Root scanning & lookup:** scans conservative stack roots from current `rsp` to `stack_top` plus registers; sorts allocated block addresses iteratively (heapsort) for `O(log N)` binary-search interior-pointer identification; marks transitively using a non-recursive worklist stack.
- **Reclamation:** small dead blocks return to their segregated free list; dead **large blocks (`> 4096` B)** are unmapped immediately via Linux `sys_munmap`.
- **Verified memory behavior (`scripts/verify.sh` & `scripts/conformance.py`):**
  - `400k` small-object churn: `rc=0`, `maxrss_kb=12,692`
  - `256 KiB` large-object churn: `rc=0`, `maxrss_kb=12,304`

### 5.4 Hosted Linux Syscalls Used

`sys_read` (`0`), `sys_write` (`1`), `sys_close` (`3`), `sys_stat` (`4`), `sys_lstat` (`6`), `sys_mmap` (`9`), `sys_munmap` (`11`), `sys_rename` (`82`), `sys_mkdir` (`83`), `sys_rmdir` (`84`), `sys_unlink` (`87`), `sys_getdents64` (`217`), `sys_clock_gettime` (`228`), `sys_openat` (`257` with `O_NOFOLLOW` on writes), `sys_exit` (`60`).

---

## 6. Deterministic Packaging Architecture (`FLPK` v2, `bin/flow_pkg`)

- **Canonical format:** current `bin/flow_pkg` writes deterministic `FLPK` v2 packages; the tool retains legacy v1 compatibility. The v2 format carries SHA-256 integrity data and a crypto-agile signature slot.
- **Integrity:** package integrity is verified by `inspect`, `verify`, and `unpack`; see `doc/RUNTIME_ABI_V1.md` and the release manifest for format details.
- **Safe extraction:** `unpack` rejects absolute paths, `..` traversal components, and malformed lengths before writing files.
- **Verified sample:** the task-counter package lifecycle and deterministic archive checks are recorded with current archive sizes and hashes in [doc/TEST_RESULTS.md](./doc/TEST_RESULTS.md).

---

## 7. Freestanding Bare-Metal Architecture (`bin/flow_freestanding`)

Detailed contract: [doc/FREESTANDING_SPEC.md](./doc/FREESTANDING_SPEC.md).

- Activated strictly for `@no_std` / `@kernel` sources via `flow freestanding <entry.flow> <out> [--flat|--uefi]`.
- Rejects hosted OS imports (`use fs`, etc.) and emits **zero Linux syscall instructions**.
- **Output formats:**
  - **Multiboot2 ELF64** (load `vaddr=0x100000`, header magic `0xE85250D6`, valid checksum, 32→64-bit long-mode trampoline). Sample `examples/kernel/boot.flow` emits `4,541` B writing `"FloworkOS\n"` to `COM1 (0x3F8)` and `"FloworkOS"` to VGA (`0xB8000`) before `cli; hlt`.
  - **UEFI PE32+:** emits EFI applications for UEFI firmware (`--uefi`).
  - **Raw `--flat` binary:** emits the flat Multiboot2 load segment directly.
- **Hardware intrinsics:** port I/O, volatile MMIO, x86-64 control/barrier/cache operations, and checked pointer arithmetic. See [doc/FREESTANDING_SPEC.md](./doc/FREESTANDING_SPEC.md) for the complete list.

---

## 8. Capability & Security Boundaries

Detailed threat model: [doc/THREAT_MODEL_V1.md](./doc/THREAT_MODEL_V1.md).

- **Capability bits (`FLWC` header `0..=6`):** `0` filesystem (`fs.*`), `1` subprocess (`sys.run`), `2` stdin (`io.ask`), `3` stdout (`io.show`/`write`/`flush`), `4` stderr (`io.show_error`/`debug.print`), `5` clock (`sys.now`/`wait`), `6` CLI args (`sys.args`).
- **Implemented protections:** W^X ELF64 segments (zero `RWE`), `O_NOFOLLOW` leaf-symlink guard on writes, path-traversal checks on `fs` and `flow pkg unpack`, FNV-1a64 corruption validation on `.flowc` and `FLPK` v1, SHA-256 integrity validation on `FLPK` v2, static type and exhaustiveness checks.
- **Explicit non-guarantees:** FlowCode v1 is **not** a hostile-code OS sandbox. Native binaries run with the invoking user's OS permissions. The standalone C crypto harness is not wired into `bin/flow_pkg`; signed-package lifecycle and first-run verification of the configured coverage-guided fuzz CI remain open in [doc/ROADMAP.md](./doc/ROADMAP.md).

---

## 9. Verification Architecture

| Command | Checks |
|---|---|
| `sh scripts/verify.sh` | **12 gates:** checksum and W^X checks for 9 binaries, fixed-point self-hosting, CLI, Phase 1/2/3 examples, GC, formatter/test runner, debugger/LSP, freestanding compiler, and package checks. The script accepts both the project root and its parent workspace; exact latest counts are in `doc/TEST_RESULTS.md`. |
| `python3 scripts/conformance.py` | Conformance examples, VM/native parity, LSP, freestanding outputs (including fixed-address globals), packaging, GC memory checks, and feature-matrix coverage. Latest logged run: `86/86` examples, `190/190` supported entries, 1 partial and 30 deferred. |

---

## 10. Architecture Maintenance Rule

Update this document in the same change whenever a binary, compiler module, wire format, calling convention, GC structure, syscall, capability boundary, or verification gate is added, modified, or removed. Remove obsolete descriptions immediately so `ARCHITECT.md` always reflects the exact state of the active repository.
