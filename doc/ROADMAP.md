# FlowCode Roadmap (Open Work Only)

This document tracks open roadmap work only. Completed milestones and their acceptance evidence are kept in [DONE.md](./DONE.md); verification results are in [TEST_RESULTS.md](./TEST_RESULTS.md).

- Verification & memory log: **[TEST_RESULTS.md](./TEST_RESULTS.md)**
- Canonical 223-entry matrix: **[FEATURE_MATRIX.md](./FEATURE_MATRIX.md)**
- System architecture: **[ARCHITECT.md](../ARCHITECT.md)**

> **Checkbox rule:** only mark an item complete and move it to [DONE.md](./DONE.md) once implementation, documentation, and acceptance verification genuinely pass.

---

## Primary Priorities

1. **Add evidence-driven application capabilities** only when a concrete app demonstrates a missing language, library, GUI, or platform need.
2. **For FloworkOS, complete `#025` and prove the FlowCode-only Slint boundary before implementing OS-facing APIs.** Add only further FlowCode capabilities demonstrated to be missing by a runnable prototype.
3. **Do not treat the whole language inventory as a FloworkOS prerequisite.** Keep unrelated deferred features, backend optimization, and external-host/polyglot packages parked unless a concrete app requires them.

### FloworkOS Execution Order

1. Complete `#025` through the compiler, VM, generated compiler, and fixed-point verification gates below.
2. Run a bounded Slint integration feasibility spike. Proceed only if FlowCode can control the supported Slint API without a project-authored C++, Rust, or other-language host/adapter. Record the supported API and a minimal runnable proof; if the boundary cannot be met, stop and document the blocker rather than implementing a prohibited adapter.
3. Use the FO-0 contract already verified and build one runnable prototype at a time. Add FlowCode APIs only for demonstrated gaps, each with positive, negative, and integration tests.
4. Prove a single client/window and its device/input lifecycle before multi-client behavior. Establish isolation before running untrusted or mutually isolated clients; do not defer that security gate until after multi-client support.
5. Close FO-8 only after real guest input, display updates/resizing, failure paths, and guest shutdown are verified in reproducible QEMU runs.

The order above is a dependency order, not a requirement to finish every open feature in `FEATURE_MATRIX.md`, Phase 5, Phase 8, or Phase 11 first.

## Application-First Delivery Policy

The near-term goal is to enable useful native Linux x86-64 apps while adopting a **"Zero-Dep Core, Polyglot Boundary"** architecture. Keep the core compiler (`compiler_fc/`) and the 9 static toolchain binaries (`bin/`) free of Rust, Python, Dart, Go, or Node dependencies. The general FlowCode ecosystem may support external hosts and adapters in C/C++, Rust, Python, Go, Dart, JS/TS, or other languages through `libflowcode_ffi.so` (C11 ABI), Desktop Bridge v1 (NDJSON pipes), and `bin/flow_wasm` (WebAssembly).

**FloworkOS has a stricter product boundary than the general FlowCode ecosystem:** the Linux kernel and Slint are the only permitted non-FlowCode components. All FloworkOS-owned components and logic—including services, userland, display/window system, compositor, and Slint integration code—must be FlowCode. Slint itself and its UI markup are permitted; do not add a separately authored C++/Rust host or adapter. FloworkOS will implement its own display/window system and will not use or implement X11/X.Org or depend on an external display server. The current C++ Slint host is a prototype, not a compliant final architecture; the roadmap below tracks the FlowCode capabilities needed to replace it. Treat publisher authentication and capability preflight as distinct from sandboxing.

These are standing policies rather than backlog tasks:

- Add a language, standard-library, GUI, or platform capability only when a concrete starter or sample app demonstrates the gap and has positive, negative, and end-to-end acceptance tests. Keep native Linux CLI and the explicitly hosted desktop path separate unless a real shared abstraction is demonstrated.
- After application milestones, resume language and platform work in dependency order, addressing `#025` first. Do not implement speculative GUI, GPU, distributed, or broad language features solely to reduce the inventory count.

## FloworkOS-Specific FlowCode Enablement

