# FlowCode CLI Application Starter

This starter is a small native Linux command-line application written entirely
in FlowCode. It demonstrates a reusable project layout, argument validation,
unit tests, native compilation, and deterministic packaging without adding
third-party dependencies.

## Requirements

Use the shipped FlowCode toolchain on Linux x86-64. No Rust, C++, GUI host, or
external runtime is needed for this CLI application.

## Development

From the repository root:

```sh
./bin/flow fmt --check examples/apps/cli-starter/src/main.flow
./bin/flow fmt --check examples/apps/cli-starter/src/task_summary.flow
./bin/flow check examples/apps/cli-starter/src/main.flow
./bin/flow test examples/apps/cli-starter/src/task_summary.flow --json
./bin/flow run examples/apps/cli-starter/src/main.flow -- 5 2
```

The app accepts two non-negative integers: total tasks and completed tasks.
Completed tasks may not exceed the total.

## Build and run a standalone executable

```sh
./bin/flow build examples/apps/cli-starter/src/main.flow \
  -o /tmp/task-summary --native
/tmp/task-summary 5 2
```

Expected output:

```text
Tasks: 5 total, 2 complete, 3 remaining
```

## Package, verify, and unpack

```sh
./bin/flow pkg pack examples/apps/cli-starter \
  -o /tmp/task-summary.flowpkg \
  --name task-summary \
  --version 0.1.0 \
  --entry src/main.flow \
  --caps 88
./bin/flow pkg verify /tmp/task-summary.flowpkg
./bin/flow pkg unpack /tmp/task-summary.flowpkg /tmp/task-summary-unpacked
```

The package capability mask `88` records stdout (`8`), stderr (`16`), and CLI
arguments (`64`). It is package metadata, not an OS sandbox or publisher
authentication. The current CLI package tool does not install or launch this
package; run the built executable directly.

Run the end-to-end acceptance check from the repository root:

```sh
sh scripts/check_cli_starter.sh
```
