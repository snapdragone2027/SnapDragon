import { handleAdminAuth } from "./admin-auth";
import { handleAdminSecurity } from "./admin-security";
import { handleAds } from "./ads";
import { handleAdminContent } from "./admin-content";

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
  ADMIN_API_ENABLED?: string;
  MEDIA?: R2Bucket;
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
      const settingRows = await env.DB.prepare(
        "SELECT setting_key, setting_value FROM platform_app_settings"
      ).all();
      const appSettings: Record<string, string> = {};
      for (const row of settingRows.results ?? []) appSettings[String(row.setting_key)] = String(row.setting_value);
      const adsEnabled = appSettings.ads_enabled !== "false";
      const appAds = adsEnabled ? (await env.DB.prepare(
          `SELECT campaign_id AS id, title, ad_format AS type, placement, media_url, media_type, target_url, priority
           FROM platform_ad_campaigns
           WHERE status = 'active'
             AND (starts_at IS NULL OR starts_at <= strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
             AND (ends_at IS NULL OR ends_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
           ORDER BY priority DESC, created_at ASC LIMIT 100`
        ).all()).results ?? [] : [];
      return withHeaders(Response.json({
        app: "SnapDragon",
        api_version: "v1",
        config_version: env.CUSTOMER_CONFIG_VERSION?.trim() || "1",
        package_name: env.CUSTOMER_APP_PACKAGE?.trim() || null,
        api_base_url: url.origin,
        endpoints: {
          config: "/api/app/config",
          release: "/api/app/release",
          ads: "/api/app/ads",
          notifications: "/api/app/notifications"
        },
        ads: appAds,
        settings: {
          maintenance_mode: appSettings.maintenance_mode === "true",
          maintenance_message: appSettings.maintenance_message ?? "",
          ads_enabled: adsEnabled,
          allow_registration: appSettings.allow_registration !== "false",
          force_update: appSettings.force_update === "true"
        },
        capabilities: {
          remote_config: true,
          release_metadata: true,
          device_registration: false,
          push_notifications: false,
          remote_ads: true,
          notifications: true,
          ad_impression_tracking: true,
          ad_click_tracking: true
        }
      }), origin, allowedOrigin);
    }

    const mediaMatch = url.pathname.match(/^\/api\/media\/(ads\/[A-Za-z0-9-]{36}\.[a-z0-9]{2,5})$/i);
    if (mediaMatch && request.method === "GET") {
      if (!env.MEDIA) return withHeaders(Response.json({error:"media_storage_not_configured"}, {status:503}),origin,allowedOrigin);
      const object = await env.MEDIA.get(mediaMatch[1]);
      if (!object) return withHeaders(Response.json({error:"media_not_found"}, {status:404}),origin,allowedOrigin);
      const headers = new Headers();
      object.writeHttpMetadata(headers);
      headers.set("Cache-Control","public, max-age=31536000, immutable");
      headers.set("X-Content-Type-Options","nosniff");
      headers.set("ETag",object.httpEtag);
      return withHeaders(new Response(object.body,{headers}),origin,allowedOrigin);
    }

    if (url.pathname === "/api/app/notifications" && request.method === "GET") {
      await env.DB.prepare(
        "UPDATE platform_notifications SET status='sent',sent_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE status='scheduled' AND scheduled_at IS NOT NULL AND scheduled_at<=strftime('%Y-%m-%dT%H:%M:%fZ','now')"
      ).run();
      const result = await env.DB.prepare(
        "SELECT notification_id AS id,title,body,created_at,sent_at FROM platform_notifications WHERE status='sent' AND audience='all' AND target_user_id IS NULL ORDER BY sent_at DESC LIMIT 100"
      ).all();
      return withHeaders(Response.json({status:"ok",notifications:result.results??[]}),origin,allowedOrigin);
    }

    if (url.pathname === "/api/app/release" && request.method === "GET") {
      const managedRelease = await env.DB.prepare(
        "SELECT version_name, apk_url, sha256, release_notes FROM platform_app_releases WHERE application_id='com.snapdragon.customer' AND status='published' ORDER BY version_code DESC LIMIT 1"
      ).first<{ version_name: string; apk_url: string; sha256: string; release_notes: string }>();
      const version = managedRelease?.version_name?.trim() || env.UPDATE_VERSION?.trim();
      const apkUrl = managedRelease?.apk_url?.trim() || env.UPDATE_APK_URL?.trim();
      if (!version || !apkUrl || !apkUrl.startsWith("https://")) {
        return withHeaders(Response.json({ error: "updates_not_configured" }, { status: 503 }), origin, allowedOrigin);
      }
      return withHeaders(Response.json({
        app: "SnapDragon",
        package_name: env.CUSTOMER_APP_PACKAGE?.trim() || null,
        version,
        apk_url: apkUrl,
        notes: managedRelease?.release_notes ?? env.UPDATE_NOTES ?? "",
        sha256: managedRelease?.sha256 ?? null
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
          "platform_ad_campaigns",
          "platform_app_settings"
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

    const adsResponse = await handleAds(request, env, url.pathname, env.ADMIN_API_ENABLED === "true");
    if (adsResponse) return withHeaders(adsResponse, origin, allowedOrigin);

    if (env.ADMIN_API_ENABLED === "true") {
      const adminContentResponse = await handleAdminContent(request, env, url.pathname);
      if (adminContentResponse) return withHeaders(adminContentResponse, origin, allowedOrigin);

      const securityResponse = await handleAdminSecurity(request, env, url.pathname);
      if (securityResponse) return withHeaders(securityResponse, origin, allowedOrigin);

      const authResponse = await handleAdminAuth(request, env, url.pathname);
      if (authResponse) return withHeaders(authResponse, origin, allowedOrigin);
    }

    if (url.pathname.startsWith("/api/")) {
      return withHeaders(Response.json({ error: "not_found" }, { status: 404 }), origin, allowedOrigin);
    }

    return withHeaders(await env.ASSETS.fetch(request), origin, allowedOrigin);
  }

export default { fetch: handleRequest } satisfies ExportedHandler<Env>;
