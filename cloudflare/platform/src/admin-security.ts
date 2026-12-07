import { readSessionCookie, sessionCookie, clearSessionCookie, sha256Hex, verifyPassword } from "./auth-crypto";
import type { Env } from "./index";


const enc = new TextEncoder();
const DEC = new TextDecoder();
const ACCESS_TTL = 300;
const REFRESH_TTL = 14 * 24 * 60 * 60;
const MFA_AAD = enc.encode("SnapDragon/admin-mfa/totp/v1\0");
const DEVICE_DOMAIN = enc.encode("SnapDragon-Admin-Device-Proof-v1\0");
const B32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
const DUMMY_PASSWORD_HASH = "pbkdf2-sha256$310000$AAECAwQFBgcICQoLDA0ODw$ZoRkR_hHXxmOXYWDOc_fa1CQSZnkzB83wirNi09DGho";

type Admin = { admin_id: string; email: string };
type Challenge = { challenge_id: string; admin_id: string; device_id: string; nonce_hash: Uint8Array; purpose: string; expires_at: string };
type Device = { device_id: string; admin_id: string; public_key: Uint8Array; key_algorithm: string; revoked_at: string | null; last_seen_at: string | null; recovery_pending?: number };

function json(body: unknown, status = 200, headers?: HeadersInit): Response {
  return Response.json(body, { status, headers });
}
function b64u(bytes: Uint8Array): string {
  let s = ""; for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}
function unb64u(value: string, min = 1, max = 4096): Uint8Array | null {
  if (typeof value !== "string" || value.length < min || value.length > max || !/^[A-Za-z0-9_-]+$/.test(value)) return null;
  try { const s = atob(value.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - value.length % 4) % 4)); return Uint8Array.from(s, c => c.charCodeAt(0)); } catch { return null; }
}
async function digest(value: string | Uint8Array): Promise<Uint8Array> {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", typeof value === "string" ? enc.encode(value) : value));
}
function uuidBytes(value: string): Uint8Array | null {
  if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(value)) return null;
  return Uint8Array.from(value.replace(/-/g, "").match(/.{2}/g)!, x => parseInt(x, 16));
}
function concat(...parts: Uint8Array[]): Uint8Array {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0)); let at = 0;
  for (const p of parts) { out.set(p, at); at += p.length; } return out;
}
function base32Encode(bytes: Uint8Array): string {
  let bits = 0, value = 0, out = "";
  for (const b of bytes) { value = (value << 8) | b; bits += 8; while (bits >= 5) { out += B32[(value >>> (bits - 5)) & 31]; bits -= 5; } }
  if (bits) out += B32[(value << (5 - bits)) & 31];
  return out;
}
function base32Decode(text: string): Uint8Array | null {
  if (!/^[A-Z2-7]{16,128}$/.test(text)) return null;
  let bits = 0, value = 0; const out: number[] = [];
  for (const c of text) { const n = B32.indexOf(c); if (n < 0) return null; value = (value << 5) | n; bits += 5; if (bits >= 8) { out.push((value >>> (bits - 8)) & 255); bits -= 8; } }
  return Uint8Array.from(out);
}
function parsePem(pem: string): Uint8Array | null {
  if (typeof pem !== "string" || pem.length > 2048) return null;
  const b64 = pem.replace(/-----BEGIN PUBLIC KEY-----|-----END PUBLIC KEY-----|\s/g, "");
  return unb64u(b64.replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, ""), 40, 3000);
}
function parseDerEcdsa(der: Uint8Array): Uint8Array | null {
  if (der.length < 8 || der[0] !== 0x30) return null;
  let i = 1, seqLen = der[i++];
  if (seqLen & 0x80) { const n = seqLen & 0x7f; if (n !== 1 || i >= der.length) return null; seqLen = der[i++]; }
  if (seqLen !== der.length - i || der[i++] !== 0x02) return null;
  const rLen = der[i++]; if (!rLen || i + rLen >= der.length) return null;
  let r = der.slice(i, i + rLen); i += rLen;
  if (der[i++] !== 0x02) return null;
  const sLen = der[i++]; if (!sLen || i + sLen !== der.length) return null;
  let s = der.slice(i, i + sLen);
  if (r[0] === 0) r = r.slice(1); if (s[0] === 0) s = s.slice(1);
  if (r.length > 32 || s.length > 32) return null;
  const out = new Uint8Array(64); out.set(r, 32 - r.length); out.set(s, 64 - s.length); return out;
}
async function verifyDeviceSignature(device: Device, challengeId: string, nonce: Uint8Array, purpose: string, signature: Uint8Array): Promise<boolean> {
  const id = uuidBytes(challengeId);
  if (!id || nonce.length !== 32 || !["login", "refresh", "initial_enrollment", "sensitive_action"].includes(purpose)) return false;
  const pem = DEC.decode(device.public_key);
  const spki = parsePem(pem);
  if (!spki) return false;
  const purposeBytes = enc.encode(purpose);
  const message = concat(DEVICE_DOMAIN, id, new Uint8Array([purposeBytes.length]), purposeBytes, nonce);
  try {
    if (device.key_algorithm === "Ed25519") {
      if (signature.length !== 64) return false;
      const key = await crypto.subtle.importKey("spki", spki, { name: "Ed25519" }, false, ["verify"]);
      return await crypto.subtle.verify({ name: "Ed25519" }, key, signature, message);
    }
    if (device.key_algorithm === "P-256") {
      const key = await crypto.subtle.importKey("spki", spki, { name: "ECDSA", namedCurve: "P-256" }, false, ["verify"]);
      const raw = signature.length === 64 ? signature : parseDerEcdsa(signature);
      return !!raw && await crypto.subtle.verify({ name: "ECDSA", hash: "SHA-256" }, key, raw, message);
    }
    return false;
  } catch { return false; }
}
async function getMfaKey(env: Env): Promise<CryptoKey | null> {
  const configured = typeof env.ADMIN_MFA_ENCRYPTION_KEY === "string" && env.ADMIN_MFA_ENCRYPTION_KEY.length > 0;
  const encodedLength = configured ? env.ADMIN_MFA_ENCRYPTION_KEY!.length : 0;
  const raw = configured ? unb64u(env.ADMIN_MFA_ENCRYPTION_KEY!, 40, 64) : null;
  if (!raw || raw.length !== 32) {
    // Safe diagnostics only: never log or return the secret itself.
    console.error("[admin-mfa] encryption key validation failed", {
      configured,
      encodedLength,
      decodedLength: raw?.length ?? 0,
      expectedDecodedLength: 32
    });
    return null;
  }
  try {
    return await crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["encrypt", "decrypt"]);
  } catch (error) {
    console.error("[admin-mfa] encryption key import failed", {
      errorName: error instanceof Error ? error.name : "unknown"
    });
    return null;
  }
}
async function encryptTotp(secret: string, key: CryptoKey, adminId: string): Promise<Uint8Array> {
  const nonce = crypto.getRandomValues(new Uint8Array(12));
  const id = uuidBytes(adminId); if (!id) throw new Error("invalid_admin_id");
  const ciphertext = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv: nonce, additionalData: concat(MFA_AAD, id), tagLength: 128 }, key, enc.encode(secret)));
  return concat(new Uint8Array([1]), nonce, ciphertext);
}
async function decryptTotp(ciphertext: Uint8Array, key: CryptoKey, adminId: string): Promise<string | null> {
  if (ciphertext.length < 29 || ciphertext[0] !== 1) return null;
  const id = uuidBytes(adminId); if (!id) return null;
  try {
    const plain = await crypto.subtle.decrypt({ name: "AES-GCM", iv: ciphertext.slice(1, 13), additionalData: concat(MFA_AAD, id), tagLength: 128 }, key, ciphertext.slice(13));
    return DEC.decode(plain);
  } catch { return null; }
}
async function totpStep(secret: string, code: string): Promise<number | null> {
  if (!/^\d{6}$/.test(code)) return null;
  const keyBytes = base32Decode(secret); if (!keyBytes) return null;
  const key = await crypto.subtle.importKey("raw", keyBytes, { name: "HMAC", hash: "SHA-1" }, false, ["sign"]);
  const now = Math.floor(Date.now() / 1000 / 30);
  for (const step of [now - 1, now, now + 1]) {
    if (step < 0) continue;
    const msg = new Uint8Array(8); let n = step;
    for (let i = 7; i >= 0; i--) { msg[i] = n & 255; n = Math.floor(n / 256); }
    const h = new Uint8Array(await crypto.subtle.sign("HMAC", key, msg));
    const off = h[19] & 15;
    const bin = ((h[off] & 127) << 24) | (h[off + 1] << 16) | (h[off + 2] << 8) | h[off + 3];
    if (String(bin % 1_000_000).padStart(6, "0") === code) return step;
  }
  return null;
}
async function readBody(request: Request): Promise<Record<string, unknown> | null> {
  const lengthHeader = request.headers.get("Content-Length");
  if (lengthHeader && (!/^\\d+$/.test(lengthHeader) || Number(lengthHeader) > 8192)) return null;
  if (!request.body) return null;
  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > 8192) {
        await reader.cancel();
        return null;
      }
      chunks.push(value);
    }
    const bytes = new Uint8Array(total);
    let offset = 0;
    for (const chunk of chunks) {
      bytes.set(chunk, offset);
      offset += chunk.byteLength;
    }
    const value: unknown = JSON.parse(DEC.decode(bytes));
    return value && typeof value === "object" && !Array.isArray(value)
      ? value as Record<string, unknown> : null;
  } catch {
    return null;
  } finally {
    reader.releaseLock();
  }
}

