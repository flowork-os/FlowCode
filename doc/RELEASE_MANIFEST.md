# FlowCode Release Binary Manifest

Active self-hosted Linux `x86_64` toolchain persisted in `FLOW-CODE/bin/` (**9 static W^X ELF64 binaries**, total **`2,175,858` B**). The current baseline includes Waves 39–79 closure callbacks and captured file-handle lifecycle policy, typed/returned closures, bounded structural returns, homogeneous list/map storage, multi-integer WASM captures and bounded direct-local WASM closure map/list storage, the existing Wave 52 VM opcode/runtime support, Step 7D.2, and freestanding raw-memory primitives; inventory status remains `193/221 SUPPORTED`, `1 PARTIAL`, `27 DEFERRED`.

Current release baseline verified on **`2026-12-26`** via:
- `scripts/verify.sh` passed **`12/12`** (Phase 1 **`11/11`**, Phase 2 **`100/100`**) including a byte-identical fixed-point `flowc` rebuild (**`1,493,819` B**); full conformance passed **`112/112`** examples plus **`193/193`** supported probes, including WASM closure storage checks for maps and lists.
- `env -i PATH=/usr/bin:/bin python3 scripts/fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**
- `./bin/flow fmt examples/phase1/01-hello.flow --check` and `./bin/flow test examples/phase1/01-hello.flow --json` → **PASS** (`1/1`)
- `sha256sum -c bin/SHA256SUMS` → **`9/9 OK`** and static W^X ELF64 checks → **`9/9 OK`**; `bin/flowc` is `1,493,819` B (SHA-256 `b5bf999cf32d83011bf66b784b2c9c8616744ec31d92db91a179f20a31b7c81b`), `bin/flow_wasm` is `117,847` B (SHA-256 `f750b980640f336ac56b546adc3cb27b66ef84f44b689d08a40943123152c541`), `bin/flow_debug` is `280,029` B (SHA-256 `598497212955f5f86ee25c9815d8ca8392ed04f28b57e52ef978f6c32ba5149f`), and the nine binaries total `2,175,858` B
- Wave 39 `FLOW-CODE/examples/phase2/73-wave39-closure-callbacks.flow` → **`[10, 20, 30]`, `factor`, `[3, 4]`, `15`** (`8,733` B ELF64; `map`/`filter`/`fold`, explicit typed `move` captures; implicit capture, missing `move`, and use-after-move rejected)
- Wave 40 `FLOW-CODE/examples/phase2/74-wave40-closure-callbacks.flow` → **`6`, `true`, `2`** (`5,717` B ELF64; `Option.map`, `Result.map_err`, and `Result.and_then` closure callbacks with move captures; invalid `map_err` and `and_then` return types rejected)
- Wave 41 `FLOW-CODE/examples/phase2/75-wave41-closure-pipeline-body.flow` → **`7`** (`4,704` B ELF64; a captured `Result.and_then` closure body evaluates a multi-stage pipeline through `math.clamp`)
- Wave 42 `FLOW-CODE/examples/phase2/76-wave42-filter-map-closure.flow` → **`[2, 4, 6]`** (`7,894` B ELF64; captured-list `filter_map` closure retains `Some`, skips `None`, and rejects a native callback returning a non-Option value)
- Wave 43 `examples/phase2/77-wave43-for-each-closure.flow` → **`13`, `11`, `12`** (`4,444` B ELF64; explicit move capture, ordered side effects, empty-input no-op; rejects a closure without an element parameter; remains compatible with Wave 44 validation)
- Wave 44 named `for_each` unit callback → **`1`, `2`**; rejects named and inline callbacks returning `int` with `for_each callback must return unit`
- Wave 45 `FLOW-CODE/examples/phase2/78-wave45-named-reusable-closure.flow` → **`[3, 6]`, `[9, 12]`, `9`** (`8,511` B ELF64; local named move-capture callbacks reused by `map` and `fold`; rejects use-after-move, missing `move`, extra callback arguments, and ordinary-value alias use)
- Wave 47 `FLOW-CODE/examples/phase2/79-wave47-named-closure-option-result.flow` → **`6`, `true`, `true`, `true`, `2`, `true`** (`6,225` B ELF64; named move-capture closures at `Option.map`, `Result.map_err`, and `Result.and_then`, with native/VM parity including unmatched variants)
- Wave 48 `FLOW-CODE/examples/phase2/80-wave48-named-closure-collections.flow` → **`[2, 4]`, `[2, 4]`, `7`, `8`, `[]`, `[]`** (`9,963` B ELF64; named move-capture closures at `filter`, `filter_map`, and `for_each`, including empty-input behavior and native/VM parity)
- Wave 49 `FLOW-CODE/examples/phase2/78-wave45-named-reusable-closure.flow` → **`[3, 6]`, `[9, 12]`, `9`** (native/VM parity for list `MapCall` and `FoldCall` with captured reusable closures; empty-list fold separately preserves accumulator `5`)
- Wave 50 `FLOW-CODE/examples/phase2/81-wave50-closure-move-pipeline.flow` → **`[4, 5, 6]`** (positive control for using later pipeline stages after the closure; conformance also rejects using the moved capture in a later stage on the same statement)
- Wave 51 `FLOW-CODE/examples/phase2/82-wave51-multiple-inline-closures.flow` → **`[4, 5]`** (`7,991` B ELF64, SHA-256 `434ccb4b11680d046777e5e4fb20ba4bedff6fdf7d8bc63cba56798a49b263f8`; native/VM parity for inline `map` and `filter` closures in one pipeline; later reuse of an earlier moved capture is rejected)
- Wave 56 `examples/phase2/88-closure-callback-parameter-ops.flow` → **`[12, 23]`, `[2, 4]`, `1!`, `2!`, `3!`, `36`, `6`** (native/VM parity for typed closure parameters used by `filter`, `filter_map`, `for_each`, and captured/empty-environment `fold`)
- Wave 57 `examples/phase2/89-closure-callback-parameter-option-result.flow` → **`Some(12)`, `Err("mapped error: ")`, `3`** (native/VM parity for typed closure parameters used by `Option.map`, `Result.map_err`, and `Result.and_then`; string error formatting; non-closure and extra-callback-argument negatives)
- Wave 60 `examples/phase2/91-structural-closure-callback.flow` → **`[11, 12, 13]`, `[2, 4, 6]`** (native/VM parity for two concrete closure environments sharing `fn(int) -> int`; structural argument-type and arity mismatch negatives)
- Wave 61–62 `examples/phase2/91-structural-closure-callback.flow` → native/VM parity for scalar and captured `list<int>` callback returns; `scripts/conformance.py::run_structural_closure_callable_checks` accepts a float scalar return signature and rejects scalar mismatches and unsupported `list<bool>`, `list<string>`, and `list<float>` callback return signatures. Other aggregate callback return checking remains open.
- Wave 65 `examples/phase2/91-structural-closure-callback.flow` → native/VM parity for captured `list<bool>` and native execution for `list<float>` after a successful `flowc check`; conformance rejects bool/float mismatches and unsupported nested `list<list<int>>`. Float VM execution was unavailable at Wave 65; Wave 67 later added closure-value transport/formatting parity, while arithmetic/comparison remain unsupported.
- Wave 66 `examples/phase2/91-structural-closure-callback.flow` → native/VM parity for structural `list<list<int>>` callback returns (`[[[7]], [[7]]]`); conformance rejects a `list<int>`/`list<list<int>>` mismatch and explicitly rejects deeper nested returns.
- Wave 67 `examples/phase2/93-wave67-float-closure-vm.flow` → native/VM parity for captured scalar and `list<float>` closure values, repeated invocations, negative values, and formatting; conformance rejects a mismatched scalar return and verifies explicit VM diagnostics for float arithmetic/comparison. `flow_debug` supports float value transport/formatting, not arithmetic/comparison.
- Wave 68 `examples/phase2/91-structural-closure-callback.flow` → native/VM parity for nested captured string, bool, and float callback returns; conformance rejects three nested-element mismatches and all four primitive depth-three signatures.
- Wave 69 `examples/phase2/94-wave69-option-closure-returns.flow` → native/VM parity for structural `Option<int>` callback returns (`Some`/`None`, payload preservation, repeated invocation after maker return); conformance rejects an `Option<string>` payload mismatch and explicitly rejects bool, string, float, aggregate, and deeper aggregate Option signatures.
- Waves 70–71 `examples/phase2/95-wave70-result-closure-returns.flow` → native/VM parity for selected `Result` callback returns, including Ok/Err formatting, direct/forwarded returns, same-payload branches, captured/repeated callbacks; conformance rejects differing Result value/error branch payloads, callback error payload mismatch, and unsupported signatures.
- Wave 72 `examples/phase2/96-wave72-option-closure-payloads.flow` → native/VM parity for `Option<int>`, `Option<string>`, and `Option<bool>`; Some/None, payload output, maker-return escape, and repeated invocation pass. Conformance rejects mismatches and explicitly rejects `Option<float>` and unsupported aggregate/deeper payloads.
- Wave 73 `examples/phase2/97-wave73-closure-struct-return.flow` → native/VM parity for escaped callbacks returning `#ClosurePoint` with `int`, `string`, and `list<string>` fields; exact identity negative and captured-list alias-rebinding coverage pass. `examples/phase2/96-wasm-first-class-closure.flow` → eight-value native/VM/WASM parity for integer captures, returned/repeated closures, and typed callback parameters; five unsupported/mismatch cases are rejected.
- Wave 75 `examples/phase2/98-wave75-closure-map-storage.flow` → native/VM parity for homogeneous closure-map insertion, direct aliases, `collections.get_or` retrieval, and invocation after 10,000 churn iterations; four map mismatch/invalid-source negatives pass. `flow_debug` now initializes maps through `collections.map_new`.
- Wave 76 `examples/phase2/96-wasm-first-class-closure.flow` → 10-value native/VM/Node-WASM parity for closures with multiple moved integer captures, returned/repeated invocation, and typed callback parameters; seven unsupported/mismatch cases are rejected. As of Wave 76, WASM closure storage and non-integer captures were not supported; Waves 78–79 add bounded direct-local map/list storage.
- Wave 78 `examples/wasm_selfhosted/closure_map_storage.flow` → Node-WASM output `11`, `14`, `15` after returned-closure storage, map growth, retrieval, and repeated invocation; two closure/non-closure map mismatch negatives are rejected. At Wave 78, list storage was still open; Wave 79 adds a bounded direct-local list subset. Native/VM parity, aliases/parameters, and non-integer captures remain open.
- Wave 79 `examples/wasm_selfhosted/closure_list_storage.flow` → Node-WASM output `11`, `14`, `15` after returned-closure storage, list growth, element replacement, retrieval, and repeated invocation; three closure/non-closure list mismatch negatives are rejected. Native/VM parity, aliases/parameters, and non-integer captures remain open.

