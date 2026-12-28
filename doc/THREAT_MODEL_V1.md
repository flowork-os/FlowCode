# FlowCode v1 Threat Model

## Status and scope

This is a baseline threat model for FlowCode v1, not a security certification. The active toolchain ships as static W^X Linux `x86_64` ELF64 binaries (`bin/`). Memory safety and static checking in the compiler do not make an executed native FlowCode program resource-limited or OS-sandboxed.

The model covers the CLI commands (`bin/flow`), local module loading, runtime file operations, package archives (`FLPK` v1/v2 with SHA-256 + crypto-agile signature envelope), optional subprocess capability, native Linux poweroff, anti-freeze runtime budgets (Phase 9), anti-clone hardening (`--shield`, Phase 10), opt-in `@const_time` native codegen (Phase 5.7), and audited C FFI crypto/PQC verification (`tools/flpk_crypto/`). Generated native executables run with the invoking user's permissions and are not OS-sandboxed. Networking, actors, JIT, and GPU execution remain out of scope.

## Assets and security goals

- Host files and process privileges outside a FlowCode project's directory.
- Integrity and confidentiality of project files, environment variables, and subprocess-accessible resources.
- Availability of the FlowCode process and host resources.
- Correct diagnostics and predictable failure instead of a runtime crash.

The current security goal is defense-in-depth for trusted local development and signed bundle distribution: reject malformed/type-invalid programs before execution, confine ordinary relative file operations via `openat2(RESOLVE_BENEATH)` where supported by the Linux kernel, validate `FLPK` v1/v2 archive checksums/SHA-256 digests and extraction paths, support audited Ed25519 and Hybrid PQC (`ML-DSA-65` / `SLH-DSA-pure-SHA2-128s`) signatures via C FFI, enforce opt-in anti-freeze fuel/watchdog/quota limits, and require explicit opt-in before subprocess execution. These controls are **not** a hostile-code containment boundary without OS isolation (`seccomp`/namespaces/containers).

## Trust boundaries and assumptions

- FlowCode source, imported module contents, `.flowc`/`.flowpkg` inputs, and project files may be malformed or untrusted.
- For absolute paths or kernels lacking `openat2`, canonicalize-then-use path checks are not race-free against concurrent symlink or directory replacement.
- The operating system, kernel syscall interface, executable loader, and caller-supplied environment are trusted.
- A user who selects `--allow-process` is deliberately granting the FlowCode program the ability to launch programs with the CLI user's OS permissions.

## Current controls