async function currentAdmin(request: Request, env: Env): Promise<Admin | null> {
  const authorization = request.headers.get("Authorization") ?? "";
  const bearer = authorization.startsWith("Bearer ") ? authorization.slice(7).trim() : "";
  const token = readSessionCookie(request) ?? (/^[A-Za-z0-9_-]{40,96}$/.test(bearer) ? bearer : null);
  if (!token) return null;
  const hash = await sha256Hex(token);
  const legacy = await env.DB.prepare(
    "SELECT a.admin_id, a.email FROM platform_sessions s JOIN platform_admins a ON a.admin_id=s.admin_id WHERE s.token_hash=?1 AND s.revoked_at IS NULL AND s.expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now') AND a.status='active' AND NOT EXISTS (SELECT 1 FROM platform_admin_mfa m WHERE m.admin_id=a.admin_id AND m.totp_enabled_at IS NOT NULL)"
  ).bind(hash).first<Admin>();
  if (legacy) return legacy;
  if (!token.startsWith("sd_at_")) return null;
  const tokenHash = await digest(token);
  return env.DB.prepare(
    "SELECT a.admin_id, a.email FROM platform_admin_access_tokens t JOIN platform_admin_refresh_sessions s ON s.session_id=t.session_id JOIN platform_admins a ON a.admin_id=s.admin_id JOIN platform_admin_devices d ON d.device_id=s.device_id WHERE t.token_hash=?1 AND t.expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now') AND s.revoked_at IS NULL AND s.expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now') AND d.revoked_at IS NULL AND a.status='active'"
  ).bind(tokenHash).first<Admin>();
}
function originAllowed(request: Request, env: Env): boolean {
  const origin = request.headers.get("Origin");
  return origin === null || (!!env.DASHBOARD_ORIGIN && origin === env.DASHBOARD_ORIGIN);
}
async function audit(env: Env, adminId: string, action: string, resourceType: string, resourceId: string, outcome: "success" | "denied" | "failure" = "success"): Promise<void> {
  await env.DB.prepare("INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) VALUES (?1,?2,?3,?4,?5,?6)")
    .bind(crypto.randomUUID(), adminId, action, resourceType, resourceId, outcome).run();
}
async function recordLoginFailure(env: Env, throttleKey: string): Promise<void> {
  await env.DB.prepare("INSERT INTO platform_login_throttles (throttle_key,failure_count,window_started_at,blocked_until) VALUES (?1,1,strftime('%Y-%m-%dT%H:%M:%fZ','now'),NULL) ON CONFLICT(throttle_key) DO UPDATE SET failure_count=CASE WHEN window_started_at<=strftime('%Y-%m-%dT%H:%M:%fZ','now','-15 minutes') THEN 1 ELSE failure_count+1 END,window_started_at=CASE WHEN window_started_at<=strftime('%Y-%m-%dT%H:%M:%fZ','now','-15 minutes') THEN strftime('%Y-%m-%dT%H:%M:%fZ','now') ELSE window_started_at END,blocked_until=CASE WHEN failure_count>=4 THEN strftime('%Y-%m-%dT%H:%M:%fZ','now','+15 minutes') ELSE blocked_until END").bind(throttleKey).run();
}

function freshToken(prefix: string, size: number): string {
  return prefix + b64u(crypto.getRandomValues(new Uint8Array(size)));
}
async function issueChallenge(env: Env, adminId: string, deviceId: string, purpose: "login" | "refresh" | "initial_enrollment"): Promise<{ id: string; nonce: Uint8Array; expires: string }> {
  const id = crypto.randomUUID(), nonce = crypto.getRandomValues(new Uint8Array(32));
  const nonceHash = await digest(nonce);
  const expires = new Date(Date.now() + 120_000).toISOString();
  await env.DB.prepare("INSERT INTO platform_admin_challenges (challenge_id,admin_id,device_id,nonce_hash,purpose,expires_at) SELECT ?1,?2,?3,?4,?5,?6 WHERE EXISTS (SELECT 1 FROM platform_admin_devices WHERE device_id=?3 AND admin_id=?2 AND revoked_at IS NULL) AND (SELECT COUNT(*) FROM platform_admin_challenges WHERE device_id=?3 AND consumed_at IS NULL AND expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now'))<5")
    .bind(id, adminId, deviceId, nonceHash, purpose, expires).run();
  const check = await env.DB.prepare("SELECT challenge_id FROM platform_admin_challenges WHERE challenge_id=?1").bind(id).first();
  if (!check) throw new Error("challenge_rate_limited");
  return { id, nonce, expires };
}
function cookie(token: string, seconds: number): string {
  return sessionCookie(token, seconds);
}
async function issueDeviceCredentials(env: Env, adminId: string, deviceId: string, action: string): Promise<{ body: Record<string, unknown>; setCookie: string }> {
  const refresh = freshToken("sd_rt_", 48), access = freshToken("sd_at_", 32);
  const sessionId = crypto.randomUUID(), familyId = crypto.randomUUID(), tokenId = crypto.randomUUID();
  const refreshExpiry = new Date(Date.now() + REFRESH_TTL * 1000).toISOString();
  const accessExpiry = new Date(Date.now() + ACCESS_TTL * 1000).toISOString();
  const results = await env.DB.batch([
    env.DB.prepare("UPDATE platform_sessions SET revoked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE admin_id=?1 AND revoked_at IS NULL").bind(adminId),
    env.DB.prepare("INSERT INTO platform_admin_refresh_sessions (session_id,admin_id,device_id,refresh_token_hash,family_id,expires_at) SELECT ?1,?2,?3,?4,?5,?6 WHERE EXISTS (SELECT 1 FROM platform_admins WHERE admin_id=?2 AND status='active') AND EXISTS (SELECT 1 FROM platform_admin_devices WHERE device_id=?3 AND admin_id=?2 AND revoked_at IS NULL AND last_seen_at IS NOT NULL)").bind(sessionId, adminId, deviceId, await digest(refresh), familyId, refreshExpiry),
    env.DB.prepare("INSERT INTO platform_admin_access_tokens (token_id,session_id,token_hash,expires_at) SELECT ?1,?2,?3,?4 WHERE EXISTS (SELECT 1 FROM platform_admin_refresh_sessions WHERE session_id=?2 AND revoked_at IS NULL)").bind(tokenId, sessionId, await digest(access), accessExpiry),
    env.DB.prepare("INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) SELECT ?1,?2,?3,'admin_session',?4,'success' WHERE EXISTS (SELECT 1 FROM platform_admin_access_tokens WHERE token_id=?5)").bind(crypto.randomUUID(), adminId, action, sessionId, tokenId)
  ]);
  if ((results[1]?.meta?.changes ?? 0) !== 1 || (results[2]?.meta?.changes ?? 0) !== 1) throw new Error("device_session_issue_failed");
  return {
    body: { status: "ok", admin: { id: adminId }, access_token: access, access_expires_in: ACCESS_TTL, refresh_token: refresh, refresh_expires_at: refreshExpiry, session_id: sessionId },
    setCookie: cookie(access, ACCESS_TTL)
  };
}