### Previously verified feature-specific checks (2026-12-22)

- Wave 38 `FLOW-CODE/examples/phase2/72-phase8-flat-simd.flow` → **`PHASE8_FLAT_SIMD_OK`** (`8,861` B ELF64, `flat_i64=OK`, `sse2=OK`, `neg=5/5`, `r13_fuel=98`, `caps_extra=0`)
- Wave 37 `FLOW-CODE/examples/phase2/71-wave37-rc-refcell.flow` → **`WAVE37_OK`** (`11,692` B ELF64, `rc_excl=OK`, `rc_drop=OK`, `refcell_borrow=OK`, `caps_extra=0`)
- Wave 36 `bin/flow_pkg` + `tools/flpk_crypto/flowpkg_ed25519`: `FLPK` v2 Ed25519 sign/verify/inspect/unpack, fail-closed missing key, downgrade rejection, tamper rejection, untrusted/revoked key rejection (`flpk_ed25519_sig=True`)
- Wave 36 `bin/flow_wasm` + `node v22.24.0`: `obj_ops.flow`, `map_ops.flow`, `gc_ops.flow`, and `3/3` trap tests (`gc_uaf.flow`, `map_missing.flow`, `obj_oob.flow`)
- `FLOW-CODE/examples/phase2/70-wave35-net-sockets.flow` → **`WAVE35_NET_OK`** (TCP/UDP loopback echo, cap bit `256`, invalid-port/fd errors) + `wasm_net_deny` (`rc=-101`, `capDenied="net.tcp_listen"`)
- `FLOW-CODE/examples/phase2/69-wave34-osstr-atomic-box-clone.flow` → **`WAVE34_OK`** + non-UTF-8 `0xFF 0xFE` filename `os_str.exists` unconfined (`true`) vs `FLOW_CONFINE_ABS=1` (`false`) + cap bit `1`
- `FLOW-CODE/examples/wasm_selfhosted/list_ops.flow` (`["1","2","3","4","10","30","99","WASM_W34_LIST_OK"]`) & `list_oob.flow` (`unreachable` trap), `f64_ops.flow` (`["3.5","10.5","8.5","7","8","1","1","1","WASM_W33_F64_OK"]`), `hello.flow` (`362` B), `cap_deny.flow` (`242` B), `mem_bitwise.flow`, & `mem_oob.flow` via `bin/flow_wasm` & `node v22.24.0`
- `FLOW-CODE/examples/phase2/68-wave33-cstr-fatal.flow` → **`WAVE33_OK`** + `--fatal` (`CUSTOM_FATAL: boom\n`, rc `1`) + default prefix (`runtime error: oops\n`, rc `1`) + binary `fs.read` interior-NUL rejection (`INTERIOR_NUL_OK`)
- `slint-viewer 1.19.1 --edition 1.19 --check FLOW-CODE/examples/phase4/task_counter/ui/app.slint` → **`SLINT_CHECK=OK`**