These are concrete FlowCode gaps to investigate and implement only when the FloworkOS prototype proves the existing APIs insufficient. They do not authorize non-FlowCode FloworkOS components. FloworkOS product code must use the Linux kernel and Slint as its only external components.

### FO-1 — Complete the closures needed by OS callbacks

- [ ] Finish inventory item `025` for native Linux/CI `bin/flowc`, first-class/escaping closure values, callback storage, and ownership/type semantics before building services that retain callbacks.
- [ ] Add an example for event dispatch, UI callbacks, socket readiness callbacks, and clean callback removal.
- [ ] Add positive, negative, and end-to-end tests; then regenerate the bootstrap compiler and fixed-point binaries per the gate checklist.

**Lulus jika:** an OS service can register, retain, invoke, and remove callbacks without leaking or duplicating ownership.

### FO-2 — Add owned descriptors and local IPC

- [ ] Define descriptor ownership and deterministic cleanup before adding descriptor APIs. Do not promise close-on-scope until a compatible ownership/`Drop` contract is implemented; until then require explicit close and test cleanup on every exit path.
- [ ] Add Unix-domain stream and datagram sockets plus nonblocking accept/read/write and partial-I/O handling.
- [ ] Add `poll` or `epoll` wrappers with edge/error cases, `EINTR`, readiness snapshots, and mandatory timeout behavior.
- [ ] Build a localhost-style socket demo under `examples/` using FlowCode only.

**Lulus jika:** one process can accept, exchange bounded framed messages with, and cleanly disconnect multiple FlowCode clients under negative and timeout tests.

### FO-3 — Add bounded binary data APIs

- [ ] Demonstrate whether existing byte/file/network APIs cover embedded NUL, non-UTF-8 input, partial frames, and arbitrary payload lengths.
- [ ] Add byte slices/cursors, bounded reads, and explicit little/big-endian conversions only if the demo proves they are missing.
- [ ] Forbid integer under/overflow in frame length and offset calculations and return structured errors instead.

**Lulus jika:** malformed, truncated, oversized, endian-inconsistent, and interrupted frames are rejected deterministically.

### FO-4 — Add capability-gated DRM/KMS and evdev access

- [ ] Add narrow FlowCode APIs for opening and enumerating only allowed `/dev/dri/*` and `/dev/input/event*` nodes.
- [ ] Add typed operations for the minimum DRM/KMS and evdev operations required by the QEMU prototypes.
- [ ] Map DRM buffers only through bounded handles and explicit dimensions/formats; never expose unrestricted `ioctl` or raw pointers to Safe Core.
- [ ] Add permitted/denied capability tests and device-absent failure tests.

**Lulus jika:** FlowCode can enumerate QEMU DRM/input devices and present a frame or read real guest input under an explicit default-deny capability set.

### FO-5 — Establish the FlowCode-controlled Slint boundary

- [ ] Complete the Slint feasibility spike from the execution order and identify a supported integration path that does not require a project-authored non-FlowCode host/adapter. Do not assume a generic FFI bridge is sufficient.
- [ ] Define and test UI creation, surface attachment, property updates, event dispatch, callback removal, worker lifecycle, and clean shutdown.
- [ ] Keep UI state and operating-system behavior in FlowCode; Slint provides rendering/widgets only.
- [ ] Remove the project-authored C++ host from the final FloworkOS path after an end-to-end FlowCode alternative passes.

**Lulus jika:** a Slint UI can start, receive real input, update state, and shut down without project-authored C++/Rust/other-language OS logic.

### FO-6 — Implement the FloworkOS-native display/window system

- [ ] Specify FloworkOS-owned surface, buffer format, presentation, input routing, focus, stacking, resize, and lifecycle contracts in FlowCode.
- [ ] Implement and accept one stable client/window before multi-client or multi-window support.
- [ ] Implement compositor behavior for redraw, damage, presentation, backpressure, and clean close.
- [ ] Integrate Slint surfaces through FO-5; do not add X11, X.Org, Wayland, or another external display server.

**Lulus bertahap:** first, one client/window presents, receives input, redraws, resizes, and closes; then, two or more bounded clients pass routing, isolation, redraw, and clean-close tests through the FlowCode display stack in QEMU.

