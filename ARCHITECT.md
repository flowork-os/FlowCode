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
FLWC v1/v2 Bytecode (.flowc)       W^X Linux x86-64 ELF64
   |                                  (two PT_LOADs; static by default;
   v                                   optional libc C-import dynamic link,
bin/flow_debug                         syscalls + mark-sweep GC)
(info, disasm, VM runner,                    |
 interactive bt/locals debugger)             v
                                     bin/flow_pkg (FLPK v2; v1 compatibility)
                                     (pack, inspect, verify, unpack)
```

### Design Pillars

1. **Zero runtime dependencies:** Every binary in `bin/` is a static two-segment W^X Linux `x86_64` ELF64 executable (`ET_EXEC`, `EM_X86_64`) with no dynamic linker, no `DT_NEEDED`, and no external libc dependency.
   Native programs also remain static unless they explicitly declare the partial `#[extern("C")]` import subset; that Linux x86-64 path dynamically links `libc.so.6` and is not used by FloworkOS.
2. **Self-hosted fixed point:** `bin/flowc` compiles its own merged source (`compiler_fc/flowc.flow`, `2,510,383` B) into a byte-identical binary.
3. **Explicit capabilities & failure semantics:** Side effects flow through explicit standard-library modules (`io`, `fs`, `sys`, `debug`). Errors and absence are represented explicitly via `Option<T>` and `Result<T, E>` with `| propagate` or lazy fallbacks.
4. **Strict freestanding isolation:** Hardware intrinsics (`port.*`, `mmio.*`, `cpu.*`) and fixed-address `@global` bindings exist exclusively inside `flow_freestanding`; hosted OS modules and syscalls are rejected at compile time. Global bindings alias caller-selected physical addresses and do not allocate or validate the kernel memory map.
5. **Deterministic outputs:** `.flowc` (`FLWC` v1/v2), formatted source (`flow_fmt`), and `.flowpkg` (`FLPK` v2 with v1 compatibility) use canonical encoding/order and integrity checks.

---

## 2. Active Repository & Module Inventory

### 2.1 Self-Hosted Sources (`compiler_fc/`, total `97,799` lines including generated `flowc.flow`)

| File | Lines | Size (B) | Responsibility |
|---|---:|---:|---|
| `compiler_fc/flow.flow` | 243 | 14,170 | Unified CLI dispatcher (`bin/flow`); resolves sibling tools and routes compiler, formatter, test, debugger, package, LSP, and freestanding commands. |
| `compiler_fc/flowc.flow` | 41,748 | 2,510,383 | Merged self-hosted compiler (`main.flow` + `native_x64.flow`) generated via `scripts/gen-flowc.py`. |
| `compiler_fc/main.flow` | 14,413 | 998,317 | Lexer, indentation-aware parser, module loader, type checker, compile-time preprocessing (Waves 39–106 closure lowering, exact structural returns including depth-four primitive lists, scalar `Option<float>` and selected `Result<float,#RangeError>`, bounded depth-four `Option<list<list<list<list<T>>>>>`, and selected `Result<list<T>,#BoundsError>` through depth-four list payloads for primitive element types; concrete environment tracking through homogeneous list/map storage and aliases, including callback-type propagation after list retrieval, `set` list aliases, and validated map `get_or`; move-capture validation), and deterministic `FLWC v1`/`v2` bytecode emitter with partial zero-argument C import declarations. Other Option/Result aggregates and closure-container forms remain explicit boundaries. |
| `compiler_fc/native_x64.flow` | 26,663 | 1,486,608 | Native Linux `x86_64` ELF64 backend and runtime/GC emitter; includes bounded single- and multi-descriptor socket readiness polling, the partial dynamic C-import path (`libc.so.6`, ELF hash/symbol tables, PLT/GOT and RELA relocations), `fs.sync_filesystem` with a directory-only `openat2` handle and Linux `syncfs(2)`, fixed-command `sys.poweroff` via Linux `reboot(2)` with kernel-enforced `CAP_SYS_BOOT`, plus optimization passes, execution-budget support, generation-checked revocable file handles, six-round closure return/error inference, and preserved Result-list element types through `collections.take`/`skip` and user-function returns. |
| `compiler_fc/flow_fmt.flow` | 288 | 8,854 | Deterministic 4-space indentation formatter. |
| `compiler_fc/flow_test.flow` | 267 | 9,840 | Native test runner for `#[test]` and `@test_*` functions. |
| `compiler_fc/flow_debug.flow` | 6,486 | 565,921 | `.flowc` inspector, disassembler, VM, interactive debugger, and symbolication; includes map initialization for `collections.map_new`, closure-map value transport, float-bit preservation, finite-float formatting, float `math.clamp`, `Option<float>` and selected `Result<float,#RangeError>` unwrap/expect, distinct runtime tagging for `Option<list<T>>` while preserving the legacy `Option<Unit>` tag, and explicit rejection of native C imports in VM/debug modes. |
| `compiler_fc/flow_lsp.flow` | 1,419 | 60,438 | Zero-dependency JSON-RPC 2.0 Language Server over stdio. |
| `compiler_fc/flow_pkg.flow` | 1,126 | 41,161 | Deterministic `FLPK` v2 packager with SHA-256, crypto-agile signature slot, legacy v1 compatibility, and path guards. |
| `compiler_fc/flow_freestanding.flow` | 1,799 | 90,229 | Freestanding `@no_std` / `@kernel` compiler for Multiboot2, PVH, UEFI PE32+, raw `--flat`, fixed-address globals, and isolated raw-memory primitives. |
| `compiler_fc/flow_wasm.flow` | 3,097 | 208,421 | Self-hosted WebAssembly v1 compiler with objects, maps, mark-sweep GC, bounded integer/float closure captures and moved-float arithmetic, typed callbacks and collection parameters, alias-aware closure storage, and generation-tagged GC-managed closure handles with explicit-root validation. |

