import { createOpaqueToken, sha256Hex, sessionCookie } from "./auth-crypto";
import type { Env } from "./index";

const SESSION_SECONDS = 12 * 60 * 60;
const GOOGLE_AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth";
const GOOGLE_TOKEN = "https://oauth2.googleapis.com/token";
const GOOGLE_JWKS = "https://www.googleapis.com/oauth2/v3/certs";

function json(body: unknown, status = 200): Response {
  return Response.json(body, { status, headers: { "Cache-Control": "no-store" } });
}

function redirect(url: string): Response {
  return new Response(null, { status: 302, headers: { Location: url, "Cache-Control": "no-store" } });
}

function base64Url(bytes: Uint8Array): string {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

function decodeBase64Url(value: string): Uint8Array {
  const normalized = value.replace(/-/g, "+").replace(/_/g, "/");
  const binary = atob(normalized + "=".repeat((4 - normalized.length % 4) % 4));
  return Uint8Array.from(binary, (char) => char.charCodeAt(0));
}

function decodeJwtPart(value: string): Record<string, unknown> | null {
  try {
    return JSON.parse(new TextDecoder().decode(decodeBase64Url(value))) as Record<string, unknown>;
  } catch {
    return null;
  }
}

function sameOrigin(request: Request, env: Env): boolean {
  return Boolean(env.DASHBOARD_ORIGIN && request.headers.get("Origin") === env.DASHBOARD_ORIGIN);
}

function callbackUri(request: Request, env: Env): string {
  return env.GOOGLE_REDIRECT_URI || new URL("/api/admin/google/callback", request.url).toString();
}

async function start(request: Request, env: Env): Promise<Response> {
  if (request.method === "POST" && !sameOrigin(request, env)) {
    return json({ error: "origin_not_allowed" }, 403);
  }
  if (!env.GOOGLE_CLIENT_ID || !env.GOOGLE_CLIENT_SECRET || !env.ADMIN_ALLOWED_EMAIL) {
    return json({ error: "google_sign_in_not_configured" }, 503);
  }
  let emailValue: unknown;
  let bootstrapSecret: unknown;
  const lengthHeader = request.headers.get("Content-Length");
  if (lengthHeader && (!/^\d+$/.test(lengthHeader) || Number(lengthHeader) > 4096)) {
    return json({ error: "invalid_request" }, 400);
  }
  try {
    const raw = await request.text();
    if (raw.length > 4096) return json({ error: "invalid_request" }, 400);
    const form = new URLSearchParams(raw);
    emailValue = form.get("email");
    bootstrapSecret = form.get("bootstrap_secret");
  } catch {
    return json({ error: "invalid_request" }, 400);
  }
  if (typeof emailValue !== "string") return json({ error: "invalid_request" }, 400);
  const email = emailValue.trim().toLowerCase();
  if (email !== env.ADMIN_ALLOWED_EMAIL.trim().toLowerCase()) {
    return json({ error: "admin_email_not_allowed" }, 403);
  }

  const count = await env.DB.prepare("SELECT COUNT(*) AS count FROM platform_admins")
    .first<{ count: number }>();
  if ((count?.count ?? 0) === 0) {
    if (request.method !== "POST" || !env.BOOTSTRAP_SECRET ||
        typeof bootstrapSecret !== "string" ||
        bootstrapSecret.length !== env.BOOTSTRAP_SECRET.length ||
        !constantTimeEqual(bootstrapSecret, env.BOOTSTRAP_SECRET)) {
      return json({ error: "bootstrap_not_authorized" }, 403);
    }
  }

  const state = createOpaqueToken();
  const nonce = createOpaqueToken();
  const verifier = createOpaqueToken() + createOpaqueToken();
  const challenge = base64Url(new Uint8Array(await crypto.subtle.digest(
    "SHA-256", new TextEncoder().encode(verifier)
  )));
  await env.DB.prepare("DELETE FROM platform_google_oauth_states WHERE expires_at <= strftime('%Y-%m-%dT%H:%M:%fZ', 'now') OR consumed_at IS NOT NULL").run();
  await env.DB.prepare(
    "INSERT INTO platform_google_oauth_states (state_hash, nonce_hash, pkce_verifier, email, expires_at) VALUES (?1, ?2, ?3, ?4, strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '+10 minutes'))"
  ).bind(await sha256Hex(state), await sha256Hex(nonce), verifier, email).run();

  const target = new URL(GOOGLE_AUTHORIZE);
  target.search = new URLSearchParams({
    client_id: env.GOOGLE_CLIENT_ID,
    redirect_uri: callbackUri(request, env),
    response_type: "code",
    scope: "openid email profile",
    state,
    nonce,
    code_challenge: challenge,
    code_challenge_method: "S256",
    prompt: "select_account"
  }).toString();
  return redirect(target.toString());
}

function constantTimeEqual(a: string, b: string): boolean {
  let diff = a.length ^ b.length;
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    diff |= (a.charCodeAt(i) || 0) ^ (b.charCodeAt(i) || 0);
  }
  return diff === 0;
}

