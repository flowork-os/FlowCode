# FlowCode Development Environment Requirements (`REQUIREMENT.md`)

Mandatory prerequisite checklist for **every engineer and AI agent developing FlowCode** (compiler, stdlib, packager, debugger, LSP, WASM/FFI bridges, or bare-metal/UEFI kernel).

> **Hard Rule (Read & Maintain):**
> 1. Before modifying `compiler_fc/`, rebuilding `bin/`, executing roadmap tasks, or claiming verification gates pass, check **every** tool below and install any missing dependency first.
> 2. **Whenever you add or upgrade ANY library, package, SDK, component, CLI tool, compiler target, firmware image, or external dependency, you MUST update this file (`doc/REQUIREMENT.md`) in the exact same change.** Work that introduces an undocumented dependency is **incomplete and fails QC**.
>
> *(End users who only compile or run `.flow` apps only need the static `bin/*` toolchain on Linux `x86_64`. Developers and agents contributing to FlowCode itself must satisfy the full developer stack below.)*

**Application roadmap language policy:** do not add Rust to new FlowCode application or OS userspace work. Archived Rust interoperability experiments remain legacy prerequisites only. The reusable desktop host is C++20/Slint; FlowCode workers contain app logic. The CLI starter in `examples/apps/cli-starter/` uses only FlowCode and the shipped toolchain.

---

## 1. Quick Health Check (Run First)

Run this from the repository root (`FLOW-CODE/` or its parent workspace):

```sh
FLOWORKOS_TOOLS="${FLOWORKOS_TOOLS:-$HOME/.local/opt/floworkos-tools}"
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$FLOWORKOS_TOOLS/usr/bin:$PATH"
export LD_LIBRARY_PATH="$FLOWORKOS_TOOLS/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
if test -d "$FLOWORKOS_TOOLS/usr/lib/qemu"; then
  export QEMU_MODULE_DIR="$FLOWORKOS_TOOLS/usr/lib/qemu"
fi
export RUSTUP_HOME="$HOME/.rustup"
export CARGO_HOME="$HOME/.cargo"
export AFL_PATH="${AFL_PATH:-$HOME/.local/src/AFLplusplus}"
export PATH="$PATH:$AFL_PATH"
for cmd in python3 node npm gcc g++ objdump readelf sha256sum qemu-system-x86_64 nasm rustup rustc cargo cmake valgrind slint-viewer; do
  if command -v "$cmd" >/dev/null 2>&1; then
    printf "OK   %-20s %s\n" "$cmd" "$("$cmd" --version 2>&1 | head -n 1)"
  else
    printf "MISS %-20s NOT FOUND\n" "$cmd"
  fi
done
if command -v afl-fuzz >/dev/null 2>&1 && test -x "${AFL_PATH:-/nonexistent}/afl-qemu-trace"; then
  printf "OK   %-20s %s (QEMU binary instrumentation)\n" "AFL++" "$(afl-fuzz -h 2>&1 | grep -m 1 '^afl-fuzz++')"
else
  echo "MISS AFL++ QEMU mode    required for Phase 5.3 fuzz CI"
fi
if test -f "$HOME/.local/slint-cpp/1.19.1/lib/cmake/Slint/SlintConfig.cmake"; then
  echo "OK   Slint C++ SDK 1.19.1"
else
  echo "MISS Slint C++ SDK 1.19.1 NOT FOUND"
fi
rustup target list --installed | grep -qx wasm32-unknown-unknown && echo "OK   wasm32-unknown-unknown" || echo "MISS wasm32-unknown-unknown"
test -f "$HOME/.local/share/OVMF/OVMF_CODE.fd" && echo "OK   OVMF_CODE.fd         $HOME/.local/share/OVMF/OVMF_CODE.fd" || echo "MISS OVMF_CODE.fd         NOT FOUND"
test -f "$HOME/.local/share/OVMF/OVMF_VARS.fd" && echo "OK   OVMF_VARS.fd         $HOME/.local/share/OVMF/OVMF_VARS.fd" || echo "MISS OVMF_VARS.fd         NOT FOUND"
if test -f "$HOME/.local/deps/usr/include/sodium.h"; then echo "OK   libsodium-dev        $HOME/.local/deps/usr/include/sodium.h"; elif test -f /usr/include/sodium.h; then echo "OK   libsodium-dev        /usr/include/sodium.h"; else echo "MISS libsodium-dev        NOT FOUND"; fi
test -x "tools/flpk_crypto/flowpkg_ed25519" && echo "OK   FLPK Ed25519 verifier" || echo "MISS FLPK Ed25519 verifier (build from tools/flpk_crypto/flowpkg_crypto.c)"
test -f "$HOME/.local/oqs/lib/liboqs.a" && echo "OK   liboqs 0.17.0        $HOME/.local/oqs/lib/liboqs.a" || echo "MISS liboqs 0.17.0        NOT FOUND"
if test -f "$HOME/.local/deps/usr/include/openssl/evp.h"; then echo "OK   libssl-dev           $HOME/.local/deps/usr/include/openssl/evp.h"; elif test -f /usr/include/openssl/evp.h; then echo "OK   libssl-dev           /usr/include/openssl/evp.h"; else echo "MISS libssl-dev           NOT FOUND"; fi
for pkg in libx11-dev libxcursor-dev libxrandr-dev libxi-dev; do
  if dpkg-query -W -f='${Status} ${Version}' "$pkg" 2>/dev/null | grep -q '^install ok installed '; then
    dpkg-query -W -f="OK   $pkg \${Version}\n" "$pkg"
  else
    printf 'MISS %-20s NOT INSTALLED\n' "$pkg"
  fi
done
if test -f "bin/SHA256SUMS"; then
  sha256sum -c bin/SHA256SUMS
elif test -f "FLOW-CODE/bin/SHA256SUMS"; then
  (cd FLOW-CODE && sha256sum -c bin/SHA256SUMS)
else
  echo "MISS bin/SHA256SUMS NOT FOUND"
fi
```

