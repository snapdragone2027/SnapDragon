import { createOpaqueToken, readSessionCookie, sessionCookie, sha256Hex, clearSessionCookie, verifyPassword, hashPassword } from "./auth-crypto";
import type { Env } from "./index";

const SESSION_SECONDS = 12 * 60 * 60;
const THROTTLE_WINDOW_SECONDS = 15 * 60;
const MAX_BODY_BYTES = 4096;
const DUMMY_PASSWORD_HASH = "pbkdf2-sha256$100000$AAECAwQFBgcICQoLDA0ODw$ZoRkR_hHXxmOXYWDOc_fa1CQSZnkzB83wirNi09DGho";

function json(body: unknown, status = 200, headers?: HeadersInit): Response {
  return Response.json(body, { status, headers });
}

async function parseLoginBody(request: Request): Promise<{ email: string; password: string; pin: string } | null> {
  const lengthHeader = request.headers.get("Content-Length");
  if (lengthHeader && (!/^\d+$/.test(lengthHeader) || Number(lengthHeader) > MAX_BODY_BYTES)) return null;
  if (!request.body) return null;
  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > MAX_BODY_BYTES) {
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
    const body: unknown = JSON.parse(new TextDecoder().decode(bytes));
    if (!body || typeof body !== "object" || Array.isArray(body)) return null;
    const value = body as Record<string, unknown>;
    if (typeof value.email !== "string" || typeof value.password !== "string" || typeof value.pin !== "string") return null;
    const email = value.email.trim().toLowerCase();
    if (email.length < 3 || email.length > 254 || !email.includes("@") ||
        value.password.length < 1 || value.password.length > 256 || !/^\d{6}$/.test(value.pin)) return null;
    return { email, password: value.password, pin: value.pin };
  } catch {
    return null;
  } finally {
    reader.releaseLock();
  }
}

async function readJsonObject(request: Request): Promise<Record<string, unknown> | null> {
  const lengthHeader = request.headers.get("Content-Length");
  if (lengthHeader && (!/^\d+$/.test(lengthHeader) || Number(lengthHeader) > MAX_BODY_BYTES)) return null;
  if (!request.body) return null;
  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > MAX_BODY_BYTES) {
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
    const body: unknown = JSON.parse(new TextDecoder().decode(bytes));
    return body && typeof body === "object" && !Array.isArray(body)
      ? body as Record<string, unknown> : null;
  } catch {
    return null;
  } finally {
    reader.releaseLock();
  }
}

function safeEqual(left: string, right: string): boolean {
  let difference = left.length ^ right.length;
  const length = Math.max(left.length, right.length);
  for (let i = 0; i < length; i++) {
    difference |= (left.charCodeAt(i) || 0) ^ (right.charCodeAt(i) || 0);
  }
  return difference === 0;
}

async function currentAdmin(request: Request, env: Env): Promise<{ admin_id: string; email: string } | null> {
  const authorization = request.headers.get("Authorization") ?? "";
  const token = authorization.startsWith("Bearer ") ? authorization.slice(7).trim() : "";
  if (/^[A-Za-z0-9_-]{40,64}$/.test(token)) {
    const tokenHash = await sha256Hex(token);
    const passwordSession = await env.DB.prepare(
      `SELECT a.admin_id, a.email FROM platform_sessions s
       JOIN platform_admins a ON a.admin_id = s.admin_id
       WHERE s.token_hash = ?1 AND s.revoked_at IS NULL
         AND s.expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
         AND a.status = 'active'`
    ).bind(tokenHash).first<{ admin_id: string; email: string }>();
    if (passwordSession) return passwordSession;
  }
  if (!token.startsWith("sd_at_") || token.length > 128) return null;
  const tokenDigest = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token)));
  return await env.DB.prepare(
    `SELECT a.admin_id, a.email
     FROM platform_admin_access_tokens t
     JOIN platform_admin_refresh_sessions s ON s.session_id = t.session_id
     JOIN platform_admins a ON a.admin_id = s.admin_id
     JOIN platform_admin_devices d ON d.device_id = s.device_id
     WHERE t.token_hash = ?1 AND t.expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
       AND s.revoked_at IS NULL AND s.expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
       AND d.revoked_at IS NULL AND a.status = 'active'`
  ).bind(tokenDigest).first<{ admin_id: string; email: string }>();
}