### 2.2 Prebuilt Release Toolchain (`bin/`, total `2,276,915` B)

| Binary | Size (B) | SHA-256 |
|---|---:|---|
| `bin/flow` | 17,819 | `2f85256b37878a56ba9115fb6cec2878a0cf25b1e7d91d09d06f1333f4733fc3` |
| `bin/flowc` | 1,566,952 | `dbc2b0d2125dd865ec4445a7c0270e98951bffb3d4f13384773051675dc6156d` |
| `bin/flow_fmt` | 17,227 | `9c1a91ff8c708f0356b98e3d61413076552335c79a328933744d8eaae268c405` |
| `bin/flow_test` | 25,147 | `e6e3926febaacf114d0e71bb4faf0d83918cf5e8ad0e9fe7054acec016568a9e` |
| `bin/flow_debug` | 284,068 | `5ba44cfb2f826f66b3582761858e8fad1f0caeb63a5d44746063db113bcc8b62` |
| `bin/flow_lsp` | 60,837 | `0e10ca801f13148055fe570514756a39d65b2b917205b5d0d1465d86190329b0` |
| `bin/flow_pkg` | 56,753 | `ae9fc66ac8b73a8f834243b7f2a72a689a442326bbeb0cc7902f9872c879b17f` |
| `bin/flow_freestanding` | 106,380 | `65ba94318f442e9bf34e6538d896383bf87541a116ee6a64aa87ddbdba12f68b` |
| `bin/flow_wasm` | 141,732 | `5b9cdf1a514d66026cf3e9066b73f036400b8ea1d9cb1d7a7690eb2273dc098d` |

Checksums are verified continuously against `bin/SHA256SUMS`.

### 2.3 Supporting Directories

