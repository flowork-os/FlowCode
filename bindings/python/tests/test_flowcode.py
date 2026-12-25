"""End-to-end unit tests for flowcode-py against real FlowCode binaries and libflowcode_ffi.so."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PKG_SRC = Path(__file__).resolve().parents[1] / "src"
REPO_ROOT = Path(__file__).resolve().parents[3]
if str(PKG_SRC) not in sys.path:
    sys.path.insert(0, str(PKG_SRC))

from flowcode import (  # noqa: E402
    BridgeProtocolError,
    CapabilityDeniedError,
    DecodeError,
    DesktopBridgeClient,
    FlowEngine,
    FlowRuntimeError,
    MAX_LINE_BYTES,
    NullPointerError,
    UnsupportedCapabilityError,
    find_ffi_library,
)


def _env() -> dict[str, str]:
    return {"PATH": "/usr/bin:/bin", "FLOW_BIN_DIR": str(REPO_ROOT / "bin")}


def _compile_artifact(src: Path, dst: Path) -> bytes:
    subprocess.run(
        [str(REPO_ROOT / "bin" / "flowc"), "build", str(src), "-o", str(dst)],
        env=_env(),
        check=True,
        capture_output=True,
    )
    return dst.read_bytes()


def _compile_native(src: Path, dst: Path) -> Path:
    subprocess.run(
        [str(REPO_ROOT / "bin" / "flowc"), "build", str(src), "-o", str(dst), "--native"],
        env=_env(),
        check=True,
        capture_output=True,
    )
    return dst


class TestFlowCodePy(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("FLOW_BIN_DIR", str(REPO_ROOT / "bin"))
        cls._td = tempfile.TemporaryDirectory(prefix="fc_pypkg_")
        cls.td = Path(cls._td.name)
        cls.lib_path = Path(
            os.environ.get("FLOWCODE_FFI_LIB")
            or find_ffi_library()
        )
        cls.v1_bc = _compile_artifact(
            REPO_ROOT / "examples" / "phase1" / "01-hello.flow",
            cls.td / "hello.flowc",
        )
        cls.v2_bc = _compile_artifact(
            REPO_ROOT / "examples" / "phase3" / "01-enum-match.flow",
            cls.td / "enum.flowc",
        )
        cls.worker_src = REPO_ROOT / "examples" / "phase4" / "task_counter" / "worker.flow"
        cls.worker_bc = _compile_artifact(cls.worker_src, cls.td / "worker.flowc")
        cls.worker_bin = _compile_native(cls.worker_src, cls.td / "worker")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._td.cleanup()

    def test_abi_v1_v2_call_main(self) -> None:
        with FlowEngine(self.v1_bc, lib_path=self.lib_path, allow_stdout=True, allow_stderr=True) as eng:
            self.assertGreaterEqual(eng.abi_version, 2)
            out, err = eng.call_main()
            self.assertIn(b"FlowCode", out)
            self.assertEqual(err, b"")
        with FlowEngine(self.v2_bc, lib_path=self.lib_path, allow_stdout=True, allow_stderr=True) as eng:
            out, _ = eng.call_main()
            self.assertEqual(out.strip(), b"27")

    def test_abi_v2_call_fn_and_closed_guard(self) -> None:
        with FlowEngine(
            self.worker_bc,
            lib_path=self.lib_path,
            allow_stdin=True,
            allow_stdout=True,
            allow_stderr=True,
        ) as eng:
            res = eng.call_fn("add_task", {})
            data = res.json()
            self.assertIsNone(data["error"])
            self.assertEqual(data["state"]["total"], 1)
            with self.assertRaises(FlowRuntimeError) as ctx:
                eng.call_fn("no_such_event", {})
            self.assertIn("unknown_event", str(ctx.exception))
        with self.assertRaises(NullPointerError):
            eng.call_main()

    def test_negative_capabilities_and_decode(self) -> None:
        with self.assertRaises(CapabilityDeniedError):
            FlowEngine(self.v1_bc, lib_path=self.lib_path, allow_stdout=False)
        with self.assertRaises(UnsupportedCapabilityError):
            FlowEngine(self.worker_bc, lib_path=self.lib_path, allow_stdin=False, allow_stdout=True)
        with self.assertRaises(DecodeError):
            FlowEngine(b"BAD!", lib_path=self.lib_path, allow_stdout=True)

    def test_desktop_bridge_sidecar(self) -> None:
        with DesktopBridgeClient(self.worker_bin) as client:
            r1 = client.call("init")
            self.assertIsNone(r1["error"])
            self.assertEqual(r1["state"]["total"], 0)
            ok = client.call("add_task")
            self.assertIsNone(ok["error"])
            self.assertEqual(ok["state"]["total"], 1)
            bad = client.send_raw("not-json")
            self.assertEqual(bad["error"], "invalid_json")
            unk = client.call("unknown_event", {})
            self.assertEqual(unk["error"], "unknown_event")
            with self.assertRaises(BridgeProtocolError):
                client.send_raw("x" * (MAX_LINE_BYTES + 1))
            rc = client.close()
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
