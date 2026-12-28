#!/usr/bin/env python3
"""Check host ELF linker prerequisites; this does not test FlowCode FFI."""

import os
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path


def main() -> int:
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise SystemExit("host FFI linker check requires Linux x86_64")
    gcc = shutil.which("gcc")
    readelf = shutil.which("readelf")
    if not gcc or not readelf:
        raise SystemExit("check-host-ffi-linker requires gcc and readelf")
    environment = dict(os.environ)
    environment["LC_ALL"] = "C"

    source = r"""
.section .rodata
message: .asciz "HOST_FFI_LINK_OK"
.text
.global _start
.extern puts
.extern exit
_start:
    andq $-16, %rsp
    leaq message(%rip), %rdi
    call puts@PLT
    xorl %edi, %edi
    call exit@PLT
"""

    with tempfile.TemporaryDirectory(prefix="flowcode-ffi-link-") as directory:
        assembly = Path(directory) / "probe.s"
        executable = Path(directory) / "probe"
        assembly.write_text(source, encoding="ascii")

        link = subprocess.run(
            [
                gcc,
                "-nostdlib",
                "-no-pie",
                "-Wl,--dynamic-linker=/lib64/ld-linux-x86-64.so.2",
                str(assembly),
                "-lc",
                "-o",
                str(executable),
            ],
            capture_output=True,
            text=True,
        )
        if link.returncode != 0:
            raise SystemExit(f"dynamic C ABI link failed:\n{link.stderr}")

        metadata = subprocess.run(
            [readelf, "-l", "-d", "-r", str(executable)],
            capture_output=True,
            text=True,
            check=True,
            env=environment,
        ).stdout
        if "Requesting program interpreter:" not in metadata:
            raise SystemExit("linked executable has no dynamic interpreter")
        if "Shared library: [libc.so.6]" not in metadata:
            raise SystemExit(
                "linked executable does not declare libc.so.6:\n"
                + metadata
            )
        if "puts" not in metadata:
            raise SystemExit("linked executable has no puts dynamic relocation")

        run = subprocess.run(
            [str(executable)],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if run.returncode != 0 or run.stdout != "HOST_FFI_LINK_OK\n":
            raise SystemExit(
                f"dynamic C ABI call failed: rc={run.returncode}, "
                f"stdout={run.stdout!r}, stderr={run.stderr!r}"
            )

    print("HOST_FFI_LINK_PREREQUISITE=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
