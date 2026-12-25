# `flowcode-py` (PI-3.2)

Zero-dependency Python 3.10+ package wrapping FlowCode's two host boundaries:

1. **In-process C ABI v1/v2** (`FlowEngine` over `libflowcode_ffi.so.1.1.0`) — supports `call_main()`, opt-in `allow_stdin`, `call_fn(event, payload)`, typed `FlowError` subclasses, and context-manager cleanup.
2. **Crash-isolated NDJSON sidecar** (`DesktopBridgeClient` over `doc/DESKTOP_BRIDGE_V1.md`) — enforces the `64 KiB` frame guard, safe integer IDs, clean `shutdown`, and exit-code reporting (`98` on runaway step-budget stop).

## Build FFI library & run tests

```bash
make -C ../../tools/ffi_runtime
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

> Keep core `compiler_fc/` and `bin/` zero-dependency: this package lives strictly outside the compiler toolchain.