If any line prints `MISS`, install the missing dependency using Section 3 before starting roadmap work.

---

## 2. Verified Baseline Requirements

### 2.1 Core Host & Verification Stack (Always Required)

| Requirement | Verified Baseline | Purpose |
|---|---|---|
| **OS / Architecture** | Linux `x86_64` (Debian 12 bookworm) | Executes static W^X ELF64 binaries (`bin/*`) with direct Linux syscalls |
| **POSIX `sh` + `coreutils`** | `sha256sum` `9.1`, `env`, `cmp`, `chmod`, `stat`, `timeout` | Runs `scripts/verify.sh` and clean-env (`env -i PATH=/usr/bin:/bin`) checks |
| **GNU `binutils`** | `readelf` `2.40`, `objdump` `2.40` | Checks W^X ELF64 headers (`LOAD R E` / `LOAD R W`, zero `RWE`), inspects PE32+ (`pei-x86-64`) UEFI outputs |
| **`python3`** | `3.11.2` | Runs conformance/fuzz/build audits and validates the task-counter TOML app manifest with the standard-library `tomllib` module |
| **Peak Memory Budget** | `>= 1 GiB` free RAM recommended | `bin/flowc` self-hosting `compiler_fc/flowc.flow` hits **`482.8 MiB`** peak RSS (`494,420 KiB`) |

### 2.2 Roadmap, Interop, Kernel & UEFI Stack (Required for Full Dev & QC)

