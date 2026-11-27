declare module "@taylorzane/hash-wasm" {
  export function argon2Verify(options: {
    password: string | Uint8Array;
    hash: string;
    secret?: string | Uint8Array;
  }): Promise<boolean>;
  export function loadWasm(modules: Record<string, WebAssembly.Module>): void;
}

declare module "@taylorzane/hash-wasm/wasm/*.wasm" {
  const module: WebAssembly.Module;
  export default module;
}
