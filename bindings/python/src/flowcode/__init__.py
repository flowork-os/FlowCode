"""FlowCode Python bindings (`libflowcode_ffi.so` ABI v1/v2 + Desktop Bridge v1)."""
from .bridge import BridgeProtocolError, DesktopBridgeClient, MAX_LINE_BYTES
from .engine import CallResult, FlowEngine, find_ffi_library
from .errors import (
    BudgetExceededError,
    CancelledError,
    CapabilityDeniedError,
    DecodeError,
    FlowCStatus,
    FlowError,
    FlowRuntimeError,
    InvalidUtf8Error,
    NullPointerError,
    UnsupportedCapabilityError,
)

__version__ = "0.1.0"
__all__ = [
    "BridgeProtocolError",
    "BudgetExceededError",
    "CallResult",
    "CancelledError",
    "CapabilityDeniedError",
    "DecodeError",
    "DesktopBridgeClient",
    "FlowCStatus",
    "FlowEngine",
    "FlowError",
    "FlowRuntimeError",
    "InvalidUtf8Error",
    "MAX_LINE_BYTES",
    "NullPointerError",
    "UnsupportedCapabilityError",
    "__version__",
    "find_ffi_library",
]
