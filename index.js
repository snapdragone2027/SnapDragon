// src/auth-crypto.ts
var PBKDF2_ITERATIONS = 1e5;
var SALT_BYTES = 16;
var HASH_BYTES = 32;
function toBase64Url(bytes) {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}
function fromBase64Url(value) {
  const normalized = value.replace(/-/g, "+").replace(/_/g, "/");
  const padded = normalized + "=".repeat((4 - normalized.length % 4) % 4);
  const binary = atob(padded);
  return Uint8Array.from(binary, (char) => char.charCodeAt(0));
}
async function hashPassword(password) {
  if (password.length < 12 || password.length > 256) {
    throw new Error("password_length_invalid");
  }
  const salt = crypto.getRandomValues(new Uint8Array(SALT_BYTES));
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(password),
    "PBKDF2",
    false,
    ["deriveBits"]
  );
  const bits = await crypto.subtle.deriveBits(
    { name: "PBKDF2", hash: "SHA-256", salt, iterations: PBKDF2_ITERATIONS },
    key,
    HASH_BYTES * 8
  );
  return `pbkdf2-sha256$${PBKDF2_ITERATIONS}$${toBase64Url(salt)}$${toBase64Url(new Uint8Array(bits))}`;
}
async function verifyPassword(password, encoded) {
  const [algorithm, iterationsText, saltText, expectedText, extra] = encoded.split("$");
  const iterations = Number(iterationsText);
  if (algorithm !== "pbkdf2-sha256" || extra !== void 0 || !Number.isInteger(iterations) || iterations !== PBKDF2_ITERATIONS || !saltText || !expectedText) return false;
  try {
    const salt = fromBase64Url(saltText);
    const expected = fromBase64Url(expectedText);
    if (salt.length !== SALT_BYTES || expected.length !== HASH_BYTES) return false;
    const key = await crypto.subtle.importKey(
      "raw",
      new TextEncoder().encode(password),
      "PBKDF2",
      false,
      ["deriveBits"]
    );
    const bits = await crypto.subtle.deriveBits(
      { name: "PBKDF2", hash: "SHA-256", salt, iterations },
      key,
      HASH_BYTES * 8
    );
    const actual = new Uint8Array(bits);
    let difference = actual.length ^ expected.length;
    for (let i = 0; i < actual.length; i++) difference |= actual[i] ^ expected[i];
    return difference === 0;
  } catch {
    return false;
  }
}
async function sha256Hex(value) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}
function createOpaqueToken() {
  return toBase64Url(crypto.getRandomValues(new Uint8Array(32)));
}
function sessionCookie(token, maxAgeSeconds) {
  return `sd_admin_session=${token}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=${maxAgeSeconds}`;
}
function clearSessionCookie() {
  return "sd_admin_session=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0";
}
function readSessionCookie(request) {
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

// src/admin-auth.ts
var SESSION_SECONDS = 12 * 60 * 60;
var THROTTLE_WINDOW_SECONDS = 15 * 60;
var MAX_BODY_BYTES = 4096;
var DUMMY_PASSWORD_HASH = "pbkdf2-sha256$310000$AAECAwQFBgcICQoLDA0ODw$ZoRkR_hHXxmOXYWDOc_fa1CQSZnkzB83wirNi09DGho";
function json(body, status = 200, headers) {
  return Response.json(body, { status, headers });
}
async function parseLoginBody(request) {
  const lengthHeader = request.headers.get("Content-Length");
  if (lengthHeader && (!/^\d+$/.test(lengthHeader) || Number(lengthHeader) > MAX_BODY_BYTES)) return null;
  if (!request.body) return null;
  const reader = request.body.getReader();
  const chunks = [];
  let total = 0;
  try {
    while (true) {
      const { done, value: value2 } = await reader.read();
      if (done) break;
      total += value2.byteLength;
      if (total > MAX_BODY_BYTES) {
        await reader.cancel();
        return null;
      }
      chunks.push(value2);
    }
    const bytes = new Uint8Array(total);
    let offset = 0;
    for (const chunk of chunks) {
      bytes.set(chunk, offset);
      offset += chunk.byteLength;
    }
    const body = JSON.parse(new TextDecoder().decode(bytes));
    if (!body || typeof body !== "object" || Array.isArray(body)) return null;
    const value = body;
    if (typeof value.email !== "string" || typeof value.password !== "string") return null;
    const email = value.email.trim().toLowerCase();
    if (email.length < 3 || email.length > 254 || !email.includes("@") || value.password.length < 1 || value.password.length > 256) return null;
    return { email, password: value.password };
  } catch {
    return null;
  } finally {
    reader.releaseLock();
  }
}
async function readJsonObject(request) {
  const lengthHeader = request.headers.get("Content-Length");
  if (lengthHeader && (!/^\d+$/.test(lengthHeader) || Number(lengthHeader) > MAX_BODY_BYTES)) return null;
  if (!request.body) return null;
  const reader = request.body.getReader();
  const chunks = [];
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
    const body = JSON.parse(new TextDecoder().decode(bytes));
    return body && typeof body === "object" && !Array.isArray(body) ? body : null;
  } catch {
    return null;
  } finally {
    reader.releaseLock();
  }
}
async function bootstrapStage(stage, operation) {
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
function safeEqual(left, right) {
  let difference = left.length ^ right.length;
  const length = Math.max(left.length, right.length);
  for (let i = 0; i < length; i++) {
    difference |= (left.charCodeAt(i) || 0) ^ (right.charCodeAt(i) || 0);
  }
  return difference === 0;
}
async function passwordResetCodeHash(challengeId, code, env) {
  if (!env.BOOTSTRAP_SECRET || env.BOOTSTRAP_SECRET.length < 32) {
    throw new Error("password_reset_key_unavailable");
  }
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(env.BOOTSTRAP_SECRET),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"]
  );
  const signature = await crypto.subtle.sign(
    "HMAC",
    key,
    new TextEncoder().encode("snapdragon-admin-password-reset:" + challengeId + ":" + code)
  );
  return Array.from(new Uint8Array(signature), (byte) => byte.toString(16).padStart(2, "0")).join("");
}
function readBearerToken(request) {
  const header = request.headers.get("Authorization") ?? "";
  const match = /^Bearer ([A-Za-z0-9_-]{40,64})$/.exec(header);
  return match?.[1] ?? null;
}
async function currentAdmin(request, env) {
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
  ).bind(tokenHash).first();
  return row ?? null;
}
async function handleAdminAuth(request, env, pathname) {
  if (pathname === "/api/admin/bootstrap-invite" && request.method === "POST") {
    if (!env.DASHBOARD_ORIGIN || request.headers.get("Origin") !== env.DASHBOARD_ORIGIN) {
      return json({ error: "origin_not_allowed" }, 403);
    }
    if (!env.BOOTSTRAP_SECRET || env.BOOTSTRAP_SECRET.length < 32 || !safeEqual(request.headers.get("X-SnapDragon-Bootstrap") ?? "", env.BOOTSTRAP_SECRET)) {
      return json({ error: "bootstrap_not_authorized" }, 403);
    }
    const body = await readJsonObject(request);
    if (!body || typeof body.email !== "string") return json({ error: "invalid_request" }, 400);
    const email = body.email.trim().toLowerCase();
    if (email.length < 3 || email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      return json({ error: "invalid_request" }, 400);
    }
    const existing = await env.DB.prepare("SELECT COUNT(*) AS count FROM platform_admins").first();
    if ((existing?.count ?? 0) > 0) return json({ error: "bootstrap_already_used" }, 409);
    const inviteToken = createOpaqueToken();
    const inviteId = crypto.randomUUID();
    await env.DB.prepare(
      "INSERT INTO platform_admin_invites (invite_id, token_hash, email, expires_at) VALUES (?1, ?2, ?3, strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '+30 minutes'))"
    ).bind(inviteId, await sha256Hex(inviteToken), email).run();
    return json({ status: "ok", invite_token: inviteToken, expires_in_seconds: 1800 });
  }
  if (pathname === "/api/admin/bootstrap" && request.method === "POST") {
    if (!env.BOOTSTRAP_SECRET || env.BOOTSTRAP_SECRET.length < 32 || !safeEqual(request.headers.get("X-SnapDragon-Bootstrap") ?? "", env.BOOTSTRAP_SECRET)) {
      return json({ error: "bootstrap_not_authorized" }, 403);
    }
    const body = await readJsonObject(request);
    if (!body || typeof body.email !== "string" || typeof body.password !== "string") {
      return json({ error: "invalid_request" }, 400);
    }
    const email = body.email.trim().toLowerCase();
    const password = body.password;
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) || email.length > 254 || password.length < 12 || password.length > 256) {
      return json({ error: "invalid_request" }, 400);
    }
    const existing = await bootstrapStage(
      "check_existing_admin",
      () => env.DB.prepare("SELECT COUNT(*) AS count FROM platform_admins").first()
    );
    if ((existing?.count ?? 0) !== 0) return json({ error: "bootstrap_already_used" }, 409);
    const adminId = await bootstrapStage("generate_admin_id", async () => crypto.randomUUID());
    const passwordHash = await bootstrapStage("hash_password", () => hashPassword(password));
    const token = await bootstrapStage("generate_session_token", async () => createOpaqueToken());
    const tokenHash = await bootstrapStage("hash_session_token", () => sha256Hex(token));
    const sessionId = await bootstrapStage("generate_session_id", async () => crypto.randomUUID());
    try {
      const results = await env.DB.batch([
        env.DB.prepare("INSERT INTO platform_admins (admin_id, email, password_hash, status, last_login_at) VALUES (?1, ?2, ?3, 'active', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))").bind(adminId, email, passwordHash),
        env.DB.prepare("INSERT INTO platform_sessions (session_id, admin_id, token_hash, expires_at, ip_fingerprint, user_agent_fingerprint) VALUES (?1, ?2, ?3, strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '+12 hours'), ?4, ?5)").bind(sessionId, adminId, tokenHash, await sha256Hex(request.headers.get("CF-Connecting-IP") ?? "unknown"), await sha256Hex(request.headers.get("User-Agent") ?? "")),
        env.DB.prepare("INSERT INTO platform_audit_events (event_id, actor_admin_id, action, resource_type, resource_id, outcome) VALUES (?1, ?2, 'admin.bootstrap', 'admin', ?2, 'success')").bind(crypto.randomUUID(), adminId)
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
    return json({
      status: "ok",
      admin: { id: adminId, email },
      access_token: token,
      session_id: sessionId,
      expires_in_seconds: SESSION_SECONDS
    }, 201);
  }
  if (pathname === "/api/admin/enroll" && request.method === "POST") {
    if (!env.DASHBOARD_ORIGIN || request.headers.get("Origin") !== env.DASHBOARD_ORIGIN) {
      return json({ error: "origin_not_allowed" }, 403);
    }
    const body = await readJsonObject(request);
    if (!body || typeof body.email !== "string" || typeof body.invite_token !== "string" || typeof body.password !== "string") return json({ error: "invalid_request" }, 400);
    const email = body.email.trim().toLowerCase();
    if (email.length < 3 || email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) || body.invite_token.length < 40 || body.invite_token.length > 64 || !/^[A-Za-z0-9_-]+$/.test(body.invite_token) || body.password.length < 12 || body.password.length > 256) {
      return json({ error: "invalid_request" }, 400);
    }
    const tokenHash = await sha256Hex(body.invite_token);
    const invite = await env.DB.prepare(
      "SELECT invite_id, email FROM platform_admin_invites WHERE token_hash = ?1 AND email = ?2 COLLATE NOCASE AND consumed_at IS NULL AND revoked_at IS NULL AND expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"
    ).bind(tokenHash, email).first();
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
      if (!/^\d{1,5}$/.test(offsetText) || Number(offsetText) > 1e4) {
        return json({ error: "invalid_pagination" }, 400);
      }
      const offset = Number(offsetText);
      const result2 = await env.DB.prepare(
        "SELECT event_id, actor_admin_id, action, resource_type, resource_id, outcome, occurred_at FROM platform_audit_events ORDER BY occurred_at DESC, event_id DESC LIMIT ?1 OFFSET ?2"
      ).bind(limit, offset).all();
      return json({ status: "ok", events: result2.results ?? [], limit, offset });
    }
    const cursorTime = url.searchParams.get("before_time");
    const cursorId = url.searchParams.get("before_id");
    if (cursorTime && (!/^\d{4}-\d{2}-\d{2}T/.test(cursorTime) || cursorTime.length > 40) || cursorId && (cursorId.length > 64 || !/^[A-Za-z0-9-]+$/.test(cursorId)) || Boolean(cursorTime) !== Boolean(cursorId)) {
      return json({ error: "invalid_pagination" }, 400);
    }
    const result = cursorTime && cursorId ? await env.DB.prepare(
      "SELECT event_id, actor_admin_id, action, resource_type, resource_id, outcome, occurred_at FROM platform_audit_events WHERE occurred_at < ?1 OR (occurred_at = ?1 AND event_id < ?2) ORDER BY occurred_at DESC, event_id DESC LIMIT ?3"
    ).bind(cursorTime, cursorId, limit + 1).all() : await env.DB.prepare(
      "SELECT event_id, actor_admin_id, action, resource_type, resource_id, outcome, occurred_at FROM platform_audit_events ORDER BY occurred_at DESC, event_id DESC LIMIT ?1"
    ).bind(limit + 1).all();
    const events = result.results ?? [];
    const hasMore = events.length > limit;
    if (hasMore) events.pop();
    const last = events.at(-1);
    return json({
      status: "ok",
      events,
      next_cursor: hasMore && last?.occurred_at && last?.event_id ? { before_time: last.occurred_at, before_id: last.event_id } : null
    });
  }
  if (pathname === "/api/admin/services" && request.method === "POST") {
    const admin = await currentAdmin(request, env);
    if (!admin) return json({ error: "unauthorized" }, 401);
    if (!readBearerToken(request) && (!env.DASHBOARD_ORIGIN || request.headers.get("Origin") !== env.DASHBOARD_ORIGIN)) {
      return json({ error: "origin_not_allowed" }, 403);
    }
    const body = await readJsonObject(request);
    if (!body || typeof body.service_name !== "string" || typeof body.service_kind !== "string") return json({ error: "invalid_request" }, 400);
    const serviceName = body.service_name.trim();
    const kind = body.service_kind;
    if (serviceName.length < 2 || serviceName.length > 64 || !/^[A-Za-z0-9][A-Za-z0-9 _.-]*$/.test(serviceName) || !["worker", "static_site", "external"].includes(kind)) {
      return json({ error: "invalid_request" }, 400);
    }
    const repository = typeof body.repository === "string" ? body.repository.trim() : null;
    const branch = typeof body.branch_name === "string" ? body.branch_name.trim() : null;
    const publicUrl = typeof body.public_url === "string" ? body.public_url.trim() : null;
    if (repository && !/^[A-Za-z0-9_.-]{1,100}\/[A-Za-z0-9_.-]{1,100}$/.test(repository) || branch && (branch.length > 120 || !/^[A-Za-z0-9_./-]+$/.test(branch)) || publicUrl && (() => {
      try {
        const parsed = new URL(publicUrl);
        return parsed.protocol !== "https:";
      } catch {
        return true;
      }
    })()) {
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
  if (pathname === "/api/admin/password-reset/request" && request.method === "POST") {
    if (!env.RESEND_API_KEY || !env.RESEND_FROM || env.RESEND_API_KEY.length > 256 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(env.RESEND_FROM)) {
      return json({ error: "password_recovery_unavailable" }, 503);
    }
    const body = await readJsonObject(request);
    if (!body || typeof body.email !== "string") return json({ error: "invalid_request" }, 400);
    const email = body.email.trim().toLowerCase();
    if (email.length < 3 || email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      return json({ error: "invalid_request" }, 400);
    }
    const admin = await env.DB.prepare(
      "SELECT admin_id, email FROM platform_admins WHERE email = ?1 AND status = 'active'"
    ).bind(email).first();
    if (admin) {
      const recent = await env.DB.prepare(
        "SELECT challenge_id FROM platform_password_reset_challenges WHERE admin_id = ?1 AND created_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-60 seconds') LIMIT 1"
      ).bind(admin.admin_id).first();
      if (!recent) {
        const challengeId = crypto.randomUUID();
        const random = crypto.getRandomValues(new Uint8Array(4));
        const code = String(((random[0] << 24 >>> 0) + (random[1] << 16) + (random[2] << 8) + random[3]) % 1e6).padStart(6, "0");
        const codeHash = await passwordResetCodeHash(challengeId, code, env);
        await env.DB.batch([
          env.DB.prepare(
            "UPDATE platform_password_reset_challenges SET consumed_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE admin_id = ?1 AND consumed_at IS NULL"
          ).bind(admin.admin_id),
          env.DB.prepare(
            "INSERT INTO platform_password_reset_challenges (challenge_id, admin_id, code_hash, expires_at) VALUES (?1, ?2, ?3, strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '+10 minutes'))"
          ).bind(challengeId, admin.admin_id, codeHash)
        ]);
        try {
          const emailResponse = await fetch("https://api.resend.com/emails", {
            method: "POST",
            headers: {
              "Authorization": "Bearer " + env.RESEND_API_KEY,
              "Content-Type": "application/json"
            },
            body: JSON.stringify({
              from: env.RESEND_FROM,
              to: [admin.email],
              subject: "SnapDragon Admin \u2014 \u0631\u0645\u0632 \u0627\u0633\u062A\u0639\u0627\u062F\u0629 \u0643\u0644\u0645\u0629 \u0627\u0644\u0645\u0631\u0648\u0631",
              text: "\u0631\u0645\u0632 \u0627\u0633\u062A\u0639\u0627\u062F\u0629 \u0643\u0644\u0645\u0629 \u0627\u0644\u0645\u0631\u0648\u0631: " + code + "\n\u0635\u0644\u0627\u062D\u064A\u0629 \u0627\u0644\u0631\u0645\u0632 10 \u062F\u0642\u0627\u0626\u0642\u060C \u0648\u064A\u064F\u0633\u062A\u062E\u062F\u0645 \u0645\u0631\u0629 \u0648\u0627\u062D\u062F\u0629. \u0625\u0630\u0627 \u0644\u0645 \u062A\u0637\u0644\u0628 \u0627\u0644\u0627\u0633\u062A\u0639\u0627\u062F\u0629 \u0641\u062A\u062C\u0627\u0647\u0644 \u0647\u0630\u0647 \u0627\u0644\u0631\u0633\u0627\u0644\u0629.",
              html: `<div dir="rtl" style="font-family:Arial,sans-serif"><h2>\u0627\u0633\u062A\u0639\u0627\u062F\u0629 \u0643\u0644\u0645\u0629 \u0645\u0631\u0648\u0631 SnapDragon Admin</h2><p>\u0631\u0645\u0632 \u0627\u0644\u062A\u062D\u0642\u0642:</p><p style="font-size:28px;font-weight:bold;letter-spacing:6px">${code}</p><p>\u0635\u0644\u0627\u062D\u064A\u0629 \u0627\u0644\u0631\u0645\u0632 10 \u062F\u0642\u0627\u0626\u0642 \u0648\u064A\u064F\u0633\u062A\u062E\u062F\u0645 \u0645\u0631\u0629 \u0648\u0627\u062D\u062F\u0629.</p><p>\u0625\u0630\u0627 \u0644\u0645 \u062A\u0637\u0644\u0628 \u0627\u0644\u0627\u0633\u062A\u0639\u0627\u062F\u0629 \u0641\u062A\u062C\u0627\u0647\u0644 \u0647\u0630\u0647 \u0627\u0644\u0631\u0633\u0627\u0644\u0629.</p></div>`
            })
          });
          if (!emailResponse.ok) throw new Error("Resend email delivery failed");
        } catch (error) {
          await env.DB.prepare(
            "UPDATE platform_password_reset_challenges SET consumed_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE challenge_id = ?1 AND consumed_at IS NULL"
          ).bind(challengeId).run();
          const errorName = error instanceof Error ? error.name : "UnknownError";
          console.error("admin_password_reset_email_failed", { error_name: errorName });
        }
      }
    }
    return json({ status: "ok", message: "\u0625\u0630\u0627 \u0643\u0627\u0646 \u0627\u0644\u0628\u0631\u064A\u062F \u0645\u0633\u062C\u0644\u0627\u064B \u0641\u0633\u064A\u0635\u0644\u0643 \u0631\u0645\u0632 \u0627\u0633\u062A\u0639\u0627\u062F\u0629." });
  }
  if (pathname === "/api/admin/password-reset/confirm" && request.method === "POST") {
    const body = await readJsonObject(request);
    if (!body || typeof body.email !== "string" || typeof body.code !== "string" || typeof body.new_password !== "string") return json({ error: "invalid_request" }, 400);
    const email = body.email.trim().toLowerCase();
    const code = body.code.trim();
    const password = body.new_password;
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) || email.length > 254 || !/^\d{6}$/.test(code) || password.length < 12 || password.length > 256) {
      return json({ error: "invalid_request" }, 400);
    }
    const admin = await env.DB.prepare(
      "SELECT admin_id FROM platform_admins WHERE email = ?1 AND status = 'active'"
    ).bind(email).first();
    if (!admin) return json({ error: "reset_code_invalid_or_expired" }, 400);
    const challenge = await env.DB.prepare(
      "SELECT challenge_id, code_hash, attempts FROM platform_password_reset_challenges WHERE admin_id = ?1 AND consumed_at IS NULL AND expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now') ORDER BY created_at DESC LIMIT 1"
    ).bind(admin.admin_id).first();
    if (!challenge || challenge.attempts >= 5) return json({ error: "reset_code_invalid_or_expired" }, 400);
    const suppliedHash = await passwordResetCodeHash(challenge.challenge_id, code, env);
    if (!safeEqual(suppliedHash, challenge.code_hash)) {
      await env.DB.prepare(
        "UPDATE platform_password_reset_challenges SET attempts = attempts + 1, consumed_at = CASE WHEN attempts + 1 >= 5 THEN strftime('%Y-%m-%dT%H:%M:%fZ', 'now') ELSE consumed_at END WHERE challenge_id = ?1 AND consumed_at IS NULL AND attempts < 5"
      ).bind(challenge.challenge_id).run();
      return json({ error: "reset_code_invalid_or_expired" }, 400);
    }
    const passwordHash = await hashPassword(password);
    const marker = challenge.challenge_id;
    const results = await env.DB.batch([
      env.DB.prepare(
        "UPDATE platform_password_reset_challenges SET consumed_at = ?1 WHERE challenge_id = ?1 AND consumed_at IS NULL AND expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now') AND attempts < 5"
      ).bind(marker),
      env.DB.prepare(
        "UPDATE platform_admins SET password_hash = ?1, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE admin_id = ?2 AND EXISTS (SELECT 1 FROM platform_password_reset_challenges WHERE challenge_id = ?3 AND consumed_at = ?3)"
      ).bind(passwordHash, admin.admin_id, marker),
      env.DB.prepare(
        "UPDATE platform_sessions SET revoked_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE admin_id = ?1 AND revoked_at IS NULL AND EXISTS (SELECT 1 FROM platform_password_reset_challenges WHERE challenge_id = ?2 AND consumed_at = ?2)"
      ).bind(admin.admin_id, marker),
      env.DB.prepare(
        "INSERT INTO platform_audit_events (event_id, actor_admin_id, action, resource_type, resource_id, outcome) SELECT ?1, NULL, 'admin.password_reset', 'admin', ?2, 'success' WHERE EXISTS (SELECT 1 FROM platform_password_reset_challenges WHERE challenge_id = ?3 AND consumed_at = ?3) AND EXISTS (SELECT 1 FROM platform_admins WHERE admin_id = ?2 AND password_hash = ?4)"
      ).bind(crypto.randomUUID(), admin.admin_id, marker, passwordHash)
    ]);
    if ((results[0]?.meta?.changes ?? 0) !== 1 || (results[1]?.meta?.changes ?? 0) !== 1) {
      return json({ error: "reset_code_invalid_or_expired" }, 400);
    }
    return json({ status: "ok", message: "\u062A\u0645 \u062A\u063A\u064A\u064A\u0631 \u0643\u0644\u0645\u0629 \u0627\u0644\u0645\u0631\u0648\u0631. \u0633\u062C\u0651\u0644 \u0627\u0644\u062F\u062E\u0648\u0644 \u0645\u0646 \u062C\u062F\u064A\u062F." });
  }
  if (pathname === "/api/admin/login" && request.method === "POST") {
    const credentials = await parseLoginBody(request);
    if (!credentials) return json({ error: "invalid_request" }, 400);
    const clientIp = request.headers.get("CF-Connecting-IP") ?? "unknown";
    const throttleKey = await sha256Hex(`${credentials.email}| ${clientIp}`);
    const throttle = await env.DB.prepare(
      "SELECT failure_count, blocked_until FROM platform_login_throttles WHERE throttle_key = ?1"
    ).bind(throttleKey).first();
    if (throttle?.blocked_until && Date.parse(throttle.blocked_until) > Date.now()) {
      return json({ error: "login_temporarily_blocked" }, 429, { "Retry-After": String(THROTTLE_WINDOW_SECONDS) });
    }
    const admin = await env.DB.prepare(
      "SELECT admin_id, email, password_hash FROM platform_admins WHERE email = ?1 AND status = 'active'"
    ).bind(credentials.email).first();
    const passwordOk = admin ? await verifyPassword(credentials.password, admin.password_hash) : await verifyPassword(credentials.password, DUMMY_PASSWORD_HASH);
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
      {
        status: "ok",
        admin: { id: admin.admin_id, email: admin.email },
        access_token: token,
        session_id: sessionId,
        expires_in_seconds: SESSION_SECONDS
      },
      200,
      { "Set-Cookie": sessionCookie(token, SESSION_SECONDS) }
    );
  }
  if (pathname === "/api/admin/me" && request.method === "GET") {
    const admin = await currentAdmin(request, env);
    return admin ? json({ status: "ok", admin: { id: admin.admin_id, email: admin.email }, session_id: admin.session_id }) : json({ error: "unauthorized" }, 401);
  }
  if (pathname === "/api/admin/logout" && request.method === "POST") {
    const token = readBearerToken(request) ?? readSessionCookie(request);
    if (token) {
      const tokenHash = await sha256Hex(token);
      const session = await env.DB.prepare(
        "SELECT session_id, admin_id FROM platform_sessions WHERE token_hash = ?1 AND revoked_at IS NULL"
      ).bind(tokenHash).first();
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

// src/index.ts
var SECURITY_HEADERS = {
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "no-referrer",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
  "Cache-Control": "no-store",
  "Content-Security-Policy": "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
};
function withHeaders(response, origin, allowedOrigin) {
  const headers = new Headers(response.headers);
  for (const [key, value] of Object.entries(SECURITY_HEADERS)) headers.set(key, value);
  if (origin && allowedOrigin && origin === allowedOrigin) {
    headers.set("Access-Control-Allow-Origin", allowedOrigin);
    headers.set("Vary", "Origin");
    headers.set("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
    headers.set("Access-Control-Allow-Headers", "Content-Type, Authorization");
  }
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers
  });
}
var index_default = {
  async fetch(request, env) {
    const url = new URL(request.url);
    const origin = request.headers.get("Origin") ?? void 0;
    const allowedOrigin = env.DASHBOARD_ORIGIN;
    if (request.method === "OPTIONS") {
      if (!origin || !allowedOrigin || origin !== allowedOrigin) {
        return withHeaders(new Response(null, { status: 403 }));
      }
      return withHeaders(new Response(null, { status: 204 }), origin, allowedOrigin);
    }
    if (url.pathname === "/health" && request.method === "GET") {
      return withHeaders(
        Response.json({ status: "ok", service: "snapdragon-cloud-platform" }),
        origin,
        allowedOrigin
      );
    }
    if (url.pathname === "/health/database" && request.method === "GET") {
      try {
        await env.DB.prepare("SELECT 1 AS ready").first();
        const requiredTables = [
          "platform_admins",
          "platform_sessions",
          "platform_audit_events",
          "platform_services",
          "platform_login_throttles",
          "platform_admin_invites"
        ];
        const checks = await Promise.all(requiredTables.map(
          (table) => env.DB.prepare("SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?1").bind(table).first()
        ));
        const missing = requiredTables.filter((_, index) => !checks[index]);
        if (missing.length) {
          return withHeaders(Response.json({
            status: "incomplete",
            database: "ready",
            schema: "missing_required_tables",
            missing_tables: missing
          }, { status: 503 }), origin, allowedOrigin);
        }
        return withHeaders(Response.json({
          status: "ok",
          database: "ready",
          schema: "ready"
        }), origin, allowedOrigin);
      } catch {
        return withHeaders(Response.json({ status: "unavailable" }, { status: 503 }), origin, allowedOrigin);
      }
    }
    let authResponse;
    try {
      authResponse = await handleAdminAuth(request, env, url.pathname);
    } catch (error) {
      const errorName = error instanceof Error ? error.name : "UnknownError";
      const errorMessage = error instanceof Error ? error.message : "non_error_throwable";
      console.error("admin_auth_unhandled_error", {
        path: url.pathname,
        method: request.method,
        error_name: errorName,
        error_message: errorMessage.slice(0, 240)
      });
      return withHeaders(Response.json({ error: "internal_error" }, { status: 500 }), origin, allowedOrigin);
    }
    if (authResponse) return withHeaders(authResponse, origin, allowedOrigin);
    if (url.pathname.startsWith("/api/")) {
      return withHeaders(Response.json({ error: "not_found" }, { status: 404 }), origin, allowedOrigin);
    }
    const appOnlyPage = `<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>SnapDragon Cloud</title></head>
<body style="font-family:system-ui,sans-serif;background:#101827;color:#f4f6fb;min-height:100vh;display:grid;place-items:center;margin:0">
<main style="max-width:560px;padding:32px;text-align:center"><h1>SnapDragon Cloud</h1><p>\u0625\u062F\u0627\u0631\u0629 \u0627\u0644\u0645\u0646\u0635\u0629 \u0645\u062A\u0627\u062D\u0629 \u0645\u0646 \u062A\u0637\u0628\u064A\u0642 SnapDragon Admin \u0641\u0642\u0637.</p><p>\u0627\u0641\u062A\u062D \u0627\u0644\u062A\u0637\u0628\u064A\u0642 \u0644\u062A\u0633\u062C\u064A\u0644 \u0627\u0644\u062F\u062E\u0648\u0644 \u0648\u0625\u062F\u0627\u0631\u0629 \u062E\u062F\u0645\u0627\u062A \u0627\u0644\u0645\u0646\u0635\u0629.</p></main></body></html>`;
    return withHeaders(new Response(appOnlyPage, {
      headers: { "Content-Type": "text/html; charset=utf-8" }
    }), origin, allowedOrigin);
  }
};
export {
  index_default as default
};
