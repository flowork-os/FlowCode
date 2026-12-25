"""Zero-dependency Python 3 wrapper for FlowCode (`libflowcode_ffi.so` ctypes + Desktop Bridge v1 sidecar)."""
from __future__ import annotations

import ctypes
import json
import subprocess
from enum import IntEnum
from pathlib import Path
from typing import Any

MAX_LINE_BYTES = 65536
SAFE_ID_MAX = 9007199254740991


class FlowCStatus(IntEnum):
    OK = 0
    NULL_POINTER = 1
    INVALID_UTF8 = 2
    DECODE_ERROR = 3
    CAPABILITY_DENIED = 4
    RUNTIME_ERROR = 5
    CANCELLED = 6
    BUDGET_EXCEEDED = 7
    UNSUPPORTED_CAP = -101


class FlowError(RuntimeError):
    def __init__(self, status: int, message: str = "") -> None:
        self.status = status
        super().__init__(f"FlowCode error (status={status}): {message}" if message else f"FlowCode error (status={status})")


class _FlowCBuffer(ctypes.Structure):
    _fields_ = [
        ("ptr", ctypes.POINTER(ctypes.c_uint8)),
        ("len", ctypes.c_size_t),
        ("cap", ctypes.c_size_t),
    ]


class FlowEngine:
    """In-process FlowCode `.flowc` engine backed by `libflowcode_ffi.so` (1 handle per thread)."""

    def __init__(
        self,
        lib_path: str | Path,
        artifact: bytes,
        *,
        project_root: str | None = None,
        allow_stdin: bool = False,
        allow_stdout: bool = False,
        allow_stderr: bool = False,
        allow_clock: bool = False,
        allow_filesystem: bool = False,
        step_budget: int = 0,
    ) -> None:
        self._lib = ctypes.CDLL(str(lib_path))
        self._configure_signatures()
        self._handle = ctypes.c_void_p()

        buf = (ctypes.c_uint8 * len(artifact)).from_buffer_copy(artifact) if artifact else None
        root_b = project_root.encode("utf-8") if project_root is not None else None
        if allow_stdin:
            st = self._lib.flow_engine_new_from_artifact_v2(
                buf,
                len(artifact),
                root_b,
                True,
                allow_stdout,
                allow_stderr,
                allow_clock,
                allow_filesystem,
                step_budget,
                ctypes.byref(self._handle),
            )
        else:
            st = self._lib.flow_engine_new_from_artifact(
                buf,
                len(artifact),
                root_b,
                allow_stdout,
                allow_stderr,
                allow_clock,
                allow_filesystem,
                step_budget,
                ctypes.byref(self._handle),
            )
        if st != FlowCStatus.OK:
            raise FlowError(int(st), "flow_engine_new_from_artifact failed")

    def _configure_signatures(self) -> None:
        self._lib.flow_ffi_abi_version.restype = ctypes.c_uint32
        self._lib.flow_ffi_abi_version.argtypes = []

        self._lib.flow_engine_new_from_artifact.restype = ctypes.c_int
        self._lib.flow_engine_new_from_artifact.argtypes = [
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_size_t,
            ctypes.c_char_p,
            ctypes.c_bool,
            ctypes.c_bool,
            ctypes.c_bool,
            ctypes.c_bool,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_void_p),
        ]

        self._lib.flow_engine_new_from_artifact_v2.restype = ctypes.c_int
        self._lib.flow_engine_new_from_artifact_v2.argtypes = [
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_size_t,
            ctypes.c_char_p,
            ctypes.c_bool,
            ctypes.c_bool,
            ctypes.c_bool,
            ctypes.c_bool,
            ctypes.c_bool,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_void_p),
        ]

        self._lib.flow_engine_call_main.restype = ctypes.c_int
        self._lib.flow_engine_call_main.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(_FlowCBuffer),
            ctypes.POINTER(_FlowCBuffer),
        ]

        self._lib.flow_engine_call_fn.restype = ctypes.c_int
        self._lib.flow_engine_call_fn.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_size_t,
            ctypes.POINTER(_FlowCBuffer),
            ctypes.POINTER(_FlowCBuffer),
            ctypes.POINTER(_FlowCBuffer),
        ]

        self._lib.flow_engine_last_error.restype = ctypes.c_char_p
        self._lib.flow_engine_last_error.argtypes = [ctypes.c_void_p]

        self._lib.flow_buffer_free.restype = None
        self._lib.flow_buffer_free.argtypes = [_FlowCBuffer]

        self._lib.flow_engine_free.restype = None
        self._lib.flow_engine_free.argtypes = [ctypes.c_void_p]

    @property
    def abi_version(self) -> int:
        return int(self._lib.flow_ffi_abi_version())

    def call_main(self) -> tuple[bytes, bytes]:
        if not self._handle:
            raise FlowError(FlowCStatus.NULL_POINTER, "engine already closed")
        out_buf = _FlowCBuffer()
        err_buf = _FlowCBuffer()
        try:
            st = self._lib.flow_engine_call_main(
                self._handle, ctypes.byref(out_buf), ctypes.byref(err_buf)
            )
            if st != FlowCStatus.OK:
                raw_err = self._lib.flow_engine_last_error(self._handle)
                raise FlowError(int(st), raw_err.decode("utf-8", errors="replace") if raw_err else "")
            stdout = ctypes.string_at(out_buf.ptr, out_buf.len) if out_buf.ptr and out_buf.len else b""
            stderr = ctypes.string_at(err_buf.ptr, err_buf.len) if err_buf.ptr and err_buf.len else b""
            return stdout, stderr
        finally:
            self._lib.flow_buffer_free(out_buf)
            self._lib.flow_buffer_free(err_buf)

    def call_fn(self, fn_name: str, args: dict[str, Any] | None = None) -> tuple[bytes, bytes, bytes]:
        if not self._handle:
            raise FlowError(FlowCStatus.NULL_POINTER, "engine already closed")
        raw_args = json.dumps(args or {}, separators=(",", ":")).encode("utf-8") if args is not None else b""
        args_buf = (ctypes.c_uint8 * len(raw_args)).from_buffer_copy(raw_args) if raw_args else None
        res_buf = _FlowCBuffer()
        out_buf = _FlowCBuffer()
        err_buf = _FlowCBuffer()
        try:
            st = self._lib.flow_engine_call_fn(
                self._handle,
                fn_name.encode("utf-8"),
                args_buf,
                len(raw_args),
                ctypes.byref(res_buf),
                ctypes.byref(out_buf),
                ctypes.byref(err_buf),
            )
            if st != FlowCStatus.OK:
                raw_err = self._lib.flow_engine_last_error(self._handle)
                raise FlowError(int(st), raw_err.decode("utf-8", errors="replace") if raw_err else "")
            result = ctypes.string_at(res_buf.ptr, res_buf.len) if res_buf.ptr and res_buf.len else b""
            stdout = ctypes.string_at(out_buf.ptr, out_buf.len) if out_buf.ptr and out_buf.len else b""
            stderr = ctypes.string_at(err_buf.ptr, err_buf.len) if err_buf.ptr and err_buf.len else b""
            return result, stdout, stderr
        finally:
            self._lib.flow_buffer_free(res_buf)
            self._lib.flow_buffer_free(out_buf)
            self._lib.flow_buffer_free(err_buf)

    def close(self) -> None:
        if getattr(self, "_handle", None) and self._handle.value:
            self._lib.flow_engine_free(self._handle)
            self._handle = ctypes.c_void_p()

    def __enter__(self) -> "FlowEngine":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


