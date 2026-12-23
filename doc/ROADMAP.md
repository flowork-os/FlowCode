# FlowCode Roadmap (Open Work Only)

This document tracks open roadmap work only. Completed milestones and their acceptance evidence are kept in [DONE.md](./DONE.md); verification results are in [TEST_RESULTS.md](./TEST_RESULTS.md).

- Verification & memory log: **[TEST_RESULTS.md](./TEST_RESULTS.md)**
- Canonical 221-entry matrix: **[FEATURE_MATRIX.md](./FEATURE_MATRIX.md)**
- System architecture: **[ARCHITECT.md](../ARCHITECT.md)**
- Contributor/agent workflow: **[skill/SKILL.md](../skill/SKILL.md)**

> **Checkbox rule:** only mark an item complete and move it to [DONE.md](./DONE.md) once implementation, documentation, and acceptance verification genuinely pass.

---

## Primary Priorities

1. **Add evidence-driven application capabilities** only when a concrete app demonstrates a missing language, library, GUI, or platform need.
2. **Resume language and platform expansion only when it unblocks a concrete application goal.** Keep the remaining inventory and performance work below the application milestones.

## Application-First Delivery Policy

The near-term goal is to enable useful native Linux x86-64 apps. The long-term OS direction is a Linux kernel with FlowCode for userspace services, system applications, and business logic. Slint is the GUI exception, with C++ limited to the UI host and direct GUI glue; do not introduce Rust. Treat publisher authentication and capability preflight as distinct from sandboxing.

- [ ] **P3 — Evidence-driven application gaps:** add language, standard-library, GUI, or platform features only when a concrete starter or sample app demonstrates the missing capability and has positive, negative, and end-to-end acceptance tests. Keep native Linux CLI and the explicitly hosted desktop path as separate targets unless a real shared abstraction is demonstrated.
- [ ] **After application milestones — Resume language and platform expansion:** address `#025` first among language inventory items, then other deferred entries and remaining security, portability, kernel, and optimization work according to demonstrated application needs and prerequisites. Do not implement speculative GUI, GPU, distributed, or broad language features solely to reduce the inventory count.

## Phase 5 — Production Security, Hardening & Flowork OS Distribution (Execution Blueprint)

**Locked v1 defaults:** Linux `x86_64` initial distribution target · strict **default-deny** capability mask (`caps = 0` grants no fs/proc/env/net/ui privileges) · **crypto-agile `FLPK` signature block** (`alg_id` + `version` + variable `sig_len` trailing block, keeping unsigned v1 archives backward-compatible) · security digests = **256-bit cryptographic hash** (`SHA-256` or `BLAKE3`; `FNV-1a64` stays non-security corruption check only) · symmetric data encryption = **256-bit** (`ChaCha20-Poly1305` / `AES-256-GCM`) · **never** hand-roll unverified PQC math in `compiler_fc`.

- [ ] **Step 5.3 — Continuous coverage-guided fuzzing:** `.github/workflows/fuzz.yml` and the four bounded AFL++ QEMU-mode campaigns are implemented and locally verified. Keep this item open until the workflow is published by the repository owner, a hosted pull-request/push/scheduled run succeeds, and any saved crash or hang is investigated.
- [ ] **Step 5.2 — Aggregate multi-task memory limits:** add aggregate cross-task memory limits after multi-task concurrency (Batch B7) lands. Keep per-task quotas opt-in until measured self-hosting memory requirements are covered.

## Phase 6 — WebAssembly, C FFI & Portability (Execution Blueprint)

**Locked v1 defaults:** Primary web target = **browser WebAssembly** first (server backend remains native Linux `x86_64`) · unavailable OS/host APIs return structured error code `ERR_UNSUPPORTED_CAP` (`-101`).

- [ ] **Step 6.5 — Conditional GPU/distributed evaluation:** do **not** implement GPU/distributed backends until a concrete device target and measurable benchmark fixture are committed to the repo.

## Phase 7D — Flowork OS Bare-Metal Kernel Foundation (Execution Blueprint)

**Locked v1 defaults:** Multiboot2 ELF64 at `0x100000` · UEFI PE32+ as Step 7D.3 · zero Linux syscalls (`0x0F 0x05` forbidden) · first boot asserts exact ASCII `"FloworkOS"` on `COM1 (0x3F8)` and VGA (`0xB8000`).

- [ ] **Step 7D.2 — Kernel hardware support:** implement ring-3 preemption and the hardware drivers required by a concrete Flowork OS milestone.

## Phase 8 — Native Backend Optimization & Performance Parity (Execution Blueprint)

Goal: preserve FlowCode's **tiny static binaries**, **fast cold startup**, and **fast compilation** while closing the CPU throughput and latency gap against optimizing ahead-of-time systems compilers.
 
**Target files:** `compiler_fc/main.flow` (`@compile_source` L1349), `compiler_fc/native_x64.flow` (`@emit_rt_gc_alloc` L10155, `@compile_flowc_to_elf64_with_source` L10263), `scripts/gen-flowc.py`, `doc/TEST_RESULTS.md`.