| Directory | Role |
|---|---|
| `examples/` | Runnable validation programs: `phase1/` (11 files), `phase2/` (103 `.flow` files and 2 project directories, including `50-module-import-alias/`), `phase3/01-enum-match.flow`, `apps/cli-starter/` (FlowCode-only CLI application with tests and native/package workflow), `phase4/task_counter/` and `phase4/reading_sessions/` (independent Slint UIs, FlowCode business logic and workers, and manifests implementing bridge v1), `phase4/task_counter_host/` (reusable C++20/Slint host plus manifest-driven install/launch/uninstall controller), `kernel/` (`boot.flow`, `io_probe.flow`), plus isolated `wasm/` and `ffi-c/` interoperability experiments. |
| `scripts/` | `verify.sh` (12-gate toolchain suite), `conformance.py` (110 examples + `193/193` Supported matrix coverage), `check_cli_starter.sh` (starter formatting, checking, tests, native execution, reproducible packaging, verification, and unpack), `check_slint_apps.sh` (two-app UI, signed-package trust policy, worker, and lifecycle acceptance), `bench.sh` (5-workload native benchmark baseline), `fuzz_smoke.py` (220-case deterministic harness), `fuzz_afl.py` (four AFL++ QEMU-mode parser campaigns), `gen-flowc.py`, `measure-memory.sh`, and `push-github.sh`. |
| `.github/workflows/` | Local `fuzz.yml` source defines deterministic smoke and scheduled/push/PR AFL++ QEMU-mode campaigns with artifact upload. Hosted GitHub Actions execution is not yet verified, and the workflow has not been confirmed present on the remote repository. |
| `doc/` | English user-facing specifications, `ROADMAP.md` (open items only), `DONE.md`, `RELEASE_MANIFEST.md`, `FEATURE_MATRIX.md` (224 entries), `TEST_RESULTS.md`, `FREESTANDING_SPEC.md`, `SELF_HOSTING.md`. |
| `skill/` | Agent and contributor execution playbook (`SKILL.md`, `RULES.md`, `HANDOFF.md`) separated from user-facing docs. |
| `editors/vscode/` | VS Code TextMate grammar, indentation rules, and commands invoking `bin/flow`. |
| `dashboard/` | Standalone local developer explorer web UI & Express backend bound to `127.0.0.1`. |
| `tools/upload/` | Auxiliary repository handoff and upload scripts. |
| `archive/` | Frozen historical bootstrap snapshot and legacy records (excluded from active build/runtime). |

The reusable native host in `examples/phase4/task_counter_host/` uses the Slint C++ interpreter SDK `1.19.1` to load each app's manifest-selected `.slint` file at runtime, runs a separately compiled FlowCode worker, and exchanges correlated NDJSON requests over non-blocking stdin/stdout pipes. Bridge v1 standardizes state properties and Add/Complete/Close callbacks while allowing app-specific labels and summaries. Worker errors are rendered in the window; closing the window or selecting **Close** sends `shutdown` and waits up to two seconds for graceful worker exit before reporting a forced stop. The installer requires a trust database and verifies a private package snapshot through the audited Ed25519 helper before inspect/unpack, then performs capability/manifest preflight. This authenticates publisher provenance only; it does not sandbox a native worker or restrict its OS privileges. This remains a narrow GUI adapter, not a general GUI framework.

---

## 3. Compilation Pipeline (Source → Artifact → Native ELF64)

1. **CLI Routing (`bin/flow`):** Parses subcommand, validates argument presence, and invokes the sibling tool inside `bin/`.
2. **Preprocessing & Module Loading (`flowc`):** Resolves local `.flow` imports relative to the entry project directory, rewrites `use module as alias` references, rejects import cycles and private (`_`-prefixed) member references, and runs the source prepasses. Waves 39–57 lower explicitly typed inline closures and local named reusable callback aliases for list and Option/Result operations; Wave 54 adds generated concrete environment structs and invokers for returned/stored closures. Waves 55–57 support typed closure parameters as list/Option/Result callbacks. Wave 60 specializes structural `fn(Args...) -> Return` callback parameters to concrete environment types and checks input arity/types; Waves 61–68 validate scalar, one-level, and exact depth-two primitive-list returns, Wave 89 extends primitive-list returns through depth three, and Wave 92 through depth four. Waves 69–72 verify `Option<int|string|bool>` callback returns; Wave 88 adds `Option<list<T>>`, Wave 90 adds `Option<list<list<T>>>`, and Wave 93 adds `Option<list<list<list<T>>>>` for the four primitive payload types, with native/VM parity and mismatch/depth rejection. Wave 94 adds selected `Result<list<T>,#BoundsError>` closure returns and fixes native inference to preserve list payload element types through `collections.take`/`skip` and function returns; Wave 95 adds selected `Result<list<list<T>>,#BoundsError>` returns through list depth two, and Wave 96 extends them through depth three for all four primitive payloads while rejecting depth four. Waves 70–71 cover selected `Result` returns and reject differing-payload branches. Wave 73 adds typed struct-return markers and exact struct identity checks. Exact signature matching rejects unsupported deeper and other aggregate signatures. The generic-aware argument splitter preserves `->` in collection-valued callable signatures. The native prepass carries Result error-payload metadata through direct/forward returns and validates branch consistency. Closure bodies support multi-stage pipelines; typed `move` captures are forwarded, nested aliases forward calls/captures, and moved bindings are rejected. Native `filter_map` and `for_each` validate callback return types (`Option<T>` and `unit`). Native file-handle captures use copyable, generation-checked revocable tokens; broader ownership/drop types, VM float arithmetic/comparison, broader WASM capture/return parity, parity for every supported closure form, and complete end-to-end lifecycle/error-path coverage remain open. Wave 81 adds alias-aware local WASM map/list closure metadata and a cross-backend lifecycle slice; Wave 82 adds integer callback-collection parameters for WASM lists/maps; Wave 83 adds typed float-returning WASM callbacks; Wave 84 adds local WASM map/list storage for float-returning closures; Wave 85 adds typed float-returning callback collection parameters for WASM lists/maps; Wave 86 verifies native/VM float-returning closure-list storage parity through aliased lists after allocation churn; Wave 87 adds WASM list/map replacement stress; Wave 91 adds f64 arithmetic over moved float captures in WASM closures. No `.flowc` wire-format change has been introduced.
   Wave 101 extends selected `Result<list<T>,#BoundsError>` callback returns and Wave 102 extends `Option<list<T>>` callback returns through list depth four for all four primitive payload types; Wave 103 adds scalar `Option<float>` callback returns and Wave 104 adds selected scalar `Result<float,#RangeError>` callback returns with VM float-bit and tag handling. Wave 105 adds native/VM lifecycle acceptance for that selected Result-float callback through list/map aliases and allocation churn. Wave 106 preserves structural closure type metadata through `set` list aliases for typed callback passing; Wave 107 adds aliased WASM typed callbacks; Wave 108 GC-manages closure environments; Wave 109 adds generation-safe stale-handle detection after block reuse. Depth-five aggregates remain rejected and WASM roots remain explicit.
