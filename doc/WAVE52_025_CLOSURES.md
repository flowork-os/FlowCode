# Wave 52 Plan & Patch — Entry `#025` (Move-Capture Closures)

Selected open item per `doc/ROADMAP.md`: **`#025` (`PARTIAL` — move-capture closures)**.

## Why This Entry Was Selected First
`doc/ROADMAP.md` explicitly mandates addressing `#025` before any other open inventory entry (`B4 -> B6 -> B7 -> B8`).

## Live Audit Results (`bin/flowc`, Wave 51 baseline)

Verified against `./bin/flowc build --native` and `./bin/flow debug run`:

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
- **Remaining real bugs / gaps reproduced on `bin/flowc`:**
  1. **Named closure calling a previously declared named closure fails**: `closure value:int move => [value] | map call scale -> wrap` fails with `runtime error: line 14: unknown callback scale` because `b4c_preprocess_named_closures` appends `generated_body` (`compiler_fc/main.flow:4202-4203`) without rewriting `closure_aliases`.
  2. **`b4c_is_callback_alias` only inspects `arrow_parts[0]`** (`compiler_fc/main.flow:4050`) instead of joining `arrow_count - 1` parts like `b4c_preprocess_named_closures` (`main.flow:4228`).
  3. **Missing `b4c` fast-path + `O(N^2)` string rebuild**: `b4c_preprocess_named_closures` (`main.flow:4068`) and `b4c_inline_closure_passes` (`main.flow:4538`) always scan all `38,442` lines of `compiler_fc/flowc.flow` (which has `0` closure declarations and `34` string literals containing `"closure "`) and rebuild the full `2.28 MB` string via repeated `text.append`. This slows self-hosting rebuilds past the 6-minute gVisor container timeout.
  4. **Dead unreachable code** in `b4c_preprocess_closures` (`main.flow:4579-4585`) after `current_source -> back`.
  5. **Native `map` returning `string` prints raw heap pointers** (`[140336143999296, 140336143999360]`) for both closures and plain named functions (`@fmt_i value:int factor:int -> convert.to_str`). Needs element-type propagation in `compiler_fc/native_x64.flow`.
  6. **Escaping / first-class closures intentionally rejected by design** in Wave 51 (`named closure alias is only valid as a callback` for `back`, function arguments, and struct fields).

## Ready-to-Apply Patch

`patches/wave52_025_named_closure_and_fastpath.patch` addresses items (2), (3), and (4) cleanly against `compiler_fc/main.flow` (verified with `git apply --check`).

### Applying & Verifying on Native Linux / GitHub Actions CI

Because the mandatory double fixed-point rebuild (`cmp flowc_new1 flowc_new2`) exceeds the 6-minute command timeout under gVisor (`4.19.0-gvisor`), `compiler_fc/main.flow`, `bin/flowc`, `bin/SHA256SUMS`, and `doc/FEATURE_MATRIX.md` were **not** mutated in this container. On a native Linux host:

```sh
cd FLOW-CODE
git apply patches/wave52_025_named_closure_and_fastpath.patch
python3 scripts/gen-flowc.py
./bin/flowc build compiler_fc/flowc.flow -o /tmp/flowc_new1 --native
/tmp/flowc_new1 build compiler_fc/flowc.flow -o /tmp/flowc_new2 --native
cmp /tmp/flowc_new1 /tmp/flowc_new2
cp /tmp/flowc_new2 bin/flowc
(cd bin && sha256sum flow flowc flow_fmt flow_test flow_debug flow_lsp flow_pkg flow_freestanding flow_wasm > SHA256SUMS)
env -i PATH=/usr/bin:/bin sh scripts/verify.sh
python3 scripts/conformance.py
```

## Remaining Scope to Flip `#025` to `SUPPORTED`

1. Rewrite previously declared `closure_aliases` inside `generated_body` in `b4c_preprocess_named_closures` (item 1 above).
2. Fix `list<string>` element-type propagation for `map` callbacks in `compiler_fc/native_x64.flow` (item 5 above).
3. Implement first-class escaping closure representation: heap-allocated `{ fn_ptr, env_ptr }` pair, indirect `call` ABI, conservative GC tracing of `env_ptr`, type syntax for callable values, and VM parity in `compiler_fc/flow_debug.flow`.