- [ ] **Step 8.3 — Loop-invariant hoisting & full SSA IR (`native_x64.flow`):** implement loop-invariant code motion and a full SSA intermediate representation while preserving existing compiler behavior.
- [ ] **Step 8.4 — General linear-scan register allocator (`native_x64.flow`):** extend allocation across general locals and multi-loop/cross-call functions while preserving GC conservative root-scanning invariants.
- [ ] **Step 8.6 — Automatic SoA layouts & compiler-managed flat collections (`main.flow` / `native_x64.flow`):** implement automatic SoA layouts for hot struct batches and select unboxed contiguous storage when element types and escape behavior permit it.
- [ ] **Step 8.8 — General loop auto-vectorization & AVX2 evaluation (`native_x64.flow`):** implement SIMD for arbitrary contiguous numeric loops and evaluate AVX2/runtime dispatch.

---

## Locked Cross-Cutting Defaults (No Re-Debate Required)

| Topic | Reference | Locked v1 Choice |
|---|---|---|
| Primary bare-metal boot target | Phase 7D | **Multiboot2 ELF64** at `0x100000` first; UEFI PE32+ follows as Step 7D.3 |
| Initial target triple & distribution | Phase 5 | **Linux `x86_64`** only for initial Flowork OS release; ARM64/Windows deferred to Phase 6 audit |
| Primary web target | Phase 6 | **Browser WebAssembly** first; unavailable OS APIs return `ERR_UNSUPPORTED_CAP` (`-101`) |
| Language expansion order v2+ | `#016–019`, `#025`, `#106–107`, `#111–112` | (1) Tuples/pairs → (2) lazy iterators → (3) closures → (4) user generics/traits & methods |
| Concurrency & networking | `#162–173`, `#182–184` | Message-passing worker lanes (aligned with Phase 9) before shared-memory locks; capability-gated sockets with mandatory timeouts |
| Anti-freeze budget policy | Phase 9 | **Hybrid** (`auto-stop` exit `98` background/untrusted, pause hook UI); `10_000_000` steps batched per `1024`; `64 MiB` task arena; `@turbo` opt-in |
| Hybrid execution & memory layout | Phases 8 & 9 | Monolithic default for small/stateful/locked work; lock-free worker lanes (`<= cpu_cores`) for independent heavy CPU & I/O; contiguous flat arrays / SoA over pointer chasing |
| IP Shield release defaults | Phase 10 | `--release` strips only; `--shield` enables ARX string encryption, `SplitMix64` polymorphism, Fisher-Yates `@shield` micro-VM, self-hash exit `97`, watermark, `.flowi` stubs (anti-clone only — **not** data encryption) |
| Quantum & supercomputer readiness | Phase 5 | Crypto-agile `alg_id` + variable `sig_len`; **SHA-256/BLAKE3** for security digests; **256-bit** symmetric + **Argon2id**; Hybrid **Ed25519 + ML-DSA/SLH-DSA** & **X25519 + ML-KEM** via audited C FFI + NIST KAT vectors |

---

## Gate Checklist Before Closing Any Item

- [ ] **Never assume or fabricate:** verify every symbol, line number, hash, and test output by actually running the command (`scripts/verify.sh`, `scripts/conformance.py`, `readelf`, `cmp`, `qemu-system-x86_64`).
- [ ] For every `PARTIAL` or `DEFERRED` entry opened for implementation: lock syntax/API, types and errors, capabilities, runnable example under `examples/`, and positive/negative tests; update `doc/FEATURE_MATRIX.md` in the same commit/turn.
- [ ] For every compiler change in `compiler_fc/main.flow` or `compiler_fc/native_x64.flow`: regenerate `compiler_fc/flowc.flow` via `python3 scripts/gen-flowc.py`, run double fixed-point rebuild (`cmp /tmp/flowc_new1 /tmp/flowc_new2`), and update `bin/SHA256SUMS` + `doc/RELEASE_MANIFEST.md`.
- [ ] For every measurable feature or optimization: compare equivalent workloads (identical output verified before timing) and record median/mean and environment in [TEST_RESULTS.md](./TEST_RESULTS.md).
- [ ] Before closing any milestone: confirm `env -i PATH=/usr/bin:/bin sh scripts/verify.sh` (`12/12` PASS), `python3 scripts/conformance.py` (`FLOWCODE_CONFORMANCE=PASS`), `./bin/flow fmt examples/phase1/01-hello.flow --check`, and `./bin/flow test examples/phase1/01-hello.flow --json`.

---

## 31 Open Inventory Entries (`1 PARTIAL` · `30 DEFERRED`)

These are the remaining open IDs in the canonical [FEATURE_MATRIX.md](./FEATURE_MATRIX.md).

### Mandatory Execution Order & File Mapping (Prevent Wrong Assumptions)

Do **not** implement entries out of dependency order. Always follow these 4 remaining cohesive batches, implementing in `compiler_fc/main.flow` + `compiler_fc/native_x64.flow` (then `python3 scripts/gen-flowc.py` + double rebuild) and updating `doc/FEATURE_MATRIX.md` + `scripts/conformance.py`:

