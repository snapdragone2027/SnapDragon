import { handleAdminAuth } from "./admin-auth";
import { handleAdminSecurity } from "./admin-security";
import { handleAds } from "./ads";
import { runSelfTestCompat } from "./selftest-compat";

export interface Env {
  ASSETS: Fetcher;
  DB: D1Database;
  DASHBOARD_ORIGIN?: string;
  BOOTSTRAP_SECRET?: string;
  UPDATE_VERSION?: string;
  UPDATE_APK_URL?: string;
  UPDATE_NOTES?: string;
  CUSTOMER_APP_PACKAGE?: string;
  CUSTOMER_CONFIG_VERSION?: string;
  ADMIN_MFA_ENCRYPTION_KEY?: string;
  SELFTEST_ENABLED?: string;
}

const SECURITY_HEADERS: Record<string, string> = {
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "no-referrer",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
  "Cache-Control": "no-store",
  "Content-Security-Policy": "default-src 'self'; img-src 'self' https:; media-src 'self' https:; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
};

function withHeaders(response: Response, origin?: string, allowedOrigin?: string): Response {
  const headers = new Headers(response.headers);
  for (const [key, value] of Object.entries(SECURITY_HEADERS)) headers.set(key, value);
  if (origin && allowedOrigin && origin === allowedOrigin) {
    headers.set("Access-Control-Allow-Origin", allowedOrigin);
    headers.set("Vary", "Origin");
    headers.set("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS");
    headers.set("Access-Control-Allow-Headers", "Content-Type, Authorization");
  }
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers
  });
}

async function handleRequest(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    const origin = request.headers.get("Origin") ?? undefined;
    const allowedOrigin = env.DASHBOARD_ORIGIN;

    if (url.pathname === "/__selftest") {
      if (env.SELFTEST_ENABLED !== "1" || (request.method !== "GET" && request.method !== "POST")) {
        return withHeaders(Response.json({ error: "not_found" }, { status: 404 }), origin, allowedOrigin);
      }
      return withHeaders(await runSelfTestCompat(env, handleRequest), origin, allowedOrigin);
    }

    if (request.method === "OPTIONS") {
      if (!origin || !allowedOrigin || origin !== allowedOrigin) {
        return withHeaders(new Response(null, { status: 403 }));
      }
      return withHeaders(new Response(null, { status: 204 }), origin, allowedOrigin);
    }

    // Explicitly report the legacy MP3 conversion route as unsupported.
    if (url.pathname.startsWith("/sm-video/c/")) {
      return withHeaders(
        Response.json({ code: 200, data: { url: "", status: "unsupported" } }),
        origin,
        allowedOrigin
      );
    }

    // First-party customer app bootstrap. No Firebase or legacy-provider credentials
    // are returned to the client; the app talks directly to this SnapDragon API.
    if (url.pathname === "/api/app/config" && request.method === "GET") {
      return withHeaders(Response.json({
        app: "SnapDragon",
        api_version: "v1",
        config_version: env.CUSTOMER_CONFIG_VERSION?.trim() || "1",
        package_name: env.CUSTOMER_APP_PACKAGE?.trim() || null,
        api_base_url: url.origin,
        endpoints: {
          config: "/api/app/config",
          release: "/api/app/release",
          ads: "/api/app/ads"
        },
        ads: (await env.DB.prepare(
          `SELECT campaign_id AS id, title, ad_format AS type, placement, media_url, media_type, target_url, priority
           FROM platform_ad_campaigns
           WHERE status = 'active'
             AND (starts_at IS NULL OR starts_at <= strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
             AND (ends_at IS NULL OR ends_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
           ORDER BY priority DESC, created_at ASC LIMIT 100`
        ).all()).results ?? [],
        capabilities: {
          remote_config: true,
          release_metadata: true,
          device_registration: false,
          push_notifications: false,
          remote_ads: true,
          ad_impression_tracking: true,
          ad_click_tracking: true
        }
      }), origin, allowedOrigin);
    }

    if (url.pathname === "/api/app/release" && request.method === "GET") {
      const version = env.UPDATE_VERSION?.trim();
      const apkUrl = env.UPDATE_APK_URL?.trim();
      if (!version || !apkUrl || !apkUrl.startsWith("https://")) {
        return withHeaders(Response.json({ error: "updates_not_configured" }, { status: 503 }), origin, allowedOrigin);
      }
      return withHeaders(Response.json({
        app: "SnapDragon",
        package_name: env.CUSTOMER_APP_PACKAGE?.trim() || null,
        version,
        apk_url: apkUrl,
        notes: env.UPDATE_NOTES ?? ""
      }), origin, allowedOrigin);
    }

    // Backward-compatible route retained while the client is being migrated.
    if (url.pathname === "/api/app/update" && request.method === "GET") {
      const version = env.UPDATE_VERSION?.trim();
      const apkUrl = env.UPDATE_APK_URL?.trim();
      if (!version || !apkUrl || !apkUrl.startsWith("https://")) {
        return withHeaders(Response.json({ error: "updates_not_configured" }, { status: 503 }), origin, allowedOrigin);
      }
      return withHeaders(Response.json({
        app: "SnapDragon",
        package: env.CUSTOMER_APP_PACKAGE?.trim() || null,
        version,
        apk_url: apkUrl,
        notes: env.UPDATE_NOTES ?? ""
      }), origin, allowedOrigin);
    }

    if (url.pathname === "/update" && request.method === "GET") {
      const version = env.UPDATE_VERSION?.trim();
      const apkUrl = env.UPDATE_APK_URL?.trim();
      if (!version || !apkUrl || !apkUrl.startsWith("https://")) {
        return withHeaders(new Response("SnapDragon updates are not configured yet.", { status: 503 }), origin, allowedOrigin);
      }
      const esc = (value: string) => value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
      const html = `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SnapDragon Update</title><body style="font:16px system-ui;max-width:560px;margin:48px auto;padding:0 20px"><h1>SnapDragon</h1><p>Available version: <b>${esc(version)}</b></p><p>${esc(env.UPDATE_NOTES ?? "")}</p><p><a href="${esc(apkUrl)}" rel="noopener">Download SnapDragon update</a></p></body></html>`;
      return withHeaders(new Response(html, { headers: { "Content-Type": "text/html; charset=utf-8" } }), origin, allowedOrigin);
    }

    if (url.pathname === "/health" && request.method === "GET") {
      return withHeaders(
        Response.json({ status: "ok", service: "snapdragon" }),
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
          "platform_admin_invites",
          "platform_ad_campaigns"
        ];
        const checks = await Promise.all(requiredTables.map((table) =>
          env.DB.prepare("SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?1")
            .bind(table).first<{ name: string }>()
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

    const adsResponse = await handleAds(request, env, url.pathname);
    if (adsResponse) return withHeaders(adsResponse, origin, allowedOrigin);

    const securityResponse = await handleAdminSecurity(request, env, url.pathname);
    if (securityResponse) return withHeaders(securityResponse, origin, allowedOrigin);

    const authResponse = await handleAdminAuth(request, env, url.pathname);
    if (authResponse) return withHeaders(authResponse, origin, allowedOrigin);

    if (url.pathname.startsWith("/api/")) {
      return withHeaders(Response.json({ error: "not_found" }, { status: 404 }), origin, allowedOrigin);
    }

    return withHeaders(await env.ASSETS.fetch(request), origin, allowedOrigin);
  }

export default { fetch: handleRequest } satisfies ExportedHandler<Env>;