## Active Binaries (`bin/SHA256SUMS`)

| Binary | Size (B) | SHA-256 | Role |
|---|---:|---|---|
| `flow` | 17,819 | `2f85256b37878a56ba9115fb6cec2878a0cf25b1e7d91d09d06f1333f4733fc3` | Unified CLI (`build`, `run`, `check`, `emit`, `fmt`, `test`, `debug`, `pkg`, `lsp`, `freestanding`, `version`) with `FLOW_BIN_DIR` sibling resolution |
| `flowc` | 1,493,819 | `b5bf999cf32d83011bf66b784b2c9c8616744ec31d92db91a179f20a31b7c81b` | Self-hosted compiler, `.flowc` v1/v2 emitter, x86-64 ELF64 codegen, Phase 8.3–8.8 opts, Waves 28–38 features, Waves 39–77 closures including homogeneous map/list storage, revocable file-handle captures, and bounded integer WASM closure support |
| `flow_fmt` | 17,227 | `9c1a91ff8c708f0356b98e3d61413076552335c79a328933744d8eaae268c405` | Deterministic 4-space formatter (`--check`, `--write`, `--stdout`) |
| `flow_test` | 25,147 | `e6e3926febaacf114d0e71bb4faf0d83918cf5e8ad0e9fe7054acec016568a9e` | Native test runner (`--flowc`, `--json`, `#[test]` / `@test_*` discovery) |
| `flow_debug` | 280,029 | `598497212955f5f86ee25c9815d8ca8392ed04f28b57e52ef978f6c32ba5149f` | Bytecode inspector, disassembler, VM runner covering all 41/41 opcodes incl. `MakeMap` (6), map initialization via `collections.map_new`, closure-map value transport, `@vm_fmt_val`/`debug.format`, float closure-value transport/formatting, expanded stdlib operations, callback ops, debugger, and symbolication |
| `flow_lsp` | 60,837 | `0e10ca801f13148055fe570514756a39d65b2b917205b5d0d1465d86190329b0` | Zero-dependency JSON-RPC 2.0 Language Server over stdio |
| `flow_pkg` | 56,753 | `ae9fc66ac8b73a8f834243b7f2a72a689a442326bbeb0cc7902f9872c879b17f` | Deterministic `FLPK` v2 packager (SHA-256 + audited `--pubkey`/`--trust`/`--verifier` Ed25519 signature verification helper protocol, downgrade/tamper/revocation rejection, legacy v1 compat, default-deny caps, `--interface-only`) |
| `flow_freestanding` | 106,380 | `65ba94318f442e9bf34e6538d896383bf87541a116ee6a64aa87ddbdba12f68b` | `@no_std` / `@kernel` Multiboot2 + PVH ELF64, UEFI PE32+ (`--uefi`), and `--flat` compiler (`@global` bindings, isolated `ptr.*` / `mem.copy` / `mem.move`, `@packed struct`, full Step 7D.2 `idt`/`pmm`/`paging`/`sched`/`kcap`/`pic`/`pit`/`pci`/`ring3`/`preempt`/`ps2`/`rtc`/`ata` selftests, 0 OS syscalls) |
| `flow_wasm` | 117,847 | `f750b980640f336ac56b546adc3cb27b66ef84f44b689d08a40943123152c541` | Self-hosted WebAssembly v1 compiler (`compiler_fc/flow_wasm.flow`, zero Rust/stage-0 dependency; functions, `i64` ops, `wasm_f64.*`, `wasm_mem.*`, `wasm_list.*`, Wave 36 object/map/GC operations, and bounded multi-`int`-capture closures with direct-local map/list storage) |

