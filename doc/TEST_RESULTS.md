# FlowCode Verification & Benchmark Log (`TEST_RESULTS.md`)

Canonical log for active verification runs, conformance checks, and memory measurements. Historical pre-self-hosted logs are preserved read-only in `archive/`.

> **Interop scope:** WASM results for `examples/wasm/` are from the archived Rust stage-0 prototype and are separate from the self-hosted `bin/flow_wasm` backend. `examples/ffi-c/` tests a Rust host calling a C math library and is separate from the C embedding runtime in `tools/ffi_runtime/`.

## Methodology

- Run verification commands from the repository root (`FLOW-CODE/`).
- Validate output correctness before recording timing or memory numbers.
- Separate VM/debugger timings from compiled native ELF64 timings.
- Never fabricate hashes, pass counts, or hardware boot results.

## Active Verification Runs

### FO-2 Multi-Descriptor Socket Readiness (2026-12-29)

- **API:** native Linux x86-64 `net.poll_readable_many(fds: list<int>, timeout_ms: int) -> Result<int,#IoError>` uses bounded `poll(2)` for 1–63 descriptors and requires a `1..=60000` ms timeout. Success returns a readiness bitmask keyed by input index (including input, error, and hangup readiness); timeout returns `Ok(0)`. Empty/oversized lists, invalid descriptors/bounds, and syscall errors return `Err`; `EINTR` is not retried.
- **Acceptance:** `examples/phase2/124-net-poll-readable-many.flow` verifies idle timeout, per-index readiness, simultaneous readiness, duplicate descriptor positions, the 63-descriptor boundary, empty/oversized lists, invalid descriptors, and timeout bounds. Conformance verifies invalid signatures and WASM capability denial with `-101`.
- **Exact commands:** `sh scripts/rebuild_flowc.sh`; `python3 scripts/conformance.py`; `python3 scripts/fuzz_smoke.py`; `./bin/flow fmt examples/phase2/124-net-poll-readable-many.flow --check`; `./bin/flowc build examples/phase2/124-net-poll-readable-many.flow -o /tmp/flowcode-poll-many-final --native && timeout 15s /tmp/flowcode-poll-many-final`.
- **Result:** fixed-point compiler is byte-identical at **1,566,952 B**. Verification passes **12/12** gates (Phase 1 **11/11**, Phase 2 **127/127**, checksum/W^X **9/9**); conformance passes **139/139** examples, **197/197** supported probes, and `FEATURE_MATRIX total=224 supported=197 partial=1 deferred=26`. Fuzz smoke passes **220/220** with **0** crashes. The focused fixture prints `NET_POLL_READABLE_MANY_OK`.
- **Artifacts:** `bin/flowc` SHA-256 is `dbc2b0d2125dd865ec4445a7c0270e98951bffb3d4f13384773051675dc6156d`; all nine binaries total **2,276,915 B** and `bin/SHA256SUMS` passes **9/9**.
- **Scope:** this closes only native host-side multi-descriptor readiness polling. Unix-domain sockets, nonblocking accept/read/write, partial-I/O, bounded framing, and FloworkOS QEMU image acceptance remain open.

### FO-2 Native Single-Descriptor Socket Readiness (2026-12-28)

- **API:** native Linux x86-64 `net.poll_readable(fd, timeout_ms) -> Result<int,#IoError>` uses `poll(2)` and accepts only `1..=60000` ms. It returns `Ok(0)` for timeout, `Ok(1)` for `POLLIN`/`POLLHUP`/`POLLERR`, and `Err` for invalid descriptors or syscall errors; it does not retry `EINTR`.
- **Acceptance:** `examples/phase2/123-net-poll-readable.flow` verifies idle timeout, queued input, readiness clearing after receive, peer hangup, negative/invalid/closed descriptors, and invalid timeout bounds. `run_w35_checks` rejects missing/extra arguments and non-int fd/timeout values in native builds; `scripts/conformance.py` verifies WASM denies `net.poll_readable` with `ERR_UNSUPPORTED_CAP` (`-101`).
- **Exact commands:** `sh scripts/rebuild_flowc.sh`; `./bin/flow fmt examples/phase2/123-net-poll-readable.flow --check`; `./bin/flowc build examples/phase2/123-net-poll-readable.flow -o /tmp/flowcode-net-poll-readable --native && timeout 15s /tmp/flowcode-net-poll-readable`; `python3 scripts/fuzz_smoke.py`.
- **Result:** fixed-point rebuild is byte-identical at **1,560,773 B**. `verify.sh` passes **12/12** gates (Phase 1 **11/11**, Phase 2 **126/126**, checksum/W^X **9/9**); full conformance passes **138/138** examples, **197/197** supported probes, four native signature negatives, and the focused WASM denial; fuzz smoke passes **220/220** with **0** crashes. The fixture prints `NET_POLL_READABLE_OK`.
- **Artifact:** `bin/flowc` is **1,560,773 B**, SHA-256 `97ecc4e46eb3fb7b2a5efdb11891d2dbd6f5d5a07834fae176ef3fd5d53f6e3e`; nine tool binaries total **2,270,736 B** and `bin/SHA256SUMS` passes **9/9**.
- **Scope:** this closes only single-descriptor readiness polling. It does not provide Unix-domain sockets, nonblocking accept/read/write, partial-I/O handling, or QEMU FloworkOS-image acceptance.

### FO-3 Native Socket UTF-8 Contract (2026-12-28)

- **Implementation:** the native x86-64 socket runtime validates packed FlowCode string bytes before `net.send`/`net.udp_send` and validates received bytes before `net.recv`/`net.udp_recv` returns `Ok`. Invalid payloads produce structured `Err` values; the existing `os_str.is_utf8` helper was not reused because it consumes `list<int>`, not packed string bytes.
- **Acceptance:** valid multibyte UTF-8 round-trips over TCP; TCP and UDP sends reject invalid bytes, overlong encodings, UTF-8 surrogate encodings, out-of-range scalars, and truncated sequences; raw TCP and UDP peers send invalid bytes that FlowCode receivers reject with structured errors. Existing embedded-NUL transport, descriptor cleanup, bounded accept timeout, and invalid-port cases continue to pass.
- **Exact commands:** `python3 scripts/test-fo2-localhost.py`; `env -i PATH=/usr/bin:/bin sh scripts/verify.sh`; `env -i PATH=/usr/bin:/bin python3 scripts/conformance.py`.
- **Result:** focused test prints `FO2_LOCALHOST_MULTI_CLIENT=PASS clients=2 embedded_nul=roundtrip non_utf8=tcp_udp_send_recv_rejected accept_timeout=bounded invalid_port=denied`. `scripts/verify.sh` passes **12/12** gates, including the byte-identical fixed-point compiler rebuild, checksum and W^X checks (**9/9**), Phase 1 (**11/11**), Phase 2 (**124/124**), and bounded GC (`maxrss_kb=10,048`). Full conformance passes **136/136** examples, **197/197** supported probes, **60** WASM closure negative cases, `FEATURE_MATRIX total=224 supported=197 partial=1 deferred=26`, and `FLOWCODE_CONFORMANCE=PASS` (`maxrss_kb=26,580`).
- **Artifacts:** `bin/flowc` is **1,554,735 B**, SHA-256 `997a9352506ee01d3d6af23d4fa3abb865028a49018429fd8d6ac94b418311fd`; the nine binaries total **2,264,698 B** and `bin/SHA256SUMS` passes **9/9**.
- **Scope:** this closes only the text-socket UTF-8 contract choice. It does not add a byte-oriented socket API, bounded framing, arbitrary binary payload lengths, partial-I/O/readiness, Unix-domain sockets, or QEMU FloworkOS-image acceptance.

### FloworkOS FO-2.1 Descriptor Cleanup Regression (2026-12-28)

- **Cases:** `examples/phase2/70-wave35-net-sockets.flow` rejects repeated close, read/write after close, zero receive capacity, and receive capacity above the `65536`-byte bound.
- **Exact command:** `./bin/flow fmt examples/phase2/70-wave35-net-sockets.flow --check && ./bin/flowc build examples/phase2/70-wave35-net-sockets.flow -o /tmp/flowcode-w35-net-ownership --native && timeout 10s /tmp/flowcode-w35-net-ownership`.
- **Result:** formatter passes; native ELF64 build succeeds; run exits `0` and prints `WAVE35_NET_OK`. Binary is **9,964 B**, SHA-256 `e280a37eca3d0c99b5bfee9f81b78f043a6ad213e15c992df5a56fbe868e44ae`.
- **Full conformance:** `python3 scripts/conformance.py` passes with `WAVE35=OK`, **136/136** examples, **197/197** supported probes, **60** WASM closure negative cases, `FEATURE_MATRIX total=224 supported=197 partial=1 deferred=26`, and `FLOWCODE_CONFORMANCE=PASS`. The logged large-GC probe reports `maxrss_kb=26744`.
- **Scope:** focused native descriptor checks only. This does not claim Unix-domain sockets, nonblocking I/O, readiness polling, or partial-I/O support.

### Native Linux guest poweroff `#224` (2026-12-28)

- **API and safety:** native Linux x86-64 `sys.poweroff -> int` invokes `reboot(2)` with fixed `LINUX_REBOOT_CMD_POWER_OFF` (`0x4321fedc`); Linux enforces `CAP_SYS_BOOT`. The checked-in example is compile-tested only. Conformance rejects wrong arity and confirms an unprivileged process receives `-EPERM`.
- **FloworkOS integration:** rebuilt the ext4 root image and ran `scripts/test-console.py` in QEMU against the existing Linux 7.4.0 kernel. PID 1 accepts `exit`, successfully syncs the ext4 filesystem, requests poweroff, and the guest emits `reboot: Power down`. `e2fsck -p` then returns clean status `0`. QEMU remains alive with its guest powered off, so the harness terminates the host emulator only after observing the kernel poweroff marker.
- **Verification:** `scripts/rebuild_flowc.sh` passes byte-identical fixed-point rebuilding (**1,546,463 B**), `scripts/verify.sh` passes **12/12** gates (Phase 1 **11/11**, Phase 2 **124/124**, checksum/W^X **9/9**, bounded GC small-churn `maxrss_kb=9,920`), and conformance passes **136/136** examples, **197/197** supported probes, **60** WASM closure negative cases, and `FEATURE_MATRIX total=224 supported=197 partial=1 deferred=26`. `FLOWCODE_CONFORMANCE=PASS`.
- **Artifacts:** `bin/flowc` is **1,546,463 B** (SHA-256 `4eafb119e7be48b3bc556c3e07e9263126d3aae8aef32f9347f825dee3d262d3`); all nine binaries total **2,256,426 B** and `sha256sum -c bin/SHA256SUMS` passes **9/9**. This verifies guest shutdown only for the regular FlowCode console; it does not unblock Slint FO-5/FO-6 or close the complete release gate.

### Reverse C FFI `#029` Initial Slice (2026-12-28)

- **Boundary:** native Linux x86-64 accepts `#[extern("C")]` zero-argument functions returning `int`, resolved from `libc.so.6`. Imports produce a dynamically linked W^X ELF with `PT_INTERP`, `DT_RELAENT=24`, a complete SysV hash chain, and one `R_X86_64_JUMP_SLOT` relocation per import; no-import programs remain static.
- **Focused cases:** `examples/phase2/121-c-ffi-getpid.flow` calls `getpid` twice and `getppid`; conformance verifies two full-width `JUMP_SLOT` relocation names, runtime output, static no-import behavior, invalid declaration rejection, explicit VM and debugger rejection, and load-time failure for an undefined symbol.
- **Verification:** `scripts/rebuild_flowc.sh` passes byte-identical fixed-point rebuilding (**1,545,837 B**); `scripts/verify.sh` passes **12/12** gates (Phase 1 **11/11**, Phase 2 **124/124**, checksum/W^X **9/9**, bounded GC `maxrss_kb=10120`). Full conformance passes **136/136** examples, **196/196** supported probes, and **60** WASM closure negatives; `FLOWCODE_CONFORMANCE=PASS`.
- **Artifacts:** `bin/flowc` is **1,545,837 B** (SHA-256 `eed7ac2dc4bac1d630a24ea0d5adbda28d3932491178b869e38b33846a207d1e`); `bin/flow_debug` is **284,068 B** (SHA-256 `5ba44cfb2f826f66b3582761858e8fad1f0caeb63a5d44746063db113bcc8b62`); all nine binaries total **2,255,800 B**. Broader C ABI and capability work remains open; this slice does not unblock Slint/FloworkOS.

### Reverse C FFI `#029` One-Integer Argument Slice (2026-12-28)

- **Boundary:** native Linux x86-64 imports from `libc.so.6` accept zero arguments or one FlowCode `int` argument. The compiler checks that the argument is an integer literal or `int`-typed local, rejects missing/excess arguments, and the PLT stub moves the 64-bit word into `rdi`. Return values are read from `rax` as FlowCode `int`; the import declaration does not express or check the C return type.
- **Focused cases:** `examples/phase2/122-c-ffi-integer-arguments.flow` calls `labs(-42)` and prints `42`. `scripts/conformance.py::run_ffi_frontend_checks` verifies the native result and rejects wrong call arity, string/bool argument values, unsupported argument type declarations, and declarations with excess parameters. Existing zero-argument imports, VM/debugger rejection, missing-symbol loader diagnostics, and static programs without imports also pass.
- **Verification:** `bash scripts/verify.sh` passes all **12/12** gates (Phase 1 **11/11**, Phase 2 **125/125**, checksum/W^X **9/9**) and confirms byte-identical fixed point at **1,557,073 B**. `python3 scripts/conformance.py` passes **137/137** examples, **197/197** supported probes, **60** WASM closure negatives, and `FLOWCODE_CONFORMANCE=PASS`. The small-GC run reports `maxrss_kb=10,240`; the large-GC run reports `maxrss_kb=26,904`.
- **Artifact:** `bin/flowc` is **1,557,073 B**, SHA-256 `cbc7c831cd291f1144fd6ed9245b2858acd6d8d798dd49b6b4f34da7296769b6`; the nine binaries total **2,267,036 B**. General ABI types, explicit return typing, other libraries, capability gating, pointer/ownership, callbacks, and backend parity remain open; this does not unblock Slint or FloworkOS FO-5.

### Inherited-stdio `sys.run_inherit_timeout` (2026-12-28)

- **API:** native x86-64 process launch now supports inherited stdin/stdout/stderr, live output, bounded timeout, surfaced exec errors, and reliable timeout kill/reap. `ProcessOutput.stdout` and `.stderr` are empty in inherited mode; existing capture-mode behavior remains unchanged.
- **Focused cases:** `scripts/conformance.py::run_inherited_process_checks` passes live stdout/stderr before child exit, inherited stdin, status `7`, exec failure, zero-timeout rejection, live output under timeout, and `/proc` child-reap verification.
- **Verification:** fixed-point `flowc` rebuild is byte-identical (**1,535,086 B**); `scripts/verify.sh` passes **12/12** gates including Phase 2 **123/123**, checksum/W^X **9/9**, and bounded GC (`maxrss_kb=10116`). Full conformance passes **135/135** examples, **196/196** supported probes, and **60** WASM closure negative cases; `FLOWCODE_CONFORMANCE=PASS`.
- **Artifacts:** `bin/flowc` SHA-256 `652b273ecd243c72da967e9eabc7b008cec7a522eb4cbaf733d375607d7ce473`; all nine binaries total **2,244,740 B**.

### WASM GC Global-Type Rebuild Regression Repair (2026-12-27)

- **Regression:** a fresh `flow_wasm` rebuild emitted invalid modules because GC globals `g6`, `g9`, `g10`, and `g11` were declared with types that disagreed with their generated uses. `compiler_fc/flow_wasm.flow` now declares those globals as `i32`, `i64`, `i32`, and `i64`, respectively.
- **Verification:** the original first-class closure reproducer passes in Node/WASM with output `11, 14, 12, 18, 11, 13, 3, 9, 11, 4`; GC lifecycle output is `1, 0, 1, 10002`. Conformance passes **134/134** examples, **195/195** supported probes, and **60** WASM closure negatives. Closure lifecycle parity passes; `scripts/verify.sh` passes **12/12** gates (Phase 1 **11/11**, Phase 2 **122/122**); fuzz passes **220/220** with zero crashes; checksum and static W^X checks pass **9/9**.
- **Artifact:** `bin/flow_wasm` is **141,732 B** (SHA-256 `5b9cdf1a514d66026cf3e9066b73f036400b8ea1d9cb1d7a7690eb2273dc098d`); the nine binaries total **2,236,324 B**.

### 025.9.E2–E4 — Closure Lifecycle and Cross-Backend Acceptance (2026-12-27)

- **Acceptance:** `scripts/test-closure-lifecycle-parity.py` runs conformance, callback-map removal, and direct/piped callback call-frame GC fixtures.
- **Verification:** conformance reports native/VM parity and `WASM_CLOSURES=OK`, callback removal reports `PASS`, direct/piped call-frame output is `["12","12"]`, and the runner reports `CLOSURE_LIFECYCLE_PARITY=PASS`.
- **Scope:** closes the existing supported native/VM/WASM lifecycle subset and preserves FLWC v1/v2. Unsupported capture/return forms and end-to-end error-path uniformity remain open.

### 025.9.E1 — WASM Closure Ownership Contract (2026-12-27)

- **Contract:** `doc/WASM_CLOSURE_TRACING_V1.md` defines allocation ownership, explicit and implicit root release, collection callback removal/replacement, frame lifetime, stale-generation handling, and deterministic negative outcomes.
- **Verification:** `python3 scripts/test-wasm-closure-tracing-contract.py` → **`WASM_CLOSURE_TRACING_CONTRACT=PASS`**; `python3 -m py_compile scripts/test-wasm-closure-tracing-contract.py` passes.
- **Scope:** this closes E1 contract definition only. E2–E4 lifecycle implementation and parity remain open.

### 025.9.D5 — WASM Collection Reachability Negatives (2026-12-27)

- **Regression:** `closure_map_delete_lifecycle.flow` verifies first/second map removal, absence, empty length, fallback invocation, explicit-root collection, and retained callback invocation. `closure_gc_stale_reuse.flow` verifies stale handles trap after reclaimed block reuse.
- **Verification:** `python3 /home/mrflow/Projects/floworkos/scripts/test-wasm-callback-removal.py` → **PASS** with exact output `["1","1","0","0","0","15","15"]`; `python3 scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`134/134` examples, `195/195` supported probes, `60` WASM closure negatives).
- **Scope:** this closes removed/deleted entry reachability negatives and stale-reuse traps for the supported WASM subset. Full ownership contracts and native/VM/WASM lifecycle parity remain open.

### 025.9.D4 — WASM Callback Call-Frame Retention (2026-12-27)

- **Regression:** `examples/wasm_selfhosted/closure_gc_call_frame.flow` creates an escaped callback, calls it directly and through the pipeline, and executes `wasm_gc.collect` inside the callback frame before invoking it.
- **Verification:** Node/WASM output is `{"rc":0,"out":["12","12"]}` for direct and piped calls. Full `python3 scripts/conformance.py` passes **134/134** examples, **195/195** supported probes, and **60** WASM closure negatives.
- **Scope:** this closes the supported callback-parameter direct/piped call-frame retention slice only. Local nested-frame scope exactness, collection replacement/deletion reachability, ownership, and cross-backend lifecycle gates remain open.

### 025.9.D3 — WASM Call-Frame Tracing Contract (2026-12-27)

- **Contract:** `doc/WASM_CLOSURE_TRACING_V1.md` defines callback-parameter/local lifetime for direct and piped calls, nested frames, every return path, callback adapters, escaping-boundary rules, and separate implicit-root overflow/underflow behavior.
- **Verification:** `python3 scripts/test-wasm-closure-tracing-contract.py` → **`WASM_CLOSURE_TRACING_CONTRACT=PASS`**; `python3 -m py_compile scripts/test-wasm-closure-tracing-contract.py` passes.
- **Scope:** this closes D3 contract definition only. D4 call-frame implementation, D5 collection reachability, ownership, lifecycle, and cross-backend acceptance remain open.

### 025.9.D1 — WASM Closure Tracing Contract (2026-12-27)

- **Contract:** `doc/WASM_CLOSURE_TRACING_V1.md` defines closure-local, callback-parameter, `wasm_list`/`wasm_map`, generation, bounded-root, stale-handle, and positive/negative collection tracing behavior.
- **Verification:** `python3 scripts/test-wasm-closure-tracing-contract.py` → **`WASM_CLOSURE_TRACING_CONTRACT=PASS`**; `python3 -m py_compile scripts/test-wasm-closure-tracing-contract.py` passes.
- **Scope:** this closes the tracing contract only. Collection, call-frame implementation, reachability negatives, ownership, and cross-backend lifecycle gates remain open.

### 025.9.D2 — WASM Closure Collection Roots (2026-12-27)

- **Regression:** list-only and map-only fixtures store one closure, collect it, retrieve it, and invoke it without source-level `root_push`. The implementation registers the first collection closure through the existing generation-tagged GC root stack and skips implicit registration when explicit roots are already in use.
- **Verification:** fixed-point rebuild passes byte-identically; verification passes 12/12, conformance passes 134/134 examples and 195/195 supported probes, fuzz passes 220/220 with zero crashes, and checksum/W^X pass 9/9. `bin/flow_wasm` is 141,732 B (SHA-256 `5b9cdf1a514d66026cf3e9066b73f036400b8ea1d9cb1d7a7690eb2273dc098d`).
- **Scope:** this closes collection-root setup for first closure list/map entries only. Replacement/deletion reachability, call-frame tracing, and complete ownership/lifecycle parity remain open under D3–D5.

### Wave 121 — WASM Closure-Local Automatic Roots (`#025.9`, 2026-12-27)

- **Regression:** `flow_wasm` tracks closure local names and emits bounded automatic root push/pop pairs around `wasm_gc.collect`. `closure_gc_auto_local_root.flow` creates an adder closure, collects with no source-level `root_push`, and verifies it remains callable (`12`) plus a live collection count (`1`). Explicit `root_push/root_pop` remains an override and preserves existing UAF/stale-root behavior.
- **Verification:** `bash scripts/rebuild_flowc.sh` passes byte-identical fixed-point rebuilds and **12/12** verification gates (Phase 1 **11/11**, Phase 2 **122/122**); conformance passes **134/134** examples, **195/195** supported probes, and **60** WASM closure negative cases; fuzz passes **220/220** with zero crashes. Checksum/W^X checks pass **9/9**. `bin/flow_wasm` is **141,732 B** (SHA-256 `5b9cdf1a514d66026cf3e9066b73f036400b8ea1d9cb1d7a7690eb2273dc098d`); `bin/flowc` remains **1,526,670 B**; all nine binaries total **2,236,324 B**.
- **Scope:** this adds only closure-local root tracking before GC collection. Call frames, collection contents, exact scope ownership, automatic collection tracing, broader capture/return parity, and complete lifecycle/error-path acceptance remain open; `#025` stays **PARTIAL**.

### FO-1.2 — WASM Closure-Map Removal Lifecycle (2026-12-27)

- **Regression:** `examples/wasm_selfhosted/closure_map_delete_lifecycle.flow` registers an integer callback in `wasm_map`, verifies presence, deletes it, verifies absence and empty-map length, rejects the second delete by checking deletion status `0`, invokes a fallback and the explicitly rooted callback after collection. The `floworkos/scripts/test-wasm-callback-removal.py` Node runner verifies the exact result sequence.
- **Scope:** this closes one WASM callback-removal lifecycle slice, not automatic rooting or complete `#025` ownership/lifecycle parity.

### Wave 120 — Typed Closure-Map `get_or` (`#025.9`, 2026-12-27)

- **Regression:** the WASM backend supports `wasm_map.get_or` for closure maps, returning either the stored callback or a fallback with the same int/float result signature. The Node fixture verifies hit/miss paths through an alias and fallback behavior for an empty map. Four negative cases reject invalid arity, a nonclosure fallback, an ordinary map, and callback return-signature mismatch.
- **Verification:** `bash scripts/rebuild_flowc.sh` passes byte-identical fixed-point compiler rebuilds and **12/12** gates (Phase 1 **11/11**, Phase 2 **122/122**); conformance passes **134/134** examples, **195/195** supported probes, and **60** WASM closure negatives. `python3 scripts/fuzz_smoke.py` passes **220/220** with zero crashes; checksum/W^X checks pass **9/9**. `bin/flow_wasm` is **138,389 B** (SHA-256 `22c7e4bf8fffd89dd12c3631cdfd4f29761cb202457925657f764c9b0d390c66`); `bin/flowc` remains **1,526,670 B**; all nine binaries total **2,232,981 B**.
- **Scope:** closure-only fallback semantics are explicit; ordinary maps with arbitrary fallback values are not enabled by this change. Collection tracing, automatic roots, and broader capture/return parity remain open; `#025` remains **PARTIAL**.

### Wave 119 — Six-Capture Mixed WASM Closure Lifecycle (`#025.9`, 2026-12-27)

- **Regression:** `closure_mixed_capture_layout.flow` adds the capture layout `int,float,int,float,float,int`; its sixth integer capture contributes to a float callback result. The closure is retained in list/map storage through 10,000 replacements, explicitly rooted with the existing five-capture callback across GC, and invoked before/after collection. A negative fixture rejects an integer local declared as a sixth float capture.
- **Verification:** `bin/flow_fmt --check` and `python3 -m py_compile scripts/conformance.py` pass. `python3 scripts/conformance.py` passes **134/134** examples, **195/195** supported probes, and **56** WASM closure negatives (`FLOWCODE_CONFORMANCE=PASS`). No compiler or release binary changed.
- **Scope:** this verifies one additional capture layout and explicit-root retention only. Automatic rooting, broader capture/return parity, ownership, and complete lifecycle/error-path coverage remain open; `#025` remains **PARTIAL**.

### Wave 118 — WASM Float Arithmetic with Integer Captures (`#025.9`, 2026-12-27)

- **Regression:** `closure_float_capture_arithmetic.flow` adds `wasm_f64.add/sub` callbacks whose two moved captures are integers. The generated helpers explicitly convert both operands to f64; Node output adds `14`, `14`, `6`, `6`. Mixed int/float capture layouts produce `13`, `13`, `-1`, `-1`. Two integration cases also combine an int-capture conversion with callback-argument conversion in opposite operand orders, producing `8`, `9`, `-8`, `-7`. An unknown operand is rejected at compile time.
- **Verification:** `bash scripts/rebuild_flowc.sh` passes byte-identical fixed-point compiler rebuilds and **12/12** gates (Phase 1 **11/11**, Phase 2 **122/122**); conformance passes **134/134** examples, **195/195** supported probes, and **55** WASM closure negatives. `python3 scripts/fuzz_smoke.py` passes **220/220** with zero crashes. Checksum/W^X checks pass **9/9**. `bin/flow_wasm` is **136,507 B** (SHA-256 `9a04f7513120956e55549060959333aac87eb2a394b09ae3407ce686476db8c4`); `bin/flowc` remains **1,526,670 B** (SHA-256 `b55592905eb7270bf1776fe2369e74765fba07a39a32575bd8813c5292e2f603`); all nine binaries total **2,231,099 B**.
- **Scope:** this converts integer captures only for the bounded `wasm_f64` closure arithmetic subset. It does not add general capture/return parity or automatic GC roots; `#025` remains **PARTIAL**.

### Wave 117 — WASM Float-Capture Arithmetic with Integer Callback Input (`#025.9`, 2026-12-27)

- **Regression:** `closure_float_capture_arithmetic.flow` now exercises `wasm_f64.add` and `wasm_f64.sub` with the closure's integer callback argument converted via `wasm_f64.from_int`, for both operand positions. Node output extends the previous four captured-float operations with `12`, `13`, `-3`, `-2`; at this point in sequence, captured integer operands remain rejected; Wave 118 extends the conversion to moved integer captures.
- **Verification:** `sh scripts/verify.sh` passes **12/12** gates (Phase 1 **11/11**, Phase 2 **122/122**); `python3 scripts/conformance.py` passes **134/134** examples, **195/195** supported probes, and **55** WASM closure negatives; `python3 scripts/fuzz_smoke.py` passes **220/220**, zero crashes. `sha256sum -c bin/SHA256SUMS` and static W^X checks pass **9/9**. `bin/flow_wasm` is **135,212 B** (SHA-256 `83d0909eb1c4566c1cba7155173ec738674fd8d4cc0c229ef79fdf772cba9174`); `bin/flowc` remains **1,526,670 B** (SHA-256 `b55592905eb7270bf1776fe2369e74765fba07a39a32575bd8813c5292e2f603`); nine binaries total **2,229,804 B**.
- **Scope:** this adds only an explicit int-to-float conversion for the callback argument in the bounded closure float-operation subset; at this point in sequence, captured ints remain rejected; Wave 118 extends conversion to moved integer captures. Broader capture/return parity and automatic rooting remain open.

### Wave 116 — Five-Slot Mixed Integer/Float WASM Closure Captures (`#025.9`, 2026-12-27)

- **Regression:** `119-wave116-five-capture-closure.flow` verifies escaping five-int and mixed int/float closures return `7` and `2` identically on native and VM. `closure_mixed_capture_layout.flow` exercises a fifth capture in an `int,float,int,float,float` environment; the callback reads the fifth float capture. It is retained in WASM list/map collections through 10,000 in-place replacements, explicitly rooted across GC, and invoked before and after collection. Node/WASM output is `20`, `15`, `20`, `20`, `18`, `18`, `18`, `18`. Conformance rejects a mismatched fifth capture type.
- **Verification:** `python3 scripts/conformance.py` passes **134/134** examples, **195/195** supported probes, and **55** WASM closure negatives (`FLOWCODE_CONFORMANCE=PASS`). Both fixtures pass `bin/flow_fmt --check`; `python3 -m py_compile scripts/conformance.py` passes. No compiler source or release binary changed.
- **Scope:** this verifies one additional scalar capture layout and explicit-root lifecycle, not general capture-type parity, automatic rooting, ownership, or full lifecycle/error-path behavior; `#025` stays **PARTIAL**.

### Wave 114 — Native Linux Filesystem Mount (`#223`, 2026-12-27)

- **Regression:** `fs.mount(source, target, filesystem, flags, data)` lowers to Linux `mount(2)` on native x86-64 and returns `IoError` for syscall failures. The FlowCode example exercises an unavailable filesystem error; conformance rejects wrong types for every argument and missing arguments. The FloworkOS mount utility whitelists only the fixed `proc`, `sysfs`, and `/run` tmpfs operations required by boot.
- **Verification:** `scripts/rebuild_flowc.sh` passes byte-identical fixed-point builds and **12/12** gates (Phase 1 **11/11**, Phase 2 **121/121**); conformance passes **133/133** examples, **195/195** supported probes, and 54 WASM closure negatives; fuzz passes **220/220**, zero crashes; checksums and static W^X pass **9/9**. `bin/flowc` is **1,526,670 B** (SHA-256 `b55592905eb7270bf1776fe2369e74765fba07a39a32575bd8813c5292e2f603`); all nine binaries total **2,229,278 B**. FloworkOS host CLI/error tests pass; QEMU verifies proc/sysfs mounts, the unavailable-filesystem error path, ext4 persistence and console regressions, and Slint `/run` tmpfs/input regressions.
- **Scope:** the kernel's `CAP_SYS_ADMIN` check is the privilege boundary; the primitive does not independently restrict paths, flags, or mount data. Callers must provide NUL-free strings. It blocks in the kernel and is unavailable to VM/WASM/freestanding targets. `scripts/build-and-test.sh` could not rebuild the unchanged kernel because Flex is missing; all userspace and QEMU acceptance steps were run directly against the existing verified kernel image.

### Wave 113 — Native Linux Filesystem Sync (`#222`, 2026-12-27)

- **Regression:** `fs.sync_filesystem(path)` opens a directory with `openat2`/`O_DIRECTORY`, calls Linux `syncfs`, and closes the descriptor; syscall and filesystem failures return `IoError`. Non-string paths are rejected at compile time. The positive example syncs the current directory. Conformance checks regular-file and missing-path errors, rejects FIFOs within a 10-second bound, verifies absolute-path confinement, and rejects invalid types.
- **Verification:** `scripts/rebuild_flowc.sh` passes byte-identical stage-1/stage-2 and verification fixed-point builds (**1,521,169 B**, SHA-256 `6244cc88a021be7e3e3a250a8c9c0f2e91a6ce476654272e556e3fa091d8d0ed`); all verification gates pass **12/12** (Phase 1 **11/11**, Phase 2 **120/120**), checksums/W^X **9/9**, conformance **132/132** examples, **194/194** supported probes, 54 WASM closure negatives, and fuzz **220/220** with zero crashes. GC small-churn RSS is **10,116 KiB**; all nine release binaries total **2,223,777 B**. FloworkOS host utility checks pass (success, argument rejection, confinement); QEMU ext4 creation and retained-persistence boots pass, and the console interaction confirms the second filesystem sync returns.
- **Scope:** this is a blocking native Linux x86-64 API for syncing the filesystem containing a directory; it does not provide a timeout or retry `EINTR`. Other targets remain unsupported.

### Wave 112 — WASM Rooted Float-Capture Collection/Storage (`#025.9`, 2026-12-27)

- **Regression:** `closure_gc_float_rooted_retention.flow` creates a float-returning closure with a moved float capture, explicitly roots it, stores it through aliased list and map handles, collects, retrieves and invokes both aliases, then pops the root and collects again. Node/WASM output is `5`, `5`; `flow_fmt --check` passes.
- **Verification:** `./bin/flow_fmt examples/wasm_selfhosted/closure_gc_float_rooted_retention.flow --check` passes. `python3 scripts/conformance.py` passes **131/131** examples, **193/193** supported probes, and **54** WASM closure negatives. `sh scripts/verify.sh` passes **12/12** (Phase 1 **11/11**, Phase 2 **119/119**) with byte-identical fixed-point `flowc` (**1,517,255 B**, SHA-256 `f24d29f4c8c0d8988127a68406ede2396a3872ad788af42cbb67df631df42916`), checksum/W^X checks **9/9**, and GC small-churn RSS **10,072 KiB**. `python3 scripts/fuzz_smoke.py` passes **220/220**, zero crashes. No compiler source or release binary changed; `bin/flow_wasm` remains **134,686 B** (SHA-256 `75159bb97f5883a5e43446380d0d61e286689dc53b9e1983dee38646d8c70fc5`), and all nine release binaries remain **2,219,863 B**.
- **Scope:** this checks explicit-root collection for the moved-float closure subset only; roots remain manual and `#025` stays **PARTIAL**.

### Wave 111 — Stale Explicit Root After Closure Reuse (`#025.10`, 2026-12-27)

- **Regression:** `closure_gc_stale_root_reuse.flow` reclaims a closure environment, reuses its block for a new closure, pushes the old generation-tagged handle as an explicit root, and collects. The replacement is not kept alive through the stale root, and a subsequent invocation traps as expected.
- **Verification:** `scripts/conformance.py` passes **131/131** examples, **193/193** supported probes, and **54** WASM closure negatives. `sh scripts/verify.sh` passes **12/12** (Phase 1 **11/11**, Phase 2 **119/119**) with byte-identical fixed-point `flowc` (**1,517,255 B**, SHA-256 `f24d29f4c8c0d8988127a68406ede2396a3872ad788af42cbb67df631df42916**) and checksum/W^X checks **9/9**. `python3 scripts/fuzz_smoke.py` passes **220/220**, zero crashes. No compiler source or release binary changed; all nine binaries remain **2,219,863 B**.
- **Scope:** this verifies generation-aware marking for explicit roots only; it does not add automatic rooting, and `#025` stays **PARTIAL**.

### Wave 110 — WASM Explicit-Root Stack Bounds (`#025.10`, 2026-12-27)

- **Regression:** `closure_gc_root_stack_capacity.flow` fills the 1,024-entry explicit-root stack with a closure and GC object references, collects, and confirms the rooted closure remains callable (`3`). It then removes all roots and collects again. `closure_gc_root_stack_overflow.flow` verifies the 1,025th root push traps; `closure_gc_root_stack_underflow.flow` verifies popping an empty stack traps. All three fixtures are built and executed by the Node/WASM conformance path.
- **Verification:** the three fixtures pass `flow_fmt --check`; `scripts/verify.sh` passes **12/12** (Phase 1 **11/11**, Phase 2 **119/119**) with byte-identical fixed-point `flowc` (**1,517,255 B**, SHA-256 `f24d29f4c8c0d8988127a68406ede2396a3872ad788af42cbb67df631df42916`) and checksum/W^X checks **9/9**. `scripts/conformance.py` passes **131/131** examples, **193/193** supported probes, and **53** WASM closure negatives. `scripts/fuzz_smoke.py` passes **220/220**, zero crashes. All nine release binaries remain **2,219,863 B**; `bin/flow_wasm` remains **134,686 B**, SHA-256 `75159bb97f5883a5e43446380d0d61e286689dc53b9e1983dee38646d8c70fc5`.
- **Scope:** this verifies the current explicit-root stack's capacity and failure behavior. It does not add automatic rooting or closure backend parity; roots remain explicit and `#025` stays **PARTIAL**.

### Wave 109 — Generation-Safe WASM Closure Reuse (`#025.9`, 2026-12-27)

- **Compiler and regression:** WASM closure values now encode a monotonically increasing generation with the low 32-bit environment pointer. Closure invocation traps when the handle generation differs from the allocated GC block; explicit-root marking also requires a matching generation. `closure_gc_stale_reuse.flow` reclaims a closure environment, allocates a replacement into reused storage, and verifies the stale closure traps rather than invoking the replacement. Existing fresh-closure churn, rooted retention/release, and pre-reuse stale-use checks also pass.
- **Verification:** `sh scripts/verify.sh` passes **12/12** (Phase 1 **11/11**, Phase 2 **119/119**), with byte-identical fixed-point `flowc` at **1,517,255 B** (SHA-256 `f24d29f4c8c0d8988127a68406ede2396a3872ad788af42cbb67df631df42916`), checksum/W^X checks **9/9**, and formatter/test-runner checks passing. `scripts/conformance.py` passes **131/131** examples, **193/193** supported probes, and **51** WASM closure negatives; `scripts/fuzz_smoke.py` passes **220/220** with zero crashes. `bin/flow_wasm` is **134,686 B** (SHA-256 `75159bb97f5883a5e43446380d0d61e286689dc53b9e1983dee38646d8c70fc5`); all nine binaries total **2,219,863 B**. Explicit roots remain necessary; automatic scanning of locals, call frames, or collections and broader closure parity remain open. `#025` stays **PARTIAL**.

### Wave 108 — Managed WASM Closure-Environment Lifecycle Slice (`#025.9`, 2026-12-27)

- **Compiler and regressions:** `wasm_closure_new` now allocates closure environments through the GC allocator. The collector's empty-root branch now reaches sweep, and sweep traverses every allocated block. `closure_gc_lifecycle.flow` creates 10,000 fresh closures with a collection before each creation and verifies stable heap use; `closure_gc_rooted_retention.flow` verifies an explicitly rooted closure survives collection, remains callable, and is reclaimed after root removal; `closure_gc_use_after_free.flow` verifies a stale closure traps after reclamation before its block is reused.
- **Verification:** `scripts/verify.sh` passes **12/12** (Phase 1 **11/11**, Phase 2 **119/119**); `scripts/conformance.py` passes **131/131** examples, **193/193** supported probes, and **50** WASM closure negatives; `scripts/fuzz_smoke.py` passes **220/220**; checksums and static W^X checks pass **9/9**. The self-hosted `flowc` fixed point remains byte-identical at **1,517,255 B** (SHA-256 `f24d29f4c8c0d8988127a68406ede2396a3872ad788af42cbb67df631df42916`). `bin/flow_wasm` is **133,274 B** (SHA-256 `00f893e1ca64e9c27dce8f9a01ae8f7bcaf1fb1259fabf4cf77eb9c8dd384b77`); the nine binaries total **2,218,451 B**.
- **Scope:** closure roots are still explicit via `wasm_gc.root_push`; locals, call frames, and collection contents are not scanned automatically. The stale-use negative covers reclamation before block reuse only; generation-safe stale handles after reuse remain open. Broader capture/return and cross-backend lifecycle parity remain open, so `#025` stays **PARTIAL**. FLWC v1/v2 and opcode meanings are unchanged.

### Wave 107 — WASM Typed Callback Passing After Collection Aliasing (`#025.9`, 2026-12-26)

- **Regression:** `examples/wasm_selfhosted/closure_alias_typed_callback.flow` stores `fn(int) -> float` closures through local `set` aliases for a WASM list and map, performs 128 in-place updates, retrieves through the original collection names, and passes both callbacks to a typed parameter. Node/WASM output matches the expected `2`, `7`; a negative rejects passing an aliased float-returning callback to an int-returning parameter.
- **Verification:** `scripts/conformance.py` builds and executes this fixture with the Node runner and reports `alias_typed_callback=OK`; full conformance passes **131/131** examples, **193/193** supported probes, and 49 WASM closure negatives. No compiler source or release binary changed; Wave 106 remains the active fixed-point baseline.

### Wave 106 — Structural Closure List Alias Type Preservation (`#025.10`, 2026-12-26)

- **Regression:** `examples/phase2/118-wave106-result-float-closure-list-alias-callback.flow` passes a returned `Result<float,#RangeError>` closure through list growth and a `set` alias, stores/retrieves it through a map alias in the same caller, and invokes both typed callbacks after 128 allocation-churn iterations. Native and VM output match.
- **Verification:** `scripts/rebuild_flowc.sh` regenerates `compiler_fc/flowc.flow`, produces byte-identical stage-1/stage-2 compilers (**1,517,255 B**, SHA-256 `f24d29f4c8c0d8988127a68406ede2396a3872ad788af42cbb67df631df42916`), and passes `scripts/verify.sh` **12/12** (Phase 1 **11/11**, Phase 2 **119/119**); conformance passes **131/131** examples, **193/193** supported probes, and 48 WASM closure negatives; fuzz passes **220/220**; checksums and static W^X pass **9/9**. Nine binaries total **2,218,063 B**.
- **Scope:** this fixes local structural callback typing through `set` list aliases; it does not broaden closure returns. WASM parity, ownership/reclamation, and complete lifecycle/error-path coverage remain open; `#025` stays **PARTIAL**. FLWC v1/v2 and opcode meanings are unchanged.

### Wave 105 — `Result<float,#RangeError>` Closure Collection Lifecycle (`#025.10`, 2026-12-26)

- **Regression:** `examples/phase2/117-wave105-result-float-closure-lifecycle.flow` passes the selected float-Result callback through a growing list and list alias, then a map alias; callbacks are retrieved and invoked after 128 allocation-churn iterations. The fixture verifies native/VM parity across Ok/Err paths, predicates, unwrap/expect, and error formatting. Conformance rejects a stored callback passed to a mismatched Result payload signature.
- **Verification:** fixed-point rebuild remains byte-identical (**1,517,139 B**, SHA-256 `b2586569697950e738a9110a811e2e1d92ca6507b872b80844b060f5ee63f612`); `scripts/verify.sh` → **12/12 PASS** (Phase 1 **11/11**, Phase 2 **118/118**); conformance → **130/130 examples**, **193/193 supported probes**, 48 WASM closure negatives; fuzz → **220/220**, zero crashes; checksums and static W^X → **9/9 OK**. No compiler or release binary changed; nine binaries total **2,217,947 B**.
- **Scope:** this adds lifecycle coverage for one already-supported scalar Result callback type, not broader return support. Other float-valued Result signatures, broader aggregates, WASM parity, ownership/reclamation, and complete lifecycle/error-path coverage remain open; `#025` stays **PARTIAL**.

### Wave 104 — Structural `Result<float,#RangeError>` Closure Returns (`#025.3`, 2026-12-26)

- **Regression:** `examples/phase2/116-wave104-result-float-closure-returns.flow` verifies escaped callbacks, `Ok(float)` and `Err(RangeError)`, `result.is_ok`/`is_err`, `unwrap`, `expect`, error formatting, and exact native/VM output parity. Conformance rejects a callback with a mismatched Result payload. The VM preserves float bits in values and implements float `math.clamp` plus Result tag `28` formatting/unwrapping.
- **Verification:** `scripts/rebuild_flowc.sh` produced byte-identical stage-1/stage-2 compilers (**1,517,139 B**, SHA-256 `b2586569697950e738a9110a811e2e1d92ca6507b872b80844b060f5ee63f612`); `scripts/verify.sh` → **12/12 PASS** (Phase 1 **11/11**, Phase 2 **117/117**); conformance → **129/129 examples**, **193/193 supported probes**, 48 WASM closure negatives; fuzz → **220/220**, zero crashes; checksums and static W^X → **9/9 OK**. `bin/flow_debug` is **283,759 B**, SHA-256 `72406cbc4517eee918630935253fac48c7772958aaa81f8b733370f5a5423705`; nine binaries total **2,217,947 B**.
- **Scope:** only exact `Result<float,#RangeError>` structural callback returns are added to the selected scalar Result set. Other float-valued Result signatures, broader aggregates, WASM parity, ownership/reclamation, and complete lifecycle/error-path coverage remain open; Wave 105 adds coverage for one collection lifecycle without closing those broader gates. `#025` stays **PARTIAL**. FLWC v1/v2 and opcode meanings are unchanged.

### Wave 103 — Structural `Option<float>` Closure Returns (`#025.3`, 2026-12-26)

- **Regression:** `examples/phase2/115-wave103-option-float-closure-returns.flow` verifies maker escape, captured presence, Some/None, repeated calls, `option.unwrap`, `option.expect`, and exact native/VM parity for `Option<float>`. Conformance adds float to the scalar Option-return matrix and rejects a mismatched float callback payload. The VM fix recognizes the existing float Some tag (`18`) in Option formatting and unwrapping.
- **Verification:** `scripts/rebuild_flowc.sh` produced byte-identical stage-1/stage-2 compilers (**1,516,951 B**, SHA-256 `3b3a27ac8faf4efc2808225c8c1ba46e5a3babf214108ab2503d47390a86c317`); `scripts/verify.sh` → **12/12 PASS** (Phase 1 **11/11**, Phase 2 **116/116**); conformance → **128/128 examples**, **193/193 supported probes**, 48 WASM closure negatives; fuzz → **220/220**, zero crashes; checksums and static W^X → **9/9 OK**. `bin/flow_debug` is **280,965 B**, SHA-256 `d06ae1acee9b4f4b03ad9116f8ea5ea910d1c21d6c0cdd7279837d44641a2970`; nine binaries total **2,214,965 B**.
- **Scope:** only exact `Option<float>` structural callback returns are added to the previously supported scalar set. Other uncovered Option forms and broader WASM parity/lifecycle remain open; `#025` stays **PARTIAL**. FLWC v1/v2 and opcode meanings are unchanged.

### Wave 102 — Depth-Four Option-List Closure Returns (`#025.3`, 2026-12-26)

- **Regression:** `examples/phase2/114-wave102-option-list-depth4-closure-returns.flow` checks maker escape, Some/None, and repeated calls for `Option<list<list<list<list<int>>>>>`. Native and VM output match. Conformance executes depth-four Option-list callback returns for `int`, `string`, `bool`, and `float`, rejects a depth-four payload mismatch, and keeps depth-five signatures explicitly unsupported.
- **Verification:** `scripts/rebuild_flowc.sh` → byte-identical stage-1/stage-2 compilers (**1,516,683 B**, SHA-256 `9ca5cdb27a3f8458f83bfb767a435152ee20687049b8e7cbd034ae03619a9683`); `scripts/verify.sh` → **12/12 PASS** (Phase 1 **11/11**, Phase 2 **115/115**); conformance → **127/127 examples**, **193/193 supported probes**, 48 WASM closure negatives; fuzz → **220/220**, zero crashes; checksums and static W^X → **9/9 OK**. Nine binaries total **2,214,565 B**. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Scope:** selected structural Option-list callback returns now pass through depth four for the four primitive element types. Depth-five Option aggregates, broader closure-return parity on WASM, and complete lifecycle/error-path/ownership coverage remain open; `#025` stays **PARTIAL**.

### Wave 101 — Depth-Four Result-List Closure Returns (`#025.3`, 2026-12-26)

- **Regression:** `examples/phase2/113-wave101-result-list-depth4-closure-returns.flow` verifies an escaped callback returning `Result<list<list<list<list<int>>>>,#BoundsError>`, successful `collections.take`/`skip`, and negative-index `Err`. Native and VM output match. Conformance executes `Result<list<list<list<list<T>>>>,#BoundsError>` callbacks for `int`, `string`, `bool`, and `float` at depths one through four, rejects a depth-four payload mismatch, and explicitly rejects depth five.
- **Verification:** `scripts/rebuild_flowc.sh` → byte-identical stage-1/stage-2 compilers (**1,514,387 B**, SHA-256 `dc30193237bd61072eacab850d101503ceaac8785587de38c37d2ababa6a1606`); `scripts/verify.sh` → **12/12 PASS** (Phase 1 **11/11**, Phase 2 **114/114**); conformance → **126/126 examples**, **193/193 supported probes**, 48 WASM closure negatives; fuzz → **220/220**, zero crashes; checksums and static W^X → **9/9 OK**. Nine binaries total **2,212,269 B**. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Scope:** selected `Result<list<T>,#BoundsError>` closure returns now pass through depth four for the four primitive element types. Result-list depth five, unsupported Result error/payload combinations, broader WASM parity, and complete lifecycle/error-path and ownership coverage remain open; `#025` stays **PARTIAL**.

### Wave 100 — Four-Slot Mixed Integer/Float WASM Closure Captures (`#025.9`, 2026-12-26)

- **Regression:** `examples/wasm_selfhosted/closure_mixed_capture_layout.flow` adds an `int,float,int,float` capture layout, placing a captured float at environment slot four. All three layouts are stored in WASM list/map collections and exercised through 10,000 in-place replacements before retrieval; Node output is `20`, `15`, `20`, `20`.
- **Verification:** `scripts/conformance.py` → **125/125 examples**, **193/193 supported probes**, **48 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`; `bin/flow_fmt --check` accepts the fixture and `python3 -m py_compile scripts/conformance.py` passes. `sha256sum -c bin/SHA256SUMS` → **9/9 OK**. No compiler source or release binary changed; fixed-point `flowc` remains **1,512,259 B** (SHA-256 `a5f694abebbd3ab2077eac791a3ad71a92d37688a63e07ccf60046edbbd9c382`).
- **Scope:** this adds an upper mixed-capture slot and lifecycle acceptance for already-supported scalar types, not new closure types or ownership guarantees; broader WASM parity and complete lifecycle/error-path coverage remain open.

### Wave 99 — Mixed Integer/Float WASM Closure-Capture Layout (`#025.9`, 2026-12-26)

- **Regression:** `examples/wasm_selfhosted/closure_mixed_capture_layout.flow` creates two float-returning closures with interleaved moved integer/float capture layouts (`int,float,float` and `float,int,float`), stores them in WASM list/map collections, and performs 10,000 in-place replacements before invoking retrieved callbacks. The Node runner returns `20`, `15`, checking float field offsets amid integer captures and persistence through collection writes.
- **Verification:** included in `scripts/conformance.py` → **125/125 examples**, **193/193 supported probes**, and **48 WASM closure negative cases** (`FLOWCODE_CONFORMANCE=PASS`). The fixture passes `flow fmt --check`. No compiler source or binary changed; existing fixed-point **1,512,259 B** (`a5f694abebbd3ab2077eac791a3ad71a92d37688a63e07ccf60046edbbd9c382`), verify **12/12** (Phase 1 **11/11**, Phase 2 **113/113**), fuzz **220/220**, and checksum/W^X **9/9** remain current.
- **Scope:** this checks mixed capture-slot ordering for already-supported int/float closure fields through list/map replacement churn, not new capture types or aggregate returns; broader WASM parity and ownership/reclamation remain open.

### Wave 98 — Option-Closure Lifecycle Through Collection Aliases (`#025.10`, 2026-12-26)

- **Regression:** `examples/phase2/112-wave98-option-closure-lifecycle.flow` returns an Option callback capturing a presence flag, stores Some/None closures in a growing homogeneous list and an aliased closure map, then retrieves and invokes them after 128 allocation-churn iterations. It checks nested Some payload access and None without unwrapping. Native and VM output match exactly: `true`, `1`, `2`, `true`, repeated for list and map. Conformance rejects a stored callback passed to a mismatched Option-return signature.
- **Verification:** `scripts/verify.sh` → **12/12 PASS** (Phase 1 **11/11**, Phase 2 **113/113**); conformance → **125/125 examples**, **193/193 supported probes**, **48 WASM closure negative cases**; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; fixed-point `flowc` remains byte-identical at **1,512,259 B** (SHA-256 `a5f694abebbd3ab2077eac791a3ad71a92d37688a63e07ccf60046edbbd9c382`); checksums and static W^X checks → **9/9 OK**.
- **Scope:** this adds native/VM collection lifecycle coverage for an `Option<list<list<int>>>` callback return and same-environment Some/None closures. Broader capture/return forms, WASM parity, ownership/reclamation, and complete lifecycle/error-path acceptance remain open; `#025` stays **PARTIAL**.

### Wave 97 — Result-List Closure Lifecycle Through Collection Growth (`#025.10`, 2026-12-26)

- **Regression:** `examples/phase2/111-wave97-result-list-closure-lifecycle.flow` returns a depth-three `Result` callback from a maker, seeds a homogeneous closure-list literal, appends it 31 times to force list growth, aliases a closure map and retrieves via `get_or`, then retrieves both callbacks after 128 allocation-churn iterations and passes them to a structural callback parameter. It exercises successful nested payload access and negative-index `Err`; mismatched Result payloads after list and map retrieval are rejected. A negative case also confirms a non-closure ordinary map cannot infer a closure result from its fallback. Native and VM output match exactly: `true`, `1`, `1`, `true`, repeated for both collections. The complete conformance suite passes: **124/124 examples**, **193/193 supported probes**, **48 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`.
- **Verification:** stage-1/stage-2 compilers are byte-identical at **1,512,259 B** (SHA-256 `a5f694abebbd3ab2077eac791a3ad71a92d37688a63e07ccf60046edbbd9c382`); `scripts/verify.sh` → **12/12 PASS** (Phase 1 **11/11**, Phase 2 **112/112**); conformance → **124/124 examples**, **193/193 supported probes**, **48 WASM closure negative cases**; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Scope:** this verifies native/VM list growth and aliased closure-map retrieval through tracked closure-map types, post-churn typed callback passing, and Ok/Err behavior for the selected `Result<list<list<list<int>>>,#BoundsError>` callback. Broader storage/alias forms, WASM parity, ownership/reclamation, and full lifecycle/error-path coverage remain open; `#025` stays **PARTIAL**.

### Wave 96 — Structural Depth-Three Result-List Closure Returns (`#025.3`, 2026-12-26)

- **Regression:** conformance executes `Result<list<list<list<T>>>,#BoundsError>` callbacks at depths one through three for `int`, `string`, `bool`, and `float`, including take/skip, payload unwrap, and Err checks with native/VM parity. It rejects a nested payload mismatch and retains explicit depth-four rejection.
- **Verification:** stage-1/stage-2 compilers are byte-identical at **1,506,705 B** (SHA-256 `7a20dde070a242ccf2ca90c382655e1518f432dc3867f42833549bc98afb7cc5`); `scripts/verify.sh` → **12/12 PASS** (Phase 1 **11/11**, Phase 2 **111/111**); conformance → **123/123 examples**, **193/193 supported probes**, **48 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**. Nine binaries total **2,204,587 B**. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Scope:** this adds only selected native/VM `Result<list<T>,#BoundsError>` callbacks through list depth three. Depth four, other Result errors/aggregates, WASM parity, ownership behavior, and complete lifecycle/error-path coverage remain open, so `#025` stays **PARTIAL**.

### Wave 95 — Structural Nested Result-List Closure Returns (`#025.3`, 2026-12-26)

- **Regression:** `examples/phase2/110-wave95-result-nested-list-closure-returns.flow` checks an escaped callback returning `Result<list<list<int>>,#BoundsError>`, successful take/unwrap, and a negative-index `Err`. Native and VM output match. Conformance runs `collections.take` and `skip`, success/error checks, and payload unwrapping on native and VM for `int`, `string`, `bool`, and `float` at depths one and two. A nested payload mismatch is rejected, and depth-three Result-list callbacks remain explicitly unsupported.
- **Verification:** stage-1/stage-2 compilers are byte-identical at **1,504,873 B** (SHA-256 `51894e47951cc64fd03f3706284bcc6bae8a921cee7d3f662589663f27fedc06`); `scripts/verify.sh` → **12/12 PASS** (Phase 1 **11/11**, Phase 2 **111/111**); conformance → **123/123 examples**, **193/193 supported probes**, **48 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**. Nine binaries total **2,202,755 B**. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Scope:** this adds only selected native/VM `Result<list<T>,#BoundsError>` callback returns through list depth two. Depth three, other Result errors/aggregates, WASM parity, ownership behavior, and complete lifecycle/error-path coverage remain open, so `#025` stays **PARTIAL**.

### Wave 94 — Structural `Result<list<T>,#BoundsError>` Closure Returns (`#025.3`, 2026-12-26)

- **Regression:** `examples/phase2/109-wave94-result-list-closure-returns.flow` checks escaped callbacks returning `Result<list<int>,#BoundsError>` via both `collections.take` and `collections.skip`, positive values, and the negative-index `Err` path. Native and VM outputs match. The initial conformance check accepted all four (`int`, `string`, `bool`, `float`) callback payload types and rejected mismatches; Wave 95 adds native/VM runtime parity for all payloads and nested depth two.
- **Fix:** native type inference for `collections.take` and `collections.skip` now carries the list element type through `Result` and user-function return boundaries, preventing the native backend from treating `result.unwrap` as an integer address.
- **Verification:** stage-1/stage-2 compilers are byte-identical at **1,503,601 B** (SHA-256 `bc1bd217571b5f8e773b39ba753b97502903bf160918c70b64ebf0eb865d40fd`); `scripts/verify.sh` → **12/12 PASS** (Phase 1 **11/11**, Phase 2 **110/110**); conformance → **122/122 examples**, **193/193 supported probes**, **48 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**. Nine binaries total **2,201,483 B**. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Scope:** this adds only selected native/VM structural `Result<list<T>,#BoundsError>` callback returns; broader Result and aggregate coverage, WASM parity, ownership behavior, and complete lifecycle/error-path coverage remain open, so `#025` stays **PARTIAL**.

### Wave 93 — Structural `Option<list<list<list<T>>>>` Closure Returns (`#025.3`, 2026-12-26)

- **Regression:** `examples/phase2/108-wave93-option-depth3-list-closure-returns.flow` checks maker escape, Some/None, and repeated callback calls for `Option<list<list<list<int>>>>`. Native and VM output matches: `true`, `[[[1]]]`, `[[[2]]]`, `true`. The generated conformance matrix accepts depth-three Option-list callback returns for `int`, `string`, `bool`, and `float`, rejects a depth-three payload mismatch, and keeps depth-four Option-list signatures explicitly unsupported.
- **Verification:** stage-1/stage-2 compilers are byte-identical at **1,501,571 B** (SHA-256 `3b5919b84426428c0bb4500ae35bdc88e13f32421e86129922fc202db55dc3f6`); `scripts/verify.sh` → **12/12 PASS** (Phase 1 **11/11**, Phase 2 **109/109**); conformance → **121/121 examples**, **193/193 supported probes**, **48 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**. Nine binaries total **2,199,453 B**. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Scope:** this extends only native/VM structural callback returns to depth-three Option-list payloads for the four primitive types. Depth-four Option aggregates, broader Result/capture parity, WASM parity, ownership behavior, and complete lifecycle/error-path coverage remain open, so `#025` stays **PARTIAL**.

### Wave 92 — Structural Depth-Four Primitive-List Closure Returns (`#025.3`, 2026-12-26)

- **Regression:** `examples/phase2/107-wave92-structural-closure-depth4-returns.flow` checks maker-escaped callbacks and repeated native/VM returns of depth-four lists for `int`, `string`, `bool`, and `float`. Both backends print matching values: `[[[[3]]]]`, `[[[[3]]]]`, `[[[[tag]]]]`, `[[[[tag]]]]`, `[[[[true]]]]`, `[[[[true]]]]`, `[[[[2.5]]]]`, `[[[[2.5]]]]`. Conformance rejects a depth-four payload mismatch and retains explicit depth-five rejection for all four primitive types.
- **Verification:** `scripts/rebuild_flowc.sh` produced byte-identical stage-1/stage-2 compilers (**1,499,579 B**, SHA-256 `97a59c27a991599c96bb806a6622a3885802c6b83a24936c560cd86e651d05c6`); `scripts/verify.sh` → **12/12 PASS** (Phase 1 **11/11**, Phase 2 **108/108**); `scripts/conformance.py` → **120/120 examples**, **193/193 supported probes**, **48 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**. Nine binaries total **2,197,461 B**. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Scope:** this extends only the native/VM primitive-list structural return subset through depth four; depth five and deeper/other aggregate returns remain unsupported. Broader WASM return parity, ownership semantics, and complete lifecycle/error-path coverage remain open, so `#025` stays **PARTIAL**.

### Wave 91 — WASM Float-Capture Arithmetic (`#025.9`, 2026-12-26)

- **Regression:** `examples/wasm_selfhosted/closure_float_capture_arithmetic.flow` creates maker-returned callbacks that apply `wasm_f64.add/sub/mul/div` to two moved `float` captures and invokes each twice. Node WASM prints `15`, `15`, `9`, `9`, `36`, `36`, `4`, `4`. `closure_float_collection_lifecycle.flow` also stores arithmetic-capture closures in a list and map, repeatedly replaces and invokes them for 10,000 cycles, and verifies the expected output. A negative conformance case rejects an integer capture used as a float operand.
- **Verification:** `scripts/verify.sh` → **12/12 PASS** (Phase 1 **11/11**, Phase 2 **107/107**) with a byte-identical `flowc` fixed point (**1,497,984 B**, SHA-256 `01b68f69dcb0cd2669ac64e3c3a712e88ab6e2a79212b910ecd0433a8821e16c`); `scripts/conformance.py` → **119/119 examples**, **193/193 supported probes**, **48 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**. `bin/flow_wasm` is **132,886 B** (SHA-256 `5fed165860e04427844556c02640fe29cb9ec68e1465f22d8a5d42ca2dac0293`).
- **Scope:** arithmetic is limited to `wasm_f64.add/sub/mul/div` over two explicitly moved float captures in the bounded WASM closure subset; wider capture/return parity, resource ownership, and complete lifecycle/error-path coverage remain open, so `#025` stays **PARTIAL**.

### Wave 90 — Structural `Option<list<list<T>>>` Closure Returns (`#025.3`, 2026-12-26)

- **Regression:** `examples/phase2/106-wave90-option-nested-list-closure-returns.flow` verifies an escaped callback returning `Option<list<list<int>>>`, repeated Some values, and None. Native and VM output matches: `true`, `[[1]]`, `[[2]]`, `true`. The generated conformance matrix accepts all four primitive payload types, rejects a nested payload mismatch, and explicitly rejects depth-three Option-list signatures.
- **Compiler marker construction:** nested payloads are built through typed single-level list locals before wrapping in Option, avoiding unsupported inline nested-list literals. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Verification:** stage-1/stage-2 compilers are byte-identical at **1,497,984 B** (SHA-256 `01b68f69dcb0cd2669ac64e3c3a712e88ab6e2a79212b910ecd0433a8821e16c`); `scripts/verify.sh` → **12/12 PASS** (Phase 1 **11/11**, Phase 2 **107/107**); conformance → **119/119 examples**, **193/193 supported probes**, **47 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`; fuzz smoke → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**. The example and Wave 88/89 fixtures pass `flow fmt --check`. `flow fmt compiler_fc/main.flow --check` still aborts with the formatter's `unwrap on None/Err` failure, previously reproduced on unchanged compiler-source controls.
- **Scope:** this extends only native/VM structural callback returns to `Option<list<list<T>>>` for the four primitive payloads. Deeper Option aggregates, broader WASM capture/return/storage parity, and complete lifecycle/error-path coverage remain open; `#025` stays **PARTIAL**.

### Wave 89 — Structural Depth-Three Primitive-List Closure Returns (`#025.3`, 2026-12-26)

- **Regression:** `examples/phase2/105-wave89-structural-closure-depth3-returns.flow` verifies native/VM parity for `list<list<list<int|string|bool|float>>>` callback signatures, including maker escape and repeated invocation. Typed wrapper functions construct the values because inline depth-three list literals are not supported.
- **Type safety:** a negative case rejects a depth-three payload mismatch; all four depth-four primitive-list signatures remain explicit unsupported cases.
- **Verification:** fixed-point stage-1/stage-2 `flowc` is byte-identical at **1,496,312 B**; `scripts/verify.sh` → **12/12 PASS** (Phase 1 **11/11**, Phase 2 **106/106**); conformance → **118/118 examples**, **193/193 supported probes**, **47 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`; fuzz smoke → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Scope:** this verifies bounded native/VM depth-three primitive-list return signatures only. Depth four, other aggregate returns, equivalent WASM behavior, and complete lifecycle/error-path coverage remain open; `#025` stays **PARTIAL**.

### Wave 88 — Structural `Option<list<T>>` Closure Returns (`#025.3`, 2026-12-26)

- **Regression:** `examples/phase2/104-wave88-option-list-closure-returns.flow` verifies direct `Option<list<int>>` returns and an escaped callback, repeated Some values, and None. Native and VM output matches: `true`, `[2, 3]`, `true`, `[3, 4]`, `true`, `[5, 6]`, `true`. The generated conformance matrix covers `Option<list<int|string|bool|float>>`, four payload mismatch negatives, and unsupported float/deeper Option negatives.
- **VM representation:** the VM keeps the existing `Option<Unit>` tag and assigns list-payload Some values a distinct tag, avoiding the previous `Option<Unit>`/`Option<list>` collision. No FLWC v1/v2 layout or opcode meaning changes.
- **Verification:** `sh scripts/rebuild_flowc.sh` → byte-identical stage-1/stage-2 `flowc` (**1,495,269 B**, SHA-256 `389467de7d91821dc2b63bf6783c50147af523ab645cfeeb20eca05fed72badb`), `scripts/verify.sh` **12/12 PASS** (Phase 1 **11/11**, Phase 2 **105/105**), conformance **117/117 examples**, **193/193 supported probes**, **47 WASM closure negative cases**, and `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**.
- **Scope:** this adds native/VM structural callback support for one-level Option-of-list returns and exact payload checks. Deeper aggregate returns, broader WASM capture/return/storage parity, and full lifecycle/error-path coverage remain open; `#025` stays **PARTIAL**.

### Wave 87 — WASM Float-Closure Collection Lifecycle Stress (`#025.10`, 2026-12-26)

- **Regression:** `examples/wasm_selfhosted/closure_float_collection_lifecycle.flow` creates a float-returning closure in a helper, stores it in the caller's typed list and map, then performs 10,000 in-place replacements and invokes both retrieved callbacks each cycle. It sums every return value to `140000`, then retrieves and invokes callbacks again; Node WASM prints `140000, 2, 7, 7, 7`. The previous 10,000-iteration experiment allocated a new list on every pass and exceeded the backend's bounded linear-memory arena; in-place replacement tests callback lifecycle without conflating it with unrelated list-allocation exhaustion.
- **Verification:** `scripts/verify.sh` → **12/12 PASS**, Phase 1 **11/11**, Phase 2 **104/104**, including byte-identical fixed-point `flowc` (**1,494,101 B**, SHA-256 `e6d85ac86b3077077ed151bf625d3f52de6c23f3da6c4e3c6c9634bf3fa972e3`); `scripts/conformance.py` → **116/116 examples**, **193/193 supported probes**, **47 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**. The fixture passes `flow fmt --check`.
- **Scope:** this verifies escaped float-callback storage in both collection kinds, repeated replacement/invocation, and retrieval after 10,000 cycles in Node WASM. It does not verify environment reclamation or complete error paths; broader native/VM/WASM parity and lifecycle acceptance remain open, so `#025.9`, `#025.10`, and parent `#025` stay **PARTIAL**.

### Wave 86 — Native/VM Float-Returning Closure-List Storage (`#025.9`, 2026-12-26)

- **Regression:** `examples/phase2/103-wave86-float-closure-list-storage.flow` stores two float-returning closures in one list, retrieves and invokes them repeatedly, and verifies both remain callable after 10,000 allocation-churn iterations. Native and VM outputs match: `2.5, 2.5, -3.5, -3.5, 2.5, -3.5`. A negative conformance case rejects a list mixing integer- and float-returning closures.
- **Verification:** `scripts/rebuild_flowc.sh` and `scripts/verify.sh` → byte-identical fixed-point compiler (**1,494,101 B**, SHA-256 `e6d85ac86b3077077ed151bf625d3f52de6c23f3da6c4e3c6c9634bf3fa972e3`) and **12/12 PASS**, Phase 1 **11/11**, Phase 2 **104/104**; `scripts/conformance.py` → **116/116 examples**, **193/193 supported probes**, **47 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**. The compiler source and fixture pass `flow fmt --check`.
- **Scope:** the compiler now carries empty-list and closure-list metadata through direct local copies; tests cover alias append, float-closure retrieval/invocation and post-churn lifetime in native/VM, plus mixed-signature rejection. This complements existing native/VM float-map and WASM list/map coverage. Broader capture/return parity, equivalent storage/lifetime behavior for every supported form, and full lifecycle error-path coverage remain open; `#025.9`, `#025.10`, and parent `#025` stay **PARTIAL**.

### Wave 85 — Float-Returning Closure Collection Parameters (`#025.9`, 2026-12-26)

- **Compiler and regression:** `flow_wasm` supports typed `wasm_list<fn(int) -> float>` and `wasm_map<fn(int) -> float>` parameters. Collection kind and callback return-kind checks cover aliases, direct and piped calls, and a collection parameter after a scalar parameter. `examples/wasm_selfhosted/closure_float_collection_parameters.flow` prints `2, 2, 7, 7, 2, 7` in Node WASM. Four negative cases reject list/map kind or callback-signature mismatches and unsupported callback return types.
- **Verification:** `scripts/rebuild_flowc.sh` → byte-identical stage-1/stage-2 `flowc` (**1,493,819 B**); `scripts/verify.sh` → **12/12 PASS**, Phase 1 **11/11**, Phase 2 **103/103**; `scripts/conformance.py` → **115/115 examples**, **193/193 supported probes**, **47 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**. The compiler source and new fixture pass `flow fmt --check`.
- **Artifact and scope:** `bin/flow_wasm` is **132,313 B** (SHA-256 `23af8bba77a8a50733dbb261791f33aefb28d794c7d0ffc2e6ef725d7a7db0ba`); the nine binaries total **2,190,324 B**. FLWC v1/v2 layouts and opcode meanings are unchanged. Broader capture/return parity, equivalent storage/lifetime behavior across native/VM/WASM, and full lifecycle error-path coverage remain open; `#025.9`, `#025.10`, and parent `#025` stay **PARTIAL**.

### Wave 84 — Float-Returning Closure Storage (`#025.9`, 2026-12-26)

- **Compiler and regression:** `flow_wasm` preserves return-kind metadata when a float-returning closure is stored/retrieved through aliased local `wasm_list` and `wasm_map` values. The fixture exercises list push/set/get, map set/get, maker escape, and repeated invocation; `examples/wasm_selfhosted/closure_float_storage.flow` produces `["2","2","2","2","7","7"]` in Node WASM. `examples/phase2/102-wave84-float-closure-storage.flow` verifies native/VM map storage parity with output `2.5, 2.5, -3.5, -3.5`. Three negatives reject mixed integer/float closure signatures in list push, list set, and map set; three reject float closure collection escapes or an integer-returning typed collection parameter; native/VM conformance also rejects heterogeneous callable-map storage.
- **Verification:** `scripts/rebuild_flowc.sh` → byte-identical stage-1/stage-2 `flowc` (**1,493,819 B**); `scripts/verify.sh` → **12/12 PASS**, Phase 1 **11/11**, Phase 2 **103/103**; `scripts/conformance.py` → **115/115 examples**, **193/193 supported probes**, **43 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**. Both new fixtures and the compiler source pass `flow fmt --check`.
- **Artifact and scope:** `bin/flow_wasm` is **130,849 B** (SHA-256 `9915930b9ec0000a664cdf5104a22d85cbd622685f9ae7faab7eed084aaec325`); the float storage WASM module is **1,890 B**. FLWC v1/v2 layouts and opcode meanings are unchanged. Float-returning closure collection parameters, broader capture/return forms, parity for all supported storage/lifetime forms, and full lifecycle error-path coverage remain open; `#025.9`, `#025.10`, and parent `#025` stay **PARTIAL**.

### Wave 83 — WASM Float-Returning Closure Callbacks (`#025.9`, 2026-12-26)

- **Compiler and regressions:** `flow_wasm` accepts typed `fn(int) -> float` callback parameters, validates float-returning closure arguments, and preserves float result formatting through direct callback calls and repeated invocation after maker escape. `examples/wasm_selfhosted/closure_float_callback.flow` produces `["5","5"]` in Node WASM. `examples/phase2/101-wave83-float-closure-callback.flow` produces `0.5` twice with native/VM parity. Conformance rejects an integer-return closure for a float callback, a float-return closure for an integer callback, and unsupported callback return types. At Wave 83, float-returning closures were not yet available in WASM collection storage; Wave 84 adds that bounded subset.
- **Verification:** `scripts/rebuild_flowc.sh` → byte-identical stage-1/stage-2 `flowc` (**1,493,819 B**); `scripts/verify.sh` → **12/12 PASS**, Phase 1 **11/11**, Phase 2 **102/102**; `scripts/conformance.py` → **114/114 examples**, **193/193 supported probes**, **40 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**. New FlowCode examples and `compiler_fc/flow_wasm.flow` pass `flow fmt --check`.
- **Artifact and scope:** `bin/flow_wasm` is **129,766 B** (SHA-256 `85650f6f358ad6d56a627d4e73934b601294b6dd4ba7fe6718035d7eef58ac12`); the float callback WASM module is **375 B**. FLWC v1/v2 layouts and opcode meanings are unchanged. This closes only typed float-return callback invocation; broader capture/return parity, float closure collection storage, ownership typing, and complete lifecycle/error-path coverage keep `#025` **PARTIAL**.

### Wave 82 — Typed WASM Closure-Collection Parameters (`#025.9`, 2026-12-26)

- **Compiler and regression:** `flow_wasm` now supports `wasm_list<fn(int) -> int>` and `wasm_map<fn(int) -> int>` parameters. Collection and closure-kind metadata survive function boundaries and local aliases; direct/piped calls and list/map operations enforce collection kinds. Closure-containing collections are rejected on function return. `examples/wasm_selfhosted/closure_collection_parameters.flow` exercises both collection kinds, aliases, calls, and nonzero parameter positions; Node WASM output is `11, 11, 12, 12, 13, 14`. Thirteen focused negatives reject ordinary collection contents, both wrong collection kinds in direct and piped calls, collection-to-scalar passing, an unsupported signature, both closure-collection return escapes, and list/map operations on the wrong kind.
- **Verification:** `scripts/verify.sh` → **12/12 PASS**, Phase 1 **11/11**, Phase 2 **101/101**, with byte-identical fixed-point `flowc`; `scripts/conformance.py` → **113/113 examples**, **193/193 supported probes**, **39 WASM closure negative cases**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**. The fixture passes `flow fmt --check`.
- **Artifact:** `bin/flow_wasm` is **128,749 B** (SHA-256 `95f895dbdb2a4a89a650f02f18ddecc56720e2bada36415cbb96523425f67587`); nine binaries total **2,186,760 B**. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Scope:** this verifies typed list/map parameters for the integer-returning closure subset, not parity for every supported capture/return form. Broader capture/return coverage and equivalent storage, escape, mismatch, and lifetime behavior across native, VM, and WASM remain open; `#025.9`, `#025.10`, and parent `#025` stay **PARTIAL**.

### Wave 81 — WASM Collection Alias Metadata and Lifecycle Slice (`#025.9`, 2026-12-26)

- **Compiler and regression:** `flow_wasm` propagates closure-kind metadata through local `wasm_map` and `wasm_list` aliases; get/set/push checks resolve the shared collection root. The lifecycle fixture stores and retrieves callbacks through aliases, grows the collections, invokes returned closures repeatedly, and runs after churn. Four alias mismatch negatives verify that closure/non-closure collection typing cannot be bypassed in either direction.
- **Cross-backend check:** `examples/phase2/100-wave81-closure-lifecycle.flow` and `examples/wasm_selfhosted/closure_lifecycle.flow` pass native/VM/Node-WASM lifecycle checks with matching outputs `12, 15, 12, 15, 15, 15`.
- **Verification:** `sh scripts/rebuild_flowc.sh` → byte-identical stage-1/stage-2 `flowc` (**1,493,819 B**, SHA-256 `b5bf999cf32d83011bf66b784b2c9c8616744ec31d92db91a179f20a31b7c81b`); `scripts/verify.sh` → **12/12 PASS**, Phase 1 **11/11**, Phase 2 **101/101**; `scripts/conformance.py` → **113/113 examples**, **193/193 supported probes**, **26** WASM closure negative cases, `FLOWCODE_CONFORMANCE=PASS`; `python3 scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**.
- **Artifact:** `bin/flow_wasm` is **123,469 B** (SHA-256 `236363dcd926d03b4e5ed96de6c32ac45ccdc9be577f4481f32ae738d585b85e`); lifecycle output is `["12","15","12","15","15","15"]`. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Scope:** this verifies local collection aliases and one lifecycle slice, not typed collection parameters or parity for every supported capture/return form. Broader capture/return coverage and remaining lifecycle/error paths keep `#025.9` and `#025.10` open; `#025` remains **PARTIAL**.

### Wave 80 — Typed WASM Float Closure Captures (`#025.9`, 2026-12-26)

- **Compiler and regression:** `flow_wasm` now tags moved `float` captures, preserves float-returning closure identity across maker escape/local assignment, and emits the result as f64 through `io.show`. `examples/wasm_selfhosted/closure_float_capture.flow` computes `2.5`, returns the closure, invokes it, and prints `2.5` in Node WASM. The closure suite rejects string/bool captures, declared/value mismatches, integer operations on float captures or returned float values, float arguments to integer closures, float-returning closures used as `fn(int) -> int` callbacks, and storage of float-returning closures in map/list values.
- **Verification:** `scripts/verify.sh` → **12/12 PASS**, Phase 1 **11/11**, Phase 2 **100/100**, byte-identical fixed-point `flowc` (**1,493,819 B**); `scripts/conformance.py` → **112/112 examples**, **193/193 supported probes**, `WASM_CLOSURES=OK` with **22 negative cases** and float capture/callback/storage guards; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksum and static W^X checks → **9/9 OK**.
- **Artifact:** `bin/flow_wasm` is **122,119 B** (SHA-256 `592b6b5d53d807561c4b9005e07d1a44500640278637b61b97a9cbe90953f9e8`); the float-capture fixture emits a **361 B** WASM module. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Scope:** this closes only a direct float-capture/direct-return slice, not `#025.9`: float-return callback signatures and collection storage, broader capture/return types, collection aliases/parameters, native/VM storage and lifetime parity, and end-to-end lifecycle remain open. `#025.10` also remains open, so `#025` stays **PARTIAL**.

### Wave 79 — Bounded WASM Closure-List Storage (`#025.9`, 2026-12-26)

- **Compiler and regression:** `compiler_fc/flow_wasm.flow` tracks direct local lists that contain closures, preserves closure identity through `wasm_list.push`, `wasm_list.set`, and `wasm_list.get`, and rejects closure/non-closure value mixing. `examples/wasm_selfhosted/closure_list_storage.flow` returns an integer-capture closure from its maker, stores it five times in a capacity-one list to force growth, replaces an element, retrieves it, and invokes it repeatedly; Node WASM output is `11`, `14`, `15`. Three list mismatch negatives pass alongside seven closure and two map mismatch negatives. Collection alias/parameter typing, non-integer captures, and native/VM storage parity remain unsupported.
- **Verification:** `scripts/verify.sh` → **12/12 PASS**, Phase 1 **11/11**, Phase 2 **100/100**; `scripts/conformance.py` → **112/112 examples**, **193/193 supported probes**, `WASM_CLOSURES=OK`, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksums and static W^X checks → **9/9 OK**. The fixed-point `flowc` rebuild passed byte-identically at **1,493,819 B**.
- **Artifact:** `bin/flow_wasm` is **117,847 B** (SHA-256 `f750b980640f336ac56b546adc3cb27b66ef84f44b689d08a40943123152c541`); the new closure-list WASM fixture is **1,663 B**. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Scope:** this extends the bounded storage slice but does not close `#025.9`: non-integer captures, collection aliases/parameters, native/VM parity, and equivalent lifetime/GC tests remain open. `#025.10` end-to-end acceptance also remains open, so `#025` stays **PARTIAL**.

### Wave 78 — Bounded WASM Closure-Map Storage (`#025.9`, 2026-12-26)

- **Compiler and regression:** `compiler_fc/flow_wasm.flow` tracks direct local maps that contain closures, preserves closure identity through `wasm_map.set` and `wasm_map.get`, and rejects closure/non-closure value mixing. `examples/wasm_selfhosted/closure_map_storage.flow` returns an integer-capture closure from its maker, stores it five times to force map growth, retrieves it, and invokes it repeatedly; Node WASM output is `11`, `14`, `15`. Two new mismatch negatives pass with the seven existing WASM closure negatives. This Wave 78 test is limited to a map local in one function; Wave 79 adds direct-local list storage. Alias/parameter typing, non-integer captures, and native/VM storage parity remain unsupported.
- **Verification:** `scripts/verify.sh` → **12/12 PASS**, Phase 1 **11/11**, Phase 2 **100/100**; `scripts/conformance.py` → **112/112 examples**, **193/193 supported probes**, `WASM_CLOSURES=OK`, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksums and static W^X checks → **9/9 OK**. The fixed-point `flowc` rebuild passed byte-identically at **1,493,819 B**.
- **Artifact:** `bin/flow_wasm` is **116,812 B** (SHA-256 `c467e73c164092a9810912b44083327079992487a89da487b798f8a852c745cc`); the new emitted closure-map WASM fixture is **2,907 B**. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Scope:** this is a verified storage slice, not closure of `#025.9`: non-integer captures, map aliases/parameters, list storage, native/VM parity, and equivalent lifetime/GC tests remain open. `#025.10` end-to-end acceptance also remains open, so `#025` stays **PARTIAL**.

### Wave 77 — Revocable File-Handle Captures (`#025.6`, 2026-12-26)

- **Runtime and regression:** native `fs.open` handles are generation-checked tokens over the existing 64-slot table. Closing invalidates aliases; reusing a slot advances its generation, so captured stale tokens return `Err` instead of accessing or closing the new handle. `99-closure-file-handle-lifetime.flow` checks a live closure write, post-close write/close failures, changed token on reuse, stale close/write failures after reuse, and preserved contents of the live file. `59-batch3-file-handles.flow` continues to pass.
- **Fixed point and artifacts:** `scripts/rebuild_flowc.sh` generated `compiler_fc/flowc.flow` (**2,404,858 B**) and byte-identical stage-1/stage-2 compilers (**1,493,819 B**, SHA-256 `b5bf999cf32d83011bf66b784b2c9c8616744ec31d92db91a179f20a31b7c81b`). The compiler retains static W^X ELF64 output and FLWC v1/v2 compatibility.
- **Verification:** `scripts/verify.sh` → **12/12 PASS**, Phase 1 **11/11**, Phase 2 **100/100**; `scripts/conformance.py` → **112/112 examples**, **193/193 supported probes**, `CLOSURE_FILE_HANDLE_LIFETIME=OK`, `WAVE23_BATCH3=OK`, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**; checksums and static W^X checks → **9/9 OK**.
- **Scope:** this closes the native file-handle capture policy for `.6`: handles are copyable revocable aliases with explicit close and close-all process-exit cleanup. It does not add a unique-owner type, deterministic `Drop`, VM filesystem support, or broader WASM parity. `#025.9` and `#025.10` remain open, so `#025` remains **PARTIAL**.

### Waves 75–76 — Homogeneous Closure Maps and Multi-Capture WASM (`#025.8` / `#025.9`, 2026-12-26)

- **Compiler, VM, and fixtures:** `compiler_fc/main.flow` tracks a homogeneous closure-map environment type through `collections.map_new`, `collections.put`, direct map aliases, and `collections.get_or`. `compiler_fc/flow_debug.flow` adds VM `collections.map_new` arena initialization so map-stored closure environments are available through the existing map value-copy path. `98-wave75-closure-map-storage.flow` verifies two closures sharing one concrete environment, direct aliasing, `get_or` retrieval, invocation after 10,000 allocation-churn iterations, and native/VM output parity. Four negative cases reject different closure environments, ordinary values, invalid source maps, and a mismatched fallback. The capture-return fixture also covers scalar, string/list, map, struct, `Option`, and `Result` captures after alias rebinding and churn.
- **WASM at Wave 76:** `flow_wasm.flow` lowers multiple distinct moved `int` captures. `96-wasm-first-class-closure.flow` verifies two-capture factories, maker escape, repeated invocation, typed callback parameters, and 10-value native/VM/Node-WASM parity; seven unsupported/mismatch inputs are rejected. The emitted WASM fixture is 1,400 B. At that milestone, the closure subset remained integer-only without storage parity; Wave 78 adds bounded direct-local map storage.
- **Fixed point and artifacts:** `scripts/rebuild_flowc.sh` generated `compiler_fc/flowc.flow` (**2,402,775 B**) and byte-identical stage-1/stage-2 compilers (**1,491,091 B**, SHA-256 `98bc710fb15a71e10e2e46fa59c70f61393d3132f7023f8483afec03353eb379`). `bin/flow_debug` is **280,029 B**, `bin/flow_wasm` is **116,163 B** (SHA-256 `c772fe7527dbc05c76797464085d51d1bb812ab21abbcddee3292f3a48758ce5`); all nine binaries total **2,171,446 B** and checksums pass `9/9`.
- **Verification:** `scripts/verify.sh` → **12/12 PASS**, Phase 1 **11/11**, Phase 2 **99/99**, GC 400k churn `maxrss_kb=10092`; full `scripts/conformance.py` → **111/111 examples**, **193/193 supported probes**, `WAVE75_CLOSURE_MAP_STORAGE=OK`, `WASM_CLOSURES=OK`, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**. WASM source and changed examples pass formatter checks; `flow_debug.flow` formatter check aborts with `unwrap on None/Err`, while its syntax check and full VM conformance pass.
- **Scope at Wave 76:** `#025.8` closes for the verified matching struct-field, homogeneous-list, and homogeneous-map positions; unverified container forms such as closure-map `collections.get` + `option.unwrap` remain outside the supported subset. The multi-integer WASM subset did not close `#025.9`; Wave 78 adds only a direct-local WASM map-storage slice. At Wave 76, `fs.open` still had an unresolved captured-handle lifetime policy; Wave 77 below resolves that native boundary. Broader WASM parity and end-to-end all-backend lifecycle remain open. `#025` remains **PARTIAL**; FLWC v1/v2 layouts and opcode meanings are unchanged.

### Wave 74 — Appending Escaping Closures to Empty Homogeneous Lists (`#025.8`, `2026-12-26`)

- **Compiler and fixture:** native closure-list tracking now carries the concrete environment type from an empty list through `collections.add` and closure extraction, allowing invocation after allocation churn. Conformance rejects appending a closure after an initially empty ordinary list receives a non-closure value, and rejects appending a different concrete closure environment to an initialized closure list. `examples/phase2/86-closure-return-invoke.flow` exercises insertion into an empty list, retrieval, and invocation after 10,000 churn iterations.
- **Fixed point and artifacts:** `sh scripts/rebuild_flowc.sh` generated `compiler_fc/flowc.flow` (**2,395,728 B**) and byte-identical stage-1/stage-2 compilers (**1,488,766 B**, SHA-256 `bc6313ea5203e4b6847eadd789ef867fdb33162ba73cbbebf07b3f5ad0b87a03`). Checksums pass `9/9`.
- **Verification:** `scripts/verify.sh` → **12/12 PASS**, Phase 1 **11/11**, Phase 2 **98/98**; full `scripts/conformance.py` → **110/110 examples**, **193/193 supported probes**, `WAVE54_CLOSURES=OK`, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **220 cases, zero crashes**. The updated example passes native/VM output parity and `flow fmt --check`; `scripts/conformance.py` passes `py_compile`.
- **Scope at Wave 74:** this verifies empty-list insertion and homogeneous closure append only. Wave 75 later closes `#025.8` for the verified matching struct-field, homogeneous-list, and homogeneous-map positions. Resource ownership, unverified container forms, WASM storage parity, and complete lifecycle acceptance remain open; parent `#025` stays **PARTIAL**.

### Waves 72–73 — `Option<T>` and Struct-Valued Closure Returns (`#025.3` / `#025.7`, `2026-12-25`)

- **Compiler changes:** structural callback return markers now validate `Option<int>`, `Option<string>`, and `Option<bool>` using typed values; `Option<float>` and unsupported aggregate/deeper payloads fail explicitly. Struct markers are generated from declared field types and verify exact user-struct identity. The self-hosted `flow_wasm` backend adds a deliberately narrow integer closure subset: one `int` argument/result, up to one moved `int` capture, escaped/repeated calls, and `fn(int) -> int` callback parameters. FLWC v1/v2 layouts and opcode meanings are unchanged.
- **Regressions:** `96-wave72-option-closure-payloads.flow` and `run_structural_closure_option_return_checks` verify Some/None, payload output, native/VM parity, mismatched payload rejection, and unsupported `Option<float>`. `97-wave73-closure-struct-return.flow` and `run_structural_closure_struct_return_checks` verify escaped closure returns of `#ClosurePoint` with `int`, `string`, and `list<string>` fields, field output, exact identity rejection for a same-layout different struct, and captured-list stability after alias rebinding. `96-wasm-first-class-closure.flow` verifies native/VM/WASM parity for eight outputs and five explicit negative cases via `run_wasm_selfhosted_check`.
- **Fixed point and artifacts:** `sh scripts/rebuild_flowc.sh` generated `compiler_fc/flowc.flow` (**2,392,254 B**) and byte-identical stage-1/stage-2 compilers (**1,487,791 B**, SHA-256 `0696402c9e43ac9b26d7d362d975666df9ff0105be41d0fe316347f7ea396aa8`). `bin/flow_wasm` is **114,205 B**, SHA-256 `00db3336556e64538940c628f290018d0f141a2ab294d22b34daa8eceeb57b7d`; the nine binaries total **2,165,907 B**. Checksums and static W^X checks pass `9/9`.
- **Verification:** `scripts/verify.sh` → **12/12 PASS**, Phase 1 **11/11**, Phase 2 **98/98**, GC 400k churn `maxrss_kb=10076`; full `scripts/conformance.py` → **110/110 examples**, **193/193 supported probes**, `WAVE69_OPTION_INT_CLOSURE_RETURNS=OK`, `WAVE70_RESULT_CLOSURE_RETURNS=OK`, `WAVE71_RESULT_BRANCH_TYPES=OK`, `WASM_CLOSURES=OK`, `FLOWCODE_CONFORMANCE=PASS` (conformance GC large `maxrss_kb=19160`); `scripts/fuzz_smoke.py` → **220 cases, zero crashes**. Formatting passes for both new Option/struct examples, the WASM example, and `compiler_fc/flow_wasm.flow`. `flow fmt compiler_fc/main.flow --check` remains blocked by the formatter's `unwrap on None/Err` runtime failure, previously reproduced on unchanged compiler-source controls as well.
- **Scope:** `#025.3` closes for the explicit `int`/`string`/`bool` Option matrix and `#025.7` closes for the tested struct return forms. The WASM subset does not complete `#025.9`; broader closure storage, ownership/resource rules, full WASM parity, and end-to-end lifecycle remain open, so `#025` stays **PARTIAL**. The first conformance pass exposed a stale negative fixture that had become a valid `Option<string>` callback after this feature; the fixture was corrected to return `Option<bool>` against `Option<string>`, and the focused Option check plus full conformance then passed.

### Waves 70–71 — Result Closure Returns and Branch-Type Validation (`#025.4` / `#025.5`)

- **Compiler changes:** structural callback return markers now validate `Result<int,string>`, `Result<int,#RangeError>`, and `Result<int,#MathError>`. Native inference propagates nested callback Result error metadata through six rounds and rejects different Result value or error payloads across function returns on the final round. Unsupported callback payload signatures remain explicit errors; no FLWC v1/v2 layout or opcode changed.
- **Regression:** `examples/phase2/95-wave70-result-closure-returns.flow` covers Ok/Err formatting, direct and forwarded results, same-payload branches, captured callbacks, and repeated invocation. Conformance verifies native/VM output parity, differing value/error branch negatives, a callback error-payload mismatch, and unsupported payload rejection.
- **Fixed-point:** `scripts/rebuild_flowc.sh` generated `2,387,345` B of compiler source and byte-identical stage-1/stage-2 compilers (`1,484,416` B; SHA-256 `6cdaee408fdb87773ffae849a58ddb7aa0941bcdfc2f6570822ff7c9fe5f9d63`). The nine binaries total `2,144,767` B; checksums verify `9/9`.
- **Verification:** `scripts/verify.sh` → **`12/12 PASS`**, including Phase 1 `11/11`, Phase 2 `95/95`, fixed-point and W^X checks, and anti-freeze/resource gates. `scripts/conformance.py` → **`107/107` examples**, **`193/193` supported probes**, `WAVE70_RESULT_CLOSURE_RETURNS=OK`, `WAVE71_RESULT_BRANCH_TYPES=OK`, `FLOWCODE_CONFORMANCE=PASS`. `scripts/fuzz_smoke.py` → **`220` cases, zero crashes**. The changed example passes `flow fmt --check`.
- **Scope:** `#025.4` and `#025.5` are removed from [ROADMAP.md](./ROADMAP.md) and recorded in [DONE.md](./DONE.md). Supported Result callback signatures are intentionally limited to the three listed above; `#025.3` and parent `#025` remain open.

### Wave 69 — `Option<int>` Structural Closure Returns (`#025.3`, partial)

- **Compiler change:** structural callback return markers now validate `Option<int>` by constructing an actual typed Some marker and comparing the inferred invoker return type. Other Option payloads remain explicitly unsupported rather than being accepted with mismatched native/VM value typing. FLWC v1/v2 and opcode meanings are unchanged.
- **Regression:** `examples/phase2/94-wave69-option-closure-returns.flow` tests a returned closure invoked repeatedly after its maker returns, preserving both `Some(int)` and `None` payload behavior with native/VM output parity. `run_structural_closure_option_return_checks` covers the signature matrix, a payload mismatch, and explicit rejection of bool, string, float, aggregate, and deeper aggregate Option returns.
- **Fixed-point:** at Wave 69, `scripts/rebuild_flowc.sh` generated `2,382,340` B of compiler source and byte-identical stage-1/stage-2 compilers (`1,482,172` B; SHA-256 `037d75a300865edd1d1b64b741703e6bf813ac23cc6c7bf3147958e736fa3394`).
- **Verification:** at Wave 69, `scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `94/94`); `scripts/conformance.py` → **`106/106` examples**, **`193/193` supported probes**, `WAVE69_OPTION_INT_CLOSURE_RETURNS=OK`, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**; example formatting passes; `bin/SHA256SUMS` → **`9/9 OK`**.
- **Scope:** `#025.3` remains open because only `Option<int>` has verified structural callback return parity. The unsupported Option payloads must remain closed until their native/VM type and value behavior is correct.

### Wave 68 — Nested Primitive-List Closure Returns (`#025.2`)

- **Compiler change:** generated structural return markers now validate exact `list<list<string>>`, `list<list<bool>>`, and `list<list<float>>` signatures, alongside existing nested-int support. Type-specific literal locals preserve the expected element kind through native inference; deeper nesting remains explicitly unsupported. No `.flowc` format or opcode change.
- **Regression:** `examples/phase2/91-structural-closure-callback.flow` verifies native/VM parity for returned captured nested string, bool, and float lists. `run_structural_closure_callable_checks` rejects three nested-element type mismatches and rejects depth-three returns for int, string, bool, and float with an explicit unsupported-signature diagnostic.
- **Fixed-point:** `scripts/rebuild_flowc.sh` generated `2,381,545` B of compiler source and byte-identical stage-1/stage-2 compilers (`1,481,882` B; SHA-256 `4830339cc917428a9047ce77925d396eff958041e4904cf472cf47a3086df35c`).
- **Verification:** `scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `93/93`); `scripts/conformance.py` → **`105/105` examples**, **`193/193` supported probes**, `WAVE68_NESTED_PRIMITIVE_LIST_RETURNS=OK`, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**; formatter checks pass for the modified compiler source and fixture; `bin/SHA256SUMS` → **`9/9 OK`**.
- **Scope:** `#025.2` is removed from [ROADMAP.md](./ROADMAP.md) and recorded in [DONE.md](./DONE.md). Parent `#025` remains **PARTIAL**; float arithmetic/comparison, depth-three lists, other aggregate returns, broader storage, complete ownership/resource semantics, and WASM parity remain open.

### Wave 67 — Float Closure VM Value Parity (`#025.1`)

- **VM change:** `flow_debug` decodes finite FLWC float constants into VM kind `8` and preserves their canonical formatted text through stack/local/capture/list storage, unary sign, `io.show`, debugger locals, `convert.to_str`, and string interpolation. Float arithmetic/comparison fail with an explicit diagnostic rather than falling through to integer operations. FLWC v1/v2 and opcode meanings are unchanged.
- **Regression:** `examples/phase2/93-wave67-float-closure-vm.flow` checks native/VM equality for captured scalar and `list<float>` closures after maker return, repeated map calls, positive/negative values, `0.1`, `3.141592653589793`, signed-zero display, and interpolation. `run_structural_closure_callable_checks` rejects a scalar float-return mismatch and confirms explicit diagnostics for unsupported arithmetic and comparison.
- **Binary:** rebuilt static W^X `bin/flow_debug` is `279,748` B (SHA-256 `3c11968d3329bf58c9900eae4e0ddbd54d1e728e362f303ba657f725e2f847b0`); `bin/SHA256SUMS` verifies **`9/9 OK`**. `scripts/verify.sh` also verified the existing `bin/flowc` fixed point (`1,481,296` B, byte-identical).
- **Verification:** `scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `93/93`); `scripts/conformance.py` → **`105/105` examples**, **`193/193` supported probes**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**; formatter checks pass for the modified FlowCode example and VM source.
- **Scope:** `#025.1` is removed from [ROADMAP.md](./ROADMAP.md) and recorded in [DONE.md](./DONE.md). Parent `#025` remains **PARTIAL**; VM float arithmetic/comparison, other aggregate returns, broader storage, full ownership/resource semantics, and WASM parity remain open.

### Wave 66 — Structural Callable `list<list<int>>` Return Checks (`2026-12-25`)

- **Compiler change:** added an exact typed return marker for `list<list<int>>`; deeper nested signatures remain explicitly unsupported. No `.flowc` format change.
- **Regression:** `examples/phase2/91-structural-closure-callback.flow` exercises the nested return through native and VM map callbacks (`[[[7]], [[7]]]`). `scripts/conformance.py::run_structural_closure_callable_checks` rejects a `list<int>` callback declared as `list<list<int>>` and rejects `list<list<list<int>>>` with the unsupported-type diagnostic.
- **Fixed-point:** `scripts/rebuild_flowc.sh` generated `2,380,726` B of compiler source and byte-identical stage-1/stage-2 compilers (`1,481,296` B; SHA-256 `7bfc005cd1d9f75a2f3e14951964deec0c01c364c4926d38786859c097ede5e2`).
- **Verification:** `scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `92/92`); `scripts/conformance.py` → **`104/104` examples**, **`193/193` supported probes**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**; `bin/SHA256SUMS` → **`9/9 OK`**. The changed example passes `flow fmt --check`.
- **Scope:** `#025` remains **PARTIAL**. Deeper and other aggregate return types, broader storage, differing-payload Result branches, complete ownership/resource semantics, lifecycle integration, float VM arithmetic/comparison, and `flow_wasm` support remain open.

### Wave 65 — Structural Callable `list<bool>` and `list<float>` Return Checks (`2026-12-25`)

- **Compiler change:** generated structural return markers now validate one-level `list<bool>` and `list<float>` against the specialized closure invoker using exact signature matching. This prevents nested list signatures from being flattened to a supported scalar-list marker. No `.flowc` format change.
- **Regression:** `examples/phase2/91-structural-closure-callback.flow` verifies captured `list<bool>` callback output through native and VM execution; `list<float>` passes `flowc check` and native execution. Conformance rejects bool/float return mismatches and unsupported nested `list<list<int>>`. At Wave 65, float VM execution was unavailable; Wave 67 later added closure-value transport/formatting parity, while arithmetic/comparison remain unsupported.
- **Fixed-point:** `scripts/rebuild_flowc.sh` generated `2,380,406` B of compiler source and byte-identical stage-1/stage-2 compilers (`1,481,127` B; SHA-256 `c12a38c3ff0702deb94c61d57b96e4e60d6f3fe5219731d976cbb2d8f3668e2e`).
- **Verification:** `scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `92/92`); `scripts/conformance.py` → **`104/104` examples**, **`193/193` supported probes**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**; `bin/SHA256SUMS` → **`9/9 OK`**. The changed example passes `flow fmt --check`.
- **Scope:** `#025` remains **PARTIAL**. Nested and other aggregate return types, broader storage, differing-payload Result branches, complete ownership/resource semantics, lifecycle integration, and `flow_wasm` support remain open.

### Wave 64 — Structural Callable `list<string>` Return Checks (`2026-12-25`)

- **Compiler change:** generated structural return markers now validate `list<string>` against the specialized closure invoker. The helper returns a string-list literal so type inference establishes the exact element type; it does not rely on an unconstrained parameter that the native pre-pass would infer as `int`. `list<bool>` and `list<float>` signatures remain explicitly unsupported. No `.flowc` format change.
- **Regression:** `examples/phase2/91-structural-closure-callback.flow` verifies a captured `list<string>` callback through native and VM execution (`[[tag], [tag]]`). `scripts/conformance.py::run_structural_closure_callable_checks` rejects a `list<int>` callback for a `list<string>` signature and verifies the unsupported `list<bool>`/`list<float>` diagnostics.
- **Fixed-point:** `scripts/rebuild_flowc.sh` generated `2,380,272` B of compiler source and byte-identical stage-1/stage-2 compilers (`1,480,851` B).
- **Verification:** `scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `92/92`); `scripts/conformance.py` → **`104/104` examples**, **`193/193` supported probes**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**; `bin/SHA256SUMS` → **`9/9 OK`**. The changed example passes `flow fmt --check`.
- **Scope:** `#025` remains **PARTIAL**. `list<bool>`, `list<float>`, nested and other aggregate return types, broader storage, differing-payload Result branches, complete ownership/resource semantics, lifecycle integration, and `flow_wasm` support remain open.

### Wave 63 — Immutable Move-Capture Verification (`2026-12-25`)

- **Regression:** added `examples/phase2/92-wave63-immutable-move-capture.flow` for repeated native/VM reads of one moved capture. `scripts/conformance.py::run_w63_closure_capture_immutability_checks` rejects `mem.replace` on that capture with the specific mutable-binding diagnostic. The existing immutable parameter lowering required no compiler or `.flowc` change.
- **Fixed-point:** `scripts/rebuild_flowc.sh` regenerated a byte-identical compiler (`1,480,757` B; generated source `2,380,050` B).
- **Verification:** `scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `92/92`); `scripts/conformance.py` → **`104/104` examples**, **`193/193` supported probes**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**; formatting → **OK**; `bin/SHA256SUMS` → **`9/9 OK`**.
- **Scope:** `#025` remains **PARTIAL**. Other aggregate returns, broader closure storage, differing-payload Result branches, complete ownership/resource semantics, lifecycle integration, and `flow_wasm` support remain open.

### Wave 62 — Structural Callable `list<int>` Return Checks (`2026-12-25`)

- **Compiler change:** generated structural return markers validate `list<int>` against the specialized closure invoker's inferred type. Other scalar-element list returns (`list<bool>`, `list<string>`, `list<float>`) are explicitly rejected until type identity is validated correctly. Generic-aware header splitting no longer treats the `>` in `->` as a generic close when a callback signature contains a collection type. No `.flowc` wire-format change.
- **Regression:** `examples/phase2/91-structural-closure-callback.flow` exercises a captured `list<int>` return through native and VM map callback execution. `scripts/conformance.py::run_structural_closure_callable_checks` checks that unsupported scalar-element list signatures fail explicitly, as well as scalar type/arity negatives.
- **Fixed-point:** `scripts/rebuild_flowc.sh` produced byte-identical stage-1/stage-2 compilers (`1,480,757` B); generated source is `2,380,050` B.
- **Verification:** `scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `91/91`; fixed-point byte-identical); `scripts/conformance.py` → **`103/103` examples**, **`193/193` supported probes**, `FLOWCODE_CONFORMANCE=PASS`; `scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**; `sha256sum -c bin/SHA256SUMS` → **`9/9 OK`**.
- **Scope:** `#025` remains **PARTIAL**. Nested and other aggregate returns, broader storage, differing-payload Result branches, complete ownership/resource semantics, lifecycle integration, and `flow_wasm` support remain open.

### Wave 61 — Structural Callable Return-Type Checks

- **Compiler change:** generated typed markers now preserve supported scalar return types for structural `fn(Args...) -> Return` signatures. The native prepass maps each marker to its concrete closure invoker and rejects a declared/actual return-type mismatch; CLI `check` and bytecode compilation run this preflight, while native builds validate during ELF emission. No `.flowc` format change is introduced.
- **Regression:** `examples/phase2/91-structural-closure-callback.flow` now checks native/VM parity for `int`, `string`, `bool`, and `unit` returns. `run_structural_closure_callable_checks` rejects an `int` callback declared as `string` and accepts a positive `float` return signature through `flowc check`; float VM execution is not claimed.
- **Fixed-point and gates:** stage-1/stage-2 compilers were byte-identical (**`1,480,341` B**; generated source **`2,379,135` B**), static W^X and checksums (**`9/9 OK`**), `scripts/verify.sh` (**`12/12`**, Phase 1 **`11/11`**, Phase 2 **`91/91`**), and full conformance (**`103/103`** examples; **`193/193`** supported probes; `FLOWCODE_CONFORMANCE=PASS`).
- **Scope:** `#025` remains **PARTIAL**. Aggregate/compound callable return types, broader storage, differing-payload Result branches, complete ownership/resource semantics, lifecycle coverage, and `flow_wasm` support remain open.

### Wave 60 — Structural Callable Callback Parameters (Argument/Arity Subset)

- **Compiler change:** structural `fn(Args...) -> Return` callback parameters now specialize to a generated concrete-environment function per closure environment. The pass supports closures supplied as the pipeline input or as a later function argument and validates callback argument types and arity; it does not yet validate the declared return type.
- **Regression:** `examples/phase2/91-structural-closure-callback.flow` checks native/VM parity for two different closure environments sharing `fn(int) -> int` (`[11, 12, 13]` and `[2, 4, 6]`). `run_structural_closure_callable_checks` rejects a callback with a `string` input and a two-argument callback where one argument is required (`2/2` negatives).
- **Fixed-point and gates:** `sh scripts/rebuild_flowc.sh` passed with byte-identical stage-1/stage-2 compilers (**`1,474,776` B** each; generated source **`2,369,180` B**), static W^X and checksums (**`9/9 OK`**), `scripts/verify.sh` (**`12/12`**, Phase 1 **`11/11`**, Phase 2 **`91/91`**), and full conformance (**`103/103`** examples; **`193/193`** supported probes; `FLOWCODE_CONFORMANCE=PASS`).

### Wave 59 — Result Error-Type Propagation Across a Return Boundary

- **Compiler change:** native prepass and code generation record the active Result error payload type when emitting a Result-returning function and restore that metadata at Result-returning calls, including forward references.
- **Regression:** extended `examples/phase2/89-closure-callback-parameter-option-result.flow` so a function returns the `Result` from a string-returning `map_err` closure and its caller formats it. Native/VM parity includes direct and forward-call results (`Err("returned: ")`, `Err("forwarded: ")`) and both branches of a same-payload return (`Err("first branch: ")`, `Err("second branch: ")`); the original direct case crashed while formatting.
- **Fixed-point and gates:** `sh scripts/rebuild_flowc.sh` passed with byte-identical stage-1/stage-2 compilers (**`1,456,768` B** each; generated source **`2,332,527` B**), static W^X and checksums (**`9/9 OK`**), `scripts/verify.sh` (**`12/12`**, Phase 1 **`11/11`**, Phase 2 **`90/90`**), and full conformance (**`102/102`** examples; **`193/193`** supported probes; `FLOWCODE_CONFORMANCE=PASS`).
- **Scope:** Result branches with differing payload types and full `#025` callable semantics remain open.

### Wave 58 — Native User-Function Return-Type Propagation

- **Compiler change:** native code generation now uses the prepass-inferred return type for each non-inlined user-function call, rather than assigning the generic integer type to every result. This carries aggregate/list return types through forwarding calls so downstream formatters receive the correct type.
- **Regression:** `examples/phase2/90-native-list-return-type.flow` returns a list from one user function and forwards it through another. `run_native_list_return_type_check` verifies exact native and VM output: `[4, 8, 15, 16, 23, 42]`.
- **Fixed-point and gates:** `sh scripts/rebuild_flowc.sh` passed with byte-identical stage-1/stage-2 compilers (**`1,456,045` B** each; generated source **`2,331,091` B**), static W^X and checksums (**`9/9 OK`**), `scripts/verify.sh` (**`12/12`**, Phase 1 **`11/11`**, Phase 2 **`90/90`**), and full conformance (**`102/102`** examples; **`193/193`** supported probes; `FLOWCODE_CONFORMANCE=PASS`).
- **Scope:** this closes native list-return formatting, not the remaining `#025` gaps: structural callable types, broader closure storage, Result error-type propagation across function-return boundaries (partially covered by Wave 59), ownership/resource semantics, and `flow_wasm` parity.

### Wave 57 — `#025` Typed Closure Parameters for Option/Result Callbacks

- **Compiler change:** closure-typed function parameters used by `Option.map`, `Result.map_err`, and `Result.and_then` now pass their concrete environment through the generated callback adapter. Extra callback arguments are checked against the generated callback signature. The native formatter now receives the active Result error-payload type so a string-valued `map_err` closure result formats correctly within its containing function.
- **Regression:** `examples/phase2/89-closure-callback-parameter-option-result.flow` exercises all three operations. Native and VM output match exactly: `Some(12)`, `Err("mapped error: ")`, and `3` from the `and_then` recovery closure. `run_w57_closure_callback_param_option_result_checks` also rejects a non-closure argument and an extra callback argument.
- **Fixed-point and gates:** `sh scripts/rebuild_flowc.sh` passed with byte-identical stage-1/stage-2 compilers (**`1,455,965` B** each), generated compiler source (**`2,330,994` B**), `scripts/verify.sh` (**`12/12`**), all phase examples (**`101/101`**), checksums (**`9/9 OK`**), and full conformance (**`193/193`** supported probes; `FLOWCODE_CONFORMANCE=PASS`).
- **Scope:** `#025` remains **PARTIAL**. Structural callable types, broader storage, Result error-type propagation across function-return boundaries, full ownership/resource semantics, and `flow_wasm` closure support remain open.

### Wave 56 — `#025` Typed Closure Parameters Across List Callback Operations

- **Compiler change:** extended concrete closure-typed parameter lowering from `map` to `filter`, `filter_map`, `for_each`, and `fold`. The fold stage now places its initial accumulator before the closure environment, preserving the callback ABI and correct native result typing.
- **Regression:** `examples/phase2/88-closure-callback-parameter-ops.flow` checks native and VM parity for captured closure parameters used by `filter`, `filter_map`, `for_each`, and `fold`; an additional no-capture closure fold verifies the empty-environment edge case. Exact output includes `[12, 23]`, `[2, 4]`, the three `for_each` lines, and fold results `36` (captured) and `6` (no captures).
- **Fixed-point and gates:** `sh scripts/rebuild_flowc.sh` passed with byte-identical stage-1/stage-2 compilers (**`1,454,609` B** each), generated compiler source (**`2,328,264` B**), `scripts/verify.sh` (**`12/12`**), all phase examples (**`100/100`**), checksums (**`9/9 OK`**), and full conformance (**`193/193`** supported probes; `FLOWCODE_CONFORMANCE=PASS`). After adding the no-capture regression, the native/VM fixture and full conformance were rerun and passed.
- **Scope:** `#025` remains **PARTIAL**. Structural callable types/signature checking, broader storage, native list-return parity, complete ownership/resource semantics, and `flow_wasm` closure support remain open.

### Wave 55 — `#025` Typed Closure Parameter as `map` Callback

- **Compiler change:** `b4c_preprocess_named_closures` now recognizes a concrete closure-typed parameter in a `map call` stage and rewrites it through the generated invocation helper, passing the closure environment as the helper's extra argument.
- **Regression:** `examples/phase2/87-closure-callback-parameter.flow` returns a captured closure from a maker, passes it through a typed wrapper parameter, and uses it to map `[1, 2, 3]` to `[11, 12, 13]`. The wrapper displays the list itself; this avoids conflating callback support with native user-function list-return typing. Native and VM output match exactly. `run_w55_closure_callback_param_checks` also rejects a non-closure argument for the concrete closure parameter.
- **Fixed-point and gates:** `sh scripts/rebuild_flowc.sh` passed with byte-identical stage-1/stage-2 compilers (**`1,452,572` B** each), generated compiler source (**`2,323,766` B**), `scripts/verify.sh` (**`12/12`**), all phase examples (**`99/99`**), and full conformance (**`193/193`** supported probes; `FLOWCODE_CONFORMANCE=PASS`).
- **Known gaps:** structural callable types, closure parameters in callback positions other than the tested `map` case, broader collection storage, complete ownership/resource semantics, and WASM parity remain open. A native probe also showed that returning a `list<int>` from an ordinary user function causes `io.show` to print the list pointer; the same occurs without closures, so it remains a separate native type-propagation gap. `#025` stays **PARTIAL**.

### Wave 54 — `#025` Returned Closure Subset

- **Compiler change:** `compiler_fc/main.flow` lowers named closures into generated concrete environment structs and invocation helpers. Returned closures can be stored locally, in a matching user-struct field, or in a homogeneous list of one concrete environment type; they can be extracted, invoked after the maker returns, and passed through explicitly typed function parameters. Parameter/field/list mismatches and moved-capture source use are rejected. `compiler_fc/flow_debug.flow` now unwraps `Option<struct>` values, needed for VM extraction from closure lists.
- **Regression:** `examples/phase2/86-closure-return-invoke.flow` covers closure return, invocation, ordinary-parameter passing, struct/list storage and extraction, multiple captured values and arguments, plus a captured list read after 10,000 list allocations. Native and VM output match exactly: `7`, `7`, `7`, `9`, `21`, `13`. `run_w54_escaping_closure_value_checks` also verifies use-after-move and parameter, struct-field, and list-type mismatch negatives.
- **Fixed-point and gates:** the Wave 54 baseline passed with byte-identical stage-1/stage-2 compilers (**`1,451,594` B** each), generated compiler source (**`2,321,304` B**), static W^X/checksums (**`9/9 OK`**), `scripts/verify.sh` (**`12/12`**), all phase examples (**`98/98`**), supported probes (**`193/193`**), and `FLOWCODE_CONFORMANCE=PASS`.
- **Known gaps at Wave 54:** `./bin/flow_wasm examples/phase2/86-closure-return-invoke.flow /tmp/w54-escape.wasm` rejects the closure declaration as an unsupported WASM expression. The Wave 55 callback-parameter case is now supported for `map`; list return typing from an ordinary function remains a distinct native issue (documented under Wave 55). Structural callable types, callback positions beyond tested cases, general collection storage beyond homogeneous lists of one concrete type, full ownership/resource semantics, and WASM parity remain open; `#025` stays **PARTIAL**.

### Wave 53 — `#025` Nested Named-Closure Alias Forwarding (`2026-12-24`)

- **Compiler change:** `b4c_preprocess_named_closures` now preserves capture declarations in alias metadata, forwards typed captures used through an earlier named closure, and rewrites nested callback calls in the generated closure body.
- **Regression:** `examples/phase2/85-nested-named-closure-alias.flow` exercises a wrapper closure invoking a previously declared closure with a moved capture. `scripts/conformance.py::run_w53_nested_named_closure_alias_checks` verifies exact native and VM output (`[[3], [5]]`) and rejects reusing an already moved capture name.
- **Fixed-point and gates:** `sh scripts/rebuild_flowc.sh` regenerated `compiler_fc/flowc.flow` (**`2,290,819` B**), produced byte-identical stage-1/stage-2 compilers (**`1,437,647` B** each), verified static W^X ELF64 and checksums (**`9/9 OK`**), and passed `scripts/verify.sh` (**`12/12`**). Full conformance passed with **`EXAMPLES_TOTAL=97 RC_STDOUT_OK=97`**, **`SUPPORTED_193_CONFORMANCE=OK covered=193/193`**, **`FEATURE_MATRIX total=221 supported=193 partial=1 deferred=27`**, and **`FLOWCODE_CONFORMANCE=PASS`**.
- **Scope:** this fixes nested named-alias callback forwarding, not inventory `#025`; closure values remain compile-time aliases and are not first-class or escaping.

### Wave 52 — `#025` Closure Fixed-Point & String Return Type Regression (`2026-12-24`)

- **Compiler rebuild:** `sh scripts/rebuild_flowc.sh` regenerated `compiler_fc/flowc.flow` (**`2,282,324` B**), built stage 1 and stage 2 (**`1,432,805` B** each), verified byte-identical fixed-point output, static W^X ELF64, updated `bin/SHA256SUMS` (**`9/9 OK`**), and passed `scripts/verify.sh` (**`12/12`**).
- **Regression:** `examples/phase2/84-closure-map-string.flow` verifies native and VM mapping through both a named function and a move-capture closure that return `string`; `debug.format` asserts the values are strings rather than integer-looking pointers. `scripts/conformance.py::run_w52_closure_return_type_checks` passes.
- **Full conformance:** `env -i PATH=/usr/bin:/bin python3 scripts/conformance.py` → **`EXAMPLES_TOTAL=96 RC_STDOUT_OK=96`**, all closure suites including the new string-return test passed, **`SUPPORTED_193_CONFORMANCE=OK covered=193/193`**, **`FEATURE_MATRIX total=221 supported=193 partial=1 deferred=27`**, and **`FLOWCODE_CONFORMANCE=PASS`**.
- **Scope:** this closes the native fixed-point rebuild and string-return type inference gap, not inventory `#025`; closure aliases still are not first-class or escaping values.

### Phase 11 — `PI-2` C Embedding ABI v2 (`flow_engine_call_fn`, `libflowcode_ffi.so.1.1.0`) (`2026-12-24`)

- **Command:** `bash tools/ffi_runtime/build_and_test.sh && bash scripts/check_interop.sh && sha256sum -c bin/SHA256SUMS`
- **C ABI v2 (`doc/ffi-c/flowcode_ffi.h`, `tools/ffi_runtime/flowcode_ffi.c`, `Makefile`):** `FLOW_FFI_ABI_VERSION = 2u`, `libflowcode_ffi.so.1.1.0` (`.so.1` soname retained), backward-compatible `flow_engine_new_from_artifact_v2(..., allow_stdin, ...)` and `flow_engine_call_fn(...)` (`"main"` direct execution + `allow_stdin`-gated Desktop Bridge v1 NDJSON event dispatch).
- **ASan/UBSan & dynamic `.so` suite:** `FFI_ABI_VERSION=OK`, `FFI_NULL_CHECKS=OK`, `FFI_INVALID_UTF8=OK`, `FFI_DECODE_ERROR=OK`, `FFI_CAP_DENY=OK`, `FFI_EXEC_V1=OK`, `FFI_EXEC_V2=OK`, `FFI_V2_CALL_FN=OK`, **`FLOWCODE_FFI_EMBED=PASS`**, **`FLOWCODE_FFI_SHARED_SO=PASS`**.
- **Polyglot starter suite (`scripts/check_interop.sh`):**
  - **`INTEROP_C11=PASS`**
  - **`INTEROP_PYTHON=PASS ctypes_v1=OK ctypes_v2=OK call_fn=OK neg=3/3 sidecar=OK`**
  - **`INTEROP_NODE=PASS bridge=OK neg=2/2 frame_guard=OK runaway_exit=98`**
  - **`FLOWCODE_PI1_INTEROP=PASS`**
- **Core binaries:** `bin/SHA256SUMS` **`9/9 OK`** (zero changes to `compiler_fc/` or `bin/`).

### Phase 11 — `PI-1` Runnable Polyglot Starter Bindings (`2026-12-24`)

- **Command:** `bash scripts/check_interop.sh`
- **C11 host (`examples/interop/c/`):** links versioned `libflowcode_ffi.so.1.0.0` (dynamic) and compiles `host.c` + `flowcode_ffi.c` under `-fsanitize=address,undefined`; executes real FLWC v1 (`01-hello.flow`) and FLWC v2 (`01-enum-match.flow` → `27`) with `FLOW_BIN_DIR` → **`INTEROP_C11=PASS`**.
- **Python 3 (`examples/interop/python/`):** `flowcode_py.py` (`ctypes` `FlowEngine` + `DesktopBridgeClient`) executes real FLWC v1/v2, rejects missing stdout capability (`CAPABILITY_DENIED`) and corrupt bytes (`DECODE_ERROR`), and runs `task_counter/worker.flow` NDJSON sidecar (`invalid_json`, `unknown_event`, clean `shutdown` exit `0`) → **`INTEROP_PYTHON=PASS ctypes_v1=OK ctypes_v2=OK neg=2/2 sidecar=OK`**.
- **Node/TS (`examples/interop/node/`):** `desktop_bridge.mjs` + `.d.ts` runs `task_counter/worker.flow` NDJSON sidecar, handles `invalid_json`/`unknown_event`, blocks oversized `> 64 KiB` requests, shuts down exit `0`, and confirms runaway worker exits `98` → **`INTEROP_NODE=PASS bridge=OK neg=2/2 frame_guard=OK runaway_exit=98`**.
- **Overall:** **`FLOWCODE_PI1_INTEROP=PASS`**; `bin/SHA256SUMS` **`9/9 OK`** (zero changes to core binaries).

### Wave 52 Follow-Up — `flow_debug` VM Parity Expansion (`2026-12-24`)

- **VM (`bin/flow_debug`):** added recursive `@vm_fmt_val` (`debug.format`, structs/fields, lists, maps, `Option`/`Result`), recursive `@vm_cmp_val` (byte-by-byte UTF-8 string compare via `text.bytes` avoiding prebuilt `native_x64.flow` pointer-comparison codegen for `ls < rs`, plus list/struct lexicographic compare and `Option`/`Result` compare wired into `Binary` `oa 5..10` and `collections.sort`), `collections.contains` + 14 list helpers (`list_with_capacity`, `prepend`, `remove_first`, `insert`, `swap_remove`, `extend`, `sort`, `dedup`, `flatten`, `chunks`, `windows`, `split_at`, `binary_search`, `fill`), `text.*` (`upper`, `lower`, `clear`, `find`, `insert`, `remove`, `last`, `remove_last`, `bytes`, `split`, `join`), `char.*`, `math.*` checked/saturating/wrapping/`pow`, `convert.to_int` (`Result`), `result.expect`, widened `result.*` tags `20..27`/`30..37`, and `ForEachCall` implicit `ReturnUnit` continuation fix.
- **Rebuilt binary:** `bin/flow_debug` **`275,438` B**, static W^X ELF64 (`LOAD R E`, `LOAD RW`, no dynamic section), SHA-256 `db6bfbb0cfc3a2d5334caa52457ba3569f918139e2e2754c763f509713871978`; total `bin/` **`2,086,792` B** (`sha256sum -c bin/SHA256SUMS` → **`9/9 OK`**).
- **Phase 1+2 native-vs-VM parity sweep:** **`58/93`** exact `rc=0` stdout matches + **`5/93`** matching error exits (**`63/93`** total match, up from `51/93`; includes `03-integer-overflow`, `05-collections`, `08-queues`, `17-option-result-custom-errors`, `26-debug-format`, `27-list-algorithms`, `28-value-copy`, `29-human-display`, `31-struct-ordering`, `35-list-flatten`, `37-list-concatenate`, `46-list-for-each`).
- **Remaining 30 non-matching fixtures:** `02-character.flow` & `04-text.flow` (ASCII matches; `bytes_to_str` maps non-ASCII bytes `>= 128` to `"?"`), `01-math`, `21-option-result-combinators`, `49-numeric-conversions` (VM float constants), `24` OS/FS/sys/net/mem/set/pq/`fmt_int_spec` fixtures, and `83-wave52-named-closure-fallback-call.flow` (source fix already applied in `compiler_fc/main.flow` & `flowc.flow`; prebuilt `bin/flowc` requires double fixed-point rebuild via `scripts/rebuild_flowc.sh` outside gVisor).
- **Regression gates:** `env -C FlowCode env -i PATH=/usr/bin:/bin python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**; `sh scripts/check_cli_starter.sh` → **`CLI_STARTER_E2E=PASS`**; `bash scripts/check_interop.sh` → **`FLOWCODE_PI1_INTEROP=PASS`**; `env -i PATH=/usr/bin:/bin python3 scripts/conformance.py` → **`SUPPORTED_193_CONFORMANCE=OK covered=193/193`**, **`WASM_SELFHOSTED=OK`**, **`DEBUG_VM_PARITY=OK lines=15 extra_suites=6 interactive_bt_locals=OK`** (only failure remains un-rebuilt `bin/flowc` fixture `phase2/83-wave52-named-closure-fallback-call.flow`).

### Phase 11 — `FT-0` (Shared Desktop Bridge v1, `libflowcode_ffi.so`, Conformance Harness) & `FT-T3.1` (WASM Host Adapter) (`2026-12-24`)

- **`FT-0.1` / `FT-0.2` (Spec & `host` manifest field):** added `doc/DESKTOP_BRIDGE_V1.md`, set `host = "slint"` in `examples/phase4/task_counter/flowapp.toml` and `examples/phase4/reading_sessions/flowapp.toml`, and added optional `host` validation (`"slint" | "flutter" | "tauri"`, default `"slint"`, Slint launcher rejects non-`"slint"`) in `examples/phase4/task_counter_host/appctl.sh` (`sh -n` OK; `APPCTL_MANIFEST_{SLINT_OK,OMITTED_OK,TAURI_REJECT,FLUTTER_REJECT,INVALID_REJECT}=OK`).
- **`FT-0.3` (Versioned C Embedding Library):** added `tools/ffi_runtime/Makefile` (`libflowcode_ffi.a`, `libflowcode_ffi.so.1.0.0`, soname `.so.1`, symlink `.so`) and updated `tools/ffi_runtime/build_and_test.sh` to auto-detect `FlowCode/` vs `FLOW-CODE/`. Verified: `FLOWCODE_FFI_EMBED=PASS` (ASan/UBSan, ABI v1, null/UTF-8/decode/cap-deny, real FLWC v1+v2) and `FLOWCODE_FFI_SHARED_SO=PASS` (runtime dynamic link against `libflowcode_ffi.so`).
- **`FT-0.4` (Shared NDJSON Conformance Harness):** added `scripts/check_desktop_bridge.py` (`chmod +x`; compact JSON framing per spec). Verified:
  - `DESKTOP_BRIDGE_APP=OK name=task_counter host=slint exit=0 runaway_exit=98 runaway_ms=63.0`
  - `DESKTOP_BRIDGE_APP=OK name=reading_sessions host=slint exit=0 runaway_exit=98 runaway_ms=61.2`
  - `DESKTOP_BRIDGE_V1_CONFORMANCE=PASS`
- **`FT-T3.1` (Reusable ESM/TS WASM Adapter):** added `tools/wasm_adapter/flowcode_wasm.mjs`, `flowcode_wasm.d.ts`, and `test_adapter.mjs`. Verified against real `bin/flow_wasm` output in Node: `WASM_ADAPTER_TEST=PASS hello=OK cap_deny=-101 strict_throw=OK`.
- **Regression gates:** `bin/SHA256SUMS` `9/9 OK`; `node examples/phase4/task_counter/bridge.mjs` → `TASK_COUNTER_IPC_BRIDGE=OK exit=0 summary=total=2 done=1 remaining=1 runaway_exit=98 ui_ticks=11 max_hb_ms=6.3`; `conformance.py` → `SUPPORTED_193_CONFORMANCE=OK covered=193/193`; `check_cli_starter.sh` → `CLI_STARTER_E2E=PASS`.

### Wave 52 Follow-Up — `flow_debug` VM Collection Helpers & `Ok(list..map)` Unwrap Parity (`2026-12-24`)

- **VM (`bin/flow_debug`):** added 12 pure `collections.*` helpers (`list_new`, `clear` for list/map, `sum`, `product`, `min`, `max`, `index_of`, `take`, `skip`, `any`, `all`, `reverse`) and widened `Ok(...)` kind checks (`tags 23–25`: `IsSuccess`, `IsOk`, `UnwrapSuccess`) from `<= 23` to `<= 27` (`Ok(list)`–`Ok(map)`).
- **Parity fix caught during testing:** initial empty-list `collections.sum` / `product` returned `None`; inspecting `compiler_fc/native_x64.flow` confirmed native returns `Some(0)` / `Some(1)`. Aligned `flow_debug.flow` to match byte-for-byte.
- **Rebuilt binary:** `bin/flow_debug` **`201,413` B**, static W^X ELF64 (`LOAD R E`, `LOAD RW`, no dynamic section), SHA-256 `bb2f8d72e773f9076e1a455f2589f53e2c6a13d8d5d643958914fb281216e862`; total `bin/` **`2,012,767` B** (`sha256sum -c bin/SHA256SUMS` → **`9/9 OK`**).
- **Native-vs-VM parity (`6/6` targets + edge cases):**
  - `examples/phase2/10-take-skip.flow` → `[1, 2, 3]\n[3, 4, 5]\n`
  - `examples/phase2/11-reductions.flow` → `10\n24\n`
  - `examples/phase2/12-min-max.flow` → `-1\n9\n`
  - `examples/phase2/13-search.flow` → `7\n1\n0\n`
  - `examples/phase2/14-any-all.flow` → `true\nfalse\nfalse\ntrue\n`
  - `examples/phase2/15-reverse-iteration.flow` → `4\n3\n2\n1\n`
  - Edge cases: `take_neg` (`[9]`), `skip_neg` (`[9]`), `take_skip_clamp` (`[1, 2, 3]\n[]`), `empty_reductions` (`0\n1\n-3\n-4\n-5\nfalse\ntrue`), `map_clear` (`0`), `bool_any_all` (`true\nfalse\ntrue\nfalse`), and VM-only `index_of_miss_and_clear` (`-1\ntrue\ntrue\ntrue`, `collections.clear` on list not yet in `native_x64.flow` Slice 4).
- **Phase 1+2 VM sweep:** **`48/93`** (up from `42/93`).
- **Regression gates:** `conformance.py` → `SUPPORTED_193_CONFORMANCE=OK covered=193/193`, `WASM_SELFHOSTED=OK`, `FEATURE_MATRIX total=221 supported=193 partial=1 deferred=27` (only failure remains un-rebuilt `bin/flowc` fixture `phase2/83-wave52-named-closure-fallback-call.flow`); `fuzz_smoke.py` → `FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`; `check_cli_starter.sh` → `CLI_STARTER_E2E=PASS`.

### Step 7D.2 Complete — Preemptive IRQ0 Scheduling & Hardware Drivers (`preempt`, `ps2`, `rtc`, `ata`)

- **Compiler (`bin/flow_freestanding`):** extended `compiler_fc/flow_freestanding.flow` with four `nasm 2.16.01`-assembled, zero-syscall (`0x0F 0x05` and `0x0F 0x34` absent) bare-metal modules:
  - `preempt.selftest` (`637` B): IDT at `0x11C000`, state at `0x11D000`, Task A/B stacks at `0x11E000`/`0x11F000`. Remaps 8259A PIC (`0x20`/`0x28`), unmasks only IRQ0 (`IMR=0xFE`), programs PIT ch0 mode 2 (~100 Hz, divisor `11932`), runs infinite non-yielding loops in Task A and Task B, saves/restores all 15 GPRs + `iretq` frame across 6 real IRQ0 ticks, verifies `a_hits>0`, `b_hits>0`, `switches==5`, exact alternating trace `0x21212`, masks IRQs, restores IDTR/RSP, prints `PREEMPT_OK\n`.
  - `ps2.selftest` (`106` B): bounded-timeout i8042 self-test (`0xAA` → expect `0x55` on `0x60`), prints `PS2_OK\n`.
  - `rtc.selftest` (`133` B): MC146818 CMOS RTC driver (UIP wait on reg `0x0A`, verifies Status B, Day, Month, Year), prints `RTC_OK\n`.
  - `ata.selftest` (`202` B): primary IDE ATA PIO LBA28 sector-0 read (`0x1F6=0xE0` master drive select + 400 ns settle delay + `READ SECTORS 0x20` + `rep insw` → `0x11F800`), verifies 8-byte `"FLOWDISK"` magic, prints `ATA_OK\n` (or `ATA_FAIL\n` on mismatch).
- **Rebuilt binary:** `bin/flow_freestanding` (`106,380` B, static W^X ELF64, SHA-256 `65ba94318f442e9bf34e6538d896383bf87541a116ee6a64aa87ddbdba12f68b`); all 9 binaries total `1,976,183` B (`bin/SHA256SUMS` `9/9 OK`, `WX_STATIC_ELF64=9/9 OK`).
- **Live QEMU (`qemu-system-x86_64 7.2.18`, `-display none`):**
  - `examples/kernel/preempt_drivers_test.flow` (`8,064` B, `0` syscall bytes, valid `FLOWDISK` IDE drive) → `FloworkOS`, `IDT_OK`, `PMM_OK`, `PAGING_OK`, `SCHED_OK`, `KCAP_OK`, `PIC_OK`, `PIT_OK`, `PCI_OK`, `RING3_OK`, `PREEMPT_OK`, `PS2_OK`, `RTC_OK`, `ATA_OK`, `KERNEL_7D2_COMPLETE_OK`.
  - Negative ATA check (`BADMAGIC` IDE drive) → prints `ATA_FAIL` and halts before `KERNEL_7D2_COMPLETE_OK`.
  - Regressions: `examples/kernel/pci_ring3_test.flow` (`5,474` B) → `KERNEL_RING3_PCI_OK`; `examples/kernel/kcap_test.flow` (`6,032` B) → `KERNEL_L5_OK`.
- **Diagnostic fix:** initial ATA read polled `0x1F7` before drive selection (`0x00`); selecting master LBA28 (`0x1F6=0xE0`) + 4× status reads settled to `0x50` → `READ SECTORS` `0x58` → first word `0x4C46` (`"FL"`).
- **Regression gates:** `env -i PATH=/usr/bin:/bin python3 scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`covered=193/193`, `total=221 supported=193 partial=1 deferred=27`); `env -i PATH=/usr/bin:/bin python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**; `flow fmt --check` (`flow_freestanding.flow`, `01-hello.flow`) → `ok`; `flow test examples/phase1/01-hello.flow --json` → `1/1 pass`.

### Phase 7D.2 — Bare-Metal Hardware Selftests (`pic`, `pit`, `pci`, `ring3`)

- **Compiler (`bin/flow_freestanding`):** extended `compiler_fc/flow_freestanding.flow` with four `nasm 2.16.01`-assembled, zero-syscall (`0x0F 0x05` absent) hardware selftests:
  - `pic.selftest` (`136` B): remaps 8259A master/slave PIC (`0x20`/`0x28`), sets/verifies IMR `0xFE`/`0xFF`, restores `0xFF`/`0xFF`, prints `PIC_OK\n`.
  - `pit.selftest` (`115` B): configures 8253/8254 PIT channel 0 mode 2 (divisor `11932 = 0x2E9C`), latches and verifies `0 < count <= 0x2E9C`, prints `PIT_OK\n`.
  - `pci.selftest` (`109` B): probes PCI configuration space mechanism #1 (`0xCF8`/`0xCFC`, bus `0`, dev `0`, fn `0`, reg `0`), verifies Vendor ID and Device ID are neither `0xFFFF` nor `0x0000`, clears `0xCF8`, prints `PCI_OK\n`.
  - `ring3.selftest` (`524` B): sets up 64-bit GDT with DPL=3 descriptors (`0x1B`/`0x23`) + 64-bit TSS (`rsp0=0x11A000`) + IDT vector `0x80` (DPL=3), temporarily sets `U/S` on the 2 MiB identity map, drops to CPL=3 via `iretq`, executes `int 0x80` with magic `eax=0x52334F4B`, verifies saved `CS==0x23` and `SS==0x1B`, restores supervisor-only paging (`~4`), GDTR, IDTR, and RSP, prints `RING3_OK\n`.
- **Rebuilt binary:** `bin/flow_freestanding` (`92,963` B, static W^X ELF64, SHA-256 `326c23a26236720a9fec95055ee2d88ec0d7ab563779c9a4e7ed6512ae3cdba3`); all 9 binaries total `1,962,766` B (`bin/SHA256SUMS` `9/9 OK`, `WX_STATIC_ELF64=9/9 OK`).
- **Live QEMU (`qemu-system-x86_64 7.2.18`, `-display none`):**
  - `examples/kernel/pic_pit_test.flow` (`4,792` B, `0` syscall bytes) → `FloworkOS`, `PIC_OK`, `PIT_OK`, `KERNEL_HW_OK`.
  - `examples/kernel/pci_ring3_test.flow` (`5,474` B, `0` syscall bytes) → `FloworkOS`, `PIC_OK`, `PIT_OK`, `PCI_OK`, `RING3_OK`, `KERNEL_RING3_PCI_OK`.
  - `examples/kernel/kcap_test.flow` (`6,032` B, `0` syscall bytes, regression) → `FloworkOS`, `IDT_OK`, `PMM_OK`, `PAGING_OK`, `SCHED_OK`, `KCAP_OK`, `KERNEL_L5_OK`.
  - Combined 9-layer full-stack boot (`6,930` B, `0` syscall bytes) → `FloworkOS`, `IDT_OK`, `PMM_OK`, `PAGING_OK`, `SCHED_OK`, `KCAP_OK`, `PIC_OK`, `PIT_OK`, `PCI_OK`, `RING3_OK`, `FULL_KERNEL_OK`.
- **Regression gates:** `env -i PATH=/usr/bin:/bin python3 scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`covered=193/193`, `total=221 supported=193 partial=1 deferred=27`); `env -i PATH=/usr/bin:/bin python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**; `./bin/flow fmt compiler_fc/flow_freestanding.flow --check` and `examples/phase1/01-hello.flow --check` → `ok`; `./bin/flow test examples/phase1/01-hello.flow --json` → `1/1 pass`.
- **Remaining Step 7D.2 scope:** preemptive IRQ0 timer scheduling and additional device drivers remain open in `ROADMAP.md`.

### Step 5.3 — Local AFL++ QEMU-Mode Coverage-Guided Fuzzing

- **Command:** `python3 FLOW-CODE/scripts/fuzz_afl.py --duration 10` using user-space `AFL++ v4.09c` with QEMU mode (`afl-qemu-trace`).
- **Results (`AFL_CORPORA_READY parser=64 artifact=11 package=8 freestanding=11`):**
  - `parser`: `execs=1551 corpus=177 crashes=0 hangs=0`
  - `artifact`: `execs=962 corpus=13 crashes=0 hangs=0`
  - `package`: `execs=785 corpus=8 crashes=0 hangs=0`
  - `freestanding`: `execs=891 corpus=13 crashes=0 hangs=0`
- **Verdict:** **`AFL_COVERAGE_FUZZ=PASS`** (`4,189` total execs, `0` crashes, `0` hangs). Hosted GitHub Actions workflow verification remains open in `ROADMAP.md`.

### Wave 52 — `flow_debug` VM Multi-Capture LIFO Fix & `#025` Patch Preparation

- **Bug fixed (`compiler_fc/flow_debug.flow` → `bin/flow_debug` `164,829` B, SHA-256 `37aa05ea8c8e7904954edb48a2a4294eaf603833f0c8090749917e1730fe4a2f`):** `closure value:int move a:int b:int => value * a + b -> affine` produced `[5, 7, 9]` natively but `[5, 8, 11]` in the VM due to unreversed LIFO stack pop ordering. Fixed capture ordering in `ListMap` (`cb_op=8`), `FilterCall`/`FilterMapCall`/`ForEachCall` (tags `34–36`), and `FoldCall` (tag `37`, also replacing hardcoded `loop 2` with `loop oc`).
- **Audit & patch:** added `examples/phase2/83-wave52-closure-audit.flow`, `doc/WAVE52_025_CLOSURES.md`, and `patches/wave52_025_named_closure_and_fastpath.patch` (`git apply --check` clean; eliminates `O(N^2)` `flowc.flow` preprocessing trigger and fixes `b4c_is_callback_alias` multi-arrow detection). Not applied to `bin/flowc` in this gVisor container due to fixed-point rebuild timeout; `#025` remains `PARTIAL` until applied and rebuilt natively/CI.
- **Verification:** native-vs-VM parity matched across `83-wave52-closure-audit.flow`, `map` (2–3 captures), `filter` (2 captures), `filter_map` (2 captures), `for_each` (2 captures), and `fold` (2–3 captures).

### Wave 46 — Freestanding Raw Memory Primitives (`#214–216`)

- **Acceptance:** `scripts/conformance.py` passed with `EXAMPLES_TOTAL=89`, `WAVE46_RAW_MEMORY=OK` (`ex79=1134 B`, `ptr.null`, width-specific loads/stores, `mem.copy`/`mem.move`, overlapping-copy rejection, and hosted-build rejection), and `SUPPORTED_193_CONFORMANCE=OK covered=193/193`. The raw-memory fixture also ran under QEMU and printed `RAW_MEMORY_OK`.
- **Regression gates:** `scripts/verify.sh` → **`12/12 PASS`** (checksums `9/9`, W^X/static ELF `9/9`, fixed-point rebuild byte-identical at `1,429,178` B, Phase 1 `11/11`, Phase 2 `77/77`, GC `400k maxrss_kb=10124`, and all remaining CLI/freestanding/package checks); `scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`89/89` examples, `193/193` supported, `1` partial, `27` deferred, GC `maxrss_kb=15164`). `sha256sum -c bin/SHA256SUMS` passed `9/9`.
- **Environment note:** verification harnesses expect the checkout name `FLOW-CODE`, while the workspace is `FlowCode`. Temporary symlink aliases were used for the runs and removed afterward.

### Wave 47 — Named Closure Callbacks for `Option` and `Result` (`#025`)

- **Acceptance:** `examples/phase2/79-wave47-named-closure-option-result.flow` compiled to a `6,225` B native ELF64 and printed `6`, `true`, `true`, `true`, `2`, `true`. This verifies named reusable move-capture callbacks at `Option.map`, `Result.map_err`, and `Result.and_then`, including callbacks skipped for `None`, `Ok`, and `Err`, and captures of `int`, `string`, and `Result<int, #RangeError>` values. The exact native and VM outputs are asserted in `scripts/conformance.py::run_w47_named_closure_wrapper_checks`.
- **VM:** added `OptionResultCall` execution to `flow_debug`: matching variants invoke their user callback, mapping wraps the transformed payload in the appropriate Option/Result variant, and unmatched variants pass through unchanged. Callback frames preserve this continuation state across nested calls.

### Wave 48 — Named Closure Callbacks for Collection Operations (`#025`)

- **Acceptance:** `examples/phase2/80-wave48-named-closure-collections.flow` compiled to a `9,963` B native ELF64 and printed `[2, 4]`, `[2, 4]`, `7`, `8`, `[]`, `[]`. The updated VM prints the same output. This verifies named move-capture callbacks at `filter`, `filter_map`, and `for_each`, captured scalar/list values, ordered unit-return side effects, and empty-list behavior. `scripts/conformance.py::run_w48_named_closure_collection_checks` asserts native/VM parity.
- **VM:** added `FilterCall`, `FilterMapCall`, and `ForEachCall` callback frames with per-frame collection continuation state; callbacks run in input order and build the filtered result list or return unit.
- **Wave 48 regression gates (2026-12-23):** `sh scripts/verify.sh` → **`12/12 PASS`** (checksums `9/9`, W^X/static ELF `9/9`, fixed-point rebuild byte-identical at `1,429,178` B, Phase 1 `11/11`, Phase 2 `79/79`, GC `400k maxrss_kb=9980`, and remaining CLI/freestanding/package checks); `python3 scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`91/91` examples, Wave 47 and Wave 48 native/VM parity, `193/193` supported, `1` partial, `27` deferred, GC `maxrss_kb=15420`); `python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**. The debugger and both closure fixtures pass `flow_fmt --check`; all binary checksums pass. The verified `bin/flow_debug` was `152,820` B, SHA-256 `52be6a182c0a507af1c4ba322e38dc3ad46ac99cf3da4c4e85fd2152f04b6315`.
- **Scope:** Wave 47–48 do not add first-class/escaping function values or complete ownership typing; #025 remains partial.

### Wave 49 — Named Closure VM Parity for List Mapping and Folding (`#025`)

- **Acceptance:** the Wave 45 named reusable-closure fixture now prints the same native and VM output: `[3, 6]`, `[9, 12]`, `9`. This covers repeated captured list `MapCall` invocations and a captured `FoldCall`.
- **Empty input:** a named captured fold over `[]` preserves the initial accumulator (`5`) in both native and VM execution.
- **VM:** added list handling for opcode 33 `MapCall` and opcode 37 `FoldCall`; callback frames retain list position, output list, and captures across returns. Collection map capture state is preserved independently from caller local slots, and the fold continuation does not fall through into other collection continuation handling.
- **Scope:** no first-class/escaping closure values or complete ownership typing were introduced; `#025` remains partial.
- **Installed debugger:** `bin/flow_debug` is `164,688` B, SHA-256 `1b8c9ceb1bec26906e0b39f9a03fc7e257e159ebfdbeddc5a0241dd6717b54a2`.
- **Regression gates (2026-12-24):** `sh scripts/verify.sh` → **`12/12 PASS`** (checksums `9/9`, W^X/static ELF `9/9`, fixed-point rebuild `1,429,178` B, Phase 1 `11/11`, Phase 2 `79/79`, GC `400k maxrss_kb=10128`, and remaining CLI/freestanding/package checks); `python3 scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`91/91` examples, Wave 45 and Waves 47–49 native/VM closure parity plus empty-fold behavior, `193/193` supported, `1` partial, `27` deferred, GC `maxrss_kb=15368`); `python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**. Source formatting and all binary checksums pass.

### Wave 50 — Same-Statement Closure Capture Move Safety (`#025`)

- **Acceptance:** `examples/phase2/81-wave50-closure-move-pipeline.flow` compiles and prints `[4, 5, 6]`; this positive control uses a captured value in the closure callback and then continues the list pipeline with a separate predicate.
- **Ownership regression:** `scripts/conformance.py::run_w39_closure_checks` rejects a later callback stage on the same statement that tries to use the variable already moved into the inline closure, with `use of moved closure capture: factor`.
- **Compiler:** `b4c_preprocess_closures` now checks pipeline stages after an inline closure for identifier references to each moved capture. The check uses the existing identifier-aware helper, so quoted text and comments do not produce false positives. Regenerated `compiler_fc/flowc.flow` (`2,276,758` B); two self-hosted native rebuilds are byte-identical (`1,429,455` B, SHA-256 `18a24c73d1ccdf97139c2851b1884e7c76378e200881227fe7513f2eb1feb4a4`). Installed `bin/flowc`; all 9 binaries total `1,950,053` B.
- **Regression gates (2026-12-24):** `sh scripts/verify.sh` → **`12/12 PASS`** (checksums `9/9`, W^X/static ELF `9/9`, fixed-point rebuild `1,429,455` B, Phase 1 `11/11`, Phase 2 `80/80`, GC `400k maxrss_kb=10124`); `python3 scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`92/92` examples, `193/193` supported, `1` partial, `27` deferred, GC `maxrss_kb=15700`); `python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**. The roadmap-required sample formatter and test commands passed (`1/1`); `bin/SHA256SUMS` passed `9/9`.
- **Scope:** this closes only the same-statement use-after-move hole; first-class/escaping closure values, arbitrary function-argument positions, and complete ownership typing remain open, so `#025` stays `PARTIAL`.

### Wave 51 — Multiple Inline Closures in a Pipeline (`#025`)

- **Compiler:** inline callback closure preprocessing now handles multiple closure stages in the same pipeline statement. A bounded number of preprocessing passes lowers the rightmost closure at each stage; subsequent passes preserve the moved-capture check across later stages. Regenerated `compiler_fc/flowc.flow` (`2,278,599` B, `38,442` lines, `238` compiler functions); two self-hosted native builds were byte-identical at `1,430,751` B, SHA-256 `d26e76ec1ab43c11efda3108434d8678d7666f84509f8af6f16d79df4cd4927b`. Installed `bin/flowc`; all 9 binaries total `1,952,066` B.
- **Acceptance:** `examples/phase2/82-wave51-multiple-inline-closures.flow` compiles to a `7,991` B native ELF64 (SHA-256 `434ccb4b11680d046777e5e4fb20ba4bedff6fdf7d8bc63cba56798a49b263f8`) and prints `[4, 5]`. The same bytecode prints the same output in `flow_debug`. Conformance rejects a second closure stage that tries to use a capture moved by the preceding closure.
- **Regression gates (2026-12-24):** `env -i PATH=/usr/bin:/bin python3 scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`93/93` examples, `193/193` supported, `1` partial, `27` deferred; GC `maxrss_kb=15752`); `env -i PATH=/usr/bin:/bin sh scripts/verify.sh` → **`12/12 PASS`** (checksums `9/9`, W^X/static ELF `9/9`, fixed-point rebuild `1,430,751` B, Phase 1 `11/11`, Phase 2 `81/81`, GC `400k maxrss_kb=10048`); `env -i PATH=/usr/bin:/bin python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**. Compiler and fixture formatting, compiler source check, and all binary checksums passed.
- **Scope:** this expands callback-only closures to multiple pipeline stages per statement; it does not add first-class/escaping closure values, arbitrary callback argument positions, or complete ownership typing, so `#025` remains `PARTIAL`.

### 2026-12-23 — Wave 45 (Local Named Reusable Move-Capture Closures)

- **Compiler:** added local named callback closures using `closure params move captures => expression -> name`. The preprocessor resolves aliases only within their containing function, forwards explicitly moved captures to synthetic functions, rejects later capture use, and rejects alias use as a non-callback value. No `.flowc` opcode or wire-format changes. Regenerated `compiler_fc/flowc.flow` (`2,276,089` B, `38,382` lines, `236` compiler functions); Stage 1 and Stage 2 builds were byte-identical (`1,429,178` B, SHA-256 `9cf3fb2a50d54dc974399779af4b71ca69d5fd3eb4dd13924d0f03a5354bc371`). Updated active `bin/flowc`; all 9 binaries total `1,925,802` B.
- **Acceptance:** `examples/phase2/78-wave45-named-reusable-closure.flow` compiled to an `8,511` B native ELF64 (SHA-256 `dfe7d127c7f110b0f4e26253b10fa9f107c3b4c8f3b65d335075bb64377747e9`) and printed `[3, 6]`, `[9, 12]`, and `9`. It reuses one captured closure for two `map` calls and another for `fold`. `scripts/conformance.py::run_w45_named_closure_checks` passed the positive run and rejected use-after-move, a missing `move` clause, extra callback arguments, and using a callback alias as an ordinary value. `./bin/flow_fmt --check examples/phase2/78-wave45-named-reusable-closure.flow` passed.
- **Regression gates:** `env -i PATH=/usr/bin:/bin sh scripts/verify.sh` → **`12/12 PASS`** (checksums `9/9`, W^X `9/9`, fixed-point `1,429,178` B, Phase 1 `11/11`, Phase 2 `77/77`, GC `400k maxrss_kb=10020`); `env -i PATH=/usr/bin:/bin python3 scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`89/89` examples, Wave 45 checks, `190/190` Supported, `1` partial, `30` deferred, GC `maxrss_kb=14436`); `env -i PATH=/usr/bin:/bin python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**. `sha256sum -c bin/SHA256SUMS` passed `9/9`.
- **Environment note:** the harness expects the folder name `FLOW-CODE`, while the workspace is `FlowCode`. Temporary aliases were created for the regression run and removed afterward.

### 2026-12-23 — Wave 44 (`for_each` Callback Unit-Return Validation)

- **Compiler:** corrected native return-type prepass so an implicit trailing `ReturnUnit` does not replace a function's explicit value return. Added unit-return inference for `io.show`, `io.write`, and `io.show_error`, and enforced `unit` returns for every native `ForEachCall` callback with diagnostic `for_each callback must return unit`. Regenerated `compiler_fc/flowc.flow` (`2,261,292` B, `234` compiler functions); Stage 1 and Stage 2 native rebuilds were byte-identical (`1,419,870` B, SHA-256 `a743ab84cb9c759e0025dd9c0c18920f75edacfb2c9ce700be8fbcf52409c338`). Updated active `bin/flowc`; `bin/` total is `1,917,211` B.
- **Acceptance:** `scripts/conformance.py::run_w44_for_each_unit_checks` accepts and runs a named unit callback (`1\n2\n`) and rejects both named and inline callbacks returning `int`. Wave 43's `examples/phase2/77-wave43-for-each-closure.flow` remains unchanged and prints `13`, `11`, `12`. Updated the closure contract in `FLOWCODE_V1_SPEC.md` to specify `for_each` callback unit returns.
- **Regression gates:** `env -i PATH=/usr/bin:/bin sh scripts/verify.sh` → **`12/12 PASS`** (checksums `9/9`, W^X `9/9`, fixed-point `1,419,870` B, Phase 1 `11/11`, Phase 2 `76/76`, GC `400k maxrss_kb=10124`); `env -i PATH=/usr/bin:/bin python3 scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`88/88` examples, Wave 44 named-unit/negative checks, `190/190` Supported, `1` partial, `30` deferred, GC `maxrss_kb=14252`); `env -i PATH=/usr/bin:/bin python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**. `sha256sum -c bin/SHA256SUMS` passed `9/9`.
- **Environment note:** because the workspace is named `FlowCode` while the scripts expect `FLOW-CODE`, verification used temporary local symlink aliases which were removed after the runs.

### 2026-12-23 — Wave 43 (Partial `#025`: `for_each` Move-Capture Closures)

- **Compiler:** added `for_each` to inline callback-closure lowering. Explicitly typed move captures are forwarded to the synthetic callback; the operation retains its existing sequential side-effect behavior. Regenerated `compiler_fc/flowc.flow` (`2,259,198` B, `38,086` lines, `234` compiler functions); the two native self-hosting builds were byte-identical at `1,418,764` B, SHA-256 `039707bc3db33628afe34945e39ed456ee25f29b36e6616be2190f39566118b2`. Updated `bin/flowc`; active `bin/` total is `1,915,388` B.
- **Example and acceptance:** `examples/phase2/77-wave43-for-each-closure.flow` compiled to a `4,444` B native ELF64 and printed `13`, `11`, `12` in order. The closure captures `offset` by move; the empty-list call emits nothing. `scripts/conformance.py::run_w43_closure_checks` passed the exact-output run and rejected a closure without an element parameter (`callback closure requires exactly one input parameter`). `./bin/flow_fmt --check examples/phase2/77-wave43-for-each-closure.flow` passed.
- **Regression gates:** path-normalized `scripts/verify.sh` (`sed 's/FLOW-CODE\//FlowCode\//g' scripts/verify.sh > /tmp/verify-wave43.sh`; run from `/home/mrflow/Projects` with `env -i PATH=/usr/bin:/bin sh /tmp/verify-wave43.sh`) → **`12/12 PASS`** (checksums `9/9`, W^X `9/9`, fixed-point `1,418,764` B, Phase 1 `11/11`, Phase 2 `76/76`, GC `400k maxrss_kb=10128`); `env -i PATH=/usr/bin:/bin python3 scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`88/88` examples, `190/190` Supported, `1` partial, `30` deferred, `WAVE43_CLOSURES=OK`, GC `maxrss_kb=14072`); `env -i PATH=/usr/bin:/bin python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**. `sha256sum -c bin/SHA256SUMS` passed `9/9`; `flow fmt` and `flow test --json` smoke checks passed.
- **Environment note:** the harness expects the folder name `FLOW-CODE`, while the workspace is `FlowCode`. Verification used temporary local path aliases and a temporary copy of `verify.sh` with only that path spelling normalized; no persistent harness change was made.

### 2026-12-23 — Wave 42 (Partial `#025`: `filter_map` Move-Capture Closures)

- **Compiler:** added `filter_map` to the inline callback-closure lowering. The native x86-64 backend now requires each `filter_map` callback return type to encode `Option<T>` and fails compilation with a clear diagnostic otherwise. Regenerated `compiler_fc/flowc.flow` (`2,259,126` B, `38,085` lines, `234` compiler functions); the two native self-hosting builds were byte-identical at `1,418,717` B, SHA-256 `d079bd16de5ef23245d06e8a559db6ec3ede3844ce73d646165f4e4d33a88eec`. Updated `bin/flowc`; the corresponding `bin/` size from the listed active binaries is `1,915,341` B.
- **Example and acceptance:** `examples/phase2/76-wave42-filter-map-closure.flow` compiled to a `7,894` B native ELF64 and printed `[2, 4, 6]`. Its captured `allowed` list makes `collections.find` return `Some` for matching values and `None` for others, verifying both retention and skipping. `scripts/conformance.py::run_w42_closure_checks` passed the positive run and rejected a closure returning `int` with `filter_map callback must return Option<T>`. `./bin/flow_fmt --check examples/phase2/76-wave42-filter-map-closure.flow` passed.
- **Regression gates:** `env -i PATH=/usr/bin:/bin sh scripts/verify.sh` → **`12/12 PASS`** (checksums `9/9`, W^X `9/9`, fixed-point `1,418,717` B, Phase 1 `11/11`, Phase 2 `75/75`, GC `400k maxrss_kb=10056`); `python3 scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`87/87` examples, `190/190` Supported, `1` partial, `30` deferred, `WAVE42_CLOSURES=OK`, GC `maxrss_kb=13848`); `python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`** (parser `60`, compiler `60`, package `60`, freestanding `40`). `sha256sum -c bin/SHA256SUMS` passed `9/9`.
- **Environment note:** verification harnesses expect local `FLOW-CODE` path aliases; temporary aliases were used for the regression run and removed afterward.

### 2026-12-23 — P0 FlowCode-Only Native CLI Application Starter

- **Starter:** added `examples/apps/cli-starter/`, a task-summary CLI application written entirely in FlowCode. The app accepts two non-negative integer arguments, validates that completed tasks do not exceed the total, and reports total/completed/remaining counts. The business calculation has three unit tests; the app adds no third-party dependency.
- **Acceptance command:** `sh scripts/check_cli_starter.sh` → **`CLI_STARTER_E2E=PASS`**. The script checked formatting for both source files, `flow check`, the unit-test file (three assertions; `flow_test --json` reports `1/1` file passed), VM output, native ELF64 output (`7,409` B), invalid integer/count rejection (exit `2` with expected stderr), two byte-identical package builds (`3` files, `3,944` B each), package verification, and exact source-file unpack.
- **Regression gates:** `env -i PATH=/usr/bin:/bin sh scripts/verify.sh` → **`12/12 PASS`** (fixed-point compiler byte-identical at `1,418,372` B; GC small churn `400k maxrss_kb=10036`); `python3 scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`86/86` examples, `190/190` Supported; large GC `maxrss_kb=13788`); `python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**. Verification harnesses required temporary local `FLOW-CODE` path aliases; both were removed after the runs.
- **Scope:** P0 is complete for native CLI development, build, and source packaging. The `flow pkg` archive is unsigned metadata and is not installed or launched by this CLI workflow. At P0 completion, the Rust/Slint desktop host was still scheduled for replacement; it was subsequently replaced by the P1 C++/Slint workflow below.

### 2026-12-23 — P1 Reusable C++/Slint Desktop Workflow

- **Host:** replaced the task-counter Rust host with a C++20 executable linked to Slint C++ interpreter SDK `1.19.1`. The host loads the UI path selected by `flowapp.toml`, enforces the bridge v1 property/callback contract, launches a compiled FlowCode worker with non-blocking NDJSON pipes, updates UI state/errors, and requests graceful shutdown with a two-second timeout. Removed `Cargo.toml`, `Cargo.lock`, `build.rs`, and `src/main.rs` from the host.
- **Second app:** added `examples/phase4/reading_sessions/`, an independent FlowCode logic/worker package and custom Slint UI using the same bridge contract. Generalized `appctl.sh` to validate safe relative manifest paths and capability preflight, and to install, launch, relaunch, or uninstall by app name.
- **Acceptance:** `scripts/check_slint_apps.sh` → **`SLINT_APPS_E2E=PASS`** and **`SLINT_GUI_LIVE_TEST=PASS`**. Formatted, checked, and VM-ran both FlowCode entry points with their expected app-specific summaries; built both native workers and the host; loaded both Slint files; invoked Add/Complete/Close callbacks through the interpreter; verified five correlated NDJSON responses and clean worker exit; packed and verified both apps; rejected packages with a missing pipe-capability mask; installed each app; launched and gracefully closed each GUI twice; verified package-metadata-selected UI paths; and uninstalled both packages.
- **Environment note:** this host was missing `/usr/include/c++/13/stop_token` despite the GCC development package being registered as installed. Validation used a local overlay of the matching `libstdc++-13-dev` headers via `CXXFLAGS`; no repository dependency or system files were modified.

### 2026-12-23 — P2 Trusted FLPK App Installation Policy

- **Install policy:** `appctl.sh install` now requires an explicit readable `FLOWCODE_TRUST_DB` and an executable audited Ed25519 verifier. It snapshots the package into a private staging directory, requires trust verification before inspecting metadata, and passes the same trust policy to unpacking. The installer rejects unsigned packages, unknown signers, revoked signers, and packages with invalid bridge capabilities; it does not claim that signatures or preflight checks sandbox native workers.
- **Signing-key safety:** `flowpkg_ed25519 keygen` now creates private-key files atomically with mode `0600` and refuses to overwrite an existing private-key path. The verifier helper was rebuilt from `flowpkg_crypto.c` and made executable. The helper self-test passed, including RFC 8032 Ed25519 KATs.
- **Acceptance:** `env -u LD_PRELOAD CXXFLAGS=-I/home/mrflow/.local/cpp-dev/usr/include/c++/13 sh scripts/check_slint_apps.sh` → **`SLINT_APPS_E2E=PASS`** and **`SLINT_GUI_LIVE_TEST=PASS`** for both applications. The acceptance run verified trusted installs, rejection without a configured trust database, unsigned downgrade, untrusted signer, revoked signer, and invalid package capability mask; it also checked generated private-key permissions and non-overwrite behavior, then launched/closed/relaunched and uninstalled each app.
- **Environment note:** the stock GCC 13 include directory is missing `<stop_token>`; a pre-existing user-local matching header overlay was supplied through `CXXFLAGS`. No dependency or system header installation was performed. The standalone hybrid-PQC demo remains separate from the installed package verifier; this policy's supported package signer is Ed25519.

### 2026-12-23 — Earlier Wave 42 Investigation (Deferred Attempt)

- **Finding at the time:** an initial `filter_map` closure prototype was deferred because its attempted return-type guard rejected a valid callback. This observation was not reproduced in the final native build: the verified `Option<int>` closure inferred type code `21`, while an `int`-returning closure inferred type code `1`.
- **Status at the time:** no Wave 42 feature was included in that intermediate state. The later implementation and its acceptance evidence are recorded above; `#025` remains `PARTIAL`.

### 2026-12-23 — Wave 41 (Partial `#025`: Pipeline Expressions in Closure Bodies)

- **Compiler:** updated `b4c_preprocess_closures` to split the outer closure-result binding from arrows inside the closure body and preserve multi-stage `->` pipeline expressions. The feature remains callback-only; first-class/escaping closure values and full ownership typing remain open. Regenerated `compiler_fc/flowc.flow` (`2,258,624` B, `38,076` lines, `234` compiler functions); the fixed-point rebuilds `/tmp/wave41-flowc-a` and `/tmp/wave41-flowc-b` were byte-identical. `bin/flowc` is `1,418,372` B, SHA-256 `6a802be20ebbc7a4e68e52ab8491d50bc28b511e445f2781f33d7354ba17f362`; total `bin/` is `1,914,996` B.
- **Example:** `examples/phase2/75-wave41-closure-pipeline-body.flow` compiled to a `4,704` B native ELF64 and printed `7`. It exercises a captured `Result.and_then` closure body with the pipeline `value + offset -> math.clamp 0 10`.
- **Regression Gates:** `env -i PATH=/usr/bin:/bin sh scripts/verify.sh` → **`12/12 PASS`** (checksums `9/9`, W^X `9/9`, fixed-point `1,418,372` B, Phase 1 `11/11`, Phase 2 `74/74`, GC `400k maxrss_kb=10060`); `python3 scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`86/86` examples, `190/190` Supported, `1` partial, `30` deferred, `WAVE41_CLOSURES=OK`); `python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**. Also passed `./bin/flow_fmt --check examples/phase2/75-wave41-closure-pipeline-body.flow` and `./bin/flow test examples/phase1/01-hello.flow --json`.
- **Note:** verification scripts expect a `FLOW-CODE` checkout alias; a temporary local alias was used and removed after each run. AFL++ hosted CI verification, full first-class closures, escaping environments, and complete ownership typing are still not closed by this Wave.

### 2026-12-23 — Phase 5.4 Hybrid PQC Harness Verification

- **Command:** `env -u LD_PRELOAD bash tools/flpk_crypto/build_and_test.sh`. The clean environment override is required on this host because a system `LD_PRELOAD` injects `libflowork-glass.so` ahead of ASan; the repository source and build configuration were not changed.
- **Build & Known-Answer Tests:** the C harness compiled with GCC `-fsanitize=address,undefined` against the installed `liboqs 0.17.0` and libsodium. Self-tests passed: `RFC8032_ED25519_KATS=OK`, `CHACHA20_POLY1305_256=OK`, `ARGON2ID_KDF=OK`, and `HYBRID_X25519_ML_KEM_768=OK`.
- **FLPK Signature Tests:** signed and verified Ed25519 (`alg_id=1`, package `16,589` B, signature `64` B), hybrid Ed25519+ML-DSA-65 (`alg_id=2`, `19,898` B, signature `3,373` B), and hybrid Ed25519+SLH-DSA (`alg_id=3`, `24,445` B, signature `7,920` B). Tampered signatures for all three algorithms were rejected.
- **Trust Lifecycle:** key rotation and trust verification passed; untrusted signer and revoked key were rejected (`KEY_ROTATION_TRUST_LIFECYCLE=OK`). Final result: **`FLPK_CRYPTO_PQC=PASS`**, exit `0`; the standalone C harness remains separate from `bin/flow_pkg`.

### 2026-12-23 — Wave 40 (Partial `#025`: More Move-Capture Callback Closures)

- **Compiler & Runtime:** extended callback-only inline closure lowering to `map_err` and `and_then`, including `map` over `Option<T>`. Captures remain explicitly typed `move` arguments and moved bindings are unavailable afterward. Invalid `map_err` and `and_then` callback return types are rejected. Regenerated `compiler_fc/flowc.flow` (`2,258,304` B, `38,064` lines, `233` compiler functions); `bin/flowc` is `1,418,031` B, SHA-256 `f6c0765d3298a904d6427e3b4a8d1938ff98dd098f2b8416588ec3d94608f02f`. Two-stage self-hosting rebuilds were byte-identical. Total `bin/` = **`1,914,655` B** (`9/9` static W^X ELF64).
- **Example & Closure Checks:** `examples/phase2/74-wave40-closure-callbacks.flow` compiled to a `5,717` B native ELF64 and ran with output:
  ```text
  6
  true
  2
  ```
  `run_w40_closure_checks` verified Option mapping, captured Result error mapping, captured `and_then`, and rejection of two invalid callback return types (`neg=2/2`).
- **Full Regression Gates:**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12 PASS`** (`SHA256SUMS` `9/9`, W^X `9/9`, fixed-point `1,418,031` B byte-identical, Phase 1 `11/11`, Phase 2 `73/73`, GC `400k maxrss_kb=10024`).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`EXAMPLES_TOTAL=85 RC_STDOUT_OK=85`, `WAVE39_CLOSURES=OK`, `WAVE40_CLOSURES=OK option_map=map_err=and_then neg=2/2 move_capture=OK`, `SUPPORTED_190_CONFORMANCE=OK covered=190/190`, `FEATURE_MATRIX total=221 supported=190 partial=1 deferred=30`, `GC_LARGE_256K=OK maxrss_kb=13676`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `./bin/flow_fmt --check examples/phase2/73-wave39-closure-callbacks.flow` and `./bin/flow_fmt --check examples/phase2/74-wave40-closure-callbacks.flow` → `ok`; `python3 -m py_compile scripts/conformance.py` → `ok`.
  - First-class/escaping closure values, arbitrary callback positions, and full ownership typing remain open; `#025` stays `PARTIAL`.

### 2026-12-23 — Wave 39 (Partial `#025`: Callback-Only Move Closures)

- **Compiler & Runtime:** `compiler_fc/main.flow` now preprocesses explicitly typed inline callback closures for `map`, `filter`, and `fold`, lowers them to synthetic callback functions, passes captures as callback arguments, and rejects implicit captures and later uses of moved bindings. Full first-class/escaping closure values and complete ownership typing remain open. Regenerated `compiler_fc/flowc.flow` (`2,258,163` B, `38,062` lines, `233` compiler functions); `bin/flowc` is `1,417,929` B, SHA-256 `f92cafd58b4aabfaea22c36b790c33b95c4ad679cddfa872287affd93ced16cf`. Two-stage self-hosting rebuilds were byte-identical. Total `bin/` = **`1,914,553` B** (`9/9` static W^X ELF64).
- **Example & Closure Checks:** `examples/phase2/73-wave39-closure-callbacks.flow` compiled to an `8,733` B native ELF64 and ran with output:
  ```text
  [10, 20, 30]
  factor
  [3, 4]
  15
  ```
  `run_w39_closure_checks` passed the positive `map`/`filter`/`fold` cases and rejected implicit capture, missing `move`, and use-after-move (`neg=3/3`).
- **Full Regression Gates:**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12 PASS`** (`SHA256SUMS` `9/9`, W^X `9/9`, fixed-point `1,417,929` B byte-identical, Phase 1 `11/11`, Phase 2 `72/72`, GC `400k maxrss_kb=10108`, `kernel.elf 4541 B`).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`EXAMPLES_TOTAL=84 RC_STDOUT_OK=84`, `WAVE39_CLOSURES=OK ex73=OK map=filter=fold neg=3/3 move_capture=OK`, `SUPPORTED_190_CONFORMANCE=OK covered=190/190`, `FEATURE_MATRIX total=221 supported=190 partial=1 deferred=30`, `GC_LARGE_256K=OK maxrss_kb=13732`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `./bin/flow_fmt --check examples/phase2/73-wave39-closure-callbacks.flow` → `ok`; `python3 -m py_compile scripts/conformance.py` → `ok`.

### 2026-12-22 — Wave 38 (Phase 8.3/8.4/8.6/8.8: `r13` Fuel Cache, `r14`/`r15` Loop Promotion, `flat_i64` & SSE2 `paddq`)

- **Compiler & Runtime (`compiler_fc/main.flow`, `compiler_fc/native_x64.flow` → `bin/flowc` `1,407,573` B, SHA-256 `1a4caa08f48bfc7b619b32c27563e2a8fb19f4be65b0fbf8a2c2401c9416dfb0`):**
  - **Phase 8.3/8.4:** extended clean non-nested `r12` `LoopCount` pre-scan to cache the batched `FLOW_MAX_STEPS` fuel counter in `r13` (`dec r13; jg +21` + 21 B cold flush/slow/reload stub; exit `98` preserved) and promote up to 2 hot scalar `int` locals to `r14`/`r15` (with zero-memory reg-reg/reg-imm 4-op `add`/`sub`/`inc`/`dec` + `jo` fusions and stale stack-peephole guards; restricted to allocation-free scalar loops so conservative GC roots stay exact).
  - **Phase 8.6/8.8:** registered `flat_i64` (zero extra capability bits) with `nasm 2.16.01`-verified `rt_flat_i64_blob` (`892` B, conditional `rt_live` IDs `197–207`, `3` `rt_alloc` patches `[47, 139, 353]`): contiguous `[len, cap, data...]` buffers (`new`, `zeros`, `len`, `get`, `set`, `push`, `fill`, `dot`), `sum_scalar`, **SSE2** 4× unrolled `paddq` `sum`, and **SSE2** aliasing-safe `add_into`.
  - `compiler_fc/flowc.flow` (`2,243,191` B, `231` compiler functions) passed 3-stage byte-identical fixed-point rebuild (`1,407,573` B). Total `bin/` = **`1,904,197` B** (`9/9` static W^X ELF64).
- **Measured Benchmark Comparison (`sh FLOW-CODE/scripts/bench.sh`, 5 runs median, identical stdout verified):**
  | workload | before med_ms | after med_ms | delta | size_b (before → after) | stdout |
  |---|---:|---:|---:|---:|---|
  | `int_sum` | `20.73` | **`16.03`** | **`-22.7%`** | `4501 → 4586` | `12500002500000` |
  | `mix_loop` | `23.42` | **`21.67`** | **`-7.5%`** | `4612 → 4690` | `-2960081089534895615` |
  | `str_churn` | `114.24` | **`109.95`** | **`-3.8%`** | `4778 → 4823` | `item_199999` |
  | `struct_scan` | `8.26` | `8.32` | `+0.7%` (noise) | `4707 → 4707` | `249999500000` |
  | `list_build` | `23.47` | `24.51` | `+4.4%` (noise) | `5317 → 5362` | `100000` |
- **Phase 8.6 / 8.8 Contiguous & SSE2 Benchmark (7 runs median, `ALL_PARITY_OK`):**
  | case | size_b | med_ms | mean_ms | rss_kb | stdout |
  |---|---:|---:|---:|---:|---|
  | `coll_sum_200k_x50` | `5687` | `55.01` | `54.80` | `12632` | `1000005000000` |
  | `flat_scalar_200k_x50` | `5738` | `15.40` | `15.93` | `12632` | `1000005000000` |
  | `flat_sse2_200k_x50` | `5730` | **`14.38`** | `16.39` | `12632` | `1000005000000` |
  | `flat_scalar_16k_x2000` | `5565` | `31.37` | `33.25` | `12632` | `98304000` |
  | `flat_sse2_16k_x2000` | `5565` | **`16.01`** | `16.00` | `12632` | `98304000` |
  | `flat_scalar_1m_x50` | `5562` | `52.07` | `52.35` | `12632` | `150000000` |
  | `flat_sse2_1m_x50` | `5562` | **`43.15`** | `43.31` | `12632` | `150000000` |
  | `flat_add_into_sse2_1m_x20` | `5515` | **`88.67`** | `89.65` | `26472` | `7000000` |
  - Ratios: `flat_sse2` vs `collections.sum` (`200k × 50`) = **`3.83×`**; SSE2 vs `sum_scalar` (`16k × 2000`, L2-resident) = **`1.96×`**; SSE2 vs `sum_scalar` (`1M × 50`, 8 MB DRAM-bound) = **`1.21×`**.
- **Full Regression Gates:**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12 PASS`** (`SHA256SUMS` `9/9`, W^X `9/9`, fixed-point `1,407,573` B, Phase 1 `11/11`, Phase 2 `71/71`, Phase 3 `out=27`, GC `400k maxrss_kb=12676`, `kernel.elf 4541 B`, FLPK OK).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`EXAMPLES_TOTAL=83 RC_STDOUT_OK=83`, `WAVE38_PHASE8=OK ex72=OK flat_i64=OK sse2=OK neg=5/5 r13_fuel=98 caps_extra=0`, `SUPPORTED_190_CONFORMANCE=OK covered=190/190`, `GC_LARGE_256K=OK maxrss_kb=17288`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `flow fmt FLOW-CODE/examples/phase1/01-hello.flow --check` → `ok`; `flow test FLOW-CODE/examples/phase1/01-hello.flow --json` → `{"passed":1,"failed":0,"total":1,...}`.

### 2026-12-22 — Wave 37 (`#158` `rc.*` & `#160` `refcell.*`; `190/221 SUPPORTED`)

- **Compiler & Runtime (`compiler_fc/main.flow`, `compiler_fc/native_x64.flow` → `bin/flowc` `1,376,935` B, SHA-256 `9cfdc6c8009f38392b33a7c2efaeb808e38c4290d5cc0153e0bc107b1ff440f6`):**
  - Registered `rc` and `refcell` in `@is_std_mod` (zero extra capability bits; Safe Core GC-allocated cells).
  - Added `nasm 2.16.01`-verified `rt_rc_refcell_blob` (`912` B, conditional `rt_live` IDs `183–196`, `5` `rt_alloc` patches, `Ok=1`/`Err=0`):
    - `rc.*` (`#158`, IDs `183–189`): `new`, `clone`, `get`, `set` (rejects mutation when `count > 1`), `drop` (decrements, zeroes payload at `0`, rejects double-drop), `count`, `is_valid`.
    - `refcell.*` (`#160`, IDs `190–196`): `new`, `borrow`, `borrow_mut`, `release_read`, `release_mut`, `try_set`, `borrow_state` enforcing aliasing exclusivity (multiple readers `state > 0` OR one exclusive writer `state == -1`).
  - `compiler_fc/flowc.flow` (`2,173,681` B, `231` compiler functions) passed 3-stage self-hosting fixed-point rebuild (`stage2 == stage3` byte-identical, `1,376,935` B). Total `bin/` = **`1,873,559` B** (`9/9` static W^X ELF64).
- **Example & Full Regression Gates:**
  - `examples/phase2/71-wave37-rc-refcell.flow` → `11,692` B native ELF64 → **`WAVE37_OK`** (`rc=0`, positive + negative exclusivity/drop/double-drop/reentrancy/null-handle checks, zero extra cap bits).
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12 PASS`** (`SHA256SUMS` `9/9`, W^X `9/9`, fixed-point `1,376,935` B, Phase 1 `11/11`, Phase 2 `70/70`, Phase 3 `out=27`, GC `400k maxrss_kb=12676`, `kernel.elf 4541 B`, FLPK OK).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`EXAMPLES_TOTAL=82 RC_STDOUT_OK=82`, `WAVE37=OK ex71=OK rc_excl=OK rc_drop=OK refcell_borrow=OK caps_extra=0`, `SUPPORTED_190_CONFORMANCE=OK covered=190/190`, `GC_LARGE_256K=OK maxrss_kb=17072`, `FEATURE_MATRIX total=221 supported=190 partial=0 deferred=31`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `flow fmt FLOW-CODE/examples/phase1/01-hello.flow --check` → `ok`; `flow test FLOW-CODE/examples/phase1/01-hello.flow --json` → `{"passed":1,"failed":0,"total":1,...}`.

### 2026-12-22 — Wave 36 (`flow_wasm` Objects/Maps/Mark-Sweep GC & `flow_pkg` Audited Ed25519 Signature Verification)

- **Phase 6 Self-Hosted WASM (`compiler_fc/flow_wasm.flow` → `bin/flow_wasm` `96,440` B, SHA-256 `a35e73c961d3b706b1a8f22b78010df175020f056fb1a2d7053eadbdb41e56a9`):**
  - Expanded Section 6 to 12 mutable globals (`g0..g11`) and reserved `16384..24575` for the GC root stack (`1,024` i64 slots).
  - Added `wasm_obj.*` (`new`, `tag`, `get`, `set`, `eq`), `wasm_map.*` (`new`, `len`, `has`, `get`, `del`, `set` with 2× growth), and mark-sweep `wasm_gc.*` (`alloc`, `root_push`, `root_pop`, `collect`, `live`, `heap_used`, `free_count`, `load`, `store`) with free-list reuse and use-after-free trapping.
  - `node v22.24.0` verified: `obj_ops.flow` (`1,405` B), `map_ops.flow` (`4,000` B), `gc_ops.flow` (`3,014` B, `hu1 == hu2` confirming block reuse), plus `3/3` trap tests (`gc_uaf.flow`, `map_missing.flow`, `obj_oob.flow` → `unreachable`).
- **Phase 5.4 Signed FLPK v2 Verification (`tools/flpk_crypto/flowpkg_crypto.c`, `compiler_fc/flow_pkg.flow` → `bin/flow_pkg` `56,753` B, SHA-256 `ae9fc66ac8b73a8f834243b7f2a72a689a442326bbeb0cc7902f9872c879b17f`):**
  - Added `#ifdef FLOWPKG_NO_OQS` build path compiling `tools/flpk_crypto/flowpkg_ed25519` against audited `libsodium` (`RFC8032_ED25519_KATS=OK`, `CHACHA20_POLY1305_256=OK`, `ARGON2ID_KDF=OK`, `HYBRID_X25519_ML_KEM_768=SKIPPED_NO_OQS`).
  - Wired `--pubkey`, `--trust`, and `--verifier` (auto-discovering `tools/flpk_crypto/flowpkg_ed25519`) into `flow_pkg verify`/`inspect`/`unpack` via `sys.run_timeout 5000`: verified unsigned backward compatibility, fail-closed on missing key/trust, downgrade rejection, valid signed verify/inspect/unpack, wrong-key rejection, tampered-signature rejection (valid FNV-1a64 recalculated), untrusted-signer rejection, and revoked-key rejection (`flpk_ed25519_sig=True`).
- **Full regression gates:**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12 PASS`** (`SHA256SUMS` `9/9`, W^X `9/9`, fixed-point `1,356,987` B, Phase 1 `11/11`, Phase 2 `69/69`, Phase 3 `out=27`, GC `400k maxrss_kb=13424`, `kernel.elf 4541 B`, FLPK OK).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`EXAMPLES_TOTAL=81 RC_STDOUT_OK=81`, `WAVE36=OK wasm_obj=OK wasm_map=OK wasm_gc=OK wasm_traps=3/3 flpk_ed25519_sig=True`, `WASM_SELFHOSTED=OK hello_bytes=362 cap_bytes=242 node_exec=True`, `SUPPORTED_188_CONFORMANCE=OK covered=188/188`, `GC_LARGE_256K=OK maxrss_kb=16464`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `flow fmt FLOW-CODE/examples/phase1/01-hello.flow --check` → `ok`; `flow test FLOW-CODE/examples/phase1/01-hello.flow --json` → `{"passed":1,"failed":0,"total":1,...}`.
- **Benchmark snapshot (`sh FLOW-CODE/scripts/bench.sh`, 5 runs each):** `int_sum` `19.84 ms` (`4,501 B`), `mix_loop` `23.39 ms` (`4,612 B`), `str_churn` `110.09 ms` (`4,778 B`), `struct_scan` `7.85 ms` (`4,707 B`), `list_build` `25.74 ms` (`5,317 B`).

### 2026-12-22 — Phase 6 Self-Hosted WebAssembly v1 Core Backend (`compiler_fc/flow_wasm.flow` → `bin/flow_wasm`)

- **Binary:** `./FLOW-CODE/bin/flowc build FLOW-CODE/compiler_fc/flow_wasm.flow -o FLOW-CODE/bin/flow_wasm --native` → **`36,488` B** static W^X ELF64 (`R E` + `RW`, zero dynamic section, zero dependency on `archive/bootstrap-rust-stage0/`), SHA-256 `0492aaa04da162d768c9aad2c98bd816e7c119a98afe6783546e95547ed1aae3`. Total `bin/` = **`1,723,842` B** (`9/9 OK`).
- **Node v22.24.0 live execution:**
  - `examples/wasm_selfhosted/hello.flow` → **`281` B** `.wasm` (`\x00asm\x01\x00\x00\x00`) → `{"rc":0,"out":["FLOW_WASM_OK","13","55","BRANCH_OK"],"capDenied":null}` (strings in linear memory, multi-arg `@fn` call, counted loop sum, `yes ->`/`no ->` branch).
  - `examples/wasm_selfhosted/cap_deny.flow` → **`161` B** `.wasm` → `{"rc":-101,"out":[],"capDenied":"fs.read"}` (`ERR_UNSUPPORTED_CAP = -101` per `doc/ffi-c/flowcode_ffi.h`).
- **Full regression gates:**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12 PASS`** (`SHA256SUMS` `9/9`, W^X `9/9`, byte-identical `flowc` `1,293,452` B, Phase 2 `65/65`, GC `400k` `maxrss_kb=13564`).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`77/77`, `WAVE31=OK ex66=OK neg=10/10`, `WASM_SELFHOSTED=OK hello_bytes=281 cap_bytes=161 node_exec=True`, `SUPPORTED_178_CONFORMANCE=OK covered=178/178`, GC `256 KiB` `maxrss_kb=16636`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `flow fmt --check` → `hello.flow: ok`, `cap_deny.flow: ok`.

### 2026-12-22 — Wave 31 (`#156` `mem.size_of`/`align_of`, `#202` `#[repr(C)]`, `#203` `#[no_mangle]`/`#[export_name]`)

- **Compiler (`compiler_fc/main.flow`):**
  - Added `@c_abi_type_width`, `@c_abi_type_align`, `@valid_c_ident`, and `@parse_export_name_attr` helpers (zero runtime bloat).
  - `#156`: compile-time `mem.size_of <Type>` and `mem.align_of <Type>` for scalars, fixed arrays `T[N]`, `@packed`, `#[repr(C)]`, and plain `#Struct` (`fields * 8`).
  - `#202`: `#[repr(C)]` computes exact Linux x86-64 natural field alignment and trailing padding; queried via `packed.is_repr_c`, `packed.align_of`, `packed.size_of`, `packed.offset_of`, `packed.assert_size`, `packed.assert_offset`, `mem.size_of`, and `mem.align_of`. Cross-checked against `gcc 12.2.0` (`sizeof=32, _Alignof=8, offsets=0,4,8,16,24`) → **`GCC_ABI_PARITY=OK`**.
  - `#203`: `#[no_mangle]` and `#[export_name = "..."]` validate C identifier syntax, `@fn`-only placement, and uniqueness; queried via `mem.export_name`.
- **Self-hosted fixed point:** `python3 FLOW-CODE/scripts/gen-flowc.py` → `2,092,489` B (`231` compiler functions). Double fixed-point rebuild: `stage1 = stage2 = 1,293,452` B (`cmp` **byte-identical**, SHA-256 `c478dcd4c3e22132ac3ef756dc2ef52c0ca8b584737bc11c4e29bb33f389c199`). Total `bin/` = **`1,687,354` B**; `bin/SHA256SUMS` refreshed (`8/8 OK`).
- **Wave 31 fixture & negative tests:** `examples/phase2/66-wave31-abi-layout.flow` (`4,775` B native ELF64) → **`WAVE31_OK`**; `10/10` negative compile-time rejections (`repr_c_and_packed`, `repr_c_on_fn`, `repr_c_bad_field`, `export_on_struct`, `export_bad_ident`, `export_dup`, `export_empty`, `size_of_unknown`, `align_of_unknown`, `export_name_missing`); `flow fmt --check` → `ok`; `flow test --json` → `{"passed":1,"failed":0,"total":1,...}`.
- **Full regression gates:**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12 PASS`** (W^X `8/8`, byte-identical `1,293,452` B, Phase 1 `11/11`, Phase 2 `65/65`, GC `400k` `maxrss_kb=12948`, `boot.flow` `4,541` B).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`77/77` examples, `WAVE31=OK ex66=OK neg=10/10`, `SUPPORTED_178_CONFORMANCE=OK covered=178/178`, `FEATURE_MATRIX total=221 supported=178 partial=0 deferred=43`, GC `256 KiB` `maxrss_kb=14980`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.

### 2026-12-22 — Wave 30 (Batch B5 `#106`, `#107`, `#111`, `#112`, `#164` `sys.sleep_ms`, Phase 7D.1 Packed LE Read/Write)

- **Compiler & runtime (`compiler_fc/main.flow`, `compiler_fc/native_x64.flow`):**
  - `#164` `sys.sleep_ms`: added cap bit `32` in `@cap_bit` and inline Linux `SYS_nanosleep` (`35`) emission (`<= 0` returns `0` immediately).
  - `#106` `collections.enumerate`: `rt_list_enum` (slot `151`) returning `list<list<T>>` of `[idx, elem]` pairs.
  - `#107` `collections.zip`: `rt_list_zip` (slot `152`) returning `list<list<T>>` of `[a[i], b[i]]`, truncated to `min(len_a, len_b)`.
  - `#111` `collections.peek`: non-mutating `Option<T>` lookup reusing `rt_list_at` (slot `16`).
  - `#112` `collections.collect`: materializes a fresh independent `list<T>` copy reusing `rt_list_slice` (slot `65`).
  - Phase 7D.1 complete: runtime `packed.read_u16_le`/`u32_le`/`u64_le`/`i16_le`/`i32_le` (slot `153`) and `packed.write_u16_le`/`u32_le`/`u64_le` (slot `154`) over shared `259` B `rt_packed_buf_blob` with out-of-bounds trap exit `1` (`"packed buffer out of bounds\n"`).
- **Self-hosted fixed point:** `python3 FLOW-CODE/scripts/gen-flowc.py` → `2,056,624` B (`227` compiler functions). Double fixed-point rebuild: `stage1 = stage2 = 1,280,277` B (`cmp` **byte-identical**, SHA-256 `198a639ed3bdd56d9c273a11bef5accb69f6a869c3ce25a8d7ac6b4369f06672`). Total `bin/` = **`1,674,179` B**; `bin/SHA256SUMS` refreshed (`8/8 OK`).
- **Wave 30 fixture & negative tests:** `examples/phase2/65-wave30-b5-packed-sleep.flow` (`10,524` B native ELF64) → **`WAVE30_OK`**; `2/2` runtime OOB traps (`read_u32_le_oob`, `write_u16_le_neg`, exit `1` + stderr `"packed buffer out of bounds"`); `2/2` direct-call arity rejections (`read_u16_le_arity`, `write_u32_le_arity`); `flow fmt --check` → `ok`; `flow test --json` → `{"passed":1,"failed":0,"total":1,...}`.
- **Full regression gates:**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12 PASS`** (W^X `8/8`, byte-identical `1,280,277` B, Phase 1 `11/11`, Phase 2 `64/64`, GC `400k` `maxrss_kb=12992`, `boot.flow` `4,541` B).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`76/76` examples, `WAVE30=OK ex65=OK oob=2/2 neg=2/2`, `SUPPORTED_175_CONFORMANCE=OK covered=175/175`, `FEATURE_MATRIX total=221 supported=175 partial=0 deferred=46`, GC `256 KiB` `maxrss_kb=16276`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.

### 2026-12-22 — Wave 29 (`#019`, `#153`, `#154`, `#165`, `#197`, `#199`, Packed Runtime Ops), Phase 5.4 Trust Lifecycle & Phase 6 C Embedding Runtime

- **Wave 29 compiler changes (`compiler_fc/main.flow`, `compiler_fc/native_x64.flow`):**
  - Added `@b4b_eval_cfg` and line-preserving Pass 0 in `@b4b_preprocess` for `#[cfg(os="linux")]`, `#[cfg(arch="x86_64")]`, and `#[cfg(not(...))]` (`#197`) plus `@inline` / `#[inline]` advisory function hints (`#199`).
  - Added Pass 3 generic trait-bound parsing & validation `@fn<T: Trait>` (`#019`, supporting spaces inside bounds, `,`-separated type params, and `+` multi-bounds). Fast-path trigger checks only token 0 (`<`) so `list<T>` parameter annotations never trigger full preprocessing on `compiler_fc/flowc.flow`.
  - Added `mem.swap a b` (`#153`, mutable same-type bindings), `mem.replace a new_val` (`#154`, returns previous value), `sys.cpu_count` (`#165`, Linux `SYS_sched_getaffinity` = `204` popcount with `>= 1` fallback), and runtime `packed.mask_u8`/`mask_u16`/`mask_u32`/`sign_ext_i8`/`sign_ext_i16`/`sign_ext_i32` (Phase 7D.1) using `nasm 2.16.01` + `objdump -D`-verified zero-relocation x86-64 sequences.
- **Self-hosted fixed point:** `python3 FLOW-CODE/scripts/gen-flowc.py` → `2,030,127` B (`227` compiler functions). Double fixed-point rebuild: `stage1 = stage2 = 1,259,270` B (`cmp` **byte-identical**, SHA-256 `042b4fbd1f79df48acd10e72c1add69a6b83ea49f81f3a892f6a7d90277e36c4`). Total `bin/` = **`1,653,172` B**; `bin/SHA256SUMS` refreshed (`8/8 OK`).
- **Wave 29 fixture & negative tests:** `examples/phase2/64-wave29-features.flow` (`3,875` B native ELF64) → **`WAVE29_OK`**; `7/7` negative compile-time rejections (`unknown_trait_bound`, `swap_immutable`, `swap_type_mismatch`, `replace_immutable`, `cfg_malformed`, `inline_orphan`, `packed_rt_arity`) passed with exact source line numbers; `flow fmt --check` → `ok`; `flow test --json` → `{"passed":1,"failed":0,"total":1,...}`.
- **Phase 5.4 trust-root / key-rotation / revocation (`tools/flpk_crypto/`):** `FLOW_BIN_DIR="$PWD/FLOWDE/FLOW-CODE/bin" bash FLOWDE/FLOW-CODE/tools/flpk_crypto/build_and_test.sh` → **`KEY_ROTATION_TRUST_LIFECYCLE=OK`**, **`FLPK_CRYPTO_PQC=PASS`** (ASan/UBSan). `bin/flow_pkg` integration remains open.
- **Phase 6 C embedding runtime (`tools/ffi_runtime/`):** `bash FLOWDE/FLOW-CODE/tools/ffi_runtime/build_and_test.sh` → **`FLOWCODE_FFI_EMBED=PASS`** (`FFI_ABI_VERSION=OK`, `FFI_NULL_CHECKS=OK`, `FFI_INVALID_UTF8=OK`, `FFI_DECODE_ERROR=OK`, `FFI_CAP_DENY=OK`, `FFI_EXEC_V1=OK`, `FFI_EXEC_V2=OK`, zero warnings/leaks under `-Werror -fsanitize=address,undefined`, using active `bin/flowc emit` with zero dependency on `archive/bootstrap-rust-stage0/`). Self-hosted WASM compiler backend remains open.
- **Full regression gates:**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12 PASS`** (W^X `8/8`, byte-identical `1,259,270` B, Phase 1 `11/11`, Phase 2 `63/63`, GC `400k` `maxrss_kb=13504`, `boot.flow` `4,541` B).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`75/75` examples, `WAVE29=OK ex64=OK neg=7/7`, `SUPPORTED_170_CONFORMANCE=OK covered=170/170`, `FEATURE_MATRIX total=221 supported=170 partial=0 deferred=51`, GC `256 KiB` `maxrss_kb=15868`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.

### 2026-12-23 — B4 `#005` Freestanding Fixed-Address Globals

- **Contract & implementation:** `compiler_fc/flow_freestanding.flow` now accepts `@global <name> <u8|u16|u32|u64> <address>` only in `@no_std`/`@kernel` sources. Bindings require nonzero naturally aligned, non-overlapping addresses; they do not allocate, reserve, or initialize memory. `global.load` reads into `RAX`, `global.store` writes an integer literal or current `RAX` (narrow writes retain low bits), and `global.assert` traps on a width-masked mismatch. Hosted Safe Core and `.flowc` v1/v2 are unchanged.
- **Fixture:** `./bin/flow freestanding examples/kernel/global_test.flow /tmp/globals_official.elf` → Multiboot2 ELF64 **`4,731` B**. It tests u8/u16/u32/u64 access, RAX copying, truncation, and assertions. Live `timeout 3 qemu-system-x86_64 -kernel /tmp/globals_official.elf -serial stdio -display none -no-reboot -m 64M` printed **`GLOBALS_OK`**; timeout exit `124` is expected because the fixture halts after the serial success marker. The emitted segment has zero Linux syscall bytes.
- **Negative checks:** `scripts/conformance.py::run_freestanding_check` rejects duplicate names, overlapping ranges, unaligned addresses, and undeclared names; all four pass. The same check confirms the emitted address and valid Multiboot2 header.
- **Release binary:** `./bin/flowc build compiler_fc/flow_freestanding.flow -o bin/flow_freestanding --native` → **`76,160` B**, SHA-256 `5a389258670293a3e8df382ea8b629badd6efd2af092062f6ebf322950c391d3`. `bin/SHA256SUMS` refreshed; all **8/8** hashes match from the workspace parent.
- **Regression:** `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` (from `/home/mrflow/Projects/FlowCode`) → **12/12 PASS**, fixed-point compiler byte-identical, W^X `8/8`, GC `400k` `maxrss_kb=10116`; `python3 scripts/conformance.py` → **74/74 examples, 164/164 Supported, 57 Deferred**, GC `maxrss_kb=11856`; `python3 scripts/fuzz_smoke.py` → **220 cases, 0 crashes**; `./bin/flow fmt examples/kernel/global_test.flow --check` → **PASS**.

### 2026-12-23 — Phase 5.3 AFL++ QEMU-Mode Fuzzing

- **Toolchain:** installed AFL++ `v4.09c` under `$HOME/.local/src/AFLplusplus`; `make source-only` and `qemu_mode/build_qemu_support.sh` built `afl-qemu-trace`. The QEMU-mode script's instrumentation checks passed. Meson `1.3.2` and the required compiler/build libraries were already present.
- **Runner:** added `scripts/fuzz_afl.py` to prepare reproducible source, FLWC, FLPK, and freestanding seed corpora and run bounded AFL++ campaigns. Campaign results are read from AFL++ 4.09c's `corpus_count`, `saved_crashes`, and `saved_hangs` statistics; nonzero crashes or hangs fail the run.
- **Local campaign:** `env -u LD_PRELOAD AFL_PATH="$HOME/.local/src/AFLplusplus" python3 scripts/fuzz_afl.py --duration 5 --out-dir /tmp/flowcode-afl-campaign-validation` → **`AFL_COVERAGE_FUZZ=PASS`**; parser `8,916` executions / `358` corpus entries, artifact `11,659` / `15`, package `10,409` / `11`, freestanding `11,580` / `13`; all four reported **0 crashes and 0 hangs**.
- **Seed preparation:** `python3 scripts/fuzz_afl.py --prepare-only --out-dir /tmp/flowcode-afl-validation` → **PASS**, with `64` parser, `11` artifact, `8` package, and `9` freestanding seeds.
- **Regression:** `env -i PATH=/usr/bin:/bin sh scripts/verify.sh` → **12/12 PASS**; `python3 scripts/conformance.py` → **74/74 examples, 163/163 supported**; `python3 scripts/fuzz_smoke.py` → **220 cases, 0 crashes**. Python compilation and local YAML parsing of `.github/workflows/fuzz.yml` also passed.
- **Status:** local build, campaigns, and workflow syntax are validated. The GitHub Actions API currently reports no workflows for the configured remote repository, and the local workflow file has not been confirmed on that remote. No hosted run has been observed; Phase 5.3 remains open until the workflow is published and succeeds on a hosted runner.
- **Follow-up verification (2026-12-23):** repeated `env -i PATH=/usr/bin:/bin sh scripts/verify.sh` → **12/12 PASS** (GC `400k` `maxrss_kb=10120`); `python3 scripts/conformance.py` → **74/74**, **163/163** (GC `maxrss_kb=11720`); `python3 scripts/fuzz_smoke.py` → **220 cases, 0 crashes**; `bash tools/flpk_crypto/build_and_test.sh` → **`FLPK_CRYPTO_PQC=PASS`** (Ed25519, Hybrid ML-DSA-65, Hybrid SLH-DSA; all tamper cases rejected). `cargo fmt --check` and `cargo check --locked` for the task-counter host passed with explicit user `RUSTUP_HOME`/`CARGO_HOME`; local Markdown links in the updated docs passed. Binary checksums remained unchanged.
- **Extended local campaign (2026-12-23):** `env -u LD_PRELOAD AFL_PATH="$HOME/.local/src/AFLplusplus" python3 scripts/fuzz_afl.py --duration 60 --out-dir /tmp/flowcode-afl-follow-up` → **`AFL_COVERAGE_FUZZ=PASS`**. Per-target results: parser `117,259` executions / `1,022` corpus entries; artifact `135,737` / `15`; package `132,000` / `12`; freestanding `133,231` / `13`; **all four had 0 crashes and 0 hangs**. This is a local campaign, not hosted CI evidence.
- **Wave 44 compiler revalidation (2026-12-23):** after updating `bin/flowc`, ran `env -u LD_PRELOAD AFL_PATH="$HOME/.local/src/AFLplusplus" PATH="$HOME/.local/src/AFLplusplus:$HOME/.local/bin:$HOME/.cargo/bin:/usr/bin:/bin" python3 scripts/fuzz_afl.py --duration 60 --out-dir /tmp/flowcode-afl-wave44` → **`AFL_COVERAGE_FUZZ=PASS`**. Results: parser `109,904` executions / `1,054` corpus entries; artifact `125,599` / `16`; package `113,413` / `12`; freestanding `122,746` / `17`; **0 crashes and 0 hangs across all four**. The workflow's PR/push/schedule/manual triggers, deterministic smoke gate, coverage-guided job, and always-uploaded findings artifact were structurally validated locally. A hosted Actions run is still unverified; Step 5.3 remains open until the repository owner publishes and observes a successful run.
- **Hosted CI failure and fix (2026-12-23):** GitHub Actions run `51347085231` passed deterministic smoke and built QEMU instrumentation, but AFL++ aborted before campaign startup because the runner's `core_pattern` begins with a pipe. `scripts/fuzz_afl.py` now sets AFL++'s documented `AFL_I_DONT_CARE_ABOUT_MISSING_CRASHES=1` compatibility flag; its existing `saved_crashes`/`saved_hangs` checks remain enabled. Local QEMU-mode validation with `--duration 1` completed all four campaigns: parser `2,059` execs, artifact `2,165`, package `1,478`, freestanding `2,136`; **0 crashes and 0 hangs**. This patch is not yet published, so it does not close Step 5.3.
- **Phase 6 prototype recheck (2026-12-23):** `RUSTUP_HOME=/home/mrflow/.rustup CARGO_HOME=/home/mrflow/.cargo cargo build --locked --manifest-path examples/wasm/Cargo.toml --target wasm32-unknown-unknown --release` and `node examples/wasm/run.mjs` → archived Rust stage-0 WASM prototype **PASS** (`1,115,057` B; expected stdout and capability denial). `bash examples/ffi-c/run.sh` → **3/3** Rust-host-to-C math tests + demo **PASS**; `gcc -std=c11 -fsyntax-only -Wall -Wextra -Wpedantic -Werror` against `doc/ffi-c/flowcode_ffi.h` → **PASS**. These are example/prototype checks only; they do not close the newly documented self-hosted WASM/C embedding residual.
- **Final regression after documentation sync (2026-12-23):** `env -i PATH=/usr/bin:/bin sh scripts/verify.sh` → **12/12 PASS** (GC `400k` `maxrss_kb=10008`); `python3 scripts/conformance.py` → **74/74 examples, 163/163 supported** (GC `256 KiB` `maxrss_kb=11688`); `python3 scripts/fuzz_smoke.py` → **220/220, 0 crashes**; documentation local links/open-only roadmap check → **PASS** (`12` docs, `0` completed roadmap checkboxes); `sha256sum -c FLOW-CODE/bin/SHA256SUMS` from the parent workspace → **8/8 PASS**.

### 2026-12-23 — Phase 4 Task-Counter Package Lifecycle

- **Implementation:** added `examples/phase4/task_counter_host/appctl.sh` for per-user install, launch, and uninstall. Installation verifies and safely unpacks FLPK, validates its name/exact capability mask plus the TOML manifest's required `stdin`/`stdout` capabilities, adds a controller ownership marker, and atomically moves the package into the app directory. Uninstall requires that marker, preserving unrelated directories. Launch builds the worker and host against the installed package's worker and Slint UI. Re-launch after a graceful close covers restart. These capability checks are preflight validation, not an OS sandbox.
- **Capability boundary:** updated `flowapp.toml` to declare both pipe capabilities. A valid archive installed successfully; an archive with mask `8` was rejected with `unsupported_capability:package_caps`, and one whose manifest omitted `stdin` was rejected with `unsupported_capability:stdin`; neither installed an app directory.
- **Package:** `./bin/flow pkg pack examples/phase4/task_counter -o /tmp/flowcode-lifecycle-final/task_counter-current.flowpkg --name task_counter --version 0.1.0 --entry flowapp.toml --caps 12` → **7 files, 16,522 B**, SHA-256 `47fb5f812fccbf87c899e64e3395f54124f88d5a6ef82e66e662bd5f6fe5012f`. A second package built from the same sources compared byte-identically.
- **Native lifecycle:** `FLOWCODE_APP_HOME=/tmp/flowcode-lifecycle-final/installed examples/phase4/task_counter_host/appctl.sh install /tmp/flowcode-lifecycle-final/task_counter.flowpkg` → verified and installed. With `DISPLAY=:0` and `env -u LD_PRELOAD`, the installed app opened a visible window; Add, Complete, and Close were exercised. The app was launched a second time after closing, then closed through the window manager; both launches exited `0`. `appctl.sh uninstall` removed the installed directory.
- **Checks:** `sh -n examples/phase4/task_counter_host/appctl.sh examples/phase4/task_counter_host/run.sh`, `cargo fmt --manifest-path examples/phase4/task_counter_host/Cargo.toml --check`, package verify/unpack, both capability-denial cases, Add/Complete/Close clicks, two successful GUI launches, safe uninstall, and preservation of an unrelated directory → **PASS**. The final documented archive also passed install/uninstall.
- **Regression after the manifest and host changes:** `env -u LD_PRELOAD bash -c 'cd /home/mrflow/Projects/FlowCode/FLOW-CODE && env -i PATH=/usr/bin:/bin sh scripts/verify.sh && python3 scripts/conformance.py && python3 scripts/fuzz_smoke.py && RUSTUP_HOME="$HOME/.rustup" CARGO_HOME="$HOME/.cargo" cargo check --locked --manifest-path examples/phase4/task_counter_host/Cargo.toml'` → verification **12/12**, conformance **74/74 examples / 163/163 supported**, deterministic fuzz **220 cases / 0 crashes**, and locked native-host check **PASS**.
- **Final conformance after package-document changes:** `env -u LD_PRELOAD python3 scripts/conformance.py` → **74/74 examples**, **163/163 supported**, FLPK check **PASS**, GC `maxrss_kb=11868`; `env -u LD_PRELOAD python3 scripts/fuzz_smoke.py` → **220 cases, 0 crashes**.
- **Crypto compatibility:** `env -u LD_PRELOAD bash tools/flpk_crypto/build_and_test.sh` → **`FLPK_CRYPTO_PQC=PASS`** against the final app bundle; unsigned (`16,517` B), Ed25519 (`16,589` B), Hybrid ML-DSA-65 (`19,898` B), and Hybrid SLH-DSA (`24,445` B) packages were verified and all tampered packages were rejected. The C harness remains separate from `bin/flow_pkg`.
- No FlowCode compiler or release binary changed.

### 2026-12-23 — Phase 4 Native Slint Host

- **Implementation:** added `examples/phase4/task_counter_host/` with a Rust/Slint `1.19.1` host and locked `serde_json 1.0.157` dependencies. The host compiles the existing Slint UI, launches the FlowCode worker (`11,124` B), handles Add/Complete requests over sequential NDJSON, displays worker errors, and sends `shutdown` on close with a two-second graceful-exit deadline. `run.sh` falls back to the writable per-user Rust/Cargo homes when inherited paths are not writable.
- **Packaging boundary:** the first full regression run showed that putting the Rust host inside `task_counter/` changed the files included by `flow pkg pack`. Moved the host to the sibling `examples/phase4/task_counter_host/`; package tests then passed without changing packager behavior.
- **Native lifecycle:** `env -u LD_PRELOAD DISPLAY=:0 FLOWC_BIN=./bin/flowc sh examples/phase4/task_counter_host/run.sh` → opened the native window; keyboard activation exercised Add, Complete, and Close; host and worker exited with status `0`. A separate `wmctrl -c 'FlowCode Task Counter'` window-manager close also exited `0`; repeated start/close completed with status `0`.
- **Verification:**
  - `env -i PATH=/usr/bin:/bin sh scripts/verify.sh` (from repository root) → **`12/12 PASS`**, checksum `8/8`, W^X `8/8`, fixed-point rebuild byte-identical (`1,240,429` B), Phase 1 `11/11`, Phase 2 `62/62`, GC `400k` `maxrss_kb=10004`, deterministic FLPK v1 pack/verify/unpack.
  - `python3 scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`**, `74/74` examples, `163/163` supported features, matrix `221 = 163 + 0 + 58`, GC `256 KiB` `maxrss_kb=11644`.
  - `python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `RUSTUP_HOME=$HOME/.rustup CARGO_HOME=$HOME/.cargo cargo check --locked --manifest-path examples/phase4/task_counter_host/Cargo.toml`, `cargo fmt --manifest-path examples/phase4/task_counter_host/Cargo.toml --check`, and `cargo build --locked --manifest-path examples/phase4/task_counter_host/Cargo.toml` → **PASS**.
  - `env -u LD_PRELOAD ./bin/flow fmt examples/phase1/01-hello.flow --check` → `ok`; `env -u LD_PRELOAD ./bin/flow test examples/phase1/01-hello.flow --json` → `passed=1 failed=0`; Slint schema check → exit `0`.
  - `env -u LD_PRELOAD node examples/phase4/task_counter/bridge.mjs` → **`TASK_COUNTER_IPC_BRIDGE=OK`**, state summary `total=2 done=1 remaining=1`, runaway-worker heartbeat passed.
- No FlowCode compiler or release binary changed; checksums remain the release baseline in [RELEASE_MANIFEST.md](./RELEASE_MANIFEST.md).

### 2026-12-23 — Roadmap Documentation Sync & Full Prerequisite Check

- **Documentation:** synchronized current inventory totals (`163 SUPPORTED`, `0 PARTIAL`, `58 DEFERRED`), release binary sizes/hashes, package version claims, and open Phase 4–8 work across README, architecture, roadmap, handoff, skill, requirements, ABI, and threat-model docs. Added missing roadmap residuals for native GUI hosting, signed package integration, and continuous fuzz CI.
- **Prerequisites:** Node.js `v22.24.0` / npm `10.9.9`, CMake `3.31.6`, Rust `1.100.1` + `wasm32-unknown-unknown`, Slint viewer `1.19.1`, QEMU `8.2.2`, NASM `2.16.01`, OVMF firmware files, system `libsodium-dev` / `libssl-dev`, and static `liboqs 0.17.0` confirmed installed. The host exports `LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libflowork-glass.so`; the ASan crypto suite was run with `env -u LD_PRELOAD` to avoid sanitizer runtime ordering conflicts.
- **Verification:**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` (from workspace parent) → **`12/12 PASS`**, `SHA256SUMS 8/8`, W^X `8/8`, fixed-point `flowc` **`1,240,429` B** byte-identical, Phase 1 `11/11`, Phase 2 `62/62`, GC `400k` `maxrss_kb=10056`.
  - `python3 scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`**, `74/74` examples, `163/163` supported features, GC `256 KiB` `maxrss_kb=11804`.
  - `python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `cargo build --manifest-path examples/wasm/Cargo.toml --release --target wasm32-unknown-unknown` + `node examples/wasm/run.mjs` → **PASS**, WASM `1,115,057` B, expected stdout and capability-denial behavior.
  - `bash examples/ffi-c/run.sh` → **3/3 Rust tests PASS** and demo output `9`.
  - `env -u LD_PRELOAD bash tools/flpk_crypto/build_and_test.sh` → **`FLPK_CRYPTO_PQC=PASS`**, Ed25519, ChaCha20-Poly1305, Argon2id, ML-KEM-768, and signed Ed25519 / Hybrid ML-DSA / Hybrid SLH-DSA verify + tamper rejection.
  - `slint-viewer --edition 1.19 --check examples/phase4/task_counter/ui/app.slint` → exit `0`.
- No compiler or release binary was changed; the verified binary manifest remains the release baseline in `doc/RELEASE_MANIFEST.md`.

### 2026-12-23 — Unified CLI `FLOW_BIN_DIR` Resolution

- **Fix:** `compiler_fc/flow.flow` now resolves sibling tools through `FLOW_BIN_DIR` before existing relative and applet fallbacks. `scripts/conformance.py` sets `FLOW_BIN_DIR` in its clean environment.
- **Rebuild:** `./bin/flowc build compiler_fc/flow.flow -o bin/flow --native` → **`17,819` B**, SHA-256 `2f85256b37878a56ba9115fb6cec2878a0cf25b1e7d91d09d06f1333f4733fc3`.
- **Verification:**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12 PASS`**.
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`74/74` examples).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - Temporary-cwd smoke: `flow run cwd.flow` from `/tmp` returned the temporary absolute cwd and exit `0` with `FLOW_BIN_DIR` set.

### 2026-12-22 — Wave 28: Batch B4b Complete (`#016`, `#017`, `#020`, `#023`, `#043` → `163/221 SUPPORTED`)

- **Compiler & Module Loader (`compiler_fc/main.flow`):**
  - Added header-gated `@b4b_preprocess` (trimmed line-start scan for `"mod "`, `"impl "`, `"trait "` avoiding unnecessary passes on comments/strings inside `flowc.flow`) and `@load_module_recursive_r(..., root_dir)`:
    - `#023`: `self::`, `super::`, `parent::`, `crate::`, `root::`, chained `super::`/`parent::`, `::` → `/`, default alias = last segment or `as <alias>`, rejecting `..`, absolute, empty, and root-escaping paths.
    - `#020`: inline `mod <name>` (nested `mod`, structs & functions inside `mod`, self-refs and dotted call/type rewrites, invalid/duplicate name rejection).
    - `#016`: `impl <Type>` with `#Struct`/`#Enum` validation, duplicate method rejection, mangled `@Type__method`, direct `Type.method` and pipeline `v -> Type.method`.
    - `#017`: `trait <Trait>` + `impl <Trait> for <Type>` validating trait & type existence, required methods, exact arity, `:#Self` → `:#<Type>` substitution, multi-type static dispatch.
    - `#043`: `<val> -> matches <pattern> [-> <dst>]` in Pass 2 pipeline lowering (`_`, `true`/`false`, `"string"`, `int`, qualified `Enum.Variant`, unqualified `Variant`, `|` or-patterns) emitting existing `GetEnumTag` + `Eq` + `Or` ops.
  - **Bugfix (from Wave 27):** changed `pk_ckind` for `packed.is_packed` / `packed.assert_*` from `2` (float) to `3` (bool). `62-wave27-escape-packed.flow` (`7,003` B) now outputs `packed=20:4:12:4:true:false`.
- **Fixed Point & Zero-Bloat:**
  - `python3 FLOW-CODE/scripts/gen-flowc.py` → `1,976,098` B (`226` compiler functions).
  - 3-stage self-hosting fixed-point rebuild: `stage1 = stage2 = stage3 = 1,240,429` B (`cmp` **byte-identical**, SHA-256 `cca83f85b50f2545180bfd3de0262d84ef0f9ce17bcc9030f25ad734ead89486`); total `bin/` = **`1,625,945` B**.
  - `FLOW-CODE/examples/phase2/63-wave28-batch4b.flow` (`7,679` B, native + `flow_debug run` VM parity): `mod=42:21:3:4`, `impl=8:32`, `trait=42:25`, `matches=true:false:true:true:true:false:true:true`, `WAVE28_OK`.
  - `FLOW-CODE/examples/phase2/w28_modpaths/main.flow` (`4,953` B): `modpaths=50`.
  - Zero-bloat `examples/phase1/01-hello.flow`: Wave 27 `1,827` B vs Wave 28 **`1,827` B**.
  - Negative compile-time rejections (`8/8`, exit `1`): `missing_trait_method`, `trait_arity_mismatch`, `unknown_impl_type`, `unknown_trait`, `dup_inline_mod`, `mod_escape`, `mod_traversal`, `unknown_match_variant`.
- **Full Regression Suite (after installing Wave 28 `flowc`):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `62/62`, Phase 3 `out=27`, `GC 400k` `rc=0 maxrss_kb=13060`, fixed-point byte-identical `1,240,429` B, W^X `8/8 OK`, SHA256SUMS `8/8 OK`).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`74/74`, `GC_LARGE_256K=OK maxrss_kb=15596`, `WAVE28_BATCH4B=OK ex63=OK vm_parity=OK modpaths=OK neg=8/8`, `SUPPORTED_163_CONFORMANCE=OK covered=163/163`, `FEATURE_MATRIX total=221 supported=163 partial=0 deferred=58`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `npx --yes tsx --test src/utils/parsers.test.ts` → **`4/4` PASS**.

### 2026-12-22 — Wave 27: Phase 8 Step 8.6 Stack-Unboxed Structs & Phase 7D.1 Hosted `@packed` Layout

- **Phase 8 Step 8.6 (`compiler_fc/native_x64.flow`):**
  - Pre-scan (gated on `ph_opt_ok == 1`, unshielded & non-`@const_time`, after moving `ph_jmp_tgt` before `frame_bytes`) identifies non-escaping `StructCtor(ob) + StoreLocal(s)` locals (`1 <= fcnt <= 8`, `s >= pc`, single store, every `LoadLocal(s)` immediately followed by `GetField(ob, f)` and not a jump target, not referenced by `FormatString`).
  - Fields live directly in stack frame slots `[rbp + slot_disp(base + f)]` (automatically scanned by FlowCode's conservative mark-sweep GC), with zero `rt_alloc`, zero extra frame bytes when none qualify, and fused `LoadLocal(s) + GetField(ob, f) (+ StoreLocal(dst))`.
- **Phase 7D.1 (`compiler_fc/main.flow`):**
  - Added `@packed` attribute (Pass 1 validation + Pass 2 skip) enforcing fixed-width scalar/array types (`u8/i8/bool`, `u16/i16`, `u32/i32`, `u64/i64/usize/int`, `T[N]`), exact byte-offset/size tracking, and compile-time `packed.size_of`, `packed.offset_of`, `packed.width_of`, `packed.is_packed`, `packed.assert_size`, `packed.assert_offset` (zero runtime bloat, `.flowc` v1/v2 wire format unchanged).
- **Fixed Point & Zero-Bloat:**
  - `python3 FLOW-CODE/scripts/gen-flowc.py` → `1,931,556` B (`218` compiler functions).
  - 3-stage self-hosting fixed-point rebuild: `stage1 = stage2 = stage3 = 1,215,938` B (`cmp` **byte-identical**, SHA-256 `9ac968832e25581def433d84f734c2bc35c6924a0d9a3a0cbe3d47307c9a8b48`); total `bin/` = **`1,601,454` B**.
  - `FLOW-CODE/examples/phase2/62-wave27-escape-packed.flow` (`6,959` B): `stack_sum=501500`, `gc_tag=t_499:124750`, `esc_sum=42`, `packed=20:4:12:4:1:0`, `WAVE27_OK`.
  - Zero-bloat `examples/phase1/01-hello.flow`: Wave 26 `1,827` B vs Wave 27 **`1,827` B**.
  - Negative `@packed` compile-time rejections (`5/5`, exit `1`): `string` field rejected, `assert_size` mismatch rejected, `assert_offset` mismatch rejected, `@packed` before `@fn` rejected, `@packed` before `#Enum` rejected.
- **Benchmark Wave 27 (`sh FLOW-CODE/scripts/bench.sh`, exact outputs verified):**

| Workload | Compile (ms) | Size (B) | Med (ms) | Mean (ms) | RSS (KiB) | Stdout |
|---|---:|---:|---:|---:|---:|---|
| `int_sum` | `6.75` | `4,501` | `18.80` | `19.47` | `12,868` | `12500002500000` |
| `mix_loop` | `7.09` | `4,612` | `28.22` | `29.74` | `12,868` | `-2960081089534895615` |
| `str_churn` | `7.61` | `4,778` | `80.70` | `84.28` | `13,076` | `item_199999` |
| `struct_scan` | `21.81` | **`4,707`** (`-41` B) | **`7.01`** (**`6.85×`** vs W26 `48.01`) | **`7.18`** | `12,868` | `249999500000` |
| `list_build` | `8.15` | `5,317` | `18.77` | `18.59` | `12,868` | `100000` |

- **Full Regression Suite (after installing Wave 27 `flowc`):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `61/61`, Phase 3 `out=27`, `GC 400k` `rc=0 maxrss_kb=13644`, fixed-point byte-identical `1,215,938` B, W^X `8/8 OK`, SHA256SUMS `8/8 OK`).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`73/73`, `GC_LARGE_256K=OK maxrss_kb=14324`, `SUPPORTED_158_CONFORMANCE=OK covered=158/158`, `FEATURE_MATRIX total=221 supported=158 partial=0 deferred=63`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.

### 2026-12-22 — Wave 26: Phase 7D.2 Dynamic Intrinsics, Phase 8 Step 8.5 Leaf Inlining & Step 8.7 Arena Allocator

- **Phase 7D.2 (`compiler_fc/flow_freestanding.flow`, `68,729` B, SHA-256 `51d1f0a5b62df95eab4979d09d420f537d08caae92c2c43072742afab7b55ddb`):**
  - Added 9 dynamic intrinsics: `cpu.lgdt_reg`, `cpu.lidt_reg`, `cpu.sgdt_reg`, `cpu.sidt_reg`, `cpu.invlpg_reg` (all 16 GPRs incl. `r12`/`rsp` SIB `0x24` and `r13`/`rbp` disp8 `0x00`), `cpu.rdmsr_reg`, `cpu.wrmsr_reg`, `cpu.iretq_frame`, and bounds/overflow-checked `ptr.add_checked`.
  - `examples/kernel/hw_intrinsics_test.flow`: ELF64 **`4,736` B**, flat **`640` B**, `0` syscalls, verified via `objdump -D`.
  - Live QEMU `7.2.22`: `kcap_test.flow` (`6,032` B) → `FloworkOS`, `IDT_OK`, `PMM_OK`, `PAGING_OK`, `SCHED_OK`, `KCAP_OK`, `KERNEL_L5_OK`; EDK2 OVMF `uefi_hello.flow` (`1,024` B) → `FloworkOS`.
- **Phase 8 Step 8.5 & Step 8.7 (`compiler_fc/main.flow`, `compiler_fc/native_x64.flow`):**
  - **Step 8.5 (small-function leaf inlining):** pre-scan marks pure int/bool leaf functions (`2 <= ops <= 16`, `lc <= 8`, `pc <= 6`, non-turbo/non-shield/non-ct, ops `{1, 2, 3, 8, 9}` ending in `16` with trailing `17` trimmed); caller reserves 8 scratch slots only when an inlineable call exists (zero bloat otherwise); lookahead peephole fuses `Const`/`LoadLocal` + `Add`/`Sub`/`Mul` and elides trailing `StoreLocal+LoadLocal`; preserves `jo rt_overflow`, `rt_div_zero`, and `i64::MIN / -1` traps (verified exit `1` on overflow).
  - **Step 8.7 (opt-in Arena / Region Allocator):** `mem.arena_new`, `mem.arena_alloc`, `mem.arena_used`, `mem.arena_reset`, `mem.arena_free` via `nasm 2.16.01`-verified conditional `rt_arena_blob` (`857` B, 64 slots, 8-byte alignment, lazy 4 KiB table, `0` raw syscall bytes, zero bloat when unused). Backed by `rt_quota_mmap` / `rt_munmap` (`FLOW_MAX_MEM_MB=1` quota test exited **`99`** with `runtime error: memory quota exceeded`).
  - `python3 FLOW-CODE/scripts/gen-flowc.py` → `1,890,690` B (`217` compiler functions).
  - 3-stage self-hosting fixed-point rebuild: `stage1 = 1,197,481 → 1,203,289`, `stage2 = stage3 = 1,202,371` B (`cmp` **byte-identical**, SHA-256 `8b1d16bd122d9a333ef0cee613f97437bbb8e581fff6fc6eb7978ae13a8588a6`); total `bin/` = **`1,587,887` B**.
  - `FLOW-CODE/examples/phase2/61-wave26-arena-inline.flow` (`9,103` B): `arena_new=true:1`, `alloc=16:40:16`, `reset=true:0:true`, `errs=true:true:true:true:true:true`, `sum=25150`, `pos=true:false`, `neg=-7`, `WAVE26_OK`.
  - Zero-bloat `hello`: Wave 25 `1,808` B vs Wave 26 **`1,808` B**.
- **Leaf-Call A/B Microbenchmark (`@mix` 2,000,000×, output `6000015000000`, 9 runs):**

| Build | Binary (B) | Median (ms) | Min (ms) | Speedup |
|---|---:|---:|---:|---|
| Wave 25 (non-inlined) | `2,504` | `22.48` | `21.46` | baseline |
| Wave 26 (inlined + peephole-fused) | `2,559` | **`16.09`** | **`15.30`** | **`-28.4%` (`1.40×`)** |

- **Benchmark Wave 26 (`sh FLOW-CODE/scripts/bench.sh`, exact outputs verified, zero-bloat byte parity):**

| Workload | Compile (ms) | Size (B) | Med (ms) | Mean (ms) | RSS (KiB) | Stdout |
|---|---:|---:|---:|---:|---:|---|
| `int_sum` | `6.92` | `4,501` | `20.35` | `20.40` | `11,640` | `12500002500000` |
| `mix_loop` | `7.60` | `4,612` | `26.71` | `26.70` | `11,640` | `-2960081089534895615` |
| `str_churn` | `12.28` | `4,778` | `87.90` | `89.73` | `13,172` | `item_199999` |
| `struct_scan` | `7.43` | `4,748` | `48.01` | `51.42` | `11,844` | `249999500000` |
| `list_build` | `9.69` | `5,317` | `19.84` | `19.11` | `11,640` | `100000` |

- **Full Regression Suite (after installing Wave 26 `flowc` & `flow_freestanding`):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `60/60`, Phase 3 `out=27`, `GC 400k` `rc=0 maxrss_kb=12860`, fixed-point byte-identical `1,202,371` B, W^X `8/8 OK`, SHA256SUMS `8/8 OK`).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`72/72`, `GC_LARGE_256K=OK maxrss_kb=14060`, `SUPPORTED_158_CONFORMANCE=OK covered=158/158`, `FEATURE_MATRIX total=221 supported=158 partial=0 deferred=63`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.

### 2026-12-22 — Wave 24: `slint-viewer 1.19.1` Install & Phase 4.4 / Phase 5.8 Rendering Check

- **Environment (`doc/REQUIREMENT.md` updated):** installed `slint-viewer 1.19.1` (`$HOME/.local/slint/slint-viewer/`, wrapper `$HOME/.local/bin/slint-viewer`) with Debian bookworm runtime libraries (`libinput10 1.22.1-1+deb12u1`, `libevdev2 1.13.4+dfsg-1`, `libmtdev1 1.1.6-1`, `libwacom9 2.6.0-1`, `libgudev-1.0-0 237-2`) in `$HOME/.local/deps/usr/lib/x86_64-linux-gnu/`. `ldd` reports zero missing libraries; `slint-viewer --version` prints `slint-viewer 1.19.1`.
- **Schema Fix (`examples/phase4/task_counter/ui/app.slint`):** first `slint-viewer --check` caught missing `Button` import (`error: Unknown element 'Button'`). Added `import { Button } from "std-widgets.slint";`; re-check with `--edition 1.19 --check` exited `0` with zero diagnostics.
- **Phase 4.4 / 5.8 Pipeline Verification:**
  - `flow pkg pack` → `14,729` B (`7` files); `flow pkg verify` → `OK`; `flow pkg unpack` → `7` files.
  - `slint-viewer --edition 1.19 --check /tmp/p4_tc/unpacked/ui/app.slint` → `SLINT_CHECK=OK`.
  - `FLOWC_BIN="$(pwd)/FLOW-CODE/bin/flowc" node /tmp/p4_tc/unpacked/bridge.mjs` → `TASK_COUNTER_IPC_BRIDGE=OK exit=0 summary=total=2 done=1 remaining=1 runaway_exit=98 ui_ticks=11 max_hb_ms=6.3`.
  - `slint-viewer --edition 1.19 --load-data state.json --screenshot task_counter_ui.png --size 360x140` → `8,695` B `360x140` 8-bit RGBA PNG (`UNIQUE_BYTES=252`); visually confirmed rendered `total=2 done=1 remaining=1` text with `Add Task` and `Complete Task` Fluent buttons.
  - `bash FLOW-CODE/tools/flpk_crypto/build_and_test.sh` → `FLPK_CRYPTO_PQC=PASS` (`alg_id=1` `14,796` B, `alg_id=2` `18,105` B, `alg_id=3` `22,652` B, all verified and tamper-rejected).

### 2026-12-22 — Wave 23: Batch 3 Complete (`#139`, `#140`, `#141`, `#144` → `152/221 SUPPORTED`)

- **Compiler & Rebuild (`compiler_fc/native_x64.flow`):**
  - Conditional `rt_fs_handles_blob` (`2,568` B, zero `.rodata` relocations, dedicated `.bss` pointer slot `fh_tbl_bss_off = bss_memsz; bss_memsz += 8`, zero bloat when unused):
    - `#139`: `fs.open(path, mode) -> Result<int, IoError>` & `fs.close(h) -> Result<unit, IoError>`, max 64 handles (`1..64`), lazy 4 KiB handle table via `rt_quota_mmap`, auto-flush/close hooked into both `_start` exit and `sys.exit`.
    - `#140`: validated mode matrix `"r"`, `"w"`, `"a"`, `"rw"`, `"wx"` (`O_CREAT|O_EXCL`), `O_NOFOLLOW`, `rt_openat2_confined` (`RESOLVE_BENEATH` + `FLOW_CONFINE_ABS=1`), fixed Linux `openat2(2)` `mode=0` requirement when `O_CREAT` is absent.
    - `#141`: buffered 4 KiB `fs.read_chunk(h, max_bytes)`, `fs.read_line(h)` (CRLF/LF stripping, EOF `None`), `fs.write_chunk(h, data)` (dirty-bit `0x100`), `fs.flush_handle(h)`.
    - `#144`: `fs.path_of(s) -> Result<string, IoError>` (rejects empty/NUL, collapses duplicate `/`, strips trailing `/` keeping `/`) and inline `fs.path_is_abs(s) -> bool`.
  - `python3 FLOW-CODE/scripts/gen-flowc.py` → `1,763,256` B (`196` compiler functions).
  - 3-stage self-hosting fixed-point rebuild: `stage1 = stage2 = stage3 = 1,125,642` B, `cmp` **byte-identical** (SHA-256 `768aba5ba4fa15115b34b8ef5a368afc689567bfb49610be8161c22a133c3db0`); total `bin/` = **`1,505,256` B**.
- **Batch 3 Verification (`FLOW-CODE/examples/phase2/59-batch3-file-handles.flow`, `12,572` B native ELF64):**
  - Exact stdout: `144:p1=a/b/c,p2=/,p3=rel/dir/file.txt,abs1=true,abs2=false,bad=true`, `141l:nw1=17,nw2=6,l1=alpha,l2=beta,l3=gamma,l4=delta,eof=true`, `141c:n1=2048,n2=2952,n3=0`, `140:wxdup=true,inv=true,cls=true,wonr=true,ronw=true`, `139:done`.
  - Security & lifecycle probes: `../escape.txt` blocked (`RESOLVE_BENEATH`), `FLOW_CONFINE_ABS=1` blocks absolute paths, unclosed buffered writers auto-flushed cleanly on normal exit (`_start`) and `sys.exit 0`, `"rw"` mode write/close/read verified.
- **Benchmark Wave 23 (`sh FLOW-CODE/scripts/bench.sh`, exact outputs verified, zero bloat on non-B3 binaries):**

| Workload | Compile (ms) | Size (B) | Med (ms) | Mean (ms) | RSS (KiB) | Stdout |
|---|---:|---:|---:|---:|---:|---|
| `int_sum` | `5.62` | `4,501` | `15.66` | `15.71` | `15,228` | `12500002500000` |
| `mix_loop` | `6.02` | `4,612` | `24.23` | `24.45` | `15,228` | `-2960081089534895615` |
| `str_churn` | `6.48` | `4,778` | `72.89` | `71.01` | `15,228` | `item_199999` |
| `struct_scan` | `6.19` | `4,748` | `42.60` | `43.06` | `15,228` | `249999500000` |
| `list_build` | `6.99` | `5,317` | `15.65` | `15.97` | `15,228` | `100000` |

- **Full Regression Suite (after installing `FLOW-CODE/bin/flowc`):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `58/58`, Phase 3 `out=27`, `GC 400k` `rc=0 maxrss_kb=15176`, fixed-point byte-identical `1,125,642` B, W^X `8/8 OK`, SHA256SUMS `8/8 OK`).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`70/70`, `GC_LARGE_256K=OK maxrss_kb=17268`, `WAVE22_BATCH1=OK ex58=OK neg=5/5`, `WAVE23_BATCH3=OK ex59=OK escape=OK confine_abs=OK auto_flush=OK`, `SUPPORTED_152_CONFORMANCE=OK covered=152/152`, `FEATURE_MATRIX total=221 supported=152 partial=0 deferred=69`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.

### 2026-12-22 — Wave 22: Batch 1 Complete (`0 PARTIAL`, `148/221 SUPPORTED`) & Phase 8.3/8.4 `r12` LoopCount Register Caching

- **Compiler & Rebuild (`compiler_fc/main.flow`, `compiler_fc/native_x64.flow`):**
  - **Batch B1 (`5/5 PARTIAL → SUPPORTED`, zero new bytecode opcodes):**
    - `#011`: `loop ... -> res`, `<col> -> loop item -> res`, and `stop <expr>` (`Option.Some(<expr>)` on `stop`, `Option.None` on normal exit), plus missing zero-operand bytecode serializer cases for opcodes `27..30` (`WrapSome`, `WrapOk`, `WrapErr`, `MakeNone`).
    - `#033`: `${ident:spec}` (`:x`, `:X`, `:b`, `:o`, `:d`, `:0W`, `:W`, `:<W>`, `:0Wx/X/b/o`) and `${obj.field}` field access in format templates via `rt_fmt_int_spec` (ID `134`, `375 B`) and `rt_fmt_str_pad` (ID `135`, `157 B`).
    - `#151`: `mem.default_int/float/bool/string/list/option`.
    - `#155`: `<var> -> mem.take -> old` and `mem.take <var> -> old` (compile-time mutability check, reset to type default).
    - `#177`: bounded `sys.run` (`10,000 ms`) and `sys.run_timeout(argv, timeout_ms)` (`1..600000 ms`) using `rt_mono_ms` (ID `137`, `56 B`), `poll(rem_ms)`, `kill(pid, 9)`, `wait4` reap, and `rt_err_proc_timeout` (ID `136`, `RangeError { message: process timed out }`).
  - **Phase 8.3/8.4 (`r12` LoopCount register caching):** `lc_r12_init`/`lc_r12_next` pre-scan tracks `lr_depth` across both `LoopCount` (`18/19`) and `LoopEach` (`20/21`), rejects `16/17/22/24` and cross-boundary jumps, saves/restores `r12` at `[rbp + lc_base_disp]`, and emits `dec r12; jg start_ip` for clean top-level non-nested `LoopCount` pairs. *(Remaining Phase 8 residuals—full SSA IR/LICM, general linear-scan regalloc, inlining, escape analysis/SoA, arena allocator, and SIMD—stay open in [ROADMAP.md](./ROADMAP.md).)*
  - `python3 FLOW-CODE/scripts/gen-flowc.py` → `1,739,037` B (`196` compiler functions).
  - 3-stage self-hosting fixed-point rebuild: `stage1 = stage2 = stage3 = 1,089,346` B, `cmp` **byte-identical** (SHA-256 `7cb262a4833b9b459459ecf13b606871af0a9df6d70197ea72c229aae65708e1`).
- **Batch 1 Verification (`FLOW-CODE/examples/phase2/58-batch1-complete.flow`, `16,646` B native ELF64):**
  - Exact stdout verified across `#011`, `#033`, `#151`, `#155`, and `#177`; two sequential `150 ms` `sys.run_timeout ["/bin/sleep", "2"] 150` calls finished in `elapsed_ms=304`.
  - Negative tests (`5/5` verified): `bad_fmt_spec` (`invalid format specifier z`), `fmt_str_hex` (`numeric format specifier on string var s`), `take_immut` (`mem.take requires a mutable binding: x`), `stop_val_no_res` (`'stop <value>' requires a loop result binding '-> name'`), and runtime `timeout_zero` (`result.is_err == true`).
  - `examples/phase2/56-fmt-escape-braced.flow`: unchanged & passing.
- **Benchmark Pre-W22 vs Wave 22 (`sh FLOW-CODE/scripts/bench.sh`, exact outputs verified):**

| Workload | Pre-W22 (B) | W22 (B) | Pre-W22 Med (ms) | W22 Med (ms) | W22 Mean (ms) | W22 Compile (ms) | W22 RSS (KiB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `int_sum` | `4,547` | `4,496` (`-51`) | `30.23` | `17.98` | `18.78` | `5.85` | `15,612` |
| `mix_loop` | `4,658` | `4,607` (`-51`) | `25.68` | `26.24` | `27.52` | `11.43` | `15,612` |
| `str_churn` | `4,824` | `4,773` (`-51`) | `75.37` | `76.70` | `76.68` | `7.03` | `15,612` |
| `struct_scan` | `4,794` | `4,743` (`-51`) | `45.13` | `52.46` | `50.08` | `6.25` | `15,612` |
| `list_build` | `5,363` | `5,312` (`-51`) | `16.86` | `16.82` | `19.36` | `12.17` | `15,612` |

- **Full Regression Suite (after installing `FLOW-CODE/bin/flowc`, total `bin/` `1,468,960` B):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `57/57`, Phase 3 `out=27`, `GC 400k` `rc=0 maxrss_kb=14704`, fixed-point byte-identical `1,089,346` B, W^X `8/8 OK`, SHA256SUMS `8/8 OK`).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`69/69`, `GC_LARGE_256K=OK maxrss_kb=15944`, `SUPPORTED_148_CONFORMANCE=OK covered=148/148`, `FEATURE_MATRIX total=221 supported=148 partial=0 deferred=73`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.

### 2026-12-21 — Wave 16: Phase 10.4 Intra-Function Basic-Block Reordering (Phase 10 Complete)

- **Compiler & Rebuild (`compiler_fc/native_x64.flow`):**
  - **Phase 10 Step 10.4 (complete — closes Phase 10):** added `@nb_find_delta`, `@nb_shift_fix_list`, and `@nb_shift_patches_list` plus unflattened native intra-function basic-block reordering under `shield_mode == 1` (`nb_cnt >= 3`). Entry block `0` stays anchored at index `0` (preserving `fn_offsets[fi]` and offline `symmap` accuracy); non-terminated blocks receive explicit 5-byte `jmp rel32` fallthrough trampolines; blocks `1..nb_cnt-1` are permuted via `SplitMix64` linear-probe shuffling; `ip_offsets`, `jmp_fix_pos`, all 10 external/pool/call/fuel fixup lists, and intra-instruction `patches` entries are relocated cleanly before jump patching.
  - `python3 FLOW-CODE/scripts/gen-flowc.py` → `1,595,463` B (`195` compiler functions); `flowc check` → `ok (2329866 bytes bytecode)`.
  - 3-stage self-hosting fixed-point rebuild: stage 1 (`1,039,514` B, `build1=43.85 s`) → stage 2 (`1,039,514` B, `build2=41.76 s`) → stage 3 (`1,039,514` B, `build3=40.93 s`), `cmp` **byte-identical** (SHA-256 `dca9fd43ef1caa362ec85cd1cf2bada371fc67fa04c1af4c7e3e27abe15307f3`).
- **Wave 16 Acceptance Suite (`WAVE16_ACCEPTANCE=ALL_PASS`):**
  - `REPRO=78d1f7ed568c UNIQUE_SEEDS=10/10 EQUIV=OK` (exact stdout `1175 / 595 / 378 / 20` matching `plain` and `--release`).
  - `SYMBOLICATE_OK= 0x00000000004001ee -> classify+0x0000000000000000`.
  - Direct physical block-order proof inside `@classify` (`sz=594` B, `7` `ret` epilogues): **5/5 distinct seeds produced 5 distinct block layouts** (`diffs` `(8,50,110,110,111,8)`, `(50,110,8,50,51,68)`, `(110,50,87,8,111,8)`, `(8,110,110,87,111,8)`, `(8,50,51,110,50,8)`).
  - Full shield sweep across **all 67 existing examples** (`phase1`, `phase2`, `phase3`): `SHIELD_SWEEP tested=67 skipped_neg=0 failed=0 SHIELD_SWEEP_ALL_EXAMPLES=PASS`.
  - `TAMPER=97 FUEL=98 ZERO_LEAK=OK WX=OK EXAMPLES=OK` (zero plaintext secret / user symbol leaks, W^X static clean).
- **Benchmark Wave 15 vs Wave 16 (`sh FLOW-CODE/scripts/bench.sh`, exact outputs identical):**

| Workload | W15 (B) | W16 (B) | W15 Med (ms) | W16 Med (ms) | W16 Mean (ms) | W16 Compile (ms) | W16 RSS (KiB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `int_sum` | `4,349` | `4,349` | `19.39` | `20.18` | `20.19` | `7.61` | `12,764` |
| `mix_loop` | `4,453` | `4,453` | `22.64` | `22.04` | `22.34` | `9.54` | `12,764` |
| `str_churn` | `4,619` | `4,619` | `102.67` | `98.29` | `99.09` | `8.77` | `13,344` |
| `struct_scan` | `4,589` | `4,589` | `60.61` | `56.77` | `56.87` | `8.63` | `12,764` |
| `list_build` | `5,158` | `5,158` | `25.47` | `24.23` | `24.55` | `10.03` | `12,764` |

- **Full Regression Suite (after installing `FLOW-CODE/bin/flowc`, total `bin/` `1,431,078` B):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (`GC 400k`: `maxrss_kb=13928`, fixed-point byte-identical `1,039,514` B).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`68/68`, `GC_LARGE_256K=OK maxrss_kb=14564`, `ANTI_FREEZE_BUDGET=OK`, `WAVE10_HARDENING=OK`, `SUPPORTED_143_CONFORMANCE=OK covered=143/143`, `FEATURE_MATRIX total=221 supported=143 partial=5 deferred=73`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 counts={'parser': 60, 'flowc_bin': 60, 'flpk_bin': 60, 'freestanding': 40} crashes=0 FUZZ_SMOKE=PASS`**.
  - `node FLOW-CODE/examples/phase4/task_counter/bridge.mjs` → **`TASK_COUNTER_IPC_BRIDGE=OK exit=0 summary=total=2 done=1 remaining=1 runaway_exit=98 ui_ticks=11 max_hb_ms=6.3`** (`task_counter_worker` `10,924` B).

### 2026-12-21 — Wave 15: Phase 10.4 Scratch-Register Tie-Breaks / Load-Order Polymorphism & Phase 8.3 Safe DCE / Intra-Block Constant Propagation

- **Compiler & Rebuild (`compiler_fc/native_x64.flow`):**
  - **Phase 10 Step 10.4 (upgrade):** `km_sr = km_val & 3` selects scratch register among `rcx` (`48 31 c8`), `r10` (`4c 31 d0`), `r11` (`4c 31 d8`), and `rdx` (`48 31 d0`), and `km_ord = (km_val >> 2) & 1` alternates load order during `ConstInt` XOR masking under `shield_mode == 1`.
  - **Phase 8 Step 8.3 (upgrade, unshielded builds):** `ph_prev_term` skips dead trailing `ReturnUnit (17)` / `Jump (11)` after unconditional `11` (when `oa != ip + 1`), `16`, and `17`; fallthrough `Jump(ip+1)` emits `0` bytes; `ph_c_known`/`ph_c_val` propagates integer constants into plain `LoadLocal` (`push imm8/imm32`), invalidated at jump targets, branches, and loops while updated across `4-op`, `ConstInt+StoreLocal`, `LoadLocal+StoreLocal`, `StoreLocal+LoadLocal`, and `ok == 3/38`.
  - `python3 FLOW-CODE/scripts/gen-flowc.py` → `1,579,675` B (`192` compiler functions); `flowc check` → `ok (2309235 bytes bytecode)`.
  - 3-stage self-hosting fixed-point rebuild: stage 1 (`1,030,906` B, `build1=42.05 s`) → stage 2 (`1,029,339` B, `build2=43.39 s`) → stage 3 (`1,029,339` B, `build3=42.25 s`), `cmp` **byte-identical** (SHA-256 `405dbd2a4ada092b0d5b38e00d45bee110ec7375cbff9d5ca62b7b5fb84e4fe4`).
- **Wave 15 Acceptance Suite (`WAVE15_ACCEPTANCE=ALL_PASS`):**
  - `SCRATCH_TIEBREAK_REGS={'rcx': True, 'r10': True, 'r11': True, 'rdx': True}` (`objdump`-verified).
  - `POLY15_REPRO=f2cad0c01584 POLY=18221dd4d0a9 TAMPER=97 ZERO_LEAK=OK` (W^X clean, magic constant `777777777777777` absent).
  - `CPROP_DCE_INVAL=OK (10/10 exact, matches --shield)` (copy-then-mutate, loop invalidation, branch invalidation, dead trailing return / `early_ret`).
- **Benchmark Wave 14 vs Wave 15 (`sh FLOW-CODE/scripts/bench.sh`, exact outputs identical):**

| Workload | W14 (B) | W15 (B) | W14 Med (ms) | W15 Med (ms) | W15 Mean (ms) | W15 Compile (ms) | W15 RSS (KiB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `int_sum` | `4,349` | `4,349` | `19.07` | `19.39` | `19.56` | `8.49` | `11,684` |
| `mix_loop` | `4,453` | `4,453` | `21.35` | `22.64` | `22.79` | `9.60` | `11,684` |
| `str_churn` | `4,619` | `4,619` | `97.38` | `102.67` | `105.88` | `10.85` | `13,508` |
| `struct_scan` | `4,589` | `4,589` | `55.78` | `60.61` | `59.69` | `9.96` | `12,212` |
| `list_build` | `5,158` | `5,158` | `23.11` | `25.47` | `26.45` | `10.69` | `11,684` |

- **Full Regression Suite (after installing `FLOW-CODE/bin/flowc`, total `bin/` `1,420,903` B):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (`GC 400k`: `maxrss_kb=14228`, fixed-point byte-identical `1,029,339` B).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`68/68`, `GC_LARGE_256K=OK maxrss_kb=13880`, `ANTI_FREEZE_BUDGET=OK`, `WAVE10_HARDENING=OK`, `SUPPORTED_143_CONFORMANCE=OK covered=143/143`, `FEATURE_MATRIX total=221 supported=143 partial=5 deferred=73`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 counts={'parser': 60, 'flowc_bin': 60, 'flpk_bin': 60, 'freestanding': 40} crashes=0 FUZZ_SMOKE=PASS`**.
  - `node FLOW-CODE/examples/phase4/task_counter/bridge.mjs` → **`TASK_COUNTER_IPC_BRIDGE=OK exit=0 summary=total=2 done=1 remaining=1 runaway_exit=98 ui_ticks=12 max_hb_ms=6.2`** (`task_counter_worker` `10,924` B).

### 2026-12-21 — Wave 14: Phase 10.5 Seed-Derived Opaque Predicates & Phase 8.3 Constant Folding / Compact `push`

- **Compiler & Rebuild (`compiler_fc/native_x64.flow`):**
  - **Phase 10 Step 10.5 (complete):** prepended a 66-byte seed-derived zero-overflow opaque predicate over the live `state_slot` (`((s % m) * ((s % m) ± 1)) % 2 == 0 / != 0`, `m ∈ {3,5,7,9,11,13,15,17}`, polarity & sign chosen per block via `SplitMix64`) to every flattened `@shield` micro-VM basic block, branching on the mathematically unreachable edge to a single unused opcode byte `ve_trap` (`255 → sys_exit_group(97)`) at `vm_trap_off = vm_disp_off + vb_cnt * 20 + 1`.
  - **Phase 8 Step 8.3 (expanded, unshielded builds):** added jump-target-guarded `3-op` constant folding (`ConstInt + ConstInt + Add/Sub` on `i32` bounds, `Mul` on `±1073741823`, full `i64` comparisons `Eq..Ge`), `2-op` `ConstInt + Neg` folding (excl. `i64_min`), `LoadLocal(x); StoreLocal(x)` self-assignment elimination (0 B), `StoreLocal(x); LoadLocal(x)` fusion (`mov rax, [rsp]; mov [rbp+disp], rax`, 11 B vs 21 B), and compact `push imm8`/`imm32` (`6a`/`68`) for unshielded `ConstInt`.
  - `python3 FLOW-CODE/scripts/gen-flowc.py` → `1,570,928` B (`192` compiler functions).
  - Self-hosting fixed-point rebuild: stage 1 (`1,274,027` B, `build1=46.96 s`) → stage 2 (`1,027,677` B, **`-246,350` B / `-19.3%`**, `build2=39.78 s`) → stage 3 (`1,027,677` B, `build3=44.07 s`), `cmp` **byte-identical** (SHA-256 `d4bc861fdd0fd98fee2dd56314d9ceafa476051f7de9a494c963e497995467b9`).
- **Wave 14 Acceptance Suite (ALL PASS):**
  - Opaque-predicate equivalence across `plain`, Wave 13 flattened VM, and **10 distinct seeds** (`10/10` unique SHA-256 hashes, exact stdout `1,282,330`); repro fixed seed byte-identical (`b9504c19197e`).
  - Size confirming opaque predicate + trap emission: `plain=3,455 B`, `w13_flat=6,830 B`, `w14_opq=8,285 B` (**`+1,455 B`** vs Wave 13 flattened VM).
  - Tamper flip (`data[-10]`): exit **`97`** zero stderr; `FLOW_MAX_STEPS=5000`: exit **`98`**; `@turbo` + `@shield`: exit **`0`**; W^X clean.
  - Constant folding / self-assign / `StoreLocal+LoadLocal` / enum / `push imm8/imm32`: **`23/23`** exact values matching `--shield`, plus `3/3` overflow traps preserved (`9223372036854775807+1`, `3037000500*3037000500`, `0-i64_min` all exit `1` with `runtime error: integer overflow`).
- **Benchmark Wave 13 vs Wave 14 (`sh FLOW-CODE/scripts/bench.sh`, outputs identical):**

| Workload | W13 (B) | W14 (B) | Size Δ | W13 Med (ms) | W14 Med (ms) | Med Δ vs W13 | Med Δ vs Pre-W13 | W14 Compile (ms) | W14 RSS (KiB) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `int_sum` | `4,355` | `4,349` | `-6` | `22.38` | **`19.07`** | `-14.8%` | **`-50.2%` (`2.01×`)** | `7.73` | `12,664` |
| `mix_loop` | `4,464` | `4,453` | `-11` | `30.21` | **`21.35`** | `-29.3%` | **`-27.1%`** | `8.70` | `12,664` |
| `str_churn` | `4,628` | `4,619` | `-9` | `104.63` | **`97.38`** | `-6.9%` | **`-12.9%`** | `8.72` | `13,280` |
| `struct_scan` | `4,600` | `4,589` | `-11` | `58.87` | **`55.78`** | `-5.2%` | **`-6.8%`** | `8.52` | `12,664` |
| `list_build` | `5,164` | `5,158` | `-6` | `24.67` | **`23.11`** | `-6.3%` | `-0.6%` | `9.81` | `12,664` |

- **Full Regression Suite (after installing `FLOW-CODE/bin/flowc`, total `bin/` `1,419,241` B):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (`GC 400k`: `maxrss_kb=13484`, fixed-point byte-identical `1,027,677` B).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`68/68`, `GC_LARGE_256K=OK maxrss_kb=12860`, `ANTI_FREEZE_BUDGET=OK`, `WAVE10_HARDENING=OK`, `143/143` Supported).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `node FLOW-CODE/examples/phase4/task_counter/bridge.mjs` → **`TASK_COUNTER_IPC_BRIDGE=OK exit=0 summary=total=2 done=1 remaining=1 runaway_exit=98 ui_ticks=12 max_hb_ms=5.5`** (`task_counter_worker` `10,945` B).

### 2026-12-21 — Wave 13: Phase 10.5 State-Machine CFG Flattening & Phase 8.3 Safe Peephole Optimizer

- **Compiler & Rebuild (`compiler_fc/native_x64.flow`):**
  - **Phase 10 Step 10.5 (CFG flattening):** inside pure-compute `@shield` micro-VM functions with `>= 2` basic blocks and `lc <= 63`, emits basic blocks in per-seed shuffled order (`vb_order`), assigns unique per-seed 64-bit state tokens (`SplitMix64`), rewrites block terminators to transition via `state_slot` to a single linear-probe dispatcher table (`20 B/block + VM_RET_UNIT` fallback). Single-block functions continue using the unflattened ARX micro-VM path. *(Seed-derived opaque predicates were not added.)*
  - **Phase 8 Step 8.3 (safe pre-emission peephole, unshielded builds):** jump-target-guarded `4-op` (`LoadLocal + ConstInt/LoadLocal + Add/Sub/Mul + StoreLocal`) and `2-op` (`ConstInt + StoreLocal`, `LoadLocal + StoreLocal`, algebraic identities `x+0`/`x-0`/`x*1`, `*2` → `add rax, rax; jo rt_overflow`, `imm8`/`imm32` `add`/`sub`, mem-ALU `add`/`sub`/`imul [rbp+disp]`) preserving all signed overflow traps (`jo rt_overflow`).
  - `python3 FLOW-CODE/scripts/gen-flowc.py` → `1,545,938` B (`192` compiler functions).
  - Self-hosting fixed-point rebuild: unoptimized stage 1 (`1,288,979` B) → self-optimized stage 2 (`1,265,938` B, **`-23,041` B**) → stage 3 (`1,265,938` B, `build3=44.08 s`), `cmp` **byte-identical** (SHA-256 `d07fd100c96b3da0530bad4259bc32e3f30058850aa18329a8b4d7c209027b7d`).
- **Wave 13 Acceptance Suite (ALL PASS):**
  - CFG flattening equivalence (`plain == w12_vm == w13_flat_a1 == w13_flat_a2 == w13_flat_b`): `1,45,45,-401,330` (incl. `loop n`, `stop`, `loop cond`, `and`/`or`, negative div/rem, single-block fallback).
  - Nested `loop` + `stop` + `next` inside `@shield` CFG flattening: exact match (`282`).
  - Reproducibility & polymorphism: fixed seed byte-identical (`4414a9fdf722`), distinct seed diverges (`ea55477876b6`).
  - Size delta confirming dispatcher emission: `plain=3,881 B`, `w12_vm=6,225 B`, `w13_flat_vm=7,203 B` (**`+978 B`** vs non-flattened Wave 12 VM).
  - Tamper flip (`data[-10]`): exit **`97`**, zero stderr; `FLOW_MAX_STEPS=5000`: exit **`98`**; `@turbo` + `@shield`: exit **`0`** (`50000`); `div 0` inside `@shield`: exit `1`; W^X clean (no `RWE`).
  - Peephole correctness: `18/18` exact values matching `--shield`, plus `12/12` signed `imm8`/`imm32` boundary values (`-128`, `127`, `-129`, `128`, `-2147483648`, `2147483647`).
  - Overflow safety: `6/6` traps preserved (`i64_max+1`, `i64_max*2`, `i64_min-1`, `i64_min+(-1)`, `i64_max+b`, `i64_max*b` all exit `1` with `runtime error: integer overflow`).
- **Benchmark Pre-Wave-13 vs Post-Wave-13 (`sh FLOW-CODE/scripts/bench.sh`, outputs identical):**

| Workload | Pre-W13 (B) | W13 (B) | Size Δ | Pre-W13 Med (ms) | W13 Med (ms) | Med Δ | W13 Mean (ms) | W13 RSS (KiB) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `int_sum` | `4,395` | `4,355` | `-40` | `38.32` | **`22.38`** | **`-41.6%` (`1.71×`)** | `22.23` | `11,740` |
| `mix_loop` | `4,495` | `4,464` | `-31` | `29.29` | `30.21` | `+3.1%` | `30.99` | `11,740` |
| `str_churn` | `4,653` | `4,628` | `-25` | `111.75` | `104.63` | `-6.4%` | `103.73` | `13,824` |
| `struct_scan` | `4,649` | `4,600` | `-49` | `59.84` | `58.87` | `-1.6%` | `59.62` | `12,140` |
| `list_build` | `5,187` | `5,164` | `-23` | `23.25` | `24.67` | `+6.1%` | `24.72` | `11,740` |

- **Full Regression Suite (after installing `FLOW-CODE/bin/flowc`, total `bin/` `1,657,502` B):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (`GC 400k`: `maxrss_kb=12292`, fixed-point byte-identical `1,265,938` B).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`68/68`, `GC_LARGE_256K=OK maxrss_kb=13708`, `ANTI_FREEZE_BUDGET=OK`, `WAVE10_HARDENING=OK`, `143/143` Supported).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `node FLOW-CODE/examples/phase4/task_counter/bridge.mjs` → **`TASK_COUNTER_IPC_BRIDGE=OK exit=0 summary=total=2 done=1 remaining=1 runaway_exit=98 ui_ticks=12 max_hb_ms=6.7`**.

### 2026-12-21 — Wave 12: Phase 10 Step 10.5 Selective `@shield` Micro-VM

- **Compiler & Rebuild:** `compiler_fc/main.flow` (`@shield` standalone attribute + backward-compatible `"__flow_shield__"` local-name metadata) + `compiler_fc/native_x64.flow` (`@emit_rt_shield_vm` `1,623` B, 29 logical opcodes `0..28` mapped per seed into `0..255` via `SplitMix64`, per-function 4-round ARX bytecode encryption, selective pure-compute eligibility check with native fallback for I/O/strings/structs/calls, batched Phase 9 fuel decrement with `@turbo` bypass, zero-bloat conditional emission).
  - `python3 FLOW-CODE/scripts/gen-flowc.py` → `1,488,750` B (`192` compiler functions).
  - Double fixed-point rebuild: `build1=38.83 s`, `build2=33.19 s`, `cmp` **byte-identical** (`1,262,542` B, SHA-256 `ae0f86d420df139e7ba8e10f0a23ddef2e7d62f42c010a1509037c8f3d7f0af7`).
- **Dedicated `@shield` Micro-VM Acceptance Suite:**
  - Selective emission: `_rt_shield_vm` signature present in `@shield` builds (`b_a1`, `b_fuel`) and **absent** in non-`@shield` builds (`b_plain`, `b_no_vm`).
  - Equivalence across `plain`, `--release`, `shield_no_vm`, `seed A1`, `seed A2`, and `seed B` (incl. `loop n`, `loop n` + `stop`, `loop cond`, `if/else`, signed `+ - * / %`, unary `-`, comparisons, `and`/`or`, negative div/rem, and native fallback `@fallback_io`).
  - Reproducibility & polymorphism: fixed seed byte-identical (`077dd6f13185`), distinct seeds diverge (`69f2d1a17554`).
  - Phase 9 fuel & `@turbo` inside micro-VM: `FLOW_MAX_STEPS=5000` exited **`98`** (`cpu fuel budget exceeded`); `@turbo` + `@shield` completed cleanly (`50000`, exit `0`).
  - Error & tamper handling: `div 0` inside micro-VM exited `1`; 1-byte flip inside encrypted VM bytecode at end of `LOAD R E` exited **`97`** with zero stderr; W^X static check passed (0 `RWE`, no dynamic section); 0 plaintext secret string / user symbol leaks; `flow_debug symbolicate` resolved `0x00000000004001ee -> early_stop+0x0000000000000000`.
  - **Size & cold-start/compute median (`5` runs):** `plain=5,836 B (0.89 ms)`, `--release=5,836 B (0.87 ms)`, `--shield` (no VM)=`7,360 B (0.92 ms)`, `--shield` (with micro-VM)=`8,357 B (1.36 ms)`, net VM delta **`+997 B`**.
- **Full Regression Suite (after installing `FLOW-CODE/bin/flowc`, total `bin/` `1,654,106` B):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (`GC 400k`: `maxrss_kb=13752`, fixed-point byte-identical `1,262,542` B).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`68/68`, `GC_LARGE_256K=OK maxrss_kb=14172`, `ANTI_FREEZE_BUDGET=OK`, `WAVE10_HARDENING=OK`, `143/143` Supported).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `node FLOW-CODE/examples/phase4/task_counter/bridge.mjs` → **`TASK_COUNTER_IPC_BRIDGE=OK exit=0 summary=total=2 done=1 remaining=1 runaway_exit=98 ui_ticks=12 max_hb_ms=6.8`**.

### 2026-12-21 — Post-Cleanup 8-Binary Standalone Toolchain Verification

- **Toolchain (`bin/`, total `1,560,686` B):** `flow`, `flowc`, `flow_fmt`, `flow_test`, `flow_debug`, `flow_lsp`, `flow_pkg`, `flow_freestanding` (checksums in [RELEASE_MANIFEST.md](./RELEASE_MANIFEST.md)).
- **Command:** `sh FLOW-CODE/scripts/verify.sh`
  - **Result:** **`12/12` PASS**
  - `[1/12]` `SHA256SUMS`: `8/8 OK`
  - `[2/12]` Static W^X ELF64 headers (no `RWE`, no dynamic section): `8/8 OK`
  - `[3/12]` Fixed-point `flowc` self-rebuild: byte-identical (`1,084,772` B)
  - `[4/12]` Unified `flow` CLI subcommands: `OK`
  - `[5/12]` Phase 1 compile+run sweep: `11/11 OK`
  - `[6/12]` Phase 2 compile+run sweep (incl. `50-module-import-alias`): `49/49 OK`
  - `[7/12]` Phase 3 enum/match (`01-enum-match.flow`): `OK` (`out=27`)
  - `[8/12]` Conservative Mark-Sweep GC (`400k` small churn): `rc=0`, `maxrss_kb=12692`
  - `[9/12]` `flow fmt --check` (`11/11`) + `flow test --json`: `OK`
  - `[10/12]` `flow debug` VM parity + `flow lsp` JSON-RPC stdio: `OK`
  - `[11/12]` `flow freestanding` Multiboot2 ELF64 (`4,541` B, `0` syscall bytes, rejects `use fs`): `OK`
  - `[12/12]` `flow pkg` `FLPK` v1 deterministic pack/inspect/verify/unpack + tamper rejection: `OK`
- **Command:** `python3 FLOW-CODE/scripts/conformance.py`
  - **Result:** **`FLOWCODE_CONFORMANCE=PASS`**
  - `EXAMPLES_TOTAL=61 RC_STDOUT_OK=61 MSG_EXACT=61 RAW_EXACT=57`
  - `DEBUG_VM_PARITY=OK lines=15 extra_suites=6 interactive_bt_locals=OK`
  - `LSP_STDIO=OK BOOT_KERNEL_BYTES=4541 IO_PROBE_ELF_BYTES=4497 IO_PROBE_FLAT_BYTES=401`
  - `FLOW_PKG_FLPK_V1=OK bytes=2715`
  - `GC_LARGE_256K=OK maxrss_kb=12304`
  - `SUPPORTED_138_CONFORMANCE=OK covered=138/138`
  - `FEATURE_MATRIX total=221 supported=138 partial=5 deferred=78`

### 2026-12-21 — Data-Processing Research: Monolithic vs Parallel (4 Workers)

- **Environment:** `Linux 4.19.0-gvisor x86_64`, `4` vCPU (`1` thread/core), median of `3` runs, outputs verified identical (`match=1` / `True`) before timing.
- **S1–S5 micro-benchmarks (`gcc -O2 -pthread`):**

| Scenario | Monolithic | Parallel (4 workers) | Speedup | Winner |
|---|---:|---:|---:|---|
| S1 — Tiny CPU (`1,000` light iterations) | `0.0021 ms` | `0.5749 ms` | `0.00×` (~274× slower) | Monolithic |
| S2 — Heavy CPU independent (`4M × 10` hashes) | `89.03 ms` | `36.01 ms` | `2.47×` | Parallel |
| S3 — Memory streaming (`40M` uint32 / ~160 MB) | `10.57 ms` | `8.89 ms` | `1.19×` | Near tie (RAM-bound) |
| S4 — Shared mutex contention (`1M` locked updates) | `0.93 ms` | `22.88 ms` | `0.04×` (~24.6× slower) | Monolithic |
| S5 — Simulated I/O wait (`8 × 40 ms` latency) | `323.52 ms` | `81.22 ms` | `3.98×` | Parallel |

- **S6 native FlowCode binary (`./bin/flowc --native`, `32,588` B static W^X ELF64, `4 × 2M`-step mixing loops, output `2517996858117556887`, `match=True`):**
  - `FC_4X_SEQ_MONO`: `311.56 ms`
  - `FC_4X_PAR_WORKERS` (4 independent FlowCode processes, zero shared locks): `89.57 ms` (**`3.48×` faster**)

### 2026-12-21 — Data-Layout Research: Contiguous Array vs Pointer/List & SoA vs AoS

- **Environment:** `Linux 4.19.0-gvisor x86_64`, `gcc -O2`, `N = 2,000,000` elements, `REPS = 5` passes, median of `3` runs, identical sums verified (`match=1`, `STRUCT_MATCH=1`).

| Layout | Memory Footprint | Median Time | Relative Cost |
|---|---:|---:|---:|
| Contiguous packed array (`u64[]`) | `15 MB` | `6.82 ms` | `1.00×` (baseline) |
| Sequential linked list (`{u64, *next}`) | `30 MB` | `13.96 ms` | `2.05×` slower |
| Shuffled pointer-chasing list (fragmented heap) | `30 MB` | `1,528.11 ms` | `223.98×` slower |
| SoA hot-field scan (`score[]`) | `15 MB` | `3.69 ms` | `1.00×` (baseline) |
| AoS hot-field scan (`64 B` struct array) | `122 MB` | `23.93 ms` | `6.49×` slower |

### 2026-12-21 — Roadmap Batch: `#178` (`sys.exit`), `#179` (`sys.monotonic_ms`), Phase 6.1, Phase 8.1

- **Toolchain (`bin/`, total `1,563,047` B):**
  - `flowc` rebuilt via double fixed-point self-hosting (`cmp` byte-identical): `1,087,211` B, SHA-256 `aa1190e5e85d4e3a8ba526646b03fe67d72242a7d1f52e35fed832f937b4b48e`.
  - `flow` rebuilt with `bin/flowc` to propagate exact child exit codes via `sys.exit`: `39,781` B, SHA-256 `f99951fa8bf03bc406ffa094be74742b89dafd234b15e23ebd2316de4d273343`.
- **Phase 6 Step 6.1 — Header Check:**
  - `gcc -std=c11 -fsyntax-only -Wall -Wextra -Wpedantic FLOW-CODE/doc/ffi-c/flowcode_ffi.h` → exit `0` (`FLOW_STATUS_UNSUPPORTED_CAP = -101` added).
- **Phase 6 Step 6.3 (partial C-side check):**
  - `gcc -std=c11 -Wall -Wextra -Wpedantic -Werror -fsanitize=address,undefined` against `FLOW-CODE/examples/ffi-c/flow_math.c` (`OK`, `NULL_OUTPUT`, `DOMAIN_ERROR`) → `FFI_C_ASAN_UBSAN_OK` (Rust `host.rs` and Valgrind not installed in this container).
- **Command:** `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh`
  - **Result:** **`12/12` PASS** (Phase 2 `50/50` including `51-sys-monotonic.flow`, `GC small churn 400k`: `maxrss_kb=12736`, fixed-point rebuild byte-identical).
- **Command:** `python3 FLOW-CODE/scripts/conformance.py`
  - **Result:** **`FLOWCODE_CONFORMANCE=PASS`**
  - `EXAMPLES_TOTAL=62 RC_STDOUT_OK=62 MSG_EXACT=0 RAW_EXACT=0 ARCHIVE_DIFF=False`
  - `DEBUG_VM_PARITY=OK lines=15 extra_suites=6 interactive_bt_locals=OK`
  - `LSP_STDIO=OK BOOT_KERNEL_BYTES=4541 IO_PROBE_ELF_BYTES=4497 IO_PROBE_FLAT_BYTES=401`
  - `FLOW_PKG_FLPK_V1=OK bytes=2715`
  - `GC_LARGE_256K=OK maxrss_kb=14072`
  - `SUPPORTED_140_CONFORMANCE=OK covered=140/140` (includes live `mono179` and `exit178` assertions)
  - `FEATURE_MATRIX total=221 supported=140 partial=5 deferred=76`
- **Phase 8 Step 8.1 — Native Benchmark Baseline (`sh FLOW-CODE/scripts/bench.sh`, 5 runs):**

| Workload | Compile (ms) | Binary (B) | Median (ms) | Mean (ms) | Peak RSS (KiB) | Verified stdout |
|---|---:|---:|---:|---:|---:|---|
| `int_sum` | `47.66` | `32,347` | `37.37` | `37.88` | `11,140` | `12500002500000` |
| `mix_loop` | `60.77` | `32,447` | `28.68` | `28.71` | `11,140` | `-2960081089534895615` |
| `str_churn` | `69.91` | `32,458` | `104.40` | `105.74` | `13,548` | `item_199999` |
| `struct_scan` | `62.25` | `32,601` | `61.13` | `60.51` | `11,596` | `249999500000` |
| `list_build` | `64.49` | `32,577` | `24.50` | `24.11` | `11,140` | `100000` |

- **Environment blockers (honest note):** `qemu-system-x86_64`, `nasm`, and `rustc`/`cargo` are not installed in this container, so Phase 7D.4 live QEMU boot, Phase 6.2 `wasm32` build, and Phase 6.3 `host.rs` harness cannot execute here.

### 2026-12-21 — Multi-Phase Execution Wave (Phase 7D.4 QEMU Boot, Phase 6.2 WASM, Phase 6.3 FFI, Phase 4.2–4.3 IPC Bridge)

- **User-space host tools installed (`/home/appuser/.local/bin/`):** `qemu-system-x86_64 7.2.22`, `nasm 2.16.01`, `rustc 1.100.1`, `cargo 1.100.1` (`wasm32-unknown-unknown`).
- **Phase 7D Step 7D.4 — Live QEMU Bare-Metal Boot:**
  - Added PVH `PT_NOTE` (`XEN_ELFNOTE_PHYS32_ENTRY = 18`, `"Xen\0"`, entry `0x100018`) to `compiler_fc/flow_freestanding.flow`; rebuilt `bin/flow_freestanding` (`53,785` B, SHA-256 `d6b180ad032887aa1f0ade34bdbcb1a42628e3914809aed1a1500f209bf16fea`; total `bin/` = `1,563,625` B).
  - Command: `./FLOW-CODE/bin/flow freestanding FLOW-CODE/examples/kernel/boot.flow /tmp/kernel.elf && timeout 3 qemu-system-x86_64 -kernel /tmp/kernel.elf -serial stdio -display none -no-reboot -m 64M`
  - **Result:** Multiboot2 ELF64 `4,541` B (`0` syscall bytes, magic `0xE85250D6` intact at segment offset `0`), booted cleanly under QEMU `7.2.22` and printed exact **`FloworkOS`** on `COM1 (0x3F8)` before remaining halted (`cli; hlt`).
- **Phase 6 Step 6.2 — WebAssembly Sandbox (`examples/wasm/`):**
  - Updated `examples/wasm/Cargo.toml` path to `../../archive/bootstrap-rust-stage0`.
  - `cargo build --manifest-path FLOW-CODE/examples/wasm/Cargo.toml --target wasm32-unknown-unknown --release` → succeeded in `13.57s`.
  - `node FLOW-CODE/examples/wasm/run.mjs` → **`WASM bridge OK`** (`ABI v1`, `stdout="Hello from WASM: 42\n"`, `sandbox_denied="CapabilityDenied: OS/host capabilities are disabled in WebAssembly sandbox"`, status `5`).
  - Metrics: raw **`1,114,055` B**, gzip (`level 9`) **`322,863` B**, cold `WebAssembly.Module` + `Instance` latency **`4.91 ms`**.
  - Added browser demo page: `FLOW-CODE/examples/wasm/index.html`.
- **Phase 6 Step 6.3 — C FFI Host Harness & ASan/UBSan (`examples/ffi-c/`):**
  - `bash FLOW-CODE/examples/ffi-c/run.sh` → **`3 passed; 0 failed`**, demo output `9`.
  - Standalone C11 `-Wall -Wextra -Wpedantic -Werror -fsanitize=address,undefined` on `flow_math.c` (`0`, `81`, `NULL`, `-0.001`, `NAN`, `-INFINITY`, `+INFINITY`) → **`FFI_C_ASAN_UBSAN_ALL_CASES_OK`**.
- **Phase 4 Steps 4.2–4.3 — `task_counter` Bidirectional NDJSON IPC Bridge (`examples/phase4/task_counter/`):**
  - Compiled `worker.flow` (`36,024` B static native ELF64) and ran `node FLOW-CODE/examples/phase4/task_counter/bridge.mjs`.
  - **Result:** **`TASK_COUNTER_IPC_BRIDGE=OK exit=0 summary=total=2 done=1 remaining=1`** (verified `init`, `add_task`, `complete_task`, `invalid_json`, `unknown_event`, `cancel`, and clean `shutdown` with zero orphan processes).

### 2026-12-21 — Wave 3 (`#176` `sys.cwd`, Phase 5.1 Default-Deny `.flowc` Caps, Phase 5.3 Fuzz Smoke)

- **Toolchain (`bin/`, total `1,568,496` B, `SHA256SUMS` `8/8 OK`):**
  - `flowc` rebuilt via double fixed-point self-hosting (`cmp` byte-identical): `1,090,462` B, SHA-256 `ad50fcb6d79714cdda77b41f9ae9bc6f37fb59384318915df870031a3bf64921`.
  - `flow_pkg` rebuilt with default-deny `.flowc` header capability check in `@cmd_pack`: `60,527` B, SHA-256 `8ad2cc3ec5001f8cfa5ceb3ecc35b2de39f2c484108d3135fab5f18dcc2e3afd`.
- **Phase 5 Step 5.1 — Default-Deny `.flowc` Capability Gate:**
  - Verified `main.flowc` (`sys.now` + `io.show`, `caps=40`) is rejected under `--caps 0` and `--caps 32`, and accepted under `--caps 40` (`DEFAULT_DENY_CAP_GATE=OK`).
- **Command:** `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh`
  - **Result:** **`12/12` PASS** (Phase 2 `51/51` including `52-sys-cwd.flow`, `GC small churn 400k`: `maxrss_kb=13928`, fixed-point rebuild byte-identical `1,090,462` B).
- **Command:** `python3 FLOW-CODE/scripts/conformance.py`
  - **Result:** **`FLOWCODE_CONFORMANCE=PASS`**
  - `EXAMPLES_TOTAL=63 RC_STDOUT_OK=63 MSG_EXACT=0 RAW_EXACT=0 ARCHIVE_DIFF=False`
  - `DEBUG_VM_PARITY=OK lines=15 extra_suites=6 interactive_bt_locals=OK`
  - `LSP_STDIO=OK BOOT_KERNEL_BYTES=4541 IO_PROBE_ELF_BYTES=4497 IO_PROBE_FLAT_BYTES=401`
  - `FLOW_PKG_FLPK_V1=OK bytes=13141`
  - `GC_LARGE_256K=OK maxrss_kb=12872`
  - `SUPPORTED_141_CONFORMANCE=OK covered=141/141`
  - `FEATURE_MATRIX total=221 supported=141 partial=5 deferred=75`
- **Command:** `python3 FLOW-CODE/scripts/fuzz_smoke.py`
  - **Result:** **`FUZZ_SMOKE total=220 counts={'parser': 60, 'flowc_bin': 60, 'flpk_bin': 60, 'freestanding': 40} crashes=0 FUZZ_SMOKE=PASS`**

### 2026-12-21 — Wave 4 (`flow_pkg` SHA-256 + Verify/Unpack Cap Gate, Phase 7D.5 Layer 1 64-bit IDT QEMU, `#175` Read-Only `sys.env`)

- **Toolchain (`bin/`, total `1,588,954` B, `SHA256SUMS` `8/8 OK`):**
  - `flowc`: `1,096,435` B, SHA-256 `b2c762db74696a1a654500d9eb664ab47ae0508742b421e7356b86a372b80a4d` (double fixed-point rebuild `cmp` byte-identical; `compiler_fc/flowc.flow` `1,322,656` B).
  - `flow_pkg`: `70,232` B, SHA-256 `af1ad3a40eaa60b214b01d5d67ffd67aa6cdbff97e36d5aeb2585cb0903854a6`.
  - `flow_freestanding`: `58,565` B, SHA-256 `38e387d03036141026e8e0c2bd14305aae43d2db43808258f1b226ff7f5a531e`.
- **Phase 5 Step 5.1 & 5.5 CLI (`flow_pkg`):**
  - Pure-FlowCode FIPS 180-4 `SHA-256` matched `hashlib.sha256` across `""`, `"abc"`, 56-byte NIST vector, and `bin/flow_pkg` (`60 KB` baseline); `flow_pkg inspect` prints exact `sha256:` while preserving `FLPK v1` (`13,141` B).
  - Forged valid-checksum `FLPK` (`caps=0` containing `caps=40` `.flowc`) rejected by `verify`, `inspect`, AND `unpack` (`LOAD_AND_VERIFY_CAP_GATE=OK`).
- **Phase 7D.5 Layer 1 — Live QEMU 64-bit IDT & ISR (`examples/kernel/idt_test.flow`):**
  - Built `4,764` B Multiboot2 + PVH ELF64 (`boot.flow` unchanged at `4,541` B, `0` syscall bytes).
  - Booted live under `qemu-system-x86_64 7.2.22 -kernel` → printed exact **`FloworkOS`**, **`IDT_OK`** (from vector 3 `#BP` ISR before `iretq`), and **`AFTER_IRETQ`** on `COM1 (0x3F8)` (`QEMU_RC=124`).
- **`#175` Read-Only `sys.env(name:string) -> option<string>`:**
  - Gated behind `BIT_ENV = 128` (`53-sys-env.flow` header `caps=136`). Verified direct native execution reads `FLOW_CONF_KEY=val_ok` and returns `None` for missing keys; `flow run` confirms `sys.run` environment isolation (`MISS`).
- **Command:** `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh`
  - **Result:** **`12/12` PASS** (Phase 2 `52/52` including `53-sys-env.flow`, `GC small churn 400k`: `maxrss_kb=13420`, fixed-point byte-identical `1,096,435` B).
- **Command:** `python3 FLOW-CODE/scripts/conformance.py`
  - **Result:** **`FLOWCODE_CONFORMANCE=PASS`**
  - `EXAMPLES_TOTAL=64 RC_STDOUT_OK=64 MSG_EXACT=0 RAW_EXACT=0 ARCHIVE_DIFF=False`
  - `DEBUG_VM_PARITY=OK lines=15 extra_suites=6 interactive_bt_locals=OK`
  - `LSP_STDIO=OK BOOT_KERNEL_BYTES=4541 IO_PROBE_ELF_BYTES=4497 IO_PROBE_FLAT_BYTES=401`
  - `FLOW_PKG_FLPK_V1=OK bytes=13141`
  - `GC_LARGE_256K=OK maxrss_kb=13856`
  - `SUPPORTED_141_CONFORMANCE=OK covered=141/141`
  - `FEATURE_MATRIX total=221 supported=141 partial=6 deferred=74`
- **Command:** `python3 FLOW-CODE/scripts/fuzz_smoke.py`
  - **Result:** **`FUZZ_SMOKE total=220 counts={'parser': 60, 'flowc_bin': 60, 'flpk_bin': 60, 'freestanding': 40} crashes=0 FUZZ_SMOKE=PASS`**

### 2026-12-21 — Wave 5 with Full Adversarial QC (`FLPK` v2 SHA-256 Trailer, Phase 7D.5 Layer 2 Bitmap PMM QEMU)

- **Toolchain (`bin/`, total `1,598,284` B, `SHA256SUMS` `8/8 OK`):**
  - `flow_pkg`: `72,761` B, SHA-256 `c0868580368d4b57dce050c60bef99411bdccd88ca1609b8929efd116242cb60`.
  - `flow_freestanding`: `65,366` B, SHA-256 `2de8abcbbfdc3220d60770d3903484006ef9fd77a0cf0ff3cf68ae64fd14bd64`.
- **Phase 5 Step 5.5 (Complete) — `FLPK` v2 Embedded SHA-256 + Crypto-Agile Signature Slot:**
  - `task_counter` packed deterministically as `FLPK` v2: **`13,185` B** (`+44` B vs v1 `13,141` B: `hash_alg_id=1`, `digest_len=32`, 32-byte FIPS 180-4 `SHA-256`, `sig_alg_id=0`, `key_id_len=0`, `sig_len=0`).
  - Adversarial QC (**8/8 PASS**): `V2_DETERMINISTIC=OK`, `V2_INSPECT_VERIFY_UNPACK=OK`, `QC_FLIP_PAYLOAD=REJECTED_OK`, `QC_FORGED_FNV_BAD_SHA256=REJECTED_OK` (recomputed valid FNV-1a64 still rejected by SHA-256), `QC_BAD_HASH_ALG=REJECTED_OK`, `QC_UNSUPPORTED_SIG_ALG=REJECTED_OK`, `QC_NONZERO_UNSIGNED_SIGLEN=REJECTED_OK`, `QC_LEGACY_V1_COMPAT=OK`, `QC_V2_CAP_FORGERY=REJECTED_OK`, `QC_TRUNCATED_V2=REJECTED_OK`.
- **Phase 7D.5 Layer 2 (Complete) — Live QEMU Bitmap Physical Page Allocator (`examples/kernel/pmm_test.flow`):**
  - Built `5,100` B Multiboot2 + PVH ELF64 (`boot.flow` unchanged `4,541` B, `0` syscall bytes in both).
  - Booted live under `qemu-system-x86_64 7.2.22 -kernel` → printed exact **`FloworkOS`**, **`IDT_OK`**, **`PMM_OK`** (alloc, free, reuse, double-free reject, unaligned & OOB reject), and **`KERNEL_L2_OK`** on `COM1 (0x3F8)` (`QEMU_RC=124`).
- **Command:** `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh`
  - **Result:** **`12/12` PASS** (W^X static 8/8, fixed-point `1,096,435` B byte-identical, Phase 1 `11/11`, Phase 2 `52/52`, GC `400k` `maxrss_kb=13412`).
- **Command:** `python3 FLOW-CODE/scripts/conformance.py`
  - **Result:** **`FLOWCODE_CONFORMANCE=PASS`** (`64/64`, `FLOW_PKG_FLPK_V1=OK bytes=13185`, `GC_LARGE_256K=OK maxrss_kb=12312`, `141/141` Supported, `FEATURE_MATRIX total=221 supported=141 partial=6 deferred=74`).
- **Command:** `python3 FLOW-CODE/scripts/fuzz_smoke.py`
  - **Result:** **`FUZZ_SMOKE total=220 counts={'parser': 60, 'flowc_bin': 60, 'flpk_bin': 60, 'freestanding': 40} crashes=0 FUZZ_SMOKE=PASS`**

### 2026-12-21 — Wave 6 (Phase 7D.5 Layers 3–5 Live QEMU: Paging, Scheduler, Capability Syscalls + Self-Hosting RSS Finding)

- **Toolchain (`bin/`, total `1,616,923` B, `SHA256SUMS` `8/8 OK`):**
  - `flow_freestanding`: `84,005` B, SHA-256 `23fd2bb3aad868785e97065e2d96dcce2ca953610d76c660e949be3eba0996fe`.
- **Phase 7D.5 Layers 3–5 (Complete Selftest Stack) — Live QEMU (`examples/kernel/kcap_test.flow`):**
  - Built `boot.flow` (`4,541` B, `0` syscall bytes), `sched_test.flow` (`5,757` B, `0` syscall bytes), and `kcap_test.flow` (`6,032` B, `0` syscall bytes).
  - Live `qemu-system-x86_64 7.2.22 -kernel` boot (`boot.flow`): exact **`FloworkOS`**.
  - Live `qemu-system-x86_64 7.2.22 -kernel` boot (`sched_test.flow`): exact **`FloworkOS`**, **`IDT_OK`**, **`PMM_OK`**, **`PAGING_OK`**, **`SCHED_OK`**, **`KERNEL_L4_OK`**.
  - Live `qemu-system-x86_64 7.2.22 -kernel` boot (`kcap_test.flow`): exact **`FloworkOS`**, **`IDT_OK`**, **`PMM_OK`**, **`PAGING_OK`**, **`SCHED_OK`**, **`KCAP_OK`** (default-deny syscall dispatcher returns `-101` on denied/unknown caps), **`KERNEL_L5_OK`** (`QEMU_RC=124`).
- **Self-Hosting Peak RSS Finding (for Phase 5.2 / Phase 9.2):**
  - `bin/flowc` self-compiling `compiler_fc/flowc.flow`: `rc=0`, `time_ms=25347.5`, `maxrss_kb=494420` (**`482.8 MiB`**). Any `64 MiB` task heap cap must be opt-in / per-task configurable so self-hosting is never broken.
- **Command:** `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh`
  - **Result:** **`12/12` PASS** (W^X static 8/8, fixed-point `1,096,435` B byte-identical, Phase 1 `11/11`, Phase 2 `52/52`, GC `400k` `maxrss_kb=13556`).
- **Command:** `python3 FLOW-CODE/scripts/conformance.py`
  - **Result:** **`FLOWCODE_CONFORMANCE=PASS`** (`64/64`, `FLOW_PKG_FLPK_V1=OK bytes=13185`, `GC_LARGE_256K=OK maxrss_kb=12556`, `141/141` Supported, `FEATURE_MATRIX total=221 supported=141 partial=6 deferred=74`).
- **Command:** `python3 FLOW-CODE/scripts/fuzz_smoke.py`
  - **Result:** **`FUZZ_SMOKE total=220 counts={'parser': 60, 'flowc_bin': 60, 'flpk_bin': 60, 'freestanding': 40} crashes=0 FUZZ_SMOKE=PASS`**

### 2026-12-21 — Wave 7 (Phase 7D.3 `--uefi` PE32+, Phase 7D.2 Extra CPU Intrinsics, `#181` `sys.duration_*`)

- **Toolchain (`bin/`, total `1,623,893` B, `SHA256SUMS` `8/8 OK`):**
  - `flowc`: `1,100,094` B, SHA-256 `a3cc8276d845bd75dc14897b49b191b53d44876186d6d2c8b0b797337e76cc2d` (fixed-point rebuild `cmp` byte-identical; `compiler_fc/flowc.flow` `1,327,742` B).
  - `flow_freestanding`: `87,316` B, SHA-256 `77d16db851ad9dd871314f17807f3e8ec85f525c1a16e2329699a21d61c2fe15`.
- **Phase 7D Step 7D.3 (`--uefi` PE32+) + Step 7D.2 Extra Intrinsics (`examples/kernel/uefi_hello.flow`):**
  - Emitted deterministic `1,024` B PE32+ `EFI_APPLICATION` (`MZ`, `e_lfanew=0x80`, `PE\0\0`, `Machine=0x8664`, `Magic=0x020B`, `Subsystem=10`, `SizeOfHeaders=0x200`, `SizeOfImage=0x2000`, `.text` RVA `0x1000`, raw `0x200`, `Characteristics=0x60000020`, `79` B code ending `31 c0 c3`, `0` syscall bytes, contains `mov rax, cr3`, `rdtsc`, `ret`).
  - Verified by GNU `objdump -h -f` (`pei-x86-64`, `start address 0x0000000000101000`, `READONLY, CODE`). Invalid flag `--bogus` rejected cleanly; `boot.flow` unchanged (`4,541` B, `0` syscall bytes).
  - *(QC caught & fixed a 4-byte PE32+ Optional Header version-pad error: `20` B → `16` B.)*
  - **Live QEMU `7.2.22` + EDK2 OVMF `2022.11-6+deb12u2` boot** (installed at `/home/appuser/.local/share/OVMF/`, loaded as `EFI/BOOT/BOOTX64.EFI` via `fat:rw:`): `BdsDxe: starting Boot0002 "UEFI QEMU HARDDISK QM00001 "` → printed exact **`FloworkOS`** on `COM1 (0x3F8)`, executed `cpu.cr3_read`, `cpu.rdtsc`, and `cpu.ret`, and returned **`EFI_SUCCESS (0)`** cleanly back to EDK2 BDS (advancing cleanly to `iPXE`, zero faults).
- **Batch B2 `#181` — `sys.duration_ms/s/min/hr(n:int) -> result<int, error>` (`examples/phase2/54-sys-duration.flow`):**
  - `DURATION_181_QC=OK` (`12/12` exact assertions: `0`, `250`, `5000`, `120000`, `3600000`, negative reject, exact signed `i64` max valid & `+1` overflow rejection for `s`, `min`, and `hr`).
- **Command:** `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh`
  - **Result:** **`12/12` PASS** (W^X static 8/8, fixed-point `1,100,094` B byte-identical, Phase 1 `11/11`, Phase 2 `53/53`, GC `400k` `maxrss_kb=14032`).
- **Command:** `python3 FLOW-CODE/scripts/conformance.py`
  - **Result:** **`FLOWCODE_CONFORMANCE=PASS`** (`65/65`, `FLOW_PKG_FLPK_V1=OK bytes=13185`, `GC_LARGE_256K=OK maxrss_kb=14524`, `142/142` Supported, `FEATURE_MATRIX total=221 supported=142 partial=6 deferred=73`).
- **Command:** `python3 FLOW-CODE/scripts/fuzz_smoke.py`
  - **Result:** **`FUZZ_SMOKE total=220 counts={'parser': 60, 'flowc_bin': 60, 'flpk_bin': 60, 'freestanding': 40} crashes=0 FUZZ_SMOKE=PASS`**





### 2026-12-21 — Wave 8: Phase 8 Step 8.2 (Dead-Helper Stripping) & Step 8.9 (Rebuild Profile)

- **Change:** Deferred emission of all `133` `_rt_*` runtime helpers in `compiler_fc/native_x64.flow` until after user codegen, added exact reverse-topological reachability (`@list_has_int`, `@add_int_unique`, `@compute_live_rt_ids`), deferred all `202` user-codegen `rt_*` call sites into `rt_call_pos`/`rt_call_id` with runtime safety assertion (`debug.fail` if target `<= 0`), and guarded all `8` absolute `.bss`/`.rodata` helper fixups (`gc_bss_fix1..4`, `argc_load_fix`, `argv_load_fix`, `envp_load_fix`, `st_tbl_fix_pos`).
  - *(QC caught & fixed one frame-offset placement bug: `s4_m8..s4_m40` belonged to `rt_sys_args` rather than `rt_list_flatten`, caught immediately by `verify.sh [4/12]`.)*
- **Self-hosting fixed-point rebuild (`python3 FLOW-CODE/scripts/gen-flowc.py` → `flowc build compiler_fc/flowc.flow --native`):**
  - `compiler_fc/flowc.flow`: `1,383,834` B (`173` compiler functions).
  - Pass `w8_a`: `rc=0`, `time_ms=30126.3`, `size_b=1116819`, `maxrss_kb=464792`.
  - Pass `w8_b` (fixed point): `rc=0`, `time_ms=31175.5`, `size_b=1116819`, `maxrss_kb=459444` (**`448.7 MiB`**, down from prior `494,420 KiB` / `482.8 MiB`).
  - `cmp /tmp/flowc_w8_a /tmp/flowc_w8_b` → **`FIXED_POINT=BYTE_IDENTICAL`** (`18ea457278523c21006a181f16e9df0249339d00bbc6aa3e416bcaed3265039f`).
- **Toolchain size reduction (`bin/`, 8 static W^X ELF64 binaries: `1,623,893` B → `1,482,256` B, `-141,637` B / `-8.7%`):**
  - `flow`: `39,781` → `15,760` B (`-60.4%`)
  - `flow_fmt`: `40,962` → `15,955` B (`-61.0%`)
  - `flow_test`: `42,612` → `24,022` B (`-43.6%`)
  - `flow_debug`: `159,457` → `136,005` B (`-14.7%`)
  - `flow_lsp`: `80,910` → `59,061` B (`-27.0%`)
  - `flow_pkg`: `72,761` → `51,492` B (`-29.2%`)
  - `flow_freestanding`: `87,316` → `63,142` B (`-27.7%`)
  - `flowc`: `1,100,094` → `1,116,819` B (`-19,836` B vs unstripped `1,136,655` B)
- **Benchmark before vs after (`sh FLOW-CODE/scripts/bench.sh`, 5 runs, outputs identical):**

| Workload | Before (B) | After (B) | Size Δ | Before Compile (ms) | After Compile (ms) | Med (ms) | Peak RSS (KiB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `int_sum` | `32,726` | `3,361` | **`-89.7%`** | `47.60` | **`6.41`** | `36.65` | `11,136` |
| `mix_loop` | `32,826` | `3,461` | **`-89.5%`** | `61.43` | **`8.68`** | `29.30` | `11,136` |
| `str_churn` | `32,837` | `3,619` | **`-89.0%`** | `63.11` | **`8.39`** | `111.60` | `13,624` |
| `struct_scan` | `32,980` | `3,615` | **`-89.0%`** | `61.47` | **`8.10`** | `61.66` | `12,132` |
| `list_build` | `32,956` | `4,153` | **`-87.4%`** | `60.66` | **`9.38`** | `23.66` | `11,136` |

- **All QC Gates PASSED:**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (GC `400k` `maxrss_kb=12368`, fixed-point byte-identical `1,116,819` B).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`65/65`, `GC_LARGE_256K=OK maxrss_kb=12720`, `142/142` Supported).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - Live QEMU `7.2.22` Multiboot2 kernel (`kcap_test.flow`, `6,032` B): `FloworkOS`, `IDT_OK`, `PMM_OK`, `PAGING_OK`, `SCHED_OK`, `KCAP_OK`, `KERNEL_L5_OK`.
  - Live QEMU `7.2.22` + EDK2 OVMF `2022.11` UEFI PE32+ (`uefi_hello.flow`, `1,024` B): `FloworkOS` printed on `COM1`, clean `EFI_SUCCESS` return to BDS.
- **No new external dependencies introduced** (`doc/REQUIREMENT.md` unchanged).


### 2026-12-21 — Wave 9: Phase 9 Steps 9.1, 9.2, 9.3, 9.4 & 9.7 (Anti-Freeze Budgets, Watchdog, Memory Quota & `@turbo`)

- **Change:** Expanded `.bss` `264 → 320` B (still 1 page) with `fuel_remaining` (`+264`), `mem_budget_bytes` (`+272`), `mem_used_bytes` (`+280`), `deadline_ns` (`+288`), and `fuel_batch_ctr` (`+296`). Added 4 `nasm`-verified x86-64 stubs (`rt_budget_init` `521` B, `rt_fuel_slow` `296` B, `rt_quota_mmap` `148` B, `rt_quota_munmap` `43` B), replaced all 7 `sys_mmap`/`sys_munmap` sequences inside `emit_rt_gc_alloc` with exact 7-byte `call rel32; nop; nop` hooks, routed `emit_rt_mmap_or_oom` and `emit_rt_munmap` through quota accounting, parsed standalone `@turbo` in `compiler_fc/main.flow` (emitting backward-compatible `"__flow_turbo__"` local metadata), and emitted 21-byte batched loop back-edge checks (`1024` steps/check) across conditional (`ok==11`), counted (`ok==19`), and each (`ok==21`) loops outside `@turbo` functions.
  - Default policy: unlimited (`0`) when `FLOW_MAX_STEPS`, `FLOW_MAX_MEM_BYTES`/`FLOW_MAX_MEM_MB`, and `FLOW_DEADLINE_MS` are unset or invalid, protecting trusted CLI builds (`flowc` self-hosting).
- **Self-hosting fixed-point rebuild (`python3 FLOW-CODE/scripts/gen-flowc.py` → triple rebuild):**
  - `compiler_fc/flowc.flow`: `1,396,668` B (`173` compiler functions).
  - Pass `w9_1` (built by Wave 8 `bin/flowc`): `rc=0`, `time_ms=30638.7`, `size_b=1142156`, `maxrss_kb=485852`.
  - Pass `w9_2` (Phase 9 active): `rc=0`, `time_ms=28752.4`, `size_b=1148531`, `maxrss_kb=485476`.
  - Pass `w9_3` (fixed point): `rc=0`, `time_ms=28460.9`, `size_b=1148531`, `maxrss_kb=483704` (`472.4 MiB`).
  - `cmp /tmp/flowc_w9_2 /tmp/flowc_w9_3` → **`FIXED_POINT=BYTE_IDENTICAL`** (`0a8a50866eea626b407cec454dd1dce91b96ac80011b4f43ffa15e75a7ed8820`).
- **Toolchain sizes (`bin/`, 8 static W^X ELF64 binaries: `1,482,256` B → `1,524,069` B, `+41,813` B / `+2.8%`):**
  - `flow`: `15,760` → `16,864` B (`+1,104` B)
  - `flowc`: `1,116,819` → `1,148,531` B (`+31,712` B)
  - `flow_fmt`: `15,955` → `17,227` B (`+1,272` B)
  - `flow_test`: `24,022` → `25,147` B (`+1,125` B)
  - `flow_debug`: `136,005` → `138,159` B (`+2,154` B)
  - `flow_lsp`: `59,061` → `60,837` B (`+1,776` B)
  - `flow_pkg`: `51,492` → `53,016` B (`+1,524` B)
  - `flow_freestanding`: `63,142` → `64,288` B (`+1,146` B)
- **Phase 9 Step 9.7 acceptance tests (`ALL_PHASE9_ACCEPTANCE_TESTS=PASS` + `ALL_EDGE_TESTS=PASS`):**
  - Infinite loop + `FLOW_MAX_STEPS=50000` → **`rc=98`**, `dt=1.2 ms`, stderr `runtime error: cpu fuel budget exceeded`.
  - Infinite loop + `FLOW_DEADLINE_MS=60` → **`rc=98`**, `dt=60.9 ms`, stderr `runtime error: watchdog deadline exceeded`.
  - Counted loop + `FLOW_DEADLINE_MS=50` → **`rc=98`**, `dt=51.1 ms`, stderr `runtime error: watchdog deadline exceeded`.
  - Isolated `LoopEachNext` (`xs -> loop x`, setup inside `@turbo`) + `FLOW_MAX_STEPS=2000` → **`rc=98`**, `dt=1.6 ms`; with `10000` → **`rc=0`**, stdout `12497500`.
  - Allocation churn + `FLOW_MAX_MEM_BYTES=65536` → **`rc=99`**, `dt=0.9 ms`, stderr `runtime error: memory quota exceeded`.
  - Allocation churn + `FLOW_MAX_MEM_MB=1` → **`rc=99`**, `dt=0.8 ms`, stderr `runtime error: memory quota exceeded`.
  - `@turbo` bypass equivalence (`sum_turbo 10000` vs `sum_normal 10000`, `FLOW_MAX_STEPS=2000`): `@turbo` **`rc=0`**, stdout `49995000`; non-`@turbo` **`rc=98`**; unlimited `normal == turbo == 49995000`.
  - `@turbo` + `FLOW_MAX_MEM_BYTES=65536` → **`rc=99`**, `dt=0.9 ms` (memory safety preserved inside `@turbo`).
  - Generous budgets & malformed env vars (`abc`, `-5`, `""`) → **`rc=0`**, stdout `49995000`.
- **Overhead benchmark vs Wave 8 (`sh FLOW-CODE/scripts/bench.sh`, 5 runs, outputs identical):**

| Workload | Wave 8 (B) | Wave 9 (B) | Size Δ | Compile (ms) | Wave 8 Med (ms) | Wave 9 Med (ms) | Med Δ | Peak RSS (KiB) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `int_sum` | `3,361` | `4,395` | `+1,034` | `7.37` | `36.65` | `37.37` | `+2.0%` | `11,548` |
| `mix_loop` | `3,461` | `4,495` | `+1,034` | `9.21` | `29.30` | `29.33` | `+0.1%` | `11,548` |
| `str_churn` | `3,619` | `4,653` | `+1,034` | `9.07` | `111.60` | `104.74` | `-6.1%` | `13,108` |
| `struct_scan` | `3,615` | `4,649` | `+1,034` | `8.52` | `61.66` | `58.99` | `-4.3%` | `12,140` |
| `list_build` | `4,153` | `5,187` | `+1,034` | `9.34` | `23.66` | `23.10` | `-2.4%` | `11,548` |

- **All QC Gates PASSED:**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (SHA256SUMS 8/8, W^X 8/8, fixed-point byte-identical `1,148,531` B, Phase 1 `11/11`, Phase 2 `54/54` incl. `55-anti-freeze-budget.flow`, GC `400k` `maxrss_kb=13292`).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`66/66`, `GC_LARGE_256K=OK maxrss_kb=13760`, **`ANTI_FREEZE_BUDGET=OK fuel=98 watchdog=98 quota=99 turbo=0`**, `142/142` Supported).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - Live QEMU `7.2.22` Multiboot2 kernel (`examples/kernel/kcap_test.flow`, `6,032` B): `FloworkOS`, `IDT_OK`, `PMM_OK`, `PAGING_OK`, `SCHED_OK`, `KCAP_OK`, `KERNEL_L5_OK`.
  - Live QEMU `7.2.22` + EDK2 OVMF `2022.11` UEFI PE32+ (`examples/kernel/uefi_hello.flow`, `1,024` B): `FloworkOS` on `COM1`, clean `EFI_SUCCESS` return (`cpu.ret`).
- **No new external dependencies introduced** (`doc/REQUIREMENT.md` unchanged).


### 2026-12-21 — Wave 10 Hardening, Phase 9.5/9.6, Phase 8.1/8.9 Baseline & Phase 10 IP Shield Core

- **Repo & Toolchain Rename:** renamed `FLOWDE` → `FLOW-CODE` and verified all 8 static W^X ELF64 binaries (`bin/`, total **`1,586,895` B**, `+62,826` B / `+4.1%` vs Wave 9 `1,524,069` B; `SHA256SUMS` `8/8 OK`):
  - `flowc`: `1,148,531` → **`1,209,621` B** (`e6abc3d7aa2e911f79ae2e639d971903bbed3ba4424b29ae20c280ec0279a5b1`), `compiler_fc/flowc.flow` `1,447,553` B (`198` compiler functions), double fixed-point rebuild `cmp` **byte-identical** (`time_s=31.99`, `maxrss_kb=481184`).
  - `flow_debug`: `138,159` → **`139,086` B** (`b15d1d5e7692a25dea03495a178df6f5fbaf367739548d8991dd8115d041e3c9`), adds `--symbol-map <path>` offline map validation/load.
  - `flow_pkg`: `53,016` → **`53,825` B** (`fe3aa75b2050b6f076b933af35df6b28529f66ba19d6e5aa974a8e8d2bd88ead`), adds `--interface-only` pack mode.
- **Wave 10 Hardening (`#033` `$$`/`${id}`, `#175` `sys.set_env`/`sys.unset_env`, relative `openat2(RESOLVE_BENEATH)`, Phase 9.6 `sandbox-run.sh`):**
  - `examples/phase2/56-fmt-escape-braced.flow`: restored and passing (`$$` escape, `${ident}` interpolation, compile-time rejection of unclosed `${`/empty `${}`/invalid chars).
  - `examples/phase2/57-sys-set-env.flow`: restored and passing (`rt_sys_env` overlay-aware 365 B + `rt_env_ovl_put` 366 B lazily allocating 16 KiB via `rt_quota_mmap`, gated behind cap bit `128`).
  - `@emit_sys_openat2` (55 B) wired at all 4 `fs.*` open sites: relative paths pass `RESOLVE_BENEATH (0x08)` to `openat2(437)`; absolute paths pass `resolve=0` (preserving `flowc` & `s138` `/tmp/...` paths); fallback to `openat(257)` only on `-ENOSYS (-38)`.
  - `conformance.py`: **`WAVE10_HARDENING=OK fmt033=OK env175=OK openat2=RESOLVE_BENEATH sandbox=OK`**.
- **Phase 9 Step 9.5 — `task_counter` IPC Bridge Heartbeat:**
  - `node FLOW-CODE/examples/phase4/task_counter/bridge.mjs` → **`TASK_COUNTER_IPC_BRIDGE=OK exit=0 summary=total=2 done=1 remaining=1 runaway_exit=98 ui_ticks=11 max_hb_ms=6.4`** (second run after Phase 10; pre-Phase 10 run `max_hb_ms=6.5`, well under `< 16 ms` frame budget).
- **Phase 8 Step 8.1 — Native Benchmark Baseline (after Wave 10, `sh FLOW-CODE/scripts/bench.sh`):**

| Workload | Compile (ms) | Binary (B) | Median (ms) | Mean (ms) | Peak RSS (KiB) | Verified stdout |
|---|---:|---:|---:|---:|---:|---|
| `int_sum` | `15.49` | `4,395` | `74.62` | `69.38` | `12,960` | `12500002500000` |
| `mix_loop` | `20.71` | `4,495` | `58.57` | `57.86` | `12,960` | `-2960081089534895615` |
| `str_churn` | `15.11` | `4,653` | `150.12` | `145.35` | `13,080` | `item_199999` |
| `struct_scan` | `10.36` | `4,649` | `85.16` | `86.64` | `12,960` | `249999500000` |
| `list_build` | `11.03` | `5,187` | `36.88` | `40.05` | `12,960` | `100000` |

*(Step 8.3 note: `imul rax, rcx` is immediately followed by `jo rt_overflow`, so naive `shl` strength reduction without overflow guards would break signed overflow semantics; intentionally deferred.)*

- **Phase 10 IP Shield Core (`Steps 10.1, 10.2, 10.3, 10.4-neutral, 10.6, 10.7, 10.8`; Step 10.5 `@shield` micro-VM + CFG flattening remains open):**
  - Acceptance suite (**10/10 PASS**):
    - `1_EQUIV=OK` (plain, `--release`, seed A1, seed A2, seed B, `auto` all print `"SECRET_FIXTURE_STRING\n42\n"`)
    - `2_ZERO_STRING_LEAK=OK` (`0` raw binary matches for `SECRET_FIXTURE_STRING`, `TOKEN_ALPHA`, `SecretCfg`, `secret_app`)
    - `3_ZERO_SYMBOL_LEAK=OK` (`readelf -s` has `0` user symbols)
    - `4_REPRO_POLY=OK h_a=120856eb6e42 h_b=3051c1536589` (fixed seed reproducible, distinct seeds polymorphic)
    - `5_TAMPER_EXIT_97=OK flip_off=2916 stderr_len=0` (1-byte flip in `LOAD R E` aborts silently with exit `97`)
    - `6_SYMMAP_DEBUG=OK` (`flow_debug --symbol-map` validates & reports external JSON symbol map)
    - `7_EMIT_INTERFACE=OK` (`--emit-interface` writes typed `.flowi` stub without bodies/private helpers)
    - `8_SPLIT_LOGIC_BOUNDARY=OK` (`@server_only` rejected under `--client-only`)
    - `9_PKG_INTERFACE_ONLY=OK` (`flow_pkg pack --interface-only` omits `.flow` sources)
    - `10_WX_OK=OK plain=4372B rel=4372B shield=5833B`
  - Throughput overhead (`int_sum`, 5 runs):

| Mode | Binary (B) | Median (ms) | Mean (ms) |
|---|---:|---:|---:|
| `unshielded` | `4,395` | `41.92` | `41.37` |
| `--release` | `4,395` | `49.21` | `46.81` |
| `--shield` | `5,656` | `40.24` | `42.33` |

- **Final Verification Gates (post-Phase 10 `bin/` install — ALL PASS):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (SHA256SUMS `8/8`, W^X `8/8`, fixed-point `1,209,621` B byte-identical, Phase 1 `11/11`, Phase 2 `56/56`, Phase 3 `out=27`, GC `400k` `maxrss_kb=12812`, `kernel.elf` `4,541` B).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`EXAMPLES_TOTAL=68 RC_STDOUT_OK=68`, `GC_LARGE_256K=OK maxrss_kb=14008`, `ANTI_FREEZE_BUDGET=OK fuel=98 watchdog=98 quota=99 turbo=0`, `WAVE10_HARDENING=OK fmt033=OK env175=OK openat2=RESOLVE_BENEATH sandbox=OK`, `SUPPORTED_143_CONFORMANCE=OK covered=143/143`, `FEATURE_MATRIX total=221 supported=143 partial=5 deferred=73`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
- **No new external dependencies introduced** (`doc/REQUIREMENT.md` unchanged).


### 2026-12-21 — Wave 11: Phase 10.2 Offline Symbolication, Phase 10.4 Struct Permutation & Const Masking, Phase 7D.1 `@packed` & 7D.2 Extra CPU Intrinsics

- **Toolchain (`bin/`, 8 static W^X ELF64 binaries, total `1,605,598` B, `+18,703` B / `+1.2%` vs Wave 10/Phase 10 Core; `SHA256SUMS` `8/8 OK`):**
  - `flowc`: `1,209,621` → **`1,214,034` B** (`356357d90dff14b1134b3713934f58196628132c5013a8d74ab5bba5f29b61d8`), `compiler_fc/flowc.flow` `1,454,432` B (`190` compiler functions emitted by `gen-flowc.py`); double fixed-point rebuild `dt=35.33s` / `37.30s`, `cmp` **byte-identical**.
  - `flow_debug`: `139,086` → **`146,241` B** (`651fd35c5d4455e439b63ab67f81179a046b517407b3b293010bab81f41e872a`), adds `symbolicate <map.symmap> <0xaddr> [--json]` and parses `seed`, `watermark`, and `functions` count on `--symbol-map`.
  - `flow_freestanding`: `64,288` → **`71,423` B** (`1452142045b421e69668285466601445ebf47944b236947fa4be3cccd55dc67d`), adds `@packed struct` zero-padding layout validator (`u8`, `u16`, `u32`, `u64`, `usize`, `T[N]`), `assert_size`, `assert_offset`, and `cpu.cr3_write`, `cpu.swapgs`, `cpu.sysretq`, `cpu.rdmsr <msr>`, `cpu.wrmsr <msr>`.
- **Phase 10.2 & 10.4 Verification (`poly_app.flow`, 7 checks — ALL PASS):**
  - Live `debug.print` (stderr) proved physical field reordering across seeds while keeping every logical field name/value intact:
    - `plain`: `SecretCfg { alpha: 1, beta: 2, gamma: 3, delta: SECRET_FIXTURE_STRING }`
    - `seedA (0x9f3a7c12d84e102b)`: `SecretCfg { gamma: 3, delta: SECRET_FIXTURE_STRING, beta: 2, alpha: 1 }`
    - `seedB (0x1234567890abcdef)`: `SecretCfg { beta: 2, delta: SECRET_FIXTURE_STRING, alpha: 1, gamma: 3 }`
  - `2_ZERO_STRING_AND_CONST_LEAK=OK`: `777777777777777` (LE64) present in plain ELF64, **absent** in `--shield` ELF64; zero raw matches for `SECRET_FIXTURE_STRING`, `SecretCfg`, `helper_calc`, `poly_app`.
  - `3_REPRO_POLY=OK h_a=1d685649adda h_b=988a27cbe43c` (fixed seed byte-identical, distinct seeds polymorphic).
  - `4_SYMBOLICATE_OK`: `helper_calc` emitted at `addr=0x00000000004001ed`, `size=289`; `flow_debug symbolicate` resolved `0x4001f4` → `helper_calc+0x0000000000000007` (text & JSON), and out-of-range `0x1000` → `matched=false`.
  - `5_FLOW_DEBUG_INFO_SYMMAP=OK`: `symbol_map: ... (seed=0x9f3a7c12d84e102b, watermark=cust-42, functions=2)`.
  - `6_TAMPER_EXIT_97=OK`: 1-byte flip in `LOAD R E` aborts silently with exit `97`.
- **Phase 7D.1 & 7D.2 Verification (`examples/kernel/layout_test.flow`):**
  - Compiled Multiboot2 ELF64 **`4,403` B** and flat binary **`307` B** (`0` `0x0F 0x05` syscall bytes); `objdump -D -b binary -m i386:x86-64 -M intel` verified exact encodings `0f 20 d8`, `0f 22 d8`, `b9 80 00 00 c0`, `0f 32`, `0f 30`, `0f 01 f8`, `48 0f 07`, `c3`.
  - Negative suite **5/5 rejected cleanly**: `size_mismatch`, `offset_mismatch`, `bad_type`, `zero_arr`, `unclosed`.
  - `boot.flow` unchanged at exact **`4,541` B**.
- **Final Verification Gates (post-Wave 11 `bin/` install — ALL PASS):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (SHA256SUMS `8/8`, W^X `8/8`, fixed-point `1,214,034` B byte-identical, Phase 1 `11/11`, Phase 2 `56/56`, Phase 3 `out=27`, GC `400k` `maxrss_kb=13224`, `kernel.elf` `4,541` B).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`EXAMPLES_TOTAL=68 RC_STDOUT_OK=68`, `GC_LARGE_256K=OK maxrss_kb=12936`, `ANTI_FREEZE_BUDGET=OK fuel=98 watchdog=98 quota=99 turbo=0`, `WAVE10_HARDENING=OK fmt033=OK env175=OK openat2=RESOLVE_BENEATH sandbox=OK`, `SUPPORTED_143_CONFORMANCE=OK covered=143/143`, `FEATURE_MATRIX total=221 supported=143 partial=5 deferred=73`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `node FLOW-CODE/examples/phase4/task_counter/bridge.mjs` → **`TASK_COUNTER_IPC_BRIDGE=OK exit=0 summary=total=2 done=1 remaining=1 runaway_exit=98 ui_ticks=12 max_hb_ms=6.4`**.
- **No new external dependencies introduced** (`doc/REQUIREMENT.md` unchanged).

### 2026-12-21 — Wave 17: Environment Setup, Live QEMU/OVMF Verification, `bench.sh` Wave 16 Check, `flow_pkg` Crypto-Agile Diagnostics & Headless Bundle Lifecycle

- **Developer Prerequisites Installed (`doc/REQUIREMENT.md` user-space Debian 12 bookworm):**
  - EDK2 `OVMF` `2022.11-6+deb12u2` (`$HOME/.local/share/OVMF/`)
  - `nasm` `2.16.01` (`$HOME/.local/bin/nasm`)
  - `rustc` / `cargo` `1.100.1` + `wasm32-unknown-unknown` target
  - `qemu-system-x86_64` `7.2.22` (`Debian 1:7.2+dfsg-7+deb12u18+b3`, `$HOME/.local/bin/qemu-system-x86_64` wrapper setting `QEMU_MODULE_DIR`)
- **Live Bare-Metal & UEFI Boots (PASS):**
  - Multiboot2 + PVH `examples/kernel/kcap_test.flow` (`6,032` B) under `qemu-system-x86_64`: printed `FloworkOS`, `IDT_OK`, `PMM_OK`, `PAGING_OK`, `SCHED_OK`, `KCAP_OK`, `KERNEL_L5_OK`.
  - UEFI PE32+ `examples/kernel/uefi_hello.flow` (`1,024` B) under `qemu-system-x86_64` + EDK2 `OVMF`: printed `FloworkOS` on `COM1` and returned `EFI_SUCCESS` cleanly to BDS.
- **Interop & Benchmarks (`scripts/bench.sh`, Wave 16 `bin/flowc` `1,039,514` B):**
  - `node FLOW-CODE/examples/wasm/run.mjs`: `WASM bridge OK (1114055 bytes, ABI v1)`.
  - `bash FLOW-CODE/examples/ffi-c/run.sh`: `3 passed; 0 failed` + `9`.
  - `int_sum`: `compile_ms=6.55`, `size_b=4349`, `med_ms=21.87`, `mean_ms=21.67`, `rss_kb=11132`
  - `mix_loop`: `compile_ms=7.68`, `size_b=4453`, `med_ms=13.76`, `mean_ms=14.29`, `rss_kb=11132`
  - `str_churn`: `compile_ms=12.51`, `size_b=4619`, `med_ms=81.92`, `mean_ms=83.12`, `rss_kb=13440`
  - `struct_scan`: `compile_ms=6.95`, `size_b=4589`, `med_ms=49.66`, `mean_ms=49.41`, `rss_kb=12064`
  - `list_build`: `compile_ms=8.19`, `size_b=5158`, `med_ms=17.41`, `mean_ms=20.20`, `rss_kb=11132`
- **`flow_pkg` Crypto-Agile Registry Hardening & Headless Bundle Lifecycle (Phase 5.4 / 5.8 partial):**
  - Rebuilt `FLOW-CODE/bin/flow_pkg` (`53,825` → **`50,471` B**, SHA-256 `7125dd709db455a67ac623582ccaa88d88470f567d031647b1d6d5ba9b0cc163`); total `bin/` **`1,427,724` B**.
  - `flow pkg inspect` prints `signature: unsigned (sig_alg_id=0; reserved 1=Ed25519, 2=Hybrid ML-DSA, 3=Hybrid SLH-DSA)`.
  - Negative checks **4/4 PASS**: `id=1` (`Ed25519`), `id=2` (`Hybrid Ed25519+ML-DSA`), `id=3` (`Hybrid Ed25519+SLH-DSA`), `id=99` (`unknown signature algorithm id=99`).
  - Added `FLOWC_BIN` override to `examples/phase4/task_counter/bridge.mjs`; clean `pack` (`14,775` B) → `verify` → `unpack` → `FLOWC_BIN=... node bridge.mjs` (`TASK_COUNTER_IPC_BRIDGE=OK exit=0 runaway_exit=98 ui_ticks=12 max_hb_ms=6.2`) → uninstall (`UNINSTALL_OK`). *(Native Slint GUI render & cryptographic signature remain open in `ROADMAP.md`.)*
- **Final Verification Gates (ALL PASS):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (SHA256SUMS `8/8`, W^X `8/8`, fixed-point `1,039,514` B byte-identical, Phase 1 `11/11`, Phase 2 `56/56`, Phase 3 `out=27`, GC `400k` `maxrss_kb=13380`).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`68/68` examples, `GC_LARGE_256K` `maxrss_kb=14176`, `143/143` Supported, `221` total).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.

### 2026-12-22 — Wave 18: Audited `libsodium` + `liboqs` Crypto/PQC Integration (`tools/flpk_crypto/`)

- **Additional Requirements Installed & Logged in `doc/REQUIREMENT.md`:**
  - `libsodium23` / `libsodium-dev` `1.0.18-1+deb12u1` (`$HOME/.local/deps/usr/`)
  - `liboqs` `0.17.0` minimal static build (`$HOME/.local/oqs/lib/liboqs.a`, `1.2M`, `ML-KEM-768`, `ML-DSA-65`, `SLH-DSA-pure-SHA2-128s`, `OQS_USE_OPENSSL=OFF`)
  - `libssl-dev` `3.0.20-1~deb12u2` (`$HOME/.local/deps/usr/include/openssl/`)
  - `cmake` `3.31.6` (`$HOME/.local/bin/cmake`)
  - `valgrind` `3.19.0-1` + `libc6-dbg` `2.36-9+deb12u15` *(installed; non-root `ld-linux` redirect requires system `/usr/lib/debug`, so GCC ASan/UBSan is used as primary sanitizer)*
- **Command:** `bash FLOW-CODE/tools/flpk_crypto/build_and_test.sh` (compiled with `gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -fsanitize=address,undefined`)
- **Output (`FLPK_CRYPTO_PQC=PASS`, exit `0`, zero warnings, zero ASan/UBSan findings):**
  - `RFC8032_ED25519_KATS=OK`
  - `CHACHA20_POLY1305_256=OK`
  - `ARGON2ID_KDF=OK`
  - `HYBRID_X25519_ML_KEM_768=OK`
  - `task_counter.flowpkg` unsigned input: `14,775` B
  - `alg_id=1` (Ed25519): `14,847` B (`sig_len=64`) → `VERIFY_OK`, `TAMPER_REJECTED`
  - `alg_id=2` (Hybrid Ed25519 + ML-DSA-65): `18,156` B (`sig_len=3,373`) → `VERIFY_OK`, `TAMPER_REJECTED`
  - `alg_id=3` (Hybrid Ed25519 + SLH-DSA-pure-SHA2-128s): `22,703` B (`sig_len=7,920`) → `VERIFY_OK`, `TAMPER_REJECTED`

### 2026-12-22 — Wave 19: Phase 5.7 `@const_time` Native Codegen, Phase 7D.2 Hardware Intrinsics & Spec Sync

- **Phase 5 Step 5.7 (`compiler_fc/main.flow` + `compiler_fc/native_x64.flow`):**
  - Added `@const_time` annotation emitting backward-compatible `"__flow_const_time__"` (19 B) metadata token.
  - Native backend excludes `@const_time` functions from randomized `@shield` micro-VM (`vm_elig_ok`), `SplitMix64` basic-block permutation (`nb_elig_ok`), and peephole/constant-propagation/DCE shortcuts (`ph_opt_ok`), and emits non-elidable local/parameter stack-slot zeroization (`cld; xor eax, eax; mov ecx, lc; lea rdi, [rbp - lc*8]; rep stosq; mfence`) on `Return`, `ReturnUnit`, and fallback epilogue.
  - Double fixed-point rebuild (`compiler_fc/flowc.flow` `1,599,923` B, `195` functions): **`1,042,199` B byte-identical** (`cmp` OK, SHA-256 `45bffd0557e536a70e97e7d3112f72ad953a0548cbb6e0cb8c7c3de7f5719e76`).
  - `examples/security/const_time_test.flow`: `plain` (`5,185` B), `--shield --shield-seed 11111` (`6,965` B), `--shield --shield-seed 99999` (`6,967` B) → identical stdout, **`7`** `rep stosq; mfence` sequences in each (`CONST_TIME_ZEROIZE_AND_PARITY=OK`).
- **Phase 7D.2 Hardware Intrinsics (`compiler_fc/flow_freestanding.flow`):**
  - Added `nasm 2.16.01`-verified `cpu.mfence`, `cpu.lfence`, `cpu.sfence`, `cpu.wbinvd`, `cpu.cr2_read`, `cpu.cr4_read`, `port.in_u16`, `port.in_u32`, `port.out_u16`, and `port.out_u32`.
  - Rebuilt `FLOW-CODE/bin/flow_freestanding` (**`58,287` B**, SHA-256 `a53fd85fd4024d5906844da1305d7c4bd209d3857fbeb44884d3013871588572`); total `bin/` **`1,417,273` B** (`-10,451` B vs Wave 17).
  - `examples/kernel/hw_intrinsics_test.flow`: `4,470` B ELF64, `374` B flat, `0` syscall bytes (`HW_SYSCALL_ZERO=OK`), exact `objdump -D -b binary -m i386:x86-64 -M intel` disassembly.
- **Docs Synced:** `doc/THREAT_MODEL_V1.md`, `doc/FREESTANDING_SPEC.md`, `doc/RELEASE_MANIFEST.md`, `doc/DONE.md`, `doc/ROADMAP.md` (`Step 5.7` moved to `DONE.md`).
- **Benchmark (`sh FLOW-CODE/scripts/bench.sh`, solo run, Wave 19 `flowc` `1,042,199` B):**
  - `int_sum`: `compile_ms=6.79`, `size_b=4349`, `med_ms=30.34`, `mean_ms=30.25`, `rss_kb=11968`
  - `mix_loop`: `compile_ms=19.88`, `size_b=4453`, `med_ms=19.55`, `mean_ms=21.45`, `rss_kb=11968`
  - `str_churn`: `compile_ms=16.02`, `size_b=4619`, `med_ms=121.38`, `mean_ms=118.94`, `rss_kb=13388`
  - `struct_scan`: `compile_ms=13.96`, `size_b=4589`, `med_ms=83.51`, `mean_ms=80.71`, `rss_kb=11968`
  - `list_build`: `compile_ms=9.38`, `size_b=5158`, `med_ms=27.44`, `mean_ms=30.19`, `rss_kb=11968`
- **Final Verification Gates (ALL PASS):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (SHA256SUMS `8/8`, W^X `8/8`, fixed-point `1,042,199` B byte-identical, Phase 1 `11/11`, Phase 2 `56/56`, Phase 3 `out=27`, GC `400k` `maxrss_kb=12904`, `kernel.elf` `4,541` B).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`68/68` examples, `GC_LARGE_256K` `maxrss_kb=13660`, `143/143` Supported, `221` total).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - Live QEMU Multiboot2+PVH `kcap_test.flow` (`6,032` B): `FloworkOS`, `IDT_OK`, `PMM_OK`, `PAGING_OK`, `SCHED_OK`, `KCAP_OK`, `KERNEL_L5_OK`.
  - Live QEMU+OVMF UEFI `uefi_hello.flow` (`1,024` B): **`UEFI_OVMF_W19=OK`**.

### 2026-12-22 — Wave 20: Opt-In `FLOW_CONFINE_ABS=1`, In-Place RMW `add/sub` Peephole & 7 Bare-Metal Intrinsics

- **Phase 5 Step 5.2 (`native_x64.flow`):** added `rt_confine_init` (90 B, exact NUL-terminated match on `FLOW_CONFINE_ABS=1`, `.bss+304`) and `rt_openat2_confined` (84 B, returning `-EACCES` on leading `'/'` when set; keeping `RESOLVE_BENEATH` on relative paths and `-ENOSYS` fallback) across `fs_read`, `fs_write_raw`, `fs_read_dir`, and `fs_rmdir_rec`. `examples/security/confine_abs_test.flow` → **`FLOW_CONFINE_ABS=OK`** (unset allows `/etc/hostname`, `=1` denies `/etc/hostname` and allows relative `ok.txt`, `=10` allows `/etc/hostname`).
- **Phase 8 Step 8.3 (`native_x64.flow`):** added in-place RMW `add/sub qword [rbp+disp32], imm8/imm32` and `add/sub qword [rbp+disp32], rax` + `jo rt_overflow` when `ph_a_3 == oa`. 3-stage fixed-point rebuild (`compiler_fc/flowc.flow` `1,609,423` B, `195` functions): stage 1 (`1,046,860` B) → stage 2 (`1,042,576` B, **`-4,284` B**) → stage 3 (`1,042,576` B, byte-identical, SHA-256 `84a4901acef81f85c2415dec446ef94feaa58539c3f2a29dfae37f5798128cb3`). Overflow traps preserved (`RMW_OVERFLOW_TRAPS=OK`).
- **Phase 7D.2 (`flow_freestanding.flow`):** added `nasm`-verified `mmio.read_u16`, `mmio.write_u16`, `mmio.read_u64`, `mmio.write_u64`, `cpu.lgdt`, `cpu.lidt`, and `cpu.iretq`. Rebuilt `FLOW-CODE/bin/flow_freestanding` (**`61,478` B**, SHA-256 `0ac1ca13b2d17f1c17011934d4ebceb1eb855cae2d5a8672a2e7de272a4d26bf`); `examples/kernel/hw_intrinsics_test.flow`: `4,562` B ELF64, `466` B flat, `0` syscall bytes (`HW20_SYSCALL_ZERO=OK`), exact `objdump` output. Total `bin/` = **`1,420,841` B**.
- **Solo Benchmark (`sh FLOW-CODE/scripts/bench.sh`, Wave 20 `flowc` `1,042,576` B — all-time fastest medians):**
  - `int_sum`: `compile_ms=6.01`, `size_b=4511`, `med_ms=21.42`, `mean_ms=21.95`, `rss_kb=12156`
  - `mix_loop`: `compile_ms=6.17`, `size_b=4622`, `med_ms=10.71`, `mean_ms=10.72`, `rss_kb=12156`
  - `str_churn`: `compile_ms=8.09`, `size_b=4788`, `med_ms=73.50`, `mean_ms=74.01`, `rss_kb=13280`
  - `struct_scan`: `compile_ms=6.01`, `size_b=4758`, `med_ms=45.03`, `mean_ms=46.03`, `rss_kb=12156`
  - `list_build`: `compile_ms=7.94`, `size_b=5327`, `med_ms=16.63`, `mean_ms=17.00`, `rss_kb=12156`
- **Final Verification Gates (ALL PASS):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (SHA256SUMS `8/8`, W^X `8/8`, fixed-point `1,042,576` B byte-identical, Phase 1 `11/11`, Phase 2 `56/56`, Phase 3 `out=27`, GC `400k` `maxrss_kb=12300`, `kernel.elf` `4,541` B).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`68/68` examples, `GC_LARGE_256K` `maxrss_kb=13288`, `143/143` Supported, `221` total).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - Live QEMU Multiboot2+PVH (`MB2_PVH_W20=OK`) & QEMU+OVMF UEFI (`UEFI_OVMF_W20=OK`).

### 2026-12-22 — Wave 21: Full `FLOW_CONFINE_ABS=1` Filesystem Confinement & 6 Bare-Metal Intrinsics

- **Phase 5 Step 5.2 (`native_x64.flow`):** added shared `nasm`-verified `rt_path_confined(rdi=cstr)` (36 B, returns `-EACCES` on leading `'/'` when `.bss+304 != 0`) and wired it before syscalls across all 6 remaining `fs.*` helpers (`emit_rt_fs_stat_mode`, `emit_rt_fs_metadata`, `emit_rt_fs_remove`, `emit_rt_fs_rename` for both `dst` and `src`, `emit_rt_fs_create_dir_all`, and `emit_rt_fs_rmdir_rec` before `sys_lstat`). 3-stage fixed-point rebuild (`compiler_fc/flowc.flow` `1,613,437` B, `195` functions): **`1,045,989` B** byte-identical, SHA-256 `b1b6f34783041cfc7428928c6982782ef9017eec0fd4edb9c0c080e7100fc882`.
- **Security Test (`examples/security/confine_abs_all_test.flow`):** **`ALL_CONFINE_ABS_FS_CHECKS=PASS` (`27/27`)** — denied all absolute `exists`, `is_file`, `is_dir`, `metadata`, `read`, `write`, `read_dir`, `remove`, `rename` (src & dst), `mkdir`, and `rmdir` under `FLOW_CONFINE_ABS=1` with zero side effects; allowed absolute paths when unset or `=10`; allowed relative paths under `=1`.
- **Phase 7D.2 (`flow_freestanding.flow`):** added 6 `nasm`-verified bare-metal intrinsics (`cpu.cr0_read`, `cpu.cr0_write`, `cpu.cr4_write`, `cpu.sgdt`, `cpu.sidt`, `cpu.int3`). Rebuilt `FLOW-CODE/bin/flow_freestanding` (**`62,827` B**, SHA-256 `cdd016dab4b186bb97afaaabee8dbf44fb5f03445f8650a88d3115bf3654a1e0`); `examples/kernel/hw_intrinsics_test.flow`: `4,598` B ELF64, `502` B flat, `0` syscall bytes (`HW_INTRINSICS_W21=OK`), `objdump` verified. Total `bin/` = **`1,425,603` B**.
- **Final Verification Gates (ALL PASS):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (SHA256SUMS `8/8`, W^X `8/8`, fixed-point `1,045,989` B byte-identical, Phase 1 `11/11`, Phase 2 `56/56`, Phase 3 `out=27`, GC `400k` `maxrss_kb=13852`, `kernel.elf` `4,541` B).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`68/68` examples, `GC_LARGE_256K` `maxrss_kb=16280`, `143/143` Supported, `221` total).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - Live QEMU `7.2.22` Multiboot2+PVH `kcap_test.flow` (`6,032` B): `FloworkOS`, `IDT_OK`, `PMM_OK`, `PAGING_OK`, `SCHED_OK`, `KCAP_OK`, `KERNEL_L5_OK`.
  - Live QEMU+OVMF `2022.11` UEFI `uefi_hello.flow` (`1,024` B): printed `FloworkOS` on `COM1` and returned cleanly to BDS.

### 2026-12-22 — Wave 25: Batch B4a (`#004`, `#018`, `#034`, `#045`, `#046`, `#047` → `158/221 SUPPORTED`)
- **Compiler (`compiler_fc/main.flow` + `scripts/gen-flowc.py`):** added quote-safe preprocessor passes (`B4.1`–`B4.3`) and `dir_of_path` propagation with zero new `.flowc` opcodes and zero `native_x64.flow` edits. Replaced `option.some`/`option.none` constructors inside `b4_try_eval_int`/`b4_try_eval_str` with `list<string>` (0/1 elements) for Slice 4 self-hosting compatibility. Guarded piped `<buf> -> fmt.format "<tmpl>"` so LHS must be a valid identifier and RHS must start with a quote; ensured `fmt.format` updates target buffer in place when no trailing pipe is given.
- **Self-Hosting Fixed Point:** `gen-flowc.py` emitted `1,828,297` B (`217` compiler functions). 3-stage native rebuild (`stage1 = stage2 = stage3`): **`1,168,631` B** byte-identical, SHA-256 `07c23eea0a3c96c966253c1da8f433809f946a0ac288b48fd327de76bea13ee8`. Total `bin/` = **`1,548,245` B**.
- **Feature Tests (`examples/phase2/60-batch4a-comptime-fmt.flow` + `b4a_banner.txt`):**
  - Positive runs (default `env=dev` and `FLOW_BUILD_TAG=w25`) printed exact output including `total=20`, `ratio=1.5`, `enabled=true`, `full=FC-B4A`, `joined=[FC-B4A]`, `banner=FlowCode B4a price=$100`, `sum_ids=23`, `desc=FC-B4A#10:FC`, `rid=10`, `fmt_buf=A=000a;B=FC-B4A`, `fmt_buf2=A=000a;B=FC-B4A;C=0014`, `wrote=14`, `read=[FC-B4A]:0014`, `BATCH4A_OK`.
  - Bytecode folding check confirmed `FC-B4A`, `[FC-B4A]`, and `price=$100` present with zero `comptime.concat` / `comptime.include_str` markers.
  - Negative tests: **`12/12` rejected** (`cyclic_alias`, `cyclic_const`, `div_zero`, `overflow`, `mutate_set`, `mutate_arrow`, `mutate_take`, `include_traversal`, `include_abs`, `env_forbidden`, `env_missing`, `fmt_bad_spec`).
- **Benchmarks (`sh FLOW-CODE/scripts/bench.sh`):** `int_sum` `5.95 ms` / `4,501` B / `19.06 ms`, `mix_loop` `6.48 ms` / `4,612` B / `26.93 ms`, `str_churn` `8.12 ms` / `4,778` B / `78.27 ms`, `struct_scan` `7.99 ms` / `4,748` B / `51.20 ms`, `list_build` `9.02 ms` / `5,317` B / `17.93 ms`.
- **Verification Gates:**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `59/59`, Phase 3 `out=27`, GC `400k` `maxrss_kb=14248`, `kernel.elf` `4,541` B).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.

### 2026-12-22 — Wave 32: `#213` C ABI Primitive Scalar Types & Self-Hosted WASM Bitwise / Linear-Memory Heap (`179/221 SUPPORTED`)

- **Compiler (`compiler_fc/main.flow`):** extended `@c_abi_type_width` and `@c_abi_type_align` with 17 Linux `x86_64` LP64 C ABI scalar types (`c_char`, `c_schar`, `c_uchar`, `c_bool`, `c_short`, `c_ushort`, `c_int`, `c_uint`, `c_float`, `c_long`, `c_ulong`, `c_longlong`, `c_ulonglong`, `c_size_t`, `c_ssize_t`, `c_double`, `c_void_ptr`) for `mem.size_of`, `mem.align_of`, fixed arrays, and `#[repr(C)]` structs.
- **Self-Hosting Fixed Point:** `gen-flowc.py` emitted `2,094,467` B (`231` compiler functions). 3-stage native rebuild (`stage1 = stage2 = stage3`): **`1,295,586` B** byte-identical, SHA-256 `d0e3c1964b0bafe5ef5059bb746b788be916e8605ec5aad8f2c76c70134e67e6`.
- **Self-Hosted WASM (`compiler_fc/flow_wasm.flow` → `bin/flow_wasm`):** rebuilt `40,973` B (SHA-256 `31a01cf994599a6daccf4a1d99055a893cee34b262e7e9e77d743b40225e4480`) adding bitwise `i64` ops (`&`/`band`, `bor`, `^`/`bxor`, `<<`/`shl`, `>>`/`shr`), mutable WASM global Section 6 heap pointer (`32768`), and bounds-checked `wasm_mem.alloc`/`store_i64`/`load_i64` trapping via `unreachable` when exceeding 64 KiB page 0. Total `bin/` = **`1,730,461` B**.
- **Wave 32 Checks:**
  - `examples/phase2/67-wave32-c-abi-scalars.flow` (`4,078` B) → **`WAVE32_OK`**, GCC `-std=c11 -Wall -Werror` LP64 parity `56,8,0,2,4,8,16,24,32,40,48,20`, negative tests **`4/4`** rejected.
  - `examples/wasm_selfhosted/mem_bitwise.flow` (`321` B) via `node v22.24.0` → `rc=0`, `["8","14","6","48","16","1110","WASM_W32_OK"]`; `mem_oob.flow` → WebAssembly `unreachable` trap.
  - `slint-viewer 1.19.1 --edition 1.19 --check examples/phase4/task_counter/ui/app.slint` → **`SLINT_CHECK=OK`**.
- **Mandatory Gates (ALL PASS):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `66/66`, Phase 3 `out=27`, GC `400k` `maxrss_kb=12664`, W^X `9/9`, SHA256SUMS `9/9`).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`78/78` examples, `GC_LARGE_256K` `maxrss_kb=16116`, `WAVE32=OK ex67=OK neg=4/4`, `WASM_SELFHOSTED=OK hello_bytes=291 cap_bytes=171 node_exec=True`, `SUPPORTED_179_CONFORMANCE=OK covered=179/179`, `total=221 supported=179 partial=0 deferred=42`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `./FLOW-CODE/bin/flow fmt FLOW-CODE/examples/phase1/01-hello.flow --check` → `ok`; `./FLOW-CODE/bin/flow test FLOW-CODE/examples/phase1/01-hello.flow --json` → `passed=1 failed=0`.
- **Untested / Host Limits:** `qemu-system-x86_64`, `rustc`/`cargo` (`task_counter_host`), `cmake`/`liboqs`, `valgrind`, and `AFL++` QEMU mode are not installed in this non-root container (no `sudo`). Live QEMU Multiboot2/OVMF boot, `flpk_crypto` PQC tests, and AFL++ CI remain pending/untested here.

### 2026-12-22 — Wave 33: `#211` Safe C Strings, `#220` Custom Fatal Prefix, & Self-Hosted WASM IEEE-754 `f64` (`181/221 SUPPORTED`)
- **Compiler (`compiler_fc/main.flow`, `compiler_fc/native_x64.flow`):**
  - Registered `cstr` stdlib module (`cstr.from_string`, `cstr.validate`, `cstr.len`) backed by `nasm 2.16.01`-verified conditional `rt_cstr_blob` (`424` B, `rt_live` IDs `156–158`, `Ok=1`/`Err=0` ABI tags).
  - Updated `emit_rt_debug_fail` (`161` B) to read optional `str_desc` pointer from free `.bss+312` slot (defaulting to `"runtime error: "`) and added `debug.set_fatal_prefix` (`rt_set_fatal_prefix`, `16` B, ID `155`).
- **Self-Hosting Fixed Point:** `gen-flowc.py` emitted `2,102,096` B (`231` compiler functions). 3-stage native rebuild (`stage2 = stage3`): **`1,304,839` B** byte-identical, SHA-256 `3f8238db8cada7042b16a6b4069865593ec90cee1f72135b2bd241609be04287`.
- **Self-Hosted WASM (`compiler_fc/flow_wasm.flow` → `bin/flow_wasm`):** rebuilt `43,862` B (SHA-256 `f7b4e5b23b825e98103d6672578f55dd883ea2edb78330bc4cc2ec359f6babcf`) adding bit-boxed IEEE-754 `f64` intrinsics (`wasm_f64.from_int`/`to_int`/`add`/`sub`/`mul`/`div`/`eq`/`lt`/`gt`/`print`) and `env.print_f64` import (index `3`, reusing type `0`) with `DataView` decoding in `examples/wasm_selfhosted/run.mjs`. Total `bin/` = **`1,742,603` B**.
- **Wave 33 Checks:**
  - `examples/phase2/68-wave33-cstr-fatal.flow` → **`WAVE33_OK`** (`rc=0`), `--fatal` → `CUSTOM_FATAL: boom\n` (`rc=1`), default fail → `runtime error: oops\n` (`rc=1`), binary `fs.read` interior NUL rejection → `INTERIOR_NUL_OK`.
  - `examples/wasm_selfhosted/f64_ops.flow` (`302` B) in `node v22.24.0` → `["3.5","10.5","8.5","7","8","1","1","1","WASM_W33_F64_OK"]`.
- **Mandatory Gates (ALL PASS):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `67/67`, Phase 3 `out=27`, GC `400k` `maxrss_kb=12848`, fixed-point `1,304,839` B, W^X `9/9`, SHA256SUMS `9/9`).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`79/79` examples, `GC_LARGE_256K` `maxrss_kb=15136`, `WAVE33=OK ex68=OK custom_fatal=OK default_fatal=OK interior_nul=OK wasm_f64=OK`, `WASM_SELFHOSTED=OK hello_bytes=307 cap_bytes=187 node_exec=True`, `SUPPORTED_181_CONFORMANCE=OK covered=181/181`, `total=221 supported=181 partial=0 deferred=40`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `./FLOW-CODE/bin/flow fmt FLOW-CODE/examples/phase1/01-hello.flow --check` → `ok`; `./FLOW-CODE/bin/flow test FLOW-CODE/examples/phase1/01-hello.flow --json` → `passed=1 failed=0`.
- **Untested / Host Limits:** `qemu-system-x86_64`, `rustc`/`cargo` (`task_counter_host`), `cmake`/`liboqs`, `valgrind`, and `AFL++` QEMU mode are not installed in this non-root container (no `sudo`). Live QEMU Multiboot2/OVMF boot, `flpk_crypto` PQC tests, and AFL++ CI remain pending/untested here.

### 2026-12-22 — Wave 34 & Wave 35: `os_str` (`#212`), `atomic` (`#169`), `box` (`#157`), `mem.clone_*` (`#148`), `wasm_list.*`, & Capability-Gated `net.*` TCP/UDP Sockets (`#182–#184`) (`188/221 SUPPORTED`)
- **Compiler (`compiler_fc/main.flow`, `compiler_fc/native_x64.flow`):**
  - Wave 34: registered `os_str` (`os_str.exists` → `BIT_FS=1`), `atomic`, and `box` stdlib modules; emitted `nasm 2.16.01`-verified `rt_os_str_blob` (`1,019` B, IDs `159–164`: strict RFC 3629 UTF-8 validation + `SYS_lstat` confined by `FLOW_CONFINE_ABS=1`) and `rt_atomic_box_clone_blob` (`307` B, IDs `165–173`: `mfence`/`lfence`/`lock xadd`/`lock cmpxchg`, GC-managed `box` cells, deep-copy `mem.clone_str`/`mem.clone_list`; fixed `box.set` inline `push rsi` opcode `86`).
  - Wave 35: registered `net` stdlib module with `BIT_NET = 256` in `@cap_bit`; emitted `nasm 2.16.01`-verified `rt_net_blob` (`1,399` B, IDs `174–182`, `5` `rt_alloc` patches, `Ok=1`/`Err=0` ABI tags) issuing real Linux x86-64 syscalls (`socket`/`connect`/`sendto`/`recvfrom`/`bind`/`listen`/`getsockname`/`setsockopt`/`accept4`/`close`) on `127.0.0.1` with mandatory 2s `SO_RCVTIMEO`/`SO_SNDTIMEO` and `SOCK_CLOEXEC`.
- **Self-Hosting Fixed Point:** `gen-flowc.py` emitted `2,151,415` B (`241` compiler functions). 3-stage native rebuild (`stage1 = stage2 = stage3`): **`1,356,987` B** byte-identical, SHA-256 `39c29e3420ebf1de498a8a36cb365ee012dc6787aba3ec40e0922373d5b16ca0`.
- **Self-Hosted WASM (`compiler_fc/flow_wasm.flow` → `bin/flow_wasm`):** rebuilt `54,881` B (SHA-256 `3d32868b08a67229aed809c8fded7a3c06c5904c85bb65427ff99fd9aaf26c05`) adding bounds-checked dynamic linear-memory lists (`wasm_list.new`/`len`/`get`/`set`/`push` with 2× growth, 6 mutable globals in Section 6; fixed `i64.ge_s` opcode `87 → 89`). Total `bin/` = **`1,805,770` B**.
- **Wave 34 & 35 Checks:**
  - `examples/phase2/69-wave34-osstr-atomic-box-clone.flow` → **`WAVE34_OK`** (`rc=0`); real non-UTF-8 `0xFF 0xFE` filename `os_str.exists` unconfined `true` vs `FLOW_CONFINE_ABS=1` `false` (`cap_fs` bit `1`).
  - `examples/phase2/70-wave35-net-sockets.flow` → **`WAVE35_NET_OK`** (`rc=0`), `.flowc` header cap mask `264 = 256 | 8` (`BIT_NET | BIT_IO_SHOW`).
  - `examples/wasm_selfhosted/list_ops.flow` → `["1","2","3","4","10","30","99","WASM_W34_LIST_OK"]`; `list_oob.flow` → WebAssembly `unreachable` trap; `net.tcp_listen` in WASM → `rc=-101`, `capDenied="net.tcp_listen"`.
- **Mandatory Gates (ALL PASS):**
  - `env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh` → **`12/12` PASS** (Phase 1 `11/11`, Phase 2 `69/69`, Phase 3 `out=27`, GC `400k` `maxrss_kb=14236`, fixed-point `1,356,987` B, W^X `9/9`, SHA256SUMS `9/9`).
  - `python3 FLOW-CODE/scripts/conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (`81/81` examples, `GC_LARGE_256K` `maxrss_kb=15668`, `WAVE34=OK`, `WAVE35=OK`, `WASM_SELFHOSTED=OK hello_bytes=332 cap_bytes=212 node_exec=True`, `SUPPORTED_188_CONFORMANCE=OK covered=188/188`, `total=221 supported=188 partial=0 deferred=33`).
  - `python3 FLOW-CODE/scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**.
  - `./FLOW-CODE/bin/flow fmt FLOW-CODE/examples/phase1/01-hello.flow --check` → `ok`; `./FLOW-CODE/bin/flow test FLOW-CODE/examples/phase1/01-hello.flow --json` → `passed=1 failed=0`.
- **Untested / Host Limits:** `qemu-system-x86_64`, `rustc`/`cargo` (`task_counter_host`), `cmake`/`liboqs`, `valgrind`, and `AFL++` QEMU mode are not installed in this non-root container (no `sudo`). OS threads requiring thread-safe GC, borrow checker/lifetimes, raw unsafe memory, `async`/`await`, FFI call syntax, and `catch_fatal` remain honestly deferred.


### 2026-12-24 — Wave 52 Follow-Up: Patch Applied, Fallback `| call alias` Fixed, Fuzz Smoke & Conformance Verified

- **Compiler Source (`compiler_fc/main.flow` → `compiler_fc/flowc.flow`):**
  - Applied `patches/wave52_025_named_closure_and_fastpath.patch` (1-line offset adjusted): arrow-expression joining in `@b4c_is_callback_alias`, fast-path guards in `@b4c_preprocess_named_closures` / `@b4c_inline_closure_passes` / `@b4c_preprocess_closures`, and removed unreachable loop after `current_source -> back`.
  - Fixed standalone fallback callback support (`| call alias <args>`) in `@b4c_is_callback_alias` and `@b4c_preprocess_named_closures` targeting `examples/phase2/83-wave52-named-closure-fallback-call.flow`.
  - Regenerated `compiler_fc/flowc.flow` via `python3 scripts/gen-flowc.py`.
- **Tooling Portability (`scripts/fuzz_smoke.py`, `scripts/conformance.py`, `scripts/verify.sh`):**
  - Auto-detected repo root (`FlowCode/` or `FLOW-CODE/`) so verification harnesses run directly inside `FlowCode/`.
- **Verified Results (this container, `4.19.0-gvisor`, `gcc 12.2.0`, `python 3.11.2`, `node v22.24.0`):**
  - `sha256sum -c bin/SHA256SUMS` → **`9/9 OK`** (`1,978,125` B).
  - `FLOWCODE_FFI_EMBED=PASS` (`gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror -fsanitize=address,undefined`).
  - `env -i PATH=/usr/bin:/bin python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 counts={'parser': 60, 'flowc_bin': 60, 'flpk_bin': 60, 'freestanding': 40} crashes=0 FUZZ_SMOKE=PASS`**.
  - `env -i PATH=/usr/bin:/bin python3 scripts/conformance.py` → **`SUPPORTED_193_CONFORMANCE=OK covered=193/193`**, **`WASM_SELFHOSTED=OK`**, **`FEATURE_MATRIX total=221 supported=193 partial=1 deferred=27`**. Single failing example against the *old* prebuilt `bin/flowc` is `phase2/83-wave52-named-closure-fallback-call.flow` (awaiting native rebuild of `bin/flowc`).
- **Pending Host Action (Honest Gate):**
  - Rebuilding `compiler_fc/flowc.flow` (`38,467+` lines) with the *unpatched* prebuilt `bin/flowc` hits `O(n^2.3)` scaling under gVisor (`n=1000` `176 ms`, `n=2000` `900 ms`, `n=4000` `4,129 ms`, `n=8000` `22,034 ms`). Therefore `bin/flowc`, `bin/SHA256SUMS`, and `#025` status (`PARTIAL`) were **not** modified here; run the double fixed-point rebuild on a native Linux host or GitHub Actions CI before flipping `#025` to `SUPPORTED`.

### 2026-12-24 — `flow_debug` VM `FallbackCall` (Opcode 32) Fix & Rebuild

- **Fix (`compiler_fc/flow_debug.flow`):** added opcode `32` (`FallbackCall`) handler before `tag == 33` matching `native_x64.flow`'s `Call` ABI (`target=(oa, ob)`, `argc=oc`, LIFO-reversed argument pop, frame push with `fr_cbop=0`, bounds/underflow guards) and added `tag != 32` to the caller-IP overwrite guard.
- **Rebuilt binary:** `bin/flow_debug` rebuilt natively (`14.28s`) to **`167,656` B** static W^X ELF64 (SHA-256 `c2aeb6fb4c684aee243a876cf9ec266d9c8a21da93cb8bd62d2cb90b2c423cf1`; `LOAD R E` + `LOAD RW`, no dynamic section). Total `bin/` = **`1,979,010` B** (`sha256sum -c bin/SHA256SUMS` → **`9/9 OK`**).
- **Native-vs-VM Parity:** **`7/7 PASS`** (`0_args`=`42`, `1_arg_literal`=`12`, `2_args_order`=`37`, `3_args_order`=`249`, `found_skips_fb`=`20`, `wave52_preprocessed`=`5`, `nested_frame_and_after`=`47\n11`), plus string fallback via `text.append` = `'miss:8!'` on both native and VM. Prior `bin/flow_debug` failed with `runtime error: unsupported opcode in flow_debug VM: FallbackCall`.
- **Note:** `r -> io.show` directly on a `string`-returning `FallbackCall` still prints a raw pointer under the *unpatched* native `bin/flowc` (`140362097037664`) while `flow_debug` prints `miss:8`; `conformance.py` shows no regressions (`DEBUG_VM_PARITY=OK`, `SUPPORTED_193_CONFORMANCE=OK covered=193/193`, `WASM_SELFHOSTED=OK`, `FEATURE_MATRIX total=221 supported=193 partial=1 deferred=27`; only `phase2/83-wave52-named-closure-fallback-call.flow` still fails against the unpatched `bin/flowc`).

### 2026-12-24 — `flow_debug` `BindError` (Opcode 38) + Implicit-Return Frame Fix, CI Tooling & B6 RFC

- **Fix (`compiler_fc/flow_debug.flow`):** handled `tag == 38` (`BindError`) alongside `tag == 3` (`StoreLocal`), matching `native_x64.flow:16410`; added missing `remove_last` calls for `fr_cbop`, `fr_cbwrap`, `fr_cba`, `fr_cbi`, `fr_cbo`, and `fr_cbstore` in implicit return unit (`L786`).
- **Rebuilt binary:** `bin/flow_debug` rebuilt natively to **`168,151` B** static W^X ELF64 (SHA-256 `8b57bfc6f42a09acaabd6db1786f97c65a62b1f61f3bd5174a402458c24ac72f`); total `bin/` = **`1,979,505` B** (`sha256sum -c bin/SHA256SUMS` → **`9/9 OK`**).
- **Verified tests:**
  - `bind_error_err` (`10 -> math.clamp 5 0 | fail problem`): old VM failed with `runtime error: unsupported opcode in flow_debug VM: BindError`; rebuilt VM prints `'invalid clamp bounds\ndone'` (rc `0`). Note: existing VM `math.clamp` error message string differs from native's `'RangeError { message: minimum exceeds maximum }'`.
  - `bind_error_ok`: exact parity (`'ok'`).
  - `implicit_ret_then_map`: exact parity (`'[2, 4, 6]'`).
  - `fallback_2args` (`'37'`) & `fallback_wave52` (`'5'`): exact parity regression PASS.
  - `conformance.py`: zero regressions (`SUPPORTED_193_CONFORMANCE=OK covered=193/193`, `WASM_SELFHOSTED=OK`, `FEATURE_MATRIX total=221 supported=193 partial=1 deferred=27`).
- **Tooling & Docs:** added `scripts/rebuild_flowc.sh` (`sh -n` OK) and `doc/B6_MEMORY_TRAITS_RFC.md` (draft 3-tier plan; no `FEATURE_MATRIX.md` status flipped). Hosted `.github/workflows/verify.yml` automation remains open.

### 2026-12-24 — `flow_debug` `option.*` Helpers & `math.clamp` Error Parity

- **Fix (`compiler_fc/flow_debug.flow`):** aligned `math.clamp` error string to `'RangeError { message: minimum exceeds maximum }'`; added `option.unwrap_or_default_int`, `option.ok_or`, and `option.expect`.
- **Rebuilt binary:** `bin/flow_debug` rebuilt natively to **`171,921` B** static W^X ELF64 (SHA-256 `666e43e97f7b1de1bd4c7fb0daca00ec0d2dd127f440816fbabb83002b683696`); total `bin/` = **`1,983,275` B** (`sha256sum -c bin/SHA256SUMS` → **`9/9 OK`**).
- **Verified tests:**
  - `examples/phase2/74-wave40-closure-callbacks.flow`: full native-vs-VM parity (`rc=0`).
  - `bind_error_err`: exact byte-for-byte parity (`'RangeError { message: minimum exceeds maximum }\ndone'`).
  - `uod_none` (`'0'`), `uod_some` (`'42'`), `ok_or_some` (`'7'`), `ok_or_none` (`'miss'`), `expect_some` (`'9'`): exact native-vs-VM parity; `expect_none_neg`: exits `1` with `'runtime error: runtime error: custom boom'` (existing `debug.fail` double-prefix convention).
  - Phase 1+2 VM sweep: **`40/93` passing** (up from `39/93`); `conformance.py`: zero regressions (`SUPPORTED_193_CONFORMANCE=OK covered=193/193`).
  - `sh scripts/check_cli_starter.sh`: **`CLI_STARTER_E2E=PASS`**.

### 2026-12-24 — `flow_debug` `MakeMap` (Opcode 6) & Map Stdlib Helpers (41/41 Opcodes)

- **Fix (`compiler_fc/flow_debug.flow`):** added `mk_ids` string-key table decoding for `tag == 6`, value-copy map arena (`mp_off`, `mp_len`, `me_key`, `me_k`, `me_i`, `me_s`, `kind=7`), `tag == 6` VM handler, `kind=7` support in `collections.count`/`is_empty`, and map helpers `contains_key`, `get`, `get_or`, `put`, `drop`, `keys`, `values`. All **41/41** opcodes defined in `@opcode_name` are now implemented in the VM loop.
- **Rebuilt binary:** `bin/flow_debug` rebuilt natively to **`186,713` B** static W^X ELF64 (SHA-256 `49d0ccc4fef89712164a30ea5504c08dda318666ef8de2c2f19ea445aba3be19`); total `bin/` = **`1,998,067` B** (`sha256sum -c bin/SHA256SUMS` → **`9/9 OK`**).
- **Verified tests:**
  - `examples/phase1/06-map.flow` (`'Ayu'`) and `examples/phase2/06-maps.flow` (`true`, `false`, `3`, `5`, `1`, `0`, `count`, `other`, `3`, `4`): exact native-vs-VM parity (`rc=0`).
  - `extra_map_ops` (`put` overwrite/append, value-copy immutability, `drop` missing/existing, `contains_key`, `get_or`, `count`): exact parity (`'2\n20\n2\n3\n3\n0\nfalse\ntrue'`); VM `map_is_empty`: `'false\ntrue'`.
  - Phase 1+2 VM sweep: **`42/93` passing** (up from `39/93` → `40/93` → **`42/93`**); `conformance.py`: zero regressions (`SUPPORTED_193_CONFORMANCE=OK covered=193/193`).
  - Note: `examples/phase2/28-value-copy.flow` now passes `MakeMap` and stops at unimplemented `debug.format`.