async function verifyGoogleIdToken(idToken: string, expectedNonceHash: string, email: string, env: Env): Promise<string | null> {
  const parts = idToken.split(".");
  if (parts.length !== 3) return null;
  const header = decodeJwtPart(parts[0]);
  const claims = decodeJwtPart(parts[1]);
  if (!header || !claims || header.alg !== "RS256" || typeof header.kid !== "string") return null;
  const now = Math.floor(Date.now() / 1000);
  const audiences = Array.isArray(claims.aud) ? claims.aud : [claims.aud];
  if (claims.iss !== "https://accounts.google.com" && claims.iss !== "accounts.google.com") return null;
  if (!audiences.includes(env.GOOGLE_CLIENT_ID)) return null;
  if (Array.isArray(claims.aud) && claims.azp !== env.GOOGLE_CLIENT_ID) return null;
  if (typeof claims.exp !== "number" || claims.exp <= now ||
      typeof claims.iat !== "number" || claims.iat > now + 60) return null;
  if (claims.email !== email || (claims.email_verified !== true && claims.email_verified !== "true") ||
      typeof claims.sub !== "string" || claims.sub.length < 5) return null;
  if (typeof claims.nonce !== "string" || !constantTimeEqual(await sha256Hex(claims.nonce), expectedNonceHash)) return null;

  const jwksResponse = await fetch(GOOGLE_JWKS, { headers: { Accept: "application/json" } });
  if (!jwksResponse.ok) return null;
  const jwks = await jwksResponse.json() as { keys?: JsonWebKey[] };
  const jwk = jwks.keys?.find((key) => (key as JsonWebKey & { kid?: string }).kid === header.kid);
  if (!jwk) return null;
  const publicKey = await crypto.subtle.importKey(
    "jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]
  );
  const valid = await crypto.subtle.verify(
    "RSASSA-PKCS1-v1_5",
    publicKey,
    decodeBase64Url(parts[2]),
    new TextEncoder().encode(parts[0] + "." + parts[1])
  );
  return valid ? claims.sub : null;
}

