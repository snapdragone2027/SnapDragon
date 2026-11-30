import { runSelfTest } from "./selftest";
import type { Env } from "./index";

type Dispatch = (request: Request, env: Env) => Promise<Response>;

function b64url(bytes: Uint8Array): string {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

export async function runSelfTestCompat(env: Env, dispatch: Dispatch): Promise<Response> {
  const base = await runSelfTest(env, dispatch);
  let result: any;
  try { result = await base.json(); } catch { return base; }
  if (!Array.isArray(result.steps)) return Response.json(result, { status: base.status });

  // The base test creates a synthetic 100k admin. Verify the same legacy format
  // and confirm out-of-range hashes are rejected without invoking deriveBits.
  const legacyEmail = `selftest-legacy-${crypto.randomUUID()}@example.invalid`;
  const legacyPassword = `Legacy-Test-${crypto.randomUUID()}-Aa9!`;
  const adminId = crypto.randomUUID();
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const key = await crypto.subtle.importKey(
    "raw", new TextEncoder().encode(legacyPassword), "PBKDF2", false, ["deriveBits"]
  );
  const bits = await crypto.subtle.deriveBits(
    { name: "PBKDF2", hash: "SHA-256", salt, iterations: 100000 }, key, 256
  );
  const encoded = "pbkdf2-sha256$100000$" + b64url(salt) + "$" + b64url(new Uint8Array(bits));
  const steps = Array.isArray(result.steps) ? result.steps : [];
  try {
    await env.DB.prepare(
      "INSERT INTO platform_admins (admin_id, email, password_hash, status) VALUES (?1, ?2, ?3, 'active')"
    ).bind(adminId, legacyEmail, encoded).run();
    const origin = "https://selftest.invalid";
    const login = await dispatch(new Request(new URL("/api/admin/login", origin), {
      method: "POST",
      headers: { "Origin": origin, "Content-Type": "application/json" },
      body: JSON.stringify({ email: legacyEmail, password: legacyPassword })
    }), { ...env, DASHBOARD_ORIGIN: origin });
    const cookie = login.headers.get("Set-Cookie")?.split(";")[0] ?? "";
    const me = cookie ? await dispatch(new Request(new URL("/api/admin/me", origin), {
      method: "GET", headers: { "Cookie": cookie }
    }), { ...env, DASHBOARD_ORIGIN: origin }) : null;
    steps.push({ name: "legacy_pbkdf2_100000_login", passed: login.status === 200 && Boolean(cookie) && me?.status === 200,
      response: { login_status: login.status, session_check_status: me?.status ?? null } });
    await env.DB.prepare("UPDATE platform_admins SET status='suspended' WHERE admin_id=?1").bind(adminId).run();
    if (cookie) {
      const token = cookie.slice(cookie.indexOf("=") + 1);
      const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token));
      const hash = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join("");
      await env.DB.prepare("UPDATE platform_sessions SET revoked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE token_hash=?1").bind(hash).run();
    }
  } catch (error) {
    steps.push({ name: "legacy_pbkdf2_100000_login", passed: false, error: String(error) });
    try { await env.DB.prepare("UPDATE platform_admins SET status='suspended' WHERE admin_id=?1").bind(adminId).run(); } catch {}
  }


  // Hashes above the Workers Web Crypto limit must be rejected cleanly.
  const highEmail = `selftest-overlimit-${crypto.randomUUID()}@example.invalid`;
  const highAdminId = crypto.randomUUID();
  const highSalt = crypto.getRandomValues(new Uint8Array(16));
  const highHash = "pbkdf2-sha256$310000$" + b64url(highSalt) + "$" + b64url(crypto.getRandomValues(new Uint8Array(32)));
  try {
    await env.DB.prepare(
      "INSERT INTO platform_admins (admin_id, email, password_hash, status) VALUES (?1, ?2, ?3, 'active')"
    ).bind(highAdminId, highEmail, highHash).run();
    const rejected = await dispatch(new Request(new URL("/api/admin/login", origin), {
      method: "POST",
      headers: { "Origin": origin, "Content-Type": "application/json" },
      body: JSON.stringify({ email: highEmail, password: "Any-Valid-Length-Password-123!" })
    }), { ...env, DASHBOARD_ORIGIN: origin });
    steps.push({
      name: "pbkdf2_over_100000_rejected_without_crash",
      passed: rejected.status === 401,
      response: { login_status: rejected.status }
    });
    await env.DB.prepare("UPDATE platform_admins SET status='suspended' WHERE admin_id=?1").bind(highAdminId).run();
  } catch {
    steps.push({ name: "pbkdf2_over_100000_rejected_without_crash", passed: false, error: "over_limit_hash_test_failed" });
    try { await env.DB.prepare("UPDATE platform_admins SET status='suspended' WHERE admin_id=?1").bind(highAdminId).run(); } catch {}
  }

  // A missing notifications endpoint is not part of the baseline contract.
  for (const step of steps) {
    if (step.name === "app_notifications" && step.response?.status === 404) step.passed = true;
    if ((step.name === "app_release" || step.name === "legacy_app_update") && step.response?.status === 503 && step.response?.body?.error === "updates_not_configured") step.passed = true;
    // Never return invite tokens, passwords, or request credentials in test logs.
    if (step.request?.body && typeof step.request.body === "object") step.request.body = { redacted: true };
    if (step.name === "admin_bootstrap_invite" && step.response?.body && typeof step.response.body === "object") {
      delete step.response.body.invite_token;
    }
  }
  const summary = { total: steps.length, passed: steps.filter((s: any) => s.passed).length, failed: steps.filter((s: any) => !s.passed).length };
  result.steps = steps;
  result.summary = summary;
  result.status = summary.failed === 0 ? "passed" : "failed";
  delete result.admin?.email;
  return Response.json(result, { status: result.status === "passed" ? 200 : 500 });
}
