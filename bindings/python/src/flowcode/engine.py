"""In-process ctypes binding for FlowCode C Embedding ABI v1/v2 (`libflowcode_ffi.so`)."""
from __future__ import annotations

import ctypes
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import FlowCStatus, NullPointerError, raise_for_status

ABI_MIN_VERSION = 1


class _FlowCBuffer(ctypes.Structure):
    _fields_ = [
        ("ptr", ctypes.POINTER(ctypes.c_uint8)),
        ("len", ctypes.c_size_t),
        ("cap", ctypes.c_size_t),
    ]


@dataclass(frozen=True)
class CallResult:
    """Result returned by `FlowEngine.call_fn`."""

    result_raw: bytes
    stdout: bytes
    stderr: bytes

    def json(self) -> Any:
        if not self.result_raw:
            return None
        return json.loads(self.result_raw.decode("utf-8"))


def find_ffi_library(explicit_path: str | Path | None = None) -> Path:
    """Locate `libflowcode_ffi.so` via explicit path, env var, or repo build output."""
    candidates: list[Path] = []
    if explicit_path is not None:
        return Path(explicit_path)
    env_path = os.environ.get("FLOWCODE_FFI_LIB")
    if env_path:
        candidates.append(Path(env_path))
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidates.append(parent / "tools" / "ffi_runtime" / "build" / "libflowcode_ffi.so")
        candidates.append(parent / "tools" / "ffi_runtime" / "libflowcode_ffi.so")
    candidates.append(Path("libflowcode_ffi.so"))
    for c in candidates:
        if c.exists():
            return c
    raise FileNotFoundError(
        "libflowcode_ffi.so not found; pass lib_path=..., set FLOWCODE_FFI_LIB, "
        "or build via `make -C tools/ffi_runtime`."
    )


class FlowEngine:
    """Opaque in-process FlowCode `.flowc` engine (1 handle per thread)."""

    def __init__(
        self,
        artifact: bytes,
        *,
        lib_path: str | Path | None = None,
        project_root: str | None = None,
        allow_stdin: bool = False,
        allow_stdout: bool = False,
        allow_stderr: bool = False,
        allow_clock: bool = False,
        allow_filesystem: bool = False,
        step_budget: int = 0,
    ) -> None:
        resolved = find_ffi_library(lib_path)
        self._lib = ctypes.CDLL(str(resolved))
        self._configure_signatures()
        self._handle = ctypes.c_void_p()

        buf = (ctypes.c_uint8 * len(artifact)).from_buffer_copy(artifact) if artifact else None
        root_b = project_root.encode("utf-8") if project_root is not None else None
        abi = self.abi_version
        if abi < ABI_MIN_VERSION:
            raise_for_status(FlowCStatus.RUNTIME_ERROR, f"unsupported ABI version {abi}")

        if allow_stdin:
            if abi < 2:
                raise_for_status(FlowCStatus.UNSUPPORTED_CAP, "allow_stdin requires ABI v2")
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
        raise_for_status(st, "flow_engine_new_from_artifact failed")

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

        if hasattr(self._lib, "flow_engine_new_from_artifact_v2"):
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

        if hasattr(self._lib, "flow_engine_call_fn"):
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

    @property
    def closed(self) -> bool:
        return not (getattr(self, "_handle", None) and self._handle.value)

    def _last_error(self) -> str:
        raw = self._lib.flow_engine_last_error(self._handle)
        return raw.decode("utf-8", errors="replace") if raw else ""

    def _copy_buf(self, buf: _FlowCBuffer) -> bytes:
        if buf.ptr and buf.len:
            return ctypes.string_at(buf.ptr, buf.len)
        return b""

    def call_main(self) -> tuple[bytes, bytes]:
        if self.closed:
            raise NullPointerError(FlowCStatus.NULL_POINTER, "engine already closed")
        out_buf = _FlowCBuffer()
        err_buf = _FlowCBuffer()
        try:
            st = self._lib.flow_engine_call_main(
                self._handle, ctypes.byref(out_buf), ctypes.byref(err_buf)
            )
            raise_for_status(st, self._last_error())
            return self._copy_buf(out_buf), self._copy_buf(err_buf)
        finally:
            self._lib.flow_buffer_free(out_buf)
            self._lib.flow_buffer_free(err_buf)

    def call_fn(self, fn_name: str, args: Any = None) -> CallResult:
        if self.closed:
            raise NullPointerError(FlowCStatus.NULL_POINTER, "engine already closed")
        if self.abi_version < 2:
            raise_for_status(FlowCStatus.UNSUPPORTED_CAP, "call_fn requires ABI v2")
        if args is None:
            raw_args = b""
        elif isinstance(args, (bytes, bytearray)):
            raw_args = bytes(args)
        else:
            raw_args = json.dumps(args, separators=(",", ":")).encode("utf-8")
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
            raise_for_status(st, self._last_error())
            return CallResult(
                result_raw=self._copy_buf(res_buf),
                stdout=self._copy_buf(out_buf),
                stderr=self._copy_buf(err_buf),
            )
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