export async function handleAdminAuth(request: Request, env: Env, pathname: string): Promise<Response | null> {
  if (pathname === "/api/admin/bootstrap-invite" && request.method === "POST") {
    if (!env.DASHBOARD_ORIGIN || request.headers.get("Origin") !== env.DASHBOARD_ORIGIN) {
      return json({ error: "origin_not_allowed" }, 403);
    }
    if (!env.BOOTSTRAP_SECRET || env.BOOTSTRAP_SECRET.length < 32 ||
        !safeEqual(request.headers.get("X-SnapDragon-Bootstrap") ?? "", env.BOOTSTRAP_SECRET)) {
      return json({ error: "bootstrap_not_authorized" }, 403);
    }
    const body = await readJsonObject(request);
    if (!body || typeof body.email !== "string") return json({ error: "invalid_request" }, 400);
    const email = body.email.trim().toLowerCase();
    if (email.length < 3 || email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      return json({ error: "invalid_request" }, 400);
    }
    const existing = await env.DB.prepare("SELECT COUNT(*) AS count FROM platform_admins")
      .first<{ count: number }>();
    if ((existing?.count ?? 0) > 0) return json({ error: "bootstrap_already_used" }, 409);
    const inviteToken = createOpaqueToken();
    const inviteId = crypto.randomUUID();
    await env.DB.prepare(
      "INSERT INTO platform_admin_invites (invite_id, token_hash, email, expires_at) VALUES (?1, ?2, ?3, strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '+30 minutes'))"
    ).bind(inviteId, await sha256Hex(inviteToken), email).run();
    return json({ status: "ok", invite_token: inviteToken, expires_in_seconds: 1800 });
  }

  if (pathname === "/api/admin/enroll" && request.method === "POST") {
    if (!env.DASHBOARD_ORIGIN || request.headers.get("Origin") !== env.DASHBOARD_ORIGIN) {
      return json({ error: "origin_not_allowed" }, 403);
    }
    const body = await readJsonObject(request);
    if (!body || typeof body.email !== "string" || typeof body.invite_token !== "string" ||
        typeof body.password !== "string") return json({ error: "invalid_request" }, 400);
    const email = body.email.trim().toLowerCase();
    if (email.length < 3 || email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) ||
        body.invite_token.length < 40 || body.invite_token.length > 64 ||
        !/^[A-Za-z0-9_-]+$/.test(body.invite_token) ||
        body.password.length < 12 || body.password.length > 256) {
      return json({ error: "invalid_request" }, 400);
    }
    const tokenHash = await sha256Hex(body.invite_token);
    const invite = await env.DB.prepare(
      "SELECT invite_id, email, created_by FROM platform_admin_invites WHERE token_hash = ?1 AND email = ?2 COLLATE NOCASE AND consumed_at IS NULL AND revoked_at IS NULL AND expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"
    ).bind(tokenHash, email).first<{ invite_id: string; email: string; created_by: string | null }>();
    if (!invite) return json({ error: "invite_invalid_or_expired" }, 400);
    const invitedPin = typeof body.pin === "string" ? body.pin : null;
    if (invite.created_by !== null && (!invitedPin || !/^\d{6}$/.test(invitedPin))) {
      return json({ error: "six_digit_pin_required" }, 400);
    }
    if (invitedPin !== null && !/^\d{6}$/.test(invitedPin)) return json({ error: "invalid_pin" }, 400);
    let invitedPinHash: string | null = null;
    if (invitedPin !== null) {
      const pepper = env.ADMIN_MFA_ENCRYPTION_KEY;
      if (!pepper || pepper.length < 32) return json({ error: "pin_setup_unavailable" }, 503);
      invitedPinHash = await hashPassword(invitedPin + pepper);
    }
    const passwordHash = await hashPassword(body.password);
    const adminId = crypto.randomUUID();
    try {
      const results = await env.DB.batch([
        env.DB.prepare(
          "INSERT INTO platform_admins (admin_id, email, password_hash, status, pin_hash, pin_enabled_at) SELECT ?1, ?2, ?3, 'active', ?5, CASE WHEN ?5 IS NOT NULL THEN strftime('%Y-%m-%dT%H:%M:%fZ','now') ELSE NULL END FROM platform_admin_invites i WHERE i.invite_id = ?4 AND i.email = ?2 COLLATE NOCASE AND i.consumed_at IS NULL AND i.revoked_at IS NULL AND i.expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now') AND (i.created_by IS NOT NULL OR NOT EXISTS (SELECT 1 FROM platform_admins))"
        ).bind(adminId, email, passwordHash, invite.invite_id, invitedPinHash),
        env.DB.prepare(
          "UPDATE platform_admin_invites SET consumed_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE invite_id = ?1 AND consumed_at IS NULL AND EXISTS (SELECT 1 FROM platform_admins WHERE admin_id = ?2)"
        ).bind(invite.invite_id, adminId),
        env.DB.prepare(
          "INSERT INTO platform_audit_events (event_id, actor_admin_id, action, resource_type, resource_id, outcome) SELECT ?1, (SELECT created_by FROM platform_admin_invites WHERE invite_id = ?3), 'admin.enroll', 'admin', ?2, 'success' WHERE EXISTS (SELECT 1 FROM platform_admins WHERE admin_id = ?2)"
        ).bind(crypto.randomUUID(), adminId, invite.invite_id)
      ]);
      if ((results[0]?.meta?.changes ?? 0) !== 1 || (results[1]?.meta?.changes ?? 0) !== 1) {
        return json({ error: "invite_already_consumed" }, 409);
      }
    } catch (error) {
      console.error("Admin enrollment transaction failed:", error instanceof Error ? error.message : String(error));
      return json({ error: "enrollment_conflict" }, 409);
    }
    return json({ status: "ok", admin: { id: adminId, email } }, 201);
  }
  if (pathname === "/api/admin/pin/setup" && request.method === "POST") {
    if (!env.DASHBOARD_ORIGIN || request.headers.get("Origin") !== env.DASHBOARD_ORIGIN) {
      return json({ error: "origin_not_allowed" }, 403);
    }
    const body = await readJsonObject(request);
    if (!body || typeof body.email !== "string" || typeof body.password !== "string" || typeof body.pin !== "string" ||
        !/^\d{6}$/.test(body.pin) || body.password.length < 1 || body.password.length > 256) {
      return json({ error: "invalid_request" }, 400);
    }
    if (!env.BOOTSTRAP_SECRET || env.BOOTSTRAP_SECRET.length < 32 ||
        !safeEqual(request.headers.get("X-SnapDragon-Bootstrap") ?? "", env.BOOTSTRAP_SECRET)) {
      return json({ error: "pin_setup_not_authorized" }, 403);
    }
    const email = body.email.trim().toLowerCase();
    const clientIp = request.headers.get("CF-Connecting-IP") ?? "unknown";
    const throttleKey = await sha256Hex("admin-pin-setup|" + email + "|" + clientIp);
    const throttle = await env.DB.prepare("SELECT blocked_until FROM platform_login_throttles WHERE throttle_key=?1")
      .bind(throttleKey).first<{ blocked_until: string | null }>();
    if (throttle?.blocked_until && Date.parse(throttle.blocked_until) > Date.now()) {
      return json({ error: "pin_setup_temporarily_blocked" }, 429, { "Retry-After": String(THROTTLE_WINDOW_SECONDS) });
    }
    const admin = await env.DB.prepare("SELECT admin_id,password_hash,pin_hash FROM platform_admins WHERE email=?1 COLLATE NOCASE AND status='active'")
      .bind(email).first<{ admin_id: string; password_hash: string; pin_hash: string | null }>();
    const passwordOk = admin ? await verifyPassword(body.password, admin.password_hash) : await verifyPassword(body.password, DUMMY_PASSWORD_HASH);
    if (!admin || !passwordOk || admin.pin_hash) {
      await env.DB.prepare(
        `INSERT INTO platform_login_throttles (throttle_key,failure_count,window_started_at,blocked_until)
         VALUES (?1,1,strftime('%Y-%m-%dT%H:%M:%fZ','now'),NULL)
         ON CONFLICT(throttle_key) DO UPDATE SET
           failure_count=CASE WHEN window_started_at<=strftime('%Y-%m-%dT%H:%M:%fZ','now','-15 minutes') THEN 1 ELSE failure_count+1 END,
           window_started_at=CASE WHEN window_started_at<=strftime('%Y-%m-%dT%H:%M:%fZ','now','-15 minutes') THEN strftime('%Y-%m-%dT%H:%M:%fZ','now') ELSE window_started_at END,
           blocked_until=CASE WHEN failure_count>=4 THEN strftime('%Y-%m-%dT%H:%M:%fZ','now','+15 minutes') ELSE blocked_until END`
      ).bind(throttleKey).run();
      return json({ error: "pin_setup_rejected" }, 401);
    }
    const pinPepper = env.ADMIN_MFA_ENCRYPTION_KEY;
    if (!pinPepper || pinPepper.length < 32) return json({ error: "pin_setup_unavailable" }, 503);
    const pinHash = await hashPassword(body.pin + pinPepper);
    const marker = new Date().toISOString();
    const result = await env.DB.batch([
      env.DB.prepare("UPDATE platform_admins SET pin_hash=?1,pin_enabled_at=?2,updated_at=?2 WHERE admin_id=?3 AND pin_hash IS NULL AND status='active'")
        .bind(pinHash, marker, admin.admin_id),
      env.DB.prepare("INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) SELECT ?1,?2,'admin.pin.enabled','admin',?2,'success' WHERE EXISTS (SELECT 1 FROM platform_admins WHERE admin_id=?2 AND pin_hash=?3)")
        .bind(crypto.randomUUID(), admin.admin_id, pinHash),
      env.DB.prepare("DELETE FROM platform_login_throttles WHERE throttle_key=?1").bind(throttleKey)
    ]);
    if ((result[0]?.meta?.changes ?? 0) !== 1) return json({ error: "pin_already_configured" }, 409);
    return json({ status: "ok", pin_enabled: true });
  }

  if (pathname === "/api/admin/password-reset" && request.method === "POST") {
    if (!env.DASHBOARD_ORIGIN || request.headers.get("Origin") !== env.DASHBOARD_ORIGIN) {
      return json({ error: "origin_not_allowed" }, 403);
    }
    const body = await readJsonObject(request);
    if (!body || typeof body.email !== "string" || typeof body.new_password !== "string") {
      return json({ error: "invalid_request" }, 400);
    }
    const email = body.email.trim().toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) ||
        body.new_password.length < 12 || body.new_password.length > 256) {
      return json({ error: "invalid_request" }, 400);
    }
    const clientIp = request.headers.get("CF-Connecting-IP") ?? "unknown";
    const throttleKey = await sha256Hex(`admin-password-reset|${email}|${clientIp}`);
    const throttle = await env.DB.prepare(
      "SELECT failure_count, blocked_until FROM platform_login_throttles WHERE throttle_key = ?1"
    ).bind(throttleKey).first<{ failure_count: number; blocked_until: string | null }>();
    if (throttle?.blocked_until && Date.parse(throttle.blocked_until) > Date.now()) {
      return json({ error: "reset_temporarily_blocked" }, 429, { "Retry-After": String(THROTTLE_WINDOW_SECONDS) });
    }
    const suppliedSecret = request.headers.get("X-SnapDragon-Bootstrap") ?? "";
    if (!env.BOOTSTRAP_SECRET || env.BOOTSTRAP_SECRET.length < 32 ||
        !safeEqual(suppliedSecret, env.BOOTSTRAP_SECRET)) {
      await env.DB.prepare(
        `INSERT INTO platform_login_throttles
           (throttle_key, failure_count, window_started_at, blocked_until)
         VALUES (?1, 1, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'), NULL)
         ON CONFLICT(throttle_key) DO UPDATE SET
           failure_count = CASE WHEN window_started_at <= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-15 minutes') THEN 1 ELSE failure_count + 1 END,
           window_started_at = CASE WHEN window_started_at <= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-15 minutes') THEN strftime('%Y-%m-%dT%H:%M:%fZ', 'now') ELSE window_started_at END,
           blocked_until = CASE WHEN failure_count >= 4 THEN strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '+15 minutes') ELSE blocked_until END,
           updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')`
      ).bind(throttleKey).run();
      return json({ error: "password_reset_not_authorized" }, 403);
    }
    const admin = await env.DB.prepare(
      "SELECT admin_id FROM platform_admins WHERE email = ?1 COLLATE NOCASE AND status = 'active'"
    ).bind(email).first<{ admin_id: string }>();
    if (!admin) return json({ error: "admin_not_found" }, 404);
    const passwordHash = await hashPassword(body.new_password);
    const marker = new Date().toISOString();
    await env.DB.batch([
      env.DB.prepare("UPDATE platform_admins SET password_hash = ?1 WHERE admin_id = ?2 AND status = 'active'").bind(passwordHash, admin.admin_id),
      env.DB.prepare("UPDATE platform_sessions SET revoked_at = COALESCE(revoked_at, ?1) WHERE admin_id = ?2").bind(marker, admin.admin_id),
      env.DB.prepare("UPDATE platform_admin_refresh_sessions SET revoked_at = COALESCE(revoked_at, ?1) WHERE admin_id = ?2").bind(marker, admin.admin_id),
      env.DB.prepare("INSERT INTO platform_audit_events (event_id, actor_admin_id, action, resource_type, resource_id, outcome) VALUES (?1, ?2, 'admin.password_reset', 'admin', ?2, 'success')").bind(crypto.randomUUID(), admin.admin_id),
      env.DB.prepare("DELETE FROM platform_login_throttles WHERE throttle_key = ?1").bind(throttleKey)
    ]);
    return json({ status: "ok", password_updated: true, sessions_revoked: true });
  }

  if (pathname === "/api/admin/services" && request.method === "GET") {
    const admin = await currentAdmin(request, env);
    if (!admin) return json({ error: "unauthorized" }, 401);
    const result = await env.DB.prepare(
      "SELECT service_id, service_name, service_kind, repository, branch_name, public_url, status, created_at, updated_at FROM platform_services ORDER BY created_at DESC LIMIT 100"
    ).all();
    return json({ status: "ok", services: result.results ?? [] });
  }

  if (pathname === "/api/admin/audit" && request.method === "GET") {
    const admin = await currentAdmin(request, env);
    if (!admin) return json({ error: "unauthorized" }, 401);
    const url = new URL(request.url);
    const rawLimit = url.searchParams.get("limit") ?? "25";
    if (!/^\d{1,2}$/.test(rawLimit)) return json({ error: "invalid_pagination" }, 400);
    const limit = Number(rawLimit);
    if (limit < 1 || limit > 50) return json({ error: "invalid_pagination" }, 400);
    const cursorTime = url.searchParams.get("before_time");
    const cursorId = url.searchParams.get("before_id");
    if ((cursorTime && (!/^\d{4}-\d{2}-\d{2}T/.test(cursorTime) || cursorTime.length > 40)) ||
        (cursorId && (cursorId.length > 64 || !/^[A-Za-z0-9-]+$/.test(cursorId))) ||
        Boolean(cursorTime) !== Boolean(cursorId)) {
      return json({ error: "invalid_pagination" }, 400);
    }
    const result = cursorTime && cursorId
      ? await env.DB.prepare(
          "SELECT event_id, actor_admin_id, action, resource_type, resource_id, outcome, occurred_at FROM platform_audit_events WHERE occurred_at < ?1 OR (occurred_at = ?1 AND event_id < ?2) ORDER BY occurred_at DESC, event_id DESC LIMIT ?3"
        ).bind(cursorTime, cursorId, limit + 1).all()
      : await env.DB.prepare(
          "SELECT event_id, actor_admin_id, action, resource_type, resource_id, outcome, occurred_at FROM platform_audit_events ORDER BY occurred_at DESC, event_id DESC LIMIT ?1"
        ).bind(limit + 1).all();
    const events = result.results ?? [];
    const hasMore = events.length > limit;
    if (hasMore) events.pop();
    const last = events.at(-1) as { occurred_at?: string; event_id?: string } | undefined;
    return json({
      status: "ok",
      events,
      next_cursor: hasMore && last?.occurred_at && last?.event_id
        ? { before_time: last.occurred_at, before_id: last.event_id } : null
    });
  }

  if (pathname === "/api/admin/services" && request.method === "POST") {
    const admin = await currentAdmin(request, env);
    if (!admin) return json({ error: "unauthorized" }, 401);
    if (!env.DASHBOARD_ORIGIN || request.headers.get("Origin") !== env.DASHBOARD_ORIGIN) {
      return json({ error: "origin_not_allowed" }, 403);
    }
    const body = await readJsonObject(request);
    if (!body || typeof body.service_name !== "string" ||
        typeof body.service_kind !== "string") return json({ error: "invalid_request" }, 400);
    const serviceName = body.service_name.trim();
    const kind = body.service_kind;
    if (serviceName.length < 2 || serviceName.length > 64 ||
        !/^[A-Za-z0-9][A-Za-z0-9 _.-]*$/.test(serviceName) ||
        !["worker", "static_site", "external"].includes(kind)) {
      return json({ error: "invalid_request" }, 400);
    }
    const repository = typeof body.repository === "string" ? body.repository.trim() : null;
    const branch = typeof body.branch_name === "string" ? body.branch_name.trim() : null;
    const publicUrl = typeof body.public_url === "string" ? body.public_url.trim() : null;
    if ((repository && !/^[A-Za-z0-9_.-]{1,100}\/[A-Za-z0-9_.-]{1,100}$/.test(repository)) ||
        (branch && (branch.length > 120 || !/^[A-Za-z0-9_./-]+$/.test(branch))) ||
        (publicUrl && (() => { try { const parsed = new URL(publicUrl); return parsed.protocol !== "https:"; } catch { return true; } })())) {
      return json({ error: "invalid_service_configuration" }, 400);
    }
    const serviceId = crypto.randomUUID();
    try {
      await env.DB.batch([
        env.DB.prepare(
          "INSERT INTO platform_services (service_id, service_name, service_kind, repository, branch_name, public_url, status) VALUES (?1, ?2, ?3, ?4, ?5, ?6, 'configured')"
        ).bind(serviceId, serviceName, kind, repository, branch, publicUrl),
        env.DB.prepare(
          "INSERT INTO platform_audit_events (event_id, actor_admin_id, action, resource_type, resource_id, outcome) VALUES (?1, ?2, 'service.create', 'service', ?3, 'success')"
        ).bind(crypto.randomUUID(), admin.admin_id, serviceId)
      ]);
    } catch {
      return json({ error: "service_conflict" }, 409);
    }
    return json({ status: "ok", service: { service_id: serviceId, service_name: serviceName, service_kind: kind, repository, branch_name: branch, public_url: publicUrl, status: "configured" } }, 201);
  }


  // Authenticated service-control API. These routes manage SnapDragon's own
  // control-plane registry; they never proxy or alter customer download traffic.
  if (pathname === "/api/admin/deployments" && request.method === "GET") {
    const admin = await currentAdmin(request, env);
    if (!admin) return json({ error: "unauthorized" }, 401);
    const url = new URL(request.url);
    const rawLimit = url.searchParams.get("limit") ?? "25";
    if (!/^\d{1,2}$/.test(rawLimit)) return json({ error: "invalid_pagination" }, 400);
    const limit = Number(rawLimit);
    if (limit < 1 || limit > 50) return json({ error: "invalid_pagination" }, 400);
    const result = await env.DB.prepare(
      `SELECT d.deployment_id, d.service_id, s.service_name, d.source_revision,
              d.status, d.initiated_by, d.started_at, d.finished_at, d.created_at
       FROM platform_deployments d
       JOIN platform_services s ON s.service_id = d.service_id
       ORDER BY d.created_at DESC LIMIT ?1`
    ).bind(limit).all();
    return json({ status: "ok", deployments: result.results ?? [] });
  }

  const serviceMatch = pathname.match(/^\/api\/admin\/services\/([0-9a-f-]{36})$/i);
  if (serviceMatch && request.method === "PATCH") {
    const admin = await currentAdmin(request, env);
    if (!admin) return json({ error: "unauthorized" }, 401);
    if (!env.DASHBOARD_ORIGIN || request.headers.get("Origin") !== env.DASHBOARD_ORIGIN) {
      return json({ error: "origin_not_allowed" }, 403);
    }
    const serviceId = serviceMatch[1];
    const body = await readJsonObject(request);
    if (!body) return json({ error: "invalid_request" }, 400);
    const allowed = new Set(["service_name", "status", "repository", "branch_name", "public_url"]);
    if (Object.keys(body).length === 0 || Object.keys(body).some((key) => !allowed.has(key))) {
      return json({ error: "invalid_request" }, 400);
    }
    const current = await env.DB.prepare(
      "SELECT service_id, service_name, service_kind, repository, branch_name, public_url, status FROM platform_services WHERE service_id = ?1"
    ).bind(serviceId).first<{
      service_id: string; service_name: string; service_kind: string;
      repository: string | null; branch_name: string | null; public_url: string | null; status: string;
    }>();
    if (!current) return json({ error: "service_not_found" }, 404);
    const serviceName = body.service_name === undefined ? current.service_name : body.service_name;
    const serviceStatus = body.status === undefined ? current.status : body.status;
    const repository = body.repository === undefined ? current.repository : body.repository;
    const branch = body.branch_name === undefined ? current.branch_name : body.branch_name;
    const publicUrl = body.public_url === undefined ? current.public_url : body.public_url;
    if (typeof serviceName !== "string" || serviceName.trim().length < 2 ||
        serviceName.trim().length > 64 || !/^[A-Za-z0-9][A-Za-z0-9 _.-]*$/.test(serviceName.trim()) ||
        typeof serviceStatus !== "string" ||
        !["unconfigured", "configured", "healthy", "degraded", "disabled"].includes(serviceStatus) ||
        (repository !== null && (typeof repository !== "string" || !/^[A-Za-z0-9_.-]{1,100}\/[A-Za-z0-9_.-]{1,100}$/.test(repository))) ||
        (branch !== null && (typeof branch !== "string" || branch.length > 120 || !/^[A-Za-z0-9_./-]+$/.test(branch))) ||
        (publicUrl !== null && (typeof publicUrl !== "string" || (() => {
          try { return new URL(publicUrl).protocol !== "https:"; } catch { return true; }
        })()))) {
      return json({ error: "invalid_service_configuration" }, 400);
    }
    try {
      await env.DB.batch([
        env.DB.prepare(
          "UPDATE platform_services SET service_name = ?1, repository = ?2, branch_name = ?3, public_url = ?4, status = ?5, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE service_id = ?6"
        ).bind(serviceName.trim(), repository, branch, publicUrl, serviceStatus, serviceId),
        env.DB.prepare(
          "INSERT INTO platform_audit_events (event_id, actor_admin_id, action, resource_type, resource_id, outcome) VALUES (?1, ?2, 'service.update', 'service', ?3, 'success')"
        ).bind(crypto.randomUUID(), admin.admin_id, serviceId)
      ]);
    } catch {
      return json({ error: "service_conflict" }, 409);
    }
    return json({ status: "ok", service: {
      service_id: serviceId, service_name: serviceName.trim(), service_kind: current.service_kind,
      repository, branch_name: branch, public_url: publicUrl, status: serviceStatus
    } });
  }

  if (serviceMatch && request.method === "DELETE") {
    const admin = await currentAdmin(request, env);
    if (!admin) return json({ error: "unauthorized" }, 401);
    if (!env.DASHBOARD_ORIGIN || request.headers.get("Origin") !== env.DASHBOARD_ORIGIN) {
      return json({ error: "origin_not_allowed" }, 403);
    }
    const serviceId = serviceMatch[1];
    const service = await env.DB.prepare(
      "SELECT service_id FROM platform_services WHERE service_id = ?1"
    ).bind(serviceId).first<{ service_id: string }>();
    if (!service) return json({ error: "service_not_found" }, 404);
    const deployments = await env.DB.prepare(
      "SELECT COUNT(*) AS count FROM platform_deployments WHERE service_id = ?1"
    ).bind(serviceId).first<{ count: number }>();
    if ((deployments?.count ?? 0) > 0) {
      return json({ error: "service_has_deployment_history" }, 409);
    }
    await env.DB.batch([
      env.DB.prepare("DELETE FROM platform_services WHERE service_id = ?1").bind(serviceId),
      env.DB.prepare(
        "INSERT INTO platform_audit_events (event_id, actor_admin_id, action, resource_type, resource_id, outcome) VALUES (?1, ?2, 'service.delete', 'service', ?3, 'success')"
      ).bind(crypto.randomUUID(), admin.admin_id, serviceId)
    ]);
    return json({ status: "ok", deleted: true });
  }

  if (pathname === "/api/admin/login" && request.method === "POST") {
    if (!env.DASHBOARD_ORIGIN || request.headers.get("Origin") !== env.DASHBOARD_ORIGIN) {
      return json({ error: "origin_not_allowed" }, 403);
    }
    const credentials = await parseLoginBody(request);
    if (!credentials) return json({ error: "invalid_request" }, 400);

    const clientIp = request.headers.get("CF-Connecting-IP") ?? "unknown";
    const throttleKey = await sha256Hex(`${credentials.email}| ${clientIp}`);
    const throttle = await env.DB.prepare(
      "SELECT failure_count, blocked_until FROM platform_login_throttles WHERE throttle_key = ?1"
    ).bind(throttleKey).first<{ failure_count: number; blocked_until: string | null }>();
    if (throttle?.blocked_until && Date.parse(throttle.blocked_until) > Date.now()) {
      return json({ error: "login_temporarily_blocked" }, 429, { "Retry-After": String(THROTTLE_WINDOW_SECONDS) });
    }

    const admin = await env.DB.prepare(
      "SELECT admin_id, email, password_hash, pin_hash FROM platform_admins WHERE email = ?1 COLLATE NOCASE AND status = 'active'"
    ).bind(credentials.email).first<{ admin_id: string; email: string; password_hash: string; pin_hash: string | null }>();

    const passwordOk = admin
      ? await verifyPassword(credentials.password, admin.password_hash)
      : await verifyPassword(credentials.password, DUMMY_PASSWORD_HASH);
    const pinPepper = env.ADMIN_MFA_ENCRYPTION_KEY ?? "";
    const pinOk = admin?.pin_hash && pinPepper.length >= 32
      ? await verifyPassword(credentials.pin + pinPepper, admin.pin_hash)
      : await verifyPassword(credentials.pin + (pinPepper || "missing-server-pepper"), DUMMY_PASSWORD_HASH);
    if (!admin || !passwordOk || !pinOk) {
      await env.DB.prepare(
        `INSERT INTO platform_login_throttles
           (throttle_key, failure_count, window_started_at, blocked_until)
         VALUES (?1, 1, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'), NULL)
         ON CONFLICT(throttle_key) DO UPDATE SET
           failure_count = CASE
             WHEN window_started_at <= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-15 minutes') THEN 1
             ELSE failure_count + 1 END,
           window_started_at = CASE
             WHEN window_started_at <= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-15 minutes')
             THEN strftime('%Y-%m-%dT%H:%M:%fZ', 'now') ELSE window_started_at END,
           blocked_until = CASE
             WHEN (CASE
               WHEN window_started_at <= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-15 minutes') THEN 1
               ELSE failure_count + 1 END) >= 5
             THEN strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '+15 minutes')
             ELSE blocked_until END,
           updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')`
      ).bind(throttleKey).run();
      return json({ error: "invalid_credentials" }, 401);
    }

    const token = createOpaqueToken();
    const tokenHash = await sha256Hex(token);
    const sessionId = crypto.randomUUID();
    await env.DB.batch([
      env.DB.prepare(
        "INSERT INTO platform_sessions (session_id, admin_id, token_hash, expires_at, ip_fingerprint, user_agent_fingerprint) VALUES (?1, ?2, ?3, strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '+12 hours'), ?4, ?5)"
      ).bind(sessionId, admin.admin_id, tokenHash, await sha256Hex(clientIp), await sha256Hex(request.headers.get("User-Agent") ?? "")),
      env.DB.prepare(
        "UPDATE platform_admins SET last_login_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE admin_id = ?1"
      ).bind(admin.admin_id),
      env.DB.prepare(
        "INSERT INTO platform_audit_events (event_id, actor_admin_id, action, resource_type, resource_id, outcome) VALUES (?1, ?2, 'admin.login', 'session', ?3, 'success')"
      ).bind(crypto.randomUUID(), admin.admin_id, sessionId),
      env.DB.prepare("DELETE FROM platform_login_throttles WHERE throttle_key = ?1").bind(throttleKey)
    ]);
    return json(
      { status: "ok", admin: { id: admin.admin_id, email: admin.email }, session_id: sessionId },
      200,
      { "Set-Cookie": sessionCookie(token, SESSION_SECONDS) }
    );
  }

  if (pathname === "/api/admin/session/validate" && request.method === "POST") {
    const admin = await currentAdmin(request, env);
    if (!admin) return json({ error: "unauthorized" }, 401);
    const authorization = request.headers.get("Authorization") ?? "";
    const bearer = authorization.startsWith("Bearer ") ? authorization.slice(7).trim() : "";
    const token = bearer || readSessionCookie(request) || "";
    if (!token) return json({ error: "unauthorized" }, 401);
    const tokenHash = await sha256Hex(token);
    const session = await env.DB.prepare(
      "SELECT session_id FROM platform_sessions WHERE token_hash = ?1 AND admin_id = ?2 AND revoked_at IS NULL AND expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"
    ).bind(tokenHash, admin.admin_id).first<{ session_id: string }>();
    if (!session) return json({ error: "unauthorized" }, 401);

    // Rotate the legacy password+PIN session token on every successful refresh.
    // This prevents indefinite reuse of one bearer token and extends only active sessions.
    const rotatedToken = createOpaqueToken();
    const rotatedHash = await sha256Hex(rotatedToken);
    const expiresAt = new Date(Date.now() + SESSION_SECONDS * 1000).toISOString();
    const updated = await env.DB.prepare(
      "UPDATE platform_sessions SET token_hash = ?1, expires_at = ?2 WHERE session_id = ?3 AND admin_id = ?4 AND token_hash = ?5 AND revoked_at IS NULL"
    ).bind(rotatedHash, expiresAt, session.session_id, admin.admin_id, tokenHash).run();
    if ((updated.meta?.changes ?? 0) !== 1) return json({ error: "session_rotation_conflict" }, 409);
    return json(
      {
        status: "ok",
        session_id: session.session_id,
        access_token: rotatedToken,
        refresh_token: rotatedToken,
        expires_at: expiresAt
      },
      200,
      { "Set-Cookie": sessionCookie(rotatedToken, SESSION_SECONDS) }
    );
  }

  if (pathname === "/api/admin/me" && request.method === "GET") {
    const admin = await currentAdmin(request, env);
    return admin ? json({ status: "ok", admin: { id: admin.admin_id, email: admin.email } })
      : json({ error: "unauthorized" }, 401);
  }

  if (pathname === "/api/admin/logout" && request.method === "POST") {
    if (!env.DASHBOARD_ORIGIN || request.headers.get("Origin") !== env.DASHBOARD_ORIGIN) {
      return json({ error: "origin_not_allowed" }, 403);
    }
    const authorization = request.headers.get("Authorization") ?? "";
    const bearer = authorization.startsWith("Bearer ") ? authorization.slice(7).trim() : "";
    const token = readSessionCookie(request) ?? (/^[A-Za-z0-9_-]{40,64}$/.test(bearer) ? bearer : null);
    if (token) {
      const tokenHash = await sha256Hex(token);
      const session = await env.DB.prepare(
        "SELECT session_id, admin_id FROM platform_sessions WHERE token_hash = ?1 AND revoked_at IS NULL"
      ).bind(tokenHash).first<{ session_id: string; admin_id: string }>();
      if (session) {
        await env.DB.batch([
          env.DB.prepare("UPDATE platform_sessions SET revoked_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE session_id = ?1").bind(session.session_id),
          env.DB.prepare(
            "INSERT INTO platform_audit_events (event_id, actor_admin_id, action, resource_type, resource_id, outcome) VALUES (?1, ?2, 'admin.logout', 'session', ?3, 'success')"
          ).bind(crypto.randomUUID(), session.admin_id, session.session_id)
        ]);
      }
    }
    return json({ status: "ok" }, 200, { "Set-Cookie": clearSessionCookie() });
  }

  return null;
}