| Tool / Firmware | Verified Baseline | Location / Target | Purpose |
|---|---|---|---|
| **`qemu-system-x86_64`** | `10.2.1` (FloworkOS); `7.2.22` is the earlier FlowCode bare-metal baseline | `$HOME/.local/bin/` wrapper over `$HOME/.local/opt/floworkos-tools/usr/bin/` (or `/usr/bin/`) | Live boot QC for Multiboot2 + PVH kernels (Phase 7D.4–7D.5), UEFI PE32+ images (Phase 7D.3), and FloworkOS device/display tests; reconcile version pins before claiming cross-project compatibility |
| **EDK2 `OVMF` firmware** | `2022.11-6+deb12u2` | `$HOME/.local/share/OVMF/` (`OVMF_CODE.fd`, `OVMF_VARS.fd`, `OVMF.fd`, `4M`/secboot) | Live UEFI firmware boot verification for `--uefi` `EFI/BOOT/BOOTX64.EFI` outputs |
| **`nasm`** | `2.16.01` | `$HOME/.local/bin/` (or `/usr/bin/`) | Assembling and verifying x86-64 kernel/runtime machine-code stubs before embedding |
| **`gcc`** | `12.2.0` (`-std=c11`, ASan/UBSan) | `/usr/bin/gcc` | Phase 6.1/6.3 C FFI header syntax, `tools/ffi_runtime/` C embedding runtime (`libflowcode_ffi.a`/`.so`), & `-fsanitize=address,undefined` checks (`examples/ffi-c/`, `tools/flpk_crypto/`, `tools/ffi_runtime/`) |
| **`node` / `npm`** | `v22.24.0` / `10.9.9` | `/usr/local/bin/` | Phase 4.2–4.3 NDJSON IPC bridge (`bridge.mjs`) and Phase 6.2 WASM runner (`examples/wasm/run.mjs`) |
| **`rustc` / `cargo`** | `1.100.1` | `$HOME/.local/bin/` / `$HOME/.cargo/bin/` | Archived stage-0 WASM experiment (`examples/wasm/`) and Rust host for the C math interop example (`examples/ffi-c/run.sh`); not needed for the active compiler or Slint desktop-app workflow |
| **Rust target `wasm32-unknown-unknown`** | Installed | `rustup target list --installed` | Builds the archived stage-0 `flowcode_wasm.wasm` experiment; it does not compile the active `compiler_fc/` toolchain |
| **Native Slint C++ host** | Slint C++ SDK `1.19.1`; CMake `3.21+`; C++20 compiler | `$HOME/.local/slint-cpp/1.19.1/` and `examples/phase4/task_counter_host/CMakeLists.txt` | Loads package-provided `.slint` UIs at runtime and exchanges NDJSON with native FlowCode workers; no Rust crates are used |
| **AFL++ binary fuzzing** | `4.09c` + QEMU mode from tag `v4.09c`; Meson `1.3.2` | `AFL_PATH/afl-qemu-trace` | Coverage-guided binary fuzzing for compiler, FLWC, FLPK, and freestanding parsers (Phase 5.3) |
| **Native host X11 headers** | `libx11-dev` `2:1.8.7-1ubuntu0.1`, `libxcursor-dev` `1:1.2.1-1build1`, `libxrandr-dev` `1:1.5.2-2build1`, `libxi-dev` `2:1.8.1-1build1` | System development libraries | Links the Slint Winit native window backend |
| **`slint-viewer`** (+ bookworm runtime libs) | `1.19.1` (`libinput10 1.22.1-1+deb12u1`, `libevdev2 1.13.4+dfsg-1`, `libmtdev1 1.1.6-1`, `libwacom9 2.6.0-1`, `libgudev-1.0-0 237-2`) | `$HOME/.local/slint/slint-viewer/` + wrapper `$HOME/.local/bin/slint-viewer` (libs in `$HOME/.local/deps/usr/lib/x86_64-linux-gnu/`) | Phase 4.4 & 5.8 Slint UI schema checking and headless rendering for the task-counter and reading-sessions samples |

### 2.3 Phase 5 Audited Cryptography, Hybrid PQC & Memory-Check Stack