### FO-7 — Enforce process and device isolation

- [ ] Define per-service capability profiles for filesystem, process, network, UI, DRM, and input access.
- [ ] Implement Linux namespace, cgroup, and/or seccomp enforcement through FlowCode-controlled launch/configuration code.
- [ ] Separate privileged device setup from untrusted application execution.
- [ ] Add positive, denied, crash, timeout, and leaked-fd tests.

**Dependency:** establish the minimum isolation and privileged-device separation before accepting mutually isolated or untrusted multi-client execution in FO-6.

**Lulus jika:** a test service cannot access an ungranted filesystem, device, network, or UI capability, and crash cleanup cannot leave privileged resources held.

### FO-8 — End-to-end FloworkOS release gate

- [ ] Boot the Linux kernel and root image in QEMU.
- [ ] Launch a FlowCode init/service process and the FlowCode-controlled Slint UI.
- [ ] Verify input-driven UI state changes redraw/present correctly, runtime resizing/display updates, and guest-initiated clean shutdown.
- [ ] Verify failure behavior for missing DRM, missing input, corrupt frames, and denied device access.
- [ ] Document exact kernel/config/tool versions and save reproducible logs/checksums.

**Lulus jika:** the image can boot, launch one or more applications, present and update UI, route input, and shut down without X11/X.Org or project-authored C++/Rust/other-language OS logic.

**FloworkOS gate:** close each item only with a FlowCode example, positive and negative tests, and an end-to-end test where applicable. Update `FEATURE_MATRIX.md` when an existing inventory feature changes, and move work to `DONE.md` only after implementation and verification pass. Do not add handwritten OS logic in another language to work around an incomplete FlowCode feature.

The QEMU baseline now proves guest USB keyboard and tablet events reach Slint and that the UI closes cleanly. Input-driven state redraw, runtime resizing/display updates, and guest-initiated shutdown remain explicit release blockers (see [the FloworkOS roadmap](../../roadmap.md)). Booting or stopping QEMU from the host is not evidence that guest shutdown passed.

## Phase 5 — Production Security, Hardening & Flowork OS Distribution (Execution Blueprint)

**Locked v1 defaults:** Linux `x86_64` initial distribution target · strict **default-deny** capability mask (`caps = 0` grants no fs/proc/env/net/ui privileges) · **crypto-agile `FLPK` signature block** (`alg_id` + `version` + variable `sig_len` trailing block, keeping unsigned v1 archives backward-compatible) · security digests = **256-bit cryptographic hash** (`SHA-256` or `BLAKE3`; `FNV-1a64` stays non-security corruption check only) · symmetric data encryption = **256-bit** (`ChaCha20-Poly1305` / `AES-256-GCM`) · **never** hand-roll unverified PQC math in `compiler_fc`.

- [ ] **Step 5.3 — Hosted CI coverage-guided fuzzing:** local AFL++ QEMU-mode verification (`4,189` execs, `0` crashes, `0` hangs) is complete and recorded in [DONE.md](./DONE.md). Publish the piped `core_pattern` fix, confirm a hosted `.github/workflows/fuzz.yml` run succeeds, and investigate any saved crash or hang.
- [ ] **Step 5.2 — Aggregate multi-task memory limits:** add aggregate cross-task memory limits after multi-task concurrency (Batch B7) lands. Keep per-task quotas opt-in until measured self-hosting memory requirements are covered.
- [ ] **Step 5.8 — CVE advisory and SBOM scanner:** add a bounded, offline-first CVE workflow to FlowCode.
  - [ ] **5.8.A — SBOM contract:** define minimal component fields, ecosystem, name, version, PURL, and deterministic JSON output.
  - [ ] **5.8.B — Local advisory database:** parse signed or checksummed NVD/OSV-style records into a bounded local index.
  - [ ] **5.8.C — Version range matcher:** implement exact, range, epoch, and malformed-version behavior with structured confidence/errors.
  - [ ] **5.8.D — Scanner core:** match an SBOM to the local advisory index and emit deduplicated findings by severity, package, fixed version, and advisory ID.
  - [ ] **5.8.E — Signed advisory sync:** add capability-gated network fetch, timeout, size bounds, digest/signature verification, and rollback-safe cache updates.
  - [ ] **5.8.F — Package/update integration:** integrate FLPK/package metadata and FloworkOS update recovery with deny/report/fail-policy behavior.
  - [ ] **5.8.G — Acceptance:** runnable FlowCode example plus positive, negative, integration, stale-cache, corrupt-record, signature-revoked, timeout, oversized, and nonzero exit tests.

  **Gate:** a reproducible FlowCode SBOM scan detects and rejects known vulnerable fixtures deterministically against a pinned advisory snapshot; network sync cannot bypass signature/digest checks or archive bounds.
