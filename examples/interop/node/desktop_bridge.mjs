/**
 * Reusable ESM Desktop Bridge v1 client for spawning FlowCode NDJSON workers.
 * Follows `doc/DESKTOP_BRIDGE_V1.md` (safe id, <=32 in-flight, <=64 KiB line, 2s shutdown).
 */
import { spawn } from "node:child_process";
import readline from "node:readline";

export const MAX_LINE_BYTES = 65536;
export const MAX_IN_FLIGHT = 32;
export const SAFE_ID_MAX = 9007199254740991;

export function spawnFlowWorker(workerBin, options = {}) {
  const { timeoutMs = 2000, shutdownTimeoutMs = 2000, env = { PATH: "/usr/bin:/bin" } } = options;
  const proc = spawn(workerBin, [], { stdio: ["pipe", "pipe", "pipe"], env });
  const rl = readline.createInterface({ input: proc.stdout });
  const pending = [];
  let nextId = 1;
  let closed = false;

  rl.on("line", (line) => {
    const entry = pending.shift();
    if (!entry) return;
    clearTimeout(entry.timer);
    if (Buffer.byteLength(line, "utf8") > MAX_LINE_BYTES) {
      entry.reject(new Error(`response exceeds ${MAX_LINE_BYTES} byte limit`));
      return;
    }
    try {
      entry.resolve(JSON.parse(line));
    } catch (err) {
      entry.reject(err);
    }
  });

  proc.once("exit", () => {
    closed = true;
    while (pending.length > 0) {
      const entry = pending.shift();
      clearTimeout(entry.timer);
      entry.reject(new Error("worker exited before responding"));
    }
  });

  function sendRaw(rawLine) {
    if (closed) return Promise.reject(new Error("worker is closed"));
    if (pending.length >= MAX_IN_FLIGHT) {
      return Promise.reject(new Error(`in-flight limit exceeded (${MAX_IN_FLIGHT})`));
    }
    if (Buffer.byteLength(`${rawLine}\n`, "utf8") > MAX_LINE_BYTES) {
      return Promise.reject(new Error(`request exceeds ${MAX_LINE_BYTES} byte limit`));
    }
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        const idx = pending.findIndex((p) => p.timer === timer);
        if (idx >= 0) pending.splice(idx, 1);
        reject(new Error(`worker timeout after ${timeoutMs}ms`));
      }, timeoutMs);
      pending.push({ resolve, reject, timer });
      proc.stdin.write(`${rawLine}\n`);
    });
  }

  function send(event, payload = {}) {
    const id = nextId;
    if (id > SAFE_ID_MAX) return Promise.reject(new RangeError("request id overflow"));
    nextId += 1;
    return sendRaw(JSON.stringify({ id, event, payload }));
  }

  async function close() {
    if (proc.exitCode !== null) {
      rl.close();
      return proc.exitCode;
    }
    try {
      await send("shutdown", {});
    } catch {
      // Fall through to termination timeout below.
    }
    const code = await new Promise((resolve) => {
      if (proc.exitCode !== null) return resolve(proc.exitCode);
      const t = setTimeout(() => {
        proc.kill("SIGKILL");
      }, shutdownTimeoutMs);
      proc.once("exit", (exitCode) => {
        clearTimeout(t);
        resolve(exitCode ?? -1);
      });
    });
    rl.close();
    return code;
  }

  return { send, sendRaw, close, proc };
}