| Library / Tool | Verified Baseline | Location / Target | Purpose |
|---|---|---|---|
| **`libsodium23` + `libsodium-dev`** | `1.0.18-1+deb12u1` | `$HOME/.local/deps/usr/` (`libsodium.so`, `sodium.h`) | Audited **Ed25519**, **X25519**, **ChaCha20-Poly1305**, **Argon2id**, `sodium_memzero`, `sodium_memcmp` (Phase 5 Steps 5.4, 5.6, 5.7) |
| **FLPK Ed25519 verifier helper** | Built from `tools/flpk_crypto/flowpkg_crypto.c` with `FLOWPKG_NO_OQS` | `tools/flpk_crypto/flowpkg_ed25519` | Audited Ed25519 package signatures and trust-db verification required by the desktop app installer; hybrid PQC modes are not exposed by this package helper |
| **`liboqs` (Open Quantum Safe)** | `0.17.0` (minimal static build) | `$HOME/.local/oqs/` (`lib/liboqs.a`, `include/oqs/oqs.h`) | Audited NIST **FIPS 203 `ML-KEM-768`**, **FIPS 204 `ML-DSA-65`**, **FIPS 205 `SLH-DSA-pure-SHA2-128s`** (Phase 5 Steps 5.4, 5.6, 5.7) |
| **`libssl-dev` (OpenSSL headers)** | `3.0.20-1~deb12u2` | `$HOME/.local/deps/usr/include/openssl/` | OpenSSL 3.0 development headers for optional crypto integration |
| **`cmake`** | `3.31.6` | `$HOME/.local/bin/cmake` (`$HOME/.local/cmake/`) | Builds `liboqs` and C/C++ crypto/PQC dependencies |
| **`valgrind`** | `3.19.0-1` (+ `libc6-dbg` `2.36-9+deb12u15`) | `$HOME/.local/bin/valgrind` (`$HOME/.local/deps/`) | Optional memory-leak checking (note: non-root `ld-linux` redirection may require system `/usr/lib/debug`; use GCC ASan/UBSan as primary sanitizer in non-root containers) |

> **PATH Requirement:** If tools are installed in user space, expose `$HOME/.local/bin`, `$HOME/.cargo/bin`, and (when present) `$HOME/.local/opt/floworkos-tools/usr/bin`. The latter also requires its `usr/lib/x86_64-linux-gnu` runtime libraries and QEMU module directory; the quick health check above configures these paths.

#### Native Slint C++ SDK (user-local installation)

The desktop host links the official Slint C++ SDK `1.19.1` shared runtime and its CMake package. Download the official Linux x86-64 C++ SDK archive, verify SHA-256 `fd79df65ab912a27a8877fe1a7d1142f6569d92ac3aa8a35d1e67dfb647d9222`, and extract its contents so `lib/cmake/Slint/SlintConfig.cmake` is at `$HOME/.local/slint-cpp/1.19.1/lib/cmake/Slint/SlintConfig.cmake`. Keep the SDK outside the source tree; override its path with `FLOWCODE_SLINT_SDK`. The native host build requires CMake `3.21+`, a C++20 compiler, and the Linux desktop development libraries listed above.

```sh
cmake -S examples/phase4/task_counter_host -B /tmp/flowcode-slint-host \
  -DCMAKE_PREFIX_PATH="$HOME/.local/slint-cpp/1.19.1" -DCMAKE_BUILD_TYPE=Release
cmake --build /tmp/flowcode-slint-host --parallel
```

On Debian/Ubuntu, install the C++ compiler and X11 development libraries listed in Option A before configuring CMake. Non-root builds use the same CMake commands and require the Slint SDK and host libraries to be available; set `CMAKE_PREFIX_PATH`, `PKG_CONFIG_PATH`, and `LD_LIBRARY_PATH` when they are installed under a user prefix.

---

## 3. Installation Instructions (Root & Non-Root User Space)

### Option A — System Install (when `root`/`sudo` is available on Debian/Ubuntu)

```sh
sudo apt-get update
sudo apt-get install -y \
  binutils coreutils curl python3 gcc g++ libc6-dev \
  qemu-system-x86 ovmf nasm nodejs npm \
  libsodium-dev libssl-dev cmake valgrind libc6-dbg \
  libinput10 libevdev2 libmtdev1 libwacom9 libgudev-1.0-0 \
  libx11-dev libxcursor-dev libxrandr-dev libxi-dev
```