- [ ] **Step 5.9 — AI-native IDE workflow:** add repository-native agent skills and IDE feedback modeled on Rattle's agent workflow without copying its proof implementation.
  - [ ] **5.9.A — Repo-local agent skill contract:** define mandatory read order, scope/stop rules, positive/negative/integration requirements, clean-roadmap rules, and push policy.
  - [ ] **5.9.B — Structured open-goal diagnostics:** expose JSON diagnostics for unresolved goals/errors, known facts, exact source span, suggested repair, and noninteractive fix status.
  - [ ] **5.9.C — Incremental check pipeline:** add fast incremental check/watch/dev mode that rechecks only affected modules and reports bounded edit-to-result latency.
  - [ ] **5.9.D — Project layout separation:** support code/spec/example/test metadata with clear directories or manifest fields instead of mixing contracts, tests, and generated output.
  - [ ] **5.9.E — LSP AI surfaces:** extend `flow_lsp` with hover, definition, completion, goal/diagnostic view, code actions, and structured context for agent tools.
  - [ ] **5.9.F — Verified/unverified mode disclosure:** label proof/check coverage, unverified build mode, trusted dependencies, and threat assumptions in CLI, IDE, and output JSON.
  - [ ] **5.9.G — Acceptance:** runnable IDE/agent example passes edit/check/watch, exact diagnostics, code action, proof-gap/no-gap, unverified-mode warning, and clean-workspace tests.

  **Gate:** an AI agent can enter an existing FlowCode workspace, read a repo-local skill, make a bounded change, receive exact structured diagnostics/open goals, run incremental verification, and leave the roadmap/DONE/feature evidence synchronized.
- [ ] **Step 5.10 — Generalize closure #025 instead of wave creep:** stop adding special-case capture/return branches in `main.flow` and define bounded general representations.
  - [ ] **5.10.A — Capture layout contract:** arbitrary supported move-capture layouts with explicit limits and type-checked environment layout.
  - [ ] **5.10.B — Generic structural callable typing:** generalized callable signatures for supported scalar/list/Option/Result/struct forms.
  - [ ] **5.10.C — Partial-completion rule:** define the exact supported/unsupported boundary and reject unsupported forms uniformly.
  - [ ] **5.10.D — Cross-backend generalization:** native, VM, and WASM parity for the exact general subset before moving `#025` to `SUPPORTED`.

- [ ] **Step 5.11 — Backend parity matrix:** create an authoritative Native/VM/WASM/freestanding capability table for every language/stdlib feature.
  - [ ] **5.11.A — Feature declaration:** classify exact-identical, native-only, VM-only, WASM-only, and unsupported behavior.
  - [ ] **5.11.B — Structured fallback:** native-only APIs must return explicit capabilities/errors in VM/WASM/freestanding.
  - [ ] **5.11.C — CI parity check:** reject feature-matrix drift and stale conformance counts.

- [ ] **Step 5.12 — Compiler performance and binary-size budgets:** monitor fixed-point rebuild, compiler binary, WASM compiler binary, peak RSS, and cold/edition incremental builds.
  - [ ] **5.12.A — Baseline lock:** record exact median, environment, command, binary size, and peak RSS for each rebuild.
  - [ ] **5.12.B — Regression policy:** reject documented budgets only through a reviewed threshold update.
  - [ ] **5.12.C — Monthly/CI trend:** append reproducible results to `doc/TEST_RESULTS.md` and release manifest.

