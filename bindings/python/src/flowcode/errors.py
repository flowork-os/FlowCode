"""Status codes and typed exceptions for FlowCode Python bindings."""
from __future__ import annotations

from enum import IntEnum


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
    """Base error raised by FlowCode runtime and bridge operations."""

    def __init__(self, status: int, message: str = "") -> None:
        self.status = int(status)
        detail = f" ({message})" if message else ""
        super().__init__(f"FlowCode error status={self.status}{detail}")


class NullPointerError(FlowError):
    pass


class InvalidUtf8Error(FlowError):
    pass


class DecodeError(FlowError):
    pass


class CapabilityDeniedError(FlowError):
    pass


class FlowRuntimeError(FlowError):
    pass


class CancelledError(FlowError):
    pass


class BudgetExceededError(FlowError):
    pass


class UnsupportedCapabilityError(FlowError):
    pass


_STATUS_TO_EXC: dict[int, type[FlowError]] = {
    FlowCStatus.NULL_POINTER: NullPointerError,
    FlowCStatus.INVALID_UTF8: InvalidUtf8Error,
    FlowCStatus.DECODE_ERROR: DecodeError,
    FlowCStatus.CAPABILITY_DENIED: CapabilityDeniedError,
    FlowCStatus.RUNTIME_ERROR: FlowRuntimeError,
    FlowCStatus.CANCELLED: CancelledError,
    FlowCStatus.BUDGET_EXCEEDED: BudgetExceededError,
    FlowCStatus.UNSUPPORTED_CAP: UnsupportedCapabilityError,
}


def raise_for_status(status: int, message: str = "") -> None:
    if int(status) == FlowCStatus.OK:
        return
    cls = _STATUS_TO_EXC.get(int(status), FlowError)
    raise cls(int(status), message)
