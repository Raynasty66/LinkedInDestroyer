// Minimal typings for the vendored onnxruntime-web build (ort/ort.min.js).
// Only the surface background.ts actually touches is declared here.

declare namespace ort {
  const env: {
    wasm: { numThreads: number; wasmPaths: string };
  };

  class Tensor {
    constructor(
      type: "int64" | "float32",
      data: BigInt64Array | Float32Array,
      dims: number[]
    );
    readonly data: Float32Array;
    readonly dims: number[];
  }

  class InferenceSession {
    static create(
      model: ArrayBuffer,
      options?: { executionProviders: string[] }
    ): Promise<InferenceSession>;
    run(feeds: Record<string, Tensor>): Promise<Record<string, Tensor>>;
  }
}

// Service-worker global; absent from the DOM lib this project compiles against.
declare function importScripts(...urls: string[]): void;
