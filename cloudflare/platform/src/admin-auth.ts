import { createOpaqueToken, readSessionCookie, sessionCookie, sha256Hex, clearSessionCookie, verifyPassword, hashPassword } from "./auth-crypto";
import type { Env } from "./index";

const SESSION_SECONDS = 12 * 60 * 60;
const THROTTLE_WINDOW_SECONDS = 15 * 60;
const MAX_BODY_BYTES = 4096;
const DUMMY_PASSWORD_HASH = "pbkdf2-sha256$310000$AAECAwQFBgcICQoLDA0ODw$ZoRkR_hHXxmOXYWDOc_fa1CQSZnkzB83wirNi09DGho";

function json(body: unknown, status = 200, headers?: HeadersInit): Response {
  return Response.json(body, { status, headers });
}

async function parseLoginBody(request: Request): Promise<{ email: string; password: string } | null> {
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
    if (typeof value.email !== "string" || typeof value.password !== "string") return null;
    const email = value.email.trim().toLowerCase();
    if (email.length < 3 || email.length > 254 || !email.includes("@") ||
        value.password.length < 1 || value.password.length > 256) return null;
    return { email, password: value.password };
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

async function bootstrapStage<T>(stage: string, operation: () => Promise<T>): Promise<T> {
  try {
    return await operation();
  } catch (error) {
    const errorName = error instanceof Error ? error.name : "UnknownError";
    const errorMessage = error instanceof Error ? error.message : "non_error_throwable";
    console.error("admin_bootstrap_stage_failed", {
      stage,
      error_name: errorName,
      error_message: errorMessage.slice(0, 200)
    });
    throw error;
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

function readBearerToken(request: Request): string | null {
  const header = request.headers.get("Authorization") ?? "";
  const match = /^Bearer ([A-Za-z0-9_-]{40,64})$/.exec(header);
  return match?.[1] ?? null;
}

async function currentAdmin(request: Request, env: Env): Promise<{ admin_id: string; email: string; session_id: string } | null> {
  const token = readBearerToken(request) ?? readSessionCookie(request);
  if (!token) return null;
  const tokenHash = await sha256Hex(token);
  const row = await env.DB.prepare(
    `SELECT a.admin_id, a.email, s.session_id
     FROM platform_sessions s
     JOIN platform_admins a ON a.admin_id = s.admin_id
     WHERE s.token_hash = ?1 AND s.revoked_at IS NULL
       AND s.expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
       AND a.status = 'active'`
  ).bind(tokenHash).first<{ admin_id: string; email: string; session_id: string }>();
  return row ?? null;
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
    const password = body.password;
    const password = body.password;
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

  if (pathname === "/api/admin/bootstrap" && request.method === "POST") {
    if (!env.BOOTSTRAP_SECRET || env.BOOTSTRAP_SECRET.length < 32 ||
        !safeEqual(request.headers.get("X-SnapDragon-Bootstrap") ?? "", env.BOOTSTRAP_SECRET)) {
      return json({ error: "bootstrap_not_authorized" }, 403);
    }
    const body = await readJsonObject(request);
    if (!body || typeof body.email !== "string" || typeof body.password !== "string") {
      return json({ error: "invalid_request" }, 400);
    }
    const email = body.email.trim().toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) || email.length > 254 ||
        password.length < 12 || password.length > 256) {
      return json({ error: "invalid_request" }, 400);
    }
    const existing = await bootstrapStage("check_existing_admin", () =>
      env.DB.prepare("SELECT COUNT(*) AS count FROM platform_admins")
        .first<{ count: number }>()
    );
    if ((existing?.count ?? 0) !== 0) return json({ error: "bootstrap_already_used" }, 409);
    const adminId = await bootstrapStage("generate_admin_id", async () => crypto.randomUUID());
    const passwordHash = await bootstrapStage("hash_password", () => hashPassword(password));
    const token = await bootstrapStage("generate_session_token", async () => createOpaqueToken());
    const tokenHash = await bootstrapStage("hash_session_token", () => sha256Hex(token));
    const sessionId = await bootstrapStage("generate_session_id", async () => crypto.randomUUID());
    try {
      const results = await env.DB.batch([
        env.DB.prepare("INSERT INTO platform_admins (admin_id, email, password_hash, status, last_login_at) VALUES (?1, ?2, ?3, 'active', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))")
          .bind(adminId, email, passwordHash),
        env.DB.prepare("INSERT INTO platform_sessions (session_id, admin_id, token_hash, expires_at, ip_fingerprint, user_agent_fingerprint) VALUES (?1, ?2, ?3, strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '+12 hours'), ?4, ?5)")
          .bind(sessionId, adminId, tokenHash, await sha256Hex(request.headers.get("CF-Connecting-IP") ?? "unknown"), await sha256Hex(request.headers.get("User-Agent") ?? "")),
        env.DB.prepare("INSERT INTO platform_audit_events (event_id, actor_admin_id, action, resource_type, resource_id, outcome) VALUES (?1, ?2, 'admin.bootstrap', 'admin', ?2, 'success')")
          .bind(crypto.randomUUID(), adminId)
      ]);
      if ((results[0]?.meta?.changes ?? 0) !== 1) return json({ error: "bootstrap_already_used" }, 409);
    } catch (error) {
      const errorName = error instanceof Error ? error.name : "UnknownError";
      const errorMessage = error instanceof Error ? error.message : "non_error_throwable";
      console.error("admin_bootstrap_stage_failed", {
        stage: "persist_admin_session_audit",
        error_name: errorName,
        error_message: errorMessage.slice(0, 200)
      });
      return json({ error: "bootstrap_conflict" }, 409);
    }
    return json({ status: "ok", admin: { id: adminId, email }, access_token: token,
      session_id: sessionId, expires_in_seconds: SESSION_SECONDS }, 201);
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
      "SELECT invite_id, email FROM platform_admin_invites WHERE token_hash = ?1 AND email = ?2 COLLATE NOCASE AND consumed_at IS NULL AND revoked_at IS NULL AND expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"
    ).bind(tokenHash, email).first<{ invite_id: string; email: string }>();
    if (!invite) return json({ error: "invite_invalid_or_expired" }, 400);
    const passwordHash = await hashPassword(body.password);
    const adminId = crypto.randomUUID();
    try {
      const results = await env.DB.batch([
        env.DB.prepare(
          "UPDATE platform_admin_invites SET consumed_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE invite_id = ?1 AND consumed_at IS NULL AND revoked_at IS NULL AND expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now') AND NOT EXISTS (SELECT 1 FROM platform_admins)"
        ).bind(invite.invite_id),
        env.DB.prepare(
          "INSERT INTO platform_admins (admin_id, email, password_hash, status) SELECT ?1, ?2, ?3, 'active' WHERE EXISTS (SELECT 1 FROM platform_admin_invites WHERE invite_id = ?4 AND consumed_at IS NOT NULL) AND NOT EXISTS (SELECT 1 FROM platform_admins)"
        ).bind(adminId, email, passwordHash, invite.invite_id),
        env.DB.prepare(
          "INSERT INTO platform_audit_events (event_id, actor_admin_id, action, resource_type, resource_id, outcome) SELECT ?1, NULL, 'admin.bootstrap_enroll', 'admin', ?2, 'success' WHERE EXISTS (SELECT 1 FROM platform_admins WHERE admin_id = ?2)"
        ).bind(crypto.randomUUID(), adminId)
      ]);
      if ((results[1]?.meta?.changes ?? 0) !== 1) {
        return json({ error: "invite_already_consumed" }, 409);
      }
    } catch {
      return json({ error: "enrollment_conflict" }, 409);
    }
    return json({ status: "ok", admin: { id: adminId, email } }, 201);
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
    const offsetText = url.searchParams.get("offset");
    if (offsetText !== null) {
      if (!/^\d{1,5}$/.test(offsetText) || Number(offsetText) > 10000) {
        return json({ error: "invalid_pagination" }, 400);
      }
      const offset = Number(offsetText);
      const result = await env.DB.prepare(
        "SELECT event_id, actor_admin_id, action, resource_type, resource_id, outcome, occurred_at FROM platform_audit_events ORDER BY occurred_at DESC, event_id DESC LIMIT ?1 OFFSET ?2"
      ).bind(limit, offset).all();
      return json({ status: "ok", events: result.results ?? [], limit, offset });
    }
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
    if (!readBearerToken(request) &&
        (!env.DASHBOARD_ORIGIN || request.headers.get("Origin") !== env.DASHBOARD_ORIGIN)) {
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

  if (pathname === "/api/admin/login" && request.method === "POST") {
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
      "SELECT admin_id, email, password_hash FROM platform_admins WHERE email = ?1 AND status = 'active'"
    ).bind(credentials.email).first<{ admin_id: string; email: string; password_hash: string }>();

    const passwordOk = admin
      ? await verifyPassword(credentials.password, admin.password_hash)
      : await verifyPassword(credentials.password, DUMMY_PASSWORD_HASH);
    if (!admin || !passwordOk) {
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
      { status: "ok", admin: { id: admin.admin_id, email: admin.email },
        access_token: token, session_id: sessionId, expires_in_seconds: SESSION_SECONDS },
      200,
      { "Set-Cookie": sessionCookie(token, SESSION_SECONDS) }
    );
  }

  if (pathname === "/api/admin/me" && request.method === "GET") {
    const admin = await currentAdmin(request, env);
    return admin ? json({ status: "ok", admin: { id: admin.admin_id, email: admin.email }, session_id: admin.session_id })
      : json({ error: "unauthorized" }, 401);
  }

  if (pathname === "/api/admin/logout" && request.method === "POST") {
    const token = readBearerToken(request) ?? readSessionCookie(request);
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