### Option B — Non-Root User-Space Install (e.g. `appuser`, matches current host)

#### EDK2 OVMF (Debian 12 bookworm, matching QEMU 7.2.22)

```sh
mkdir -p "$HOME/.local/share/OVMF" /tmp/ovmf_dl /tmp/ovmf_ext
DEB=$(curl -fsSL https://deb.debian.org/debian/pool/main/e/edk2/ \
  | grep -oE 'ovmf_2022\.11[^"]*_all\.deb' | sort -V | tail -n 1)
curl -fsSL "https://deb.debian.org/debian/pool/main/e/edk2/$DEB" -o "/tmp/ovmf_dl/$DEB"
dpkg-deb -x "/tmp/ovmf_dl/$DEB" /tmp/ovmf_ext
cp -f $(find /tmp/ovmf_ext -type f -name '*.fd') "$HOME/.local/share/OVMF/"
rm -rf /tmp/ovmf_dl /tmp/ovmf_ext
```

#### Rust + `wasm32-unknown-unknown`

```sh
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --no-modify-path
"$HOME/.cargo/bin/rustup" target add wasm32-unknown-unknown
mkdir -p "$HOME/.local/bin"
ln -sf "$HOME/.cargo/bin/rustc" "$HOME/.local/bin/rustc"
ln -sf "$HOME/.cargo/bin/cargo" "$HOME/.local/bin/cargo"
```

#### `qemu-system-x86_64` & `nasm` (non-root `.deb` extraction)

If `qemu-system-x86_64` or `nasm` is missing and `sudo` is unavailable, fetch the matching `bookworm` `.deb` packages via `apt-get download` or Debian pool (including `qemu-system-common`, `qemu-system-data`, `seabios`, `ipxe-qemu`, and Bookworm `lib*` runtime dependencies), extract with `dpkg-deb -x` into a user-local tools directory, and expose a wrapper in `$HOME/.local/bin/qemu-system-x86_64` that exports the matching `LD_LIBRARY_PATH` and `QEMU_MODULE_DIR` and passes `-L` paths for the extracted `seabios` and QEMU data. Package layouts can use either `usr/lib/qemu` or `usr/lib/x86_64-linux-gnu/qemu` for modules; configure the path that actually exists. The current FloworkOS tool bundle is under `$HOME/.local/opt/floworkos-tools/usr`, and the health-check setup above supports it.

#### `libsodium`, `libssl-dev`, `valgrind`, `cmake` & `liboqs 0.17.0` (non-root)

```sh
mkdir -p "$HOME/.local/deps" "$HOME/.local/cmake" "$HOME/.local/oqs" /tmp/dl_deps
for url in \
  "https://deb.debian.org/debian/pool/main/libs/libsodium/libsodium23_1.0.18-1+deb12u1_amd64.deb" \
  "https://deb.debian.org/debian/pool/main/libs/libsodium/libsodium-dev_1.0.18-1+deb12u1_amd64.deb" \
  "https://deb.debian.org/debian/pool/main/v/valgrind/valgrind_3.19.0-1_amd64.deb" \
  "https://deb.debian.org/debian/pool/main/o/openssl/libssl-dev_3.0.20-1~deb12u2_amd64.deb"; do
  curl -fsSL "$url" -o "/tmp/dl_deps/$(basename "$url")"
  dpkg-deb -x "/tmp/dl_deps/$(basename "$url")" "$HOME/.local/deps"
done
curl -fsSL "https://github.com/Kitware/CMake/releases/download/v3.31.6/cmake-3.31.6-linux-x86_64.tar.gz" -o /tmp/dl_deps/cmake.tar.gz
tar -xzf /tmp/dl_deps/cmake.tar.gz -C "$HOME/.local/cmake" --strip-components=1
ln -sf "$HOME/.local/cmake/bin/cmake" "$HOME/.local/bin/cmake"
curl -fsSL "https://github.com/open-quantum-safe/liboqs/archive/refs/tags/0.17.0.tar.gz" -o /tmp/dl_deps/liboqs.tar.gz
tar -xzf /tmp/dl_deps/liboqs.tar.gz -C /tmp/dl_deps
"$HOME/.local/bin/cmake" -S /tmp/dl_deps/liboqs-0.17.0 -B /tmp/dl_deps/oqs_build \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$HOME/.local/oqs" \
  -DOQS_USE_OPENSSL=OFF -DOQS_BUILD_ONLY_LIB=ON \
  -DOQS_MINIMAL_BUILD="KEM_ml_kem_768;SIG_ml_dsa_65;SIG_slh_dsa_pure_sha2_128s" \
  -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON
"$HOME/.local/bin/cmake" --build /tmp/dl_deps/oqs_build -j"$(nproc)"
"$HOME/.local/bin/cmake" --install /tmp/dl_deps/oqs_build
rm -rf /tmp/dl_deps
```