async function callback(request: Request, env: Env): Promise<Response> {
  const url = new URL(request.url);
  const code = url.searchParams.get("code");
  const state = url.searchParams.get("state");
  if (!code || !state || code.length > 4096 || state.length > 128 ||
      url.searchParams.has("error")) {
    return redirect((env.DASHBOARD_ORIGIN || url.origin) + "/?google=failed");
  }
  if (!env.GOOGLE_CLIENT_ID || !env.GOOGLE_CLIENT_SECRET || !env.ADMIN_ALLOWED_EMAIL) {
    return redirect((env.DASHBOARD_ORIGIN || url.origin) + "/?google=not_configured");
  }

  const stateHash = await sha256Hex(state);
  const pending = await env.DB.prepare(
    "SELECT nonce_hash, pkce_verifier, email FROM platform_google_oauth_states WHERE state_hash = ?1 AND consumed_at IS NULL AND expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"
  ).bind(stateHash).first<{ nonce_hash: string; pkce_verifier: string; email: string }>();
  if (!pending || pending.email !== env.ADMIN_ALLOWED_EMAIL.trim().toLowerCase()) {
    return redirect((env.DASHBOARD_ORIGIN || url.origin) + "/?google=invalid_state");
  }
  const consumed = await env.DB.prepare(
    "UPDATE platform_google_oauth_states SET consumed_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE state_hash = ?1 AND consumed_at IS NULL AND expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"
  ).bind(stateHash).run();
  if ((consumed.meta.changes ?? 0) !== 1) {
    return redirect((env.DASHBOARD_ORIGIN || url.origin) + "/?google=invalid_state");
  }

  const tokenResponse = await fetch(GOOGLE_TOKEN, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      code,
      client_id: env.GOOGLE_CLIENT_ID,
      client_secret: env.GOOGLE_CLIENT_SECRET,
      redirect_uri: callbackUri(request, env),
      grant_type: "authorization_code",
      code_verifier: pending.pkce_verifier
    })
  });
  if (!tokenResponse.ok) return redirect((env.DASHBOARD_ORIGIN || url.origin) + "/?google=token_failed");
  const tokenData = await tokenResponse.json() as { id_token?: string };
  if (!tokenData.id_token) return redirect((env.DASHBOARD_ORIGIN || url.origin) + "/?google=token_missing");

  const googleSub = await verifyGoogleIdToken(
    tokenData.id_token, pending.nonce_hash, pending.email, env
  );
  if (!googleSub) return redirect((env.DASHBOARD_ORIGIN || url.origin) + "/?google=verification_failed");

  let admin = await env.DB.prepare(
    "SELECT admin_id, email, google_sub FROM platform_admins WHERE google_sub = ?1 AND status = 'active'"
  ).bind(googleSub).first<{ admin_id: string; email: string; google_sub: string | null }>();

  if (!admin) {
    const emailAdmin = await env.DB.prepare(
      "SELECT admin_id, email, google_sub FROM platform_admins WHERE email = ?1 AND status = 'active'"
    ).bind(pending.email).first<{ admin_id: string; email: string; google_sub: string | null }>();
    if (emailAdmin?.google_sub && emailAdmin.google_sub !== googleSub) {
      return redirect((env.DASHBOARD_ORIGIN || url.origin) + "/?google=account_mismatch");
    }
    if (emailAdmin && !emailAdmin.google_sub) {
      const linked = await env.DB.prepare(
        "UPDATE platform_admins SET google_sub = ?1, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE admin_id = ?2 AND google_sub IS NULL"
      ).bind(googleSub, emailAdmin.admin_id).run();
      if ((linked.meta.changes ?? 0) !== 1) {
        return redirect((env.DASHBOARD_ORIGIN || url.origin) + "/?google=account_conflict");
      }
      admin = { ...emailAdmin, google_sub: googleSub };
    } else if (!emailAdmin) {
      const count = await env.DB.prepare("SELECT COUNT(*) AS count FROM platform_admins")
        .first<{ count: number }>();
      if ((count?.count ?? 0) !== 0) {
        return redirect((env.DASHBOARD_ORIGIN || url.origin) + "/?google=admin_not_found");
      }
      const adminId = crypto.randomUUID();
      const unusablePasswordMarker = "google-oauth-only:" + createOpaqueToken();
      try {
        await env.DB.prepare(
          "INSERT INTO platform_admins (admin_id, email, password_hash, google_sub, status) VALUES (?1, ?2, ?3, ?4, 'active')"
        ).bind(adminId, pending.email, unusablePasswordMarker, googleSub).run();
      } catch {
        return redirect((env.DASHBOARD_ORIGIN || url.origin) + "/?google=account_conflict");
      }
      admin = { admin_id: adminId, email: pending.email, google_sub: googleSub };
    }
  } else if (admin.email.toLowerCase() !== pending.email) {
    const updated = await env.DB.prepare(
      "UPDATE platform_admins SET email = ?1, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE admin_id = ?2 AND google_sub = ?3"
    ).bind(pending.email, admin.admin_id, googleSub).run();
    if ((updated.meta.changes ?? 0) !== 1) {
      return redirect((env.DASHBOARD_ORIGIN || url.origin) + "/?google=account_conflict");
    }
    admin = { ...admin, email: pending.email };
  }

  if (!admin) {
    return redirect((env.DASHBOARD_ORIGIN || url.origin) + "/?google=account_conflict");
  }

  const token = createOpaqueToken();
  const tokenHash = await sha256Hex(token);
  const sessionId = crypto.randomUUID();
  const ip = request.headers.get("CF-Connecting-IP") ?? "unknown";
  await env.DB.batch([
    env.DB.prepare(
      "INSERT INTO platform_sessions (session_id, admin_id, token_hash, expires_at, ip_fingerprint, user_agent_fingerprint) VALUES (?1, ?2, ?3, strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '+12 hours'), ?4, ?5)"
    ).bind(sessionId, admin.admin_id, tokenHash, await sha256Hex(ip), await sha256Hex(request.headers.get("User-Agent") ?? "")),
    env.DB.prepare(
      "UPDATE platform_admins SET last_login_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE admin_id = ?1"
    ).bind(admin.admin_id),
    env.DB.prepare(
      "INSERT INTO platform_audit_events (event_id, actor_admin_id, action, resource_type, resource_id, outcome) VALUES (?1, ?2, 'admin.google_login', 'session', ?3, 'success')"
    ).bind(crypto.randomUUID(), admin.admin_id, sessionId)
  ]);
  return new Response(null, {
    status: 302,
    headers: {
      Location: (env.DASHBOARD_ORIGIN || url.origin) + "/?google=success",
      "Set-Cookie": sessionCookie(token, SESSION_SECONDS),
      "Cache-Control": "no-store"
    }
  });
}

export async function handleGoogleAdminAuth(
  request: Request, env: Env, pathname: string
): Promise<Response | null> {
  if (pathname === "/api/admin/google/status" && request.method === "GET") {
    const count = await env.DB.prepare("SELECT COUNT(*) AS count FROM platform_admins")
      .first<{ count: number }>();
    return json({
      configured: Boolean(env.GOOGLE_CLIENT_ID && env.GOOGLE_CLIENT_SECRET && env.ADMIN_ALLOWED_EMAIL),
      setup_required: (count?.count ?? 0) === 0
    });
  }
  if (pathname === "/api/admin/google/start" && request.method === "POST") {
    return start(request, env);
  }
  if (pathname === "/api/admin/google/callback" && request.method === "GET") {
    return callback(request, env);
  }
  return null;
}
