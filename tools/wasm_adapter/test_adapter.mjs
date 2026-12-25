import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {
  ERR_UNSUPPORTED_CAP,
  FlowWasmUnsupportedCapError,
  instantiateFlowWasm,
} from "./flowcode_wasm.mjs";

const dir = import.meta.dirname;
const repoRoot = path.resolve(dir, "../..");
const flowWasm = path.join(repoRoot, "bin/flow_wasm");
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "fc_wasm_adapter_"));

try {
  const helloWasm = path.join(tmpDir, "hello.wasm");
  const capWasm = path.join(tmpDir, "cap_deny.wasm");

  execFileSync(flowWasm, [path.join(repoRoot, "examples/wasm_selfhosted/hello.flow"), helloWasm], {
    env: { PATH: "/usr/bin:/bin" },
  });
  execFileSync(flowWasm, [path.join(repoRoot, "examples/wasm_selfhosted/cap_deny.flow"), capWasm], {
    env: { PATH: "/usr/bin:/bin" },
  });

  // 1. Pure compute execution
  const helloRunner = await instantiateFlowWasm(fs.readFileSync(helloWasm));
  const helloRes = helloRunner.runMain();
  assert.equal(helloRes.rc, 0);
  assert.equal(helloRes.capDenied, null);
  assert.deepEqual(helloRes.out, ["FLOW_WASM_OK", "13", "55", "BRANCH_OK"]);

  // 2. Default-deny capability returns -101
  const capRunner = await instantiateFlowWasm(fs.readFileSync(capWasm));
  const capRes = capRunner.runMain();
  assert.equal(capRes.rc, ERR_UNSUPPORTED_CAP);
  assert.equal(capRes.capDenied, "fs.read");
  assert.deepEqual(capRes.out, []);

  // 3. Optional strict throw mode maps -101 to typed error
  const strictRunner = await instantiateFlowWasm(fs.readFileSync(capWasm), {
    throwOnUnsupportedCap: true,
  });
  assert.throws(
    () => strictRunner.runMain(),
    (err) =>
      err instanceof FlowWasmUnsupportedCapError &&
      err.code === -101 &&
      err.capability === "fs.read" &&
      err.message === "unsupported_capability:fs.read",
  );

  console.log("WASM_ADAPTER_TEST=PASS hello=OK cap_deny=-101 strict_throw=OK");
} finally {
  fs.rmSync(tmpDir, { recursive: true, force: true });
}