| Batch | Entry IDs | Target Area | Implementation Prerequisite |
|---|---|---|---|
| **B4 — Language Core v2+** | `025` | First-class/escaping closures and complete ownership typing | Keep v1 `.flowc` backward-compatible |
| **B6 — Memory, Traits & Attrs** | `091`, `101`, `131`, `152`, `159`, `191–195` | References/borrows, `Drop`, `Arc`, operators | Keep Safe Core GC intact unless explicit ownership mode is locked |
| **B7 — Concurrency & Networking** | `162–163`, `166–168`, `170–173` | OS threads, channels, and synchronization | Align scheduler & cancellation with **Phase 9** worker lanes and thread-safe GC |
| **B8 — FFI, Raw & Fatal Recovery** | `026–030`, `214–219` | `async`, FFI syntax, raw pointers (`unsafe`/kernel), `catch_fatal` | Keep raw memory strictly outside Safe Core (confined to `@kernel`/`unsafe`) |

- [ ] `PARTIAL` 025 — Complete move-capture closure support with first-class/escaping closure values, arbitrary callback positions, and full ownership/type semantics.
- [ ] `DEFERRED` 026 — Take references inside pattern matching (deferred: pattern ref-binding contract unavailable)
- [ ] `DEFERRED` 027 — Permit unchecked low-level memory operations (deferred: raw memory is excluded from safe core)
- [ ] `DEFERRED` 028 — Define and await asynchronous functions (deferred: scheduler/future/cancellation semantics absent)
- [ ] `DEFERRED` 029 — Call foreign language code via FFI (e.g., C) (deferred: FFI ABI and host capability boundary not yet exposed in language syntax)
- [ ] `DEFERRED` 030 — Mark behavior objects for dynamic dispatch (deferred: trait-object/dynamic dispatch model absent)
- [ ] `DEFERRED` 091 — Take immutable or mutable references to values (deferred: runtime lacks reference types and lifetime tracking)
- [ ] `DEFERRED` 101 — Borrow, mutably borrow, or move collection elements (deferred: borrow checker, move rules, and borrow lifetimes unspecified)
- [ ] `DEFERRED` 131 — Borrow the payload inside `Option`/`Result` (deferred pending reference/borrow model)
- [ ] `DEFERRED` 152 — Explicitly drop a value early (deferred: memory is managed by the FlowCode runtime GC without source-level deterministic drop)
- [ ] `DEFERRED` 159 — Atomic multi-thread reference counting API (`Arc`) (deferred: no cross-thread ownership model)
- [ ] `DEFERRED` 162 — Spawn a new thread returning a handle (deferred: thread-safe GC, ownership, cancellation, and shutdown contracts absent)
- [ ] `DEFERRED` 163 — Join a thread and retrieve its result (deferred: lifecycle prerequisites pending)
- [ ] `DEFERRED` 166 — Mutual exclusion lock (`Mutex`) (deferred: thread-safe GC & ownership/poisoning contract pending)
- [ ] `DEFERRED` 167 — Reader-writer lock (`RwLock`) (deferred: ownership/reentrancy contract pending)
- [ ] `DEFERRED` 168 — Inter-thread channel (deferred: backpressure/cancellation contract pending)
- [ ] `DEFERRED` 170 — Thread-safe write-once global cell (deferred: init/failure contract pending)
- [ ] `DEFERRED` 171 — Thread-safe lazy global initialization (deferred: cycle/failure contract pending)
- [ ] `DEFERRED` 172 — Thread barrier synchronization (deferred: barrier lifecycle contract pending)
- [ ] `DEFERRED` 173 — Condition variable signaling (deferred: lost-wakeup/cancellation contract pending)
- [ ] `DEFERRED` 191 — Custom destructor on scope exit (`Drop`) (deferred: ownership/drop-order contract absent)
- [ ] `DEFERRED` 192 — Overload dereference behavior (deferred: no smart-pointer/reference types)
- [ ] `DEFERRED` 193 — Cross-thread sendability marker trait (deferred: no thread execution model)
- [ ] `DEFERRED` 194 — Cross-thread shared-reference marker trait (deferred: no concurrency/shared-ref model)
- [ ] `DEFERRED` 195 — Operator overloading for `+`, `-`, `*`, `/`, and `[]` (deferred: operator resolution/coherence contract absent)
- [ ] `DEFERRED` 214 — Create null raw pointer (deferred: raw pointers disallowed in safe core)
- [ ] `DEFERRED` 215 — Read/write raw memory addresses (deferred: raw memory disallowed in safe core)
- [ ] `DEFERRED` 216 — `memmove` / `memcpy` equivalents (deferred: raw memory disallowed in safe core)
- [ ] `DEFERRED` 217 — Raw bit reinterpretation (`transmute`) (deferred: excluded from safe core)
- [ ] `DEFERRED` 218 — Memory pinning primitive (deferred: async foundation absent)
- [ ] `DEFERRED` 219 — Catch fatal runtime errors without terminating process (deferred: no `catch_fatal` runner contract)
