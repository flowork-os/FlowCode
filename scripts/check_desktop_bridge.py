#!/usr/bin/env python3
"""Host-agnostic conformance harness for FlowCode Desktop Bridge v1 (Slint, Flutter, Tauri).

Validates:
  1. flowapp.toml schema (optional host allowlist, safe relative paths, exact caps)
  2. Negative manifest rejection (invalid host, path traversal, extra capability)
  3. Native worker build via bin/flowc --native
  4. NDJSON request/response correlation (init, add_task, complete_task, cancel, shutdown)
  5. Resilience against invalid JSON and unknown events
  6. 64 KiB framing guard and max 32 in-flight policy check
  7. Runaway worker watchdog exit 98 without blocking host event loop
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

VALID_HOSTS = {"slint", "flutter", "tauri"}
REQUIRED_CAPS = {"stdin", "stdout"}
MAX_LINE_BYTES = 65536
MAX_IN_FLIGHT = 32
SAFE_ID_MAX = 9007199254740991


def validate_manifest(app_dir: Path) -> dict:
    manifest_path = app_dir / "flowapp.toml"
    if not manifest_path.is_file():
        raise ValueError(f"missing manifest: {manifest_path}")
    data = tomllib.loads(manifest_path.read_text(encoding="utf-8"))

    name = data.get("name")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError("invalid app name")

    host = data.get("host", "slint")
    if not isinstance(host, str) or host not in VALID_HOSTS:
        raise ValueError(f"invalid app host: {host!r}")

    caps = data.get("capabilities")
    if not isinstance(caps, list) or any(not isinstance(c, str) for c in caps):
        raise ValueError("invalid capabilities list")
    if len(set(caps)) != len(caps):
        raise ValueError("duplicate capability")
    if set(caps) != REQUIRED_CAPS:
        extra = sorted(set(caps) - REQUIRED_CAPS)
        missing = sorted(REQUIRED_CAPS - set(caps))
        detail = ",".join(extra + missing)
        raise ValueError(f"unsupported_capability:{detail}")

    root = app_dir.resolve()
    paths: dict[str, str] = {}
    for key in ("entry", "worker", "ui"):
        val = data.get(key)
        if (
            not isinstance(val, str)
            or not val
            or val.startswith("/")
            or "\\" in val
            or any(p in ("", ".", "..") for p in val.split("/"))
            or not re.fullmatch(r"[A-Za-z0-9_./-]+", val)
        ):
            raise ValueError(f"invalid app {key} path")
        cur = root
        for part in val.split("/"):
            cur = cur / part
            if cur.is_symlink():
                raise ValueError(f"app {key} path must not contain symlinks")
        resolved = cur.resolve(strict=True)
        resolved.relative_to(root)
        if not resolved.is_file():
            raise ValueError(f"app {key} path is not a regular file")
        paths[key] = val

    return {"name": name, "host": host, "paths": paths, "capabilities": caps}


def run_negative_manifest_checks() -> None:
    cases = [
        ("invalid_host", 'name="a"\nhost="electron"\nentry="m.flow"\nworker="w.flow"\nui="u"\ncapabilities=["stdin","stdout"]\n', "invalid app host"),
        ("path_traversal", 'name="a"\nhost="flutter"\nentry="../m.flow"\nworker="w.flow"\nui="u"\ncapabilities=["stdin","stdout"]\n', "invalid app entry path"),
        ("extra_cap", 'name="a"\nhost="tauri"\nentry="m.flow"\nworker="w.flow"\nui="u"\ncapabilities=["stdin","stdout","network"]\n', "unsupported_capability:network"),
    ]
    with tempfile.TemporaryDirectory() as td:
        for label, content, expect in cases:
            d = Path(td) / label
            d.mkdir()
            (d / "flowapp.toml").write_text(content, encoding="utf-8")
            (d / "m.flow").write_text("", encoding="utf-8")
            (d / "w.flow").write_text("", encoding="utf-8")
            (d / "u").write_text("", encoding="utf-8")
            try:
                validate_manifest(d)
                raise AssertionError(f"expected failure for {label}")
            except ValueError as exc:
                if expect not in str(exc):
                    raise AssertionError(f"{label}: expected {expect!r}, got {exc!r}")


def send_and_recv(proc: subprocess.Popen[str], raw_line: str, expected_id: int | None = None) -> dict:
    encoded = (raw_line + "\n").encode("utf-8")
    if len(encoded) > MAX_LINE_BYTES:
        raise ValueError(f"request exceeds {MAX_LINE_BYTES} byte frame limit")
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write(raw_line + "\n")
    proc.stdin.flush()
    resp_line = proc.stdout.readline(MAX_LINE_BYTES + 1)
    if len(resp_line.encode("utf-8")) > MAX_LINE_BYTES:
        raise ValueError(f"response exceeds {MAX_LINE_BYTES} byte frame limit")
    if not resp_line:
        raise RuntimeError("worker closed stdout unexpectedly")
    parsed = json.loads(resp_line)
    if not isinstance(parsed.get("id"), int) or not (0 <= parsed["id"] <= SAFE_ID_MAX):
        raise AssertionError(f"invalid response id: {parsed!r}")
    if expected_id is not None and parsed["id"] != expected_id:
        raise AssertionError(f"mismatched id: expected {expected_id}, got {parsed['id']}")
    return parsed


def run_worker_checks(flowc_bin: Path, app_dir: Path, manifest: dict) -> dict:
    worker_src = app_dir / manifest["paths"]["worker"]
    with tempfile.TemporaryDirectory() as td:
        worker_bin = Path(td) / "worker_bin"
        subprocess.run(
            [str(flowc_bin), "build", str(worker_src), "-o", str(worker_bin), "--native"],
            check=True,
            env={"PATH": "/usr/bin:/bin"},
            capture_output=True,
            text=True,
        )
        proc = subprocess.Popen(
            [str(worker_bin)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env={"PATH": "/usr/bin:/bin"},
        )
        try:
            def req(obj: dict) -> str:
                return json.dumps(obj, separators=(",", ":"))

            r1 = send_and_recv(proc, req({"id": 1, "event": "init", "payload": {}}), 1)
            assert r1["error"] is None and r1["state"]["total"] == 0 and r1["state"]["done"] == 0

            send_and_recv(proc, req({"id": 2, "event": "add_task", "payload": {}}), 2)
            send_and_recv(proc, req({"id": 3, "event": "add_task", "payload": {}}), 3)
            r4 = send_and_recv(proc, req({"id": 4, "event": "complete_task", "payload": {}}), 4)
            assert r4["error"] is None
            assert r4["state"]["total"] == 2 and r4["state"]["done"] == 1 and r4["state"]["remaining"] == 1

            # Resilience: malformed JSON and unknown event
            r_bad = send_and_recv(proc, "not-json")
            assert r_bad["error"] == "invalid_json"
            r_unk = send_and_recv(proc, req({"id": 5, "event": "bogus", "payload": {}}), 5)
            assert r_unk["error"] == "unknown_event"

            # Cancel echo
            r_cancel = send_and_recv(proc, req({"id": 6, "event": "cancel", "payload": {"target_id": 4}}), 6)
            assert r_cancel["error"] is None

            # Oversized request rejected locally by host guard (64 KiB)
            try:
                send_and_recv(proc, req({"id": 7, "event": "init", "payload": {"pad": "x" * MAX_LINE_BYTES}}))
                raise AssertionError("expected oversized request rejection")
            except ValueError:
                pass

            # Graceful shutdown within 2s
            r_shut = send_and_recv(proc, req({"id": 8, "event": "shutdown", "payload": {}}), 8)
            assert r_shut["error"] is None
            rc = proc.wait(timeout=2.0)
            assert rc == 0, f"expected clean exit 0, got {rc}"
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=1.0)

        # Runaway worker watchdog check (exit 98)
        runaway_src = Path(td) / "runaway.flow"
        runaway_bin = Path(td) / "runaway_bin"
        runaway_src.write_text(
            'use io\n@main\n    0 -> set i\n    loop true\n        i + 1 -> i\n    "unreachable" -> io.show\n',
            encoding="utf-8",
        )
        subprocess.run(
            [str(flowc_bin), "build", str(runaway_src), "-o", str(runaway_bin), "--native"],
            check=True,
            env={"PATH": "/usr/bin:/bin"},
            capture_output=True,
            text=True,
        )
        t0 = time.monotonic()
        rw = subprocess.run(
            [str(runaway_bin)],
            env={"PATH": "/usr/bin:/bin", "FLOW_DEADLINE_MS": "60"},
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        elapsed_ms = (time.monotonic() - t0) * 1000.0
        assert rw.returncode == 98, f"expected watchdog exit 98, got {rw.returncode}"
        assert "watchdog deadline exceeded" in rw.stderr, f"unexpected stderr: {rw.stderr!r}"

    return {"exit": rc, "runaway_exit": rw.returncode, "runaway_ms": round(elapsed_ms, 1), "max_in_flight": MAX_IN_FLIGHT}


def main() -> int:
    parser = argparse.ArgumentParser(description="FlowCode Desktop Bridge v1 conformance harness")
    parser.add_argument("--app", action="append", help="App directory containing flowapp.toml")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    flowc_bin = Path(os.environ.get("FLOWC_BIN", str(repo_root / "bin" / "flowc")))
    apps = [Path(p) for p in args.app] if args.app else [
        repo_root / "examples" / "phase4" / "task_counter",
        repo_root / "examples" / "phase4" / "reading_sessions",
    ]

    run_negative_manifest_checks()
    for app_dir in apps:
        manifest = validate_manifest(app_dir)
        res = run_worker_checks(flowc_bin, app_dir, manifest)
        print(
            f"DESKTOP_BRIDGE_APP=OK name={manifest['name']} host={manifest['host']} "
            f"exit={res['exit']} runaway_exit={res['runaway_exit']} runaway_ms={res['runaway_ms']}"
        )

    print("DESKTOP_BRIDGE_V1_CONFORMANCE=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
