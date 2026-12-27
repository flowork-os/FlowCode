#!/usr/bin/env python3
from pathlib import Path
import subprocess
import sys


root = Path(__file__).resolve().parents[1]
python = sys.executable

conformance = subprocess.run(
    [python, str(root / "scripts" / "conformance.py")],
    cwd=root,
    capture_output=True,
    text=True,
    timeout=180,
)
if conformance.returncode != 0:
    raise SystemExit(conformance.stdout + conformance.stderr)
if "FLOWCODE_CONFORMANCE=PASS" not in conformance.stdout:
    raise SystemExit("FlowCode conformance did not report PASS")
if "WASM_CLOSURES=OK" not in conformance.stdout:
    raise SystemExit("WASM closure lifecycle suite did not report OK")
if "DEBUG_VM_PARITY=OK" not in conformance.stdout:
    raise SystemExit("Native/VM debugger parity suite did not report OK")

removal = subprocess.run(
    [python, str(root.parent / "floworkos" / "scripts" / "test-wasm-callback-removal.py")],
    cwd=root,
    capture_output=True,
    text=True,
    timeout=30,
)
if removal.returncode != 0:
    raise SystemExit(removal.stdout + removal.stderr)
if "WASM callback map removal lifecycle: PASS" not in removal.stdout:
    raise SystemExit("WASM callback removal lifecycle did not report PASS")

call_frame = root / "examples" / "wasm_selfhosted" / "closure_gc_call_frame.flow"
wasm_out = Path("/tmp") / "closure_gc_call_frame_acceptance.wasm"
build = subprocess.run(
    [str(root / "bin" / "flow_wasm"), str(call_frame), str(wasm_out)],
    cwd=root,
    capture_output=True,
    text=True,
    timeout=30,
)
if build.returncode != 0:
    raise SystemExit(build.stdout + build.stderr)

runner = root / "examples" / "wasm_selfhosted" / "run.mjs"
run = subprocess.run(
    ["node", str(runner), str(wasm_out)],
    cwd=root,
    capture_output=True,
    text=True,
    timeout=30,
)
if run.returncode != 0:
    raise SystemExit(run.stdout + run.stderr)
if '"rc":0,"out":["12","12"]' not in run.stdout:
    raise SystemExit("Direct/piped callback call-frame lifecycle mismatch")

print("CLOSURE_LIFECYCLE_PARITY=PASS")
