import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { MAX_LINE_BYTES, spawnFlowWorker } from "./desktop_bridge.mjs";

const dir = import.meta.dirname;
const repoRoot = path.resolve(dir, "../../..");
const flowc = path.join(repoRoot, "bin/flowc");
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "fc_node_interop_"));

try {
  const workerBin = path.join(tmpDir, "worker");
  execFileSync(
    flowc,
    ["build", path.join(repoRoot, "examples/phase4/task_counter/worker.flow"), "-o", workerBin, "--native"],
    { env: { PATH: "/usr/bin:/bin" } },
  );

  const client = spawnFlowWorker(workerBin);
  const r1 = await client.send("init");
  assert.equal(r1.id, 1);
  assert.equal(r1.error, null);
  assert.equal(r1.state.total, 0);

  await client.send("add_task");
  await client.send("add_task");
  const r4 = await client.send("complete_task");
  assert.deepEqual(r4.state, {
    total: 2,
    done: 1,
    remaining: 1,
    summary: "total=2 done=1 remaining=1",
  });

  const rBad = await client.sendRaw("not-json");
  assert.equal(rBad.error, "invalid_json");

  const rUnk = await client.send("bogus");
  assert.equal(rUnk.error, "unknown_event");

  await assert.rejects(
    () => client.send("init", { pad: "x".repeat(MAX_LINE_BYTES) }),
    /exceeds 65536 byte limit/,
  );

  const exitCode = await client.close();
  assert.equal(exitCode, 0);

  // Verify runaway worker watchdog exits 98
  const runawaySrc = path.join(tmpDir, "runaway.flow");
  const runawayBin = path.join(tmpDir, "runaway");
  fs.writeFileSync(
    runawaySrc,
    'use io\n@main\n    0 -> set i\n    loop true\n        i + 1 -> i\n    "unreachable" -> io.show\n',
  );
  execFileSync(flowc, ["build", runawaySrc, "-o", runawayBin, "--native"], {
    env: { PATH: "/usr/bin:/bin" },
  });
  const runawayCode = await new Promise((resolve) => {
    const rw = spawn(runawayBin, [], {
      stdio: ["ignore", "ignore", "pipe"],
      env: { PATH: "/usr/bin:/bin", FLOW_DEADLINE_MS: "60" },
    });
    let err = "";
    rw.stderr.on("data", (d) => { err += d.toString(); });
    rw.once("exit", (code) => {
      assert.ok(err.includes("watchdog deadline exceeded"));
      resolve(code);
    });
  });
  assert.equal(runawayCode, 98);

  console.log("INTEROP_NODE=PASS bridge=OK neg=2/2 frame_guard=OK runaway_exit=98");
} finally {
  fs.rmSync(tmpDir, { recursive: true, force: true });
}
