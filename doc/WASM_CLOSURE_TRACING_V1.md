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

## Call-Frame Roots

1. A closure passed as a callback parameter is live from function entry until
   that call frame returns. It remains live across nested calls made by that
   frame, then is released before the caller resumes.
2. A closure parameter may be invoked directly or through the existing
   pipeline callback lowering. Direct and piped calls must use the same
   environment pointer and generation-tagged handle.
3. A closure local declared inside a callback frame is live only from
   allocation/assignment until deterministic scope exit or explicit replacement.
4. Entering a nested frame must not invalidate or replace roots owned by an
   outer frame. Returning must not retain a parameter closure merely because
   an environment pointer or stale handle remains on the stack.
5. Captured closure values are not copied by pointer identity. The handle must
   retain both its environment pointer and generation; frame roots must validate
   the generation before callback invocation.
6. Escaping a closure from a callback frame requires a separate escaping
   ownership contract; a callback parameter alone does not create an escape
   root. The frame root is insufficient after the frame exits.

## Direct and Piped Calls

1. Direct callback invocation and piped callback invocation must produce
   identical callback target, capture layout, return type, and generation
   checks.
2. A callback parameter passed to another callback must remain live in the
   outer frame until the nested call and outer frame complete.
3. Collection operations that take a callback parameter may retain the callback
   only for the duration of the operation unless the operation explicitly
   escapes or stores the closure.
4. A callback parameter passed to an unsupported callback signature must be
   rejected at compile/type-check time before any GC or call-frame root is
   created.

## Tracing Implementation Boundary

1. The implementation may use a bounded implicit call-frame root stack separate
   from closure-local and explicit collection roots.
2. Frame roots must be pushed after parameter binding and popped on every
   return path, including compile-generated callback adapters and propagated
   errors.
3. A frame root may point only to a closure handle, never to an arbitrary
   integer or raw pointer.
4. Implicit frame-root overflow and underflow are deterministic WASM traps.
5. Scope-exact implementation and collection reachability remain separate
   gates: this contract does not claim that call-frame or collection tracing
   is implemented merely because it is specified.

## Ownership and Lifecycle Contract

1. A closure environment is allocated through `wasm_closure_new` and owns one
   generation-tagged environment handle. The environment pointer alone is not
   sufficient for invocation or reachability.
2. A closure handle is live only while at least one supported owner still
   references it: an explicit GC root, an implicit live local/frame root, or a
   supported collection entry. Owner counts are not inferred from arbitrary
   integers or raw pointers.
3. `wasm_gc.root_push` transfers no environment ownership and creates a
   reachability root only. root release through `wasm_gc.root_pop` removes exactly
   one matching root and must not recycle or mark a live environment merely
   through handle shape.
4. callback removal from `wasm_map` or `wasm_list` removes that collection
   owner. It does not immediately invalidate a separate explicit root or a live
   callback frame/root; the handle remains valid until those owners are released
   or the environment is reclaimed by collection.
5. Replacing a collection entry invalidates that entry's prior closure owner.
   If no explicit, implicit, or collection owner remains, collection may reclaim
   the environment and increment/reuse generation state only through the existing
   generation-safe allocator contract.
6. stale handle is unusable after its environment is reclaimed, including
   after block reuse. Invocation and root marking must validate both environment
   pointer bounds and generation; pointer-only reuse must never retain or invoke
   the replacement closure.
7. Escaping callback values must not be reclaimed while a supported owner exists.
   A callback frame owner ends at frame return and does not confer ownership
   beyond the frame; a collection owner is retained until removal or replacement.
8. Collection removal, generation mismatch, and root underflow are deterministic
   negative outcomes. They must not fall back to invoking the environment,
   retaining pointer reuse, or silently converting denial to success.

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
