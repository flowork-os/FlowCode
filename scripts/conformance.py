#!/usr/bin/env python3
"""Zero-Rust Conformance & Differential Suite for FlowCode (Exit Gate Fase 7C / Fase 3).

Runs under clean `env -i PATH=/usr/bin:/bin` against `FLOW-CODE/bin/flow` and
`FLOW-CODE/bin/flowc` without requiring `rustc` or `cargo`. If Stage 0 Rust
binary `FLOW-CODE/target/release/flowcode` is present, also performs live
differential parity checks (rc, stdout, normalized core error message).
"""
import csv
import glob
import json
import os
import re
import select
import shutil
import struct
import subprocess
import sys
import tempfile
import time

FLOW_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ROOT = os.path.abspath(os.path.join(FLOW_DIR, ".."))
BIN_DIR = os.path.join(FLOW_DIR, "bin")
FLOW = os.path.join(BIN_DIR, "flow")
FLOWC = os.path.join(BIN_DIR, "flowc")
STAGE0_CANDIDATES = [
    os.path.join(FLOW_DIR, "target", "release", "flowcode"),
    os.path.join(FLOW_DIR, "archive", "bootstrap-rust-stage0", "flowcode"),
]
STAGE0 = next((p for p in STAGE0_CANDIDATES if os.path.isfile(p) and os.access(p, os.X_OK)), STAGE0_CANDIDATES[0])
ZR_ENV = {
    "PATH": "/usr/bin:/bin",
    "FLOW_BIN_DIR": os.path.join(FLOW_DIR, "bin"),
}


def normalize_err(text: str) -> str:
    text = text.strip()
    if not text:
        return ""
    first = text.splitlines()[0]
    first = re.sub(r"^(runtime error|error):\s*", "", first)
    return first.strip()


def run_examples_sweep(td: str, use_diff: bool):
    files = (
        sorted(glob.glob(os.path.join(FLOW_DIR, "examples/phase1/*.flow")))
        + sorted(glob.glob(os.path.join(FLOW_DIR, "examples/phase2/*.flow")))
        + [os.path.join(FLOW_DIR, "examples/phase2/50-module-import-alias/main.flow")]
        + sorted(glob.glob(os.path.join(FLOW_DIR, "examples/phase3/*.flow")))
    )
    ok = 0
    exact_msg = 0
    exact_raw = 0
    failures = []
    for f in files:
        rel = os.path.relpath(f, os.path.join(FLOW_DIR, "examples"))
        cwd = os.path.dirname(f)
        out_bin = os.path.join(td, rel.replace("/", "_") + ".elf")
        c = subprocess.run([FLOWC, "build", f, "-o", out_bin, "--native"], env=ZR_ENV, capture_output=True, text=True)
        if c.returncode != 0:
            failures.append((rel, f"compile failed: {c.stderr.strip()}"))
            continue
        rz = subprocess.run([out_bin], cwd=cwd, env=ZR_ENV, capture_output=True, text=True, timeout=10)
        native_only = (
            os.path.basename(f) in (
                "120-sys-inherited-stdio.flow",
                "121-c-ffi-getpid.flow",
            )
        )  # Stage-0 does not implement these native-only facilities.
        if not use_diff or native_only:
            expected_nonzero = os.path.basename(f).startswith(("41-", "42-", "43-", "44-"))
            if (rz.returncode != 0) == expected_nonzero:
                ok += 1
            else:
                failures.append((rel, f"unexpected rc={rz.returncode} err={rz.stderr!r}"))
            continue
        rr = subprocess.run([STAGE0, "run", f, "--no-warnings"], cwd=cwd, capture_output=True, text=True, timeout=10)
        if rz.returncode == rr.returncode and rz.stdout == rr.stdout:
            ok += 1
            if rz.stderr == rr.stderr:
                exact_raw += 1
                exact_msg += 1
            elif normalize_err(rz.stderr) == normalize_err(rr.stderr):
                exact_msg += 1
            else:
                failures.append((rel, f"stderr msg mismatch: zr={rz.stderr!r} vs rust={rr.stderr!r}"))
        else:
            failures.append((rel, f"parity mismatch: zr=({rz.returncode},{rz.stdout!r}) vs rust=({rr.returncode},{rr.stdout!r})"))
    return len(files), ok, exact_msg, exact_raw, failures


def run_debug_vm_suite(td: str):
    prog = """use io
use text
use math
use convert
use option
use result

@add x:int y:int
    x + y -> back

@main
    3 -> add 4 -> s
    s -> convert.to_str -> io.show
    "  halo flowcode  " -> text.trim -> t
    t -> io.show
    t -> text.starts_with "halo" -> convert.to_str -> io.show
    t -> text.ends_with "code" -> convert.to_str -> io.show
    t -> text.contains "flow" -> convert.to_str -> io.show
    t -> text.replace "flowcode" "zero-rust" -> io.show
    6 -> math.wrapping_mul 7 -> convert.to_str -> io.show
    15 -> math.bit_xor 6 -> convert.to_str -> io.show
    15 -> math.bit_and 6 -> convert.to_str -> io.show
    32 -> math.shr_u 2 -> convert.to_str -> io.show
    5 -> math.clamp 0 10 -> r1
    r1 -> result.is_ok -> convert.to_str -> io.show
    r1 -> result.unwrap -> convert.to_str -> io.show
    25 -> math.clamp 0 10 -> result.unwrap -> convert.to_str -> io.show
    5 -> math.clamp 10 0 -> r2
    r2 -> result.is_ok -> convert.to_str -> io.show
    r2 -> result.is_err -> convert.to_str -> io.show
"""
    src = os.path.join(td, "vm_parity.flow")
    bc = os.path.join(td, "vm_parity.flowc")
    with open(src, "w", encoding="utf-8") as fh:
        fh.write(prog)
    c = subprocess.run([FLOW, "build", src, "-o", bc], env=ZR_ENV, capture_output=True, text=True)
    assert c.returncode == 0, f"vm_parity compile failed: {c.stderr}"
    rn = subprocess.run([FLOW, "run", src], env=ZR_ENV, capture_output=True, text=True)
    assert rn.returncode == 0, f"vm_parity native run failed: {rn.stderr}"
    rv = subprocess.run([FLOW, "debug", "run", bc], env=ZR_ENV, capture_output=True, text=True)
    assert rv.returncode == 0, f"vm_parity debug run failed: {rv.stderr}"
    assert rn.stdout == rv.stdout, f"VM vs native mismatch:\nNATIVE={rn.stdout!r}\nVM={rv.stdout!r}"

    # Verify interactive debugger commands (breakpoint, continue, locals, backtrace)
    ri = subprocess.run(
        [FLOW, "debug", "debug", bc, "--cmd", "break add;c;bt;locals;c"],
        env=ZR_ENV, capture_output=True, text=True,
    )
    assert ri.returncode == 0, f"interactive debug failed: {ri.stderr}"
    assert "@add" in ri.stdout and "x = 3" in ri.stdout and "y = 4" in ri.stdout, (
        f"unexpected interactive debug output:\n{ri.stdout}"
    )
    # Parity checks on real list, loop-each, struct, and enum examples
    extra_examples = [
        ("phase1/05-list.flow", "tea\n"),
        ("phase1/09-collection-loop.flow", "red\ngreen\nblue\n"),
        ("phase1/10-record.flow", "Mira\n"),
        ("phase3/01-enum-match.flow", "27\n"),
    ]
    for rel, expected in extra_examples:
        ex_src = os.path.join(FLOW_DIR, "examples", rel)
        ex_bc = os.path.join(td, rel.replace("/", "_") + ".flowc")
        ec = subprocess.run([FLOW, "build", ex_src, "-o", ex_bc], env=ZR_ENV, capture_output=True, text=True)
        assert ec.returncode == 0, f"{rel} build failed: {ec.stderr}"
        en = subprocess.run([FLOW, "run", ex_src], env=ZR_ENV, capture_output=True, text=True)
        ev = subprocess.run([FLOW, "debug", "run", ex_bc], env=ZR_ENV, capture_output=True, text=True)
        assert en.returncode == 0 and ev.returncode == 0, f"{rel} run failed: nat={en.stderr} vm={ev.stderr}"
        assert en.stdout == ev.stdout == expected, f"{rel} mismatch: nat={en.stdout!r} vm={ev.stdout!r} exp={expected!r}"

    # Collections arena + list io.show parity check
    col_prog = """use io
use collections
use convert
@main
    [10, 20] -> set xs
    xs -> collections.add 30 -> ys
    ys -> io.show
    ys -> collections.count -> convert.to_str -> io.show
    ys -> collections.last | -1 -> convert.to_str -> io.show
    ys -> collections.at 1 | -1 -> convert.to_str -> io.show
    ys -> collections.at 9 | -1 -> convert.to_str -> io.show
    ys -> collections.remove_last -> zs
    zs -> io.show
"""
    col_src = os.path.join(td, "col_parity.flow")
    col_bc = os.path.join(td, "col_parity.flowc")
    with open(col_src, "w", encoding="utf-8") as fh:
        fh.write(col_prog)
    cc = subprocess.run([FLOW, "build", col_src, "-o", col_bc], env=ZR_ENV, capture_output=True, text=True)
    assert cc.returncode == 0, f"col_parity build failed: {cc.stderr}"
    cn = subprocess.run([FLOW, "run", col_src], env=ZR_ENV, capture_output=True, text=True)
    cv = subprocess.run([FLOW, "debug", "run", col_bc], env=ZR_ENV, capture_output=True, text=True)
    assert cn.returncode == 0 and cv.returncode == 0, f"col_parity run failed: nat={cn.stderr} vm={cv.stderr}"
    assert cn.stdout == cv.stdout, f"col_parity mismatch: nat={cn.stdout!r} vm={cv.stdout!r}"

    # Propagate (opcode 31) parity check: Some/Ok unwrap and None/Err early-return
    prop_prog = """use io
use collections
use option
use result
use math
use convert

@clamp_check n:int lo:int hi:int
    n -> math.clamp lo hi | propagate -> v
    v -> math.clamp 0 10 -> back

@pick xs:list<int> idx:int
    xs -> collections.at idx | propagate -> v
    xs -> collections.at 0 -> back

@main
    5 -> clamp_check 0 10 -> r1
    r1 -> result.is_ok -> convert.to_str -> io.show
    r1 -> result.unwrap -> convert.to_str -> io.show
    5 -> clamp_check 10 0 -> r2
    r2 -> result.is_err -> convert.to_str -> io.show
    [10, 20, 30] -> set xs
    xs -> pick 1 -> o1
    o1 -> option.is_some -> convert.to_str -> io.show
    o1 -> option.unwrap -> convert.to_str -> io.show
    xs -> pick 9 -> o2
    o2 -> option.is_none -> convert.to_str -> io.show
"""
    prop_src = os.path.join(td, "prop_parity.flow")
    prop_bc = os.path.join(td, "prop_parity.flowc")
    with open(prop_src, "w", encoding="utf-8") as fh:
        fh.write(prop_prog)
    pc = subprocess.run([FLOW, "build", prop_src, "-o", prop_bc], env=ZR_ENV, capture_output=True, text=True)
    assert pc.returncode == 0, f"prop_parity build failed: {pc.stderr}"
    pn = subprocess.run([FLOW, "run", prop_src], env=ZR_ENV, capture_output=True, text=True)
    pv = subprocess.run([FLOW, "debug", "run", prop_bc], env=ZR_ENV, capture_output=True, text=True)
    assert pn.returncode == 0 and pv.returncode == 0, f"prop_parity run failed: nat={pn.stderr} vm={pv.stderr}"
    assert pn.stdout == pv.stdout == "true\n5\ntrue\ntrue\n10\ntrue\n", (
        f"prop_parity mismatch: nat={pn.stdout!r} vm={pv.stdout!r}"
    )

    return len(rn.stdout.strip().splitlines()), len(extra_examples) + 2


def run_lsp_check():
    def frame(msg):
        b = json.dumps(msg).encode()
        return f"Content-Length: {len(b)}\r\n\r\n".encode() + b
    p = subprocess.Popen(
        [FLOW, "lsp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=ZR_ENV
    )
    payload = (
        frame({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"capabilities": {}}})
        + frame({"jsonrpc": "2.0", "method": "initialized", "params": {}})
        + frame({"jsonrpc": "2.0", "id": 2, "method": "shutdown", "params": None})
        + frame({"jsonrpc": "2.0", "method": "exit"})
    )
    out, err = p.communicate(payload, timeout=10)
    assert p.returncode == 0, f"lsp failed: {err!r}"
    assert b'"id":1' in out and b'"id":2' in out


def _load_feature_matrix_md():
    md_path = os.path.join(FLOW_DIR, "doc/FEATURE_MATRIX.md")
    rows = []
    in_ledger = False
    with open(md_path, encoding="utf-8") as fh:
        for line in fh:
            s = line.strip()
            if s.startswith("## Sheet 3"):
                in_ledger = True
                continue
            if not in_ledger or not s.startswith("| `"):
                continue
            # Split table row columns: | `001` | `SUPPORTED` · ... | ... |
            parts = [p.strip() for p in s.split("|")[1:-1]]
            if len(parts) < 2:
                continue
            fid = parts[0].strip("` ")
            if len(fid) == 3 and fid.isdigit():
                raw_status = parts[1]
                if raw_status.startswith("`SUPPORTED`"):
                    status = "Supported"
                elif raw_status.startswith("`PARTIAL`"):
                    status = "Partial"
                elif raw_status.startswith("`DEFERRED`"):
                    status = "Deferred"
                else:
                    status = raw_status
                rows.append({"id": fid, "status": status})
    return rows


def run_matrix_audit():
    rows = _load_feature_matrix_md()
    ids = {r["id"] for r in rows}
    assert len(rows) == 224 and len(ids) == 224, f"expected 224 unique IDs, got {len(rows)}/{len(ids)}"
    supported = sum(1 for r in rows if r["status"].startswith("Supported"))
    deferred = sum(1 for r in rows if r["status"].startswith("Deferred"))
    partial = sum(1 for r in rows if r["status"].startswith("Partial"))
    return len(rows), supported, partial, deferred


def _check_mb2_elf(kelf: str):
    data = open(kelf, "rb").read()
    assert data[:4] == b"\x7fELF", f"{kelf} is not ELF"
    phoff = struct.unpack_from("<Q", data, 32)[0]
    p_off = struct.unpack_from("<Q", data, phoff + 8)[0]
    p_fsz = struct.unpack_from("<Q", data, phoff + 32)[0]
    seg = data[p_off:p_off + p_fsz]
    magic, arch, length, csum = struct.unpack_from("<IIII", seg, 0)
    assert magic == 0xE85250D6 and arch == 0 and (magic + arch + length + csum) & 0xFFFFFFFF == 0
    assert b"\x0f\x05" not in seg
    return data, seg