3. **Lexing & Parsing:** Converts UTF-8 source into positioned tokens with significant 4-space indentation blocks (`INDENT`/`DEDENT`), string interpolation segments (`$id`), struct/enum declarations, pipelines (`->`), and `#[test]` attributes.
4. **Static Checking & Diagnostics:** Validates symbol scopes, immutability, function/stdlib signatures, `#Enum`/`match` exhaustiveness and duplicate-arm absence, and emits non-fatal unused-result warnings (`--no-warnings` suppresses warnings only, never errors).
5. **Deterministic Bytecode Emission (`FLWC` v1/v2):** Emits `FLWC v1` for enum-free programs and `FLWC v2` (adds `enums` table and opcodes `39..41`) when enums are declared. All counts and tables are ordered deterministically with zero timestamps or host paths.
6. **Six-Round Native Type Pre-Pass (`native_x64.flow`):** Propagates nested closure return and Result error types through generated invokers and callback adapters, populating `en_field_tys`, `st_field_tys`, `fn_ret_tys`, and `fn_param_tys`; branch-payload consistency is checked on the final round. This does not alter the `.flowc` wire format.
7. **x86-64 Codegen & ELF64 Emission:** Emits machine code directly into a flat RX buffer, resolves packed `list<int>` fixups via bottom-up stable merge sort + dedup + linear merge (`O(P log P + N)`), attaches the conservative mark-sweep GC runtime helpers, and writes a two-`PT_LOAD` W^X ELF64 executable (`chmod 0755`). Programs without C imports remain static; the partial `#029` Linux x86-64 subset adds `PT_INTERP`/`PT_DYNAMIC`, libc symbol tables, PLT/GOT, and `JUMP_SLOT` relocations.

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
- **VM & Debugger Coverage (`bin/flow_debug`):** Executes `FLWC` v1/v2 including arithmetic/control flow, list/struct/enum (`5, 7, 39..41`), `Option`/`Result` (`23..30`), `Propagate` (`31`), callback opcodes, `text.*`, `math.*`, and `collections.*`, including `collections.map_new` arena initialization and map-held closure environment values, plus interactive `backtrace` and `locals` inspection. VM `Option<list<T>>` uses a distinct runtime tag while retaining the legacy `Option<Unit>` representation; float Option tag `18` is preserved through formatting, unwrap, and expect. Finite float constants retain their typed value through locals/captures/lists; float arithmetic/comparison remain explicitly unsupported.
- **Supported `#025` closure lifecycle subset (Waves 54–121):** named closures lower to generated concrete environment structs and invocation helpers. Native/VM support returned closures, explicit concrete-environment parameters, matching typed struct fields, homogeneous list/map storage, and typed list/Option/Result callbacks. Structural callback parameters specialize per concrete environment and reject argument-type/arity mismatch. Primitive-list returns through depth four, bounded Option returns through depth-four list payloads, selected scalar and list-valued Result signatures (including exact scalar `Result<float,#RangeError>`) through depth-four list payloads, and a user-struct return have native/VM parity. `flow_wasm` supports bounded moved captures, typed callbacks and collection parameters, aliased map/list storage, GC-managed environments, generation-checked stale-handle rejection, automatic local/call-frame roots for the accepted paths, and callback removal/reachability checks. The lifecycle gate has native/VM/WASM acceptance and fixed-point verification. Unsupported signatures remain rejected explicitly; broader closure types and ownership models are future language work, not open requirements for inventory item `#025`. No artifact version or opcode is added; FLWC v1/v2 remains unchanged. See [doc/WAVE52_025_CLOSURES.md](./doc/WAVE52_025_CLOSURES.md).

