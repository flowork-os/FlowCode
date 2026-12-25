# FlowCode Desktop Bridge Specification v1 (Host-Agnostic)

Canonical **newline-delimited JSON (NDJSON)** worker contract shared across every FlowCode desktop GUI host:
- **Slint (C++20)** — primary bundled Flowork OS host (`examples/phase4/task_counter_host/`)
- **Flutter (Dart)** — opt-in external sidecar host (`FT-F1`, see [FLUTTER_TAURI_ROADMAP.md](./FLUTTER_TAURI_ROADMAP.md))
- **Tauri v2 (Rust + WebView)** — opt-in external `externalBin` sidecar host (`FT-T1`, see [FLUTTER_TAURI_ROADMAP.md](./FLUTTER_TAURI_ROADMAP.md))

This document generalizes `examples/phase4/task_counter/IPC_PROTOCOL.md` without changing its wire format.

---

## 1. Transport, Framing & Limits

| Rule | Locked v1 Value |
|---|---|
| Transport | Child process `stdin` / `stdout` pipes (non-blocking I/O or background thread/isolate so UI never stalls) |
| Encoding | UTF-8, one compact JSON object per line terminated by `\n` |
| Request `id` | Positive safe JSON integer (`1`..`9007199254740991`), monotonically increasing |
| Max in-flight requests | `32` (host rejects or queues excess requests) |
| Max line size | `65536` bytes (`64 KiB`) — host rejects oversized lines without unbounded buffering |
| Required capabilities | `["stdin", "stdout"]` (`FLPK` capability mask **`12`**, bits 2 and 3) |
| Graceful shutdown timeout | `2000 ms` after sending `shutdown` (expect exit code `0`, otherwise terminate & reap) |
| Runaway step-budget exit | `98` (`FLOW_DEADLINE_MS` / `FLOW_MAX_STEPS` watchdog; host reports failure without freezing UI) |

> **Security note:** Manifest capability checks and `FLPK` v2 Ed25519 signature verification prove publisher provenance and preflight intent only; they are **not** an OS sandbox.

---

## 2. Manifest Schema (`flowapp.toml`)

```toml
name = "task_counter"
version = "0.1.0"
host = "slint"            # Optional: "slint" (default) | "flutter" | "tauri"
entry = "main.flow"       # Safe relative path, no symlinks or ".."
worker = "worker.flow"    # Safe relative path to NDJSON worker source
ui = "ui/app.slint"       # Host-specific UI entry path
capabilities = ["stdin", "stdout"]
```

- When `host` is omitted, loaders treat it as `"slint"` for full backward compatibility.
- Hosts must reject any unknown `host` value and any manifest whose `host` does not match the launcher's supported host (e.g., `appctl.sh` rejects non-`"slint"` manifests).
- All path fields (`entry`, `worker`, `ui`) must be non-empty relative paths without `\`, `.`, `..`, or symlinks.

---

## 3. Message Envelopes

### Host → Worker (Request)
```json
{"id":1,"event":"init","payload":{}}
{"id":2,"event":"add_task","payload":{}}
{"id":3,"event":"complete_task","payload":{}}
{"id":4,"event":"cancel","payload":{"target_id":2}}
{"id":5,"event":"shutdown","payload":{}}
```

### Worker → Host (Response)
Success:
```json
{"id":2,"state":{"total":1,"done":0,"remaining":1,"summary":"total=1 done=0 remaining=1"},"error":null}
```
Structured error (must not crash the worker):
```json
{"id":9,"state":null,"error":"unknown_event"}
{"id":0,"state":null,"error":"invalid_json"}
```

---

## 4. Conformance Verification (`scripts/check_desktop_bridge.py`)

Any host adapter or FlowCode worker implementing Desktop Bridge v1 must pass:
```sh
python3 scripts/check_desktop_bridge.py --app examples/phase4/task_counter
```
Checks performed:
1. `flowapp.toml` schema validation (`host` allowlist, relative paths, exact `capabilities = ["stdin", "stdout"]`).
2. Negative manifest tests (invalid `host`, path traversal `..`, extra capability).
3. Native worker compile via `bin/flowc --native`.
4. Positive sequence (`init` → `add_task` × 2 → `complete_task` → `cancel` → `shutdown` exit `0`).
5. Negative IPC resilience (`invalid_json`, `unknown_event`).
6. Oversized line guard (`> 64 KiB` rejected cleanly by host framing rule).
7. Runaway worker watchdog (`FLOW_DEADLINE_MS=60` exits `98` without stalling host).
