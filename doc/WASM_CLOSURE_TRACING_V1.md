# WASM Closure Tracing V1

## Purpose

This contract defines bounded closure reachability for the self-hosted
`flow_wasm` backend. It is narrower than a full language garbage collector:
it applies only to closure environments allocated through `wasm_closure_new`.

## Collection Roots

1. A closure local is live only from its allocation/assignment until its
   deterministic scope exit or explicit replacement.
2. A closure parameter is live while its call frame is live.
3. A closure stored in a supported `wasm_list` or `wasm_map` is live while the
   collection entry remains live and references that closure generation.
4. Collection tracing must validate both the environment pointer and the
   generation-tagged closure handle.
5. A stale handle must not retain a reclaimed block or a replacement block.

## Capacity and Failure

1. Implicit roots use a bounded, separate stack from explicit
   `wasm_gc.root_push` roots.
2. Overflow and underflow remain deterministic WASM traps.
3. Explicit roots are not inferred from collection entries.
4. Collection tracing must not extend to arbitrary integers or raw pointers.

## Required Tests

- Positive: closure local, callback parameter, list entry, and map entry remain
  callable across `wasm_gc.collect`.
- Negative: stale invocation, stale explicit root, deleted collection entry,
  replaced collection entry, implicit-root overflow, and implicit-root underflow
  trap or reclaim deterministically.