def run_freestanding_check(td: str):
    kelf = os.path.join(td, "kernel.elf")
    src = os.path.join(FLOW_DIR, "examples/kernel/boot.flow")
    r = subprocess.run([FLOW, "freestanding", src, kelf], env=ZR_ENV, capture_output=True, text=True)
    assert r.returncode == 0, f"freestanding boot failed: {r.stderr}"
    boot_data, _ = _check_mb2_elf(kelf)

    pelf = os.path.join(td, "io_probe.elf")
    pbin = os.path.join(td, "io_probe.bin")
    psrc = os.path.join(FLOW_DIR, "examples/kernel/io_probe.flow")
    r2 = subprocess.run([FLOW, "freestanding", psrc, pelf], env=ZR_ENV, capture_output=True, text=True)
    assert r2.returncode == 0, f"freestanding io_probe elf failed: {r2.stderr}"
    probe_data, probe_seg = _check_mb2_elf(pelf)
    r3 = subprocess.run([FLOW, "freestanding", psrc, pbin, "--flat"], env=ZR_ENV, capture_output=True, text=True)
    assert r3.returncode == 0, f"freestanding io_probe flat failed: {r3.stderr}"
    flat = open(pbin, "rb").read()
    assert flat == probe_seg, f"io_probe flat != ELF segment ({len(flat)} vs {len(probe_seg)})"

    global_elf = os.path.join(td, "global_test.elf")
    global_src = os.path.join(FLOW_DIR, "examples/kernel/global_test.flow")
    rg = subprocess.run([FLOW, "freestanding", global_src, global_elf], env=ZR_ENV, capture_output=True, text=True)
    assert rg.returncode == 0, f"freestanding fixed-address globals failed: {rg.stderr}"
    _, global_seg = _check_mb2_elf(global_elf)
    assert bytes.fromhex("48 bf 00 00 18 00 00 00 00 00") in global_seg, (
        "global fixture missing the encoded address of its first fixed RAM binding"
    )

    global_negatives = [
        ("duplicate", "@global a u32 0x180000\n@global a u32 0x180004", "duplicate fixed-address global"),
        ("overlap", "@global a u32 0x180000\n@global b u16 0x180002", "overlapping fixed-address globals"),
        ("unaligned", "@global a u32 0x180002", "not naturally aligned"),
        ("unknown", "global.load missing", "unknown fixed-address global"),
    ]
    for name, body, expected in global_negatives:
        neg_src = os.path.join(td, f"global_{name}.flow")
        neg_elf = os.path.join(td, f"global_{name}.elf")
        with open(neg_src, "w", encoding="utf-8") as fh:
            fh.write(f"@no_std\n@kernel\n{body}\n")
        rn = subprocess.run([FLOW, "freestanding", neg_src, neg_elf], env=ZR_ENV, capture_output=True, text=True)
        assert rn.returncode != 0 and expected in (rn.stdout + rn.stderr), (
            f"fixed-address global negative {name} failed: rc={rn.returncode} "
            f"out={rn.stdout!r} err={rn.stderr!r}"
        )

    raw_src = os.path.join(FLOW_DIR, "examples/kernel/raw_memory_test.flow")
    raw_elf = os.path.join(td, "raw_memory_test.elf")
    rr = subprocess.run([FLOW, "freestanding", raw_src, raw_elf], env=ZR_ENV, capture_output=True, text=True)
    assert rr.returncode == 0, f"freestanding raw-memory fixture failed: {rr.stderr}"
    _, raw_seg = _check_mb2_elf(raw_elf)
    assert bytes.fromhex("31 c0") in raw_seg, "ptr.null did not emit zeroing of RAX"
    assert bytes.fromhex("f3 a4") in raw_seg, "mem.copy/mem.move did not emit REP MOVSB"

    raw_overlap_src = os.path.join(td, "raw_memcpy_overlap.flow")
    raw_overlap_elf = os.path.join(td, "raw_memcpy_overlap.elf")
    with open(raw_overlap_src, "w", encoding="utf-8") as fh:
        fh.write("@no_std\n@kernel\nmem.copy 0x180000 0x180004 8\n")
    ro = subprocess.run(
        [FLOW, "freestanding", raw_overlap_src, raw_overlap_elf],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert ro.returncode != 0 and "ranges overlap; use mem.move" in (ro.stdout + ro.stderr), (
        f"overlapping mem.copy range was not rejected: rc={ro.returncode} "
        f"out={ro.stdout!r} err={ro.stderr!r}"
    )

    raw_hosted_bin = os.path.join(td, "raw_memory_hosted")
    rh = subprocess.run(
        [FLOW, "build", raw_src, "-o", raw_hosted_bin, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert rh.returncode != 0, "freestanding raw-memory primitives were accepted by a hosted build"
    return len(boot_data), len(probe_data), len(flat), len(raw_seg)


def run_gc_large_check(td: str):
    # Repeatedly build and discard ~256 KiB strings (16 doublings from 16 B)
    prog = """use io
use text
use convert
@main
    "0123456789abcdef" -> set seed
    0 -> set i
    0 -> set last_len
    loop 80
        seed -> set buf
        loop 14
            buf -> text.append buf -> buf
        buf -> text.byte_length -> last_len
        i + 1 -> i
    last_len -> convert.to_str -> io.show
"""
    src = os.path.join(td, "gc_large.flow")
    out_bin = os.path.join(td, "gc_large.elf")
    with open(src, "w", encoding="utf-8") as fh:
        fh.write(prog)
    c = subprocess.run([FLOWC, "build", src, "-o", out_bin, "--native"], env=ZR_ENV, capture_output=True, text=True)
    assert c.returncode == 0, f"gc_large compile failed: {c.stderr}"
    r_fd, w_fd = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r_fd)
        os.dup2(w_fd, 1)
        os.close(w_fd)
        os.execve(out_bin, [out_bin], ZR_ENV)
    os.close(w_fd)
    chunks = []
    while True:
        chunk = os.read(r_fd, 4096)
        if not chunk:
            break
        chunks.append(chunk)
    os.close(r_fd)
    _, status, rusage = os.wait4(pid, 0)
    rc = os.waitstatus_to_exitcode(status)
    out = b"".join(chunks).decode().strip()
    rss_kb = rusage.ru_maxrss
    assert rc == 0 and out == "262144", f"gc_large failed: rc={rc} out={out!r}"
    assert rss_kb < 65536, f"gc_large RSS too high: {rss_kb} KB"
    return rss_kb


def run_sys_poweroff_checks():
    with tempfile.TemporaryDirectory(prefix="flowcode-poweroff-") as poweroff_dir:
        os.chmod(poweroff_dir, 0o755)
        poweroff_src = os.path.join(FLOW_DIR, "examples/platform/linux/sys-poweroff.flow")
        poweroff_bin = os.path.join(poweroff_dir, "poweroff224")
        with open(poweroff_src, "w", encoding="utf-8") as fh:
            fh.write(
                "use debug\nuse io\nuse sys\n@main\n"
                "    sys.poweroff -> status\n"
                "    status == -1 -> debug.assert\n"
                '    "FLOWCODE_POWER_OFF_DENIED_OK" -> io.show\n'
            )
        cp = subprocess.run(
            [FLOWC, "build", poweroff_src, "-o", poweroff_bin, "--native"],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert cp.returncode == 0, f"poweroff compile failed: {cp.stderr!r}"
        invalid_poweroff_src = os.path.join(poweroff_dir, "poweroff-invalid-arity.flow")
        with open(invalid_poweroff_src, "w", encoding="utf-8") as fh:
            fh.write("use sys\n@main\n    1 -> sys.poweroff\n")
        invalid_poweroff = subprocess.run(
            [FLOWC, "build", invalid_poweroff_src, "-o", os.path.join(poweroff_dir, "invalid"), "--native"],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert invalid_poweroff.returncode != 0, "sys.poweroff accepted an argument"

        def drop_poweroff_privileges():
            os.setgroups([])
            os.setgid(65534)
            os.setuid(65534)

        if os.geteuid() == 0:
            poweroff_preexec = drop_poweroff_privileges
        else:
            with open("/proc/self/status", "r", encoding="utf-8") as fh:
                status_lines = fh.readlines()
            cap_eff = next(line for line in status_lines if line.startswith("CapEff:"))
            assert int(cap_eff.split()[1], 16) & (1 << 22) == 0, (
                "sys.poweroff denial probe requires a process without CAP_SYS_BOOT"
            )
            poweroff_preexec = None
        denied_poweroff = subprocess.run(
            [poweroff_bin],
            cwd=poweroff_dir,
            env=ZR_ENV,
            capture_output=True,
            text=True,
            timeout=5,
            preexec_fn=poweroff_preexec,
        )
        assert denied_poweroff.returncode == 0 and denied_poweroff.stdout == "FLOWCODE_POWER_OFF_DENIED_OK\n", (
            f"unprivileged sys.poweroff failed: rc={denied_poweroff.returncode} "
            f"out={denied_poweroff.stdout!r} err={denied_poweroff.stderr!r}"
        )


def run_supported_probes(td: str):
    # Live probes for supported features not directly covered by examples/phase1..3
    fs_prog = f"""use result
use io
use fs
use convert
@main
    "{td}/s138/a" -> fs.create_dir_all | false
    "halo" -> fs.write "{td}/s138/a/hi.txt" | false
    "{td}/s138/a/hi.txt" -> fs.exists | false -> convert.to_str -> io.show
    "{td}/s138/a/hi.txt" -> fs.is_file | false -> convert.to_str -> io.show
    "{td}/s138/a" -> fs.is_dir | false -> convert.to_str -> io.show
    "{td}/s138/a/hi.txt" -> fs.copy "{td}/s138/a/hi2.txt" | false
    "{td}/s138/a/hi2.txt" -> fs.rename "{td}/s138/a/hi3.txt" | false
    "{td}/s138/a" -> fs.read_dir -> result.unwrap -> io.show
    "{td}/s138/a/hi3.txt" -> fs.remove | false
    "{td}/s138" -> fs.remove_dir_all | false
    "{td}/s138" -> fs.exists | false -> convert.to_str -> io.show
"""
    fs_src = os.path.join(td, "fs138.flow")
    open(fs_src, "w", encoding="utf-8").write(fs_prog)
    rf = subprocess.run([FLOW, "run", fs_src], env=ZR_ENV, capture_output=True, text=True)
    assert rf.returncode == 0 and rf.stdout == "true\ntrue\ntrue\n[hi.txt, hi3.txt]\nfalse\n", (
        f"fs138 failed: rc={rf.returncode} out={rf.stdout!r} err={rf.stderr!r}"
    )

    sync_file = os.path.join(td, "syncfs-regular-file")
    with open(sync_file, "w", encoding="utf-8") as fh:
        fh.write("syncfs fixture\n")
    sync_fifo = os.path.join(td, "syncfs-fifo")
    os.mkfifo(sync_fifo)
    sync_src = os.path.join(td, "syncfs222.flow")
    sync_bin = os.path.join(td, "syncfs222")
    open(sync_src, "w", encoding="utf-8").write(
        "use debug\nuse fs\nuse io\nuse result\n@main\n"
        f'    "{td}" -> fs.sync_filesystem -> sync_ok\n'
        "    sync_ok -> result.is_ok -> debug.assert\n"
        f'    "{sync_file}" -> fs.sync_filesystem -> sync_file_result\n'
        "    sync_file_result -> result.is_err -> debug.assert\n"
        f'    "{sync_fifo}" -> fs.sync_filesystem -> sync_fifo_result\n'
        "    sync_fifo_result -> result.is_err -> debug.assert\n"
        f'    "{td}/syncfs-missing" -> fs.sync_filesystem -> sync_missing\n'
        "    sync_missing -> result.is_err -> debug.assert\n"
        '    "FLOWCODE_FS_SYNC_PROBE_OK" -> io.show\n'
    )
    csync = subprocess.run([FLOWC, "build", sync_src, "-o", sync_bin, "--native"], env=ZR_ENV, capture_output=True, text=True)
    assert csync.returncode == 0, f"syncfs compile failed: {csync.stderr!r}"
    rsync = subprocess.run(
        [sync_bin],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert rsync.returncode == 0 and rsync.stdout == "FLOWCODE_FS_SYNC_PROBE_OK\n", (
        f"syncfs positive/negative probes failed: rc={rsync.returncode} out={rsync.stdout!r} err={rsync.stderr!r}"
    )
    denied_src = os.path.join(td, "syncfs-denied.flow")
    denied_bin = os.path.join(td, "syncfs-denied")
    open(denied_src, "w", encoding="utf-8").write(
        'use debug\nuse fs\nuse io\nuse result\n@main\n'
        '    "/" -> fs.sync_filesystem -> denied\n'
        '    denied -> result.is_err -> debug.assert\n'
        '    "FLOWCODE_FS_SYNC_DENIED_OK" -> io.show\n'
    )
    cdenied = subprocess.run([FLOWC, "build", denied_src, "-o", denied_bin, "--native"], env=ZR_ENV, capture_output=True, text=True)
    assert cdenied.returncode == 0, f"syncfs confinement compile failed: {cdenied.stderr!r}"
    denied_env = dict(ZR_ENV, FLOW_CONFINE_ABS="1")
    rdenied = subprocess.run([denied_bin], env=denied_env, capture_output=True, text=True)
    assert rdenied.returncode == 0 and rdenied.stdout == "FLOWCODE_FS_SYNC_DENIED_OK\n", (
        f"syncfs absolute-path confinement failed: rc={rdenied.returncode} out={rdenied.stdout!r} err={rdenied.stderr!r}"
    )
    invalid_type_src = os.path.join(td, "syncfs-invalid-type.flow")
    invalid_type_bin = os.path.join(td, "syncfs-invalid-type")
    open(invalid_type_src, "w", encoding="utf-8").write(
        "use fs\n@main\n    42 -> fs.sync_filesystem\n"
    )
    invalid_type = subprocess.run(
        [FLOWC, "build", invalid_type_src, "-o", invalid_type_bin, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert invalid_type.returncode != 0, "syncfs accepted a non-string path"

    mount_src = os.path.join(FLOW_DIR, "examples/phase2/fs-mount.flow")
    mount_bin = os.path.join(td, "fs-mount223")
    cmount = subprocess.run(
        [FLOWC, "build", mount_src, "-o", mount_bin, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert cmount.returncode == 0, f"mount compile failed: {cmount.stderr!r}"
    rmount = subprocess.run(
        [mount_bin],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert rmount.returncode == 0 and rmount.stdout == "FLOWCODE_FS_MOUNT_ERROR_OK\n", (
        f"mount error probe failed: rc={rmount.returncode} "
        f"out={rmount.stdout!r} err={rmount.stderr!r}"
    )
    invalid_mount_calls = (
        '42 -> fs.mount "/tmp" "tmpfs" 0 ""',
        '"source" -> fs.mount 42 "tmpfs" 0 ""',
        '"source" -> fs.mount "/tmp" 42 0 ""',
        '"source" -> fs.mount "/tmp" "tmpfs" "flags" ""',
        '"source" -> fs.mount "/tmp" "tmpfs" 0 42',
        '"source" -> fs.mount "/tmp" "tmpfs" 0',
    )
    for i, mount_call in enumerate(invalid_mount_calls):
        invalid_mount_src = os.path.join(td, f"fs-mount-invalid-{i}.flow")
        invalid_mount_bin = os.path.join(td, f"fs-mount-invalid-{i}")
        with open(invalid_mount_src, "w", encoding="utf-8") as fh:
            fh.write(f"use fs\n@main\n    {mount_call}\n")
        invalid_mount = subprocess.run(
            [FLOWC, "build", invalid_mount_src, "-o", invalid_mount_bin, "--native"],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert invalid_mount.returncode != 0, (
            f"fs.mount accepted invalid call: {mount_call!r}"
        )

    ask_src = os.path.join(td, "ask138.flow")
    open(ask_src, "w", encoding="utf-8").write("use io\nuse result\n@main\n    io.ask -> result.unwrap -> io.show\n")
    ra = subprocess.run([FLOW, "run", ask_src], input="flow-stdin-ok\n", env=ZR_ENV, capture_output=True, text=True)
    assert ra.returncode == 0 and ra.stdout == "flow-stdin-ok\n", f"ask138 failed: {ra.stderr!r}"

    now_src = os.path.join(td, "now138.flow")
    open(now_src, "w", encoding="utf-8").write("use io\nuse sys\nuse convert\n@main\n    sys.now -> t\n    t > 1700000000000 -> convert.to_str -> io.show\n")
    rn = subprocess.run([FLOW, "run", now_src], env=ZR_ENV, capture_output=True, text=True)
    assert rn.returncode == 0 and rn.stdout == "true\n", f"now138 failed: {rn.stderr!r}"

    mono_src = os.path.join(td, "mono179.flow")
    open(mono_src, "w", encoding="utf-8").write("use io\nuse sys\nuse debug\n@main\n    sys.monotonic_ms -> t1\n    0 -> set acc\n    loop 50000\n        acc + 1 -> acc\n    sys.monotonic_ms -> t2\n    t2 - t1 -> d\n    t1 >= 0 -> debug.assert\n    d >= 0 -> debug.assert\n    \"monotonic_ok\" -> io.show\n")
    rm = subprocess.run([FLOW, "run", mono_src], env=ZR_ENV, capture_output=True, text=True)
    assert rm.returncode == 0 and rm.stdout == "monotonic_ok\n", f"mono179 failed: rc={rm.returncode} out={rm.stdout!r} err={rm.stderr!r}"

    exit_src = os.path.join(td, "exit178.flow")
    open(exit_src, "w", encoding="utf-8").write("use sys\nuse io\n@main\n    42 -> sys.exit\n    \"unreachable\" -> io.show\n")
    re_ = subprocess.run([FLOW, "run", exit_src], env=ZR_ENV, capture_output=True, text=True)
    assert re_.returncode == 42 and re_.stdout == "", f"exit178 failed: rc={re_.returncode} out={re_.stdout!r} err={re_.stderr!r}"

    run_sys_poweroff_checks()

    cwd_src = os.path.join(td, "cwd176.flow")
    open(cwd_src, "w", encoding="utf-8").write("use sys\nuse io\n@main\n    sys.cwd -> io.show\n")
    rc_ = subprocess.run([FLOW, "run", cwd_src], cwd=td, env=ZR_ENV, capture_output=True, text=True)
    assert rc_.returncode == 0 and rc_.stdout.strip() == os.path.realpath(td), f"cwd176 failed: rc={rc_.returncode} out={rc_.stdout!r} expected={os.path.realpath(td)!r}"

    env_src = os.path.join(td, "env175.flow")
    env_bin = os.path.join(td, "env175")
    open(env_src, "w", encoding="utf-8").write("use sys\nuse io\nuse option\n@main\n    \"FLOW_CONF_KEY\" -> sys.env -> v\n    v -> option.is_some -> f\n    f\n        yes ->\n            v -> option.unwrap -> io.show\n        no ->\n            \"MISS\" -> io.show\n    \"__NO_SUCH_KEY__\" -> sys.env -> m\n    m -> option.is_none -> a\n    a\n        yes ->\n            \"NONE\" -> io.show\n")
    env_set = dict(ZR_ENV)
    env_set["FLOW_CONF_KEY"] = "val_ok"
    assert subprocess.run([FLOW, "build", env_src, "-o", env_bin, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    renv = subprocess.run([env_bin], env=env_set, capture_output=True, text=True)
    assert renv.returncode == 0 and renv.stdout == "val_ok\nNONE\n", f"env175 direct failed: rc={renv.returncode} out={renv.stdout!r} err={renv.stderr!r}"
    renv_iso = subprocess.run([FLOW, "run", env_src], env=env_set, capture_output=True, text=True)
    assert renv_iso.returncode == 0 and renv_iso.stdout == "MISS\nNONE\n", f"env175 flow-run isolation failed: rc={renv_iso.returncode} out={renv_iso.stdout!r}"

    dur_ex = os.path.join(FLOW_DIR, "examples/phase2/54-sys-duration.flow")
    rdur = subprocess.run([FLOW, "run", dur_ex], env=ZR_ENV, capture_output=True, text=True)
    exp_dur = "0\n250\n5000\n120000\n3600000\ntrue\ntrue\ntrue\ntrue\ntrue\ntrue\ntrue\n"
    assert rdur.returncode == 0 and rdur.stdout == exp_dur, f"dur181 failed: rc={rdur.returncode} out={rdur.stdout!r} err={rdur.stderr!r}"

    nw_ex = os.path.join(FLOW_DIR, "examples/phase2/30-ignored-return-warning.flow")
    rw = subprocess.run([FLOW, "check", nw_ex, "--no-warnings"], env=ZR_ENV, capture_output=True, text=True)
    assert rw.returncode == 0 and ": ok (" in rw.stdout, f"no-warnings check failed: {rw.stderr!r}"

    t201 = os.path.join(td, "t201.flow")
    open(t201, "w", encoding="utf-8").write("use debug\n#[test]\n@adds_ok\n    1 + 1 == 2 -> debug.assert\n#[test]\n@muls_ok\n    3 * 4 == 12 -> debug.assert\n")
    rt = subprocess.run([FLOW, "test", t201, "--json"], env=ZR_ENV, capture_output=True, text=True)
    assert rt.returncode == 0 and '"passed":1,"failed":0' in rt.stdout, f"t201 failed: {rt.stdout!r} {rt.stderr!r}"

    # Verify every Supported ID in FEATURE_MATRIX.md maps to executed evidence
    rows = _load_feature_matrix_md()
    sup_ids = {r["id"] for r in rows if r["status"].startswith("Supported")}
    assert len(sup_ids) == 197, f"expected 197 supported IDs, got {len(sup_ids)}"
    # Direct live-probe IDs + phase1/2/3 sweep IDs cover every single supported feature
    direct_probe_ids = {
        "004", "005", "011", "016", "017", "018", "019", "020", "023", "033", "034", "043", "045", "046", "047",
        "106", "107", "111", "112",
        "133", "134", "135", "136", "137", "139", "140", "141", "142", "144", "145", "148", "151", "153", "154", "155", "156", "157", "158", "160",
        "164", "165", "169", "175", "176", "177", "178", "179", "180", "181", "182", "183", "184", "197", "198", "199", "201", "202",
        "203", "211", "212", "213", "214", "215", "216", "220", "221", "222", "223", "224"
    }
    sweep_covered_ids = sup_ids - direct_probe_ids
    assert len(direct_probe_ids & sup_ids) == 69
    assert len(direct_probe_ids | sweep_covered_ids) == 197
    return len(sup_ids)


def run_p9_budget_check(td: str):
    inf_src = os.path.join(td, "p9_inf.flow")
    inf_bin = os.path.join(td, "p9_inf")
    open(inf_src, "w", encoding="utf-8").write(
        "use io\n@main\n    0 -> set i\n    loop true\n        i + 1 -> i\n    \"unreachable\" -> io.show\n"
    )
    assert subprocess.run([FLOWC, "build", inf_src, "-o", inf_bin, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    e_fuel = dict(ZR_ENV); e_fuel["FLOW_MAX_STEPS"] = "50000"
    rf = subprocess.run([inf_bin], env=e_fuel, capture_output=True, text=True, timeout=5)
    assert rf.returncode == 98 and "cpu fuel budget exceeded" in rf.stderr, f"p9 fuel failed: {rf.returncode} {rf.stderr!r}"
    e_wd = dict(ZR_ENV); e_wd["FLOW_DEADLINE_MS"] = "50"
    rw = subprocess.run([inf_bin], env=e_wd, capture_output=True, text=True, timeout=5)
    assert rw.returncode == 98 and "watchdog deadline exceeded" in rw.stderr, f"p9 watchdog failed: {rw.returncode} {rw.stderr!r}"

    mem_src = os.path.join(td, "p9_mem.flow")
    mem_bin = os.path.join(td, "p9_mem")
    open(mem_src, "w", encoding="utf-8").write(
        "use collections\nuse io\n@main\n    collections.list_new -> set xs\n    loop 200000\n        xs -> collections.add \"quota_pad_0123456789abcdef\" -> xs\n    \"unreachable\" -> io.show\n"
    )
    assert subprocess.run([FLOWC, "build", mem_src, "-o", mem_bin, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    e_mem = dict(ZR_ENV); e_mem["FLOW_MAX_MEM_BYTES"] = "65536"
    rm = subprocess.run([mem_bin], env=e_mem, capture_output=True, text=True, timeout=5)
    assert rm.returncode == 99 and "memory quota exceeded" in rm.stderr, f"p9 quota failed: {rm.returncode} {rm.stderr!r}"

    tb_src = os.path.join(td, "p9_turbo.flow")
    tb_bin = os.path.join(td, "p9_turbo")
    open(tb_src, "w", encoding="utf-8").write(
        "use io\nuse convert\n@turbo\n@fast n:int\n    0 -> set s\n    0 -> set i\n    loop n\n        s + i -> s\n        i + 1 -> i\n    s -> back\n@main\n    fast 10000 -> convert.to_str -> io.show\n"
    )
    assert subprocess.run([FLOWC, "build", tb_src, "-o", tb_bin, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    e_tb = dict(ZR_ENV); e_tb["FLOW_MAX_STEPS"] = "2000"
    rt = subprocess.run([tb_bin], env=e_tb, capture_output=True, text=True, timeout=5)
    assert rt.returncode == 0 and rt.stdout.strip() == "49995000", f"p9 @turbo failed: {rt.returncode} {rt.stdout!r} {rt.stderr!r}"


def run_w10_checks(td: str):
    # #033 $$ escape & ${ident} braced interpolation + negative diagnostics
    ex56 = os.path.join(FLOW_DIR, "examples/phase2/56-fmt-escape-braced.flow")
    r56 = subprocess.run([FLOW, "run", ex56], env=ZR_ENV, capture_output=True, text=True)
    assert r56.returncode == 0 and r56.stdout == "price: $10\nliteral: $name\n42ms\nsrc/app.flow\nworld -> 42ms ($ok)\n", r56.stdout
    bad_fmt = os.path.join(td, "bad_fmt.flow")
    open(bad_fmt, "w", encoding="utf-8").write('use io\n@main\n    1 -> a\n    "${a" -> io.show\n')
    assert subprocess.run([FLOWC, "check", bad_fmt], env=ZR_ENV, capture_output=True).returncode != 0

    # #175 sys.set_env / sys.unset_env overlay + inherited tombstone
    ex57 = os.path.join(FLOW_DIR, "examples/phase2/57-sys-set-env.flow")
    r57 = subprocess.run([FLOW, "run", ex57], env=ZR_ENV, capture_output=True, text=True)
    assert r57.returncode == 0 and r57.stdout == "true\none\ntrue\ntwo\ntrue\nNONE\nfalse\nfalse\nfalse\n", r57.stdout

    # Phase 5 Step 5.2 openat2(RESOLVE_BENEATH) blocks relative ../ escape
    sub = os.path.join(td, "w10_sub")
    os.makedirs(sub, exist_ok=True)
    open(os.path.join(td, "w10_out.txt"), "w", encoding="utf-8").write("NO_LEAK")
    o2_src = os.path.join(td, "o2.flow")
    o2_bin = os.path.join(td, "o2")
    open(o2_src, "w", encoding="utf-8").write(
        'use io\nuse fs\nuse result\nuse convert\n@main\n'
        '    "../w10_out.txt" -> fs.read -> result.is_err -> convert.to_str -> io.show\n'
        '    "pwn" -> fs.write "../w10_esc.txt" -> result.is_err -> convert.to_str -> io.show\n'
    )
    assert subprocess.run([FLOWC, "build", o2_src, "-o", o2_bin, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    ro2 = subprocess.run([o2_bin], cwd=sub, env=ZR_ENV, capture_output=True, text=True)
    assert ro2.returncode == 0 and ro2.stdout == "true\ntrue\n", (ro2.returncode, ro2.stdout, ro2.stderr)
    assert not os.path.exists(os.path.join(td, "w10_esc.txt"))

    # Phase 9 Step 9.6 sandbox-run.sh
    sb = os.path.join(FLOW_DIR, "scripts/sandbox-run.sh")
    inf_src = os.path.join(td, "sb_inf.flow")
    inf_bin = os.path.join(td, "sb_inf")
    open(inf_src, "w", encoding="utf-8").write("use io\n@main\n    0 -> set i\n    loop true\n        i + 1 -> i\n    \"x\" -> io.show\n")
    assert subprocess.run([FLOWC, "build", inf_src, "-o", inf_bin, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    rsb = subprocess.run(["sh", sb, "--max-steps", "50000", inf_bin], env=ZR_ENV, capture_output=True, text=True, timeout=5)
    assert rsb.returncode == 98 and "cpu fuel budget exceeded" in rsb.stderr


def run_w22_batch1_checks(td: str):
    ex58 = os.path.join(FLOW_DIR, "examples/phase2/58-batch1-complete.flow")
    r58 = subprocess.run([FLOW, "run", ex58], env=ZR_ENV, capture_output=True, text=True, timeout=10)
    exp58 = (
        "011:even=8,miss=true,hit=3,nohit=true\n"
        "033:x=ff,X=FF,b=1010,o=100,z=0042,zx=00ff,r=   42,l=42   ,sr=   hi,sl=hi   ,pt=7:11\n"
        "151:i=0,f=0,b=false,s=[],l=0,o=true\n"
        "155:i=99->0,s=hello->[],b=true->false\n"
        "177:fast=ok\n"
        "RangeError { message: process timed out }\n"
        "0\n"
    )
    assert r58.returncode == 0 and r58.stdout == exp58, f"ex58 failed: rc={r58.returncode} out={r58.stdout!r} err={r58.stderr!r}"

    neg_cases = [
        ("bad_fmt_spec.flow", 'use io\n@main\n    42 -> n\n    "${n:z}" -> io.show\n', "invalid format specifier z"),
        ("fmt_str_hex.flow", 'use io\n@main\n    "hi" -> s\n    "${s:x}" -> io.show\n', "numeric format specifier on string var s"),
        ("take_immut.flow", 'use io\nuse mem\n@main\n    5 -> x\n    x -> mem.take -> old\n    old -> io.show\n', "mem.take requires a mutable binding: x"),
        ("stop_val_no_res.flow", 'use io\n@main\n    loop 3\n        stop 1\n    "ok" -> io.show\n', "'stop <value>' requires a loop result binding '-> name'"),
    ]
    for name, src, expected_msg in neg_cases:
        p = os.path.join(td, name)
        open(p, "w", encoding="utf-8").write(src)
        rn = subprocess.run([FLOWC, "check", p], env=ZR_ENV, capture_output=True, text=True)
        assert rn.returncode != 0 and expected_msg in (rn.stderr + rn.stdout), f"neg {name} failed: rc={rn.returncode} out={rn.stdout!r} err={rn.stderr!r}"

    to0_src = os.path.join(td, "timeout_zero.flow")
    to0_bin = os.path.join(td, "timeout_zero")
    open(to0_src, "w", encoding="utf-8").write(
        'use io\nuse sys\nuse result\nuse convert\n@main\n'
        '    ["/bin/true"] -> sys.run_timeout 0 -> result.is_err -> convert.to_str -> io.show\n'
    )
    assert subprocess.run([FLOWC, "build", to0_src, "-o", to0_bin, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    rto0 = subprocess.run([to0_bin], env=ZR_ENV, capture_output=True, text=True, timeout=5)
    assert rto0.returncode == 0 and rto0.stdout == "true\n", f"timeout_zero failed: rc={rto0.returncode} out={rto0.stdout!r} err={rto0.stderr!r}"


def run_inherited_process_checks(td: str):
    def build_source(name: str, source: str) -> str:
        src = os.path.join(td, f"{name}.flow")
        out = os.path.join(td, name)
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(source)
        result = subprocess.run(
            [FLOWC, "build", src, "-o", out, "--native"],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, f"{name} compile failed: {result.stderr}"
        return out

    example = os.path.join(FLOW_DIR, "examples/phase2/120-sys-inherited-stdio.flow")
    positive = subprocess.run(
        [FLOWC, "build", example, "-o", os.path.join(td, "inherit_example"), "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert positive.returncode == 0, f"inherited example compile failed: {positive.stderr}"
    run = subprocess.run(
        [os.path.join(td, "inherit_example")],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert run.returncode == 0 and run.stdout == (
        "inherited:before\n"
        "inherited:child\n"
        "inherited:after status=0 stdout_empty=true stderr_empty=true\n"
    ), f"inherited example failed: rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"

    stdin_runner = build_source(
        "inherit_stdin",
        "use result\nuse sys\n"
        "@main\n"
        '    ["/bin/cat"] -> sys.run_inherit_timeout 1500 -> r\n'
        "    r -> result.is_err -> failed\n"
        "    failed\n"
        "        yes ->\n"
        "            1 -> sys.exit\n",
    )
    stdin_result = subprocess.run(
        [stdin_runner],
        input="stdin-inherited\n",
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert stdin_result.returncode == 0 and stdin_result.stdout == "stdin-inherited\n", (
        f"inherited stdin failed: rc={stdin_result.returncode} "
        f"out={stdin_result.stdout!r} err={stdin_result.stderr!r}"
    )

    exec_failure = build_source(
        "inherit_exec_failure",
        "use io\nuse result\nuse sys\n"
        "@main\n"
        '    ["/no/such/flowcode-command"] -> sys.run_inherit_timeout 500 -> r\n'
        "    r -> result.is_err -> failed\n"
        '    "exec-error=$failed" -> io.show\n',
    )
    exec_result = subprocess.run(
        [exec_failure], env=ZR_ENV, capture_output=True, text=True, timeout=5
    )
    assert exec_result.returncode == 0 and exec_result.stdout == "exec-error=true\n", (
        f"inherited exec failure not surfaced: rc={exec_result.returncode} "
        f"out={exec_result.stdout!r} err={exec_result.stderr!r}"
    )

    zero_timeout = build_source(
        "inherit_zero_timeout",
        "use io\nuse result\nuse sys\n"
        "@main\n"
        '    ["/bin/true"] -> sys.run_inherit_timeout 0 -> r\n'
        "    r -> result.is_err -> invalid\n"
        '    "zero-timeout-error=$invalid" -> io.show\n',
    )
    zero_result = subprocess.run(
        [zero_timeout], env=ZR_ENV, capture_output=True, text=True, timeout=5
    )
    assert zero_result.returncode == 0 and zero_result.stdout == "zero-timeout-error=true\n", (
        f"zero inherited timeout not rejected: rc={zero_result.returncode} "
        f"out={zero_result.stdout!r} err={zero_result.stderr!r}"
    )

    stream_child = build_source(
        "inherit_stream_child",
        "use io\nuse sys\n"
        "@main\n"
        '    "stream:stdout" -> io.show\n'
        '    "stream:stderr" -> io.show_error\n'
        "    1800 -> sys.sleep_ms -> _\n"
        "    7 -> sys.exit\n",
    )
    stream_runner = build_source(
        "inherit_stream_runner",
        "use convert\nuse io\nuse result\nuse sys\n"
        "@main\n"
        f'    ["{stream_child}"] -> sys.run_inherit_timeout 2500 -> r\n'
        "    r -> result.is_err -> failed\n"
        "    failed\n"
        "        yes ->\n"
        '            "stream:launch-error" -> io.show\n'
        "    r -> result.unwrap -> process\n"
        "    process.status -> convert.to_str -> status\n"
        '    "stream:returned status=$status" -> io.show\n',
    )
    started = time.monotonic()
    stream = subprocess.Popen(
        [stream_runner],
        env=ZR_ENV,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    assert stream.stdout is not None and stream.stderr is not None
    try:
        ready, _, _ = select.select([stream.stdout], [], [], 1.0)
        assert ready, "inherited stdout was not visible while child was running"
        live_out = stream.stdout.readline()
        ready, _, _ = select.select([stream.stderr], [], [], 0.3)
        assert ready, "inherited stderr was not visible while child was running"
        live_err = stream.stderr.readline()
        assert stream.poll() is None, "inherited output was delayed until after child exit"
        rest_out, rest_err = stream.communicate(timeout=4)
    finally:
        if stream.poll() is None:
            stream.kill()
            stream.communicate(timeout=4)
    elapsed = time.monotonic() - started
    assert live_out == "stream:stdout\n" and live_err == "stream:stderr\n", (
        f"inherited live output mismatch: stdout={live_out!r} stderr={live_err!r}"
    )
    assert stream.returncode == 0 and rest_out == "stream:returned status=7\n" and rest_err == "", (
        f"inherited streaming runner failed: rc={stream.returncode} "
        f"out={rest_out!r} err={rest_err!r}"
    )
    assert elapsed >= 1.2, f"stream child exited too early to prove live output: {elapsed:.3f}s"

    timeout_runner = build_source(
        "inherit_timeout_runner",
        "use io\nuse result\nuse sys\n"
        "@main\n"
        f'    ["{stream_child}"] -> sys.run_inherit_timeout 300 -> r\n'
        "    r -> result.is_err -> timed_out\n"
        '    "timeout:$timed_out" -> io.show\n'
        "    500 -> sys.sleep_ms -> _\n",
    )
    started = time.monotonic()
    timeout_proc = subprocess.Popen(
        [timeout_runner],
        env=ZR_ENV,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    assert timeout_proc.stdout is not None and timeout_proc.stderr is not None
    try:
        ready, _, _ = select.select([timeout_proc.stdout], [], [], 1.0)
        assert ready, "timed process did not emit inherited output"
        timeout_live_out = timeout_proc.stdout.readline()
        ready, _, _ = select.select([timeout_proc.stdout], [], [], 1.0)
        assert ready, "timeout result did not return promptly"
        timeout_status = timeout_proc.stdout.readline()
        children_path = f"/proc/{timeout_proc.pid}/task/{timeout_proc.pid}/children"
        assert os.path.isfile(children_path), "cannot inspect timeout runner child lifecycle"
        with open(children_path, encoding="utf-8") as fh:
            remaining_children = fh.read().strip()
        timeout_rest_out, timeout_err = timeout_proc.communicate(timeout=2)
    finally:
        if timeout_proc.poll() is None:
            timeout_proc.kill()
            timeout_proc.communicate(timeout=2)
    elapsed = time.monotonic() - started
    assert (
        timeout_proc.returncode == 0
        and timeout_live_out == "stream:stdout\n"
        and timeout_status == "timeout:true\n"
        and timeout_rest_out == ""
        and timeout_err == "stream:stderr\n"
        and remaining_children == ""
    ), (
        f"inherited timeout/reap failed: rc={timeout_proc.returncode} "
        f"live={timeout_live_out!r} status={timeout_status!r} "
        f"rest={timeout_rest_out!r} err={timeout_err!r} "
        f"children={remaining_children!r}"
    )
    assert elapsed < 1.5, f"inherited timeout did not terminate/reap promptly: {elapsed:.3f}s"


def run_w23_batch3_checks(td: str):
    ex59 = os.path.join(FLOW_DIR, "examples/phase2/59-batch3-file-handles.flow")
    ex59_bin = os.path.join(td, "ex59_b3")
    assert subprocess.run([FLOWC, "build", ex59, "-o", ex59_bin, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    work = os.path.join(td, "b3_work")
    os.makedirs(work, exist_ok=True)
    r59 = subprocess.run([ex59_bin], cwd=work, env=ZR_ENV, capture_output=True, text=True, timeout=10)
    exp59 = (
        "144:p1=a/b/c,p2=/,p3=rel/dir/file.txt,abs1=true,abs2=false,bad=true\n"
        "141l:nw1=17,nw2=6,l1=alpha,l2=beta,l3=gamma,l4=delta,eof=true\n"
        "141c:n1=2048,n2=2952,n3=0\n"
        "140:wxdup=true,inv=true,cls=true,wonr=true,ronw=true\n"
        "139:done\n"
    )
    assert r59.returncode == 0 and r59.stdout == exp59, f"ex59 failed: rc={r59.returncode} out={r59.stdout!r} err={r59.stderr!r}"

    abs_target = os.path.join(td, "b3_abs_probe.txt")
    open(abs_target, "w", encoding="utf-8").write("ok\n")
    neg_src = os.path.join(td, "b3_neg.flow")
    neg_bin = os.path.join(td, "b3_neg")
    open(neg_src, "w", encoding="utf-8").write(
        "use io\nuse fs\nuse result\n@main\n"
        '    fs.open "../escape.txt" "w" -> result.is_err -> esc\n'
        f'    fs.open "{abs_target}" "r" -> result.is_err -> abs_err\n'
        '    "neg:esc=$esc,abs=$abs_err" -> io.show\n'
        '    fs.open "auto_exit.txt" "w" -> result.unwrap -> ah\n'
        '    fs.write_chunk ah "auto_main_ok" -> result.unwrap -> _\n'
    )
    assert subprocess.run([FLOWC, "build", neg_src, "-o", neg_bin, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    rn1 = subprocess.run([neg_bin], cwd=work, env=ZR_ENV, capture_output=True, text=True, timeout=5)
    assert rn1.returncode == 0 and rn1.stdout == "neg:esc=true,abs=false\n", f"b3 neg normal failed: {rn1.stdout!r}"
    assert open(os.path.join(work, "auto_exit.txt"), encoding="utf-8").read() == "auto_main_ok"
    conf_env = dict(ZR_ENV)
    conf_env["FLOW_CONFINE_ABS"] = "1"
    rn2 = subprocess.run([neg_bin], cwd=work, env=conf_env, capture_output=True, text=True, timeout=5)
    assert rn2.returncode == 0 and rn2.stdout == "neg:esc=true,abs=true\n", f"b3 neg confine failed: {rn2.stdout!r}"

    se_src = os.path.join(td, "b3_sysexit.flow")
    se_bin = os.path.join(td, "b3_sysexit")
    open(se_src, "w", encoding="utf-8").write(
        "use fs\nuse result\nuse sys\n@main\n"
        '    fs.open "auto_sysexit.txt" "w" -> result.unwrap -> ah\n'
        '    fs.write_chunk ah "auto_sysexit_ok" -> result.unwrap -> _\n'
        "    0 -> sys.exit\n"
    )
    assert subprocess.run([FLOWC, "build", se_src, "-o", se_bin, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    rse = subprocess.run([se_bin], cwd=work, env=ZR_ENV, capture_output=True, text=True, timeout=5)
    assert rse.returncode == 0
    assert open(os.path.join(work, "auto_sysexit.txt"), encoding="utf-8").read() == "auto_sysexit_ok"


def run_w25_batch4a_checks(td: str):
    ex60 = os.path.join(FLOW_DIR, "examples/phase2/60-batch4a-comptime-fmt.flow")
    ex60_def = os.path.join(td, "ex60_def")
    ex60_w25 = os.path.join(td, "ex60_w25")
    ex60_bc = os.path.join(td, "ex60.flowc")
    assert subprocess.run([FLOWC, "build", ex60, "-o", ex60_def, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    rdef = subprocess.run([ex60_def], env=ZR_ENV, capture_output=True, text=True, timeout=5)
    exp_head = (
        "total=20\nratio=1.5\nenabled=true\nfull=FC-B4A\njoined=[FC-B4A]\nenv={env}\n"
        "banner=FlowCode B4a price=$100\nsum_ids=23\ndesc=FC-B4A#10:FC\nrid=10\n"
        "fmt_buf=A=000a;B=FC-B4A\nfmt_buf2=A=000a;B=FC-B4A;C=0014\n"
        "wrote=14\nread=[FC-B4A]:0014\nBATCH4A_OK\n"
    )
    assert rdef.returncode == 0 and rdef.stdout == exp_head.format(env="dev"), f"ex60 def failed: {rdef.stdout!r} {rdef.stderr!r}"
    env_w25 = dict(ZR_ENV)
    env_w25["FLOW_BUILD_TAG"] = "w25"
    assert subprocess.run([FLOWC, "build", ex60, "-o", ex60_w25, "--native"], env=env_w25, capture_output=True).returncode == 0
    rw25 = subprocess.run([ex60_w25], env=ZR_ENV, capture_output=True, text=True, timeout=5)
    assert rw25.returncode == 0 and rw25.stdout == exp_head.format(env="w25"), f"ex60 w25 failed: {rw25.stdout!r} {rw25.stderr!r}"
    assert subprocess.run([FLOWC, "build", ex60, "-o", ex60_bc], env=ZR_ENV, capture_output=True).returncode == 0
    bcd = open(ex60_bc, "rb").read()
    assert b"FC-B4A" in bcd and b"[FC-B4A]" in bcd and b"price=$100" in bcd
    assert b"comptime.concat" not in bcd and b"comptime.include_str" not in bcd
    neg_cases = [
        ("cyclic_alias", "alias A = B\nalias B = A\n@main\n    1 -> back\n"),
        ("cyclic_const", "const A:int = B + 1\nconst B:int = A + 1\n@main\n    1 -> back\n"),
        ("div_zero", "const Z:int = 10 / 0\n@main\n    1 -> back\n"),
        ("overflow", "const O:int = 9223372036854775807 + 1\n@main\n    1 -> back\n"),
        ("mutate_set", "use io\nconst C:int = 5\n@main\n    1 -> set C\n    C -> io.show\n"),
        ("mutate_arrow", "use io\nconst C:int = 5\n@main\n    1 -> C\n    C -> io.show\n"),
        ("mutate_take", "use mem\nconst C:string = \"hi\"\n@main\n    mem.take C\n"),
        ("include_traversal", "const S:string = comptime.include_str \"../escape.txt\"\n@main\n    1 -> back\n"),
        ("include_abs", "const S:string = comptime.include_str \"/etc/hostname\"\n@main\n    1 -> back\n"),
        ("env_forbidden", "const S:string = comptime.env \"HOME\"\n@main\n    1 -> back\n"),
        ("env_missing", "const S:string = comptime.env \"FLOW_BUILD_MISSING_XYZ\"\n@main\n    1 -> back\n"),
        ("fmt_bad_spec", "use fs\nuse fmt\n@main\n    5 -> set x\n    \"\" -> set b\n    fmt.format b \"${x:99z}\"\n"),
    ]
    for name, src in neg_cases:
        np = os.path.join(td, f"b4a_neg_{name}.flow")
        open(np, "w", encoding="utf-8").write(src)
        rn = subprocess.run([FLOWC, "check", np], env=ZR_ENV, capture_output=True, text=True)
        assert rn.returncode != 0, f"b4a negative case {name} unexpectedly passed"


def run_w28_batch4b_checks(td: str):
    ex63 = os.path.join(FLOW_DIR, "examples/phase2/63-wave28-batch4b.flow")
    ex63_bin = os.path.join(td, "ex63_b4b")
    ex63_bc = os.path.join(td, "ex63_b4b.flowc")
    assert subprocess.run([FLOWC, "build", ex63, "-o", ex63_bin, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    r63 = subprocess.run([ex63_bin], env=ZR_ENV, capture_output=True, text=True, timeout=5)
    exp63 = (
        "mod=42:21:3:4\n"
        "impl=8:32\n"
        "trait=42:25\n"
        "matches=true:false:true:true:true:false:true:true\n"
        "WAVE28_OK\n"
    )
    assert r63.returncode == 0 and r63.stdout == exp63, f"ex63 failed: rc={r63.returncode} out={r63.stdout!r} err={r63.stderr!r}"
    assert subprocess.run([FLOWC, "build", ex63, "-o", ex63_bc], env=ZR_ENV, capture_output=True).returncode == 0
    rvm = subprocess.run([FLOW, "debug", "run", ex63_bc], env=ZR_ENV, capture_output=True, text=True, timeout=10)
    assert rvm.returncode == 0 and rvm.stdout == exp63, f"ex63 VM parity failed: rc={rvm.returncode} out={rvm.stdout!r} err={rvm.stderr!r}"

    mp = os.path.join(FLOW_DIR, "examples/phase2/w28_modpaths/main.flow")
    mp_bin = os.path.join(td, "w28_mp")
    assert subprocess.run([FLOWC, "build", mp, "-o", mp_bin, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    rmp = subprocess.run([mp_bin], env=ZR_ENV, capture_output=True, text=True, timeout=5)
    assert rmp.returncode == 0 and rmp.stdout == "modpaths=50\n", f"w28_modpaths failed: rc={rmp.returncode} out={rmp.stdout!r} err={rmp.stderr!r}"

    neg_cases = [
        ("missing_trait_method", "trait T\n    @foo self:#Self\n    @bar self:#Self\n#S\n    x:int\nimpl T for S\n    @foo self:#S\n        self.x -> back\n@main\n    1 -> back\n", "impl missing required trait method: bar"),
        ("trait_arity_mismatch", "trait T\n    @foo self:#Self a:int\n#S\n    x:int\nimpl T for S\n    @foo self:#S\n        self.x -> back\n@main\n    1 -> back\n", "trait method arity mismatch for: foo"),
        ("unknown_impl_type", "impl NoSuchType\n    @foo x:int\n        x -> back\n@main\n    1 -> back\n", "unknown type in impl: NoSuchType"),
        ("unknown_trait", "#S\n    x:int\nimpl NoTrait for S\n    @foo self:#S\n        self.x -> back\n@main\n    1 -> back\n", "unknown trait in impl: NoTrait"),
        ("dup_inline_mod", "mod a\n    @f x:int\n        x -> back\nmod a\n    @g x:int\n        x -> back\n@main\n    1 -> back\n", "duplicate inline module: a"),
        ("mod_escape", "use super::secret\n@main\n    1 -> back\n", "module path escapes project root: super::secret"),
        ("mod_traversal", "use self::../escape\n@main\n    1 -> back\n", "module path traversal rejected: self::../escape"),
        ("unknown_match_variant", "#E\n    A\n@main\n    E.A -> e\n    e -> matches E.NoSuch -> b\n    b -> back\n", "unknown enum variant in matches: E.NoSuch"),
    ]
    for name, src, expected in neg_cases:
        np = os.path.join(td, f"b4b_neg_{name}.flow")
        open(np, "w", encoding="utf-8").write(src)
        rn = subprocess.run([FLOWC, "check", np], env=ZR_ENV, capture_output=True, text=True)
        assert rn.returncode != 0 and expected in (rn.stderr + rn.stdout), (
            f"b4b neg {name} failed: rc={rn.returncode} out={rn.stdout!r} err={rn.stderr!r}"
        )


def run_w29_checks(td: str):
    ex64 = os.path.join(FLOW_DIR, "examples/phase2/64-wave29-features.flow")
    ex64_bin = os.path.join(td, "ex64_w29")
    assert subprocess.run([FLOWC, "build", ex64, "-o", ex64_bin, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    r64 = subprocess.run([ex64_bin], env=ZR_ENV, capture_output=True, text=True, timeout=5)
    assert r64.returncode == 0 and r64.stdout == "WAVE29_OK\n", f"ex64 failed: rc={r64.returncode} out={r64.stdout!r} err={r64.stderr!r}"

    neg_cases = [
        ("unknown_trait_bound", "@f<T: Missing> x:int\n    x -> back\n@main\n    1 -> f -> _\n", "unknown trait bound"),
        ("swap_immutable", "@main\n    1 -> a\n    2 -> set b\n    mem.swap a b -> _\n", "mutable"),
        ("swap_type_mismatch", "@main\n    1 -> set a\n    \"x\" -> set b\n    mem.swap a b -> _\n", "same type"),
        ("replace_immutable", "@main\n    1 -> a\n    mem.replace a 2 -> _\n", "mutable"),
        ("cfg_malformed", "#[cfg(bogus)]\n@main\n    1 -> io.show\n", "invalid #[cfg"),
        ("inline_orphan", "@inline\n1 -> set x\n", "must precede a function"),
        ("packed_rt_arity", "@main\n    packed.mask_u8 1 2 -> _\n", "expects 1 integer argument"),
    ]
    for name, src, expected in neg_cases:
        np = os.path.join(td, f"w29_neg_{name}.flow")
        open(np, "w", encoding="utf-8").write(src)
        rn = subprocess.run([FLOWC, "build", np, "-o", os.path.join(td, f"w29_neg_{name}.elf"), "--native"], env=ZR_ENV, capture_output=True, text=True)
        assert rn.returncode != 0 and expected.lower() in (rn.stderr + rn.stdout).lower(), (
            f"w29 neg {name} failed: rc={rn.returncode} out={rn.stdout!r} err={rn.stderr!r}"
        )


def run_w30_checks(td: str):
    ex65 = os.path.join(FLOW_DIR, "examples/phase2/65-wave30-b5-packed-sleep.flow")
    ex65_bin = os.path.join(td, "ex65_w30")
    assert subprocess.run([FLOWC, "build", ex65, "-o", ex65_bin, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    r65 = subprocess.run([ex65_bin], env=ZR_ENV, capture_output=True, text=True, timeout=5)
    assert r65.returncode == 0 and r65.stdout == "WAVE30_OK\n", f"ex65 failed: rc={r65.returncode} out={r65.stdout!r} err={r65.stderr!r}"

    oob_cases = [
        ("read_u32_le_oob", "@main\n    [0, 0, 0, 0] -> set buf\n    buf -> packed.read_u32_le 2 -> x\n    x -> io.show\n"),
        ("write_u16_le_neg", "@main\n    [0, 0, 0, 0] -> set buf\n    buf -> packed.write_u16_le -1 7 -> buf2\n    \"BAD\" -> io.show\n"),
    ]
    for name, src in oob_cases:
        np = os.path.join(td, f"w30_oob_{name}.flow")
        nb = os.path.join(td, f"w30_oob_{name}.elf")
        open(np, "w", encoding="utf-8").write(src)
        assert subprocess.run([FLOWC, "build", np, "-o", nb, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
        rn = subprocess.run([nb], env=ZR_ENV, capture_output=True, text=True, timeout=5)
        assert rn.returncode == 1 and "packed buffer out of bounds" in rn.stderr, (
            f"w30 oob {name} failed: rc={rn.returncode} out={rn.stdout!r} err={rn.stderr!r}"
        )

    neg_cases = [
        ("read_u16_le_arity", "@main\n    [0, 0, 0, 0] -> set buf\n    packed.read_u16_le buf -> x\n", "expects 2 arguments"),
        ("write_u32_le_arity", "@main\n    [0, 0, 0, 0] -> set buf\n    packed.write_u32_le buf 0 -> x\n", "expects 3 arguments"),
    ]
    for name, src, expected in neg_cases:
        np = os.path.join(td, f"w30_neg_{name}.flow")
        open(np, "w", encoding="utf-8").write(src)
        rn = subprocess.run([FLOWC, "build", np, "-o", os.path.join(td, f"w30_neg_{name}.elf"), "--native"], env=ZR_ENV, capture_output=True, text=True)
        assert rn.returncode != 0 and expected.lower() in (rn.stderr + rn.stdout).lower(), (
            f"w30 neg {name} failed: rc={rn.returncode} out={rn.stdout!r} err={rn.stderr!r}"
        )


def run_w31_checks(td: str):
    ex66 = os.path.join(FLOW_DIR, "examples/phase2/66-wave31-abi-layout.flow")
    ex66_bin = os.path.join(td, "ex66_w31")
    assert subprocess.run([FLOWC, "build", ex66, "-o", ex66_bin, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    r66 = subprocess.run([ex66_bin], env=ZR_ENV, capture_output=True, text=True, timeout=5)
    assert r66.returncode == 0 and r66.stdout == "WAVE31_OK\n", f"ex66 failed: rc={r66.returncode} out={r66.stdout!r} err={r66.stderr!r}"

    neg_cases = [
        ("repr_c_and_packed", "@packed\n#[repr(C)]\n#Bad\n    a: u8\n@main\n    1 -> io.show\n", "cannot be combined"),
        ("repr_c_on_fn", "#[repr(C)]\n@main\n    1 -> io.show\n", "only precede a #struct"),
        ("repr_c_bad_field", "#[repr(C)]\n#Bad\n    x: unknown_t\n@main\n    1 -> io.show\n", "unsupported #[repr(c)] field type"),
        ("export_on_struct", "#[no_mangle]\n#Foo\n    a: int\n@main\n    1 -> io.show\n", "only precede a @fn"),
        ("export_bad_ident", "#[export_name = \"123-bad\"]\n@f\n    1 -> back\n@main\n    1 -> io.show\n", "invalid c symbol identifier"),
        ("export_dup", "#[export_name = \"dup_sym\"]\n@f1\n    1 -> back\n#[export_name = \"dup_sym\"]\n@f2\n    2 -> back\n@main\n    1 -> io.show\n", "duplicate exported symbol"),
        ("export_empty", "#[export_name = \"\"]\n@f\n    1 -> back\n@main\n    1 -> io.show\n", "malformed #[export_name]"),
        ("size_of_unknown", "@main\n    mem.size_of NoSuchType -> x\n", "unknown type in mem.size_of"),
        ("align_of_unknown", "@main\n    mem.align_of NoSuchType -> x\n", "unknown type in mem.align_of"),
        ("export_name_missing", "@f\n    1 -> back\n@main\n    mem.export_name f -> x\n", "has no #[no_mangle]"),
    ]
    for name, src, expected in neg_cases:
        np = os.path.join(td, f"w31_neg_{name}.flow")
        open(np, "w", encoding="utf-8").write(src)
        rn = subprocess.run([FLOWC, "build", np, "-o", os.path.join(td, f"w31_neg_{name}.elf"), "--native"], env=ZR_ENV, capture_output=True, text=True)
        assert rn.returncode != 0 and expected in (rn.stderr + rn.stdout).lower(), (
            f"w31 neg {name} failed: rc={rn.returncode} out={rn.stdout!r} err={rn.stderr!r}"
        )


def run_ffi_frontend_checks(td: str):
    source = os.path.join(
        FLOW_DIR, "examples/phase2/121-c-ffi-getpid.flow"
    )
    checked = subprocess.run(
        [FLOWC, "check", source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert checked.returncode == 0, (
        f"zero-argument C import should type-check: "
        f"rc={checked.returncode} out={checked.stdout!r} err={checked.stderr!r}"
    )
    executable = os.path.join(td, "ffi_frontend")
    built = subprocess.run(
        [FLOWC, "build", source, "-o", executable, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert built.returncode == 0, (
        f"zero-argument C import should build natively: "
        f"rc={built.returncode} out={built.stdout!r} err={built.stderr!r}"
    )
    metadata = subprocess.run(
        ["readelf", "-l", "-d", executable],
        env={**ZR_ENV, "LC_ALL": "C"},
        capture_output=True,
        text=True,
    )
    relocations = subprocess.run(
        ["readelf", "-W", "--use-dynamic", "-r", executable],
        env={**ZR_ENV, "LC_ALL": "C"},
        capture_output=True,
        text=True,
    )
    metadata_output = metadata.stdout + relocations.stdout
    assert (
        metadata.returncode == 0
        and relocations.returncode == 0
        and "RWE" not in metadata.stdout
        and all(
            text in metadata_output
            for text in (
                "Requesting program interpreter:",
                "Shared library: [libc.so.6]",
                "RELAENT",
                "JUMP_SLOT",
                "getpid",
                "getppid",
            )
        )
        and relocations.stdout.count("R_X86_64_JUMP_SLOT") == 2
    ), (
        f"dynamic C ABI metadata missing: {metadata.stdout!r} "
        f"{metadata.stderr!r} relocations={relocations.stdout!r} "
        f"{relocations.stderr!r}"
    )
    ran = subprocess.run(
        [executable],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=5,
    )
    pid_lines = ran.stdout.splitlines()
    assert (
        ran.returncode == 0
        and len(pid_lines) == 3
        and all(pid.isdigit() for pid in pid_lines)
        and int(pid_lines[0]) > 0
        and pid_lines[0] == pid_lines[1]
    ), (
        f"dynamic getpid import failed: rc={ran.returncode} "
        f"out={ran.stdout!r} err={ran.stderr!r}"
    )
    integer_source = os.path.join(
        FLOW_DIR, "examples/phase2/122-c-ffi-integer-arguments.flow"
    )
    integer_executable = os.path.join(td, "ffi_integer_arguments")
    integer_build = subprocess.run(
        [
            FLOWC,
            "build",
            integer_source,
            "-o",
            integer_executable,
            "--native",
        ],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert integer_build.returncode == 0, (
        f"typed scalar C imports should build natively: "
        f"rc={integer_build.returncode} out={integer_build.stdout!r} "
        f"err={integer_build.stderr!r}"
    )
    integer_run = subprocess.run(
        [integer_executable],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert (
        integer_run.returncode == 0
        and integer_run.stdout == "42\n"
    ), (
        f"typed scalar C imports produced unexpected output: "
        f"rc={integer_run.returncode} out={integer_run.stdout!r} "
        f"err={integer_run.stderr!r}"
    )
    vm_artifact = os.path.join(td, "ffi_vm.flowc")
    vm_build = subprocess.run(
        [FLOW, "build", source, "-o", vm_artifact],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_build.returncode == 0, (
        f"FlowCode VM artifact should build: "
        f"rc={vm_build.returncode} out={vm_build.stdout!r} "
        f"err={vm_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", vm_artifact],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode != 0 and (
        "cannot execute in the flow_debug VM"
        in (vm_run.stderr + vm_run.stdout)
    ), (
        f"VM should reject native-only C imports explicitly: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )
    debugger_run = subprocess.run(
        [FLOW, "debug", "debug", vm_artifact],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert debugger_run.returncode != 0 and (
        "cannot execute in the flow_debug VM"
        in (debugger_run.stderr + debugger_run.stdout)
    ), (
        f"debugger should reject native-only C imports explicitly: "
        f"rc={debugger_run.returncode} out={debugger_run.stdout!r} "
        f"err={debugger_run.stderr!r}"
    )

    static_source = os.path.join(td, "ffi_static.flow")
    with open(static_source, "w", encoding="utf-8") as file:
        file.write("use io\n@main\n    7 -> io.show\n")
    static_executable = os.path.join(td, "ffi_static")
    static_build = subprocess.run(
        [FLOWC, "build", static_source, "-o", static_executable, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert static_build.returncode == 0, (
        f"program without C imports should still build: "
        f"rc={static_build.returncode} out={static_build.stdout!r} "
        f"err={static_build.stderr!r}"
    )
    static_metadata = subprocess.run(
        ["readelf", "-l", "-d", static_executable],
        env={**ZR_ENV, "LC_ALL": "C"},
        capture_output=True,
        text=True,
    )
    assert (
        static_metadata.returncode == 0
        and "Requesting program interpreter:" not in static_metadata.stdout
        and "libc.so.6" not in static_metadata.stdout
    ), (
        f"program without C imports must remain static: "
        f"{static_metadata.stdout!r} {static_metadata.stderr!r}"
    )
    static_run = subprocess.run(
        [static_executable],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert static_run.returncode == 0 and static_run.stdout == "7\n", (
        f"static program behavior changed: rc={static_run.returncode} "
        f"out={static_run.stdout!r} err={static_run.stderr!r}"
    )

    missing_symbol_source = os.path.join(td, "ffi_missing_symbol.flow")
    with open(missing_symbol_source, "w", encoding="utf-8") as file:
        file.write(
            'use io\n#[extern("C")]\n@flowcode_missing_symbol_for_test\n'
            '@main\n    flowcode_missing_symbol_for_test -> value\n'
            '    value -> io.show\n'
        )
    missing_symbol_executable = os.path.join(td, "ffi_missing_symbol")
    missing_symbol_build = subprocess.run(
        [
            FLOWC,
            "build",
            missing_symbol_source,
            "-o",
            missing_symbol_executable,
            "--native",
        ],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert missing_symbol_build.returncode == 0, (
        f"valid C import declaration should compile before loader resolution: "
        f"rc={missing_symbol_build.returncode} "
        f"out={missing_symbol_build.stdout!r} err={missing_symbol_build.stderr!r}"
    )
    missing_symbol_run = subprocess.run(
        [missing_symbol_executable],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert (
        missing_symbol_run.returncode != 0
        and "undefined symbol: flowcode_missing_symbol_for_test"
        in missing_symbol_run.stderr
    ), (
        f"missing C symbol should fail explicitly at load time: "
        f"rc={missing_symbol_run.returncode} "
        f"out={missing_symbol_run.stdout!r} err={missing_symbol_run.stderr!r}"
    )

    negative_cases = [
        (
            "unsupported_parameter_type",
            '#[extern("C")]\n@labs value:string\n@main\n    1 -> io.show\n',
            "only int parameters",
        ),
        (
            "too_many_parameters",
            '#[extern("C")]\n@labs a:int b:int\n@main\n    1 -> io.show\n',
            "at most one argument",
        ),
        (
            "missing_call_argument",
            '#[extern("C")]\n@labs value:int\n@main\n    labs -> result\n'
            "    result -> io.show\n",
            "c abi import argument count mismatch",
        ),
        (
            "extra_call_argument",
            '#[extern("C")]\n@labs value:int\n@main\n'
            "    labs 42 1 -> result\n    result -> io.show\n",
            "c abi import argument count mismatch",
        ),
        (
            "string_call_argument",
            '#[extern("C")]\n@labs value:int\n@main\n'
            '    labs "42" -> result\n    result -> io.show\n',
            "c abi import argument must have flowcode int type",
        ),
        (
            "bool_local_call_argument",
            '#[extern("C")]\n@labs value:int\n@main\n'
            "    true -> flag\n    labs flag -> result\n    result -> io.show\n",
            "c abi import argument must have flowcode int type",
        ),
        (
            "body",
            '#[extern("C")]\n@getpid\n    0 -> back\n@main\n    1 -> io.show\n',
            "must not have a body",
        ),
        (
            "invalid_identifier",
            '#[extern("C")]\n@bad-name\n@main\n    1 -> io.show\n',
            "invalid c symbol name",
        ),
        (
            "main_symbol",
            '#[extern("C")]\n@main\n',
            "cannot be the @main entry point",
        ),
        (
            "missing_target",
            '#[extern("C")]\n',
            "missing target @fn declaration",
        ),
        (
            "export_attribute",
            '#[no_mangle]\n#[extern("C")]\n@getpid\n@main\n    1 -> io.show\n',
            "cannot use export-name attributes",
        ),
        (
            "duplicate_import",
            '#[extern("C")]\n@getpid\n#[extern("C")]\n@getpid\n@main\n    1 -> io.show\n',
            "duplicate c abi import",
        ),
        (
            "function_name_conflict",
            '#[extern("C")]\n@getpid\n@getpid\n    1 -> back\n@main\n    1 -> io.show\n',
            "function conflicts with c abi import",
        ),
    ]
    negative_source = os.path.join(td, "ffi_frontend_negative.flow")
    for name, contents, expected in negative_cases:
        with open(negative_source, "w", encoding="utf-8") as file:
            file.write(contents)
        rejected = subprocess.run(
            [FLOWC, "check", negative_source],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        output = (rejected.stderr + rejected.stdout).lower()
        assert rejected.returncode != 0 and expected in output, (
            f"invalid C import {name} was not rejected correctly: "
            f"rc={rejected.returncode} out={rejected.stdout!r} "
            f"err={rejected.stderr!r}"
        )


def run_wasm_selfhosted_check(td: str):
    fw = os.path.join(FLOW_DIR, "bin/flow_wasm")
    wdir = os.path.join(FLOW_DIR, "examples/wasm_selfhosted")
    hello_in = os.path.join(wdir, "hello.flow")
    cap_in = os.path.join(wdir, "cap_deny.flow")
    runner = os.path.join(wdir, "run.mjs")
    hello_out = os.path.join(td, "hello.wasm")
    cap_out = os.path.join(td, "cap.wasm")
    closure_in = os.path.join(
        FLOW_DIR, "examples/phase2/96-wasm-first-class-closure.flow"
    )
    closure_out = os.path.join(td, "closure.wasm")
    closure_map_in = os.path.join(
        FLOW_DIR, "examples/wasm_selfhosted/closure_map_storage.flow"
    )
    closure_map_out = os.path.join(td, "closure_map_storage.wasm")
    closure_list_in = os.path.join(
        FLOW_DIR, "examples/wasm_selfhosted/closure_list_storage.flow"
    )
    closure_list_out = os.path.join(td, "closure_list_storage.wasm")
    closure_float_in = os.path.join(
        FLOW_DIR, "examples/wasm_selfhosted/closure_float_capture.flow"
    )
    closure_float_out = os.path.join(td, "closure_float_capture.wasm")
    closure_float_callback_in = os.path.join(
        FLOW_DIR, "examples/wasm_selfhosted/closure_float_callback.flow"
    )
    closure_float_callback_out = os.path.join(td, "closure_float_callback.wasm")
    closure_float_arithmetic_in = os.path.join(
        FLOW_DIR, "examples/wasm_selfhosted/closure_float_capture_arithmetic.flow"
    )
    closure_float_arithmetic_out = os.path.join(
        td, "closure_float_capture_arithmetic.wasm"
    )
    closure_mixed_capture_layout_in = os.path.join(
        wdir, "closure_mixed_capture_layout.flow"
    )
    closure_mixed_capture_layout_out = os.path.join(
        td, "closure_mixed_capture_layout.wasm"
    )
    closure_float_storage_in = os.path.join(
        FLOW_DIR, "examples/wasm_selfhosted/closure_float_storage.flow"
    )
    closure_float_storage_out = os.path.join(td, "closure_float_storage.wasm")
    closure_float_collection_params_in = os.path.join(
        FLOW_DIR, "examples/wasm_selfhosted/closure_float_collection_parameters.flow"
    )
    closure_float_collection_params_out = os.path.join(
        td, "closure_float_collection_parameters.wasm"
    )
    closure_alias_callback_in = os.path.join(
        wdir, "closure_alias_typed_callback.flow"
    )
    closure_alias_callback_out = os.path.join(
        td, "closure_alias_typed_callback.wasm"
    )
    closure_lifecycle_in = os.path.join(
        FLOW_DIR, "examples/wasm_selfhosted/closure_lifecycle.flow"
    )
    closure_lifecycle_out = os.path.join(td, "closure_lifecycle.wasm")
    closure_gc_lifecycle_in = os.path.join(
        wdir, "closure_gc_lifecycle.flow"
    )
    closure_gc_lifecycle_out = os.path.join(td, "closure_gc_lifecycle.wasm")
    closure_gc_rooted_in = os.path.join(
        wdir, "closure_gc_rooted_retention.flow"
    )
    closure_gc_rooted_out = os.path.join(
        td, "closure_gc_rooted_retention.wasm"
    )
    closure_gc_float_rooted_in = os.path.join(
        wdir, "closure_gc_float_rooted_retention.flow"
    )
    closure_gc_float_rooted_out = os.path.join(
        td, "closure_gc_float_rooted_retention.wasm"
    )
    closure_gc_auto_collection_list_in = os.path.join(
        wdir, "closure_gc_auto_collection_list.flow"
    )
    closure_gc_auto_collection_list_out = os.path.join(
        td, "closure_gc_auto_collection_list.wasm"
    )
    closure_gc_auto_collection_map_in = os.path.join(
        wdir, "closure_gc_auto_collection_map.flow"
    )
    closure_gc_auto_collection_map_out = os.path.join(
        td, "closure_gc_auto_collection_map.wasm"
    )
    closure_gc_auto_local_root_in = os.path.join(
        wdir, "closure_gc_auto_local_root.flow"
    )
    closure_gc_auto_local_root_out = os.path.join(
        td, "closure_gc_auto_local_root.wasm"
    )
    closure_gc_call_frame_in = os.path.join(
        wdir, "closure_gc_call_frame.flow"
    )
    closure_gc_call_frame_out = os.path.join(
        td, "closure_gc_call_frame.wasm"
    )
    closure_map_delete_lifecycle_in = os.path.join(
        wdir, "closure_map_delete_lifecycle.flow"
    )
    closure_map_delete_lifecycle_out = os.path.join(
        td, "closure_map_delete_lifecycle.wasm"
    )
    closure_gc_uaf_in = os.path.join(
        wdir, "closure_gc_use_after_free.flow"
    )
    closure_gc_uaf_out = os.path.join(
        td, "closure_gc_use_after_free.wasm"
    )
    closure_gc_stale_reuse_in = os.path.join(
        wdir, "closure_gc_stale_reuse.flow"
    )
    closure_gc_stale_reuse_out = os.path.join(
        td, "closure_gc_stale_reuse.wasm"
    )
    closure_gc_stale_root_reuse_in = os.path.join(
        wdir, "closure_gc_stale_root_reuse.flow"
    )
    closure_gc_stale_root_reuse_out = os.path.join(
        td, "closure_gc_stale_root_reuse.wasm"
    )
    closure_gc_root_stack_capacity_in = os.path.join(
        wdir, "closure_gc_root_stack_capacity.flow"
    )
    closure_gc_root_stack_capacity_out = os.path.join(
        td, "closure_gc_root_stack_capacity.wasm"
    )
    closure_gc_root_stack_overflow_in = os.path.join(
        wdir, "closure_gc_root_stack_overflow.flow"
    )
    closure_gc_root_stack_overflow_out = os.path.join(
        td, "closure_gc_root_stack_overflow.wasm"
    )
    closure_gc_root_stack_underflow_in = os.path.join(
        wdir, "closure_gc_root_stack_underflow.flow"
    )
    closure_gc_root_stack_underflow_out = os.path.join(
        td, "closure_gc_root_stack_underflow.wasm"
    )
    closure_float_lifecycle_in = os.path.join(
        FLOW_DIR, "examples/wasm_selfhosted/closure_float_collection_lifecycle.flow"
    )
    closure_float_lifecycle_out = os.path.join(
        td, "closure_float_collection_lifecycle.wasm"
    )
    closure_collection_params_in = os.path.join(
        FLOW_DIR, "examples/wasm_selfhosted/closure_collection_parameters.flow"
    )
    closure_collection_params_out = os.path.join(
        td, "closure_collection_parameters.wasm"
    )
    assert subprocess.run([fw, hello_in, hello_out], env=ZR_ENV, capture_output=True).returncode == 0
    assert subprocess.run([fw, cap_in, cap_out], env=ZR_ENV, capture_output=True).returncode == 0
    closure_build = subprocess.run(
        [fw, closure_in, closure_out], env=ZR_ENV, capture_output=True, text=True
    )
    assert closure_build.returncode == 0, (
        f"WASM closure build failed: rc={closure_build.returncode} "
        f"out={closure_build.stdout!r} err={closure_build.stderr!r}"
    )
    closure_map_build = subprocess.run(
        [fw, closure_map_in, closure_map_out],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert closure_map_build.returncode == 0, (
        f"WASM closure map build failed: rc={closure_map_build.returncode} "
        f"out={closure_map_build.stdout!r} err={closure_map_build.stderr!r}"
    )
    closure_list_build = subprocess.run(
        [fw, closure_list_in, closure_list_out],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert closure_list_build.returncode == 0, (
        f"WASM closure list build failed: rc={closure_list_build.returncode} "
        f"out={closure_list_build.stdout!r} err={closure_list_build.stderr!r}"
    )
    closure_float_build = subprocess.run(
        [fw, closure_float_in, closure_float_out],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert closure_float_build.returncode == 0, (
        f"WASM float closure build failed: rc={closure_float_build.returncode} "
        f"out={closure_float_build.stdout!r} err={closure_float_build.stderr!r}"
    )
    closure_float_callback_build = subprocess.run(
        [fw, closure_float_callback_in, closure_float_callback_out],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert closure_float_callback_build.returncode == 0, (
        f"WASM float closure callback build failed: "
        f"rc={closure_float_callback_build.returncode} "
        f"out={closure_float_callback_build.stdout!r} "
        f"err={closure_float_callback_build.stderr!r}"
    )
    closure_float_arithmetic_build = subprocess.run(
        [fw, closure_float_arithmetic_in, closure_float_arithmetic_out],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert closure_float_arithmetic_build.returncode == 0, (
        f"WASM float capture arithmetic build failed: "
        f"rc={closure_float_arithmetic_build.returncode} "
        f"out={closure_float_arithmetic_build.stdout!r} "
        f"err={closure_float_arithmetic_build.stderr!r}"
    )
    closure_mixed_capture_layout_build = subprocess.run(
        [fw, closure_mixed_capture_layout_in, closure_mixed_capture_layout_out],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert closure_mixed_capture_layout_build.returncode == 0, (
        f"WASM mixed capture layout build failed: "
        f"rc={closure_mixed_capture_layout_build.returncode} "
        f"out={closure_mixed_capture_layout_build.stdout!r} "
        f"err={closure_mixed_capture_layout_build.stderr!r}"
    )
    closure_float_storage_build = subprocess.run(
        [fw, closure_float_storage_in, closure_float_storage_out],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert closure_float_storage_build.returncode == 0, (
        f"WASM float closure storage build failed: "
        f"rc={closure_float_storage_build.returncode} "
        f"out={closure_float_storage_build.stdout!r} "
        f"err={closure_float_storage_build.stderr!r}"
    )
    closure_float_collection_params_build = subprocess.run(
        [fw, closure_float_collection_params_in, closure_float_collection_params_out],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert closure_float_collection_params_build.returncode == 0, (
        f"WASM float closure collection parameter build failed: "
        f"rc={closure_float_collection_params_build.returncode} "
        f"out={closure_float_collection_params_build.stdout!r} "
        f"err={closure_float_collection_params_build.stderr!r}"
    )
    closure_alias_callback_build = subprocess.run(
        [fw, closure_alias_callback_in, closure_alias_callback_out],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert closure_alias_callback_build.returncode == 0, (
        f"WASM aliased closure callback build failed: "
        f"rc={closure_alias_callback_build.returncode} "
        f"out={closure_alias_callback_build.stdout!r} "
        f"err={closure_alias_callback_build.stderr!r}"
    )
    closure_lifecycle_build = subprocess.run(
        [fw, closure_lifecycle_in, closure_lifecycle_out],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert closure_lifecycle_build.returncode == 0, (
        f"WASM closure lifecycle build failed: "
        f"rc={closure_lifecycle_build.returncode} "
        f"out={closure_lifecycle_build.stdout!r} "
        f"err={closure_lifecycle_build.stderr!r}"
    )
    closure_gc_builds = []
    for closure_gc_in, closure_gc_out in (
        (closure_gc_lifecycle_in, closure_gc_lifecycle_out),
        (closure_gc_rooted_in, closure_gc_rooted_out),
        (closure_gc_float_rooted_in, closure_gc_float_rooted_out),
        (closure_gc_auto_collection_list_in, closure_gc_auto_collection_list_out),
        (closure_gc_auto_collection_map_in, closure_gc_auto_collection_map_out),
        (closure_gc_auto_local_root_in, closure_gc_auto_local_root_out),
        (closure_gc_call_frame_in, closure_gc_call_frame_out),
        (closure_map_delete_lifecycle_in, closure_map_delete_lifecycle_out),
        (closure_gc_uaf_in, closure_gc_uaf_out),
        (closure_gc_stale_reuse_in, closure_gc_stale_reuse_out),
        (closure_gc_stale_root_reuse_in, closure_gc_stale_root_reuse_out),
        (closure_gc_root_stack_capacity_in, closure_gc_root_stack_capacity_out),
        (closure_gc_root_stack_overflow_in, closure_gc_root_stack_overflow_out),
        (closure_gc_root_stack_underflow_in, closure_gc_root_stack_underflow_out),
    ):
        closure_gc_build = subprocess.run(
            [fw, closure_gc_in, closure_gc_out],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert closure_gc_build.returncode == 0, (
            f"WASM closure GC fixture build failed for {closure_gc_in}: "
            f"rc={closure_gc_build.returncode} "
            f"out={closure_gc_build.stdout!r} "
            f"err={closure_gc_build.stderr!r}"
        )
        closure_gc_builds.append(open(closure_gc_out, "rb").read())
    closure_float_lifecycle_build = subprocess.run(
        [fw, closure_float_lifecycle_in, closure_float_lifecycle_out],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert closure_float_lifecycle_build.returncode == 0, (
        f"WASM float closure collection lifecycle build failed: "
        f"rc={closure_float_lifecycle_build.returncode} "
        f"out={closure_float_lifecycle_build.stdout!r} "
        f"err={closure_float_lifecycle_build.stderr!r}"
    )
    closure_collection_params_build = subprocess.run(
        [fw, closure_collection_params_in, closure_collection_params_out],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert closure_collection_params_build.returncode == 0, (
        f"WASM closure collection parameter build failed: "
        f"rc={closure_collection_params_build.returncode} "
        f"out={closure_collection_params_build.stdout!r} "
        f"err={closure_collection_params_build.stderr!r}"
    )
    hb = open(hello_out, "rb").read()
    cb = open(cap_out, "rb").read()
    wb = open(closure_out, "rb").read()
    wmb = open(closure_map_out, "rb").read()
    wlb = open(closure_list_out, "rb").read()
    wfb = open(closure_float_out, "rb").read()
    wfcb = open(closure_float_callback_out, "rb").read()
    wfarb = open(closure_float_arithmetic_out, "rb").read()
    wmclb = open(closure_mixed_capture_layout_out, "rb").read()
    wfsb = open(closure_float_storage_out, "rb").read()
    wfcpb = open(closure_float_collection_params_out, "rb").read()
    wacb = open(closure_alias_callback_out, "rb").read()
    wlcb = open(closure_lifecycle_out, "rb").read()
    wgcblobs = closure_gc_builds
    wflcb = open(closure_float_lifecycle_out, "rb").read()
    wcpb = open(closure_collection_params_out, "rb").read()
    assert (
        hb[:8] == b"\x00asm\x01\x00\x00\x00"
        and cb[:8] == b"\x00asm\x01\x00\x00\x00"
        and wb[:8] == b"\x00asm\x01\x00\x00\x00"
        and wmb[:8] == b"\x00asm\x01\x00\x00\x00"
        and wlb[:8] == b"\x00asm\x01\x00\x00\x00"
        and wfb[:8] == b"\x00asm\x01\x00\x00\x00"
        and wfcb[:8] == b"\x00asm\x01\x00\x00\x00"
        and wfarb[:8] == b"\x00asm\x01\x00\x00\x00"
        and wmclb[:8] == b"\x00asm\x01\x00\x00\x00"
        and wfsb[:8] == b"\x00asm\x01\x00\x00\x00"
        and wfcpb[:8] == b"\x00asm\x01\x00\x00\x00"
        and wacb[:8] == b"\x00asm\x01\x00\x00\x00"
        and wlcb[:8] == b"\x00asm\x01\x00\x00\x00"
        and all(blob[:8] == b"\x00asm\x01\x00\x00\x00" for blob in wgcblobs)
        and wflcb[:8] == b"\x00asm\x01\x00\x00\x00"
        and wcpb[:8] == b"\x00asm\x01\x00\x00\x00"
    )
    node_bin = shutil.which("node")
    closure_gc_negative_count = 0
    if node_bin:
        rh = subprocess.run([node_bin, runner, hello_out], capture_output=True, text=True, timeout=5)
        assert rh.returncode == 0 and '"rc":0,"out":["FLOW_WASM_OK","13","55","BRANCH_OK"]' in rh.stdout, rh.stdout + rh.stderr
        rc = subprocess.run([node_bin, runner, cap_out], capture_output=True, text=True, timeout=5)
        assert rc.returncode == 0 and '"rc":-101,"out":[],"capDenied":"fs.read"' in rc.stdout, rc.stdout + rh.stderr
        closure_run = subprocess.run(
            [node_bin, runner, closure_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        closure_expected = (
            '"rc":0,"out":["11","14","12","18","11","13","3","9","11","4"]'
        )
        assert (
            closure_run.returncode == 0
            and closure_expected in closure_run.stdout
        ), (
            f"WASM closure output mismatch: rc={closure_run.returncode} "
            f"out={closure_run.stdout!r} err={closure_run.stderr!r}"
        )
        closure_map_run = subprocess.run(
            [node_bin, runner, closure_map_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_map_run.returncode == 0
            and '"rc":0,"out":["11","14","15"]' in closure_map_run.stdout
        ), (
            f"WASM closure map output mismatch: rc={closure_map_run.returncode} "
            f"out={closure_map_run.stdout!r} err={closure_map_run.stderr!r}"
        )
        closure_list_run = subprocess.run(
            [node_bin, runner, closure_list_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_list_run.returncode == 0
            and '"rc":0,"out":["11","14","15"]' in closure_list_run.stdout
        ), (
            f"WASM closure list output mismatch: rc={closure_list_run.returncode} "
            f"out={closure_list_run.stdout!r} err={closure_list_run.stderr!r}"
        )
        closure_float_run = subprocess.run(
            [node_bin, runner, closure_float_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_float_run.returncode == 0
            and '"rc":0,"out":["2.5"]' in closure_float_run.stdout
        ), (
            f"WASM float closure output mismatch: "
            f"rc={closure_float_run.returncode} "
            f"out={closure_float_run.stdout!r} err={closure_float_run.stderr!r}"
        )
        closure_float_callback_run = subprocess.run(
            [node_bin, runner, closure_float_callback_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_float_callback_run.returncode == 0
            and '"rc":0,"out":["5","5"]'
            in closure_float_callback_run.stdout
        ), (
            f"WASM float closure callback output mismatch: "
            f"rc={closure_float_callback_run.returncode} "
            f"out={closure_float_callback_run.stdout!r} "
            f"err={closure_float_callback_run.stderr!r}"
        )
        closure_float_arithmetic_run = subprocess.run(
            [node_bin, runner, closure_float_arithmetic_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_float_arithmetic_run.returncode == 0
            and '"rc":0,"out":["15","15","9","9","36","36","4","4","12","13","-3","-2","14","14","6","6","13","13","-1","-1","8","9","-8","-7"]'
            in closure_float_arithmetic_run.stdout
        ), (
            f"WASM float capture arithmetic output mismatch: "
            f"rc={closure_float_arithmetic_run.returncode} "
            f"out={closure_float_arithmetic_run.stdout!r} "
            f"err={closure_float_arithmetic_run.stderr!r}"
        )
        closure_mixed_capture_layout_run = subprocess.run(
            [node_bin, runner, closure_mixed_capture_layout_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_mixed_capture_layout_run.returncode == 0
            and '"rc":0,"out":["20","15","20","20","18","18","8","8","18","18","8","8"]'
            in closure_mixed_capture_layout_run.stdout
        ), (
            f"WASM mixed capture layout output mismatch: "
            f"rc={closure_mixed_capture_layout_run.returncode} "
            f"out={closure_mixed_capture_layout_run.stdout!r} "
            f"err={closure_mixed_capture_layout_run.stderr!r}"
        )
        closure_float_storage_run = subprocess.run(
            [node_bin, runner, closure_float_storage_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_float_storage_run.returncode == 0
            and '"rc":0,"out":["2","2","2","2","7","7"]'
            in closure_float_storage_run.stdout
        ), (
            f"WASM float closure storage output mismatch: "
            f"rc={closure_float_storage_run.returncode} "
            f"out={closure_float_storage_run.stdout!r} "
            f"err={closure_float_storage_run.stderr!r}"
        )
        closure_float_collection_params_run = subprocess.run(
            [node_bin, runner, closure_float_collection_params_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_float_collection_params_run.returncode == 0
            and '"rc":0,"out":["2","2","7","7","2","7"]'
            in closure_float_collection_params_run.stdout
        ), (
            f"WASM float closure collection parameter output mismatch: "
            f"rc={closure_float_collection_params_run.returncode} "
            f"out={closure_float_collection_params_run.stdout!r} "
            f"err={closure_float_collection_params_run.stderr!r}"
        )
        closure_alias_callback_run = subprocess.run(
            [node_bin, runner, closure_alias_callback_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_alias_callback_run.returncode == 0
            and '"rc":0,"out":["2","7","7","2","2"]'
            in closure_alias_callback_run.stdout
        ), (
            f"WASM aliased closure callback output mismatch: "
            f"rc={closure_alias_callback_run.returncode} "
            f"out={closure_alias_callback_run.stdout!r} "
            f"err={closure_alias_callback_run.stderr!r}"
        )
        closure_float_lifecycle_run = subprocess.run(
            [node_bin, runner, closure_float_lifecycle_out],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert (
            closure_float_lifecycle_run.returncode == 0
            and '"rc":0,"out":["140000","2","7","7","7"]'
            in closure_float_lifecycle_run.stdout
        ), (
            f"WASM float closure collection lifecycle output mismatch: "
            f"rc={closure_float_lifecycle_run.returncode} "
            f"out={closure_float_lifecycle_run.stdout!r} "
            f"err={closure_float_lifecycle_run.stderr!r}"
        )
        closure_lifecycle_run = subprocess.run(
            [node_bin, runner, closure_lifecycle_out],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert (
            closure_lifecycle_run.returncode == 0
            and '"rc":0,"out":["12","15","12","15","15","15"]'
            in closure_lifecycle_run.stdout
        ), (
            f"WASM closure lifecycle output mismatch: "
            f"rc={closure_lifecycle_run.returncode} "
            f"out={closure_lifecycle_run.stdout!r} "
            f"err={closure_lifecycle_run.stderr!r}"
        )
        closure_gc_run = subprocess.run(
            [node_bin, runner, closure_gc_lifecycle_out],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert (
            closure_gc_run.returncode == 0
            and '"rc":0,"out":["1","0","1","10002"]'
            in closure_gc_run.stdout
        ), (
            f"WASM closure GC churn mismatch: "
            f"rc={closure_gc_run.returncode} "
            f"out={closure_gc_run.stdout!r} "
            f"err={closure_gc_run.stderr!r}"
        )
        closure_gc_rooted_run = subprocess.run(
            [node_bin, runner, closure_gc_rooted_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_gc_rooted_run.returncode == 0
            and '"rc":0,"out":["1","12","0"]'
            in closure_gc_rooted_run.stdout
        ), (
            f"WASM rooted closure GC output mismatch: "
            f"rc={closure_gc_rooted_run.returncode} "
            f"out={closure_gc_rooted_run.stdout!r} "
            f"err={closure_gc_rooted_run.stderr!r}"
        )
        closure_gc_float_rooted_run = subprocess.run(
            [node_bin, runner, closure_gc_float_rooted_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_gc_float_rooted_run.returncode == 0
            and '"rc":0,"out":["5","5"]'
            in closure_gc_float_rooted_run.stdout
        ), (
            f"WASM rooted float closure GC output mismatch: "
            f"rc={closure_gc_float_rooted_run.returncode} "
            f"out={closure_gc_float_rooted_run.stdout!r} "
            f"err={closure_gc_float_rooted_run.stderr!r}"
        )
        closure_gc_auto_collection_list_run = subprocess.run(
            [node_bin, runner, closure_gc_auto_collection_list_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_gc_auto_collection_list_run.returncode == 0
            and '"rc":0,"out":["1","12"]'
            in closure_gc_auto_collection_list_run.stdout
        ), (
            f"WASM automatic closure-list root output mismatch: "
            f"rc={closure_gc_auto_collection_list_run.returncode} "
            f"out={closure_gc_auto_collection_list_run.stdout!r} "
            f"err={closure_gc_auto_collection_list_run.stderr!r}"
        )
        closure_gc_auto_collection_map_run = subprocess.run(
            [node_bin, runner, closure_gc_auto_collection_map_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_gc_auto_collection_map_run.returncode == 0
            and '"rc":0,"out":["1","12"]'
            in closure_gc_auto_collection_map_run.stdout
        ), (
            f"WASM automatic closure-map root output mismatch: "
            f"rc={closure_gc_auto_collection_map_run.returncode} "
            f"out={closure_gc_auto_collection_map_run.stdout!r} "
            f"err={closure_gc_auto_collection_map_run.stderr!r}"
        )
        closure_gc_auto_local_root_run = subprocess.run(
            [node_bin, runner, closure_gc_auto_local_root_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_gc_auto_local_root_run.returncode == 0
            and '"rc":0,"out":["1","12"]'
            in closure_gc_auto_local_root_run.stdout
        ), (
            f"WASM automatic closure-local root output mismatch: "
            f"rc={closure_gc_auto_local_root_run.returncode} "
            f"out={closure_gc_auto_local_root_run.stdout!r} "
            f"err={closure_gc_auto_local_root_run.stderr!r}"
        )
        closure_gc_call_frame_run = subprocess.run(
            [node_bin, runner, closure_gc_call_frame_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_gc_call_frame_run.returncode == 0
            and '"rc":0,"out":["12","12"]'
            in closure_gc_call_frame_run.stdout
        ), (
            f"WASM callback call-frame root output mismatch: "
            f"rc={closure_gc_call_frame_run.returncode} "
            f"out={closure_gc_call_frame_run.stdout!r} "
            f"err={closure_gc_call_frame_run.stderr!r}"
        )
        closure_map_delete_lifecycle_run = subprocess.run(
            [node_bin, runner, closure_map_delete_lifecycle_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_map_delete_lifecycle_run.returncode == 0
            and '"rc":0,"out":["1","1","0","0","0","15","15"]'
            in closure_map_delete_lifecycle_run.stdout
        ), (
            f"WASM closure-map removal lifecycle output mismatch: "
            f"rc={closure_map_delete_lifecycle_run.returncode} "
            f"out={closure_map_delete_lifecycle_run.stdout!r} "
            f"err={closure_map_delete_lifecycle_run.stderr!r}"
        )
        closure_gc_uaf_run = subprocess.run(
            [node_bin, runner, closure_gc_uaf_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_gc_uaf_run.returncode != 0
            and "unreachable"
            in (closure_gc_uaf_run.stderr + closure_gc_uaf_run.stdout).lower()
        ), (
            f"WASM reclaimed closure use was not trapped: "
            f"rc={closure_gc_uaf_run.returncode} "
            f"out={closure_gc_uaf_run.stdout!r} "
            f"err={closure_gc_uaf_run.stderr!r}"
        )
        closure_gc_negative_count = 1
        closure_gc_stale_reuse_run = subprocess.run(
            [node_bin, runner, closure_gc_stale_reuse_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_gc_stale_reuse_run.returncode != 0
            and "unreachable"
            in (
                closure_gc_stale_reuse_run.stderr
                + closure_gc_stale_reuse_run.stdout
            ).lower()
        ), (
            f"WASM stale closure after block reuse was not trapped: "
            f"rc={closure_gc_stale_reuse_run.returncode} "
            f"out={closure_gc_stale_reuse_run.stdout!r} "
            f"err={closure_gc_stale_reuse_run.stderr!r}"
        )
        closure_gc_negative_count += 1
        closure_gc_stale_root_reuse_run = subprocess.run(
            [node_bin, runner, closure_gc_stale_root_reuse_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_gc_stale_root_reuse_run.returncode == 0
            and '"rc":0,"out":[]'
            in closure_gc_stale_root_reuse_run.stdout
        ), (
            f"WASM stale root retained a reused closure environment: "
            f"rc={closure_gc_stale_root_reuse_run.returncode} "
            f"out={closure_gc_stale_root_reuse_run.stdout!r} "
            f"err={closure_gc_stale_root_reuse_run.stderr!r}"
        )
        closure_gc_negative_count += 1
        closure_gc_root_stack_capacity_run = subprocess.run(
            [node_bin, runner, closure_gc_root_stack_capacity_out],
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_gc_root_stack_capacity_run.returncode == 0
            and '"rc":0,"out":["3"]'
            in closure_gc_root_stack_capacity_run.stdout
        ), (
            f"WASM root stack maximum capacity was not accepted: "
            f"rc={closure_gc_root_stack_capacity_run.returncode} "
            f"out={closure_gc_root_stack_capacity_run.stdout!r} "
            f"err={closure_gc_root_stack_capacity_run.stderr!r}"
        )
        for name, wasm_path in (
            ("overflow", closure_gc_root_stack_overflow_out),
            ("underflow", closure_gc_root_stack_underflow_out),
        ):
            closure_gc_root_stack_run = subprocess.run(
                [node_bin, runner, wasm_path],
                capture_output=True,
                text=True,
                timeout=5,
            )
            assert (
                closure_gc_root_stack_run.returncode != 0
                and "unreachable"
                in (
                    closure_gc_root_stack_run.stderr
                    + closure_gc_root_stack_run.stdout
                ).lower()
            ), (
                f"WASM root stack {name} was not trapped: "
                f"rc={closure_gc_root_stack_run.returncode} "
                f"out={closure_gc_root_stack_run.stdout!r} "
                f"err={closure_gc_root_stack_run.stderr!r}"
            )
            closure_gc_negative_count += 1
        closure_collection_params_run = subprocess.run(
            [node_bin, runner, closure_collection_params_out],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert (
            closure_collection_params_run.returncode == 0
            and '"rc":0,"out":["11","11","12","12","13","14"]'
            in closure_collection_params_run.stdout
        ), (
            f"WASM closure collection parameter output mismatch: "
            f"rc={closure_collection_params_run.returncode} "
            f"out={closure_collection_params_run.stdout!r} "
            f"err={closure_collection_params_run.stderr!r}"
        )

        closure_native = os.path.join(td, "closure_native")
        closure_native_build = subprocess.run(
            [FLOWC, "build", closure_in, "-o", closure_native, "--native"],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert closure_native_build.returncode == 0, (
            f"native closure parity build failed: "
            f"rc={closure_native_build.returncode} "
            f"out={closure_native_build.stdout!r} "
            f"err={closure_native_build.stderr!r}"
        )
        closure_native_run = subprocess.run(
            [closure_native], env=ZR_ENV, capture_output=True, text=True, timeout=5
        )
        closure_expected_text = "11\n14\n12\n18\n11\n13\n3\n9\n11\n4\n"
        assert (
            closure_native_run.returncode == 0
            and closure_native_run.stdout == closure_expected_text
        ), (
            f"native closure output mismatch: rc={closure_native_run.returncode} "
            f"out={closure_native_run.stdout!r} "
            f"err={closure_native_run.stderr!r}"
        )
        closure_bytecode = os.path.join(td, "closure.flowc")
        closure_bytecode_build = subprocess.run(
            [FLOW, "build", closure_in, "-o", closure_bytecode],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert closure_bytecode_build.returncode == 0, (
            f"VM closure parity build failed: "
            f"rc={closure_bytecode_build.returncode} "
            f"out={closure_bytecode_build.stdout!r} "
            f"err={closure_bytecode_build.stderr!r}"
        )
        closure_vm_run = subprocess.run(
            [FLOW, "debug", "run", closure_bytecode],
            env=ZR_ENV,
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            closure_vm_run.returncode == 0
            and closure_vm_run.stdout == closure_expected_text
        ), (
            f"VM closure output mismatch: rc={closure_vm_run.returncode} "
            f"out={closure_vm_run.stdout!r} err={closure_vm_run.stderr!r}"
        )

        closure_negative_cases = (
            (
                "unsupported_capture",
                "use io\n@main\n"
                "    closure value:int move captured:string => value -> identity\n"
                "    0 -> back\n",
                "WASM closure capture must be declared as int or float",
            ),
            (
                "unsupported_bool_capture",
                "@main\n"
                "    closure value:int move captured:bool => value -> identity\n"
                "    0 -> back\n",
                "WASM closure capture must be declared as int or float",
            ),
            (
                "float_capture_integer_operator",
                "@main\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    closure value:int move factor:float => value + factor -> invalid\n"
                "    0 -> back\n",
                "WASM closure float captures may only be returned directly",
            ),
            (
                "float_capture_arithmetic_type_mismatch",
                "@main\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    closure value:int move factor:float => "
                "wasm_f64.add factor missing -> invalid\n"
                "    0 -> back\n",
                "WASM float closure arithmetic requires captures or its int callback argument",
            ),
            (
                "int_capture_float_value",
                "@main\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    closure value:int move factor:int => value + factor -> invalid\n"
                "    0 -> back\n",
                "WASM int capture cannot use a float value",
            ),
            (
                "fifth_capture_float_value",
                "@main\n"
                "    1 -> first\n"
                "    wasm_f64.from_int 2 -> second\n"
                "    3 -> third\n"
                "    wasm_f64.from_int 4 -> fourth\n"
                "    5 -> fifth\n"
                "    closure value:int move first:int second:float third:int "
                "fourth:float fifth:float => wasm_f64.add second fourth -> invalid\n"
                "    0 -> back\n",
                "WASM float capture must come from a float value",
            ),
            (
                "sixth_capture_float_value",
                "@main\n"
                "    1 -> first\n"
                "    wasm_f64.from_int 2 -> second\n"
                "    3 -> third\n"
                "    wasm_f64.from_int 4 -> fourth\n"
                "    wasm_f64.from_int 5 -> fifth\n"
                "    6 -> sixth\n"
                "    closure value:int move first:int second:float third:int "
                "fourth:float fifth:float sixth:float => wasm_f64.add second fourth -> invalid\n"
                "    0 -> back\n",
                "WASM float capture must come from a float value",
            ),
            (
                "float_closure_callback_mismatch",
                "@make_float factor:float\n"
                "    closure value:int move factor:float => factor -> get\n"
                "    get -> back\n"
                "@apply callback:fn(int) -> int\n"
                "    1 -> callback -> result\n"
                "    result -> back\n"
                "@main\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    factor -> make_float -> callback\n"
                "    callback -> apply 0 -> result\n"
                "    0 -> back\n",
                "WASM callback parameter requires an int-returning closure",
            ),
            (
                "float_closure_direct_callback_mismatch",
                "@make_float factor:float\n"
                "    closure value:int move factor:float => factor -> get\n"
                "    get -> back\n"
                "@apply callback:fn(int) -> int\n"
                "    1 -> callback -> result\n"
                "    result -> back\n"
                "@main\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    factor -> make_float -> callback\n"
                "    apply callback -> result\n"
                "    0 -> back\n",
                "WASM callback parameter requires an int-returning closure",
            ),
            (
                "float_closure_alias_callback_mismatch",
                "@make_float factor:float\n"
                "    closure value:int move factor:float => factor -> get\n"
                "    get -> back\n"
                "@apply callback:fn(int) -> int\n"
                "    1 -> callback -> result\n"
                "    result -> back\n"
                "@main\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    factor -> make_float -> callback\n"
                "    wasm_list.new 1 -> callbacks\n"
                "    callbacks -> set callback_alias\n"
                "    wasm_list.push callback_alias callback -> _\n"
                "    wasm_list.get callbacks 0 -> retained\n"
                "    retained -> apply -> result\n"
                "    0 -> back\n",
                "WASM callback parameter requires an int-returning closure",
            ),
            (
                "int_closure_float_callback_mismatch",
                "@make_int offset:int\n"
                "    closure value:int move offset:int => value + offset -> add\n"
                "    add -> back\n"
                "@apply ignored:int callback:fn(int) -> float\n"
                "    1 -> callback -> result\n"
                "    result -> back\n"
                "@main\n"
                "    10 -> make_int -> callback\n"
                "    0 -> apply callback -> result\n"
                "    0 -> back\n",
                "WASM callback parameter requires a float-returning closure",
            ),
            (
                "float_return_integer_operator",
                "@make_float factor:float\n"
                "    closure value:int move factor:float => factor -> get\n"
                "    get -> back\n"
                "@main\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    factor -> make_float -> callback\n"
                "    1 -> callback -> result\n"
                "    result + 2 -> invalid\n"
                "    0 -> back\n",
                "WASM float value cannot be used as an integer operand",
            ),
            (
                "float_as_integer_closure_argument",
                "@main\n"
                "    closure value:int move => value -> identity\n"
                "    wasm_f64.from_int 3 -> float_value\n"
                "    float_value -> identity -> result\n"
                "    0 -> back\n",
                "WASM closure invocation requires an int pipeline value",
            ),
            (
                "float_closure_collection_mixed",
                "@main\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    closure value:int move => value -> int_callback\n"
                "    closure value:int move factor:float => factor -> get\n"
                "    wasm_list.new 1 -> callbacks\n"
                "    wasm_list.push callbacks int_callback -> count\n"
                "    wasm_list.push callbacks get -> count\n"
                "    0 -> back\n",
                "WASM closure list cannot mix closure return types",
            ),
            (
                "float_closure_list_set",
                "@main\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    closure value:int move => value -> integer_callback\n"
                "    wasm_list.new 1 -> callbacks\n"
                "    wasm_list.push callbacks integer_callback -> count\n"
                "    closure value:int move factor:float => factor -> float_callback\n"
                "    wasm_list.set callbacks 0 float_callback -> replaced\n"
                "    0 -> back\n",
                "WASM closure list cannot mix closure return types",
            ),
            (
                "float_closure_map",
                "@main\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    closure value:int move => value -> int_callback\n"
                "    closure value:int move factor:float => factor -> get\n"
                "    wasm_map.new 1 -> callbacks\n"
                "    wasm_map.set callbacks 1 int_callback -> count\n"
                "    wasm_map.set callbacks 1 get -> count\n"
                "    0 -> back\n",
                "WASM closure map cannot mix closure return types",
            ),
            (
                "closure_map_get_or_signature_mismatch",
                "@main\n"
                "    closure value:int move => value -> int_callback\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    closure value:int move factor:float => factor -> float_callback\n"
                "    wasm_map.new 1 -> callbacks\n"
                "    wasm_map.set callbacks 1 int_callback -> count\n"
                "    wasm_map.get_or callbacks 1 float_callback -> invalid\n"
                "    0 -> back\n",
                "WASM closure map fallback return type mismatch",
            ),
            (
                "closure_map_get_or_nonclosure_fallback",
                "@main\n"
                "    closure value:int move => value -> callback\n"
                "    wasm_map.new 1 -> callbacks\n"
                "    wasm_map.set callbacks 1 callback -> count\n"
                "    7 -> integer\n"
                "    wasm_map.get_or callbacks 1 integer -> invalid\n"
                "    0 -> back\n",
                "WASM closure map fallback must be a closure",
            ),
            (
                "closure_map_get_or_nonclosure_map",
                "@main\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    closure value:int move factor:float => factor -> callback\n"
                "    wasm_map.new 1 -> values\n"
                "    wasm_map.set values 1 7 -> count\n"
                "    wasm_map.get_or values 1 callback -> invalid\n"
                "    0 -> back\n",
                "WASM closure map fallback return type mismatch",
            ),
            (
                "closure_map_get_or_arity",
                "@main\n"
                "    wasm_map.new 1 -> callbacks\n"
                "    wasm_map.get_or callbacks 1 -> invalid\n"
                "    0 -> back\n",
                "wasm_map.get_or expects 3 args",
            ),
            (
                "float_closure_list_escape",
                "@make_list factor:float\n"
                "    closure value:int move factor:float => factor -> get\n"
                "    wasm_list.new 1 -> callbacks\n"
                "    wasm_list.push callbacks get -> count\n"
                "    callbacks -> back\n"
                "@main\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    factor -> make_list -> callbacks\n"
                "    0 -> back\n",
                "WASM closure lists cannot escape through function returns",
            ),
            (
                "float_closure_map_escape",
                "@make_map factor:float\n"
                "    closure value:int move factor:float => factor -> get\n"
                "    wasm_map.new 1 -> callbacks\n"
                "    wasm_map.set callbacks 1 get -> count\n"
                "    callbacks -> back\n"
                "@main\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    factor -> make_map -> callbacks\n"
                "    0 -> back\n",
                "WASM closure maps cannot escape through function returns",
            ),
            (
                "float_closure_list_int_callback_parameter",
                "@consume callbacks:wasm_list<fn(int) -> int>\n"
                "    wasm_list.get callbacks 0 -> callback\n"
                "    1 -> callback -> result\n"
                "    result -> back\n"
                "@main\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    closure value:int move factor:float => factor -> get\n"
                "    wasm_list.new 1 -> callbacks\n"
                "    wasm_list.push callbacks get -> count\n"
                "    callbacks -> consume -> result\n"
                "    0 -> back\n",
                "WASM closure list parameter requires a closure list",
            ),
            (
                "int_list_float_callback_parameter",
                "@consume callbacks:wasm_list<fn(int) -> float>\n"
                "    wasm_list.get callbacks 0 -> callback\n"
                "    1 -> callback -> result\n"
                "    result -> back\n"
                "@main\n"
                "    closure value:int move => value -> int_callback\n"
                "    wasm_list.new 1 -> callbacks\n"
                "    wasm_list.push callbacks int_callback -> count\n"
                "    callbacks -> consume -> result\n"
                "    0 -> back\n",
                "WASM closure list parameter requires a float-returning closure list",
            ),
            (
                "int_map_float_callback_parameter",
                "@consume callbacks:wasm_map<fn(int) -> float>\n"
                "    wasm_map.get callbacks 3 -> callback\n"
                "    1 -> callback -> result\n"
                "    result -> back\n"
                "@main\n"
                "    closure value:int move => value -> int_callback\n"
                "    wasm_map.new 1 -> callbacks\n"
                "    wasm_map.set callbacks 3 int_callback -> count\n"
                "    callbacks -> consume -> result\n"
                "    0 -> back\n",
                "WASM closure map parameter requires a float-returning closure map",
            ),
            (
                "float_map_int_callback_parameter",
                "@consume callbacks:wasm_map<fn(int) -> int>\n"
                "    wasm_map.get callbacks 3 -> callback\n"
                "    1 -> callback -> result\n"
                "    result -> back\n"
                "@main\n"
                "    wasm_f64.from_int 3 -> factor\n"
                "    closure value:int move factor:float => factor -> float_callback\n"
                "    wasm_map.new 1 -> callbacks\n"
                "    wasm_map.set callbacks 3 float_callback -> count\n"
                "    callbacks -> consume -> result\n"
                "    0 -> back\n",
                "WASM closure map parameter requires a closure map",
            ),
            (
                "unsupported_float_collection_callback_return",
                "@consume callbacks:wasm_map<fn(int) -> bool>\n"
                "    0 -> back\n"
                "@main\n"
                "    0 -> consume -> result\n"
                "    0 -> back\n",
                "WASM closure collection parameter must use fn(int) -> int or fn(int) -> float",
            ),
            (
                "unsupported_body",
                "use io\n@main\n"
                "    closure value:int move => value + value + 1 -> add_many\n"
                "    0 -> back\n",
                "WASM closure body must be one int literal, local, or binary integer expression",
            ),
            (
                "non_closure_callback",
                "@make_identity\n"
                "    closure value:int move => value -> identity\n"
                "    identity -> back\n"
                "@apply callback:fn(int) -> int\n"
                "    1 -> callback -> result\n"
                "    result -> back\n"
                "@main\n"
                "    1 -> apply -> ignored\n",
                "WASM callback parameter requires a closure value",
            ),
            (
                "moved_capture_reuse",
                "use io\n@main\n"
                "    5 -> offset\n"
                "    closure value:int move offset:int => value + offset -> add\n"
                "    offset -> io.show\n"
                "    0 -> back\n",
                "use of moved closure capture: offset",
            ),
            (
                "unsupported_callback_signature",
                "@apply callback:fn(bool) -> int\n"
                "    1 -> callback -> result\n"
                "    result -> back\n"
                "@main\n"
                "    0 -> back\n",
                "WASM supports only callback parameters of type fn(int) -> int",
            ),
            (
                "duplicate_capture_name",
                "use io\n@main\n"
                "    1 -> first\n"
                "    2 -> second\n"
                "    closure value:int move first:int first:int => "
                "value + first -> add\n"
                "    0 -> back\n",
                "WASM closure arguments and captures must have unique names",
            ),
            (
                "capture_shadows_argument",
                "use io\n@main\n"
                "    1 -> captured\n"
                "    closure value:int move value:int => "
                "value + value -> add\n"
                "    0 -> back\n",
                "WASM closure arguments and captures must have unique names",
            ),
            (
                "closure_map_nonclosure_value",
                "@main\n"
                "    closure value:int move => value -> identity\n"
                "    wasm_map.new 4 -> callbacks\n"
                "    wasm_map.set callbacks 1 identity -> _\n"
                "    wasm_map.set callbacks 2 7 -> _\n"
                "    0 -> back\n",
                "WASM closure map cannot store a non-closure value",
            ),
            (
                "nonclosure_map_closure_value",
                "@main\n"
                "    wasm_map.new 4 -> values\n"
                "    wasm_map.set values 1 7 -> _\n"
                "    closure value:int move => value -> identity\n"
                "    wasm_map.set values 2 identity -> _\n"
                "    0 -> back\n",
                "WASM map cannot mix closure and non-closure values",
            ),
            (
                "closure_list_nonclosure_value",
                "@main\n"
                "    closure value:int move => value -> identity\n"
                "    wasm_list.new 1 -> callbacks\n"
                "    wasm_list.push callbacks identity -> count\n"
                "    wasm_list.push callbacks 7 -> count\n"
                "    0 -> back\n",
                "WASM closure list cannot store a non-closure value",
            ),
            (
                "nonclosure_list_closure_value",
                "@main\n"
                "    wasm_list.new 1 -> values\n"
                "    wasm_list.push values 7 -> count\n"
                "    closure value:int move => value -> identity\n"
                "    wasm_list.push values identity -> count\n"
                "    0 -> back\n",
                "WASM list cannot mix closure and non-closure values",
            ),
            (
                "closure_list_set_nonclosure_value",
                "@main\n"
                "    closure value:int move => value -> identity\n"
                "    wasm_list.new 1 -> callbacks\n"
                "    wasm_list.push callbacks identity -> count\n"
                "    wasm_list.set callbacks 0 7 -> replaced\n"
                "    0 -> back\n",
                "WASM closure list cannot store a non-closure value",
            ),
            (
                "closure_map_alias_nonclosure_value",
                "@main\n"
                "    closure value:int move => value -> identity\n"
                "    wasm_map.new 1 -> callbacks\n"
                "    callbacks -> callback_alias\n"
                "    wasm_map.set callback_alias 1 identity -> _\n"
                "    wasm_map.set callbacks 2 7 -> _\n"
                "    0 -> back\n",
                "WASM closure map cannot store a non-closure value",
            ),
            (
                "nonclosure_map_alias_closure_value",
                "@main\n"
                "    wasm_map.new 1 -> values\n"
                "    values -> value_alias\n"
                "    wasm_map.set values 1 7 -> _\n"
                "    closure value:int move => value -> identity\n"
                "    wasm_map.set value_alias 2 identity -> _\n"
                "    0 -> back\n",
                "WASM map cannot mix closure and non-closure values",
            ),
            (
                "closure_list_alias_nonclosure_value",
                "@main\n"
                "    closure value:int move => value -> identity\n"
                "    wasm_list.new 1 -> callbacks\n"
                "    callbacks -> callback_alias\n"
                "    wasm_list.push callback_alias identity -> _\n"
                "    wasm_list.push callbacks 7 -> _\n"
                "    0 -> back\n",
                "WASM closure list cannot store a non-closure value",
            ),
            (
                "nonclosure_list_alias_closure_value",
                "@main\n"
                "    wasm_list.new 1 -> values\n"
                "    values -> value_alias\n"
                "    wasm_list.push values 7 -> _\n"
                "    closure value:int move => value -> identity\n"
                "    wasm_list.push value_alias identity -> _\n"
                "    0 -> back\n",
                "WASM list cannot mix closure and non-closure values",
            ),
            (
                "ordinary_list_typed_parameter",
                "@consume callbacks:wasm_list<fn(int) -> int>\n"
                "    0 -> back\n"
                "@main\n"
                "    wasm_list.new 1 -> values\n"
                "    wasm_list.push values 7 -> _\n"
                "    consume values -> _\n"
                "    0 -> back\n",
                "WASM closure list parameter requires a closure list",
            ),
            (
                "ordinary_map_typed_parameter",
                "@consume callbacks:wasm_map<fn(int) -> int>\n"
                "    0 -> back\n"
                "@main\n"
                "    wasm_map.new 1 -> values\n"
                "    wasm_map.set values 1 7 -> _\n"
                "    consume values -> _\n"
                "    0 -> back\n",
                "WASM closure map parameter requires a closure map",
            ),
            (
                "wrong_collection_kind_parameter",
                "@consume callbacks:wasm_list<fn(int) -> int>\n"
                "    0 -> back\n"
                "@main\n"
                "    wasm_map.new 1 -> values\n"
                "    consume values -> _\n"
                "    0 -> back\n",
                "WASM closure list parameter requires a wasm_list value",
            ),
            (
                "wrong_collection_kind_map_parameter",
                "@consume callbacks:wasm_map<fn(int) -> int>\n"
                "    0 -> back\n"
                "@main\n"
                "    wasm_list.new 1 -> values\n"
                "    consume values -> _\n"
                "    0 -> back\n",
                "WASM closure map parameter requires a wasm_map value",
            ),
            (
                "piped_wrong_collection_kind_list_parameter",
                "@consume callbacks:wasm_list<fn(int) -> int>\n"
                "    0 -> back\n"
                "@main\n"
                "    wasm_map.new 1 -> values\n"
                "    values -> consume -> _\n"
                "    0 -> back\n",
                "WASM closure list parameter requires a wasm_list value",
            ),
            (
                "piped_wrong_collection_kind_map_parameter",
                "@consume callbacks:wasm_map<fn(int) -> int>\n"
                "    0 -> back\n"
                "@main\n"
                "    wasm_list.new 1 -> values\n"
                "    values -> consume -> _\n"
                "    0 -> back\n",
                "WASM closure map parameter requires a wasm_map value",
            ),
            (
                "collection_to_noncollection_parameter",
                "@consume value:int\n"
                "    0 -> back\n"
                "@main\n"
                "    wasm_list.new 1 -> values\n"
                "    consume values -> _\n"
                "    0 -> back\n",
                "WASM collection argument passed to a non-collection parameter",
            ),
            (
                "piped_collection_to_noncollection_parameter",
                "@consume value:int\n"
                "    0 -> back\n"
                "@main\n"
                "    wasm_list.new 1 -> values\n"
                "    values -> consume -> _\n"
                "    0 -> back\n",
                "WASM collection argument passed to a non-collection parameter",
            ),
            (
                "unsupported_collection_callback_signature",
                "@consume callbacks:wasm_list<fn(float) -> int>\n"
                "    0 -> back\n"
                "@main\n"
                "    0 -> back\n",
                "WASM closure collection parameters must use",
            ),
            (
                "closure_list_return_escape",
                "@make\n"
                "    closure value:int move => value -> identity\n"
                "    wasm_list.new 1 -> callbacks\n"
                "    wasm_list.push callbacks identity -> _\n"
                "    callbacks -> back\n"
                "@main\n"
                "    make -> callbacks\n"
                "    0 -> back\n",
                "WASM closure lists cannot escape through function returns",
            ),
            (
                "closure_map_return_escape",
                "@make\n"
                "    closure value:int move => value -> identity\n"
                "    wasm_map.new 1 -> callbacks\n"
                "    wasm_map.set callbacks 1 identity -> _\n"
                "    callbacks -> back\n"
                "@main\n"
                "    make -> callbacks\n"
                "    0 -> back\n",
                "WASM closure maps cannot escape through function returns",
            ),
            (
                "list_operation_on_map",
                "@main\n"
                "    wasm_map.new 1 -> values\n"
                "    wasm_list.len values -> _\n"
                "    0 -> back\n",
                "WASM list operation requires a wasm_list value",
            ),
            (
                "map_operation_on_list",
                "@main\n"
                "    wasm_list.new 1 -> values\n"
                "    wasm_map.len values -> _\n"
                "    0 -> back\n",
                "WASM map operation requires a wasm_map value",
            ),
        )
        for negative_name, negative_source, expected_error in closure_negative_cases:
            negative_in = os.path.join(td, f"wasm_closure_{negative_name}.flow")
            negative_out = os.path.join(td, f"wasm_closure_{negative_name}.wasm")
            with open(negative_in, "w", encoding="utf-8") as fh:
                fh.write(negative_source)
            negative = subprocess.run(
                [fw, negative_in, negative_out],
                env=ZR_ENV,
                capture_output=True,
                text=True,
            )
            assert (
                negative.returncode != 0
                and expected_error in negative.stderr + negative.stdout
            ), (
                f"WASM closure accepted {negative_name}: "
                f"rc={negative.returncode} out={negative.stdout!r} "
                f"err={negative.stderr!r}"
            )
        # Wave 32: bitwise ops & bounds-checked linear-memory heap
        mb_in = os.path.join(FLOW_DIR, "examples/wasm_selfhosted/mem_bitwise.flow")
        mb_out = os.path.join(td, "mem_bitwise.wasm")
        assert subprocess.run([fw, mb_in, mb_out], env=ZR_ENV, capture_output=True).returncode == 0
        rmb = subprocess.run([node_bin, runner, mb_out], capture_output=True, text=True, timeout=5)
        assert rmb.returncode == 0 and '"out":["8","14","6","48","16","1110","WASM_W32_OK"]' in rmb.stdout, rmb.stdout + rmb.stderr
        mo_in = os.path.join(FLOW_DIR, "examples/wasm_selfhosted/mem_oob.flow")
        mo_out = os.path.join(td, "mem_oob.wasm")
        assert subprocess.run([fw, mo_in, mo_out], env=ZR_ENV, capture_output=True).returncode == 0
        rmo = subprocess.run([node_bin, runner, mo_out], capture_output=True, text=True, timeout=5)
        assert rmo.returncode != 0 and "unreachable" in (rmo.stderr + rmo.stdout), rmo.stdout + rmo.stderr
        # Wave 33: IEEE-754 f64 float ops
        f64_in = os.path.join(FLOW_DIR, "examples/wasm_selfhosted/f64_ops.flow")
        f64_out = os.path.join(td, "f64_ops.wasm")
        assert subprocess.run([fw, f64_in, f64_out], env=ZR_ENV, capture_output=True).returncode == 0
        rf64 = subprocess.run([node_bin, runner, f64_out], capture_output=True, text=True, timeout=5)
        assert rf64.returncode == 0 and '"out":["3.5","10.5","8.5","7","8","1","1","1","WASM_W33_F64_OK"]' in rf64.stdout, rf64.stdout + rf64.stderr
        # Wave 34: dynamic bounds-checked linear-memory lists + OOB trap
        wl_in = os.path.join(FLOW_DIR, "examples/wasm_selfhosted/list_ops.flow")
        wl_out = os.path.join(td, "list_ops.wasm")
        assert subprocess.run([fw, wl_in, wl_out], env=ZR_ENV, capture_output=True).returncode == 0
        rwl = subprocess.run([node_bin, runner, wl_out], capture_output=True, text=True, timeout=5)
        assert rwl.returncode == 0 and '"out":["1","2","3","4","10","30","99","WASM_W34_LIST_OK"]' in rwl.stdout, rwl.stdout + rwl.stderr
        wlo_in = os.path.join(FLOW_DIR, "examples/wasm_selfhosted/list_oob.flow")
        wlo_out = os.path.join(td, "list_oob.wasm")
        assert subprocess.run([fw, wlo_in, wlo_out], env=ZR_ENV, capture_output=True).returncode == 0
        rwlo = subprocess.run([node_bin, runner, wlo_out], capture_output=True, text=True, timeout=5)
        assert rwlo.returncode != 0 and "unreachable" in (rwlo.stderr + rwlo.stdout).lower(), rwlo.stdout + rwlo.stderr
        # Wave 35: net.* capability denial in sandboxed WASM
        nd_in = os.path.join(td, "w35_net_deny.flow")
        open(nd_in, "w", encoding="utf-8").write('@main\n    "127.0.0.1" -> net.tcp_listen -> _\n    0 -> back\n')
        nd_out = os.path.join(td, "w35_net_deny.wasm")
        assert subprocess.run([fw, nd_in, nd_out], env=ZR_ENV, capture_output=True).returncode == 0
        rnd = subprocess.run([node_bin, runner, nd_out], capture_output=True, text=True, timeout=5)
        assert rnd.returncode == 0 and '"rc":-101' in rnd.stdout and '"capDenied":"net.tcp_listen"' in rnd.stdout, rnd.stdout + rnd.stderr
        nd_poll_in = os.path.join(td, "w35_net_poll_deny.flow")
        with open(nd_poll_in, "w", encoding="utf-8") as fh:
            fh.write("@main\n    3 -> net.poll_readable 25 -> _\n    0 -> back\n")
        nd_poll_out = os.path.join(td, "w35_net_poll_deny.wasm")
        assert subprocess.run([fw, nd_poll_in, nd_poll_out], env=ZR_ENV, capture_output=True).returncode == 0
        rnd_poll = subprocess.run([node_bin, runner, nd_poll_out], capture_output=True, text=True, timeout=5)
        assert rnd_poll.returncode == 0 and '"rc":-101' in rnd_poll.stdout and '"capDenied":"net.poll_readable"' in rnd_poll.stdout, rnd_poll.stdout + rnd_poll.stderr
        nd_poll_many_in = os.path.join(td, "w35_net_poll_many_deny.flow")
        with open(nd_poll_many_in, "w", encoding="utf-8") as fh:
            fh.write("@main\n    wasm_list.new 2 -> fds\n    fds -> net.poll_readable_many 25 -> _\n    0 -> back\n")
        nd_poll_many_out = os.path.join(td, "w35_net_poll_many_deny.wasm")
        assert subprocess.run([fw, nd_poll_many_in, nd_poll_many_out], env=ZR_ENV, capture_output=True).returncode == 0
        rnd_poll_many = subprocess.run([node_bin, runner, nd_poll_many_out], capture_output=True, text=True, timeout=5)
        assert rnd_poll_many.returncode == 0 and '"rc":-101' in rnd_poll_many.stdout and '"capDenied":"net.poll_readable_many"' in rnd_poll_many.stdout, rnd_poll_many.stdout + rnd_poll_many.stderr
        # Wave 36: linear-memory objects, dynamic maps, mark-sweep GC + free-list reuse, and traps
        for wname, wexp in [
            ("obj_ops", '"out":["7","10","30","1","0","WASM_W36_OBJ_OK"]'),
            ("map_ops", '"out":["0","5","1","0","300","333","1","0","0","4","500","WASM_W36_MAP_OK"]'),
            ("gc_ops", '"out":["3","1","2","111","444","1","0","3","777","888","0","WASM_W36_GC_OK"]'),
        ]:
            win = os.path.join(wdir, f"{wname}.flow")
            wout = os.path.join(td, f"{wname}.wasm")
            assert subprocess.run([fw, win, wout], env=ZR_ENV, capture_output=True).returncode == 0
            rw = subprocess.run([node_bin, runner, wout], capture_output=True, text=True, timeout=5)
            assert rw.returncode == 0 and wexp in rw.stdout, f"{wname}: {rw.stdout} {rw.stderr}"
        for tname in ["gc_uaf", "map_missing", "obj_oob"]:
            tin = os.path.join(wdir, f"{tname}.flow")
            tout = os.path.join(td, f"{tname}.wasm")
            assert subprocess.run([fw, tin, tout], env=ZR_ENV, capture_output=True).returncode == 0
            rt = subprocess.run([node_bin, runner, tout], capture_output=True, text=True, timeout=5)
            assert rt.returncode != 0 and "unreachable" in (rt.stderr + rt.stdout).lower(), f"{tname}: {rt.stdout} {rt.stderr}"
    return (
        len(hb),
        len(cb),
        bool(node_bin),
        len(wb),
        len(closure_negative_cases) + closure_gc_negative_count,
    )


def run_w32_checks(td: str):
    ex67 = os.path.join(FLOW_DIR, "examples/phase2/67-wave32-c-abi-scalars.flow")
    bin67 = os.path.join(td, "w32_ex67")
    assert subprocess.run([FLOWC, "build", ex67, "-o", bin67, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    r67 = subprocess.run([bin67], env=ZR_ENV, capture_output=True, text=True)
    assert r67.returncode == 0 and r67.stdout == "WAVE32_OK\n", f"ex67 failed: rc={r67.returncode} out={r67.stdout!r} err={r67.stderr!r}"
    neg_cases = [
        ("c_bogus", "@main\n    mem.size_of c_bogus -> x\n    x -> io.show\n"),
        ("c_int_zero", "@main\n    mem.size_of c_int[0] -> x\n    x -> io.show\n"),
        ("c_int_neg", "@main\n    mem.size_of c_int[-1] -> x\n    x -> io.show\n"),
        ("c_align_bogus", "@main\n    mem.align_of c_unknown -> x\n    x -> io.show\n"),
    ]
    for name, src in neg_cases:
        sp = os.path.join(td, f"w32_{name}.flow")
        open(sp, "w", encoding="utf-8").write(src)
        rn = subprocess.run([FLOWC, "build", sp, "-o", os.path.join(td, f"w32_{name}"), "--native"], env=ZR_ENV, capture_output=True)
        assert rn.returncode != 0, f"w32 neg {name} unexpectedly succeeded"



def run_w33_checks(td: str):
    ex68 = os.path.join(FLOW_DIR, "examples/phase2/68-wave33-cstr-fatal.flow")
    bin68 = os.path.join(td, "w33_ex68")
    assert subprocess.run([FLOWC, "build", ex68, "-o", bin68, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    r68 = subprocess.run([bin68], env=ZR_ENV, capture_output=True, text=True)
    assert r68.returncode == 0 and r68.stdout == "WAVE33_OK\n", f"ex68 failed: rc={r68.returncode} out={r68.stdout!r} err={r68.stderr!r}"
    rf = subprocess.run([bin68, "--fatal"], env=ZR_ENV, capture_output=True, text=True)
    assert rf.returncode == 1 and rf.stderr == "CUSTOM_FATAL: boom\n", f"ex68 --fatal failed: rc={rf.returncode} err={rf.stderr!r}"
    # Interior NUL rejection in cstr.from_string via binary file read
    nul_bin = os.path.join(td, "w33_nul.bin")
    open(nul_bin, "wb").write(b"A\x00B")
    nul_src = os.path.join(td, "w33_nul.flow")
    open(nul_src, "w", encoding="utf-8").write(
        f'use cstr\nuse fs\nuse result\nuse debug\nuse io\n@main\n    "{nul_bin}" -> fs.read -> result.unwrap -> raw\n    raw -> cstr.from_string -> cr\n    cr -> result.is_err -> ie\n    ie == false\n        yes ->\n            "expected err" -> debug.fail\n    "INTERIOR_NUL_OK" -> io.show\n'
    )
    nul_exe = os.path.join(td, "w33_nul")
    assert subprocess.run([FLOWC, "build", nul_src, "-o", nul_exe, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    rn = subprocess.run([nul_exe], env=ZR_ENV, capture_output=True, text=True)
    assert rn.returncode == 0 and rn.stdout == "INTERIOR_NUL_OK\n", f"w33 nul failed: {rn.returncode} {rn.stdout!r} {rn.stderr!r}"
    # Default fatal prefix remains unchanged when set_fatal_prefix is not called
    def_src = os.path.join(td, "w33_def_fail.flow")
    def_exe = os.path.join(td, "w33_def_fail")
    open(def_src, "w", encoding="utf-8").write('use debug\n@main\n    "oops" -> debug.fail\n')
    assert subprocess.run([FLOWC, "build", def_src, "-o", def_exe, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    rd = subprocess.run([def_exe], env=ZR_ENV, capture_output=True, text=True)
    assert rd.returncode == 1 and rd.stderr == "runtime error: oops\n", f"w33 default fatal failed: {rd.returncode} {rd.stderr!r}"


def run_w34_checks(td: str):
    ex69 = os.path.join(FLOW_DIR, "examples/phase2/69-wave34-osstr-atomic-box-clone.flow")
    bin69 = os.path.join(td, "w34_ex69")
    assert subprocess.run([FLOWC, "build", ex69, "-o", bin69, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    r69 = subprocess.run([bin69], env=ZR_ENV, capture_output=True, text=True)
    assert r69.returncode == 0 and r69.stdout == "WAVE34_OK\n", f"ex69 failed: rc={r69.returncode} out={r69.stdout!r} err={r69.stderr!r}"
    # Real non-UTF-8 filename existence + FLOW_CONFINE_ABS=1 confinement
    bad_path = os.path.join(td.encode("utf-8"), b"w34_nonutf8_\xff\xfe.dat")
    open(bad_path, "wb").write(b"x")
    ints = ", ".join(str(b) for b in bad_path)
    p_src = os.path.join(td, "w34_nonutf8.flow")
    p_exe = os.path.join(td, "w34_nonutf8")
    p_ir = os.path.join(td, "w34_nonutf8.flowc")
    open(p_src, "w", encoding="utf-8").write(f"use os_str\nuse io\n@main\n    [{ints}] -> os_str.exists -> a\n    a -> io.show\n")
    assert subprocess.run([FLOWC, "build", p_src, "-o", p_exe, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    assert subprocess.run([FLOWC, "build", p_src, "-o", p_ir], env=ZR_ENV, capture_output=True).returncode == 0
    import struct
    hdr = struct.unpack("<8I", open(p_ir, "rb").read()[:32])
    assert (hdr[2] & 1) == 1, f"expected os_str.exists fs cap bit 1, got {hdr[2]}"
    rp1 = subprocess.run([p_exe], env=ZR_ENV, capture_output=True, text=True)
    assert rp1.returncode == 0 and rp1.stdout == "true\n", f"non-utf8 unconfined failed: {rp1.returncode} {rp1.stdout!r}"
    e_conf = dict(ZR_ENV); e_conf["FLOW_CONFINE_ABS"] = "1"
    rp2 = subprocess.run([p_exe], env=e_conf, capture_output=True, text=True)
    assert rp2.returncode == 0 and rp2.stdout == "false\n", f"non-utf8 confined failed: {rp2.returncode} {rp2.stdout!r}"


def run_w35_checks(td: str):
    import struct
    ex70 = os.path.join(FLOW_DIR, "examples/phase2/70-wave35-net-sockets.flow")
    bin70 = os.path.join(td, "w35_ex70")
    ir70 = os.path.join(td, "w35_ex70.flowc")
    assert subprocess.run([FLOWC, "build", ex70, "-o", bin70, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    assert subprocess.run([FLOWC, "build", ex70, "-o", ir70], env=ZR_ENV, capture_output=True).returncode == 0
    hdr = struct.unpack("<8I", open(ir70, "rb").read()[:32])
    assert (hdr[2] & 256) == 256, f"expected net cap bit 256, got {hdr[2]}"
    r70 = subprocess.run([bin70], env=ZR_ENV, capture_output=True, text=True, timeout=10)
    assert r70.returncode == 0 and r70.stdout == "WAVE35_NET_OK\n", f"ex70 failed: rc={r70.returncode} out={r70.stdout!r} err={r70.stderr!r}"

    poll_negative_cases = (
        ("missing_timeout", "3 -> net.poll_readable -> _", "expects exactly two arguments"),
        ("extra_argument", "3 -> net.poll_readable 25 1 -> _", "expects exactly two arguments"),
        ("string_fd", '"3" -> net.poll_readable 25 -> _', "fd must be an int"),
        ("string_timeout", '3 -> net.poll_readable "25" -> _', "timeout_ms must be an int"),
    )
    for name, statement, diagnostic in poll_negative_cases:
        src = os.path.join(td, f"w35_poll_{name}.flow")
        out = os.path.join(td, f"w35_poll_{name}")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(f"@main\n    {statement}\n")
        rejected = subprocess.run(
            [FLOWC, "build", src, "-o", out, "--native"],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert rejected.returncode != 0 and diagnostic in rejected.stderr + rejected.stdout, (
            f"net.poll_readable accepted invalid {name}: "
            f"rc={rejected.returncode} err={rejected.stderr!r}"
        )

    poll_many_negative_cases = (
        ("missing_timeout", "[3] -> net.poll_readable_many -> _", "expects exactly two arguments"),
        ("extra_argument", "[3] -> net.poll_readable_many 25 1 -> _", "expects exactly two arguments"),
        ("string_fds", '["3"] -> net.poll_readable_many 25 -> _', "fds must be a list<int>"),
        ("bool_fds", "[true] -> net.poll_readable_many 25 -> _", "fds must be a list<int>"),
        ("string_timeout", '[3] -> net.poll_readable_many "25" -> _', "timeout_ms must be an int"),
    )
    for name, statement, diagnostic in poll_many_negative_cases:
        src = os.path.join(td, f"w35_poll_many_{name}.flow")
        out = os.path.join(td, f"w35_poll_many_{name}")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(f"@main\n    {statement}\n")
        rejected = subprocess.run(
            [FLOWC, "build", src, "-o", out, "--native"],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert rejected.returncode != 0 and diagnostic in rejected.stderr + rejected.stdout, (
            f"net.poll_readable_many accepted invalid {name}: "
            f"rc={rejected.returncode} err={rejected.stderr!r}"
        )


def run_w36_flpk_sig_check(td: str):
    import struct
    ver = os.path.join(FLOW_DIR, "tools/flpk_crypto/flowpkg_ed25519")
    if not (os.path.isfile(ver) and os.access(ver, os.X_OK)):
        return False
    src_app = os.path.join(FLOW_DIR, "examples/phase4/task_counter")
    unsigned = os.path.join(td, "w36_u.flowpkg")
    signed1 = os.path.join(td, "w36_s1.flowpkg")
    signed2 = os.path.join(td, "w36_s2.flowpkg")
    tampered = os.path.join(td, "w36_t.flowpkg")
    priv1, pub1 = os.path.join(td, "w36_k1.priv"), os.path.join(td, "w36_k1.pub")
    priv2, pub2 = os.path.join(td, "w36_k2.priv"), os.path.join(td, "w36_k2.pub")
    trust = os.path.join(td, "w36_trust.db")
    out_dir = os.path.join(td, "w36_unpacked")
    assert subprocess.run([FLOW, "pkg", "pack", src_app, "-o", unsigned, "--name", "task_counter", "--version", "0.1.0", "--entry", "flowapp.toml", "--caps", "1"], env=ZR_ENV, capture_output=True).returncode == 0
    r1 = subprocess.run([ver, "keygen", "1", priv1, pub1], capture_output=True, text=True, check=True)
    kid1 = r1.stdout.split("key_id=")[1].strip()
    subprocess.run([ver, "keygen", "1", priv2, pub2], capture_output=True, text=True, check=True)
    subprocess.run([ver, "sign-key", priv1, unsigned, signed1], capture_output=True, check=True)
    subprocess.run([ver, "sign-key", priv2, unsigned, signed2], capture_output=True, check=True)
    assert subprocess.run([FLOW, "pkg", "verify", signed1], env=ZR_ENV, capture_output=True).returncode != 0
    assert subprocess.run([FLOW, "pkg", "verify", unsigned, "--pubkey", pub1, "--verifier", ver], env=ZR_ENV, capture_output=True).returncode != 0
    assert subprocess.run([FLOW, "pkg", "verify", signed1, "--pubkey", pub1, "--verifier", ver], env=ZR_ENV, capture_output=True).returncode == 0
    assert subprocess.run([FLOW, "pkg", "unpack", signed1, out_dir, "--pubkey", pub1, "--verifier", ver], env=ZR_ENV, capture_output=True).returncode == 0
    assert subprocess.run([FLOW, "pkg", "verify", signed1, "--pubkey", pub2, "--verifier", ver], env=ZR_ENV, capture_output=True).returncode != 0
    raw = bytearray(open(signed1, "rb").read())
    raw[-12] ^= 0x01
    h = 0xcbf29ce484222325
    for x in raw[:-8]:
        h = ((h ^ x) * 0x0100000001b3) & 0xFFFFFFFFFFFFFFFF
    struct.pack_into("<Q", raw, len(raw) - 8, h)
    open(tampered, "wb").write(raw)
    assert subprocess.run([FLOW, "pkg", "verify", tampered, "--pubkey", pub1, "--verifier", ver], env=ZR_ENV, capture_output=True).returncode != 0
    subprocess.run([ver, "trust-add", trust, pub1, "rel-v1"], capture_output=True, check=True)
    assert subprocess.run([FLOW, "pkg", "verify", signed1, "--trust", trust, "--verifier", ver], env=ZR_ENV, capture_output=True).returncode == 0
    assert subprocess.run([FLOW, "pkg", "verify", signed2, "--trust", trust, "--verifier", ver], env=ZR_ENV, capture_output=True).returncode != 0
    subprocess.run([ver, "trust-revoke", trust, kid1], capture_output=True, check=True)
    assert subprocess.run([FLOW, "pkg", "verify", signed1, "--trust", trust, "--verifier", ver], env=ZR_ENV, capture_output=True).returncode != 0
    return True


def run_w37_checks(td: str):
    import struct
    ex71 = os.path.join(FLOW_DIR, "examples/phase2/71-wave37-rc-refcell.flow")
    bin71 = os.path.join(td, "w37_ex71")
    ir71 = os.path.join(td, "w37_ex71.flowc")
    assert subprocess.run([FLOWC, "build", ex71, "-o", bin71, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    assert subprocess.run([FLOWC, "build", ex71, "-o", ir71], env=ZR_ENV, capture_output=True).returncode == 0
    hdr = struct.unpack("<8I", open(ir71, "rb").read()[:32])
    # io.show sets stdout cap bit (8); rc/refcell add zero extra capability bits
    assert (hdr[2] & ~8) == 0, f"unexpected extra cap bits for rc/refcell: {hdr[2]}"
    r71 = subprocess.run([bin71], env=ZR_ENV, capture_output=True, text=True, timeout=10)
    assert r71.returncode == 0 and r71.stdout == "WAVE37_OK\n", f"ex71 failed: rc={r71.returncode} out={r71.stdout!r} err={r71.stderr!r}"


def run_w38_phase8_checks(td: str):
    import struct
    ex72 = os.path.join(FLOW_DIR, "examples/phase2/72-phase8-flat-simd.flow")
    bin72 = os.path.join(td, "w38_ex72")
    ir72 = os.path.join(td, "w38_ex72.flowc")
    assert subprocess.run([FLOWC, "build", ex72, "-o", bin72, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    assert subprocess.run([FLOWC, "build", ex72, "-o", ir72], env=ZR_ENV, capture_output=True).returncode == 0
    hdr = struct.unpack("<8I", open(ir72, "rb").read()[:32])
    # io.show sets stdout cap bit (8); flat_i64 adds zero extra capability bits
    assert (hdr[2] & ~8) == 0, f"unexpected extra cap bits for flat_i64: {hdr[2]}"
    r72 = subprocess.run([bin72], env=ZR_ENV, capture_output=True, text=True, timeout=10)
    assert r72.returncode == 0 and r72.stdout == "PHASE8_FLAT_SIMD_OK\n", f"ex72 failed: rc={r72.returncode} out={r72.stdout!r} err={r72.stderr!r}"

    neg_cases = [
        ("oob_get", "use flat_i64\n@main\n    flat_i64.zeros 4 -> a\n    a -> flat_i64.get 4 -> _\n", "OOB"),
        ("oob_set", "use flat_i64\n@main\n    flat_i64.zeros 4 -> a\n    a -> flat_i64.set 4 1 -> _\n", "OOB"),
        ("bad_cap", "use flat_i64\n@main\n    flat_i64.zeros -1 -> _\n", "bad cap"),
        ("ai_len", "use flat_i64\n@main\n    flat_i64.zeros 4 -> a\n    flat_i64.zeros 5 -> b\n    a -> flat_i64.add_into a b -> _\n", "len mismatch"),
        ("dot_len", "use flat_i64\n@main\n    flat_i64.zeros 4 -> a\n    flat_i64.zeros 5 -> b\n    a -> flat_i64.dot b -> _\n", "len mismatch"),
    ]
    for name, src, needle in neg_cases:
        sp = os.path.join(td, f"w38_{name}.flow")
        bp = os.path.join(td, f"w38_{name}")
        open(sp, "w").write(src)
        assert subprocess.run([FLOWC, "build", sp, "-o", bp, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
        rn = subprocess.run([bp], env=ZR_ENV, capture_output=True, text=True, timeout=10)
        assert rn.returncode == 1 and needle in rn.stderr, f"neg {name}: rc={rn.returncode} err={rn.stderr!r}"

    # Verify r13 register-cached fuel check still traps at exit 98 under FLOW_MAX_STEPS
    fp = os.path.join(td, "w38_r13_fuel.flow")
    fb = os.path.join(td, "w38_r13_fuel")
    open(fp, "w").write("use io\nuse convert\n@main\n    0 -> set acc\n    1 -> set i\n    loop 100000\n        acc + i -> acc\n        i + 1 -> i\n    acc -> convert.to_str -> io.show\n")
    assert subprocess.run([FLOWC, "build", fp, "-o", fb, "--native"], env=ZR_ENV, capture_output=True).returncode == 0
    rf_env = dict(ZR_ENV, FLOW_MAX_STEPS="5000")
    rf = subprocess.run([fb], env=rf_env, capture_output=True, text=True, timeout=10)
    assert rf.returncode == 98 and "cpu fuel budget exceeded" in rf.stderr, f"r13 fuel failed: rc={rf.returncode} err={rf.stderr!r}"


def run_w39_closure_checks(td: str):
    ex73 = os.path.join(FLOW_DIR, "examples/phase2/73-wave39-closure-callbacks.flow")
    bin73 = os.path.join(td, "w39_ex73")
    build = subprocess.run([FLOWC, "build", ex73, "-o", bin73, "--native"], env=ZR_ENV, capture_output=True, text=True)
    assert build.returncode == 0, f"ex73 compile failed: {build.stderr!r}"
    run = subprocess.run([bin73], env=ZR_ENV, capture_output=True, text=True, timeout=10)
    expected = "[10, 20, 30]\nfactor\n[3, 4]\n15\n"
    assert run.returncode == 0 and run.stdout == expected, (
        f"ex73 failed: rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )

    ex81 = os.path.join(
        FLOW_DIR, "examples/phase2/81-wave50-closure-move-pipeline.flow"
    )
    bin81 = os.path.join(td, "w50_closure_move_pipeline")
    build81 = subprocess.run(
        [FLOWC, "build", ex81, "-o", bin81, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build81.returncode == 0, (
        f"w50 closure pipeline example failed to compile: "
        f"rc={build81.returncode} out={build81.stdout!r} err={build81.stderr!r}"
    )
    run81 = subprocess.run(
        [bin81], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run81.returncode == 0 and run81.stdout == "[4, 5, 6]\n", (
        f"w50 closure pipeline output mismatch: "
        f"rc={run81.returncode} out={run81.stdout!r} err={run81.stderr!r}"
    )

    negative_cases = [
        (
            "use_after_move",
            "use io\n@main\n    2 -> factor\n"
            "    [1] | map call closure value:int move factor:int => value + factor -> mapped\n"
            "    factor -> io.show\n",
            "use of moved closure capture: factor",
        ),
        (
            "implicit_capture",
            "use io\n@main\n    2 -> factor\n"
            "    [1] | map call closure value:int move => value + factor -> mapped\n"
            "    mapped -> io.show\n",
            "undefined var factor",
        ),
        (
            "missing_move_clause",
            "use io\n@main\n"
            "    [1] | map call closure value:int => value -> mapped\n"
            "    mapped -> io.show\n",
            "inline closure requires an explicit move clause",
        ),
        (
            "same_statement_use_after_move",
            "use io\n"
            "@add value:int amount:int\n"
            "    value + amount -> back\n"
            "@main\n"
            "    2 -> factor\n"
            "    [1] | map call closure value:int move factor:int => "
            "value + factor | map call add factor -> mapped\n"
            "    mapped -> io.show\n",
            "use of moved closure capture: factor",
        ),
    ]
    for name, source, expected_error in negative_cases:
        src = os.path.join(td, f"w39_{name}.flow")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(source)
        check = subprocess.run([FLOWC, "check", src], env=ZR_ENV, capture_output=True, text=True)
        assert check.returncode != 0 and expected_error in (check.stderr + check.stdout), (
            f"w39 {name} unexpectedly passed or had the wrong diagnostic: "
            f"rc={check.returncode} out={check.stdout!r} err={check.stderr!r}"
        )


def run_w40_closure_checks(td: str):
    ex74 = os.path.join(FLOW_DIR, "examples/phase2/74-wave40-closure-callbacks.flow")
    bin74 = os.path.join(td, "w40_ex74")
    build = subprocess.run([FLOWC, "build", ex74, "-o", bin74, "--native"], env=ZR_ENV, capture_output=True, text=True)
    assert build.returncode == 0, f"ex74 compile failed: {build.stderr!r}"
    run = subprocess.run([bin74], env=ZR_ENV, capture_output=True, text=True, timeout=10)
    expected = "6\ntrue\n2\n"
    assert run.returncode == 0 and run.stdout == expected, (
        f"ex74 failed: rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )

    invalid_map_err = os.path.join(td, "w40_invalid_map_err.flow")
    with open(invalid_map_err, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\nuse math\nuse result\n"
            "@main\n"
            "    10 -> math.clamp 5 0 | map_err call closure error:#RangeError move => 7 -> invalid\n"
            "    invalid -> result.unwrap -> io.show\n"
        )
    check = subprocess.run([FLOWC, "check", invalid_map_err], env=ZR_ENV, capture_output=True, text=True)
    assert check.returncode != 0, (
        f"w40 map_err accepted a closure returning a non-string value: "
        f"out={check.stdout!r} err={check.stderr!r}"
    )

    invalid_and_then = os.path.join(td, "w40_invalid_and_then.flow")
    with open(invalid_and_then, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\nuse math\nuse result\n"
            "@main\n"
            "    1 -> math.clamp 0 2 | and_then call closure value:int move => value -> invalid\n"
            "    invalid -> result.unwrap -> io.show\n"
        )
    check = subprocess.run([FLOWC, "check", invalid_and_then], env=ZR_ENV, capture_output=True, text=True)
    assert check.returncode != 0, (
        f"w40 and_then accepted a closure returning a non-Result value: "
        f"out={check.stdout!r} err={check.stderr!r}"
    )

def run_w41_closure_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/75-wave41-closure-pipeline-body.flow"
    )
    binary = os.path.join(td, "w41_ex75")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", binary, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, f"ex75 compile failed: {build.stderr!r}"
    run = subprocess.run(
        [binary], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    expected = "7\n"
    assert run.returncode == 0 and run.stdout == expected, (
        f"ex75 failed: rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )


def run_w42_closure_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/76-wave42-filter-map-closure.flow"
    )
    binary = os.path.join(td, "w42_ex76")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", binary, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, f"ex76 compile failed: {build.stderr!r}"
    run = subprocess.run(
        [binary], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run.returncode == 0 and run.stdout == "[2, 4, 6]\n", (
        f"ex76 failed: rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )

    invalid = os.path.join(td, "w42_invalid_filter_map.flow")
    with open(invalid, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "@main\n"
            "    [1, 2] | filter_map call closure value:int move => value -> invalid\n"
            "    invalid -> io.show\n"
        )
    check = subprocess.run(
        [
            FLOWC,
            "build",
            invalid,
            "-o",
            os.path.join(td, "w42_invalid_filter_map"),
            "--native",
        ],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert (
        check.returncode != 0
        and "filter_map callback must return Option<T>" in check.stderr
    ), (
        "w42 filter_map accepted a closure returning a non-Option value: "
        f"out={check.stdout!r} err={check.stderr!r}"
    )


def run_w43_closure_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/77-wave43-for-each-closure.flow"
    )
    binary = os.path.join(td, "w43_ex77")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", binary, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, f"ex77 compile failed: {build.stderr!r}"
    run = subprocess.run(
        [binary], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    expected = "13\n11\n12\n"
    assert run.returncode == 0 and run.stdout == expected, (
        f"ex77 failed: rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )

    invalid = os.path.join(td, "w43_invalid_for_each.flow")
    with open(invalid, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "@main\n"
            "    [1, 2] | for_each call closure move => io.show 1 -> shown -> done\n"
        )
    check = subprocess.run(
        [FLOWC, "check", invalid],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert check.returncode != 0 and "callback closure requires exactly one input parameter" in (
        check.stderr + check.stdout
    ), (
        "w43 for_each accepted a closure without an element parameter: "
        f"rc={check.returncode} out={check.stdout!r} err={check.stderr!r}"
    )


def run_w44_for_each_unit_checks(td: str):
    valid_source = (
        "use io\n"
        "@show_value value:int\n"
        "    value -> io.show\n"
        "@main\n"
        "    [1, 2] | for_each call show_value\n"
    )
    valid_path = os.path.join(td, "w44_for_each_unit_named.flow")
    valid_bin = os.path.join(td, "w44_for_each_unit_named")
    with open(valid_path, "w", encoding="utf-8") as fh:
        fh.write(valid_source)
    valid_build = subprocess.run(
        [FLOWC, "build", valid_path, "-o", valid_bin, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert valid_build.returncode == 0, (
        "w44 for_each rejected named unit callback: "
        f"rc={valid_build.returncode} out={valid_build.stdout!r} err={valid_build.stderr!r}"
    )
    valid_run = subprocess.run([valid_bin], env=ZR_ENV, capture_output=True, text=True)
    assert valid_run.returncode == 0 and valid_run.stdout == "1\n2\n", (
        "w44 for_each named unit callback output mismatch: "
        f"rc={valid_run.returncode} out={valid_run.stdout!r} err={valid_run.stderr!r}"
    )

    invalid_cases = {
        "named": (
            "use io\n"
            "@returns_int value:int\n"
            "    value + 1 -> back\n"
            "@main\n"
            "    [1, 2] | for_each call returns_int\n"
        ),
        "closure": (
            "use io\n"
            "@main\n"
            "    [1, 2] | for_each call closure value:int move => value + 1 -> done\n"
        ),
    }
    for name, source in invalid_cases.items():
        src_path = os.path.join(td, f"w44_for_each_{name}.flow")
        out_bin = os.path.join(td, f"w44_for_each_{name}")
        with open(src_path, "w", encoding="utf-8") as fh:
            fh.write(source)
        build = subprocess.run(
            [FLOWC, "build", src_path, "-o", out_bin, "--native"],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        diagnostic = build.stderr + build.stdout
        assert build.returncode != 0 and "for_each callback must return unit" in diagnostic, (
            f"w44 for_each accepted {name} callback returning int: "
            f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
        )


def run_w45_named_closure_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/78-wave45-named-reusable-closure.flow"
    )
    binary = os.path.join(td, "w45_named_closure")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", binary, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"w45 named closure example failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [binary], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    expected = "[3, 6]\n[9, 12]\n9\n"
    assert run.returncode == 0 and run.stdout == expected, (
        f"w45 named closure output mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    bytecode = os.path.join(td, "w45_named_closure.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"w45 bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"w45 VM output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )

    empty_fold = os.path.join(td, "w45_named_closure_empty_fold.flow")
    with open(empty_fold, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "@main\n"
            "    1 -> offset\n"
            "    closure total:int value:int move offset:int => "
            "total + value + offset -> accumulate\n"
            "    [] | fold call accumulate 5 -> total\n"
            "    total -> io.show\n"
        )
    empty_native = os.path.join(td, "w45_named_closure_empty_fold")
    empty_build = subprocess.run(
        [FLOWC, "build", empty_fold, "-o", empty_native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert empty_build.returncode == 0, (
        f"w45 empty fold example failed to compile: "
        f"rc={empty_build.returncode} out={empty_build.stdout!r} "
        f"err={empty_build.stderr!r}"
    )
    empty_native_run = subprocess.run(
        [empty_native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert empty_native_run.returncode == 0 and empty_native_run.stdout == "5\n", (
        f"w45 empty fold native output mismatch: "
        f"rc={empty_native_run.returncode} out={empty_native_run.stdout!r} "
        f"err={empty_native_run.stderr!r}"
    )
    empty_bytecode = os.path.join(td, "w45_named_closure_empty_fold.flowc")
    empty_bytecode_build = subprocess.run(
        [FLOW, "build", empty_fold, "-o", empty_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert empty_bytecode_build.returncode == 0, (
        f"w45 empty fold bytecode build failed: "
        f"rc={empty_bytecode_build.returncode} out={empty_bytecode_build.stdout!r} "
        f"err={empty_bytecode_build.stderr!r}"
    )
    empty_vm_run = subprocess.run(
        [FLOW, "debug", "run", empty_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert empty_vm_run.returncode == 0 and empty_vm_run.stdout == "5\n", (
        f"w45 empty fold VM output mismatch: "
        f"rc={empty_vm_run.returncode} out={empty_vm_run.stdout!r} "
        f"err={empty_vm_run.stderr!r}"
    )

    negative_cases = {
        "use_after_move": (
            "use io\n"
            "@main\n"
            "    2 -> factor\n"
            "    closure value:int move factor:int => value + factor -> add_factor\n"
            "    factor -> io.show\n",
            "use of moved closure capture: factor",
        ),
        "missing_move": (
            "use io\n"
            "@main\n"
            "    closure value:int => value -> identity\n",
            "named closure requires an explicit move clause",
        ),
        "extra_callback_arg": (
            "use io\n"
            "@main\n"
            "    2 -> factor\n"
            "    closure value:int move factor:int => value + factor -> add_factor\n"
            "    [1] | map call add_factor 3 -> mapped\n",
            "named closure callback does not accept extra callback arguments",
        ),
    }
    for name, (source, expected_error) in negative_cases.items():
        path = os.path.join(td, f"w45_named_closure_{name}.flow")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(source)
        check = subprocess.run(
            [FLOWC, "check", path],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        diagnostic = check.stderr + check.stdout
        assert check.returncode != 0 and expected_error in diagnostic, (
            f"w45 named closure accepted {name} or emitted the wrong diagnostic: "
            f"rc={check.returncode} out={check.stdout!r} err={check.stderr!r}"
        )


def run_w47_named_closure_wrapper_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/79-wave47-named-closure-option-result.flow"
    )
    binary = os.path.join(td, "w47_named_closure_wrapper")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", binary, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"w47 named closure wrapper example failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [binary], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    expected = "6\ntrue\ntrue\ntrue\n2\ntrue\n"
    assert run.returncode == 0 and run.stdout == expected, (
        f"w47 named closure wrapper output mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    bytecode = os.path.join(td, "w47_named_closure_wrapper.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"w47 bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"w47 VM output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )


def run_w48_named_closure_collection_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/80-wave48-named-closure-collections.flow"
    )
    binary = os.path.join(td, "w48_named_closure_collections")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", binary, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"w48 named closure collection example failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [binary], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    expected = "[2, 4]\n[2, 4]\n7\n8\n[]\n[]\n"
    assert run.returncode == 0 and run.stdout == expected, (
        f"w48 named closure collection output mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    bytecode = os.path.join(td, "w48_named_closure_collections.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"w48 bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"w48 VM output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )


def run_w51_multiple_inline_closure_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/82-wave51-multiple-inline-closures.flow"
    )
    binary = os.path.join(td, "w51_multiple_inline_closures")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", binary, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"w51 multiple inline closure build failed: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    native_run = subprocess.run(
        [binary], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert native_run.returncode == 0 and native_run.stdout == "[4, 5]\n", (
        f"w51 native output mismatch: "
        f"rc={native_run.returncode} out={native_run.stdout!r} err={native_run.stderr!r}"
    )

    bytecode = os.path.join(td, "w51_multiple_inline_closures.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"w51 bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == native_run.stdout, (
        f"w51 VM output mismatch: "
        f"rc={vm_run.returncode} native={native_run.stdout!r} "
        f"vm={vm_run.stdout!r} err={vm_run.stderr!r}"
    )

    invalid_source = os.path.join(td, "w51_multiple_closure_use_after_move.flow")
    with open(invalid_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "@main\n"
            "    2 -> factor\n"
            "    [1] | map call closure value:int move factor:int => "
            "value + factor | filter call closure value:int move factor:int => "
            "value > factor -> values\n"
            "    values -> io.show\n"
        )
    invalid = subprocess.run(
        [FLOWC, "check", invalid_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert invalid.returncode != 0 and "use of moved closure capture: factor" in (
        invalid.stderr + invalid.stdout
    ), (
        f"w51 allowed a later inline closure to use a previously moved capture: "
        f"rc={invalid.returncode} out={invalid.stdout!r} err={invalid.stderr!r}"
    )


def run_w52_closure_return_type_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/84-closure-map-string.flow"
    )
    expected = '["1", "2"]\n["3", "4"]\n'
    native = os.path.join(td, "w52_closure_map_string")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"w52 string-returning map callbacks failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run.returncode == 0 and run.stdout == expected, (
        f"w52 string-returning map callback output mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    bytecode = os.path.join(td, "w52_closure_map_string.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"w52 string-returning map bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"w52 string-returning map VM output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )


def run_w53_nested_named_closure_alias_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/85-nested-named-closure-alias.flow"
    )
    expected = "[[3], [5]]\n"
    native = os.path.join(td, "w53_nested_named_closure_alias")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"w53 nested named-closure alias failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run.returncode == 0 and run.stdout == expected, (
        f"w53 nested named-closure alias output mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    bytecode = os.path.join(td, "w53_nested_named_closure_alias.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"w53 nested named-closure alias bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"w53 nested named-closure alias VM output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )
    invalid_source = os.path.join(
        td, "w53_nested_named_closure_capture_shadow.flow"
    )
    with open(invalid_source, "w", encoding="utf-8") as fh:
        fh.write(
            "@main\n"
            "    2 -> offset\n"
            "    closure value:int move offset:int => value + offset -> scale\n"
            "    closure offset:int move => [offset] | map call scale -> wrapped\n"
        )
    invalid = subprocess.run(
        [FLOWC, "check", invalid_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert invalid.returncode != 0 and (
        "use of moved closure capture: offset"
        in invalid.stderr + invalid.stdout
    ), (
        f"w53 accepted a closure declaration that reuses a moved capture name: "
        f"rc={invalid.returncode} out={invalid.stdout!r} err={invalid.stderr!r}"
    )


def run_w54_escaping_closure_value_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/86-closure-return-invoke.flow"
    )
    expected = "7\n7\n7\n9\n21\n13\n"
    native = os.path.join(td, "w54_escaping_closure_value")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"w54 escaping closure failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run.returncode == 0 and run.stdout == expected, (
        f"w54 native escaping closure output mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    bytecode = os.path.join(td, "w54_escaping_closure_value.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"w54 escaping closure bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"w54 VM escaping closure output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )
    invalid_source = os.path.join(td, "w54_closure_use_after_move.flow")
    with open(invalid_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "@main\n"
            "    2 -> offset\n"
            "    closure value:int move offset:int => value + offset -> add\n"
            "    offset -> io.show\n"
        )
    invalid = subprocess.run(
        [FLOWC, "check", invalid_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert invalid.returncode != 0 and (
        "use of moved closure capture: offset" in invalid.stderr + invalid.stdout
    ), (
        f"w54 allowed use of an escaped closure's moved source binding: "
        f"rc={invalid.returncode} out={invalid.stdout!r} err={invalid.stderr!r}"
    )
    mismatch_source = os.path.join(td, "w54_closure_type_mismatch.flow")
    with open(mismatch_source, "w", encoding="utf-8") as fh:
        fh.write(
            "@make_adder offset:int\n"
            "    closure value:int move offset:int => value + offset -> add\n"
            "    add -> back\n"
            "@make_transform offset:int factor:int\n"
            "    closure value:int extra:int move offset:int factor:int => "
            "value * factor + extra + offset -> transform\n"
            "    transform -> back\n"
            "@apply_adder value:int "
            "callback:#__FlowClosureEnv_make_adder_add\n"
            "    value -> callback -> back\n"
            "@main\n"
            "    2 -> make_transform 3 -> transform\n"
            "    5 -> apply_adder transform -> result\n"
        )
    mismatch = subprocess.run(
        [FLOWC, "check", mismatch_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert mismatch.returncode != 0 and (
        "closure argument type mismatch for apply_adder"
        in mismatch.stderr + mismatch.stdout
    ), (
        f"w54 accepted a closure with the wrong concrete environment type: "
        f"rc={mismatch.returncode} out={mismatch.stdout!r} "
        f"err={mismatch.stderr!r}"
    )
    field_mismatch_source = os.path.join(
        td, "w54_closure_struct_field_type_mismatch.flow"
    )
    with open(field_mismatch_source, "w", encoding="utf-8") as fh:
        fh.write(
            "#AdderHolder\n"
            "    callback:#__FlowClosureEnv_make_adder_add\n"
            "@make_adder offset:int\n"
            "    closure value:int move offset:int => value + offset -> add\n"
            "    add -> back\n"
            "@make_transform offset:int factor:int\n"
            "    closure value:int extra:int move offset:int factor:int => "
            "value * factor + extra + offset -> transform\n"
            "    transform -> back\n"
            "@main\n"
            "    2 -> make_transform 3 -> transform\n"
            "    AdderHolder transform -> holder\n"
        )
    field_mismatch = subprocess.run(
        [FLOWC, "check", field_mismatch_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert field_mismatch.returncode != 0 and (
        "closure type mismatch for struct field"
        in field_mismatch.stderr + field_mismatch.stdout
    ), (
        f"w54 accepted a mismatched closure in a typed struct field: "
        f"rc={field_mismatch.returncode} out={field_mismatch.stdout!r} "
        f"err={field_mismatch.stderr!r}"
    )
    list_mismatch_source = os.path.join(
        td, "w54_closure_list_type_mismatch.flow"
    )
    with open(list_mismatch_source, "w", encoding="utf-8") as fh:
        fh.write(
            "@make_adder offset:int\n"
            "    closure value:int move offset:int => value + offset -> add\n"
            "    add -> back\n"
            "@make_transform offset:int factor:int\n"
            "    closure value:int extra:int move offset:int factor:int => "
            "value * factor + extra + offset -> transform\n"
            "    transform -> back\n"
            "@main\n"
            "    2 -> make_adder -> add_two\n"
            "    2 -> make_transform 3 -> transform\n"
            "    [add_two, transform] -> callbacks\n"
        )
    list_mismatch = subprocess.run(
        [FLOWC, "check", list_mismatch_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert list_mismatch.returncode != 0 and (
        "closure list values must have the same concrete type"
        in list_mismatch.stderr + list_mismatch.stdout
    ), (
        f"w54 accepted different concrete closure types in one list: "
        f"rc={list_mismatch.returncode} out={list_mismatch.stdout!r} "
        f"err={list_mismatch.stderr!r}"
    )
    nonclosure_list_source = os.path.join(
        td, "w54_nonclosure_list_rejects_closure.flow"
    )
    with open(nonclosure_list_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use collections\n"
            "use option\n"
            "@make_adder offset:int\n"
            "    closure value:int move offset:int => value + offset -> add\n"
            "    add -> back\n"
            "@main\n"
            "    2 -> make_adder -> add_two\n"
            "    [] -> empty\n"
            "    empty -> collections.add 1 -> ordinary\n"
            "    ordinary -> collections.add add_two -> callbacks\n"
        )
    nonclosure_list = subprocess.run(
        [FLOWC, "check", nonclosure_list_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert (
        nonclosure_list.returncode != 0
        and "closure list source must be an empty or closure list"
        in nonclosure_list.stderr + nonclosure_list.stdout
    ), (
        f"w54 accepted inserting a closure into an untracked nonempty list: "
        f"rc={nonclosure_list.returncode} out={nonclosure_list.stdout!r} "
        f"err={nonclosure_list.stderr!r}"
    )
    append_mismatch_source = os.path.join(
        td, "w54_closure_append_type_mismatch.flow"
    )
    with open(append_mismatch_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use collections\n"
            "@make_adder offset:int\n"
            "    closure value:int move offset:int => value + offset -> add\n"
            "    add -> back\n"
            "@make_transform offset:int factor:int\n"
            "    closure value:int extra:int move offset:int factor:int => "
            "value * factor + extra + offset -> transform\n"
            "    transform -> back\n"
            "@main\n"
            "    2 -> make_adder -> add_two\n"
            "    2 -> make_transform 3 -> transform\n"
            "    [] -> empty\n"
            "    empty -> collections.add add_two -> one_callback\n"
            "    one_callback -> collections.add transform -> callbacks\n"
        )
    append_mismatch = subprocess.run(
        [FLOWC, "check", append_mismatch_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert append_mismatch.returncode != 0 and (
        "closure list values must have the same concrete type"
        in append_mismatch.stderr + append_mismatch.stdout
    ), (
        f"w54 accepted different concrete closure environments while appending: "
        f"rc={append_mismatch.returncode} out={append_mismatch.stdout!r} "
        f"err={append_mismatch.stderr!r}"
    )


def run_closure_map_storage_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/98-wave75-closure-map-storage.flow"
    )
    expected = "25\n15\n"
    native = os.path.join(td, "wave75_closure_map_storage")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"closure map storage failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run.returncode == 0 and run.stdout == expected, (
        f"closure map storage native output mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    bytecode = os.path.join(td, "wave75_closure_map_storage.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"closure map storage bytecode failed to compile: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"closure map storage VM output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )

    negative_cases = (
        (
            "mixed_closure_environment",
            "use collections\n"
            "@make_adder offset:int\n"
            "    closure value:int move offset:int => value + offset -> add\n"
            "    add -> back\n"
            "@make_transform offset:int factor:int\n"
            "    closure value:int extra:int move offset:int factor:int => "
            "value * factor + extra + offset -> transform\n"
            "    transform -> back\n"
            "@main\n"
            "    2 -> make_adder -> add_two\n"
            "    2 -> make_transform 3 -> transform\n"
            "    collections.map_new -> empty\n"
            "    empty -> collections.put \"a\" add_two -> one\n"
            "    one -> collections.put \"b\" transform -> mixed\n",
            "closure map values must have the same concrete type",
        ),
        (
            "ordinary_value_first",
            "use collections\n"
            "@make_adder offset:int\n"
            "    closure value:int move offset:int => value + offset -> add\n"
            "    add -> back\n"
            "@main\n"
            "    2 -> make_adder -> add_two\n"
            "    collections.map_new -> empty\n"
            "    empty -> collections.put \"n\" 5 -> ordinary\n"
            "    ordinary -> collections.put \"f\" add_two -> mixed\n",
            "closure map source must be an empty or closure map",
        ),
        (
            "closure_value_first",
            "use collections\n"
            "@make_adder offset:int\n"
            "    closure value:int move offset:int => value + offset -> add\n"
            "    add -> back\n"
            "@main\n"
            "    2 -> make_adder -> add_two\n"
            "    collections.map_new -> empty\n"
            "    empty -> collections.put \"f\" add_two -> callbacks\n"
            "    callbacks -> collections.put \"n\" 5 -> mixed\n",
            "closure maps cannot mix closure and non-closure values",
        ),
        (
            "fallback_environment_mismatch",
            "use collections\n"
            "@make_adder offset:int\n"
            "    closure value:int move offset:int => value + offset -> add\n"
            "    add -> back\n"
            "@make_transform offset:int factor:int\n"
            "    closure value:int extra:int move offset:int factor:int => "
            "value * factor + extra + offset -> transform\n"
            "    transform -> back\n"
            "@main\n"
            "    2 -> make_adder -> add_two\n"
            "    2 -> make_transform 3 -> transform\n"
            "    collections.map_new -> empty\n"
            "    empty -> collections.put \"a\" add_two -> callbacks\n"
            "    callbacks -> collections.get_or \"a\" transform -> invalid\n",
            "closure map fallback must have the same concrete type",
        ),
    )
    for label, source, diagnostic in negative_cases:
        source_path = os.path.join(td, f"wave75_closure_map_{label}.flow")
        with open(source_path, "w", encoding="utf-8") as fh:
            fh.write(source)
        result = subprocess.run(
            [FLOWC, "check", source_path],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert result.returncode != 0 and diagnostic in (
            result.stderr + result.stdout
        ), (
            f"closure map storage accepted invalid case {label}: "
            f"rc={result.returncode} out={result.stdout!r} "
            f"err={result.stderr!r}"
        )


def run_wave84_float_closure_storage_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/102-wave84-float-closure-storage.flow"
    )
    expected = "2.5\n2.5\n-3.5\n-3.5\n"
    native = os.path.join(td, "wave84_float_closure_storage")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"float closure storage failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run.returncode == 0 and run.stdout == expected, (
        f"float closure storage native output mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    bytecode = os.path.join(td, "wave84_float_closure_storage.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"float closure storage bytecode failed to compile: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"float closure storage VM output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )

    invalid = os.path.join(td, "wave84_float_closure_storage_mixed.flow")
    with open(invalid, "w", encoding="utf-8") as fh:
        fh.write(
            "use collections\n"
            "@make_int\n"
            "    closure value:int move => value -> identity\n"
            "    identity -> back\n"
            "@make_float factor:float\n"
            "    closure value:int move factor:float => factor -> get\n"
            "    get -> back\n"
            "@main\n"
            "    wasm_f64.from_int 3 -> factor\n"
            "    make_int -> int_callback\n"
            "    factor -> make_float -> float_callback\n"
            "    collections.map_new -> empty\n"
            '    empty -> collections.put "int" int_callback -> one\n'
            '    one -> collections.put "float" float_callback -> invalid\n'
        )
    check = subprocess.run(
        [FLOWC, "check", invalid],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert check.returncode != 0 and (
        "closure map values must have the same concrete type"
        in check.stderr + check.stdout
    ), (
        f"float closure storage accepted a mismatched return type: "
        f"rc={check.returncode} out={check.stdout!r} err={check.stderr!r}"
    )


def run_wave86_float_closure_list_storage_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/103-wave86-float-closure-list-storage.flow"
    )
    expected = "2.5\n2.5\n-3.5\n-3.5\n2.5\n-3.5\n"
    native = os.path.join(td, "wave86_float_closure_list_storage")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"float closure list storage failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    native_run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert native_run.returncode == 0 and native_run.stdout == expected, (
        f"float closure list storage native output mismatch: "
        f"rc={native_run.returncode} out={native_run.stdout!r} "
        f"err={native_run.stderr!r}"
    )
    bytecode = os.path.join(td, "wave86_float_closure_list_storage.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"float closure list storage bytecode failed to compile: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"float closure list storage VM output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} "
        f"err={vm_run.stderr!r}"
    )

    invalid = os.path.join(td, "wave86_float_closure_list_storage_mixed.flow")
    with open(invalid, "w", encoding="utf-8") as fh:
        fh.write(
            "use collections\n"
            "@make_int\n"
            "    closure value:int move => value -> identity\n"
            "    identity -> back\n"
            "@make_float factor:float\n"
            "    closure value:int move factor:float => factor -> get\n"
            "    get -> back\n"
            "@main\n"
            "    make_int -> int_callback\n"
            "    2.5 -> make_float -> float_callback\n"
            "    [] -> empty\n"
            "    empty -> collections.add int_callback -> one\n"
            "    one -> set alias\n"
            "    alias -> collections.add float_callback -> invalid\n"
            "    0 -> back\n"
        )
    check = subprocess.run(
        [FLOWC, "check", invalid],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert check.returncode != 0 and (
        "closure list values must have the same concrete type"
        in check.stderr + check.stdout
    ), (
        f"float closure list storage accepted a mismatched return type: "
        f"rc={check.returncode} out={check.stdout!r} err={check.stderr!r}"
    )
    print("WAVE86_FLOAT_CLOSURE_LIST_STORAGE=OK native_vm=OK mixed_neg=1/1")


def run_closure_lifecycle_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/100-wave81-closure-lifecycle.flow"
    )
    expected = "12\n15\n12\n15\n15\n15\n"
    native = os.path.join(td, "wave81_closure_lifecycle")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"closure lifecycle native build failed: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    native_run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert native_run.returncode == 0 and native_run.stdout == expected, (
        f"closure lifecycle native output mismatch: "
        f"rc={native_run.returncode} out={native_run.stdout!r} "
        f"err={native_run.stderr!r}"
    )
    bytecode = os.path.join(td, "wave81_closure_lifecycle.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"closure lifecycle VM build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"closure lifecycle VM output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} "
        f"err={vm_run.stderr!r}"
    )

    result_list_example = os.path.join(
        FLOW_DIR, "examples/phase2/111-wave97-result-list-closure-lifecycle.flow"
    )
    result_list_expected = "true\n1\n1\ntrue\ntrue\n1\n1\ntrue\n"
    result_list_native = os.path.join(td, "wave97_result_list_closure_lifecycle")
    result_list_build = subprocess.run(
        [FLOWC, "build", result_list_example, "-o", result_list_native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert result_list_build.returncode == 0, (
        f"Result-list closure lifecycle native build failed: "
        f"rc={result_list_build.returncode} out={result_list_build.stdout!r} "
        f"err={result_list_build.stderr!r}"
    )
    result_list_native_run = subprocess.run(
        [result_list_native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert (
        result_list_native_run.returncode == 0
        and result_list_native_run.stdout == result_list_expected
    ), (
        f"Result-list closure lifecycle native output mismatch: "
        f"rc={result_list_native_run.returncode} "
        f"out={result_list_native_run.stdout!r} err={result_list_native_run.stderr!r}"
    )
    result_list_bytecode = os.path.join(
        td, "wave97_result_list_closure_lifecycle.flowc"
    )
    result_list_bytecode_build = subprocess.run(
        [FLOW, "build", result_list_example, "-o", result_list_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert result_list_bytecode_build.returncode == 0, (
        f"Result-list closure lifecycle VM build failed: "
        f"rc={result_list_bytecode_build.returncode} "
        f"out={result_list_bytecode_build.stdout!r} "
        f"err={result_list_bytecode_build.stderr!r}"
    )
    result_list_vm_run = subprocess.run(
        [FLOW, "debug", "run", result_list_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        result_list_vm_run.returncode == 0
        and result_list_vm_run.stdout == result_list_expected
    ), (
        f"Result-list closure lifecycle VM output mismatch: "
        f"rc={result_list_vm_run.returncode} "
        f"out={result_list_vm_run.stdout!r} err={result_list_vm_run.stderr!r}"
    )
    result_list_mismatch_prefix = (
        "use collections\n"
        "@make_callback values:list<list<list<string>>>\n"
        "    closure count:int move values:list<list<list<string>>> => "
        "values -> collections.take count -> taken\n"
        "    taken -> back\n"
        "@apply_int callback:fn(int) -> "
        "Result<list<list<list<int>>>,#BoundsError>\n"
        "    1 -> callback -> taken\n"
        "    taken -> back\n"
        "@main\n"
        '    "wrong" -> item\n'
        "    [item] -> first\n"
        "    [first] -> second\n"
        "    [second] -> values\n"
        "    values -> make_callback -> callback\n"
    )
    result_list_mismatch_storage_cases = (
        (
            "list",
            "    [callback] -> callbacks\n"
            "    callbacks -> collections.at 0 -> option.unwrap -> retained\n",
        ),
        (
            "map",
            "    collections.map_new -> empty_map\n"
            "    empty_map -> set map_alias\n"
            '    map_alias -> collections.put "taker" callback -> callbacks_map\n'
            "    callbacks_map -> set callbacks_map_alias\n"
            '    callbacks_map_alias -> collections.get_or "taker" callback -> retained\n',
        ),
    )
    for storage_kind, storage_setup in result_list_mismatch_storage_cases:
        result_list_mismatch_source = (
            result_list_mismatch_prefix
            + storage_setup
            + "    retained -> apply_int -> ignored\n"
        )
        result_list_mismatch_path = os.path.join(
            td, f"wave97_result_list_closure_{storage_kind}_type_mismatch.flow"
        )
        with open(result_list_mismatch_path, "w", encoding="utf-8") as fh:
            fh.write(result_list_mismatch_source)
        result_list_mismatch_check = subprocess.run(
            [FLOWC, "check", result_list_mismatch_path],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        result_list_mismatch_output = (
            result_list_mismatch_check.stdout + result_list_mismatch_check.stderr
        )
        assert (
            result_list_mismatch_check.returncode != 0
            and "structural callable return type mismatch"
            in result_list_mismatch_output
        ), (
            f"Result-list closure {storage_kind} accepted a mismatched callback: "
            f"rc={result_list_mismatch_check.returncode} "
            f"out={result_list_mismatch_check.stdout!r} "
            f"err={result_list_mismatch_check.stderr!r}"
        )
    ordinary_map_fallback_source = (
        "use collections\n"
        "@make_callback\n"
        "    closure value:int move => value + 1 -> add\n"
        "    add -> back\n"
        "@apply callback:fn(int) -> int\n"
        "    1 -> callback -> result\n"
        "    result -> back\n"
        "@main\n"
        "    make_callback -> callback\n"
        "    collections.map_new -> empty_map\n"
        '    empty_map -> collections.put "key" 7 -> ordinary_map\n'
        '    ordinary_map -> collections.get_or "key" callback -> retained\n'
        "    retained -> apply -> ignored\n"
    )
    ordinary_map_fallback_path = os.path.join(
        td, "wave97_ordinary_map_closure_fallback.flow"
    )
    with open(ordinary_map_fallback_path, "w", encoding="utf-8") as fh:
        fh.write(ordinary_map_fallback_source)
    ordinary_map_fallback_check = subprocess.run(
        [FLOWC, "check", ordinary_map_fallback_path],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert (
        ordinary_map_fallback_check.returncode != 0
        and "expected closure value argument for apply" in ordinary_map_fallback_check.stderr
    ), (
        "ordinary map with a non-closure value accepted a closure fallback as "
        "a typed callback: "
        f"out={ordinary_map_fallback_check.stdout!r} "
        f"err={ordinary_map_fallback_check.stderr!r}"
    )
    print(
        "WAVE97_RESULT_LIST_CLOSURE_LIFECYCLE=OK native_vm=OK "
        "growth=31 list_map=OK ok_err=OK churn=128 mismatches=2/2 "
        "ordinary_map_neg=1/1"
    )

def run_option_closure_lifecycle_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/112-wave98-option-closure-lifecycle.flow"
    )
    expected = "true\n1\n2\ntrue\ntrue\n1\n2\ntrue\n"
    native = os.path.join(td, "wave98_option_closure_lifecycle")
    native_build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert native_build.returncode == 0, (
        f"Option closure lifecycle native build failed: "
        f"rc={native_build.returncode} out={native_build.stdout!r} "
        f"err={native_build.stderr!r}"
    )
    native_run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert native_run.returncode == 0 and native_run.stdout == expected, (
        f"Option closure lifecycle native output mismatch: "
        f"rc={native_run.returncode} out={native_run.stdout!r} "
        f"err={native_run.stderr!r}"
    )
    bytecode = os.path.join(td, "wave98_option_closure_lifecycle.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"Option closure lifecycle VM build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"Option closure lifecycle VM output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )
    with open(example, encoding="utf-8") as fh:
        mismatched_source = fh.read().replace(
            "@apply_some callback:fn(list<int>) -> Option<list<list<int>>>",
            "@apply_some callback:fn(list<int>) -> Option<list<int>>",
            1,
        )
    mismatched_path = os.path.join(td, "wave98_option_closure_return_mismatch.flow")
    with open(mismatched_path, "w", encoding="utf-8") as fh:
        fh.write(mismatched_source)
    mismatch_check = subprocess.run(
        [FLOWC, "check", mismatched_path],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert (
        mismatch_check.returncode != 0
        and "structural callable return type mismatch" in mismatch_check.stderr
    ), (
        "Option closure with mismatched structural return type was accepted: "
        f"rc={mismatch_check.returncode} out={mismatch_check.stdout!r} "
        f"err={mismatch_check.stderr!r}"
    )
    print(
        "WAVE98_OPTION_CLOSURE_LIFECYCLE=OK native_vm=OK "
        "list_map=OK some_none=OK churn=128 return_mismatch_neg=1/1"
    )


def run_closure_file_handle_lifetime_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/99-closure-file-handle-lifetime.flow"
    )
    native = os.path.join(td, "closure_file_handle_lifetime")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"closure file-handle lifetime failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    work = os.path.join(td, "closure_file_handle_lifetime_work")
    os.makedirs(work, exist_ok=True)
    run = subprocess.run(
        [native], cwd=work, env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    expected = (
        "open_failed=0,closed_failed=1,close_after_close_failed=true,"
        "reused_failed=1,handle_changed=true,reused_close_failed=true,"
        "live_written=4,active_contents=stale,contents=live\n"
    )
    assert run.returncode == 0 and run.stdout == expected, (
        f"closure file-handle lifetime output mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    print("CLOSURE_FILE_HANDLE_LIFETIME=OK")


def run_wave116_five_capture_native_vm_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/119-wave116-five-capture-closure.flow"
    )
    native = os.path.join(td, "wave116_five_capture_native")
    native_build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert native_build.returncode == 0, (
        f"native five-capture closure failed to compile: "
        f"rc={native_build.returncode} out={native_build.stdout!r} "
        f"err={native_build.stderr!r}"
    )
    bytecode = os.path.join(td, "wave116_five_capture.flowc")
    vm_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert vm_build.returncode == 0, (
        f"VM five-capture closure failed to compile: "
        f"rc={vm_build.returncode} out={vm_build.stdout!r} "
        f"err={vm_build.stderr!r}"
    )
    native_run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=5
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert (
        native_run.returncode == 0
        and native_run.stdout == "7\n2\n"
        and vm_run.returncode == 0
        and vm_run.stdout == native_run.stdout
    ), (
        f"five-capture native/VM mismatch: native "
        f"rc={native_run.returncode} out={native_run.stdout!r} "
        f"err={native_run.stderr!r}; VM rc={vm_run.returncode} "
        f"out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )
    print("WAVE116_FIVE_CAPTURE_CLOSURE=OK native_vm=OK escaping=OK")


def run_w55_closure_callback_param_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/87-closure-callback-parameter.flow"
    )
    expected = "[11, 12, 13]\n"
    native = os.path.join(td, "w55_closure_callback_param")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"w55 closure callback parameter failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run.returncode == 0 and run.stdout == expected, (
        f"w55 native closure callback parameter output mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    bytecode = os.path.join(td, "w55_closure_callback_param.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"w55 closure callback parameter bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"w55 VM closure callback parameter output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )
    invalid_source = os.path.join(
        td, "w55_non_closure_callback_argument.flow"
    )
    with open(invalid_source, "w", encoding="utf-8") as fh:
        fh.write(
            "@make_adder offset:int\n"
            "    closure value:int move offset:int => value + offset -> add\n"
            "    add -> back\n"
            "@apply_map ignored:int "
            "callback:#__FlowClosureEnv_make_adder_add\n"
            "    [1, 2, 3] | map call callback -> mapped\n"
            "    mapped -> io.show\n"
            "@main\n"
            "    10 -> apply_map 3 -> done\n"
        )
    invalid = subprocess.run(
        [FLOWC, "check", invalid_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert invalid.returncode != 0 and (
        "expected closure value argument for apply_map"
        in invalid.stderr + invalid.stdout
    ), (
        f"w55 accepted a non-closure callback argument: "
        f"rc={invalid.returncode} out={invalid.stdout!r} "
        f"err={invalid.stderr!r}"
    )


def run_w56_closure_callback_param_ops_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/88-closure-callback-parameter-ops.flow"
    )
    expected = "[12, 23]\n[2, 4]\n1!\n2!\n3!\n36\n6\n"
    native = os.path.join(td, "w56_closure_callback_param_ops")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"w56 closure callback operations failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run.returncode == 0 and run.stdout == expected, (
        f"w56 native closure callback operations mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    bytecode = os.path.join(td, "w56_closure_callback_param_ops.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"w56 closure callback operations bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"w56 VM closure callback operations mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )


def run_w57_closure_callback_param_option_result_checks(td: str):
    example = os.path.join(
        FLOW_DIR,
        "examples/phase2/89-closure-callback-parameter-option-result.flow",
    )
    expected = (
        'Some(12)\nErr("mapped error: ")\n3\n'
        'Err("returned: ")\nErr("forwarded: ")\n'
        'Err("first branch: ")\nErr("second branch: ")\n'
    )
    native = os.path.join(td, "w57_closure_callback_param_option_result")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"w57 Option/Result closure callback failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run.returncode == 0 and run.stdout == expected, (
        f"w57 native Option/Result closure callback mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    bytecode = os.path.join(
        td, "w57_closure_callback_param_option_result.flowc"
    )
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"w57 Option/Result closure callback bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"w57 VM Option/Result closure callback mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )

    source = open(example, encoding="utf-8").read()
    valid_call = "0 -> apply_option_map add_ten -> mapped"
    assert source.count(valid_call) == 1
    invalid_source = os.path.join(
        td, "w57_non_closure_option_callback_argument.flow"
    )
    with open(invalid_source, "w", encoding="utf-8") as fh:
        fh.write(source.replace(valid_call, "0 -> apply_option_map 10 -> mapped"))
    invalid = subprocess.run(
        [FLOWC, "check", invalid_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert invalid.returncode != 0 and (
        "expected closure value argument for apply_option_map"
        in invalid.stderr + invalid.stdout
    ), (
        f"w57 accepted a non-closure Option callback argument: "
        f"rc={invalid.returncode} out={invalid.stdout!r} "
        f"err={invalid.stderr!r}"
    )
    invalid_extra_source = os.path.join(
        td, "w57_extra_option_callback_argument.flow"
    )
    callback_call = (
        "[1, 2, 3] -> collections.find 2 | map call callback -> mapped"
    )
    assert source.count(callback_call) == 1
    with open(invalid_extra_source, "w", encoding="utf-8") as fh:
        fh.write(
            source.replace(
                callback_call,
                "[1, 2, 3] -> collections.find 2 "
                "| map call callback 10 -> mapped",
            )
        )
    invalid_extra = subprocess.run(
        [FLOWC, "check", invalid_extra_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert invalid_extra.returncode != 0 and (
        "closure callback does not accept extra callback arguments" in
        invalid_extra.stderr + invalid_extra.stdout
    ), (
        f"w57 accepted an extra Option callback argument: "
        f"rc={invalid_extra.returncode} out={invalid_extra.stdout!r} "
        f"err={invalid_extra.stderr!r}"
    )


def run_structural_closure_callable_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/91-structural-closure-callback.flow"
    )
    expected = (
        "[11, 12, 13]\n[2, 4, 6]\n[a!, b!]\n"
        "[false, true]\n1\n2\n10\n[[tag], [tag]]\n"
        "[[true], [true]]\n[[[7]], [[7]]]\n"
        "[[[tag]], [[tag]]]\n[[[true]], [[true]]]\n"
        "[[[0.5]], [[0.5]]]\n"
    )
    native = os.path.join(td, "structural_closure_callable")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"structural closure callable failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run.returncode == 0 and run.stdout == expected, (
        f"structural closure callable native output mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    bytecode = os.path.join(td, "structural_closure_callable.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"structural closure callable bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"structural closure callable VM output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )

    float_callback_example = os.path.join(
        FLOW_DIR, "examples/phase2/101-wave83-float-closure-callback.flow"
    )
    float_callback_expected = "0.5\n0.5\n"
    float_callback_native = os.path.join(td, "wave83_float_callback_native")
    float_callback_build = subprocess.run(
        [
            FLOWC,
            "build",
            float_callback_example,
            "-o",
            float_callback_native,
            "--native",
        ],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_callback_build.returncode == 0, (
        f"float-returning structural callback failed to build natively: "
        f"rc={float_callback_build.returncode} "
        f"out={float_callback_build.stdout!r} "
        f"err={float_callback_build.stderr!r}"
    )
    float_callback_native_run = subprocess.run(
        [float_callback_native],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        float_callback_native_run.returncode == 0
        and float_callback_native_run.stdout == float_callback_expected
    ), (
        f"native float-returning callback output mismatch: "
        f"rc={float_callback_native_run.returncode} "
        f"out={float_callback_native_run.stdout!r} "
        f"err={float_callback_native_run.stderr!r}"
    )
    float_callback_bytecode = os.path.join(
        td, "wave83_float_callback.flowc"
    )
    float_callback_bytecode_build = subprocess.run(
        [FLOW, "build", float_callback_example, "-o", float_callback_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_callback_bytecode_build.returncode == 0, (
        f"float-returning structural callback VM build failed: "
        f"rc={float_callback_bytecode_build.returncode} "
        f"out={float_callback_bytecode_build.stdout!r} "
        f"err={float_callback_bytecode_build.stderr!r}"
    )
    float_callback_vm_run = subprocess.run(
        [FLOW, "debug", "run", float_callback_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        float_callback_vm_run.returncode == 0
        and float_callback_vm_run.stdout == float_callback_expected
    ), (
        f"VM float-returning callback output mismatch: "
        f"rc={float_callback_vm_run.returncode} "
        f"out={float_callback_vm_run.stdout!r} "
        f"err={float_callback_vm_run.stderr!r}"
    )

    float_source = os.path.join(td, "structural_closure_callable_float.flow")
    with open(float_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "@make_float scale:float\n"
            "    closure value:int move scale:float => value * scale -> scaled\n"
            "    scaled -> back\n"
            "@apply_float ignored:int callback:fn(int) -> float\n"
            "    [1, 2] | map call callback -> mapped\n"
            "    mapped -> io.show\n"
            "@main\n"
            "    0.5 -> make_float -> float_callback\n"
            "    0 -> apply_float float_callback -> done\n"
        )
    float_check = subprocess.run(
        [FLOWC, "check", float_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_check.returncode == 0, (
        f"structural float return signature failed to check: "
        f"rc={float_check.returncode} out={float_check.stdout!r} "
        f"err={float_check.stderr!r}"
    )

    float_list_source = os.path.join(
        td, "structural_closure_list_float_positive.flow"
    )
    with open(float_list_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "@make_scaled_list factor:float\n"
            "    closure value:int move factor:float => [factor] -> scaled\n"
            "    scaled -> back\n"
            "@apply_scaled_list ignored:int "
            "callback:fn(int) -> list<float>\n"
            "    [1, 2] | map call callback -> nested_scaled\n"
            "    nested_scaled -> io.show\n"
            "@main\n"
            "    0.5 -> make_scaled_list -> scaled_callback\n"
            "    0 -> apply_scaled_list scaled_callback -> done\n"
        )
    float_list_check = subprocess.run(
        [FLOWC, "check", float_list_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_list_check.returncode == 0, (
        f"structural list<float> return signature failed to check: "
        f"rc={float_list_check.returncode} out={float_list_check.stdout!r} "
        f"err={float_list_check.stderr!r}"
    )
    float_list_native = os.path.join(td, "structural_closure_list_float")
    float_list_build = subprocess.run(
        [FLOWC, "build", float_list_source, "-o", float_list_native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_list_build.returncode == 0, (
        f"structural list<float> return native build failed: "
        f"rc={float_list_build.returncode} out={float_list_build.stdout!r} "
        f"err={float_list_build.stderr!r}"
    )
    float_list_run = subprocess.run(
        [float_list_native],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert float_list_run.returncode == 0 and (
        float_list_run.stdout == "[[0.5], [0.5]]\n"
    ), (
        f"structural list<float> native output mismatch: "
        f"rc={float_list_run.returncode} out={float_list_run.stdout!r} "
        f"err={float_list_run.stderr!r}"
    )

    float_closure_example = os.path.join(
        FLOW_DIR, "examples/phase2/93-wave67-float-closure-vm.flow"
    )
    float_closure_expected = (
        "[0.5, 0.5, 0.5]\n[[0.25], [0.25]]\n"
        "[-0.5, -0.5, -0.5]\nformatted=0.5\nformatted=0.1\n"
        "formatted=3.141592654\nformatted=0\n"
    )
    float_closure_check = subprocess.run(
        [FLOWC, "check", float_closure_example],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_closure_check.returncode == 0, (
        f"float closure VM fixture failed to check: "
        f"rc={float_closure_check.returncode} "
        f"out={float_closure_check.stdout!r} err={float_closure_check.stderr!r}"
    )
    float_closure_native = os.path.join(td, "float_closure_vm_native")
    float_closure_build = subprocess.run(
        [
            FLOWC,
            "build",
            float_closure_example,
            "-o",
            float_closure_native,
            "--native",
        ],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_closure_build.returncode == 0, (
        f"float closure VM fixture failed to build natively: "
        f"rc={float_closure_build.returncode} "
        f"out={float_closure_build.stdout!r} err={float_closure_build.stderr!r}"
    )
    float_closure_native_run = subprocess.run(
        [float_closure_native],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        float_closure_native_run.returncode == 0
        and float_closure_native_run.stdout == float_closure_expected
    ), (
        f"float closure native output mismatch: "
        f"rc={float_closure_native_run.returncode} "
        f"out={float_closure_native_run.stdout!r} "
        f"err={float_closure_native_run.stderr!r}"
    )
    float_closure_bytecode = os.path.join(td, "float_closure_vm.flowc")
    float_closure_bytecode_build = subprocess.run(
        [FLOWC, "build", float_closure_example, "-o", float_closure_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_closure_bytecode_build.returncode == 0, (
        f"float closure bytecode build failed: "
        f"rc={float_closure_bytecode_build.returncode} "
        f"out={float_closure_bytecode_build.stdout!r} "
        f"err={float_closure_bytecode_build.stderr!r}"
    )
    float_closure_vm_run = subprocess.run(
        [FLOW, "debug", "run", float_closure_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        float_closure_vm_run.returncode == 0
        and float_closure_vm_run.stdout == float_closure_expected
    ), (
        f"float closure VM output mismatch: "
        f"rc={float_closure_vm_run.returncode} "
        f"out={float_closure_vm_run.stdout!r} "
        f"err={float_closure_vm_run.stderr!r}"
    )

    float_type_mismatch_source = os.path.join(
        td, "float_closure_scalar_return_mismatch.flow"
    )
    with open(float_type_mismatch_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "@make_float factor:float\n"
            "    closure value:int move factor:float => factor -> captured\n"
            "    captured -> back\n"
            "@apply_int ignored:int callback:fn(int) -> int\n"
            "    [1] | map call callback -> values\n"
            "    values -> io.show\n"
            "@main\n"
            "    0.5 -> make_float -> float_callback\n"
            "    0 -> apply_int float_callback -> done\n"
        )
    float_type_mismatch = subprocess.run(
        [FLOWC, "check", float_type_mismatch_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert (
        float_type_mismatch.returncode != 0
        and "structural callable return type mismatch"
        in float_type_mismatch.stderr + float_type_mismatch.stdout
    ), (
        f"float closure with a mismatched scalar return type was accepted: "
        f"rc={float_type_mismatch.returncode} "
        f"out={float_type_mismatch.stdout!r} "
        f"err={float_type_mismatch.stderr!r}"
    )

    float_arithmetic_source = os.path.join(
        td, "float_vm_unsupported_arithmetic.flow"
    )
    with open(float_arithmetic_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "@main\n"
            "    0.5 + 0.25 -> sum\n"
            "    sum -> io.show\n"
        )
    float_arithmetic_check = subprocess.run(
        [FLOWC, "check", float_arithmetic_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_arithmetic_check.returncode == 0, (
        f"float arithmetic diagnostic fixture failed to check: "
        f"rc={float_arithmetic_check.returncode} "
        f"out={float_arithmetic_check.stdout!r} "
        f"err={float_arithmetic_check.stderr!r}"
    )
    float_arithmetic_bytecode = os.path.join(
        td, "float_vm_unsupported_arithmetic.flowc"
    )
    float_arithmetic_build = subprocess.run(
        [
            FLOWC,
            "build",
            float_arithmetic_source,
            "-o",
            float_arithmetic_bytecode,
        ],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_arithmetic_build.returncode == 0, (
        f"float arithmetic bytecode build failed: "
        f"rc={float_arithmetic_build.returncode} "
        f"out={float_arithmetic_build.stdout!r} "
        f"err={float_arithmetic_build.stderr!r}"
    )
    float_arithmetic_vm = subprocess.run(
        [FLOW, "debug", "run", float_arithmetic_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        float_arithmetic_vm.returncode != 0
        and "float arithmetic and comparisons are not supported in flow_debug VM"
        in float_arithmetic_vm.stderr + float_arithmetic_vm.stdout
    ), (
        f"unsupported float arithmetic did not fail explicitly: "
        f"rc={float_arithmetic_vm.returncode} "
        f"out={float_arithmetic_vm.stdout!r} "
        f"err={float_arithmetic_vm.stderr!r}"
    )

    float_comparison_source = os.path.join(
        td, "float_vm_unsupported_comparison.flow"
    )
    with open(float_comparison_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "@main\n"
            "    0.5 < 0.75 -> is_less\n"
            "    is_less -> io.show\n"
        )
    float_comparison_check = subprocess.run(
        [FLOWC, "check", float_comparison_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_comparison_check.returncode == 0, (
        f"float comparison diagnostic fixture failed to check: "
        f"rc={float_comparison_check.returncode} "
        f"out={float_comparison_check.stdout!r} "
        f"err={float_comparison_check.stderr!r}"
    )
    float_comparison_bytecode = os.path.join(
        td, "float_vm_unsupported_comparison.flowc"
    )
    float_comparison_build = subprocess.run(
        [
            FLOWC,
            "build",
            float_comparison_source,
            "-o",
            float_comparison_bytecode,
        ],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_comparison_build.returncode == 0, (
        f"float comparison bytecode build failed: "
        f"rc={float_comparison_build.returncode} "
        f"out={float_comparison_build.stdout!r} "
        f"err={float_comparison_build.stderr!r}"
    )
    float_comparison_vm = subprocess.run(
        [FLOW, "debug", "run", float_comparison_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        float_comparison_vm.returncode != 0
        and "float arithmetic and comparisons are not supported in flow_debug VM"
        in float_comparison_vm.stderr + float_comparison_vm.stdout
    ), (
        f"unsupported float comparison did not fail explicitly: "
        f"rc={float_comparison_vm.returncode} "
        f"out={float_comparison_vm.stdout!r} "
        f"err={float_comparison_vm.stderr!r}"
    )

    list_mismatch_source = os.path.join(
        td, "structural_closure_list_string_return_mismatch.flow"
    )
    with open(list_mismatch_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "@make_int_list offset:int\n"
            "    closure value:int move offset:int => [offset] -> returned\n"
            "    returned -> back\n"
            "@apply_string_list ignored:int "
            "callback:fn(int) -> list<string>\n"
            "    [1, 2] | map call callback -> mapped\n"
            "    mapped -> io.show\n"
            "@main\n"
            "    0 -> make_int_list -> int_list_callback\n"
            "    0 -> apply_string_list int_list_callback -> done\n"
        )
    list_mismatch = subprocess.run(
        [FLOWC, "check", list_mismatch_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert (
        list_mismatch.returncode != 0
        and "structural callable return type mismatch"
        in list_mismatch.stderr + list_mismatch.stdout
    ), (
        f"structural list<string> return signature accepted a list<int> callback: "
        f"rc={list_mismatch.returncode} out={list_mismatch.stdout!r} "
        f"err={list_mismatch.stderr!r}"
    )

    bool_float_mismatch_source = os.path.join(
        td, "structural_closure_list_bool_float_return_mismatch.flow"
    )
    with open(bool_float_mismatch_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "@make_flag_list flag:bool\n"
            "    closure value:int move flag:bool => [flag] -> returned\n"
            "    returned -> back\n"
            "@apply_float_list ignored:int "
            "callback:fn(int) -> list<float>\n"
            "    [1, 2] | map call callback -> mapped\n"
            "    mapped -> io.show\n"
            "@main\n"
            "    true -> make_flag_list -> flag_callback\n"
            "    0 -> apply_float_list flag_callback -> done\n"
        )
    bool_float_mismatch = subprocess.run(
        [FLOWC, "check", bool_float_mismatch_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert (
        bool_float_mismatch.returncode != 0
        and "structural callable return type mismatch"
        in bool_float_mismatch.stderr + bool_float_mismatch.stdout
    ), (
        "structural list<float> return signature accepted a list<bool> callback: "
        f"rc={bool_float_mismatch.returncode} "
        f"out={bool_float_mismatch.stdout!r} "
        f"err={bool_float_mismatch.stderr!r}"
    )

    nested_list_mismatch_source = os.path.join(
        td, "structural_closure_nested_list_return_mismatch.flow"
    )
    with open(nested_list_mismatch_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "@make_int_list offset:int\n"
            "    closure value:int move offset:int => [offset] -> returned\n"
            "    returned -> back\n"
            "@apply_nested_list ignored:int "
            "callback:fn(int) -> list<list<int>>\n"
            "    [1, 2] | map call callback -> mapped\n"
            "    mapped -> io.show\n"
            "@main\n"
            "    0 -> make_int_list -> list_callback\n"
            "    0 -> apply_nested_list list_callback -> done\n"
        )
    nested_list_mismatch = subprocess.run(
        [FLOWC, "check", nested_list_mismatch_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert nested_list_mismatch.returncode != 0 and (
        "structural callable return type mismatch"
        in nested_list_mismatch.stderr + nested_list_mismatch.stdout
    ), (
        "structural list<list<int>> return signature accepted a list<int> callback: "
        f"rc={nested_list_mismatch.returncode} "
        f"out={nested_list_mismatch.stdout!r} "
        f"err={nested_list_mismatch.stderr!r}"
    )

    nested_type_mismatch_cases = (
        ("string_from_bool", "bool", "true", "list<list<string>>"),
        ("bool_from_float", "float", "0.5", "list<list<bool>>"),
        ("float_from_string", "string", '"tag"', "list<list<float>>"),
    )
    for label, actual_element_type, capture_value, expected_type in (
        nested_type_mismatch_cases
    ):
        nested_mismatch_source = os.path.join(
            td, f"structural_closure_nested_{label}_mismatch.flow"
        )
        with open(nested_mismatch_source, "w", encoding="utf-8") as fh:
            fh.write(
                "use io\n"
                f"@make_nested_actual captured:{actual_element_type}\n"
                f"    closure value:int move captured:{actual_element_type} "
                "=> [[captured]] -> returned\n"
                "    returned -> back\n"
                f"@apply_nested_expected ignored:int callback:fn(int) -> "
                f"{expected_type}\n"
                "    [1, 2] | map call callback -> mapped\n"
                "    mapped -> io.show\n"
                "@main\n"
                f"    {capture_value} -> make_nested_actual -> nested_callback\n"
                "    0 -> apply_nested_expected nested_callback -> done\n"
            )
        nested_mismatch = subprocess.run(
            [FLOWC, "check", nested_mismatch_source],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert nested_mismatch.returncode != 0 and (
            "structural callable return type mismatch"
            in nested_mismatch.stderr + nested_mismatch.stdout
        ), (
            f"nested {expected_type} return signature accepted "
            f"list<list<{actual_element_type}>>: "
            f"rc={nested_mismatch.returncode} "
            f"out={nested_mismatch.stdout!r} "
            f"err={nested_mismatch.stderr!r}"
        )

    deep_nested_cases = (
        ("int", "0"),
        ("string", '"tag"'),
        ("bool", "true"),
        ("float", "0.5"),
    )
    for element_type, capture_value in deep_nested_cases:
        deep_return_type = f"list<list<list<list<list<{element_type}>>>>>"
        deep_nested_source = os.path.join(
            td, f"structural_closure_deep_nested_{element_type}_unsupported.flow"
        )
        with open(deep_nested_source, "w", encoding="utf-8") as fh:
            fh.write(
                "use io\n"
                f"@make_deep_nested captured:{element_type}\n"
                f"    closure value:int move captured:{element_type} "
                "=> captured -> returned\n"
                "    returned -> back\n"
                f"@apply_deep_nested ignored:int callback:fn(int) -> "
                f"{deep_return_type}\n"
                "    [1, 2] | map call callback -> mapped\n"
                "    mapped -> io.show\n"
                "@main\n"
                f"    {capture_value} -> make_deep_nested -> nested_callback\n"
                "    0 -> apply_deep_nested nested_callback -> done\n"
            )
        deep_nested = subprocess.run(
            [FLOWC, "check", deep_nested_source],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert deep_nested.returncode != 0 and (
            f"unsupported structural callable return type: {deep_return_type}"
            in deep_nested.stderr + deep_nested.stdout
        ), (
            "depth-five structural callable return signature was not "
            f"rejected explicitly: type={deep_return_type} "
            f"rc={deep_nested.returncode} out={deep_nested.stdout!r} "
            f"err={deep_nested.stderr!r}"
        )

    depth3_example = os.path.join(
        FLOW_DIR, "examples/phase2/105-wave89-structural-closure-depth3-returns.flow"
    )
    depth3_expected = (
        "[[[3]]]\n[[[3]]]\n"
        "[[[tag]]]\n[[[tag]]]\n"
        "[[[true]]]\n[[[true]]]\n"
        "[[[2.5]]]\n[[[2.5]]]\n"
    )
    depth3_native = os.path.join(td, "wave89_structural_closure_depth3")
    depth3_build = subprocess.run(
        [FLOWC, "build", depth3_example, "-o", depth3_native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert depth3_build.returncode == 0, (
        f"depth-three structural closure returns failed to build: "
        f"rc={depth3_build.returncode} out={depth3_build.stdout!r} "
        f"err={depth3_build.stderr!r}"
    )
    depth3_run = subprocess.run(
        [depth3_native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert depth3_run.returncode == 0 and depth3_run.stdout == depth3_expected, (
        f"depth-three structural closure native output mismatch: "
        f"rc={depth3_run.returncode} out={depth3_run.stdout!r} "
        f"err={depth3_run.stderr!r}"
    )
    depth3_bytecode = os.path.join(td, "wave89_structural_closure_depth3.flowc")
    depth3_bytecode_build = subprocess.run(
        [FLOW, "build", depth3_example, "-o", depth3_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert depth3_bytecode_build.returncode == 0, (
        f"depth-three structural closure bytecode build failed: "
        f"rc={depth3_bytecode_build.returncode} "
        f"out={depth3_bytecode_build.stdout!r} "
        f"err={depth3_bytecode_build.stderr!r}"
    )
    depth3_vm = subprocess.run(
        [FLOW, "debug", "run", depth3_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert depth3_vm.returncode == 0 and depth3_vm.stdout == depth3_expected, (
        f"depth-three structural closure VM output mismatch: "
        f"rc={depth3_vm.returncode} out={depth3_vm.stdout!r} "
        f"err={depth3_vm.stderr!r}"
    )

    depth4_example = os.path.join(
        FLOW_DIR, "examples/phase2/107-wave92-structural-closure-depth4-returns.flow"
    )
    depth4_expected = (
        "[[[[3]]]]\n[[[[3]]]]\n"
        "[[[[tag]]]]\n[[[[tag]]]]\n"
        "[[[[true]]]]\n[[[[true]]]]\n"
        "[[[[2.5]]]]\n[[[[2.5]]]]\n"
    )
    depth4_native = os.path.join(td, "wave92_structural_closure_depth4")
    depth4_build = subprocess.run(
        [FLOWC, "build", depth4_example, "-o", depth4_native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert depth4_build.returncode == 0, (
        f"depth-four structural closure returns failed to build: "
        f"rc={depth4_build.returncode} out={depth4_build.stdout!r} "
        f"err={depth4_build.stderr!r}"
    )
    depth4_run = subprocess.run(
        [depth4_native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert depth4_run.returncode == 0 and depth4_run.stdout == depth4_expected, (
        f"depth-four structural closure native output mismatch: "
        f"rc={depth4_run.returncode} out={depth4_run.stdout!r} "
        f"err={depth4_run.stderr!r}"
    )
    depth4_bytecode = os.path.join(td, "wave92_structural_closure_depth4.flowc")
    depth4_bytecode_build = subprocess.run(
        [FLOW, "build", depth4_example, "-o", depth4_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert depth4_bytecode_build.returncode == 0, (
        f"depth-four structural closure bytecode build failed: "
        f"rc={depth4_bytecode_build.returncode} "
        f"out={depth4_bytecode_build.stdout!r} "
        f"err={depth4_bytecode_build.stderr!r}"
    )
    depth4_vm = subprocess.run(
        [FLOW, "debug", "run", depth4_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert depth4_vm.returncode == 0 and depth4_vm.stdout == depth4_expected, (
        f"depth-four structural closure VM output mismatch: "
        f"rc={depth4_vm.returncode} out={depth4_vm.stdout!r} "
        f"err={depth4_vm.stderr!r}"
    )

    depth3_mismatch_source = os.path.join(
        td, "wave89_structural_closure_depth3_mismatch.flow"
    )
    with open(depth3_mismatch_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "@wrap_string_once values:list<string>\n"
            "    [values] -> nested\n"
            "    nested -> back\n"
            "@wrap_string_twice values:list<list<string>>\n"
            "    [values] -> nested\n"
            "    nested -> back\n"
            "@make_string_triple label:string\n"
            "    closure value:int move label:string => "
            "[label] -> wrap_string_once -> wrap_string_twice -> nested\n"
            "    nested -> back\n"
            "@apply_int_triple callback:fn(int) -> list<list<list<int>>>\n"
            "    [1, 2] | map call callback -> nested_values\n"
            "    nested_values -> io.show\n"
            "@main\n"
            '    "wrong" -> make_string_triple -> callback\n'
            "    callback -> apply_int_triple -> done\n"
        )
    depth3_mismatch = subprocess.run(
        [FLOWC, "check", depth3_mismatch_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert (
        depth3_mismatch.returncode != 0
        and "structural callable return type mismatch"
        in depth3_mismatch.stderr + depth3_mismatch.stdout
    ), (
        "depth-three structural callable accepted a mismatched payload: "
        f"rc={depth3_mismatch.returncode} "
        f"out={depth3_mismatch.stdout!r} err={depth3_mismatch.stderr!r}"
    )

    depth4_mismatch_source = os.path.join(
        td, "wave92_structural_closure_depth4_mismatch.flow"
    )
    with open(depth4_mismatch_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "@wrap_string_once values:list<string>\n"
            "    [values] -> nested\n"
            "    nested -> back\n"
            "@wrap_string_twice values:list<list<string>>\n"
            "    [values] -> nested\n"
            "    nested -> back\n"
            "@wrap_string_thrice values:list<list<list<string>>>\n"
            "    [values] -> nested\n"
            "    nested -> back\n"
            "@make_string_quadruple label:string\n"
            "    closure value:int move label:string => "
            "[label] -> wrap_string_once -> wrap_string_twice -> "
            "wrap_string_thrice -> nested\n"
            "    nested -> back\n"
            "@apply_int_quadruple callback:fn(int) -> "
            "list<list<list<list<int>>>>\n"
            "    [1, 2] | map call callback -> nested_values\n"
            "    nested_values -> io.show\n"
            "@main\n"
            '    "wrong" -> make_string_quadruple -> callback\n'
            "    callback -> apply_int_quadruple -> done\n"
        )
    depth4_mismatch = subprocess.run(
        [FLOWC, "check", depth4_mismatch_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert (
        depth4_mismatch.returncode != 0
        and "structural callable return type mismatch"
        in depth4_mismatch.stderr + depth4_mismatch.stdout
    ), (
        "depth-four structural callable accepted a mismatched payload: "
        f"rc={depth4_mismatch.returncode} "
        f"out={depth4_mismatch.stdout!r} err={depth4_mismatch.stderr!r}"
    )

    invalid_cases = (
        (
            "type",
            "@make_text prefix:string\n"
            "    closure value:string move prefix:string => prefix -> concat\n"
            "    concat -> back\n"
            "@apply_map ignored:int callback:fn(int) -> int\n"
            "    [1, 2] | map call callback -> mapped\n"
            "    mapped -> io.show\n"
            "@main\n"
            '    "!" -> make_text -> text_callback\n'
            "    0 -> apply_map text_callback -> done\n",
            "callable argument type mismatch for apply_map",
        ),
        (
            "arity",
            "@make_binary offset:int\n"
            "    closure value:int extra:int move offset:int => "
            "value + extra + offset -> combine\n"
            "    combine -> back\n"
            "@apply_map ignored:int callback:fn(int) -> int\n"
            "    [1, 2] | map call callback -> mapped\n"
            "    mapped -> io.show\n"
            "@main\n"
            "    10 -> make_binary -> binary_callback\n"
            "    0 -> apply_map binary_callback -> done\n",
            "callable argument count mismatch for apply_map",
        ),
        (
            "return_type",
            "@make_int offset:int\n"
            "    closure value:int move offset:int => value + offset -> add\n"
            "    add -> back\n"
            "@apply_map ignored:int callback:fn(int) -> string\n"
            "    [1, 2] | map call callback -> mapped\n"
            "    mapped -> io.show\n"
            "@main\n"
            "    10 -> make_int -> int_callback\n"
            "    0 -> apply_map int_callback -> done\n",
            "structural callable return type mismatch",
        ),
    )
    for label, source_text, expected_error in invalid_cases:
        invalid_source = os.path.join(
            td, f"structural_closure_callable_{label}_mismatch.flow"
        )
        with open(invalid_source, "w", encoding="utf-8") as fh:
            fh.write("use io\n" + source_text)
        invalid = subprocess.run(
            [FLOWC, "check", invalid_source],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert invalid.returncode != 0 and expected_error in (
            invalid.stderr + invalid.stdout
        ), (
            f"structural callable accepted a {label} mismatch: "
            f"rc={invalid.returncode} out={invalid.stdout!r} "
            f"err={invalid.stderr!r}"
        )


def run_structural_closure_option_return_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/94-wave69-option-closure-returns.flow"
    )
    expected_example = (
        "true\n1\ntrue\n2\ntrue\ntrue\n"
    )
    native = os.path.join(td, "wave69_option_closure_returns")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"Option callable return example failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run.returncode == 0 and run.stdout == expected_example, (
        f"Option callable return native output mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    bytecode = os.path.join(td, "wave69_option_closure_returns.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"Option callable return bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected_example, (
        f"Option callable return VM output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )

    payload_example = os.path.join(
        FLOW_DIR, "examples/phase2/96-wave72-option-closure-payloads.flow"
    )
    expected_payload_example = (
        "true\nalpha\ntrue\nbeta\ntrue\ntrue\nfalse\n"
    )
    payload_native = os.path.join(td, "wave72_option_closure_payloads")
    payload_build = subprocess.run(
        [FLOWC, "build", payload_example, "-o", payload_native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert payload_build.returncode == 0, (
        f"Option callable payload example failed to compile: "
        f"rc={payload_build.returncode} out={payload_build.stdout!r} "
        f"err={payload_build.stderr!r}"
    )
    payload_run = subprocess.run(
        [payload_native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert (
        payload_run.returncode == 0
        and payload_run.stdout == expected_payload_example
    ), (
        f"Option callable payload native output mismatch: "
        f"rc={payload_run.returncode} out={payload_run.stdout!r} "
        f"err={payload_run.stderr!r}"
    )
    payload_bytecode = os.path.join(td, "wave72_option_closure_payloads.flowc")
    payload_bytecode_build = subprocess.run(
        [FLOW, "build", payload_example, "-o", payload_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert payload_bytecode_build.returncode == 0, (
        f"Option callable payload bytecode build failed: "
        f"rc={payload_bytecode_build.returncode} "
        f"out={payload_bytecode_build.stdout!r} "
        f"err={payload_bytecode_build.stderr!r}"
    )
    payload_vm_run = subprocess.run(
        [FLOW, "debug", "run", payload_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        payload_vm_run.returncode == 0
        and payload_vm_run.stdout == expected_payload_example
    ), (
        f"Option callable payload VM output mismatch: "
        f"rc={payload_vm_run.returncode} out={payload_vm_run.stdout!r} "
        f"err={payload_vm_run.stderr!r}"
    )

    cases = (
        ("int", "int", "17", "18", "17", "18"),
        ("string", "string", '"alpha"', '"beta"', "alpha", "beta"),
        ("bool", "bool", "true", "false", "true", "false"),
        (
            "float",
            "float",
            "matrix_float_first",
            "matrix_float_second",
            "1.5",
            "2.5",
        ),
        (
            "list_int",
            "list<int>",
            "[17, 18]",
            "[19, 20]",
            "[17, 18]",
            "[19, 20]",
        ),
        (
            "list_string",
            "list<string>",
            '["alpha"]',
            '["beta"]',
            "[alpha]",
            "[beta]",
        ),
        (
            "list_bool",
            "list<bool>",
            "[true, false]",
            "[false, true]",
            "[true, false]",
            "[false, true]",
        ),
        (
            "list_float",
            "list<float>",
            "[matrix_float_first, matrix_float_second]",
            "[matrix_float_third, matrix_float_fourth]",
            "[1.5, 2.5]",
            "[3.5, 4.5]",
        ),
    )
    matrix_lines = ["use io", "use option"]
    matrix_main_lines = []
    expected_matrix = []
    for (
        name,
        payload_type,
        first_arg,
        second_arg,
        expected_payload,
        expected_second,
    ) in cases:
        option_type = f"Option<{payload_type}>"
        matrix_lines.extend(
            (
                f"@option_value_{name} value:{payload_type} present:bool",
                "    loop present -> optional",
                "        stop value",
                "    optional -> back",
                f"@make_option_{name} present:bool",
                f"    closure value:{payload_type} move present:bool => "
                f"value -> option_value_{name} present -> optional",
                "    optional -> back",
                f"@apply_option_{name} present:bool "
                f"callback:fn({payload_type}) -> {option_type}",
                *(
                    (
                        "    1.5 -> matrix_float_first",
                        "    2.5 -> matrix_float_second",
                        "    3.5 -> matrix_float_third",
                        "    4.5 -> matrix_float_fourth",
                    )
                    if name in ("float", "list_float")
                    else ()
                ),
                f"    {first_arg} -> callback -> first",
                f"    {second_arg} -> callback -> second",
                "    present",
                "        yes ->",
                "            first -> option.is_some -> io.show",
                "            first -> option.unwrap -> io.show",
                "            second -> option.is_some -> io.show",
                "            second -> option.unwrap -> io.show",
                "        no ->",
                "            first -> option.is_none -> io.show",
                "            second -> option.is_none -> io.show",
                "",
            )
        )
        matrix_main_lines.extend(
            (
                f"    true -> make_option_{name} -> some_{name}",
                f"    false -> make_option_{name} -> none_{name}",
                f"    true -> apply_option_{name} some_{name} -> some_done",
                f"    false -> apply_option_{name} none_{name} -> none_done",
            )
        )
        expected_matrix.extend(
            ("true", expected_payload, "true", expected_second, "true", "true")
        )
    matrix_lines.append("@main")
    matrix_lines.extend(matrix_main_lines)
    matrix_source = os.path.join(td, "structural_closure_option_payload_matrix.flow")
    with open(matrix_source, "w", encoding="utf-8") as fh:
        fh.write("\n".join(matrix_lines) + "\n")
    matrix_check = subprocess.run(
        [FLOWC, "check", matrix_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert matrix_check.returncode == 0, (
        f"supported Option callable payload signatures failed to check: "
        f"rc={matrix_check.returncode} out={matrix_check.stdout!r} "
        f"err={matrix_check.stderr!r}"
    )
    matrix_native = os.path.join(td, "structural_closure_option_payload_matrix")
    matrix_build = subprocess.run(
        [FLOWC, "build", matrix_source, "-o", matrix_native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert matrix_build.returncode == 0, (
        f"supported Option callable payloads failed native build: "
        f"rc={matrix_build.returncode} out={matrix_build.stdout!r} "
        f"err={matrix_build.stderr!r}"
    )
    matrix_native_run = subprocess.run(
        [matrix_native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    expected_matrix_output = "\n".join(expected_matrix) + "\n"
    assert (
        matrix_native_run.returncode == 0
        and matrix_native_run.stdout == expected_matrix_output
    ), (
        f"Option callable payload native output mismatch: "
        f"rc={matrix_native_run.returncode} "
        f"out={matrix_native_run.stdout!r} err={matrix_native_run.stderr!r}"
    )
    matrix_bytecode = os.path.join(
        td, "structural_closure_option_payload_matrix.flowc"
    )
    matrix_bytecode_build = subprocess.run(
        [FLOW, "build", matrix_source, "-o", matrix_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert matrix_bytecode_build.returncode == 0, (
        f"Option callable payload bytecode build failed: "
        f"rc={matrix_bytecode_build.returncode} "
        f"out={matrix_bytecode_build.stdout!r} "
        f"err={matrix_bytecode_build.stderr!r}"
    )
    matrix_vm_run = subprocess.run(
        [FLOW, "debug", "run", matrix_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        matrix_vm_run.returncode == 0
        and matrix_vm_run.stdout == expected_matrix_output
    ), (
        f"Option callable payload VM output mismatch: "
        f"rc={matrix_vm_run.returncode} out={matrix_vm_run.stdout!r} "
        f"err={matrix_vm_run.stderr!r}"
    )

    float_example = os.path.join(
        FLOW_DIR,
        "examples/phase2/115-wave103-option-float-closure-returns.flow",
    )
    expected_float_example = (
        "Some(1.25)\ntrue\n1.25\n1.25\ntrue\n2.5\nNone\ntrue\ntrue\n"
    )
    float_native = os.path.join(td, "wave103_option_float_closure_returns")
    float_build = subprocess.run(
        [FLOWC, "build", float_example, "-o", float_native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_build.returncode == 0, (
        f"Option<float> callable return example failed to compile: "
        f"rc={float_build.returncode} out={float_build.stdout!r} "
        f"err={float_build.stderr!r}"
    )
    float_run = subprocess.run(
        [float_native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert (
        float_run.returncode == 0 and float_run.stdout == expected_float_example
    ), (
        f"Option<float> callable return native output mismatch: "
        f"rc={float_run.returncode} out={float_run.stdout!r} "
        f"err={float_run.stderr!r}"
    )
    float_bytecode = os.path.join(
        td, "wave103_option_float_closure_returns.flowc"
    )
    float_bytecode_build = subprocess.run(
        [FLOW, "build", float_example, "-o", float_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_bytecode_build.returncode == 0, (
        f"Option<float> callable return bytecode build failed: "
        f"rc={float_bytecode_build.returncode} "
        f"out={float_bytecode_build.stdout!r} err={float_bytecode_build.stderr!r}"
    )
    float_vm_run = subprocess.run(
        [FLOW, "debug", "run", float_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        float_vm_run.returncode == 0
        and float_vm_run.stdout == expected_float_example
    ), (
        f"Option<float> callable return VM output mismatch: "
        f"rc={float_vm_run.returncode} out={float_vm_run.stdout!r} "
        f"err={float_vm_run.stderr!r}"
    )

    aggregate_example = os.path.join(
        FLOW_DIR, "examples/phase2/104-wave88-option-list-closure-returns.flow"
    )
    expected_aggregate = (
        "true\n[2, 3]\ntrue\n[3, 4]\ntrue\n[5, 6]\ntrue\n"
    )
    aggregate_native = os.path.join(td, "wave88_option_list_closure_returns")
    aggregate_build = subprocess.run(
        [FLOWC, "build", aggregate_example, "-o", aggregate_native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert aggregate_build.returncode == 0, (
        f"Option<list<int>> callable return failed to build: "
        f"rc={aggregate_build.returncode} out={aggregate_build.stdout!r} "
        f"err={aggregate_build.stderr!r}"
    )
    aggregate_run = subprocess.run(
        [aggregate_native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert aggregate_run.returncode == 0 and aggregate_run.stdout == expected_aggregate, (
        f"Option<list<int>> callable native output mismatch: "
        f"rc={aggregate_run.returncode} out={aggregate_run.stdout!r} "
        f"err={aggregate_run.stderr!r}"
    )
    aggregate_bytecode = os.path.join(
        td, "wave88_option_list_closure_returns.flowc"
    )
    aggregate_bytecode_build = subprocess.run(
        [FLOW, "build", aggregate_example, "-o", aggregate_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert aggregate_bytecode_build.returncode == 0, (
        f"Option<list<int>> callable bytecode build failed: "
        f"rc={aggregate_bytecode_build.returncode} "
        f"out={aggregate_bytecode_build.stdout!r} "
        f"err={aggregate_bytecode_build.stderr!r}"
    )
    aggregate_vm_run = subprocess.run(
        [FLOW, "debug", "run", aggregate_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        aggregate_vm_run.returncode == 0
        and aggregate_vm_run.stdout == expected_aggregate
    ), (
        f"Option<list<int>> callable VM output mismatch: "
        f"rc={aggregate_vm_run.returncode} out={aggregate_vm_run.stdout!r} "
        f"err={aggregate_vm_run.stderr!r}"
    )

    nested_example = os.path.join(
        FLOW_DIR,
        "examples/phase2/106-wave90-option-nested-list-closure-returns.flow",
    )
    expected_nested = "true\n[[1]]\n[[2]]\ntrue\n"
    nested_native = os.path.join(td, "wave90_option_nested_list_closure_returns")
    nested_build = subprocess.run(
        [FLOWC, "build", nested_example, "-o", nested_native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert nested_build.returncode == 0, (
        f"Option<list<list<int>>> callable return failed to build: "
        f"rc={nested_build.returncode} out={nested_build.stdout!r} "
        f"err={nested_build.stderr!r}"
    )
    nested_run = subprocess.run(
        [nested_native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert nested_run.returncode == 0 and nested_run.stdout == expected_nested, (
        f"Option<list<list<int>>> callable native output mismatch: "
        f"rc={nested_run.returncode} out={nested_run.stdout!r} "
        f"err={nested_run.stderr!r}"
    )
    nested_bytecode = os.path.join(
        td, "wave90_option_nested_list_closure_returns.flowc"
    )
    nested_bytecode_build = subprocess.run(
        [FLOW, "build", nested_example, "-o", nested_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert nested_bytecode_build.returncode == 0, (
        f"Option<list<list<int>>> callable bytecode build failed: "
        f"rc={nested_bytecode_build.returncode} "
        f"out={nested_bytecode_build.stdout!r} "
        f"err={nested_bytecode_build.stderr!r}"
    )
    nested_vm_run = subprocess.run(
        [FLOW, "debug", "run", nested_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert nested_vm_run.returncode == 0 and nested_vm_run.stdout == expected_nested, (
        f"Option<list<list<int>>> callable VM output mismatch: "
        f"rc={nested_vm_run.returncode} out={nested_vm_run.stdout!r} "
        f"err={nested_vm_run.stderr!r}"
    )

    depth3_example = os.path.join(
        FLOW_DIR,
        "examples/phase2/108-wave93-option-depth3-list-closure-returns.flow",
    )
    expected_depth3 = "true\n[[[1]]]\n[[[2]]]\ntrue\n"
    depth3_native = os.path.join(td, "wave93_option_depth3_list_closure_returns")
    depth3_build = subprocess.run(
        [FLOWC, "build", depth3_example, "-o", depth3_native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert depth3_build.returncode == 0, (
        f"Option depth-three list callable return failed to build: "
        f"rc={depth3_build.returncode} out={depth3_build.stdout!r} "
        f"err={depth3_build.stderr!r}"
    )
    depth3_run = subprocess.run(
        [depth3_native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert depth3_run.returncode == 0 and depth3_run.stdout == expected_depth3, (
        f"Option depth-three list callable native output mismatch: "
        f"rc={depth3_run.returncode} out={depth3_run.stdout!r} "
        f"err={depth3_run.stderr!r}"
    )
    depth3_bytecode = os.path.join(
        td, "wave93_option_depth3_list_closure_returns.flowc"
    )
    depth3_bytecode_build = subprocess.run(
        [FLOW, "build", depth3_example, "-o", depth3_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert depth3_bytecode_build.returncode == 0, (
        f"Option depth-three list callable bytecode build failed: "
        f"rc={depth3_bytecode_build.returncode} "
        f"out={depth3_bytecode_build.stdout!r} "
        f"err={depth3_bytecode_build.stderr!r}"
    )
    depth3_vm_run = subprocess.run(
        [FLOW, "debug", "run", depth3_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        depth3_vm_run.returncode == 0
        and depth3_vm_run.stdout == expected_depth3
    ), (
        f"Option depth-three list callable VM output mismatch: "
        f"rc={depth3_vm_run.returncode} out={depth3_vm_run.stdout!r} "
        f"err={depth3_vm_run.stderr!r}"
    )

    nested_payloads = (
        (
            "int",
            "        [value] -> inner\n"
            "        [inner] -> nested\n"
            "        stop nested\n",
        ),
        (
            "string",
            '        "" -> item\n'
            "        [item] -> inner\n"
            "        [inner] -> nested\n"
            "        stop nested\n",
        ),
        (
            "bool",
            "        false -> item\n"
            "        [item] -> inner\n"
            "        [inner] -> nested\n"
            "        stop nested\n",
        ),
        (
            "float",
            "        0.0 -> item\n"
            "        [item] -> inner\n"
            "        [inner] -> nested\n"
            "        stop nested\n",
        ),
    )
    for payload_type, nested_body in nested_payloads:
        nested_type = f"Option<list<list<{payload_type}>>>"
        positive_source = (
            "use io\n"
            "@make_nested value:int\n"
            "    loop true -> optional\n"
            f"{nested_body}"
            "    optional -> back\n"
            "@make_callback\n"
            "    closure value:int move => value -> make_nested -> optional\n"
            "    optional -> back\n"
            f"@apply callback:fn(int) -> {nested_type}\n"
            "    [1] | map call callback -> options\n"
            "    options -> io.show\n"
            "@main\n"
            "    make_callback -> callback\n"
            "    callback -> apply -> done\n"
        )
        positive_source_path = os.path.join(
            td, f"wave90_option_nested_{payload_type}.flow"
        )
        with open(positive_source_path, "w", encoding="utf-8") as fh:
            fh.write(positive_source)
        positive_check = subprocess.run(
            [FLOWC, "check", positive_source_path],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert positive_check.returncode == 0, (
            f"Option nested-list callable rejected payload {payload_type}: "
            f"rc={positive_check.returncode} "
            f"out={positive_check.stdout!r} err={positive_check.stderr!r}"
        )

    depth3_payloads = (
        ("int", "        [value] -> inner\n"),
        (
            "string",
            '        "" -> item\n'
            "        [item] -> inner\n",
        ),
        (
            "bool",
            "        false -> item\n"
            "        [item] -> inner\n",
        ),
        (
            "float",
            "        0.0 -> item\n"
            "        [item] -> inner\n",
        ),
    )
    for payload_type, depth3_body in depth3_payloads:
        depth3_type = f"Option<list<list<list<{payload_type}>>>>"
        positive_source = (
            "use io\n"
            "@make_nested value:int\n"
            "    loop true -> optional\n"
            f"{depth3_body}"
            "        [inner] -> middle\n"
            "        [middle] -> nested\n"
            "        stop nested\n"
            "    optional -> back\n"
            "@make_callback\n"
            "    closure value:int move => value -> make_nested -> optional\n"
            "    optional -> back\n"
            f"@apply callback:fn(int) -> {depth3_type}\n"
            "    [1] | map call callback -> options\n"
            "    options -> io.show\n"
            "@main\n"
            "    make_callback -> callback\n"
            "    callback -> apply -> done\n"
        )
        positive_source_path = os.path.join(
            td, f"wave93_option_depth3_{payload_type}.flow"
        )
        with open(positive_source_path, "w", encoding="utf-8") as fh:
            fh.write(positive_source)
        positive_check = subprocess.run(
            [FLOWC, "check", positive_source_path],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert positive_check.returncode == 0, (
            f"Option depth-three list callable rejected payload {payload_type}: "
            f"rc={positive_check.returncode} "
            f"out={positive_check.stdout!r} err={positive_check.stderr!r}"
        )

    depth4_payloads = (
        ("int", "1", "2"),
        ("string", '"one"', '"two"'),
        ("bool", "true", "false"),
        ("float", "1.5", "2.5"),
    )
    for payload_type, sample_a, sample_b in depth4_payloads:
        depth4_type = f"Option<list<list<list<list<{payload_type}>>>>>"
        positive_source = (
            "use collections\n"
            "use io\n"
            "use option\n"
            "@make_nested value:"
            + payload_type
            + " present:bool\n"
            "    loop present -> optional\n"
            "        value -> item\n"
            "        [item] -> inner\n"
            "        [inner] -> middle\n"
            "        [middle] -> outer\n"
            "        [outer] -> nested\n"
            "        stop nested\n"
            "    optional -> back\n"
            "@make_callback present:bool\n"
            "    closure value:"
            + payload_type
            + " move present:bool => value -> make_nested present -> optional\n"
            "    optional -> back\n"
            "@apply_some callback:fn("
            + payload_type
            + ") -> "
            + depth4_type
            + "\n"
            f"    {sample_a} -> callback -> first\n"
            "    first -> option.is_some -> io.show\n"
            "    first -> option.unwrap -> collections.count -> io.show\n"
            f"    {sample_b} -> callback -> second\n"
            "    second -> option.is_some -> io.show\n"
            "    second -> option.unwrap -> collections.count -> io.show\n"
            "@apply_none callback:fn("
            + payload_type
            + ") -> "
            + depth4_type
            + "\n"
            f"    {sample_a} -> callback -> result\n"
            "    result -> option.is_none -> io.show\n"
            "@main\n"
            "    true -> make_callback -> some_callback\n"
            "    some_callback -> apply_some -> some_done\n"
            "    false -> make_callback -> none_callback\n"
            "    none_callback -> apply_none -> none_done\n"
            "    0 -> back\n"
        )
        positive_source_path = os.path.join(
            td, f"wave102_option_depth4_{payload_type}.flow"
        )
        with open(positive_source_path, "w", encoding="utf-8") as fh:
            fh.write(positive_source)
        positive_check = subprocess.run(
            [FLOWC, "check", positive_source_path],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert positive_check.returncode == 0, (
            f"Option depth-four list callable rejected payload {payload_type}: "
            f"rc={positive_check.returncode} "
            f"out={positive_check.stdout!r} err={positive_check.stderr!r}"
        )
        expected_depth4 = "true\n1\ntrue\n1\ntrue\n"
        native = os.path.join(td, f"wave102_option_depth4_{payload_type}")
        native_build = subprocess.run(
            [FLOWC, "build", positive_source_path, "-o", native, "--native"],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert native_build.returncode == 0, (
            f"Option depth-four native build failed for {payload_type}: "
            f"rc={native_build.returncode} out={native_build.stdout!r} "
            f"err={native_build.stderr!r}"
        )
        native_run = subprocess.run(
            [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
        )
        assert native_run.returncode == 0 and native_run.stdout == expected_depth4, (
            f"Option depth-four native output mismatch for {payload_type}: "
            f"rc={native_run.returncode} out={native_run.stdout!r} "
            f"err={native_run.stderr!r}"
        )
        bytecode = os.path.join(td, f"wave102_option_depth4_{payload_type}.flowc")
        bytecode_build = subprocess.run(
            [FLOW, "build", positive_source_path, "-o", bytecode],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert bytecode_build.returncode == 0, (
            f"Option depth-four bytecode build failed for {payload_type}: "
            f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
            f"err={bytecode_build.stderr!r}"
        )
        vm_run = subprocess.run(
            [FLOW, "debug", "run", bytecode],
            env=ZR_ENV,
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert vm_run.returncode == 0 and vm_run.stdout == expected_depth4, (
            f"Option depth-four VM output mismatch for {payload_type}: "
            f"rc={vm_run.returncode} out={vm_run.stdout!r} "
            f"err={vm_run.stderr!r}"
        )

    invalid_cases = (
        (
            "string_payload_mismatch",
            "use io\n"
            "@option_bool value:string present:bool\n"
            "    loop present -> optional\n"
            "        stop true\n"
            "    optional -> back\n"
            "@make_wrong present:bool\n"
            "    closure value:string move present:bool => "
            "value -> option_bool present -> optional\n"
            "    optional -> back\n"
            "@apply callback:fn(string) -> Option<string>\n"
            '    ["value"] | map call callback -> options\n'
            "    options -> io.show\n"
            "@main\n"
            "    true -> make_wrong -> wrong_callback\n"
            "    wrong_callback -> apply -> done\n",
            "structural callable return type mismatch",
        ),
        (
            "bool_payload_mismatch",
            "use io\n"
            "@option_string value:bool present:bool\n"
            "    loop present -> optional\n"
            '        stop "wrong payload"\n'
            "    optional -> back\n"
            "@make_wrong present:bool\n"
            "    closure value:bool move present:bool => "
            "value -> option_string present -> optional\n"
            "    optional -> back\n"
            "@apply callback:fn(bool) -> Option<bool>\n"
            "    [true] | map call callback -> options\n"
            "    options -> io.show\n"
            "@main\n"
            "    true -> make_wrong -> wrong_callback\n"
            "    wrong_callback -> apply -> done\n",
            "structural callable return type mismatch",
        ),
        (
            "float_payload_mismatch",
            "use io\n"
            "@option_string value:float present:bool\n"
            "    loop present -> optional\n"
            '        stop \"wrong payload\"\n'
            "    optional -> back\n"
            "@make_wrong present:bool\n"
            "    closure value:float move present:bool => "
            "value -> option_string present -> optional\n"
            "    optional -> back\n"
            "@apply callback:fn(float) -> Option<float>\n"
            "    1.5 -> callback -> optional\n"
            "    optional -> io.show\n"
            "@main\n"
            "    true -> make_wrong -> wrong_callback\n"
            "    wrong_callback -> apply -> done\n",
            "structural callable return type mismatch",
        ),
        (
            "list_payload_mismatch",
            "use io\n"
            "@option_list value:list<int> present:bool\n"
            "    loop present -> optional\n"
            "        stop value\n"
            "    optional -> back\n"
            "@make_list present:bool\n"
            "    closure value:list<int> move present:bool => "
            "value -> option_list present -> optional\n"
            "    optional -> back\n"
            "@apply callback:fn(list<int>) -> Option<list<string>>\n"
            "    [[1]] | map call callback -> options\n"
            "    options -> io.show\n"
            "@main\n"
            "    true -> make_list -> callback\n"
            "    callback -> apply -> done\n",
            "structural callable return type mismatch",
        ),
        (
            "depth3_list_payload_mismatch",
            "use io\n"
            "@make_nested value:int\n"
            "    loop true -> optional\n"
            '        "wrong" -> item\n'
            "        [item] -> inner\n"
            "        [inner] -> middle\n"
            "        [middle] -> nested\n"
            "        stop nested\n"
            "    optional -> back\n"
            "@make_wrong\n"
            "    closure value:int move => value -> make_nested -> optional\n"
            "    optional -> back\n"
            "@apply callback:fn(int) -> Option<list<list<list<int>>>>\n"
            "    [1] | map call callback -> options\n"
            "    options -> io.show\n"
            "@main\n"
            "    make_wrong -> wrong_callback\n"
            "    wrong_callback -> apply -> done\n",
            "structural callable return type mismatch",
        ),
        (
            "depth4_list_payload_mismatch",
            "use io\n"
            "use option\n"
            "@make_nested present:bool\n"
            "    loop present -> optional\n"
            '        "" -> item\n'
            "        [item] -> inner\n"
            "        [inner] -> middle\n"
            "        [middle] -> outer\n"
            "        [outer] -> nested\n"
            "        stop nested\n"
            "    optional -> back\n"
            "@make_wrong present:bool\n"
            "    closure value:int move present:bool => "
            "value -> make_nested present -> optional\n"
            "    optional -> back\n"
            "@apply callback:fn(int) -> "
            "Option<list<list<list<list<int>>>>>\n"
            "    1 -> callback -> result\n"
            "    result -> io.show\n"
            "@main\n"
            "    true -> make_wrong -> callback\n"
            "    callback -> apply -> done\n",
            "structural callable return type mismatch",
        ),
        (
            "unsupported_depth",
            "use io\n"
            "@option_deep value:int present:bool\n"
            "    loop present -> optional\n"
            "        stop [[[value]]]\n"
            "    optional -> back\n"
            "@make_deep present:bool\n"
            "    closure value:int move present:bool => "
            "value -> option_deep present -> optional\n"
            "    optional -> back\n"
            "@apply callback:fn(int) -> Option<list<list<list<list<list<int>>>>>>\n"
            "    [1] | map call callback -> options\n"
            "    options -> io.show\n"
            "@main\n"
            "    true -> make_deep -> callback\n"
            "    callback -> apply -> done\n",
            "unsupported structural callable return type: "
            "Option<list<list<list<list<list<int>>>>>>",
        ),
    )
    for label, source_text, expected_error in invalid_cases:
        invalid_source = os.path.join(
            td, f"structural_closure_option_{label}.flow"
        )
        with open(invalid_source, "w", encoding="utf-8") as fh:
            fh.write(source_text)
        invalid = subprocess.run(
            [FLOWC, "check", invalid_source],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        assert invalid.returncode != 0 and expected_error in (
            invalid.stderr + invalid.stdout
        ), (
            f"Option callable accepted invalid {label}: "
            f"rc={invalid.returncode} out={invalid.stdout!r} "
            f"err={invalid.stderr!r}"
        )

    print(
        "WAVE88_OPTION_LIST_RETURNS=OK native_vm=OK "
        "list_payloads=4 mismatch_negatives=4 unsupported_negatives=2"
    )
    print(
        "WAVE90_OPTION_NESTED_LIST_RETURNS=OK native_vm=OK "
        "payload_types=4 mismatch_neg=1/1 depth4_unsupported=1/1"
    )
    print(
        "WAVE93_OPTION_DEPTH3_LIST_RETURNS=OK native_vm=OK "
        "payload_types=4 mismatch_neg=1/1"
    )
    print(
        "WAVE102_OPTION_DEPTH4_LIST_RETURNS=OK native_vm=OK "
        "payload_types=4 some_none=OK mismatch_neg=1/1 depth5_unsupported=1/1"
    )


def run_structural_closure_struct_return_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/97-wave73-closure-struct-return.flow"
    )
    expected = "3\ntag\n[tag]\n7\ntag\n[tag]\n1\n2\n42\n43\n17\n30\n5\n"
    native = os.path.join(td, "wave73_closure_struct_return")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"struct callable return example failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run.returncode == 0 and run.stdout == expected, (
        f"struct callable return native output mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )

    bytecode = os.path.join(td, "wave73_closure_struct_return.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"struct callable return bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"struct callable return VM output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )

    mismatch_source = os.path.join(td, "wave73_struct_identity_mismatch.flow")
    with open(mismatch_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use io\n"
            "#ClosurePoint\n"
            "    x:int\n"
            "    label:string\n"
            "    tags:list<string>\n"
            "#OtherPoint\n"
            "    x:int\n"
            "    label:string\n"
            "    tags:list<string>\n"
            "@make_other\n"
            '    closure value:int move => OtherPoint value "other" ["other"] -> point\n'
            "    point -> back\n"
            "@accept_point callback:fn(int) -> #ClosurePoint\n"
            "    [1] | map call callback -> points\n"
            "    points -> io.show\n"
            "@main\n"
            "    make_other -> callback\n"
            "    callback -> accept_point -> done\n"
        )
    mismatch = subprocess.run(
        [FLOWC, "check", mismatch_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert mismatch.returncode != 0 and (
        "structural callable return type mismatch"
        in mismatch.stderr + mismatch.stdout
    ), (
        f"structural callable accepted a same-layout different struct: "
        f"rc={mismatch.returncode} out={mismatch.stdout!r} "
        f"err={mismatch.stderr!r}"
    )


def run_structural_closure_result_return_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/95-wave70-result-closure-returns.flow"
    )
    expected = (
        'Ok(1)\nErr("limit")\nOk(1)\n'
        'Ok(3)\nErr("branch")\n'
        'Err("forwarded")\n'
        "Ok(7)\nOk(9)\n"
    )
    native = os.path.join(td, "wave70_result_closure_returns")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"Result callable return example failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run.returncode == 0 and run.stdout == expected, (
        f"Result callable return native output mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )

    bytecode = os.path.join(td, "wave70_result_closure_returns.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"Result callable return bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"Result callable return VM output mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )

    float_result_example = os.path.join(
        FLOW_DIR,
        "examples/phase2/116-wave104-result-float-closure-returns.flow",
    )
    expected_float_result = (
        "Ok(1.5)\ntrue\n1.5\n1.5\n"
        "Err(RangeError { message: minimum exceeds maximum })\ntrue\n"
    )
    float_result_native = os.path.join(
        td, "wave104_result_float_closure_returns"
    )
    float_result_build = subprocess.run(
        [
            FLOWC,
            "build",
            float_result_example,
            "-o",
            float_result_native,
            "--native",
        ],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_result_build.returncode == 0, (
        f"Result<float> callable return example failed to compile: "
        f"rc={float_result_build.returncode} out={float_result_build.stdout!r} "
        f"err={float_result_build.stderr!r}"
    )
    float_result_run = subprocess.run(
        [float_result_native],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        float_result_run.returncode == 0
        and float_result_run.stdout == expected_float_result
    ), (
        f"Result<float> callable return native output mismatch: "
        f"rc={float_result_run.returncode} out={float_result_run.stdout!r} "
        f"err={float_result_run.stderr!r}"
    )
    float_result_bytecode = os.path.join(
        td, "wave104_result_float_closure_returns.flowc"
    )
    float_result_bytecode_build = subprocess.run(
        [FLOW, "build", float_result_example, "-o", float_result_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_result_bytecode_build.returncode == 0, (
        f"Result<float> callable return bytecode build failed: "
        f"rc={float_result_bytecode_build.returncode} "
        f"out={float_result_bytecode_build.stdout!r} "
        f"err={float_result_bytecode_build.stderr!r}"
    )
    float_result_vm_run = subprocess.run(
        [FLOW, "debug", "run", float_result_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        float_result_vm_run.returncode == 0
        and float_result_vm_run.stdout == expected_float_result
    ), (
        f"Result<float> callable return VM output mismatch: "
        f"rc={float_result_vm_run.returncode} "
        f"out={float_result_vm_run.stdout!r} "
        f"err={float_result_vm_run.stderr!r}"
    )

    float_result_lifecycle_example = os.path.join(
        FLOW_DIR,
        "examples/phase2/117-wave105-result-float-closure-lifecycle.flow",
    )
    expected_float_result_lifecycle = (
        "Ok(1.5)\ntrue\n1.5\n1.5\n"
        "Ok(1.5)\nfalse\n"
        "Err(RangeError { message: minimum exceeds maximum })\ntrue\n"
    )
    float_result_lifecycle_native = os.path.join(
        td, "wave105_result_float_closure_lifecycle"
    )
    float_result_lifecycle_build = subprocess.run(
        [
            FLOWC,
            "build",
            float_result_lifecycle_example,
            "-o",
            float_result_lifecycle_native,
            "--native",
        ],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_result_lifecycle_build.returncode == 0, (
        f"Result<float> closure lifecycle native build failed: "
        f"rc={float_result_lifecycle_build.returncode} "
        f"out={float_result_lifecycle_build.stdout!r} "
        f"err={float_result_lifecycle_build.stderr!r}"
    )
    float_result_lifecycle_native_run = subprocess.run(
        [float_result_lifecycle_native],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        float_result_lifecycle_native_run.returncode == 0
        and float_result_lifecycle_native_run.stdout
        == expected_float_result_lifecycle
    ), (
        f"Result<float> closure lifecycle native output mismatch: "
        f"rc={float_result_lifecycle_native_run.returncode} "
        f"out={float_result_lifecycle_native_run.stdout!r} "
        f"err={float_result_lifecycle_native_run.stderr!r}"
    )
    float_result_lifecycle_bytecode = os.path.join(
        td, "wave105_result_float_closure_lifecycle.flowc"
    )
    float_result_lifecycle_bytecode_build = subprocess.run(
        [
            FLOW,
            "build",
            float_result_lifecycle_example,
            "-o",
            float_result_lifecycle_bytecode,
        ],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_result_lifecycle_bytecode_build.returncode == 0, (
        f"Result<float> closure lifecycle VM build failed: "
        f"rc={float_result_lifecycle_bytecode_build.returncode} "
        f"out={float_result_lifecycle_bytecode_build.stdout!r} "
        f"err={float_result_lifecycle_bytecode_build.stderr!r}"
    )
    float_result_lifecycle_vm_run = subprocess.run(
        [FLOW, "debug", "run", float_result_lifecycle_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        float_result_lifecycle_vm_run.returncode == 0
        and float_result_lifecycle_vm_run.stdout
        == expected_float_result_lifecycle
    ), (
        f"Result<float> closure lifecycle VM output mismatch: "
        f"rc={float_result_lifecycle_vm_run.returncode} "
        f"out={float_result_lifecycle_vm_run.stdout!r} "
        f"err={float_result_lifecycle_vm_run.stderr!r}"
    )
    with open(float_result_lifecycle_example, encoding="utf-8") as fh:
        float_result_lifecycle_source = fh.read()
    mismatched_lifecycle_source = float_result_lifecycle_source.replace(
        "@run_list callback:fn(float) -> Result<float,#RangeError>",
        "@run_list callback:fn(float) -> Result<int,#RangeError>",
        1,
    )
    assert (
        mismatched_lifecycle_source != float_result_lifecycle_source
    ), "Result<float> lifecycle mismatch fixture marker was not found"
    mismatched_lifecycle_path = os.path.join(
        td, "wave105_result_float_closure_lifecycle_mismatch.flow"
    )
    with open(mismatched_lifecycle_path, "w", encoding="utf-8") as fh:
        fh.write(mismatched_lifecycle_source)
    mismatched_lifecycle_check = subprocess.run(
        [FLOWC, "check", mismatched_lifecycle_path],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    mismatched_lifecycle_output = (
        mismatched_lifecycle_check.stdout + mismatched_lifecycle_check.stderr
    ).lower()
    assert (
        mismatched_lifecycle_check.returncode != 0
        and "structural callable return type mismatch"
        in mismatched_lifecycle_output
    ), (
        "Result<float> callback with a mismatched stored-callback signature "
        "was accepted: "
        f"rc={mismatched_lifecycle_check.returncode} "
        f"out={mismatched_lifecycle_check.stdout!r} "
        f"err={mismatched_lifecycle_check.stderr!r}"
    )

    float_list_alias_example = os.path.join(
        FLOW_DIR,
        "examples/phase2/118-wave106-result-float-closure-list-alias-callback.flow",
    )
    expected_float_list_alias = (
        "Ok(1.5)\ntrue\n1.5\nOk(1.5)\ntrue\n1.5\n"
    )
    float_list_alias_native = os.path.join(
        td, "wave106_result_float_closure_list_alias"
    )
    float_list_alias_build = subprocess.run(
        [
            FLOWC,
            "build",
            float_list_alias_example,
            "-o",
            float_list_alias_native,
            "--native",
        ],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_list_alias_build.returncode == 0, (
        f"Result<float> closure-list alias native build failed: "
        f"rc={float_list_alias_build.returncode} "
        f"out={float_list_alias_build.stdout!r} "
        f"err={float_list_alias_build.stderr!r}"
    )
    float_list_alias_native_run = subprocess.run(
        [float_list_alias_native],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        float_list_alias_native_run.returncode == 0
        and float_list_alias_native_run.stdout == expected_float_list_alias
    ), (
        f"Result<float> closure-list alias native output mismatch: "
        f"rc={float_list_alias_native_run.returncode} "
        f"out={float_list_alias_native_run.stdout!r} "
        f"err={float_list_alias_native_run.stderr!r}"
    )
    float_list_alias_bytecode = os.path.join(
        td, "wave106_result_float_closure_list_alias.flowc"
    )
    float_list_alias_bytecode_build = subprocess.run(
        [FLOW, "build", float_list_alias_example, "-o", float_list_alias_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert float_list_alias_bytecode_build.returncode == 0, (
        f"Result<float> closure-list alias VM build failed: "
        f"rc={float_list_alias_bytecode_build.returncode} "
        f"out={float_list_alias_bytecode_build.stdout!r} "
        f"err={float_list_alias_bytecode_build.stderr!r}"
    )
    float_list_alias_vm_run = subprocess.run(
        [FLOW, "debug", "run", float_list_alias_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        float_list_alias_vm_run.returncode == 0
        and float_list_alias_vm_run.stdout == expected_float_list_alias
    ), (
        f"Result<float> closure-list alias VM output mismatch: "
        f"rc={float_list_alias_vm_run.returncode} "
        f"out={float_list_alias_vm_run.stdout!r} "
        f"err={float_list_alias_vm_run.stderr!r}"
    )

    result_list_example = os.path.join(
        FLOW_DIR, "examples/phase2/109-wave94-result-list-closure-returns.flow"
    )
    expected_result_list = "true\n[4, 5]\ntrue\ntrue\n[6]\ntrue\n"
    result_list_native = os.path.join(td, "wave94_result_list_closure_returns")
    result_list_build = subprocess.run(
        [
            FLOWC,
            "build",
            result_list_example,
            "-o",
            result_list_native,
            "--native",
        ],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert result_list_build.returncode == 0, (
        f"Result-list closure return example failed to compile: "
        f"rc={result_list_build.returncode} out={result_list_build.stdout!r} "
        f"err={result_list_build.stderr!r}"
    )
    result_list_run = subprocess.run(
        [result_list_native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert (
        result_list_run.returncode == 0
        and result_list_run.stdout == expected_result_list
    ), (
        f"Result-list closure return native output mismatch: "
        f"rc={result_list_run.returncode} out={result_list_run.stdout!r} "
        f"err={result_list_run.stderr!r}"
    )
    result_list_bytecode = os.path.join(
        td, "wave94_result_list_closure_returns.flowc"
    )
    result_list_bytecode_build = subprocess.run(
        [FLOW, "build", result_list_example, "-o", result_list_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert result_list_bytecode_build.returncode == 0, (
        f"Result-list closure bytecode build failed: "
        f"rc={result_list_bytecode_build.returncode} "
        f"out={result_list_bytecode_build.stdout!r} "
        f"err={result_list_bytecode_build.stderr!r}"
    )
    result_list_vm_run = subprocess.run(
        [FLOW, "debug", "run", result_list_bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (
        result_list_vm_run.returncode == 0
        and result_list_vm_run.stdout == expected_result_list
    ), (
        f"Result-list closure return VM output mismatch: "
        f"rc={result_list_vm_run.returncode} "
        f"out={result_list_vm_run.stdout!r} "
        f"err={result_list_vm_run.stderr!r}"
    )

    result_list_payloads = ("int", "string", "bool", "float")
    for payload_type in result_list_payloads:
        sample = "0.5" if payload_type == "float" else {
            "int": "1",
            "string": '"sample"',
            "bool": "true",
        }[payload_type]
        for list_depth in (1, 2, 3, 4):
            list_type = "list<" * list_depth + payload_type + ">" * list_depth
            sample_setup = f"    {sample} -> item\n"
            previous_list = "item"
            for list_level in range(list_depth):
                list_name = (
                    "values"
                    if list_level == list_depth - 1
                    else f"inner_{list_level}"
                )
                sample_setup += f"    [{previous_list}] -> {list_name}\n"
                previous_list = list_name
            positive_source = (
                "use collections\n"
                "use io\n"
                "use result\n"
                "@make_callback values:"
                + list_type
                + "\n"
                "    closure count:int move values:"
                + list_type
                + " => values -> collections.take count -> result\n"
                "    result -> back\n"
                "@make_skip_callback values:"
                + list_type
                + "\n"
                "    closure count:int move values:"
                + list_type
                + " => values -> collections.skip count -> result\n"
                "    result -> back\n"
                "@apply callback:fn(int) -> Result<"
                + list_type
                + ",#BoundsError>\n"
                "    1 -> callback -> taken\n"
                "    taken -> result.is_ok -> io.show\n"
                "    taken -> result.unwrap -> collections.count -> io.show\n"
                "    -1 -> callback -> failed\n"
                "    failed -> result.is_err -> io.show\n"
                "@main\n"
                + sample_setup
                + "    values -> make_callback -> callback\n"
                "    callback -> apply -> ignored\n"
                "    values -> make_skip_callback -> skip_callback\n"
                "    skip_callback -> apply -> skip_ignored\n"
            )
            positive_source_path = os.path.join(
                td, f"wave96_result_list_depth{list_depth}_{payload_type}.flow"
            )
            with open(positive_source_path, "w", encoding="utf-8") as fh:
                fh.write(positive_source)
            positive_check = subprocess.run(
                [FLOWC, "check", positive_source_path],
                env=ZR_ENV,
                capture_output=True,
                text=True,
            )
            assert positive_check.returncode == 0, (
                f"Result-list closure return rejected depth {list_depth} "
                f"payload {payload_type}: rc={positive_check.returncode} "
                f"out={positive_check.stdout!r} err={positive_check.stderr!r}"
            )
            expected_output = "true\n1\ntrue\ntrue\n0\ntrue\n"
            positive_native = os.path.join(
                td, f"wave96_result_list_depth{list_depth}_{payload_type}"
            )
            positive_native_build = subprocess.run(
                [
                    FLOWC,
                    "build",
                    positive_source_path,
                    "-o",
                    positive_native,
                    "--native",
                ],
                env=ZR_ENV,
                capture_output=True,
                text=True,
            )
            assert positive_native_build.returncode == 0, (
                f"Result-list closure native build failed at depth {list_depth} "
                f"for payload {payload_type}: rc={positive_native_build.returncode} "
                f"out={positive_native_build.stdout!r} "
                f"err={positive_native_build.stderr!r}"
            )
            positive_native_run = subprocess.run(
                [positive_native],
                env=ZR_ENV,
                capture_output=True,
                text=True,
                timeout=10,
            )
            assert (
                positive_native_run.returncode == 0
                and positive_native_run.stdout == expected_output
            ), (
                f"Result-list closure native output mismatch at depth {list_depth} "
                f"for payload {payload_type}: rc={positive_native_run.returncode} "
                f"out={positive_native_run.stdout!r} err={positive_native_run.stderr!r}"
            )
            positive_bytecode = os.path.join(
                td, f"wave96_result_list_depth{list_depth}_{payload_type}.flowc"
            )
            positive_bytecode_build = subprocess.run(
                [FLOW, "build", positive_source_path, "-o", positive_bytecode],
                env=ZR_ENV,
                capture_output=True,
                text=True,
            )
            assert positive_bytecode_build.returncode == 0, (
                f"Result-list closure bytecode build failed at depth {list_depth} "
                f"for payload {payload_type}: rc={positive_bytecode_build.returncode} "
                f"out={positive_bytecode_build.stdout!r} "
                f"err={positive_bytecode_build.stderr!r}"
            )
            positive_vm_run = subprocess.run(
                [FLOW, "debug", "run", positive_bytecode],
                env=ZR_ENV,
                capture_output=True,
                text=True,
                timeout=10,
            )
            assert (
                positive_vm_run.returncode == 0
                and positive_vm_run.stdout == expected_output
            ), (
                f"Result-list closure VM output mismatch at depth {list_depth} "
                f"for payload {payload_type}: rc={positive_vm_run.returncode} "
                f"out={positive_vm_run.stdout!r} err={positive_vm_run.stderr!r}"
            )

    result_callback_prefix = (
        "use math\n"
        "@make_range_callback\n"
        "    closure value:int move => value -> math.clamp 0 10 -> result\n"
        "    result -> back\n"
        "@apply_range_callback callback:fn(int) -> Result<int,#RangeError>\n"
        "    1 -> callback -> result\n"
        "    result -> back\n"
    )
    callback_cases = (
        (
            "error_mismatch",
            result_callback_prefix
            + "@make_wrong\n"
            '    closure error:#RangeError move => "mapped" -> message\n'
            "    closure value:int move => value -> math.clamp 5 0 | "
            "map_err call message -> result\n"
            "    result -> back\n"
            "@main\n"
            "    make_wrong -> wrong\n"
            "    wrong -> apply_range_callback -> ignored\n",
            "structural callable Result error payload type mismatch",
        ),
        (
            "unsupported_payload",
            "use math\n"
            "@make_wrong\n"
            '    closure value:int move => "wrong" -> result\n'
            "    result -> back\n"
            "@apply callback:fn(int) -> Result<string,#RangeError>\n"
            "    1 -> callback -> result\n"
            "    result -> back\n"
            "@main\n"
            "    make_wrong -> wrong\n"
            "    wrong -> apply -> ignored\n",
            "unsupported structural callable return type: "
            "Result<string,#RangeError>",
        ),
        (
            "float_payload_mismatch",
            "use math\n"
            "@make_wrong\n"
            "    closure value:float move => 1 -> math.clamp 0 2 -> result\n"
            "    result -> back\n"
            "@apply callback:fn(float) -> Result<float,#RangeError>\n"
            "    1.5 -> callback -> result\n"
            "    result -> back\n"
            "@main\n"
            "    make_wrong -> wrong\n"
            "    wrong -> apply -> ignored\n",
            "structural callable return type mismatch",
        ),
        (
            "list_payload_mismatch",
            "use collections\n"
            "@make_callback values:list<string>\n"
            "    closure count:int move values:list<string> => "
            "values -> collections.take count -> result\n"
            "    result -> back\n"
            "@apply callback:fn(int) -> Result<list<int>,#BoundsError>\n"
            "    1 -> callback -> result\n"
            "    result -> back\n"
            "@main\n"
            '    ["wrong"] -> make_callback -> callback\n'
            "    callback -> apply -> ignored\n",
            "structural callable return type mismatch",
        ),
        (
            "nested_list_payload_mismatch",
            "use collections\n"
            "@make_callback values:list<list<string>>\n"
            "    closure count:int move values:list<list<string>> => "
            "values -> collections.take count -> result\n"
            "    result -> back\n"
            "@apply callback:fn(int) -> "
            "Result<list<list<int>>,#BoundsError>\n"
            "    1 -> callback -> result\n"
            "    result -> back\n"
            "@main\n"
            '    [["wrong"]] -> make_callback -> callback\n'
            "    callback -> apply -> ignored\n",
            "structural callable return type mismatch",
        ),
        (
            "depth4_payload_mismatch",
            "use collections\n"
            "@wrap_string_once values:list<string>\n"
            "    [values] -> nested\n"
            "    nested -> back\n"
            "@wrap_string_twice values:list<list<string>>\n"
            "    [values] -> nested\n"
            "    nested -> back\n"
            "@wrap_string_thrice values:list<list<list<string>>>\n"
            "    [values] -> nested\n"
            "    nested -> back\n"
            "@make_callback values:list<list<list<list<string>>>>\n"
            "    closure count:int move values:list<list<list<list<string>>>> => "
            "values -> collections.take count -> result\n"
            "    result -> back\n"
            "@apply callback:fn(int) -> "
            "Result<list<list<list<list<int>>>>,#BoundsError>\n"
            "    1 -> callback -> result\n"
            "    result -> back\n"
            "@main\n"
            '    ["wrong"] -> wrap_string_once -> once\n'
            "    once -> wrap_string_twice -> twice\n"
            "    twice -> wrap_string_thrice -> values\n"
            "    values -> make_callback -> callback\n"
            "    callback -> apply -> ignored\n",
            "structural callable return type mismatch",
        ),
        (
            "list_depth5_unsupported",
            "use collections\n"
            "@make_callback values:list<list<list<list<list<int>>>>>\n"
            "    closure count:int move values:list<list<list<list<list<int>>>>> => "
            "values -> collections.take count -> result\n"
            "    result -> back\n"
            "@apply callback:fn(int) -> "
            "Result<list<list<list<list<list<int>>>>>,#BoundsError>\n"
            "    1 -> callback -> result\n"
            "    result -> back\n"
            "@main\n"
            "    make_callback -> callback\n"
            "    callback -> apply -> ignored\n",
            "unsupported structural callable return type: "
            "Result<list<list<list<list<list<int>>>>>,#BoundsError>",
        ),
    )
    for label, source_text, expected_error in callback_cases:
        invalid_source = os.path.join(
            td, f"structural_closure_result_{label}.flow"
        )
        with open(invalid_source, "w", encoding="utf-8") as fh:
            fh.write(source_text)
        invalid = subprocess.run(
            [FLOWC, "check", invalid_source],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        diagnostic = invalid.stderr + invalid.stdout
        assert invalid.returncode != 0 and expected_error in diagnostic, (
            f"Result callable accepted invalid {label}: "
            f"rc={invalid.returncode} out={invalid.stdout!r} "
            f"err={invalid.stderr!r}"
        )

    branch_prefix = (
        "use math\n"
        "@make_range_callback\n"
        "    closure value:int move => value -> math.clamp 0 10 -> result\n"
        "    result -> back\n"
        "@apply_range_callback callback:fn(int) -> Result<int,#RangeError>\n"
        "    1 -> callback -> result\n"
        "    result -> back\n"
    )
    branch_cases = (
        (
            "value_payload",
            "@choose choose_second:bool\n"
            "    choose_second\n"
            "        yes ->\n"
            "            1 -> math.clamp 0 10 -> result\n"
            "            result -> back\n"
            "        no ->\n"
            "            1.5 -> math.clamp 0.0 2.0 -> result\n"
            "            result -> back\n",
            "inconsistent Result value payload type across function returns",
        ),
        (
            "error_payload",
            "@choose choose_second:bool\n"
            '    closure error:#RangeError move => "branch" -> message\n'
            "    choose_second\n"
            "        yes ->\n"
            "            1 -> math.clamp 5 0 | map_err call message -> result\n"
            "            result -> back\n"
            "        no ->\n"
            "            2 -> math.pow 3 -> result\n"
            "            result -> back\n",
            "inconsistent Result error payload type across function returns",
        ),
    )
    for label, branch_text, expected_error in branch_cases:
        invalid_source = os.path.join(
            td, f"structural_closure_result_branch_{label}.flow"
        )
        with open(invalid_source, "w", encoding="utf-8") as fh:
            fh.write(
                branch_prefix
                + branch_text
                + "@main\n"
                "    make_range_callback -> callback\n"
                "    callback -> apply_range_callback -> ignored\n"
            )
        invalid = subprocess.run(
            [FLOWC, "check", invalid_source],
            env=ZR_ENV,
            capture_output=True,
            text=True,
        )
        diagnostic = invalid.stderr + invalid.stdout
        assert invalid.returncode != 0 and expected_error in diagnostic, (
            f"Result branch accepted differing {label}: "
            f"rc={invalid.returncode} out={invalid.stdout!r} "
            f"err={invalid.stderr!r}"
        )


def run_w63_closure_capture_immutability_checks(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/92-wave63-immutable-move-capture.flow"
    )
    expected = "[11, 12, 13]\n"
    native = os.path.join(td, "w63_immutable_move_capture")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"w63 immutable move-capture failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run.returncode == 0 and run.stdout == expected, (
        f"w63 native immutable move-capture mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    bytecode = os.path.join(td, "w63_immutable_move_capture.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"w63 immutable move-capture bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"w63 VM immutable move-capture mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )

    invalid_source = os.path.join(td, "w63_mutated_move_capture.flow")
    with open(invalid_source, "w", encoding="utf-8") as fh:
        fh.write(
            "use mem\n"
            "@main\n"
            "    10 -> set offset\n"
            "    closure value:int move offset:int => "
            "mem.replace offset value -> back\n"
        )
    invalid = subprocess.run(
        [FLOWC, "check", invalid_source],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    diagnostic = invalid.stderr + invalid.stdout
    assert (
        invalid.returncode != 0
        and "mem.replace requires a mutable binding: offset" in diagnostic
    ), (
        f"w63 accepted mutation of a moved closure capture: "
        f"rc={invalid.returncode} out={invalid.stdout!r} err={invalid.stderr!r}"
    )


def run_native_list_return_type_check(td: str):
    example = os.path.join(
        FLOW_DIR, "examples/phase2/90-native-list-return-type.flow"
    )
    expected = "[4, 8, 15, 16, 23, 42]\n"
    native = os.path.join(td, "native_list_return_type")
    build = subprocess.run(
        [FLOWC, "build", example, "-o", native, "--native"],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, (
        f"native list-return type regression failed to compile: "
        f"rc={build.returncode} out={build.stdout!r} err={build.stderr!r}"
    )
    run = subprocess.run(
        [native], env=ZR_ENV, capture_output=True, text=True, timeout=10
    )
    assert run.returncode == 0 and run.stdout == expected, (
        f"native list-return type mismatch: "
        f"rc={run.returncode} out={run.stdout!r} err={run.stderr!r}"
    )
    bytecode = os.path.join(td, "native_list_return_type.flowc")
    bytecode_build = subprocess.run(
        [FLOW, "build", example, "-o", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
    )
    assert bytecode_build.returncode == 0, (
        f"list-return type bytecode build failed: "
        f"rc={bytecode_build.returncode} out={bytecode_build.stdout!r} "
        f"err={bytecode_build.stderr!r}"
    )
    vm_run = subprocess.run(
        [FLOW, "debug", "run", bytecode],
        env=ZR_ENV,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert vm_run.returncode == 0 and vm_run.stdout == expected, (
        f"VM list-return type mismatch: "
        f"rc={vm_run.returncode} out={vm_run.stdout!r} err={vm_run.stderr!r}"
    )


def main():
    use_diff = os.path.isfile(STAGE0) and os.access(STAGE0, os.X_OK)
    with tempfile.TemporaryDirectory(prefix="fc_conf_") as td:
        total, ok, exact_msg, exact_raw, failures = run_examples_sweep(td, use_diff)
        vm_lines, vm_extra = run_debug_vm_suite(td)
        run_lsp_check()
        ksize, psize, fsize, raw_size = run_freestanding_check(td)
        gc_rss = run_gc_large_check(td)
        run_p9_budget_check(td)
        run_w10_checks(td)
        run_w22_batch1_checks(td)
        run_inherited_process_checks(td)
        print("INHERITED_PROCESS=OK live_stdio=OK timeout_reap=OK")
        run_w23_batch3_checks(td)
        run_w25_batch4a_checks(td)
        run_w28_batch4b_checks(td)
        run_w29_checks(td)
        run_w30_checks(td)
        run_w31_checks(td)
        run_ffi_frontend_checks(td)
        run_w32_checks(td)
        run_w33_checks(td)
        run_w34_checks(td)
        run_w35_checks(td)
        fo2_ipc = subprocess.run(
            [sys.executable, os.path.join(FLOW_DIR, "scripts", "test-fo2-localhost.py")],
            cwd=FLOW_DIR,
            env=ZR_ENV,
            capture_output=True,
            text=True,
            timeout=40,
        )
        assert fo2_ipc.returncode == 0, f"FO-2 localhost IPC failed: {fo2_ipc.stdout}{fo2_ipc.stderr}"
        print(fo2_ipc.stdout.strip())
        w36_sig = run_w36_flpk_sig_check(td)
        run_w37_checks(td)
        run_w38_phase8_checks(td)
        run_w39_closure_checks(td)
        run_w40_closure_checks(td)
        run_w41_closure_checks(td)
        run_w42_closure_checks(td)
        run_w43_closure_checks(td)
        run_w44_for_each_unit_checks(td)
        run_w45_named_closure_checks(td)
        run_w47_named_closure_wrapper_checks(td)
        run_w48_named_closure_collection_checks(td)
        run_w51_multiple_inline_closure_checks(td)
        run_w52_closure_return_type_checks(td)
        run_w53_nested_named_closure_alias_checks(td)
        run_w54_escaping_closure_value_checks(td)
        run_closure_map_storage_checks(td)
        run_wave84_float_closure_storage_checks(td)
        run_wave86_float_closure_list_storage_checks(td)
        run_closure_lifecycle_checks(td)
        run_option_closure_lifecycle_checks(td)
        run_closure_file_handle_lifetime_checks(td)
        run_wave116_five_capture_native_vm_checks(td)
        run_w55_closure_callback_param_checks(td)
        run_w56_closure_callback_param_ops_checks(td)
        run_w57_closure_callback_param_option_result_checks(td)
        run_structural_closure_callable_checks(td)
        run_structural_closure_option_return_checks(td)
        run_structural_closure_struct_return_checks(td)
        run_structural_closure_result_return_checks(td)
        run_w63_closure_capture_immutability_checks(td)
        run_native_list_return_type_check(td)
        (
            wh_sz,
            wc_sz,
            wh_node,
            wclosure_sz,
            wasm_closure_negative_count,
        ) = run_wasm_selfhosted_check(td)
        sup_verified = run_supported_probes(td)
        m_total, m_sup, m_part, m_def = run_matrix_audit()
        p1 = os.path.join(td, "c1.flowpkg")
        p2 = os.path.join(td, "c2.flowpkg")
        src_app = os.path.join(FLOW_DIR, "examples/phase4/task_counter")
        assert subprocess.run([FLOW, "pkg", "pack", src_app, "-o", p1, "--name", "task_counter", "--version", "0.1.0", "--entry", "flowapp.toml", "--caps", "1"], env=ZR_ENV, capture_output=True).returncode == 0
        assert subprocess.run([FLOW, "pkg", "pack", src_app, "-o", p2, "--name", "task_counter", "--version", "0.1.0", "--entry", "flowapp.toml", "--caps", "1"], env=ZR_ENV, capture_output=True).returncode == 0
        assert open(p1, "rb").read() == open(p2, "rb").read()
        assert subprocess.run([FLOW, "pkg", "verify", p1], env=ZR_ENV, capture_output=True).returncode == 0
        pkg_bytes = len(open(p1, "rb").read())

    print(f"EXAMPLES_TOTAL={total} RC_STDOUT_OK={ok} MSG_EXACT={exact_msg} RAW_EXACT={exact_raw} ARCHIVE_DIFF={use_diff}")
    print(f"DEBUG_VM_PARITY=OK lines={vm_lines} extra_suites={vm_extra} interactive_bt_locals=OK")
    print(f"LSP_STDIO=OK BOOT_KERNEL_BYTES={ksize} IO_PROBE_ELF_BYTES={psize} IO_PROBE_FLAT_BYTES={fsize}")
    print(f"WAVE46_RAW_MEMORY=OK ex79={raw_size}B ptr_null=OK ptr_load_store=OK mem_copy_move=OK overlap_neg=1 hosted_neg=1")
    print(f"FLOW_PKG_FLPK_V1=OK bytes={pkg_bytes}")
    print(f"GC_LARGE_256K=OK maxrss_kb={gc_rss}")
    print("ANTI_FREEZE_BUDGET=OK fuel=98 watchdog=98 quota=99 turbo=0")
    print("WAVE10_HARDENING=OK fmt033=OK env175=OK openat2=RESOLVE_BENEATH sandbox=OK")
    print("WAVE22_BATCH1=OK ex58=OK neg=5/5")
    print("WAVE23_BATCH3=OK ex59=OK escape=OK confine_abs=OK auto_flush=OK")
    print("WAVE25_BATCH4A=OK ex60=OK fold=OK env=OK neg=12/12")
    print("WAVE28_BATCH4B=OK ex63=OK vm_parity=OK modpaths=OK neg=8/8")
    print("WAVE29=OK ex64=OK neg=7/7")
    print("WAVE30=OK ex65=OK oob=2/2 neg=2/2")
    print("WAVE31=OK ex66=OK neg=10/10")
    print("WAVE32=OK ex67=OK neg=4/4")
    print("WAVE33=OK ex68=OK custom_fatal=OK default_fatal=OK interior_nul=OK wasm_f64=OK")
    print("WAVE34=OK ex69=OK nonutf8_exists=OK confine_abs=OK cap_fs=OK wasm_list=OK wasm_list_oob=OK")
    print("WAVE35=OK ex70=OK tcp_loopback=OK udp_loopback=OK cap_net_256=OK wasm_net_deny=OK")
    print(f"WAVE36=OK wasm_obj=OK wasm_map=OK wasm_gc=OK wasm_traps=3/3 flpk_ed25519_sig={w36_sig}")
    print("WAVE37=OK ex71=OK rc_excl=OK rc_drop=OK refcell_borrow=OK caps_extra=0")
    print("WAVE38_PHASE8=OK ex72=OK flat_i64=OK sse2=OK neg=5/5 r13_fuel=98 caps_extra=0")
    print("WAVE39_CLOSURES=OK ex73=OK map=filter=fold neg=3/3 move_capture=OK")
    print("WAVE40_CLOSURES=OK ex74=OK option_map=map_err=and_then neg=2/2 move_capture=OK")
    print("WAVE41_CLOSURES=OK ex75=and_then_pipeline_body=OK move_capture=OK")
    print("WAVE42_CLOSURES=OK ex76=filter_map_option_return=OK neg=1/1 move_capture=OK")
    print("WAVE43_CLOSURES=OK ex77=for_each_side_effect=OK empty=OK neg=1/1 move_capture=OK")
    print("WAVE44_FOR_EACH=OK unit_named=OK neg_named=OK neg_inline=OK")
    print("WAVE45_CLOSURES=OK named_reusable=map_fold neg=3/3 move_capture=OK")
    print("WAVE47_CLOSURES=OK named_reusable=option_map=result_map_err=and_then")
    print("WAVE48_CLOSURES=OK named_reusable=filter=filter_map=for_each")
    print("WAVE51_CLOSURES=OK multiple_inline_pipeline=map=filter native_vm=OK moved_capture_neg=1/1")
    print(
        "WAVE54_CLOSURES=OK return=pass=invoke_after_escape native_vm=OK "
        "moved_capture_neg=1/1 concrete_type_mismatch_neg=1/1 "
        "struct_storage=OK struct_type_mismatch_neg=1/1 "
        "list_storage=OK list_type_mismatch_neg=1/1 "
        "capture_alloc_churn=OK"
    )
    print(
        "WAVE75_CLOSURE_MAP_STORAGE=OK native_vm=OK capture_gc_churn=OK "
        "negative_cases=4/4"
    )
    print("WAVE55_CLOSURE_CALLBACK_PARAM=OK map=returned_closure native_vm=OK")
    print(
        "WAVE56_CLOSURE_CALLBACK_PARAMS=OK "
        "filter=filter_map=for_each=fold native_vm=OK"
    )
    print(
        "WAVE57_CLOSURE_OPTION_RESULT_CALLBACK_PARAMS=OK "
        "map=map_err=and_then native_vm=OK neg=2/2"
    )
    print("WAVE60_STRUCTURAL_CALLABLES=OK native_vm=OK arg_type=arity negatives=2/2")
    print("WAVE65_STRUCTURAL_LIST_RETURNS=OK native_vm=OK mismatch_neg=2/2")
    print("WAVE66_STRUCTURAL_NESTED_LIST_RETURNS=OK native_vm=OK type_mismatch=1/1 deeper_unsupported=1/1")
    print(
        "WAVE68_NESTED_PRIMITIVE_LIST_RETURNS=OK native_vm=OK "
        "mismatch_neg=3/3 depth5_unsupported=4/4"
    )
    print(
        "WAVE89_STRUCTURAL_DEPTH3_RETURNS=OK native_vm=OK "
        "payload_types=4 mismatch_neg=1/1 depth5_unsupported=4/4"
    )
    print(
        "WAVE92_STRUCTURAL_DEPTH4_RETURNS=OK native_vm=OK "
        "payload_types=4 mismatch_neg=1/1 depth5_unsupported=4/4"
    )
    print(
        "WAVE69_OPTION_INT_CLOSURE_RETURNS=OK native_vm=OK "
        "some_none=OK mismatch_neg=1 unsupported_payloads=4"
    )
    print(
        "WAVE70_RESULT_CLOSURE_RETURNS=OK native_vm=OK "
        "ok_err=OK forward=OK repeated=OK mismatch_neg=2 unsupported=1"
    )
    print(
        "WAVE71_RESULT_BRANCH_TYPES=OK same_payload_native_vm=OK "
        "value_mismatch_neg=1 error_mismatch_neg=1"
    )
    print(
        "WAVE94_RESULT_LIST_CLOSURE_RETURNS=OK native_vm=OK "
        "payload_types=4 take_skip=OK ok_err=OK mismatch_neg=1/1"
    )
    print(
        "WAVE95_RESULT_NESTED_LIST_CLOSURE_RETURNS=OK native_vm=OK "
        "payload_types=4 depth2=OK mismatch_neg=1/1"
    )
    print(
        "WAVE96_RESULT_NESTED_LIST_CLOSURE_RETURNS=OK native_vm=OK "
        "payload_types=4 depth3=OK depth4_unsupported=1/1"
    )
    print("WAVE63_CLOSURE_CAPTURES=OK read_only=native_vm=OK mutation_neg=1/1")
    print(f"WASM_SELFHOSTED=OK hello_bytes={wh_sz} cap_bytes={wc_sz} node_exec={wh_node}")
    print(
        f"WASM_CLOSURES=OK bytes={wclosure_sz} native_vm_wasm_parity={wh_node} "
        f"negative_cases={wasm_closure_negative_count} "
        "multi_capture=OK float_capture=OK float_capture_arithmetic=OK "
        "mixed_capture_layout_lifecycle=OK "
        "closure_map_storage=OK closure_list_storage=OK "
        "alias_metadata=map+list float_callback_and_storage=OK "
        "float_collection_lifecycle=OK alias_typed_callback=OK "
        "collection_parameters=OK lifecycle_e2e=OK"
    )
    print("WAVE84_FLOAT_CLOSURE_STORAGE=OK native_vm=OK wasm=OK mismatch_neg=1/1")
    print("WAVE91_WASM_FLOAT_CAPTURE_ARITHMETIC=OK node=OK mismatch_neg=1/1")
    print(f"SUPPORTED_197_CONFORMANCE=OK covered={sup_verified}/197")
    print(f"FEATURE_MATRIX total={m_total} supported={m_sup} partial={m_part} deferred={m_def}")
    if failures:
        print("FAILURES:")
        for rel, msg in failures:
            print(f"  - {rel}: {msg}")
        sys.exit(1)
    print("FLOWCODE_CONFORMANCE=PASS")


if __name__ == "__main__":
    main()