#### FLPK Ed25519 verifier helper

The desktop app installer uses the repository-local Ed25519 helper. Build it from source after the `libsodium-dev` setup above; `FLOWPKG_NO_OQS` limits this install path to the audited Ed25519 package signatures:

```sh
gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -DFLOWPKG_NO_OQS \
  -I"$HOME/.local/deps/usr/include" tools/flpk_crypto/flowpkg_crypto.c \
  -L"$HOME/.local/deps/usr/lib/x86_64-linux-gnu" \
  -Wl,-rpath,"$HOME/.local/deps/usr/lib/x86_64-linux-gnu" \
  -lsodium -o tools/flpk_crypto/flowpkg_ed25519
tools/flpk_crypto/flowpkg_ed25519 self-test
```

With system-installed libsodium, the include and library search options are harmless if the user-local paths do not exist; GCC also searches system include/library paths. The package installer requires this executable and an operator-provisioned trust database.

#### `slint-viewer 1.19.1` + bookworm runtime libraries (non-root)

```sh
mkdir -p "$HOME/.local/slint" "$HOME/.local/deps" "$HOME/.local/bin" /tmp/slint_dl
curl -fsSL "https://github.com/slint-ui/slint/releases/download/v1.19.1/slint-viewer-x86_64-unknown-linux-gnu.tar.gz" -o /tmp/slint_dl/slint-viewer.tar.gz
tar -xzf /tmp/slint_dl/slint-viewer.tar.gz -C "$HOME/.local/slint"
for spec in \
  "https://deb.debian.org/debian/pool/main/libi/libinput/|libinput10_1\.22\.[^\"']*amd64\.deb" \
  "https://deb.debian.org/debian/pool/main/m/mtdev/|libmtdev1_1\.1\.6-1_amd64\.deb" \
  "https://deb.debian.org/debian/pool/main/libe/libevdev/|libevdev2_1\.13\.[^\"']*amd64\.deb" \
  "https://deb.debian.org/debian/pool/main/libw/libwacom/|libwacom9_2\.6\.[^\"']*amd64\.deb" \
  "https://deb.debian.org/debian/pool/main/libg/libgudev/|libgudev-1\.0-0_237-[^\"']*amd64\.deb"; do
  url="${spec%%|*}"; pat="${spec##*|}"
  deb=$(curl -fsSL "$url" | grep -oE "$pat" | grep -v dbgsym | sort -V | tail -n 1)
  curl -fsSL "$url$deb" -o "/tmp/slint_dl/$deb"
  dpkg-deb -x "/tmp/slint_dl/$deb" "$HOME/.local/deps"
done
rm -rf /tmp/slint_dl
rm -f "$HOME/.local/bin/slint-viewer"
cat > "$HOME/.local/bin/slint-viewer" << 'EOF'
#!/bin/sh
export LD_LIBRARY_PATH="$HOME/.local/deps/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "$HOME/.local/slint/slint-viewer/slint-viewer" "$@"
EOF
chmod +x "$HOME/.local/bin/slint-viewer"
```