## Verification Gate Summary (`scripts/verify.sh`)

- `[1/12]` `sha256sum -c bin/SHA256SUMS`: `9/9 OK`
- `[2/12]` Static W^X ELF64 header check (`readelf -lW -dW`): `9/9 OK` (no `RWE`, no dynamic section)
- `[3/12]` Fixed-point self-hosting rebuild (`flowc build compiler_fc/flowc.flow --native`): byte-identical (`1,493,819` B)
- `[4/12]` Unified `flow` CLI subcommands: `OK`
- `[5/12]` Phase 1 compile+run sweep: `11/11 OK`
- `[6/12]` Phase 2 compile+run sweep: `100/100 OK`
- `[7/12]` Phase 3 enum/match (`01-enum-match.flow`): `OK` (`out=27`)
- `[8/12]` Conservative Mark-Sweep GC (`400k` small churn): `rc=0`, `maxrss_kb=10116`
- `[9/12]` `flow fmt --check` (`11/11`) + `flow test --json`: `OK`
- `[10/12]` `flow debug` VM parity + `flow lsp` JSON-RPC stdio: `OK`
- `[11/12]` `flow freestanding` Multiboot2 + PVH ELF64 + negative `@no_std` check: `OK`
- `[12/12]` `flow pkg` `FLPK` v2 deterministic pack/inspect/verify/unpack: `OK`

Note: `compiler_fc/flowc.flow` is `2,404,858` B (`40,270` lines, 245 compiler functions) generated by `scripts/gen-flowc.py`. Always rebuild it using `bin/flowc` (or `bin/flow`). Historical bootstrap records live separately in `archive/`.