---

## 5. Native Linux x86-64 ELF64 ABI & Conservative GC

Detailed contract: [doc/NATIVE_ABI_V1.md](./doc/NATIVE_ABI_V1.md).

### 5.1 W^X Segment Layout

| Program Header | Flags | Virtual Address | Contents |
|---|---|---|---|
| `PT_LOAD #1` | `PF_R \| PF_X` | `0x40_0000` | ELF64 header + 2 default PHDRs (4 with C imports) + machine code + immutable rodata/string/dynamic data. Never writable. |
| `PT_LOAD #2` | `PF_R \| PF_W` | `page_align_up(0x40_0000 + rx_size)` | Zero-initialized runtime `.bss` state (`p_filesz=0`), plus optional GOT slots for C imports. Never executable. |

With no C imports, the ELF has only the two `PT_LOAD` headers and no dynamic linker. The partial `#029` native x86-64 path adds `PT_INTERP` and read-only `PT_DYNAMIC` headers, a dependency on `libc.so.6`, and eagerly resolved `R_X86_64_JUMP_SLOT` relocations; imported declarations accept zero arguments or one `int` argument, with argument-type and exact call-arity checks. The one argument is passed in `rdi`; the return word in `rax` is treated as FlowCode `int` without a declared C return type. This path is not a general ABI/sandbox and is not used by FloworkOS.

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

`sys_read` (`0`), `sys_write` (`1`), `sys_close` (`3`), `sys_stat` (`4`), `sys_lstat` (`6`), `sys_mmap` (`9`), `sys_munmap` (`11`), `sys_rename` (`82`), `sys_mkdir` (`83`), `sys_rmdir` (`84`), `sys_unlink` (`87`), `sys_socket` (`41`), `sys_connect` (`42`), `sys_sendto` (`44`), `sys_recvfrom` (`45`), `sys_bind` (`49`), `sys_listen` (`50`), `sys_getsockname` (`51`), `sys_setsockopt` (`54`), `sys_getdents64` (`217`), `sys_clock_gettime` (`228`), `sys_accept4` (`288`), `sys_openat` (`257` with `O_NOFOLLOW` on writes), `sys_reboot` (`169`, fixed `POWER_OFF`, kernel-enforced `CAP_SYS_BOOT`), `sys_exit` (`60`).

The native `net.*` runtime is gated by `BIT_NET = 256`, binds sockets to loopback, and applies mandatory two-second send/receive timeouts and `SOCK_CLOEXEC`. TCP and UDP text sends validate packed UTF-8 bytes before the syscall; receives validate bytes before constructing an `Ok(string)`. Invalid UTF-8 returns a structured `Err`; embedded NUL remains valid. Binary socket transport requires a separate bounded byte API. The existing `os_str.is_utf8` helper accepts `list<int>`, so the socket runtime uses its own packed-string validator. Native Linux x86-64 also provides `net.poll_readable_many(fds: list<int>, timeout_ms: int) -> Result<int,#IoError>` using `poll(2)` with a maximum of 63 descriptors and timeout `1..=60000` ms. Success returns a bitmask indexed by input position (or zero on timeout); invalid descriptors/bounds and syscall errors return `Err`, and interrupted calls are not retried. WASM denies this host networking capability.

The native file runtime keeps 64 records of 32 bytes in a 4 KiB mapping and stores 64 generation counters in the remaining table area. A public handle is `generation * 64 + slot + 1`; handle operations resolve both the slot and generation and reject inactive or stale tokens. Handles are copyable aliases, so `fs.close` invalidates every alias; a reused slot receives a new generation. Explicit close remains the normal resource policy, with close-all cleanup on process exit. This prevents a captured stale handle from affecting a later file but does not provide unique ownership or deterministic `Drop`.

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
