#!/usr/bin/env python3
"""Live test verifying Python <-> FlowCode via both `libflowcode_ffi.so` (ctypes) and NDJSON sidecar."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

from flowcode_py import DesktopBridgeClient, FlowCStatus, FlowEngine, FlowError

REPO_ROOT = Path(__file__).resolve().parents[3]
FFI_DIR = REPO_ROOT / "tools" / "ffi_runtime"
FLOWC = REPO_ROOT / "bin" / "flowc"


def main() -> None:
    os.environ["FLOW_BIN_DIR"] = str(REPO_ROOT / "bin")
    with tempfile.TemporaryDirectory(prefix="fc_py_interop_") as td:
        out_dir = Path(td)
        subprocess.run(
            ["make", "-s", "-C", str(FFI_DIR), f"OUT_DIR={out_dir}", "all"],
            check=True,
        )
        lib_so = out_dir / "libflowcode_ffi.so"

        hello_fc = out_dir / "hello.flowc"
        enum_fc = out_dir / "enum.flowc"
        subprocess.run(
            [str(FLOWC), str(REPO_ROOT / "examples/phase1/01-hello.flow"), str(hello_fc)],
            check=True,
            env={"PATH": "/usr/bin:/bin", "FLOW_BIN_DIR": str(REPO_ROOT / "bin")},
            capture_output=True,
        )
        subprocess.run(
            [str(FLOWC), str(REPO_ROOT / "examples/phase3/01-enum-match.flow"), str(enum_fc)],
            check=True,
            env={"PATH": "/usr/bin:/bin", "FLOW_BIN_DIR": str(REPO_ROOT / "bin")},
            capture_output=True,
        )

        # 1. FLWC v1 & v2 execution via ctypes (ABI v2)
        with FlowEngine(lib_so, hello_fc.read_bytes(), project_root=".", allow_stdout=True, allow_stderr=True) as eng:
            assert eng.abi_version == 2
            stdout, stderr = eng.call_main()
            assert b"FlowCode" in stdout
            assert stderr == b""

        with FlowEngine(lib_so, enum_fc.read_bytes(), project_root=".", allow_stdout=True, allow_stderr=True) as eng:
            stdout, _ = eng.call_main()
            assert b"27" in stdout

        # 2. Default-deny capability & corrupt artifact negative checks
        try:
            FlowEngine(lib_so, hello_fc.read_bytes())
            raise AssertionError("expected capability denial")
        except FlowError as exc:
            assert exc.status == FlowCStatus.CAPABILITY_DENIED

        try:
            FlowEngine(lib_so, b"corrupt-bytes", allow_stdout=True)
            raise AssertionError("expected decode error")
        except FlowError as exc:
            assert exc.status == FlowCStatus.DECODE_ERROR

        # 3. Crash-isolated NDJSON sidecar worker via DesktopBridgeClient
        worker_bin = out_dir / "task_counter_worker"
        subprocess.run(
            [str(FLOWC), "build", str(REPO_ROOT / "examples/phase4/task_counter/worker.flow"), "-o", str(worker_bin), "--native"],
            check=True,
            env={"PATH": "/usr/bin:/bin"},
            capture_output=True,
        )
        with DesktopBridgeClient(worker_bin) as client:
            r1 = client.send("init")
            assert r1["error"] is None and r1["state"]["total"] == 0
            client.send("add_task")
            client.send("add_task")
            r4 = client.send("complete_task")
            assert r4["state"] == {"total": 2, "done": 1, "remaining": 1, "summary": "total=2 done=1 remaining=1"}
            r_bad = client.send_raw("not-json")
            assert r_bad["error"] == "invalid_json"
            r_unk = client.send("bogus")
            assert r_unk["error"] == "unknown_event"
            rc = client.close()
            assert rc == 0

        # 4. ABI v2 named-function dispatch via ctypes (in-process API over worker.flowc)
        worker_fc = out_dir / "worker.flowc"
        subprocess.run(
            [str(FLOWC), str(REPO_ROOT / "examples/phase4/task_counter/worker.flow"), str(worker_fc)],
            check=True,
            env={"PATH": "/usr/bin:/bin", "FLOW_BIN_DIR": str(REPO_ROOT / "bin")},
            capture_output=True,
        )
        with FlowEngine(
            lib_so,
            worker_fc.read_bytes(),
            project_root=".",
            allow_stdin=True,
            allow_stdout=True,
            allow_stderr=True,
        ) as weng:
            res_bytes, _, _ = weng.call_fn("add_task", {})
            parsed = json.loads(res_bytes.decode("utf-8"))
            assert parsed["error"] is None and parsed["state"]["total"] == 1
            try:
                weng.call_fn("bogus", {})
                raise AssertionError("expected unknown_event error")
            except FlowError as exc:
                assert exc.status == FlowCStatus.RUNTIME_ERROR and "unknown_event" in str(exc)

    print("INTEROP_PYTHON=PASS ctypes_v1=OK ctypes_v2=OK call_fn=OK neg=3/3 sidecar=OK")


if __name__ == "__main__":
    main()