- [ ] **Step 5.13 — Linux kernel ABI and fallback contract:** pin the minimum supported Linux kernel/toolchain ABI and define fallback for missing syscalls/capabilities.
  - [ ] **5.13.A — Kernel minimum:** document Linux x86-64 baseline and required feature/Kconfig set.
  - [ ] **5.13.B — `ENOSYS`/permission fallback:** map unsupported syscall or denied capability to structured `UnsupportedCap`/`Denied`/`IoError`.
  - [ ] **5.13.C — QEMU/host matrix:** test minimum, current, missing-device, and denied-capability behavior.

- [ ] **Step 5.14 — Release and supply-chain hardening:** complete trust DB, key lifecycle, reproducible attestation, and compatibility gates.
  - [ ] **5.14.A — Ed25519 key rotation:** add generation, distribution, trust, revoke, rollback, and audit evidence.
  - [ ] **5.14.B — Reproducible release attestation:** pin tools, kernel/config, binaries, SBOM, checksum, signature, and build log.
  - [ ] **5.14.C — Compatibility policy:** define `.flowc` v1/v2 and FLPK v2 downgrade/upgrade compatibility and target release criteria.

- [ ] **Step 5.15 — FO-5 Slint Go/No-Go:** time-box the FlowCode-controlled Slint boundary and define Plan B without silently changing architecture.
  - [ ] **5.15.A — Official direct API feasibility:** prove UI creation, surface, properties, callbacks, worker lifecycle, input, and shutdown through a supported C ABI with no project-authored C++/Rust host.
  - [ ] **5.15.B — Audited thin shim:** if direct control is insufficient, evaluate a generated/audited shim and revise FO-0 explicitly.
  - [ ] **5.15.C — FlowCode-native fallback:** if Slint cannot meet the boundary, evaluate a minimal FlowCode DRM/KMS UI toolkit and stop the prohibited host path.

## Phase 8 — Native Backend Optimization & Performance Parity (Execution Blueprint)

Goal: preserve FlowCode's **tiny static binaries**, **fast cold startup**, and **fast compilation** while closing the CPU throughput and latency gap against optimizing ahead-of-time systems compilers.
 
**Target files:** `compiler_fc/main.flow` (`@compile_source`), `compiler_fc/native_x64.flow` (`@emit_rt_gc_alloc`, `@compile_flowc_to_elf64_with_source`), `scripts/gen-flowc.py`, `doc/TEST_RESULTS.md`.

- [ ] **Step 8.3 — Loop-invariant hoisting & full SSA IR (`native_x64.flow`):** implement loop-invariant code motion and a full SSA intermediate representation while preserving existing compiler behavior.
- [ ] **Step 8.4 — General linear-scan register allocator (`native_x64.flow`):** extend allocation across general locals and multi-loop/cross-call functions while preserving GC conservative root-scanning invariants.
- [ ] **Step 8.6 — Automatic SoA layouts & compiler-managed flat collections (`main.flow` / `native_x64.flow`):** implement automatic SoA layouts for hot struct batches and select unboxed contiguous storage when element types and escape behavior permit it.
- [ ] **Step 8.8 — General loop auto-vectorization & AVX2 evaluation (`native_x64.flow`):** implement SIMD for arbitrary contiguous numeric loops and evaluate AVX2/runtime dispatch.

## Phase 11 — Polyglot Interop & External Hosts (FlowCode Ecosystem; Not FloworkOS)

Core `compiler_fc/` and `bin/` remain zero-dependency. These external-language integrations are for the general FlowCode ecosystem only; they are **not permitted as FloworkOS components or logic**. External projects may connect via **C ABI (`libflowcode_ffi.so`)**, **NDJSON Bridge v1**, or **`bin/flow_wasm`**. Full technical plans live in **[POLYGLOT_INTEROP_ROADMAP.md](./POLYGLOT_INTEROP_ROADMAP.md)** and **[FLUTTER_TAURI_ROADMAP.md](./FLUTTER_TAURI_ROADMAP.md)**. *(Completed: `PI-0`/`FT-0`, `PI-1`, `PI-2`, and `FT-T3.1` archived in [DONE.md](./DONE.md).)*