class DesktopBridgeClient:
    """Crash-isolated NDJSON sidecar client following `doc/DESKTOP_BRIDGE_V1.md`."""

    def __init__(self, worker_bin: str | Path) -> None:
        self._next_id = 1
        self._proc = subprocess.Popen(
            [str(worker_bin)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env={"PATH": "/usr/bin:/bin"},
        )

    def send_raw(self, raw_line: str) -> dict[str, Any]:
        payload = (raw_line + "\n").encode("utf-8")
        if len(payload) > MAX_LINE_BYTES:
            raise ValueError(f"request exceeds {MAX_LINE_BYTES} byte limit")
        assert self._proc.stdin is not None and self._proc.stdout is not None
        self._proc.stdin.write(raw_line + "\n")
        self._proc.stdin.flush()
        resp = self._proc.stdout.readline(MAX_LINE_BYTES + 1)
        if len(resp.encode("utf-8")) > MAX_LINE_BYTES:
            raise ValueError(f"response exceeds {MAX_LINE_BYTES} byte limit")
        if not resp:
            raise RuntimeError("worker closed stdout unexpectedly")
        return json.loads(resp)

    def send(self, event: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        req_id = self._next_id
        if req_id > SAFE_ID_MAX:
            raise OverflowError("request id exceeded safe integer range")
        self._next_id += 1
        line = json.dumps({"id": req_id, "event": event, "payload": payload or {}}, separators=(",", ":"))
        return self.send_raw(line)

    def close(self) -> int:
        if self._proc.poll() is not None:
            return int(self._proc.returncode)
        try:
            self.send("shutdown")
            return int(self._proc.wait(timeout=2.0))
        except Exception:
            self._proc.kill()
            return int(self._proc.wait(timeout=1.0))

    def __enter__(self) -> "DesktopBridgeClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