| Area | Implemented control | Limitation |
|---|---|---|
| Static program errors | Lexer/parser/type checking run before code generation; checked arithmetic and runtime errors are used for covered operations. `scripts/fuzz_smoke.py` runs `220` deterministic fuzz/mutation inputs with `0` crashes. Four local 60-second AFL++ QEMU-mode campaigns covered compiler, FLWC, FLPK, and freestanding parsers with `0` crashes/hangs; a workflow definition exists in the local checkout. | The workflow has not been confirmed on the GitHub remote and no hosted AFL++ run has been observed; local campaigns do not replace hosted and ongoing fuzzing. |
| Parser input bounds | Source files in standard checks are bounded and parser nesting is capped. | Does not bound total host heap usage during evaluation. |
| Runtime execution & anti-freeze (Phase 9) | VM mode bounds execution; native binaries include conservative mark-sweep reclaiming GC (12 segregated free lists + `munmap` for large blocks), batched CPU fuel checks (exit `98`, `FLOW_MAX_STEPS`), monotonic wall-clock watchdog (`FLOW_DEADLINE_MS`), and opt-in per-task memory quotas (`FLOW_MAX_MEM_BYTES` / `FLOW_MAX_MEM_MB`, exit `99`). | Opt-in quota (`64 MiB` task cap) is not enabled by default for `flowc` self-hosting (`~481 MiB` peak RSS). Single blocking host syscalls require OS limits. |
| `.flowc` artifacts | Decoder checks magic/version/checksum and validates table references, local slots, jump bounds, entry function, and source-map lengths before VM execution. | FNV-1a detects accidental corruption only and is not cryptographic authentication. Do not treat unsigned `.flowc` as tamper-proof against an active attacker. |
| `.flowpkg` (`FLPK` v1/v2) & PQC crypto | Deterministic sorted archives, zero timestamps, FNV-1a64 integrity (v1), **SHA-256** digest verification (v2, `flow_pkg`), safe path-traversal rejection during `unpack`, and Ed25519 signature verification through the audited `tools/flpk_crypto/flowpkg_ed25519` helper. `flow pkg verify`/`inspect`/`unpack` accept a trust database, reject unsigned downgrade when trust is required, and reject tampered, untrusted, or revoked signatures. The Slint app controller requires a trust database and verifies a private staging copy before install; it also checks package name/capability mask and manifest declarations. | The shipped package CLI's signature helper path supports Ed25519; hybrid PQC tests remain a separate C harness, not a supported installer signature mode. Trust database provisioning and protection are operator responsibilities. Signature and capability preflight do not sandbox the native worker or restrict its OS privileges. |
| Native executable output | `flowc` emits static W^X Linux `x86_64` ELF64 files (`PF_R\|PF_X` code+rodata + `PF_R\|PF_W` data/bss, zero dynamic section). `--shield` adds ARX string encryption, `SplitMix64` basic-block reordering, selective `@shield` micro-VM, and self-hash exit `97`. | Runs with caller privileges without OS sandboxing. `--shield` is anti-clone obfuscation, **not** cryptographic data protection. |
| Constant-time opt-in (`@const_time`) | Functions annotated with `@const_time` in `compiler_fc/main.flow` + `native_x64.flow` bypass the randomized `@shield` micro-VM, bypass `SplitMix64` basic-block permutation (deterministic layout across `--shield-seed` values), disable peephole/constant-prop/DCE shortcuts, and emit non-elidable stack local-slot zeroization (`cld; xor eax, eax; rep stosq; mfence`) on every exit path. | Does not guarantee hardware microarchitectural immunity (cache/spectre/power side-channels); pair sensitive crypto with audited C FFI (`sodium_memcmp`/`sodium_memzero`). |
| File operations | `fs` paths reject parent traversal; `fs.read`/`fs.write`/`fs.write_bytes`/`fs.read_dir`/`fs.rmdir_rec` route through `rt_openat2_confined` (`openat2(RESOLVE_BENEATH)` on relative paths with `-ENOSYS` fallback to `openat`, plus `O_NOFOLLOW` on writes); opt-in **`FLOW_CONFINE_ABS=1`** rejects leading `'/'` on confined opens with `-EACCES`. | Extending absolute-path confinement to remaining filesystem helpers and aggregate multi-task limits remain tracked as Step 5.2 residual work. |
| Subprocesses | `sys.run` launches argv directly without a shell and enforces output/timeout bounds where configured. | When enabled, the child runs with the host user's privileges; OS sandboxing remains future work. |
| Imports | Local module cycles, missing/private member references, and paths escaping the project root are rejected. | Aggregate source size across many modules is not globally sandboxed. |

## Threats and disposition

