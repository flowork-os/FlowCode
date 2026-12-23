# FlowCode Desktop Bridge — JSON IPC Protocol v1

Canonical newline-delimited JSON (NDJSON) message contract shared between the reusable C++/Slint host and compiled FlowCode workers. The task-counter and reading-sessions examples implement this same bridge.

## Transport & Framing

- **Transport:** Host `stdin`/`stdout` pipes; the host uses non-blocking pipe I/O from a Slint timer so worker activity does not block the UI event loop.
- **Encoding:** UTF-8, one compact JSON object per line terminated by `\n`.
- **UI Frame Budget:** Each request carries a monotonically increasing positive safe JSON integer `id` (1 through 9007199254740991) for response correlation. The host limits outstanding requests to 32 and rejects worker response lines larger than 64 KiB.
- **Capabilities:** `flowapp.toml` declares `["stdin", "stdout"]`, required by the worker's request/response pipes, and the package capability mask must be exactly `12` (bits 2 and 3). The sample app controller rejects mismatched package masks, missing manifest capabilities, and additional capabilities with an `unsupported_capability:<name>` diagnostic. These checks are not an OS sandbox; the native worker runs with the invoking user's privileges.

## Shared Slint Bridge v1

The host loads the UI file named in `flowapp.toml`. A compatible component declares integer properties `total` and `done`, string properties `summary` and `error`, and zero-argument callbacks `add_task`, `complete_task`, and `close_app`. The host maps the first two callbacks to worker events, maps close to graceful `shutdown`, updates the four properties from worker responses, and displays structured errors in `error`. Apps may customize their component title, labels, and summary text; worker logic stays in FlowCode.

## Request Envelope (Host → FlowCode Worker)

```json
{"id":1,"event":"init","payload":{}}
{"id":2,"event":"add_task","payload":{}}
{"id":3,"event":"complete_task","payload":{}}
{"id":4,"event":"cancel","payload":{"target_id":2}}
{"id":5,"event":"shutdown","payload":{}}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | Positive safe JSON integer | Yes | Monotonically increasing request identifier |
| `event` | `string` | Yes | Action name (`init`, `add_task`, `complete_task`, `summary`, `cancel`, `shutdown`) |
| `payload` | `object` | Yes | Event-specific arguments (`{}` when empty) |

## Response Envelope (FlowCode Worker → Host)

Success snapshot:

```json
{"id":2,"state":{"total":1,"done":0,"remaining":1,"summary":"total=1 done=0 remaining=1"},"error":null}
```

Structured failure snapshot:

```json
{"id":9,"state":null,"error":"unknown_event:bogus"}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | Positive safe JSON integer | Yes | Matches the originating request `id` |
| `state` | `object \| null` | Yes | Bridge v1 state snapshot with the fields below |
| `error` | `string \| null` | Yes | `null` on success; structured diagnostic string on failure |

## State Schema (Bridge v1)

| Field | FlowCode Type | JSON Type | Invariant |
|---|---|---|---|
| `total` | `int` | `integer` | `>= 0` |
| `done` | `int` | `integer` | `0 <= done <= total` |
| `remaining` | `int` | `integer` | `total - done` |
| `summary` | `string` | `string` | App-defined display text; the task-counter sample uses `"total=$total done=$done remaining=$remaining"` |

## Lifecycle & Shutdown Guarantees

1. The app controller validates the package capability mask and relative `entry`, `worker`, and `ui` manifest paths before installation or launch; the host compiles and spawns the declared worker. These manifest checks do not restrict OS privileges.
2. Host sends `init` (`id: 1`) and renders initial snapshot once received.
3. Invalid or unrecognized lines produce structured `invalid_json` or `unknown_event` errors without crashing the worker.
4. On window close, host sends `shutdown`, waits up to two seconds for exit code `0`, and terminates and reaps a worker that does not exit in time.
