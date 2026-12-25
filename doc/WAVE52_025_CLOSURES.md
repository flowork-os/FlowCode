# Waves 52–68 — Entry `#025` (Move-Capture Closures)

Selected open item per `doc/ROADMAP.md`: **`#025` (`PARTIAL` — move-capture closures)**.

## Current Status After Wave 68

- Wave 60 adds structural callable callback parameters using `fn(Args...) -> Return`. The preprocessor creates one concrete specialization per closure environment, supports the callable as either the pipeline input or a later explicit argument, and checks callback argument types and arity against the generated invocation helper. Wave 61 validates scalar declared return types. Wave 62 validates `list<int>` returns and fixes generic-aware header splitting when a callable return type contains angle brackets. Wave 64 adds checked `list<string>` returns. Wave 65 adds exact-signature checks for one-level `list<bool>` and `list<float>` returns. Wave 66 adds checked `list<list<int>>` returns. Wave 67 teaches `flow_debug` to decode finite float constants and preserve them through locals, captures, and lists, and to format scalar/list values and interpolated locals. Wave 68 adds exact depth-two `list<list<string>>`, `list<list<bool>>`, and `list<list<float>>` checks; `examples/phase2/91-structural-closure-callback.flow` verifies native/VM parity for nested string, bool, and float callback values. Conformance rejects three nested-element mismatches and rejects depth-three signatures for all four primitive element types. `examples/phase2/93-wave67-float-closure-vm.flow` verifies native/VM parity for captured scalar and `list<float>` returns after maker exit, repeated callback invocation, positive/negative values, and formatting. Conformance rejects a scalar float-return mismatch and confirms VM float arithmetic/comparison fails with an explicit unsupported-operation diagnostic.

- Wave 59 verifies native/VM parity when functions return a `Result` produced by a string-returning `map_err` closure and the caller formats it (`Err("returned: ")`, `Err("forwarded: ")`). Native prepass and code generation carry the error payload type through a direct return, a forward function reference, and either branch when both branches return the same payload type. Branches with differing payload types remain open.

- Waves 52–68 remain covered by verification. Wave 58 fixes native user-function result typing: each non-inlined call pushes its prepass-inferred return type rather than a generic integer type, preserving list/aggregate types through forwarding functions. `examples/phase2/90-native-list-return-type.flow` and its native/VM conformance check verify exact list output. Wave 57 adds concrete closure-typed parameters for `Option.map`, `Result.map_err`, and `Result.and_then`, passing the environment through the generated adapter and checking extra callback arguments. Native/VM tests verify `Some(12)`, `Err("mapped error: ")` from a string-returning `map_err` closure, and `and_then` recovery to `3`, plus non-closure and extra-argument negatives. Wave 59 additionally verifies Result error-type propagation through direct/forward function returns and same-payload branches. Wave 56 covers list callback parameters for `filter`, `filter_map`, `for_each`, and `fold` (including captured and empty environments); Wave 55 covers `map`. The fold regression exposed an ordering error between the initial accumulator and closure environment. The compiler now puts the initial accumulator before the environment. Wave 54 added generated typed environment structs and invocation helpers: a closure can be returned, assigned locally, stored/extracted through a user struct field, and stored/extracted in homogeneous lists of one concrete environment type. Extracted values can be invoked after their maker returns or passed as explicitly typed ordinary function arguments. Mismatched concrete types are rejected at typed arguments, struct fields, and list construction. Captured heap-list data survives allocation churn. Native and VM output, negative checks, double fixed-point rebuild, verification, and full conformance are covered in [TEST_RESULTS.md](./TEST_RESULTS.md).
- `#025` remains **PARTIAL**. Waves 61–68 validate scalar and primitive-list returns through depth two for int, string, bool, and float; VM float arithmetic/comparison and depth-three nesting remain explicitly unsupported. `Option`/`Result` and struct return signatures, general collection storage beyond homogeneous lists of one concrete environment type, full ownership semantics, and WASM parity remain open. Branches returning Results with differing payload types remain unverified. No new artifact version or opcode was introduced.
- Wave 63 verifies immutable capture behavior: a captured value is read across repeated native/VM callback invocations, and `mem.replace` on that capture is rejected with a mutable-binding diagnostic. This adds regression coverage without changing compiler lowering or artifact format.