- [ ] **PI-3 — Thin external language packages:** `flowcode-rs` (Rust/Tauri), `flowcode-py` (Python), `flowcode_dart` (Flutter), and `flowcode-go` (Go) strictly outside core `bin/`.
- [ ] **PI-4 — Reverse FFI (FlowCode calling foreign code, `#029`):** gated behind Batch B8 and native Linux/CI `bin/flowc` rebuild.
- [ ] **FT-F1 — Flutter Linux sidecar bridge (fastest path):** Dart `flowcode_bridge` package spawning a native FlowCode worker over `stdin`/`stdout` NDJSON plus `examples/apps/flutter-task-counter/` with timeout/crash/shutdown tests.
- [ ] **FT-F2 — Flutter in-process `dart:ffi` bindings:** bind `libflowcode_ffi.so` with `Isolate`-per-handle safety and benchmark latency/RSS vs. FT-F1.
- [ ] **FT-F3 & FT-F4 — Flutter multi-OS & Web:** Flutter Web via existing `bin/flow_wasm` (`dart:js_interop`, `ERR_UNSUPPORTED_CAP = -101`); Windows/macOS/Android/iOS native builds after Phase 6 portability ports.
- [ ] **FT-T1 — Tauri v2 Linux `externalBin` sidecar (fastest path):** external `examples/apps/tauri-task-counter/` adapter connecting WebView commands ↔ Tauri Rust host ↔ FlowCode worker over NDJSON Bridge v1 (zero Rust added to core repo binaries).
- [ ] **FT-T2 — Tauri in-process plugin (`tauri-plugin-flowcode`):** thin external Rust wrapper over `libflowcode_ffi.so` running handles on `spawn_blocking` with default-deny capability flags and sidecar benchmarks.
- [ ] **FT-T3.2 & FT-T4 — Tauri hybrid WASM demo & multi-OS signed bundles:** hybrid pure-WASM + capability-gated sidecar example, target-triple sidecar naming, and `FLPK` v2 Ed25519 + Tauri updater signing once Phase 6 ports land.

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

- **Never assume or fabricate:** verify every symbol, line number, hash, and test output by actually running the command (`scripts/verify.sh`, `scripts/conformance.py`, `readelf`, `cmp`, `qemu-system-x86_64`).
- For every `PARTIAL` or `DEFERRED` entry opened for implementation: lock syntax/API, types and errors, capabilities, runnable example under `examples/`, and positive/negative tests; update `doc/FEATURE_MATRIX.md` in the same commit/turn.
- For every compiler change in `compiler_fc/main.flow` or `compiler_fc/native_x64.flow`: regenerate `compiler_fc/flowc.flow` via `python3 scripts/gen-flowc.py`, run double fixed-point rebuild (`cmp /tmp/flowc_new1 /tmp/flowc_new2`), and update `bin/SHA256SUMS` + `doc/RELEASE_MANIFEST.md`.
- For every measurable feature or optimization: compare equivalent workloads (identical output verified before timing) and record median/mean and environment in [TEST_RESULTS.md](./TEST_RESULTS.md).
- Before closing any milestone: confirm `env -i PATH=/usr/bin:/bin sh scripts/verify.sh` (`12/12` PASS), `python3 scripts/conformance.py` (`FLOWCODE_CONFORMANCE=PASS`), `./bin/flow fmt examples/phase1/01-hello.flow --check`, and `./bin/flow test examples/phase1/01-hello.flow --json`.

---

## 28 Open Inventory Entries (`1 PARTIAL` · `27 DEFERRED`)

These are the remaining open IDs in the canonical [FEATURE_MATRIX.md](./FEATURE_MATRIX.md).

### Mandatory Execution Order & File Mapping (Prevent Wrong Assumptions)

Do **not** implement entries out of dependency order. Always follow these 4 remaining cohesive batches, implementing in `compiler_fc/main.flow` + `compiler_fc/native_x64.flow` (then `python3 scripts/gen-flowc.py` + double rebuild) and updating `doc/FEATURE_MATRIX.md` + `scripts/conformance.py`:

