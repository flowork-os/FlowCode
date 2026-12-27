# Batch B6 RFC — Memory, Traits & Attrs (`#091`, `#101`, `#131`, `#152`, `#159`, `#191–195`)

Status: **DRAFT — Design Spec Only** (all 10 entries remain `DEFERRED` in [FEATURE_MATRIX.md](./FEATURE_MATRIX.md) until implemented, fixed-point rebuilt on native Linux/CI, and verified with positive/negative tests).

## Prerequisite Gate

Per [ROADMAP.md](./ROADMAP.md), Batch **B4 (`#025` closures)** must be resolved before opening B6 implementation in `compiler_fc/main.flow` or `compiler_fc/native_x64.flow`. Any compiler change requires passing `sh scripts/rebuild_flowc.sh` on a native Linux host; hosted workflow automation remains open.

## Recommended 3-Tier Split

Implementing all 10 entries as one batch mixes three unrelated runtime systems. Split B6 into dependency-ordered tiers so each tier ships with small blast radius and keeps FlowCode's Safe Core GC intact:

### Tier B6-A — Opt-In Static Behaviors & Explicit Cleanup (Easiest First, No Borrow Checker, No Threads)

| ID | Feature | Proposed Contract |
|---|---|---|
| `#195` | Operator overloading (`+`, `-`, `*`, `/`, `[]`) | Static compile-time resolution via trait/method hooks (e.g. `@op_add a:Vec2 b:Vec2`, `@op_index ...`) restricted to user-defined `struct` types in the defining module (orphan rule / coherence). Rejects redefining built-in primitive operators (`int + int`), duplicate impls, and ambiguous overload chains. Zero runtime overhead; zero extra capability bits. |
| `#152` | Explicit early `drop` | Introduce `drop <binding>` as a compile-time move/invalidation statement (reusing Wave 39–51 move-tracking) that marks the local consumed and invokes any registered destructor hook on non-shared handles (e.g. `rc`, `refcell`, file handles). Safe Core GC values remain GC-reclaimed if not explicitly dropped; subsequent use of the dropped binding is a compile error. |
| `#191` | Scope-exit `Drop` hook | Opt-in destructor declaration on user `struct` / resource types executed in deterministic LIFO reverse declaration order at block/function exit (including early `back` / `propagate`). Rejects panicking/raising destructors inside unwinding paths; no implicit global finalizers on arbitrary GC objects. |

**Acceptance checks (Tier B6-A):**
- Positive: `Vec2` `+`/`-`/`[]` arithmetic & indexing; `drop` invalidating handle & running cleanup once; LIFO scope-exit trace (`["inner", "outer"]`).
- Negative: primitive overload rejection, duplicate operator impl rejection, use-after-`drop`, double-`drop`, escaping reference to dropped handle.
- Parity: native ELF64 and `flow_debug` VM produce identical stdout and exit codes.

### Tier B6-B — References, Borrows & `Deref` (Requires Borrow/Lifetime Checker)

| ID | Feature | Proposed Contract |
|---|---|---|
| `#091` | Immutable/mutable references (`&T` / `&mut T`) | Add non-owning borrow types with lexical region lifetimes; enforce aliasing XOR mutability (many `&T` OR one `&mut T`) at compile time. Forbid returning local references or storing unannotated references inside escaping structs/closures. |
| `#101` | Borrow / move collection elements | Extend `#091` to `collections` APIs (`borrow_at`, `borrow_mut_at`, `take_at`), invalidating structural mutations (`add`, `remove`) while an element borrow is live. |
| `#131` | Borrow `Option`/`Result` payload | Extend `#091` to pattern matching / combinators (`as_ref`, `as_mut`) without cloning or moving the owning container. |
| `#192` | `Deref` smart-pointer behavior | Compile-time deref coercion from owning wrappers (`box`, `rc`, custom single-field handle) to `&T` using `#091`'s lifetime rules. |

**Acceptance checks (Tier B6-B):**
- Positive: concurrent immutable borrows, sequential mutable borrows, `Option.as_ref`, `Deref` read-through without copy.
- Negative: dangling reference on `back`, overlapping `&T` + `&mut T`, collection mutation during active element borrow, invalid lifetime escape into closure/global.

### Tier B6-C — Cross-Thread Shared Ownership & Marker Traits (Realign with Batch B7)

| ID | Feature | Proposed Contract |
|---|---|---|
| `#193` | `Send` marker trait | Compiler-derived marker permitting values to cross thread/worker-lane boundaries. Rejects `rc.*` (`#158`), `refcell.*` (`#160`), and non-atomic mutable handles. |
| `#194` | `Sync` marker trait | Compiler-derived marker permitting shared `&T` access across threads. Requires `#091` references and thread-safe interior mutability (`Mutex`/`RwLock`/`atomic`). |
| `#159` | Atomic reference counting (`Arc`) | Atomic `lock xadd` / `mfence` refcounted cell built on `#169` (`atomic.*`) primitives, conditionally implementing `Send` + `Sync` only when inner `T` satisfies `Send` + `Sync`. Requires B7 thread-safe GC / worker-lane ownership rules first. |

**Note:** Moving Tier B6-C conceptually behind **B7 — Concurrency & Networking** avoids designing `Arc`/`Send`/`Sync` twice before the thread-safe GC and worker-lane scheduler contracts exist.

## Non-Goals & Safety Invariants

- Do **not** replace FlowCode's default conservative mark-sweep GC for Safe Core programs.
- Do **not** introduce raw pointer dereferencing (`#027`, `#217`) inside Safe Core; raw memory stays strictly inside `@no_std` + `@kernel` (Wave 46).
- Do **not** flip any `#091`/`#101`/`#131`/`#152`/`#159`/`#191–195` status in `FEATURE_MATRIX.md` until implementation, native fixed-point rebuild, conformance tests, and VM parity all pass.