## Wave 54 Callable Contract (Selected; Implementation In Progress)

This contract remains the target for completing `#025`; the current implementation is only a subset.

- **Type syntax:** `fn(Arg1, Arg2) -> Return`. Signatures are structural; arguments are statically checked, and the return type is inferred for declarations but must match a callable parameter's declared signature.
- **Invocation and reuse:** a callable is immutable and multi-shot. It may be invoked repeatedly and shared across ordinary argument, return, local, and collection positions. There is no `FnMut`-style mutation of captures. Existing callback aliases keep their current behavior.
- **Capture ownership:** `move` transfers each captured binding into the closure environment and the source binding is unavailable afterward. Captured bindings are immutable within the closure. A closure's immutable environment may be shared; this preserves repeated invocation and FlowCode's value semantics.
- **Resource boundary:** FlowCode does not yet expose a general owned-resource handle type or deterministic drop semantics. The current closure lowering does not claim to reject every future resource-owning type; such capture must be addressed before those resource types are introduced.
- **Runtime representation:** a closure value is a checked code identity plus a GC-managed environment reference. The environment has a compiler-emitted typed layout; invocation supplies it as a hidden first argument. Dispatch validates the code identity/signature and never calls an unchecked raw address. The collector must retain every captured heap object after the creating scope exits.
- **Artifact/backends:** Wave 54 currently lowers to ordinary generated structs/functions, so FLWC v1/v2 layouts and opcode meanings remain unchanged. The separate `flow_wasm` source compiler does not yet accept closure declarations. Native, VM, and WASM must agree on signature checks, captures, lifetime, and repeated calls before `#025` can become `SUPPORTED`; a versioned artifact extension is only needed if the final lowering requires new runtime operations.
- **Acceptance:** return/pass/store/invoke-after-escape, GC retention under allocation churn, and typed callback parameters for `map`, `filter`, `filter_map`, `for_each`, `fold`, `Option.map`, `Result.map_err`, and `Result.and_then` now have native/VM positive coverage; fold covers captured and empty environments. Structural callback parameters now specialize over distinct concrete environments and reject argument-type/arity mismatches. Moved-capture, immutable-capture mutation, non-closure argument, extra callback argument, and concrete-environment mismatch negatives pass. Resource-handle policy tests when that type exists, broader storage, differing-payload Result branch checks, and WASM parity remain open before the final all-backend gates.

## Why This Entry Was Selected First
`doc/ROADMAP.md` explicitly mandates addressing `#025` before any other open inventory entry (`B4 -> B6 -> B7 -> B8`).

## Historical Audit Results (`bin/flowc`, Wave 51 baseline)

The findings below describe the Wave 51 baseline and are superseded where noted by the Wave 52/53 verification above.

- **Passing** (captured in `examples/phase2/83-wave52-closure-audit.flow`):
  - Named closure followed by inline closure in the same pipeline (`[4, 6]`)
  - Inline closure followed by named closure in the same pipeline (`[4, 8]`)
  - Multi-capture `move a:int b:int` (`[5, 7, 9]`)
  - Moved capture name appearing inside a string literal (`"factor is moved"`)
  - Same parameter name reused in another function (`@helper factor:int` / `@helper x:int`)
  - Zero-capture inline closure (`move => value * 10` -> `[10, 20, 30]`)
  - Named and inline closures invoked inside `yes ->` branches
