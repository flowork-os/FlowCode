# Python Interop Example (`PI-1.1`)

Zero-dependency Python 3 integration supporting both:
1. **In-process `ctypes`** via `libflowcode_ffi.so` (`FlowEngine`).
2. **Crash-isolated NDJSON sidecar** via `DesktopBridgeClient` (`doc/DESKTOP_BRIDGE_V1.md`).

```sh
python3 test_interop.py
```