export async function handleAdminSecurity(request: Request, env: Env, pathname: string): Promise<Response | null> {
  if (!pathname.startsWith("/api/admin/security/") && !pathname.startsWith("/api/admin/device/")) return null;
  if (!originAllowed(request, env)) return json({ error: "origin_not_allowed" }, 403);

  if (pathname === "/api/admin/security/status" && request.method === "GET") {
    const admin = await currentAdmin(request, env); if (!admin) return json({ error: "unauthorized" }, 401);
    const deviceId = new URL(request.url).searchParams.get("device_id");
    const mfa = await env.DB.prepare("SELECT totp_enabled_at FROM platform_admin_mfa WHERE admin_id=?1").bind(admin.admin_id).first<{ totp_enabled_at: string | null }>();
    const device = deviceId ? await env.DB.prepare("SELECT device_id FROM platform_admin_devices WHERE device_id=?1 AND admin_id=?2 AND revoked_at IS NULL AND last_seen_at IS NOT NULL").bind(deviceId, admin.admin_id).first() : null;
    return json({ status: "ok", mfa_enabled: !!mfa?.totp_enabled_at, device_registered: !!device });
  }

  if (pathname === "/api/admin/security/mfa/setup" && request.method === "POST") {
    const admin = await currentAdmin(request, env); if (!admin) return json({ error: "unauthorized" }, 401);
    const key = await getMfaKey(env); if (!key) return json({ error: "mfa_key_unavailable" }, 503);
    const existing = await env.DB.prepare("SELECT totp_enabled_at FROM platform_admin_mfa WHERE admin_id=?1").bind(admin.admin_id).first<{ totp_enabled_at: string | null }>();
    if (existing?.totp_enabled_at) return json({ error: "mfa_already_enabled" }, 409);
    const secret = base32Encode(crypto.getRandomValues(new Uint8Array(20)));
    const encrypted = await encryptTotp(secret, key, admin.admin_id);
    const pendingExpiry = new Date(Date.now() + 600_000).toISOString();
    await env.DB.prepare("INSERT INTO platform_admin_mfa (admin_id,pending_totp_secret_ciphertext,pending_totp_expires_at) VALUES (?1,?2,?3) ON CONFLICT(admin_id) DO UPDATE SET pending_totp_secret_ciphertext=excluded.pending_totp_secret_ciphertext,pending_totp_expires_at=excluded.pending_totp_expires_at WHERE platform_admin_mfa.totp_enabled_at IS NULL")
      .bind(admin.admin_id, encrypted, pendingExpiry).run();
    const uri = "otpauth://totp/" + encodeURIComponent("SnapDragon:" + admin.email) + "?secret=" + secret + "&issuer=SnapDragon&algorithm=SHA1&digits=6&period=30";
    return json({ status: "pending", secret, provisioning_uri: uri, expires_in_seconds: 600 }, 201);
  }

  if (pathname === "/api/admin/security/mfa/verify" && request.method === "POST") {
    const admin = await currentAdmin(request, env); if (!admin) return json({ error: "unauthorized" }, 401);
    const body = await readBody(request);
    if (!body || typeof body.code !== "string" || typeof body.label !== "string" ||
        body.algorithm !== "P-256" || typeof body.public_key_pem !== "string" ||
        body.label.trim().length < 1 || body.label.trim().length > 120 || !parsePem(body.public_key_pem)) {
      return json({ error: "device_required" }, 400);
    }
    const key = await getMfaKey(env); if (!key) return json({ error: "mfa_key_unavailable" }, 503);
    const row = await env.DB.prepare("SELECT pending_totp_secret_ciphertext,pending_totp_expires_at FROM platform_admin_mfa WHERE admin_id=?1 AND totp_enabled_at IS NULL")
      .bind(admin.admin_id).first<{ pending_totp_secret_ciphertext: Uint8Array | null; pending_totp_expires_at: string | null }>();
    if (!row?.pending_totp_secret_ciphertext || !row.pending_totp_expires_at || Date.parse(row.pending_totp_expires_at) <= Date.now()) return json({ error: "mfa_setup_expired" }, 400);
    const secret = await decryptTotp(row.pending_totp_secret_ciphertext, key, admin.admin_id);
    if (!secret) return json({ error: "mfa_unavailable" }, 503);
    const step = await totpStep(secret, body.code); if (step === null) return json({ error: "invalid_mfa_code" }, 401);

    // Keep MFA pending until the new device proves possession of its private key.
    // This prevents a lost response or app crash from locking the owner out.
    const deviceId = crypto.randomUUID();
    const challengeId = crypto.randomUUID();
    const nonce = crypto.getRandomValues(new Uint8Array(32));
    const challengeExpiry = new Date(Date.now() + 120_000).toISOString();
    const results = await env.DB.batch([
      env.DB.prepare("INSERT INTO platform_admin_devices (device_id,admin_id,device_label,public_key,key_algorithm) SELECT ?1,?2,?3,?4,'P-256' WHERE EXISTS (SELECT 1 FROM platform_admin_mfa WHERE admin_id=?2 AND totp_enabled_at IS NULL AND pending_totp_expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now'))")
        .bind(deviceId, admin.admin_id, body.label.trim(), enc.encode(body.public_key_pem)),
      env.DB.prepare("INSERT INTO platform_admin_challenges (challenge_id,admin_id,device_id,nonce_hash,purpose,expires_at) SELECT ?1,?2,?3,?4,'initial_enrollment',?5 WHERE EXISTS (SELECT 1 FROM platform_admin_devices WHERE device_id=?3 AND admin_id=?2 AND revoked_at IS NULL)")
        .bind(challengeId, admin.admin_id, deviceId, await digest(nonce), challengeExpiry),
      env.DB.prepare("INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) SELECT ?1,?2,'admin.mfa.enrollment_started','admin_device',?3,'success' WHERE EXISTS (SELECT 1 FROM platform_admin_challenges WHERE challenge_id=?3)")
        .bind(crypto.randomUUID(), admin.admin_id, deviceId)
    ]);
    if ((results[0]?.meta?.changes ?? 0) !== 1 || (results[1]?.meta?.changes ?? 0) !== 1) return json({ error: "device_enrollment_conflict" }, 409);
    return json({ status: "pending_device_proof", device_id: deviceId, challenge_id: challengeId, nonce: b64u(nonce), purpose: "initial_enrollment", expires_at: challengeExpiry }, 201);
  }

  if (pathname === "/api/admin/security/devices" && request.method === "POST") {
    const admin = await currentAdmin(request, env); if (!admin) return json({ error: "unauthorized" }, 401);
    const body = await readBody(request);
    if (!body || typeof body.label !== "string" || typeof body.algorithm !== "string" || typeof body.public_key_pem !== "string" || typeof body.totp_code !== "string") return json({ error: "invalid_request" }, 400);
    const label = body.label.trim();
    if (label.length < 1 || label.length > 120 || !["Ed25519", "P-256"].includes(body.algorithm) || !parsePem(body.public_key_pem)) return json({ error: "invalid_device_key" }, 400);
    const key = await getMfaKey(env); if (!key) return json({ error: "mfa_key_unavailable" }, 503);
    const mfa = await env.DB.prepare("SELECT totp_secret_ciphertext FROM platform_admin_mfa WHERE admin_id=?1 AND totp_enabled_at IS NOT NULL").bind(admin.admin_id).first<{ totp_secret_ciphertext: Uint8Array }>();
    if (!mfa) return json({ error: "mfa_required" }, 403);
    const secret = await decryptTotp(mfa.totp_secret_ciphertext, key, admin.admin_id);
    const step = secret ? await totpStep(secret, body.totp_code) : null;
    if (step === null) return json({ error: "invalid_mfa_code" }, 401);
    const deviceId = crypto.randomUUID(), challengeId = crypto.randomUUID();
    const nonce = crypto.getRandomValues(new Uint8Array(32)), marker = new Date().toISOString();
    const expiry = new Date(Date.now() + 120_000).toISOString();
    const stmts = await Promise.all([
      env.DB.prepare("UPDATE platform_admin_mfa SET last_accepted_totp_step=?1,last_accepted_totp_challenge_id=?2 WHERE admin_id=?3 AND totp_enabled_at IS NOT NULL AND (last_accepted_totp_step IS NULL OR last_accepted_totp_step<?1)").bind(step, challengeId, admin.admin_id),
      env.DB.prepare("INSERT INTO platform_admin_devices (device_id,admin_id,device_label,public_key,key_algorithm) SELECT ?1,?2,?3,?4,?5 WHERE EXISTS (SELECT 1 FROM platform_admin_mfa WHERE admin_id=?2 AND last_accepted_totp_challenge_id=?6)").bind(deviceId, admin.admin_id, label, enc.encode(body.public_key_pem), body.algorithm, challengeId),
      env.DB.prepare("INSERT INTO platform_admin_challenges (challenge_id,admin_id,device_id,nonce_hash,purpose,expires_at) SELECT ?1,?2,?3,?4,'initial_enrollment',?5 WHERE EXISTS (SELECT 1 FROM platform_admin_devices WHERE device_id=?3 AND admin_id=?2 AND revoked_at IS NULL)").bind(challengeId, admin.admin_id, deviceId, await digest(nonce), expiry),
      env.DB.prepare("INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) SELECT ?1,?2,'admin.device.enrollment_started','admin_device',?3,'success' WHERE EXISTS (SELECT 1 FROM platform_admin_challenges WHERE challenge_id=?3)").bind(crypto.randomUUID(), admin.admin_id, deviceId)
    ]);
    const results = await env.DB.batch(stmts);
    if ((results[0]?.meta?.changes ?? 0) !== 1 || (results[1]?.meta?.changes ?? 0) !== 1 || (results[2]?.meta?.changes ?? 0) !== 1) return json({ error: "device_enrollment_conflict" }, 409);
    return json({ status: "pending_proof", device_id: deviceId, challenge_id: challengeId, nonce: b64u(nonce), purpose: "initial_enrollment", expires_at: expiry }, 201);
  }

  if (pathname === "/api/admin/security/devices/confirm" && request.method === "POST") {
    const body = await readBody(request);
    if (!body || typeof body.device_id !== "string" || typeof body.challenge_id !== "string" || typeof body.nonce !== "string" || typeof body.signature !== "string") return json({ error: "invalid_request" }, 400);
    const nonce = unb64u(body.nonce, 40, 44), signature = unb64u(body.signature, 80, 180);
    if (!nonce || nonce.length !== 32 || !signature) return json({ error: "invalid_device_proof" }, 400);
    // The pending device and one-time challenge were created only after an authenticated
    // MFA setup or recovery step. The signature proves possession of that device key;
    // do not require the legacy session here because MFA enrollment has just revoked it.
    const device = await env.DB.prepare(
      "SELECT device_id,admin_id,public_key,key_algorithm,revoked_at,last_seen_at,recovery_pending FROM platform_admin_devices WHERE device_id=?1 AND revoked_at IS NULL AND last_seen_at IS NULL"
    ).bind(body.device_id).first<Device>();
    if (!device || !await verifyDeviceSignature(device, body.challenge_id, nonce, "initial_enrollment", signature)) return json({ error: "invalid_device_proof" }, 401);
    const adminId = device.admin_id;
    const challengeHash = await digest(nonce);
    const challenge = await env.DB.prepare("SELECT challenge_id FROM platform_admin_challenges WHERE challenge_id=?1 AND admin_id=?2 AND device_id=?3 AND purpose='initial_enrollment' AND nonce_hash=?4 AND consumed_at IS NULL AND expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now')").bind(body.challenge_id, adminId, body.device_id, challengeHash).first();
    if (!challenge) return json({ error: "challenge_invalid_or_expired" }, 401);
    const marker = new Date().toISOString();
    if (device.recovery_pending === 1) {
      if (typeof body.totp_code !== "string") return json({ error: "mfa_code_required" }, 400);
      const key = await getMfaKey(env); if (!key) return json({ error: "mfa_unavailable" }, 503);
      const pendingMfa = await env.DB.prepare("SELECT pending_totp_secret_ciphertext,pending_totp_expires_at FROM platform_admin_mfa WHERE admin_id=?1 AND totp_enabled_at IS NULL").bind(adminId).first<{ pending_totp_secret_ciphertext: Uint8Array | null; pending_totp_expires_at: string | null }>();
      if (!pendingMfa?.pending_totp_secret_ciphertext || !pendingMfa.pending_totp_expires_at || Date.parse(pendingMfa.pending_totp_expires_at) <= Date.now()) return json({ error: "mfa_setup_expired" }, 400);
      const pendingSecret = await decryptTotp(pendingMfa.pending_totp_secret_ciphertext, key, adminId);
      const step = pendingSecret ? await totpStep(pendingSecret, body.totp_code) : null;
      if (step === null) return json({ error: "invalid_mfa_code" }, 401);
      const recoveryCodes = Array.from({ length: 10 }, () => b64u(crypto.getRandomValues(new Uint8Array(16))).toUpperCase());
      const statements = [
        env.DB.prepare("UPDATE platform_admin_challenges SET consumed_at=?1 WHERE challenge_id=?2 AND admin_id=?3 AND device_id=?4 AND purpose='initial_enrollment' AND nonce_hash=?5 AND consumed_at IS NULL AND expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now')").bind(marker, body.challenge_id, adminId, body.device_id, challengeHash),
        env.DB.prepare("UPDATE platform_admin_mfa SET totp_secret_ciphertext=pending_totp_secret_ciphertext,totp_enabled_at=?1,last_accepted_totp_step=?2,last_accepted_totp_challenge_id=?3,pending_totp_secret_ciphertext=NULL,pending_totp_expires_at=NULL WHERE admin_id=?4 AND totp_enabled_at IS NULL AND pending_totp_expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now') AND EXISTS (SELECT 1 FROM platform_admin_challenges WHERE challenge_id=?5 AND consumed_at=?1)").bind(marker, step, body.challenge_id, adminId, body.challenge_id),
        env.DB.prepare("UPDATE platform_admin_devices SET last_seen_at=?1,recovery_pending=0 WHERE device_id=?2 AND admin_id=?3 AND recovery_pending=1 AND EXISTS (SELECT 1 FROM platform_admin_mfa WHERE admin_id=?3 AND totp_enabled_at=?1)").bind(marker, body.device_id, adminId),
        ...await Promise.all(recoveryCodes.map(async code => env.DB.prepare("INSERT INTO platform_admin_recovery_codes (recovery_id,admin_id,code_hash) SELECT ?1,?2,?3 WHERE EXISTS (SELECT 1 FROM platform_admin_devices WHERE device_id=?2 AND recovery_pending=0 AND last_seen_at=?4)").bind(crypto.randomUUID(), adminId, await digest(code), marker))),
        env.DB.prepare("INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) SELECT ?1,?2,'admin.recovery.completed','admin_device',?3,'success' WHERE EXISTS (SELECT 1 FROM platform_admin_devices WHERE device_id=?3 AND recovery_pending=0 AND last_seen_at=?4)").bind(crypto.randomUUID(), adminId, body.device_id, marker)
      ];
      const results = await env.DB.batch(statements);
      if ((results[0]?.meta?.changes ?? 0) !== 1 || (results[1]?.meta?.changes ?? 0) !== 1 || (results[2]?.meta?.changes ?? 0) !== 1) return json({ error: "challenge_replayed_or_mfa_invalid" }, 409);
      const issued = await issueDeviceCredentials(env, adminId, body.device_id, "admin.recovery.session_created");
      return json({ ...issued.body, device_id: body.device_id, recovery_codes: recoveryCodes }, 200, { "Set-Cookie": issued.setCookie });
    }
    if (typeof body.totp_code !== "string") return json({ error: "mfa_code_required" }, 400);
    const key = await getMfaKey(env); if (!key) return json({ error: "mfa_unavailable" }, 503);
    const pendingMfa = await env.DB.prepare("SELECT pending_totp_secret_ciphertext,pending_totp_expires_at FROM platform_admin_mfa WHERE admin_id=?1 AND totp_enabled_at IS NULL")
      .bind(adminId).first<{ pending_totp_secret_ciphertext: Uint8Array | null; pending_totp_expires_at: string | null }>();
    if (!pendingMfa?.pending_totp_secret_ciphertext || !pendingMfa.pending_totp_expires_at || Date.parse(pendingMfa.pending_totp_expires_at) <= Date.now()) return json({ error: "mfa_setup_expired" }, 400);
    const pendingSecret = await decryptTotp(pendingMfa.pending_totp_secret_ciphertext, key, adminId);
    const step = pendingSecret ? await totpStep(pendingSecret, body.totp_code) : null;
    if (step === null) return json({ error: "invalid_mfa_code" }, 401);
    const recoveryCodes = Array.from({ length: 10 }, () => b64u(crypto.getRandomValues(new Uint8Array(16))).toUpperCase());
    const statements = [
      env.DB.prepare("UPDATE platform_admin_challenges SET consumed_at=?1 WHERE challenge_id=?2 AND admin_id=?3 AND device_id=?4 AND purpose='initial_enrollment' AND nonce_hash=?5 AND consumed_at IS NULL AND expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now')").bind(marker, body.challenge_id, adminId, body.device_id, challengeHash),
      env.DB.prepare("UPDATE platform_admin_mfa SET totp_secret_ciphertext=pending_totp_secret_ciphertext,totp_enabled_at=?1,last_accepted_totp_step=?2,last_accepted_totp_challenge_id=?3,pending_totp_secret_ciphertext=NULL,pending_totp_expires_at=NULL WHERE admin_id=?4 AND totp_enabled_at IS NULL AND pending_totp_expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now') AND (last_accepted_totp_step IS NULL OR last_accepted_totp_step<?2) AND EXISTS (SELECT 1 FROM platform_admin_challenges WHERE challenge_id=?5 AND consumed_at=?1)").bind(marker, step, body.challenge_id, adminId, body.challenge_id),
      env.DB.prepare("UPDATE platform_admin_devices SET last_seen_at=?1 WHERE device_id=?2 AND admin_id=?3 AND last_seen_at IS NULL AND recovery_pending=0 AND EXISTS (SELECT 1 FROM platform_admin_mfa WHERE admin_id=?3 AND totp_enabled_at=?1)").bind(marker, body.device_id, adminId),
      ...await Promise.all(recoveryCodes.map(async code => env.DB.prepare("INSERT INTO platform_admin_recovery_codes (recovery_id,admin_id,code_hash) SELECT ?1,?2,?3 WHERE EXISTS (SELECT 1 FROM platform_admin_devices WHERE device_id=?2 AND recovery_pending=0 AND last_seen_at=?4)").bind(crypto.randomUUID(), adminId, await digest(code), marker))),
      env.DB.prepare("INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) SELECT ?1,?2,'admin.mfa.enabled','admin_device',?3,'success' WHERE EXISTS (SELECT 1 FROM platform_admin_devices WHERE device_id=?3 AND last_seen_at=?4)").bind(crypto.randomUUID(), adminId, body.device_id, marker)
    ];
    const results = await env.DB.batch(statements);
    if ((results[0]?.meta?.changes ?? 0) !== 1 || (results[1]?.meta?.changes ?? 0) !== 1 || (results[2]?.meta?.changes ?? 0) !== 1) return json({ error: "challenge_replayed_or_mfa_invalid" }, 409);
    const issued = await issueDeviceCredentials(env, adminId, body.device_id, "admin.device.enrollment_session_created");
    return json({ ...issued.body, device_id: body.device_id, recovery_codes: recoveryCodes }, 200, { "Set-Cookie": issued.setCookie });
  }

  if (pathname === "/api/admin/device/recover" && request.method === "POST") {
    const body = await readBody(request);
    if (!body || typeof body.email !== "string" || typeof body.password !== "string" ||
        typeof body.recovery_code !== "string" || typeof body.device_label !== "string" ||
        body.algorithm !== "P-256" || typeof body.public_key_pem !== "string") return json({ error: "invalid_request" }, 400);
    const email = body.email.trim().toLowerCase(), code = body.recovery_code.trim().toUpperCase();
    const label = body.device_label.trim();
    if (email.length < 3 || email.length > 254 || body.password.length < 1 || body.password.length > 1024 ||
        !/^[A-Z0-9_-]{20,64}$/.test(code) || label.length < 1 || label.length > 120 ||
        !parsePem(body.public_key_pem)) return json({ error: "invalid_request" }, 400);
    const ip = request.headers.get("CF-Connecting-IP") ?? "unknown";
    const throttleKey = await sha256Hex(email + "|" + ip);
    const throttle = await env.DB.prepare("SELECT blocked_until FROM platform_login_throttles WHERE throttle_key=?1").bind(throttleKey).first<{ blocked_until: string | null }>();
    if (throttle?.blocked_until && Date.parse(throttle.blocked_until) > Date.now()) return json({ error: "login_temporarily_blocked" }, 429, { "Retry-After": "900" });
    const admin = await env.DB.prepare("SELECT admin_id,email,password_hash FROM platform_admins WHERE email=?1 COLLATE NOCASE AND status='active'").bind(email).first<Admin & { password_hash: string }>();
    const passOk = admin ? await verifyPassword(body.password, admin.password_hash) : await verifyPassword(body.password, DUMMY_PASSWORD_HASH);
    if (!admin || !passOk) {
      await recordLoginFailure(env, throttleKey);
      return json({ error: "recovery_rejected" }, 401);
    }
    const codeHash = await digest(code);
    const recovery = await env.DB.prepare("SELECT recovery_id FROM platform_admin_recovery_codes WHERE admin_id=?1 AND code_hash=?2 AND used_at IS NULL").bind(admin.admin_id, codeHash).first<{ recovery_id: string }>();
    if (!recovery) {
      await recordLoginFailure(env, throttleKey);
      await audit(env, admin.admin_id, "admin.recovery.denied", "admin", admin.admin_id, "denied");
      return json({ error: "recovery_rejected" }, 401);
    }
    const key = await getMfaKey(env); if (!key) return json({ error: "mfa_unavailable" }, 503);
    const newSecret = base32Encode(crypto.getRandomValues(new Uint8Array(20)));
    const encryptedSecret = await encryptTotp(newSecret, key, admin.admin_id);
    const deviceId = crypto.randomUUID(), challengeId = crypto.randomUUID();
    const nonce = crypto.getRandomValues(new Uint8Array(32));
    const marker = new Date().toISOString(), expiry = new Date(Date.now() + 120_000).toISOString();
    const pendingExpiry = new Date(Date.now() + 600_000).toISOString();
    const statements = [
      env.DB.prepare("UPDATE platform_admin_recovery_codes SET used_at=?1 WHERE recovery_id=?2 AND admin_id=?3 AND used_at IS NULL").bind(marker, recovery.recovery_id, admin.admin_id),
      env.DB.prepare("UPDATE platform_admin_devices SET revoked_at=COALESCE(revoked_at,?1) WHERE admin_id=?2 AND EXISTS (SELECT 1 FROM platform_admin_recovery_codes WHERE recovery_id=?3 AND used_at=?1)").bind(marker, admin.admin_id, recovery.recovery_id),
      env.DB.prepare("UPDATE platform_admin_refresh_sessions SET revoked_at=COALESCE(revoked_at,?1) WHERE admin_id=?2 AND EXISTS (SELECT 1 FROM platform_admin_recovery_codes WHERE recovery_id=?3 AND used_at=?1)").bind(marker, admin.admin_id, recovery.recovery_id),
      env.DB.prepare("UPDATE platform_sessions SET revoked_at=COALESCE(revoked_at,?1) WHERE admin_id=?2 AND EXISTS (SELECT 1 FROM platform_admin_recovery_codes WHERE recovery_id=?3 AND used_at=?1)").bind(marker, admin.admin_id, recovery.recovery_id),
      env.DB.prepare("UPDATE platform_admin_challenges SET consumed_at=COALESCE(consumed_at,?1) WHERE admin_id=?2 AND EXISTS (SELECT 1 FROM platform_admin_recovery_codes WHERE recovery_id=?3 AND used_at=?1)").bind(marker, admin.admin_id, recovery.recovery_id),
      env.DB.prepare("UPDATE platform_admin_recovery_codes SET used_at=COALESCE(used_at,?1) WHERE admin_id=?2 AND EXISTS (SELECT 1 FROM platform_admin_recovery_codes WHERE recovery_id=?3 AND used_at=?1)").bind(marker, admin.admin_id, recovery.recovery_id),
      env.DB.prepare("INSERT INTO platform_admin_mfa (admin_id,pending_totp_secret_ciphertext,pending_totp_expires_at) SELECT ?1,?2,?3 WHERE EXISTS (SELECT 1 FROM platform_admin_recovery_codes WHERE recovery_id=?4 AND used_at=?5) ON CONFLICT(admin_id) DO UPDATE SET totp_secret_ciphertext=NULL,totp_enabled_at=NULL,last_accepted_totp_step=NULL,last_accepted_totp_challenge_id=NULL,pending_totp_secret_ciphertext=excluded.pending_totp_secret_ciphertext,pending_totp_expires_at=excluded.pending_totp_expires_at").bind(admin.admin_id, encryptedSecret, pendingExpiry, recovery.recovery_id, marker),
      env.DB.prepare("INSERT INTO platform_admin_devices (device_id,admin_id,device_label,public_key,key_algorithm,recovery_pending) SELECT ?1,?2,?3,?4,'P-256',1 WHERE EXISTS (SELECT 1 FROM platform_admin_mfa WHERE admin_id=?2 AND pending_totp_secret_ciphertext IS NOT NULL AND totp_enabled_at IS NULL)").bind(deviceId, admin.admin_id, label, enc.encode(body.public_key_pem)),
      env.DB.prepare("INSERT INTO platform_admin_challenges (challenge_id,admin_id,device_id,nonce_hash,purpose,expires_at) SELECT ?1,?2,?3,?4,'initial_enrollment',?5 WHERE EXISTS (SELECT 1 FROM platform_admin_devices WHERE device_id=?3 AND recovery_pending=1)").bind(challengeId, admin.admin_id, deviceId, await digest(nonce), expiry),
      env.DB.prepare("INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) SELECT ?1,?2,'admin.recovery.started','admin_device',?3,'success' WHERE EXISTS (SELECT 1 FROM platform_admin_challenges WHERE challenge_id=?3)").bind(crypto.randomUUID(), admin.admin_id, deviceId),
      env.DB.prepare("DELETE FROM platform_login_throttles WHERE throttle_key=?1 AND EXISTS (SELECT 1 FROM platform_admin_recovery_codes WHERE recovery_id=?2 AND used_at=?3)").bind(throttleKey, recovery.recovery_id, marker)
    ];
    const results = await env.DB.batch(statements);
    if ((results[0]?.meta?.changes ?? 0) !== 1 || (results[6]?.meta?.changes ?? 0) !== 1 ||
        (results[7]?.meta?.changes ?? 0) !== 1 || (results[8]?.meta?.changes ?? 0) !== 1) return json({ error: "recovery_conflict" }, 409);
    const uri = "otpauth://totp/" + encodeURIComponent("SnapDragon:" + admin.email) + "?secret=" + newSecret + "&issuer=SnapDragon&algorithm=SHA1&digits=6&period=30";
    return json({ status: "pending_recovery", device_id: deviceId, challenge_id: challengeId, nonce: b64u(nonce), purpose: "initial_enrollment", expires_at: expiry, provisioning_uri: uri, expires_in_seconds: 600 });
  }

  if (pathname === "/api/admin/security/devices/challenge" && request.method === "POST") {
    const admin = await currentAdmin(request, env); if (!admin) return json({ error: "unauthorized" }, 401);
    const body = await readBody(request);
    if (!body || typeof body.device_id !== "string") return json({ error: "invalid_request" }, 400);
    const device = await env.DB.prepare("SELECT device_id FROM platform_admin_devices WHERE device_id=?1 AND admin_id=?2 AND revoked_at IS NULL AND last_seen_at IS NULL AND recovery_pending=0").bind(body.device_id, admin.admin_id).first();
    if (!device) return json({ error: "enrollment_unavailable" }, 401);
    try {
      const ch = await issueChallenge(env, admin.admin_id, body.device_id, "initial_enrollment");
      return json({ challenge_id: ch.id, nonce: b64u(ch.nonce), purpose: "initial_enrollment", expires_at: ch.expires });
    } catch { return json({ error: "challenge_unavailable" }, 429); }
  }

  if (pathname === "/api/admin/device/recover/challenge" && request.method === "POST") {
    const body = await readBody(request);
    if (!body || typeof body.email !== "string" || typeof body.device_id !== "string") return json({ error: "invalid_request" }, 400);
    const row = await env.DB.prepare("SELECT a.admin_id,d.device_id FROM platform_admins a JOIN platform_admin_devices d ON d.admin_id=a.admin_id JOIN platform_admin_mfa m ON m.admin_id=a.admin_id WHERE a.email=?1 COLLATE NOCASE AND a.status='active' AND d.device_id=?2 AND d.revoked_at IS NULL AND d.last_seen_at IS NULL AND d.recovery_pending=1 AND m.totp_enabled_at IS NULL AND m.pending_totp_expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now')").bind(body.email.trim().toLowerCase(), body.device_id).first<{ admin_id: string; device_id: string }>();
    if (!row) return json({ error: "recovery_challenge_unavailable" }, 401);
    try {
      const ch = await issueChallenge(env, row.admin_id, row.device_id, "initial_enrollment");
      return json({ challenge_id: ch.id, nonce: b64u(ch.nonce), purpose: "initial_enrollment", expires_at: ch.expires });
    } catch { return json({ error: "challenge_unavailable" }, 429); }
  }

  if (pathname === "/api/admin/device/challenge" && request.method === "POST") {
    const body = await readBody(request);
    if (!body || typeof body.email !== "string" || typeof body.device_id !== "string") return json({ error: "invalid_request" }, 400);
    const purpose = body.purpose === undefined ? "login" : body.purpose;
    if (purpose !== "login" && purpose !== "refresh") return json({ error: "invalid_request" }, 400);
    const email = body.email.trim().toLowerCase();
    const row = await env.DB.prepare("SELECT a.admin_id,d.device_id FROM platform_admins a JOIN platform_admin_devices d ON d.admin_id=a.admin_id WHERE a.email=?1 COLLATE NOCASE AND a.status='active' AND d.device_id=?2 AND d.revoked_at IS NULL AND d.last_seen_at IS NOT NULL")
      .bind(email, body.device_id).first<{ admin_id: string; device_id: string }>();
    if (!row) return json({ error: "challenge_unavailable" }, 401);
    try {
      const ch = await issueChallenge(env, row.admin_id, row.device_id, purpose);
      return json({ challenge_id: ch.id, nonce: b64u(ch.nonce), purpose, expires_at: ch.expires });
    } catch { return json({ error: "challenge_unavailable" }, 429); }
  }

  if (pathname === "/api/admin/device/login" && request.method === "POST") {
    const body = await readBody(request);
    if (!body || typeof body.email !== "string" || typeof body.password !== "string" || typeof body.pin !== "string" || typeof body.totp_code !== "string" ||
        typeof body.device_id !== "string" || typeof body.challenge_id !== "string" || typeof body.challenge_nonce !== "string" || typeof body.device_signature !== "string") return json({ error: "invalid_request" }, 400);
    if (body.password.length < 1 || body.password.length > 1024 || !/^\d{6}$/.test(body.pin)) return json({ error: "invalid_request" }, 400);
    const email = body.email.trim().toLowerCase(), ip = request.headers.get("CF-Connecting-IP") ?? "unknown";
    const throttleKey = await sha256Hex(email + "|" + ip);
    const throttle = await env.DB.prepare("SELECT failure_count,blocked_until FROM platform_login_throttles WHERE throttle_key=?1").bind(throttleKey).first<{ failure_count: number; blocked_until: string | null }>();
    if (throttle?.blocked_until && Date.parse(throttle.blocked_until) > Date.now()) return json({ error: "login_temporarily_blocked" }, 429, { "Retry-After": "900" });
    const admin = await env.DB.prepare("SELECT admin_id,email,password_hash,pin_hash FROM platform_admins WHERE email=?1 COLLATE NOCASE AND status='active'").bind(email).first<Admin & { password_hash: string; pin_hash: string | null }>();
    const passOk = admin ? await verifyPassword(body.password, admin.password_hash) : await verifyPassword(body.password, DUMMY_PASSWORD_HASH);
    const pinPepper = env.ADMIN_MFA_ENCRYPTION_KEY ?? "";
    const pinOk = admin?.pin_hash && pinPepper.length >= 32
      ? await verifyPassword(body.pin + pinPepper, admin.pin_hash)
      : await verifyPassword(body.pin + (pinPepper || "missing-server-pepper"), DUMMY_PASSWORD_HASH);
    if (!admin || !passOk || !pinOk) {
      await env.DB.prepare("INSERT INTO platform_login_throttles (throttle_key,failure_count,window_started_at,blocked_until) VALUES (?1,1,strftime('%Y-%m-%dT%H:%M:%fZ','now'),NULL) ON CONFLICT(throttle_key) DO UPDATE SET failure_count=CASE WHEN window_started_at<=strftime('%Y-%m-%dT%H:%M:%fZ','now','-15 minutes') THEN 1 ELSE failure_count+1 END,window_started_at=CASE WHEN window_started_at<=strftime('%Y-%m-%dT%H:%M:%fZ','now','-15 minutes') THEN strftime('%Y-%m-%dT%H:%M:%fZ','now') ELSE window_started_at END,blocked_until=CASE WHEN failure_count>=4 THEN strftime('%Y-%m-%dT%H:%M:%fZ','now','+15 minutes') ELSE blocked_until END").bind(throttleKey).run();
      return json({ error: "invalid_credentials" }, 401);
    }
    const key = await getMfaKey(env); if (!key) return json({ error: "mfa_unavailable" }, 503);
    const mfa = await env.DB.prepare("SELECT totp_secret_ciphertext FROM platform_admin_mfa WHERE admin_id=?1 AND totp_enabled_at IS NOT NULL").bind(admin.admin_id).first<{ totp_secret_ciphertext: Uint8Array }>();
    const secret = mfa ? await decryptTotp(mfa.totp_secret_ciphertext, key, admin.admin_id) : null;
    const step = secret ? await totpStep(secret, body.totp_code) : null;
    const nonce = unb64u(body.challenge_nonce, 40, 44), signature = unb64u(body.device_signature, 80, 180);
    const device = await env.DB.prepare("SELECT device_id,admin_id,public_key,key_algorithm,revoked_at,last_seen_at FROM platform_admin_devices WHERE device_id=?1 AND admin_id=?2 AND revoked_at IS NULL AND last_seen_at IS NOT NULL").bind(body.device_id, admin.admin_id).first<Device>();
    if (!secret || step === null || !nonce || nonce.length !== 32 || !signature || !device ||
        !await verifyDeviceSignature(device, body.challenge_id, nonce, "login", signature)) {
      await recordLoginFailure(env, throttleKey);
      await audit(env, admin.admin_id, "admin.login.device_denied", "admin_session", body.challenge_id, "denied");
      return json({ error: "invalid_credentials" }, 401);
    }
    const challenge = await env.DB.prepare("SELECT challenge_id FROM platform_admin_challenges WHERE challenge_id=?1 AND admin_id=?2 AND device_id=?3 AND purpose='login' AND nonce_hash=?4 AND consumed_at IS NULL AND expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now')").bind(body.challenge_id, admin.admin_id, body.device_id, await digest(nonce)).first();
    if (!challenge) return json({ error: "invalid_credentials" }, 401);
    const refresh = freshToken("sd_rt_", 48), access = freshToken("sd_at_", 32);
    const refreshHash = await digest(refresh), accessHash = await digest(access);
    const sessionId = crypto.randomUUID(), familyId = crypto.randomUUID(), tokenId = crypto.randomUUID();
    const marker = new Date().toISOString(), refreshExpiry = new Date(Date.now() + REFRESH_TTL * 1000).toISOString(), accessExpiry = new Date(Date.now() + ACCESS_TTL * 1000).toISOString();
    const results = await env.DB.batch([
      env.DB.prepare("UPDATE platform_admin_mfa SET last_accepted_totp_step=?1,last_accepted_totp_challenge_id=?2 WHERE admin_id=?3 AND totp_enabled_at IS NOT NULL AND (last_accepted_totp_step IS NULL OR last_accepted_totp_step<?1) AND EXISTS (SELECT 1 FROM platform_admin_challenges WHERE challenge_id=?2 AND admin_id=?3 AND device_id=?4 AND purpose='login' AND nonce_hash=?5 AND consumed_at IS NULL AND expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now'))").bind(step, body.challenge_id, admin.admin_id, body.device_id, await digest(nonce)),
      env.DB.prepare("UPDATE platform_admin_challenges SET consumed_at=?1 WHERE challenge_id=?2 AND admin_id=?3 AND device_id=?4 AND purpose='login' AND nonce_hash=?5 AND consumed_at IS NULL AND expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now') AND EXISTS (SELECT 1 FROM platform_admin_mfa WHERE admin_id=?3 AND last_accepted_totp_challenge_id=?2 AND last_accepted_totp_step=?6)").bind(marker, body.challenge_id, admin.admin_id, body.device_id, await digest(nonce), step),
      env.DB.prepare("INSERT INTO platform_admin_refresh_sessions (session_id,admin_id,device_id,refresh_token_hash,family_id,expires_at) SELECT ?1,?2,?3,?4,?5,?6 WHERE EXISTS (SELECT 1 FROM platform_admin_challenges WHERE challenge_id=?7 AND consumed_at=?8) AND EXISTS (SELECT 1 FROM platform_admin_mfa WHERE admin_id=?2 AND last_accepted_totp_challenge_id=?7 AND last_accepted_totp_step=?9) AND EXISTS (SELECT 1 FROM platform_admins WHERE admin_id=?2 AND status='active') AND EXISTS (SELECT 1 FROM platform_admin_devices WHERE device_id=?3 AND admin_id=?2 AND revoked_at IS NULL)").bind(sessionId, admin.admin_id, body.device_id, refreshHash, familyId, refreshExpiry, body.challenge_id, marker, step),
      env.DB.prepare("INSERT INTO platform_admin_access_tokens (token_id,session_id,token_hash,expires_at) SELECT ?1,?2,?3,?4 WHERE EXISTS (SELECT 1 FROM platform_admin_refresh_sessions WHERE session_id=?2)").bind(tokenId, sessionId, accessHash, accessExpiry),
      env.DB.prepare("UPDATE platform_sessions SET revoked_at=?1 WHERE admin_id=?2 AND revoked_at IS NULL AND EXISTS (SELECT 1 FROM platform_admin_access_tokens WHERE token_id=?3)").bind(marker, admin.admin_id, tokenId),
      env.DB.prepare("UPDATE platform_admin_devices SET last_seen_at=?1 WHERE device_id=?2 AND admin_id=?3").bind(marker, body.device_id, admin.admin_id),
      env.DB.prepare("UPDATE platform_admins SET last_login_at=?1 WHERE admin_id=?2").bind(marker, admin.admin_id),
      env.DB.prepare("INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) SELECT ?1,?2,'admin.device_login','admin_session',?3,'success' WHERE EXISTS (SELECT 1 FROM platform_admin_access_tokens WHERE token_id=?4)").bind(crypto.randomUUID(), admin.admin_id, sessionId, tokenId),
      env.DB.prepare("DELETE FROM platform_login_throttles WHERE throttle_key=?1").bind(throttleKey)
    ]);
    if ((results[0]?.meta?.changes ?? 0) !== 1 || (results[1]?.meta?.changes ?? 0) !== 1 || (results[2]?.meta?.changes ?? 0) !== 1 || (results[3]?.meta?.changes ?? 0) !== 1) return json({ error: "invalid_credentials" }, 401);
    return json({ status: "ok", admin: { id: admin.admin_id, email: admin.email }, access_token: access, access_expires_in: ACCESS_TTL, refresh_token: refresh, refresh_expires_at: refreshExpiry, session_id: sessionId }, 200, { "Set-Cookie": cookie(access, ACCESS_TTL) });
  }

  if (pathname === "/api/admin/device/refresh" && request.method === "POST") {
    const body = await readBody(request);
    if (!body || typeof body.refresh_token !== "string" || typeof body.challenge_id !== "string" || typeof body.challenge_nonce !== "string" || typeof body.device_signature !== "string") return json({ error: "invalid_request" }, 400);
    const raw = body.refresh_token;
    if (!raw.startsWith("sd_rt_") || raw.length < 60 || raw.length > 128) return json({ error: "invalid_refresh_token" }, 401);
    const row = await env.DB.prepare("SELECT session_id,admin_id,device_id,family_id,revoked_at,expires_at FROM platform_admin_refresh_sessions WHERE refresh_token_hash=?1").bind(await digest(raw)).first<{ session_id: string; admin_id: string; device_id: string; family_id: string; revoked_at: string | null; expires_at: string }>();
    if (!row) return json({ error: "invalid_refresh_token" }, 401);
    const nonce = unb64u(body.challenge_nonce, 40, 44), signature = unb64u(body.device_signature, 80, 180);
    const device = await env.DB.prepare("SELECT device_id,admin_id,public_key,key_algorithm,revoked_at,last_seen_at FROM platform_admin_devices WHERE device_id=?1 AND admin_id=?2 AND revoked_at IS NULL AND last_seen_at IS NOT NULL").bind(row.device_id, row.admin_id).first<Device>();
    if (!nonce || nonce.length !== 32 || !signature || !device || !await verifyDeviceSignature(device, body.challenge_id, nonce, "refresh", signature)) return json({ error: "invalid_refresh_token" }, 401);
    const challengeHash = await digest(nonce);
    const ch = await env.DB.prepare("SELECT challenge_id FROM platform_admin_challenges WHERE challenge_id=?1 AND admin_id=?2 AND device_id=?3 AND purpose='refresh' AND nonce_hash=?4 AND consumed_at IS NULL AND expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now')").bind(body.challenge_id, row.admin_id, row.device_id, challengeHash).first();
    if (!ch) return json({ error: "invalid_refresh_token" }, 401);
    if (row.revoked_at) {
      const marker = new Date().toISOString();
      await env.DB.batch([
        env.DB.prepare("UPDATE platform_admin_challenges SET consumed_at=?1 WHERE challenge_id=?2 AND consumed_at IS NULL").bind(marker, body.challenge_id),
        env.DB.prepare("UPDATE platform_admin_refresh_sessions SET revoked_at=COALESCE(revoked_at,?1) WHERE family_id=?2").bind(marker, row.family_id),
        env.DB.prepare("INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) VALUES (?1,?2,'admin.refresh_reuse_detected','session_family',?3,'denied')").bind(crypto.randomUUID(), row.admin_id, row.family_id)
      ]);
      return json({ error: "refresh_reuse_detected" }, 401);
    }
    if (Date.parse(row.expires_at) <= Date.now()) return json({ error: "refresh_expired" }, 401);
    const refresh = freshToken("sd_rt_", 48), access = freshToken("sd_at_", 32);
    const sessionId = crypto.randomUUID(), tokenId = crypto.randomUUID(), refreshExpiry = new Date(Date.now() + REFRESH_TTL * 1000).toISOString(), accessExpiry = new Date(Date.now() + ACCESS_TTL * 1000).toISOString(), marker = new Date().toISOString();
    const results = await env.DB.batch([
      env.DB.prepare("UPDATE platform_admin_challenges SET consumed_at=?1 WHERE challenge_id=?2 AND admin_id=?3 AND device_id=?4 AND purpose='refresh' AND nonce_hash=?5 AND consumed_at IS NULL AND expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now')").bind(marker, body.challenge_id, row.admin_id, row.device_id, challengeHash),
      env.DB.prepare("INSERT INTO platform_admin_refresh_sessions (session_id,admin_id,device_id,refresh_token_hash,family_id,expires_at) SELECT ?1,?2,?3,?4,?5,?6 WHERE EXISTS (SELECT 1 FROM platform_admin_challenges WHERE challenge_id=?7 AND consumed_at=?8) AND EXISTS (SELECT 1 FROM platform_admin_refresh_sessions WHERE session_id=?9 AND revoked_at IS NULL AND expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now')) AND EXISTS (SELECT 1 FROM platform_admins WHERE admin_id=?2 AND status='active') AND EXISTS (SELECT 1 FROM platform_admin_devices WHERE device_id=?3 AND revoked_at IS NULL)").bind(sessionId, row.admin_id, row.device_id, await digest(refresh), row.family_id, refreshExpiry, body.challenge_id, marker, row.session_id),
      env.DB.prepare("UPDATE platform_admin_refresh_sessions SET revoked_at=?1,last_used_at=?1,replaced_by_session_id=?2 WHERE session_id=?3 AND revoked_at IS NULL AND EXISTS (SELECT 1 FROM platform_admin_refresh_sessions WHERE session_id=?2)").bind(marker, sessionId, row.session_id),
      env.DB.prepare("INSERT INTO platform_admin_access_tokens (token_id,session_id,token_hash,expires_at) SELECT ?1,?2,?3,?4 WHERE EXISTS (SELECT 1 FROM platform_admin_refresh_sessions WHERE session_id=?2)").bind(tokenId, sessionId, await digest(access), accessExpiry),
      env.DB.prepare("INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) SELECT ?1,?2,'admin.session.refreshed','admin_session',?3,'success' WHERE EXISTS (SELECT 1 FROM platform_admin_access_tokens WHERE token_id=?4)").bind(crypto.randomUUID(), row.admin_id, sessionId, tokenId)
    ]);
    if ((results[0]?.meta?.changes ?? 0) !== 1 || (results[1]?.meta?.changes ?? 0) !== 1 || (results[2]?.meta?.changes ?? 0) !== 1 || (results[3]?.meta?.changes ?? 0) !== 1) return json({ error: "invalid_refresh_token" }, 401);
    return json({ status: "ok", access_token: access, access_expires_in: ACCESS_TTL, refresh_token: refresh, refresh_expires_at: refreshExpiry, session_id: sessionId }, 200, { "Set-Cookie": cookie(access, ACCESS_TTL) });
  }

  if (pathname === "/api/admin/device/logout" && request.method === "POST") {
    const admin = await currentAdmin(request, env); if (!admin) return json({ error: "unauthorized" }, 401);
    const authorization = request.headers.get("Authorization") ?? "";
    const bearer = authorization.startsWith("Bearer ") ? authorization.slice(7).trim() : "";
    const token = readSessionCookie(request) ?? (/^[A-Za-z0-9_-]{40,96}$/.test(bearer) ? bearer : null);
    if (!token) return json({ error: "unauthorized" }, 401);
    const hash = await digest(token);
    const session = await env.DB.prepare("SELECT s.session_id FROM platform_admin_access_tokens t JOIN platform_admin_refresh_sessions s ON s.session_id=t.session_id WHERE t.token_hash=?1 AND s.admin_id=?2 AND s.revoked_at IS NULL").bind(hash, admin.admin_id).first<{ session_id: string }>();
    if (session) {
      await env.DB.batch([
        env.DB.prepare("UPDATE platform_admin_refresh_sessions SET revoked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE session_id=?1").bind(session.session_id),
        env.DB.prepare("INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) VALUES (?1,?2,'admin.session.revoked','admin_session',?3,'success')").bind(crypto.randomUUID(), admin.admin_id, session.session_id)
      ]);
    }
    return json({ status: "ok" }, 200, { "Set-Cookie": clearSessionCookie() });
  }
  return null;
}
