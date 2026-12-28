# FlowCode Self-Hosting & Fixed-Point Verification Guide

> **Status:** FlowCode is **self-hosted native x86-64** with 9 static W^X ELF64 binaries persisted in `bin/` (total `2,270,736` B). `bin/flowc` compiles its own source (`compiler_fc/flowc.flow`) to a byte-identical fixed point (`1,560,773` B, SHA-256 `97ecc4e46eb3fb7b2a5efdb11891d2dbd6f5d5a07834fae176ef3fd5d53f6e3e`). See [RELEASE_MANIFEST.md](./RELEASE_MANIFEST.md) for the authoritative complete binary inventory.

## 1. Self-Hosted Toolchain (`bin/`)

| Binary | Size (bytes) | SHA-256 | Role |
|---|---:|---|---|
| `flow` | `17,819` | `2f85256b37878a56ba9115fb6cec2878a0cf25b1e7d91d09d06f1333f4733fc3` | Unified CLI driver |
| `flowc` | `1,560,773` | `97ecc4e46eb3fb7b2a5efdb11891d2dbd6f5d5a07834fae176ef3fd5d53f6e3e` | Self-hosted compiler + ELF64 emitter + mark-sweep GC; strict UTF-8 validation for native TCP/UDP text sockets and bounded single-descriptor `net.poll_readable` with arity/type validation; partial Linux x86-64 zero-argument/one-`int`-argument C imports from `libc.so.6` with argument-type and call-arity checks; Linux `fs.sync_filesystem` and `fs.mount`; structural returns through depth-four primitive lists, bounded Option/Result aggregates, scalar `Option<float>`, and selected `Result<float,#RangeError>` callback returns; structural closure typing through local `set` list aliases |
| `flow_fmt` | `17,227` | `9c1a91ff8c708f0356b98e3d61413076552335c79a328933744d8eaae268c405` | Deterministic formatter |
| `flow_test` | `25,147` | `e6e3926febaacf114d0e71bb4faf0d83918cf5e8ad0e9fe7054acec016568a9e` | Native test runner (`#[test]` + `--json`) |
| `flow_debug` | `284,068` | `5ba44cfb2f826f66b3582761858e8fad1f0caeb63a5d44746063db113bcc8b62` | Bytecode inspector, disassembler, VM with callback operations, float-bit-preserving values, float `math.clamp`, and float Option/selected Result unwrap/expect; rejects native-only C imports in run/debug modes |
| `flow_lsp` | `60,837` | `0e10ca801f13148055fe570514756a39d65b2b917205b5d0d1465d86190329b0` | JSON-RPC 2.0 LSP server over stdio |
| `flow_pkg` | `56,753` | `ae9fc66ac8b73a8f834243b7f2a72a689a442326bbeb0cc7902f9872c879b17f` | Deterministic `FLPK` v2 packager |
| `flow_freestanding` | `106,380` | `65ba94318f442e9bf34e6538d896383bf87541a116ee6a64aa87ddbdba12f68b` | `@no_std` Multiboot2, PVH, UEFI, `--flat`, fixed-address globals, and isolated raw-memory primitives |
| `flow_wasm` | `141,732` | `5b9cdf1a514d66026cf3e9066b73f036400b8ea1d9cb1d7a7690eb2273dc098d` | Self-hosted WebAssembly v1 compiler with typed callback-list/map parameters, alias-aware closure storage, integer-capture float arithmetic, typed closure-map `wasm_map.get_or`, and managed closure lifecycle support |

## 2. Tagged-Union `enum` + Exhaustive `match`

FlowCode's self-hosted pipeline supports tagged-union enums with positional payloads and exhaustive `match`:

```flow
#Token
    Int value:int
    Text value:string
    Eof

tok -> match
    Int v ->
        v -> io.show
    Text s ->
        s -> io.show
    Eof ->
        "eof" -> io.show
```

- Enum-free programs emit `FLWC v1`; programs declaring enums emit `FLWC v2` (`enums` table + opcodes `39`/`40`/`41`).
- Exhaustiveness and duplicate-arm rejection are enforced statically.

## 3. Rebuilding `flowc` to a Fixed Point

From `FLOW-CODE/`:

```sh
./bin/flowc build compiler_fc/flowc.flow -o /tmp/flowc_new1 --native
/tmp/flowc_new1 build compiler_fc/flowc.flow -o /tmp/flowc_new2 --native
cmp /tmp/flowc_new1 /tmp/flowc_new2 && sha256sum /tmp/flowc_new2
```

When regenerating `compiler_fc/flowc.flow` from `compiler_fc/main.flow` + `compiler_fc/native_x64.flow`, run `python3 scripts/gen-flowc.py` before performing the fixed-point rebuild above, then update `bin/SHA256SUMS` and run both verification suites:

```sh
sh scripts/verify.sh
python3 scripts/conformance.py
```

## 4. Integrity & Verification Practices

- Verify ELF headers are static W^X (`LOAD R E` + `LOAD RW`, no `RWE`, no dynamic section) via `readelf -lW -dW`.
- Always verify `bin/SHA256SUMS` before executing releases.
- Run rebuilds under a clean minimal environment (`env -i PATH=/usr/bin:/bin`).
- Keep historical bootstrap artifacts isolated in `FLOW-CODE/archive/` outside the active build path.

## 5. Next Milestones

All completed self-hosting milestones are archived in [DONE.md](./DONE.md). Remaining work (1 partial and 27 deferred inventory entries, plus open Phase 5–8 items) is tracked in [ROADMAP.md](./ROADMAP.md).