| Batch | Entry IDs | Target Area | Implementation Prerequisite |
|---|---|---|---|
| **B4 — Language Core v2+** | `025` | First-class/escaping closures and complete ownership typing | Keep v1 `.flowc` backward-compatible |
| **B6 — Memory, Traits & Attrs** | `091`, `101`, `131`, `152`, `159`, `191–195` | References/borrows, `Drop`, `Arc`, operators ([RFC](./B6_MEMORY_TRAITS_RFC.md)) | Keep Safe Core GC intact unless explicit ownership mode is locked |
| **B7 — Concurrency & Networking** | `162–163`, `166–168`, `170–173` | OS threads, channels, and synchronization | Align scheduler & cancellation with **Phase 9** worker lanes and thread-safe GC |
| **B8 — FFI, Raw & Fatal Recovery** | `026–030`, `217–219` | `async`, FFI syntax, raw bit reinterpretation, `catch_fatal` | Keep raw memory strictly outside Safe Core (confined to `@kernel`/`unsafe`) |

**B4 / `#025` execution order:** complete the unchecked gates below in order, preserving the existing FLWC v1/v2 formats unless a separately reviewed versioned change is necessary. Each gate requires focused positive, negative, and integration coverage on native and VM; add WASM parity after its backend gate is implemented. Keep detailed callable semantics in [WAVE52_025_CLOSURES.md](./WAVE52_025_CLOSURES.md) and record only verified milestones in [DONE.md](./DONE.md). 

- [ ] **PARTIAL 025 — Complete move-capture closures as first-class values with sound callable signatures and ownership semantics.** All sub-gates below are required before changing `#025` from `PARTIAL`; do not mark the parent complete early. Native/VM structural callback returns include scalar `Option<float>` and selected `Result<float,#RangeError>`, primitive lists through depth four, bounded `Option<list<T>>` / `Option<list<list<T>>>` / `Option<list<list<list<T>>>>` / `Option<list<list<list<list<T>>>>>` payloads, and selected `Result<list<T>,#BoundsError>` payloads through list depth four; broader aggregate/error variants, equivalent WASM behavior, and complete lifecycle/error-path coverage remain open. See [DONE.md](./DONE.md), [WAVE52_025_CLOSURES.md](./WAVE52_025_CLOSURES.md), and [TEST_RESULTS.md](./TEST_RESULTS.md).
  - [ ] **025.9 — WASM backend parity:** complete the WASM parity gate in bounded, independently verifiable subgates.
    - [ ] **025.9.D3 — Call-frame tracing contract:** define closure parameter/local lifetime across direct and piped callback calls.
    - [ ] **025.9.D4 — Call-frame tracing implementation:** retain closure parameters/local call values only while their frames are live.
    - [ ] **025.9.D5 — Collection reachability negative:** verify removed/deleted closure values trap or reclaim deterministically.
    - [ ] **025.9.E1 — Ownership contract:** define environment allocation, root release, callback removal, and stale-handle ownership.
    - [ ] **025.9.E2 — Native lifecycle parity:** verify lifecycle/error paths on native/VM for every supported closure form.
    - [ ] **025.9.E3 — WASM lifecycle parity:** verify lifecycle/error paths on Node-WASM for every supported closure form.
    - [ ] **025.9.E4 — Cross-backend acceptance:** verify exact native/VM/WASM parity and retain FLWC v1/v2 compatibility.
  - **Known 025.9 limitation:** `flow_wasm` currently roots closure locals around `wasm_gc.collect`; call frames and collection contents are not scanned automatically, and scope/ownership behavior is not complete.
  - [ ] **025.10 — End-to-end closure lifecycle acceptance:**
    - [ ] **025.10.A7 — Error paths:** verify mismatch, missing, removed, timeout, overflow, and unsupported-form diagnostics.
    - [ ] **025.10.A8 — Fixed-point gate:** rerun generated compiler, double fixed-point rebuild, verify 12/12, conformance, fuzz, and checksum/W^X.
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
- [ ] `DEFERRED` 217 — Raw bit reinterpretation (`transmute`) (deferred: excluded from safe core)
- [ ] `DEFERRED` 218 — Memory pinning primitive (deferred: async foundation absent)
- [ ] `DEFERRED` 219 — Catch fatal runtime errors without terminating process (deferred: no `catch_fatal` runner contract)
