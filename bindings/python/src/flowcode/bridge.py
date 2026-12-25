"""Crash-isolated Desktop Bridge v1 NDJSON sidecar client."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Mapping

MAX_LINE_BYTES = 65536
SAFE_ID_MAX = 9007199254740991


class BridgeProtocolError(ValueError):
    """Raised when a Desktop Bridge v1 frame violates framing or size limits."""


class DesktopBridgeClient:
    """Spawns a native FlowCode worker and exchanges compact NDJSON frames over pipes."""

    def __init__(
        self,
        worker_bin: str | Path,
        *,
        env: Mapping[str, str] | None = None,
        args: list[str] | None = None,
    ) -> None:
        self._next_id = 1
        self._proc = subprocess.Popen(
            [str(worker_bin), *(args or [])],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=dict(env) if env is not None else {"PATH": "/usr/bin:/bin"},
        )

    @property
    def returncode(self) -> int | None:
        return self._proc.poll()

    def send_raw(self, raw_line: str) -> dict[str, Any]:
        payload = (raw_line + "\n").encode("utf-8")
        if len(payload) > MAX_LINE_BYTES:
            raise BridgeProtocolError(f"request exceeds {MAX_LINE_BYTES} byte limit")
        if self._proc.stdin is None or self._proc.stdout is None:
            raise RuntimeError("worker pipes closed")
        self._proc.stdin.write(raw_line + "\n")
        self._proc.stdin.flush()
        resp = self._proc.stdout.readline(MAX_LINE_BYTES + 1)
        if len(resp.encode("utf-8")) > MAX_LINE_BYTES:
            raise BridgeProtocolError(f"response exceeds {MAX_LINE_BYTES} byte limit")
        if not resp:
            rc = self._proc.poll()
            raise RuntimeError(f"worker closed stdout unexpectedly (rc={rc})")
        data = json.loads(resp)
        if not isinstance(data, dict):
            raise BridgeProtocolError("response frame must be a JSON object")
        return data

    def call(self, event: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        req_id = self._next_id
        if req_id > SAFE_ID_MAX:
            raise OverflowError("request id exceeded safe integer range")
        self._next_id += 1
        line = json.dumps(
            {"id": req_id, "event": event, "payload": payload or {}},
            separators=(",", ":"),
        )
        return self.send_raw(line)

    def close(self, timeout: float = 2.0) -> int:
        try:
            if self._proc.poll() is not None:
                return int(self._proc.returncode)
            try:
                self.call("shutdown")
                return int(self._proc.wait(timeout=timeout))
            except Exception:
                self._proc.kill()
                return int(self._proc.wait(timeout=1.0))
        finally:
            for stream in (self._proc.stdin, self._proc.stdout, self._proc.stderr):
                if stream is not None and not stream.closed:
                    stream.close()

    def __enter__(self) -> "DesktopBridgeClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
