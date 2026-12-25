/**
 * Reusable ESM/WebView host adapter for WebAssembly modules emitted by `bin/flow_wasm`.
 * Works identically in Node.js, Tauri WebView frontends, and Flutter Web JS interop.
 */

export const ERR_UNSUPPORTED_CAP = -101;

export class FlowWasmUnsupportedCapError extends Error {
  /**
   * @param {string} capability
   */
  constructor(capability) {
    super(`unsupported_capability:${capability}`);
    this.name = "FlowWasmUnsupportedCapError";
    this.code = ERR_UNSUPPORTED_CAP;
    this.capability = capability;
  }
}

/**
 * Instantiate a FlowCode `.wasm` module and return a runner handle.
 *
 * @param {BufferSource | WebAssembly.Module} source
 * @param {{ throwOnUnsupportedCap?: boolean }} [options]
 */
export async function instantiateFlowWasm(source, options = {}) {
  const { throwOnUnsupportedCap = false } = options;
  const decoder = new TextDecoder("utf-8");
  const out = [];
  let capDenied = null;
  let memory = null;

  const readUtf8 = (ptr, len) => {
    if (!memory) return "";
    return decoder.decode(new Uint8Array(memory.buffer, Number(ptr), Number(len)));
  };

  const imports = {
    env: {
      print_i64: (value) => {
        out.push(String(value));
      },
      print_f64: (bits) => {
        const dv = new DataView(new ArrayBuffer(8));
        dv.setBigInt64(0, BigInt(bits), true);
        out.push(String(dv.getFloat64(0, true)));
      },
      print_str: (ptr, len) => {
        out.push(readUtf8(ptr, len));
      },
      unsupported_cap: (ptr, len) => {
        capDenied = readUtf8(ptr, len);
        if (throwOnUnsupportedCap) {
          throw new FlowWasmUnsupportedCapError(capDenied);
        }
        return ERR_UNSUPPORTED_CAP;
      },
    },
  };

  const result = await WebAssembly.instantiate(source, imports);
  const instance = result instanceof WebAssembly.Instance ? result : result.instance;
  memory = /** @type {WebAssembly.Memory} */ (instance.exports.memory);

  return {
    exports: instance.exports,
    runMain() {
      out.length = 0;
      capDenied = null;
      const rc = Number(instance.exports.main());
      return { rc, out: [...out], capDenied };
    },
  };
}
