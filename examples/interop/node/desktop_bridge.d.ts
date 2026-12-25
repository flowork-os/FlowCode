import type { ChildProcessByStdio } from "node:child_process";
import type { Readable, Writable } from "node:stream";

export declare const MAX_LINE_BYTES = 65536;
export declare const MAX_IN_FLIGHT = 32;
export declare const SAFE_ID_MAX = 9007199254740991;

export interface FlowBridgeOptions {
  timeoutMs?: number;
  shutdownTimeoutMs?: number;
  env?: NodeJS.ProcessEnv;
}

export interface FlowBridgeResponse<TState = Record<string, unknown> | null> {
  id: number;
  state: TState;
  error: string | null;
}

export interface FlowBridgeClient {
  send(event: string, payload?: Record<string, unknown>): Promise<FlowBridgeResponse>;
  sendRaw(rawLine: string): Promise<FlowBridgeResponse>;
  close(): Promise<number>;
  readonly proc: ChildProcessByStdio<Writable, Readable, Readable>;
}

export declare function spawnFlowWorker(
  workerBin: string,
  options?: FlowBridgeOptions,
): FlowBridgeClient;