---

## 4. Phase-Specific Dependencies

Install these when beginning the corresponding roadmap milestone:

| Roadmap Milestone | Dependency Needed | Purpose |
|---|---|---|
| **Phase 5 Step 5.3** | AFL++ `4.09c` with QEMU mode | Four bounded CI campaigns over binary-only compiler, FLWC, FLPK, and freestanding parsers; deterministic `scripts/fuzz_smoke.py` remains the fast local gate |

System setup on Ubuntu 24.04 (CI baseline):

```sh
sudo apt-get update
sudo apt-get install -y afl++=4.09c-1ubuntu3 build-essential git libglib2.0-dev libpixman-1-dev meson ninja-build zlib1g-dev
git clone --depth 1 --branch v4.09c https://github.com/AFLplusplus/AFLplusplus.git /tmp/AFLplusplus
make -C /tmp/AFLplusplus source-only
(cd /tmp/AFLplusplus/qemu_mode && ./build_qemu_support.sh)
export AFL_PATH=/tmp/AFLplusplus
```

Non-root source setup (the build libraries above must already be present):

```sh
mkdir -p "$HOME/.local/src"
git clone --depth 1 --branch v4.09c https://github.com/AFLplusplus/AFLplusplus.git "$HOME/.local/src/AFLplusplus"
make -C "$HOME/.local/src/AFLplusplus" source-only
(cd "$HOME/.local/src/AFLplusplus/qemu_mode" && ./build_qemu_support.sh)
export AFL_PATH="$HOME/.local/src/AFLplusplus"
export PATH="$AFL_PATH:$PATH"
```

Run the four bounded campaigns from the repository root:

```sh
mkdir -p /tmp/flowcode-afl
python3 scripts/fuzz_afl.py --duration 60 --out-dir /tmp/flowcode-afl
```

---

## 5. Mandatory Verification Commands After Setup

After confirming all requirements are installed, verify the workspace before starting edits:

```sh
# 1. Core toolchain & conformance gates (from workspace root containing FLOW-CODE/)
env -i PATH=/usr/bin:/bin sh FLOW-CODE/scripts/verify.sh
python3 FLOW-CODE/scripts/conformance.py
python3 FLOW-CODE/scripts/fuzz_smoke.py

# 2. Bare-metal Multiboot2 + PVH live QEMU check (Layers 1-5)
./FLOW-CODE/bin/flow freestanding FLOW-CODE/examples/kernel/kcap_test.flow /tmp/kcap.elf
timeout 3 qemu-system-x86_64 -kernel /tmp/kcap.elf -serial stdio -display none -no-reboot -m 64M

# 3. Live UEFI PE32+ boot check via EDK2 OVMF
mkdir -p /tmp/esp/EFI/BOOT
./FLOW-CODE/bin/flow freestanding FLOW-CODE/examples/kernel/uefi_hello.flow /tmp/esp/EFI/BOOT/BOOTX64.EFI --uefi
cp "$HOME/.local/share/OVMF/OVMF_VARS.fd" /tmp/ovmf_vars.fd
timeout 8 qemu-system-x86_64 \
  -drive if=pflash,format=raw,readonly=on,file="$HOME/.local/share/OVMF/OVMF_CODE.fd" \
  -drive if=pflash,format=raw,file=/tmp/ovmf_vars.fd \
  -drive format=raw,file=fat:rw:/tmp/esp \
  -serial stdio -display none -no-reboot -m 128M
rm -rf /tmp/kcap.elf /tmp/esp /tmp/ovmf_vars.fd

# 4. Phase 5 audited Ed25519 + Hybrid PQC FLPK v2 signing & KAT verification (ASan/UBSan)
env -u LD_PRELOAD bash FLOW-CODE/tools/flpk_crypto/build_and_test.sh

# 5. Phase 4.4 / 5.8 Slint UI schema check + headless PNG render
slint-viewer --edition 1.19 --check FLOW-CODE/examples/phase4/task_counter/ui/app.slint
echo '{"total":2,"done":1,"summary":"total=2 done=1 remaining=1"}' > /tmp/tc_state.json
slint-viewer --edition 1.19 --load-data /tmp/tc_state.json --screenshot /tmp/tc_ui.png --size 360x140 FLOW-CODE/examples/phase4/task_counter/ui/app.slint
rm -f /tmp/tc_state.json /tmp/tc_ui.png

# 6. Phase 4 reusable Slint desktop workflow (headless acceptance + package lifecycle)
env -u LD_PRELOAD scripts/check_slint_apps.sh
# To open an app interactively, use an active graphical display:
env -u LD_PRELOAD FLOWC_BIN=./bin/flowc examples/phase4/task_counter_host/run.sh
```