| Threat | Current disposition |
|---|---|
| Malformed source crashes compiler or tools | Checked input parsing and error paths reject invalid syntax/types. `scripts/fuzz_smoke.py` verifies `220/220` cases with `0` crashes; four 60-second AFL++ QEMU-mode campaigns found `0` crashes/hangs. The first hosted campaign remains unverified. |
| Malformed or modified `.flowc` / `.flowpkg` | Structural bounds and integrity checks (`FLPK` v1 FNV-1a64; `FLPK` v2 SHA-256) reject malformed or accidentally modified data. The shipped `flow pkg` can verify Ed25519 signatures against an explicit public key or trust database through the audited helper, and rejects tampering, untrusted signers, and revoked keys. The desktop installer requires this trust verification and rejects unsigned downgrade. |
| Infinite/very long computation or memory exhaustion | Phase 9 fuel budget (exit `98`), monotonic deadline watchdog, opt-in per-task memory quotas (exit `99`), and reclaiming mark-sweep GC bound churn. Use OS cgroups/`ulimit` for untrusted code. |
| Escaping the project directory through ordinary paths or relative symlink races | Relative paths use `openat2(RESOLVE_BENEATH)` (`syscall 437`) on Linux plus `O_NOFOLLOW` on writes. Absolute-path confinement mode remains optional open work (Step 5.2 residual). |
| Secret exposure via stack residue or compiler folding | Opt-in `@const_time` disables folding/DCE/randomization and emits `rep stosq; mfence` local zeroization. Cryptographic primitives live in audited `libsodium`/`liboqs` C FFI (`sodium_memcmp`, `sodium_memzero`). |
| Unintended host command execution | Default-deny capability gating enforces explicit opt-in (`--allow-process`) for subprocess execution. |
| Unintended host poweroff | Native Linux `sys.poweroff` requests only `LINUX_REBOOT_CMD_POWER_OFF`; the kernel enforces `CAP_SYS_BOOT`. Do not run it from privileged host processes except when host shutdown is intended; test positive shutdown only in a disposable guest. |
| Secret exposure from environment or accessible files | Not prevented by an OS sandbox. Do not execute untrusted programs in an account/workspace containing secrets. |
| Native-code execution & memory-safety issues | Use OS-level isolation for untrusted source. `FFI_ABI_V1.md` is a draft declaration, not an implemented embedding API. |

## Operational guidance

- Run untrusted programs in a disposable OS account/container with filesystem, process, memory, CPU, and wall-clock limits.
- Keep process execution off unless the program is trusted and subprocess execution is needed.
- Treat `sys.poweroff` as a privileged system operation; use disposable guests for positive tests and never run it on a host where shutdown is not intended.
- Use `FLOW_MAX_STEPS`, `FLOW_DEADLINE_MS`, and `FLOW_MAX_MEM_MB` when running untrusted or background workers.
- `flow pkg verify <package> --trust <trust.db> --verifier <flowpkg_ed25519>` verifies package signatures against the configured trust database. The desktop app controller requires `FLOWCODE_TRUST_DB` and uses this verification before install; it fails closed for unsigned, untrusted, or revoked packages. Provision publisher keys out of band and protect the trust database and private signing keys. The separate hybrid PQC harness is not the package install policy.
- Never implement unverified cryptographic or PQC math inside `compiler_fc/`; use the audited `libsodium`/`liboqs` C libraries only through a separately reviewed integration. The documented FlowCode C embedding ABI is not implemented.
- Record the exact FlowCode revision, OS/kernel, workload, and limits when reporting performance or memory measurements.

## Quantum and supercomputer readiness

- **SHA-256 security digests (`FLPK` v2):** `FNV-1a64` in `.flowc` and `FLPK` v1 detects accidental corruption only; `FLPK` v2 uses **SHA-256**.
- **Hybrid post-quantum cryptography:** `tools/flpk_crypto/` integrates **audited `liboqs 0.17.0` + `libsodium 1.0.18`** with crypto-agile `alg_id` (`1`=Ed25519, `2`=Hybrid Ed25519+ML-DSA-65 [FIPS 204], `3`=Hybrid Ed25519+SLH-DSA-pure-SHA2-128s [FIPS 205]) and **Hybrid X25519 + ML-KEM-768** (FIPS 203) key exchange.
- **Symmetric brute-force resistance (Grover & supercomputers):** `ChaCha20-Poly1305` (256-bit) and `Argon2id` KDF verified via ASan/UBSan in `tools/flpk_crypto/build_and_test.sh`. Phase 10 `--shield` (`SplitMix64` / 4-round ARX) remains anti-clone obfuscation only — **not** cryptographic data protection.

## Work required before stronger claims

Complete remaining filesystem confinement and aggregate multi-task memory limits (Step 5.2), observe the first hosted run of continuous coverage-guided fuzzing (Step 5.3), and pair untrusted workloads with OS-level isolation (`seccomp`/namespaces/containers). The current trusted-package install policy authenticates publisher provenance only; it is not a hostile-code containment boundary.