- **Fixed & rebuilt live in this session (`compiler_fc/flow_debug.flow` → `bin/flow_debug`):**
  - **Multi-capture LIFO argument reversal bug in `flow_debug` VM** (caught by `83-wave52-closure-audit.flow`): `closure value:int move a:int b:int => value * a + b -> affine` produced `[5, 7, 9]` natively (`flowc`) but `[5, 8, 11]` in `flow debug run` (swapped `a` and `b`). Fixed reversed extra-arg/capture popping order across `ListMap` (`cb_op=8`), `FilterCall`/`FilterMapCall`/`ForEachCall` (`tags 34-36`), and `FoldCall` (`tag 37`, also replacing the hardcoded `loop 2` first-iteration capture loop with `loop oc`).
  - Rebuilt static W^X ELF64 `bin/flow_debug` (`164,829` B, SHA-256 `37aa05ea8c8e7904954edb48a2a4294eaf603833f0c8090749917e1730fe4a2f`), updated `bin/SHA256SUMS` (`9/9 OK`), verified native-vs-VM parity across `map` (2–3 captures), `filter` (2 captures), `filter_map` (2 captures), `for_each` (2 captures), `fold` (2–3 captures), and `83-wave52-closure-audit.flow`.
  - `env -i PATH=/usr/bin:/bin python3 scripts/conformance.py`: **`FLOWCODE_CONFORMANCE=PASS`** (`EXAMPLES_TOTAL=94 RC_STDOUT_OK=94`, `covered=193/193`).
- **Bugs / gaps reproduced on the Wave 51 baseline:**
  1. **Named closure calling a previously declared named closure fails**: `closure value:int move => [value] | map call scale -> wrap` fails with `runtime error: line 14: unknown callback scale` because `b4c_preprocess_named_closures` appends `generated_body` (`compiler_fc/main.flow:4202-4203`) without rewriting `closure_aliases`.
  2. **`b4c_is_callback_alias` only inspects `arrow_parts[0]`** (`compiler_fc/main.flow:4050`) instead of joining `arrow_count - 1` parts like `b4c_preprocess_named_closures` (`main.flow:4228`).
  3. **Missing `b4c` fast-path + `O(N^2)` string rebuild**: `b4c_preprocess_named_closures` (`main.flow:4068`) and `b4c_inline_closure_passes` (`main.flow:4538`) always scan all `38,442` lines of `compiler_fc/flowc.flow` (which has `0` closure declarations and `34` string literals containing `"closure "`) and rebuild the full `2.28 MB` string via repeated `text.append`. This slows self-hosting rebuilds past the 6-minute gVisor container timeout.
  4. **Dead unreachable code** in `b4c_preprocess_closures` (`main.flow:4579-4585`) after `current_source -> back`.
  5. **Native `map` returning `string` prints raw heap pointers** (`[140336143999296, 140336143999360]`) for both closures and plain named functions (`@fmt_i value:int factor:int -> convert.to_str`). Needs element-type propagation in `compiler_fc/native_x64.flow`.
  6. **Escaping / first-class closures intentionally rejected by design** in Wave 51 (`named closure alias is only valid as a callback` for `back`, function arguments, and struct fields).

Findings 1–5 were addressed by the Wave 52/53 compiler changes and rebuilt verification. Finding 6 is the remaining core gap; the additional callable-type, lifetime, ownership, artifact, and backend requirements are listed below.

## Wave 52 Patch History

The prepared patch addressed the Wave 51 alias-detection, preprocessing fast-path, and unreachable-code findings; its changes are incorporated in `compiler_fc/main.flow` and the generated compiler. The earlier native rebuild limitation is historical: `scripts/rebuild_flowc.sh` now completes the double fixed-point rebuild and full gates in this environment. See the latest evidence in [TEST_RESULTS.md](./TEST_RESULTS.md).

## Remaining Scope to Flip `#025` to `SUPPORTED`

1. Complete structural callable type enforcement across call and storage boundaries, including nested returns beyond `list<list<int>>` and other aggregate returns.
2. Extend closure parameters to broader collection forms; typed parameters are verified for list `map`, `filter`, `filter_map`, `for_each`, `fold`, and Option/Result mapping callbacks. Current collection storage is limited to homogeneous lists sharing one concrete environment type.
3. Add `flow_wasm` support and verify equivalent native, VM, and WASM behavior while preserving existing FLWC v1/v2 readers.
4. Define resource capture/ownership behavior, cover differing-payload Result branches, and complete lifecycle coverage on all supported backends; then rerun the double fixed-point and full regression gates. Signature/arity, callback, repeated-invocation, and GC-retention tests are already recorded above.

The generated compiler and `bin/flowc` reflect the compiler changes verified through Wave 68; Wave 63 adds regression coverage only. The remaining items above keep `#025` at `PARTIAL`.