Expected results:
- `verify.sh` → **`12/12` PASS**
- `conformance.py` → **`FLOWCODE_CONFORMANCE=PASS`** (see the latest dated run in `doc/TEST_RESULTS.md`; current feature inventory: `196` Supported, `0` Partial, `27` Deferred)
- `fuzz_smoke.py` → **`FUZZ_SMOKE total=220 crashes=0 FUZZ_SMOKE=PASS`**
- QEMU Multiboot2 kernel → `FloworkOS`, `IDT_OK`, `PMM_OK`, `PAGING_OK`, `SCHED_OK`, `KCAP_OK`, `KERNEL_L5_OK`
- QEMU + OVMF UEFI → `FloworkOS` printed on `COM1` followed by clean `EFI_SUCCESS` return to BDS
- `flpk_crypto/build_and_test.sh` → **`FLPK_CRYPTO_PQC=PASS`** (RFC 8032 Ed25519 KATs, Hybrid Ed25519+ML-DSA-65, Hybrid Ed25519+SLH-DSA, Hybrid X25519+ML-KEM-768, ChaCha20-Poly1305, Argon2id, signed `task_counter.flowpkg` verify & tamper rejection)
- `slint-viewer --edition 1.19 --check` → exit `0` (zero errors/warnings); `--screenshot` writes a `360x140` RGBA PNG rendering `total=2 done=1 remaining=1` with `Add Task` and `Complete Task` buttons
- `scripts/check_slint_apps.sh` → builds the C++20 Slint host; verifies both apps with a trust-root-backed Ed25519 install policy; rejects unsigned, untrusted, revoked, and invalid-capability packages; and checks UI callback/worker shutdown, metadata-driven launch/relaunch, and uninstall without Rust

---

## 6. Mandatory Maintenance Rule (Strictly Enforced)

Whenever **any** engineer or AI agent adds, integrates, replaces, or upgrades **any**:

- library, crate, npm package, Python package, or C/C++ header/dependency
- runtime component, SDK, or UI framework (e.g., Slint, Ed25519/PQC crypto library)
- CLI tool, compiler, assembler, emulator, debugger, fuzzer, or verifier
- firmware image (e.g., OVMF), target triple (e.g., `wasm32-unknown-unknown`), or system asset
- minimum version requirement, `PATH` entry, environment variable, or memory/disk budget

you **MUST** update **`doc/REQUIREMENT.md` in the exact same change/commit**:

1. **Record the entry** in Section 2 (or move it from Section 4 into Section 2 once required) with its exact name, verified version, install path/target, and clear purpose.
2. **Add exact install instructions** in Section 3 (both `apt`/system and non-root user-space options where applicable).
3. **Add a check line** to the Quick Health Check in Section 1 so future agents immediately catch it as `MISS` if absent.
4. **Update Section 5** if the new dependency adds a mandatory verification or boot command.

**No exceptions:** Do not finish a task, mark a roadmap item complete, or claim QC passes if a newly added library, component, or dependency is missing from this file. Never claim a tool is installed or a boot test passed without running the check above.
