export declare const ERR_UNSUPPORTED_CAP = -101;

export declare class FlowWasmUnsupportedCapError extends Error {
  readonly code: typeof ERR_UNSUPPORTED_CAP;
  readonly capability: string;
  constructor(capability: string);
}

export interface FlowWasmRunResult {
  rc: number;
  out: string[];
  capDenied: string | null;
}

export interface FlowWasmOptions {
  throwOnUnsupportedCap?: boolean;
}

export interface FlowWasmRunner {
  readonly exports: WebAssembly.Exports;
  runMain(): FlowWasmRunResult;
}

export declare function instantiateFlowWasm(
  source: BufferSource | WebAssembly.Module,
  options?: FlowWasmOptions,
): Promise<FlowWasmRunner>;
