import { argon2Verify, loadWasm, pbkdf2, createSHA256 } from "@taylorzane/hash-wasm";
import argon2Wasm from "@taylorzane/hash-wasm/wasm/argon2.wasm";
import blake2bWasm from "@taylorzane/hash-wasm/wasm/blake2b.wasm";
import sha256Wasm from "@taylorzane/hash-wasm/wasm/sha256.wasm";

loadWasm({ argon2: argon2Wasm, blake2b: blake2bWasm, sha256: sha256Wasm });

const PBKDF2_ITERATIONS = 310_000;
const SALT_BYTES = 16;
const HASH_BYTES = 32;

function toBase64Url(bytes: Uint8Array): string {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

function fromBase64Url(value: string): Uint8Array {
  const normalized = value.replace(/-/g, "+").replace(/_/g, "/");
  const padded = normalized + "=".repeat((4 - (normalized.length % 4)) % 4);
  const binary = atob(padded);
  return Uint8Array.from(binary, (char) => char.charCodeAt(0));
}

export async function hashPassword(password: string): Promise<string> {
  if (password.length < 12 || password.length > 256) {
    throw new Error("password_length_invalid");
  }
  const salt = crypto.getRandomValues(new Uint8Array(SALT_BYTES));
  const derived = await pbkdf2({
    password: new TextEncoder().encode(password),
    salt,
    iterations: PBKDF2_ITERATIONS,
    hashLength: HASH_BYTES,
    hashFunction: createSHA256(),
    outputType: "binary"
  });
  if (!(derived instanceof Uint8Array)) throw new Error("password_hash_failed");
  return `pbkdf2-sha256${PBKDF2_ITERATIONS}${toBase64Url(salt)}${toBase64Url(derived)}`;
}

export async function verifyPassword(password: string, encoded: string): Promise<boolean> {
  if (encoded.startsWith("$argon2id$")) {
    if (password.length < 1 || password.length > 1024 || encoded.length > 512) return false;
    try {
      return await argon2Verify({ password, hash: encoded });
    } catch {
      return false;
    }
  }
  const [algorithm, iterationsText, saltText, expectedText, extra] = encoded.split("$");
  const iterations = Number(iterationsText);
  if (algorithm !== "pbkdf2-sha256" || extra !== undefined ||
      !Number.isInteger(iterations) || iterations < 310_000 || iterations > 1_000_000 ||
      !saltText || !expectedText) return false;
  try {
    const salt = fromBase64Url(saltText);
    const expected = fromBase64Url(expectedText);
    if (salt.length !== SALT_BYTES || expected.length !== HASH_BYTES) return false;
    const derived = await pbkdf2({
      password: new TextEncoder().encode(password),
      salt,
      iterations,
      hashLength: HASH_BYTES,
      hashFunction: createSHA256(),
      outputType: "binary"
    });
    if (!(derived instanceof Uint8Array)) return false;
    const actual = derived;
    let difference = actual.length ^ expected.length;
    for (let i = 0; i < actual.length; i++) difference |= actual[i] ^ expected[i];
    return difference === 0;
  } catch {
    return false;
  }
}

export async function sha256Hex(value: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export function createOpaqueToken(): string {
  return toBase64Url(crypto.getRandomValues(new Uint8Array(32)));
}

export function sessionCookie(token: string, maxAgeSeconds: number): string {
  return `sd_admin_session=${token}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=${maxAgeSeconds}`;
}

export function clearSessionCookie(): string {
  return "sd_admin_session=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0";
}

export function readSessionCookie(request: Request): string | null {
  const cookie = request.headers.get("Cookie");
  if (!cookie) return null;
  for (const part of cookie.split(";")) {
    const [name, ...rest] = part.trim().split("=");
    if (name === "sd_admin_session") {
      const value = rest.join("=");
      return /^[A-Za-z0-9_-]{40,64}$/.test(value) ? value : null;
    }
  }
  return null;
}
