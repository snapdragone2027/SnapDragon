declare module "@taylorzane/hash-wasm" {
  export function argon2Verify(options: {
    password: string | Uint8Array;
    hash: string;
    secret?: string | Uint8Array;
  }): Promise<boolean>;
}
