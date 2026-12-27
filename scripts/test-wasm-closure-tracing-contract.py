#!/usr/bin/env python3
from pathlib import Path

root = Path(__file__).resolve().parents[1]
contract = root / "doc" / "WASM_CLOSURE_TRACING_V1.md"
roadmap = root / "doc" / "ROADMAP.md"

text = contract.read_text(encoding="utf-8")
roadmap_text = roadmap.read_text(encoding="utf-8")

required_contract = (
    "closure local",
    "closure parameter",
    "Call-Frame Roots",
    "Direct and Piped Calls",
    "deterministic scope exit",
    "nested frame",
    "Frame roots",
    "Ownership and Lifecycle Contract",
    "root release",
    "callback removal",
    "stale handle",
    "Tracing Implementation Boundary",
    "wasm_list",
    "wasm_map",
    "generation-tagged closure handle",
    "bounded",
    "stale handle",
)
for phrase in required_contract:
    assert phrase in text, f"missing contract phrase: {phrase}"

assert "025.9.D2" not in roadmap_text
assert "025.9.D3" not in roadmap_text
assert "025.9.D4" not in roadmap_text
assert "025.9.D5" not in roadmap_text
assert "025.9.E1" not in roadmap_text
assert "025.9.E2" not in roadmap_text

print("WASM_CLOSURE_TRACING_CONTRACT=PASS")
