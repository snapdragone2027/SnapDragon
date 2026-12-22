// SnapDragon video pipeline diagnostic rollout.
// Node runtime enabled for YouTube JavaScript challenge handling.
// Production smoke covers MP3 conversion and byte-range resume.
import { handleAdminAuth } from "./admin-auth";
import { handleAdminSecurity } from "./admin-security";
import { handleAds } from "./ads";
import { handleAdminContent } from "./admin-content";

export interface Env {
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
  VIDEO_EXTRACTOR_URL?: string;
  VIDEO_EXTRACTOR_API_KEY?: string;
}

const SECURITY_HEADERS: Record<string, string> = {
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "no-referrer",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
  "Cache-Control": "no-store",
  "Content-Security-Policy": "default-src 'self'; img-src 'self' https:; media-src 'self' https:; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
};

async function getManagedRelease(env: Env): Promise<{ version_name: string; apk_url: string; sha256: string; release_notes: string } | null> {
  return env.DB.prepare(
    "SELECT version_name, apk_url, sha256, release_notes FROM platform_app_releases WHERE application_id='com.snapdragon.customer' AND status='published' ORDER BY published_at DESC, version_code DESC LIMIT 1"
  ).first<{ version_name: string; apk_url: string; sha256: string; release_notes: string }>();
}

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

const TELEMETRY_SENSITIVE_KEY = /(token|authorization|cookie|secret|password|device|android.?id|imei|oaid|gaid|idfa|user.?id|account|email|phone)/i;
const TELEMETRY_SAFE_QUERY_KEYS = new Set(["project", "version", "platform", "source", "type", "lang"]);

function redactTelemetryText(value: string): string {
  return value
    .replace(/(bearer\s+)[a-z0-9._~+\/-]+=*/gi, "$1[redacted]")
    .replace(/((?:token|authorization|cookie|secret|password|device_id|android_id|imei|oaid|gaid|idfa|user_id|account_id|email|phone)\s*[:=]\s*)[^&\s,}]+/gi, "$1[redacted]")
    .replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, "[redacted-email]")
    .replace(/(?<!\d)(?:\+?\d[\d .()/-]{7,}\d)(?!\d)/g, "[redacted-phone]");
}

async function handleLegacyTelemetryObservation(request: Request, url: URL): Promise<Response> {
  // Only retain values from a small, non-identifying allowlist. All other query
  // values are redacted because their contents are not known in advance.
  const query = Object.fromEntries(
    Array.from(url.searchParams.entries()).map(([key, value]) => [
      key,
      TELEMETRY_SENSITIVE_KEY.test(key) || !TELEMETRY_SAFE_QUERY_KEYS.has(key.toLowerCase())
        ? "[redacted]"
        : redactTelemetryText(value).slice(0, 128)
    ])
  );

  const headers = {
    accept: request.headers.get("accept")?.slice(0, 128) ?? null,
    content_type: request.headers.get("content-type")?.split(";")[0].slice(0, 80) ?? null,
    content_length: request.headers.get("content-length"),
    user_agent_present: request.headers.has("user-agent"),
    x_geo_ip_present: request.headers.has("x-geo-ip")
  };

  // Record only the byte count. Never read, parse, preview, or log body contents.
  let bodySizeBytes = 0;
  if (request.method !== "GET" && request.method !== "HEAD") {
    if (request.body) {
      bodySizeBytes = (await request.clone().arrayBuffer()).byteLength;
    }
  }

  console.log("[legacy-gdfsnt-observation]", JSON.stringify({
    event: "legacy_gdfsnt_request",
    method: request.method,
    path: url.pathname,
    query,
    headers,
    body_size_bytes: bodySizeBytes
  }));

  // Observation-only response: deliberately no remote configuration or analytics data.
  return new Response(null, {
    status: 204,
    headers: { "Cache-Control": "no-store" }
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

    // First-party video extraction proxy. Railway credentials stay in Worker secrets.
    if (
      request.method === "POST" &&
      (url.pathname === "/api/app/video/extract" || url.pathname === "/api/app/video/download-url")
    ) {
      if (!env.VIDEO_EXTRACTOR_URL || !env.VIDEO_EXTRACTOR_API_KEY) {
        return withHeaders(Response.json({ error: "video_extractor_not_configured" }, { status: 503 }), origin, allowedOrigin);
      }
      const rawBody = await request.text();
      if (rawBody.length > 16384) {
        return withHeaders(Response.json({ error: "request_too_large" }, { status: 413 }), origin, allowedOrigin);
      }
      let payload: { url?: unknown };
      try {
        payload = JSON.parse(rawBody) as { url?: unknown };
      } catch {
        return withHeaders(Response.json({ error: "invalid_json" }, { status: 400 }), origin, allowedOrigin);
      }
      if (typeof payload.url !== "string" || !/^https?:\/\//i.test(payload.url)) {
        return withHeaders(Response.json({ error: "invalid_url" }, { status: 400 }), origin, allowedOrigin);
      }
      const endpoint = url.pathname.endsWith("/download-url") ? "download-url" : "extract";
      const upstreamUrl = env.VIDEO_EXTRACTOR_URL.replace(/\/+$/, "") + "/" + endpoint;
      try {
        const upstream = await fetch(upstreamUrl, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-API-Key": env.VIDEO_EXTRACTOR_API_KEY
          },
          body: rawBody
        });
        const headers = new Headers();
        headers.set("Content-Type", upstream.headers.get("Content-Type") || "application/json");
        headers.set("Cache-Control", "no-store");
        const disposition = upstream.headers.get("Content-Disposition");
        if (disposition) headers.set("Content-Disposition", disposition);
        return withHeaders(new Response(upstream.body, { status: upstream.status, headers }), origin, allowedOrigin);
      } catch {
        return withHeaders(Response.json({ error: "video_extractor_unavailable" }, { status: 502 }), origin, allowedOrigin);
      }
    }

    // Signed download URLs expire after 15 minutes. Stream the file through Worker.
    if (request.method === "GET" && url.pathname === "/api/app/video/download") {
      if (!env.VIDEO_EXTRACTOR_URL || !env.VIDEO_EXTRACTOR_API_KEY) {
        return withHeaders(Response.json({ error: "video_extractor_not_configured" }, { status: 503 }), origin, allowedOrigin);
      }
      const token = url.searchParams.get("token");
      if (!token || token.length > 8192) {
        return withHeaders(Response.json({ error: "invalid_download_token" }, { status: 400 }), origin, allowedOrigin);
      }
      try {
        const upstreamUrl = env.VIDEO_EXTRACTOR_URL.replace(/\/+$/, "") + "/download?token=" + encodeURIComponent(token);
        const upstreamHeaders = new Headers({ "X-API-Key": env.VIDEO_EXTRACTOR_API_KEY });
        for (const name of ["Range", "If-Range"]) {
          const value = request.headers.get(name);
          if (value) upstreamHeaders.set(name, value);
        }
        const upstream = await fetch(upstreamUrl, {
          method: "GET",
          headers: upstreamHeaders
        });
        const headers = new Headers();
        headers.set("Content-Type", upstream.headers.get("Content-Type") || "application/octet-stream");
        headers.set("Cache-Control", "no-store");
        for (const name of ["Content-Disposition", "Content-Length", "Content-Range", "Accept-Ranges"]) {
          const value = upstream.headers.get(name);
          if (value) headers.set(name, value);
        }
        return withHeaders(new Response(upstream.body, { status: upstream.status, headers }), origin, allowedOrigin);
      } catch {
        return withHeaders(Response.json({ error: "video_download_unavailable" }, { status: 502 }), origin, allowedOrigin);
      }
    }

    // Retired ad-SDK endpoints terminate here with explicit no-fill JSON.
    // These routes never proxy to Pangle, InMobi, or any third-party ad network.
    const noFillPaths = new Set(["/ssdk/v2/r", "/ssdk/sd/token", "/sdk"]);
    if (noFillPaths.has(url.pathname) || ["/ssdk/v2/r/", "/ssdk/sd/token/", "/sdk/"].includes(url.pathname)) {
      return withHeaders(
        Response.json({ status: "no_fill", code: 200, data: null, ads: [] }),
        origin,
        allowedOrigin
      );
    }

    // /sa remains a privacy-filtered telemetry sink. /config/ is handled by the
    // same first-party JSON bootstrap as /api/app/config below.
    if (url.pathname === "/sa") {
      return withHeaders(
        await handleLegacyTelemetryObservation(request, url),
        origin,
        allowedOrigin
      );
    }

    if (url.pathname === "/debug" && (request.method === "GET" || request.method === "HEAD")) {
      return withHeaders(Response.json({ status: "ok" }), origin, allowedOrigin);
    }

    // All legacy installer and upgrade paths resolve to the one signed Customer APK.
    const customerApkUrl = "https://github.com/snapdragone2027/SnapDragon/releases/latest/download/snapdragon_signed.apk";
    if (
      url.pathname.startsWith("/installer/snaptube/latest/") ||
      url.pathname === "/installer/snaptube/latest" ||
      url.pathname.startsWith("/release2/") ||
      url.pathname === "/release2"
    ) {
      return withHeaders(Response.redirect(customerApkUrl, 302), origin, allowedOrigin);
    }

    // Content pages are not implemented yet; keep old links alive by landing
    // visitors on the SnapDragon Worker home page instead of returning 404.
    if (
      url.pathname === "/detail" ||
      url.pathname === "/watch" ||
      url.pathname.startsWith("/client-pages/") ||
      url.pathname === "/client-pages" ||
      url.pathname.startsWith("/list/") ||
      url.pathname === "/list"
    ) {
      return withHeaders(Response.redirect(url.origin + "/", 302), origin, allowedOrigin);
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
    if ((url.pathname === "/api/app/config" || url.pathname === "/config/") && request.method === "GET") {
      const settingRows = await env.DB.prepare(
        "SELECT setting_key, setting_value FROM platform_app_settings"
      ).all();
      const appSettings: Record<string, string> = {};
      for (const row of settingRows.results ?? []) appSettings[String(row.setting_key)] = String(row.setting_value);
      const adsEnabled = appSettings.ads_enabled !== "false";
      const appAds = adsEnabled ? (await env.DB.prepare(
          `SELECT campaign_id AS id, title, ad_format AS type, placement, media_url, media_type, target_url, priority, source_type
           FROM platform_ad_campaigns
           WHERE status = 'active'
             AND source_type = 'first_party'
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
          notifications: "/api/app/notifications",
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
      const managedRelease = await getManagedRelease(env);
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
      const managedRelease = await getManagedRelease(env);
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

    if (url.pathname === "/update" && request.method === "GET") {
      const managedRelease = await getManagedRelease(env);
      const version = managedRelease?.version_name?.trim() || env.UPDATE_VERSION?.trim();
      const apkUrl = managedRelease?.apk_url?.trim() || env.UPDATE_APK_URL?.trim();
      if (!version || !apkUrl || !apkUrl.startsWith("https://")) {
        return withHeaders(new Response("SnapDragon updates are not configured yet.", { status: 503 }), origin, allowedOrigin);
      }
      const esc = (value: string) => value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
      const notes = managedRelease?.release_notes ?? env.UPDATE_NOTES ?? "";
      const html = `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SnapDragon Update</title><body style="font:16px system-ui;max-width:560px;margin:48px auto;padding:0 20px"><h1>SnapDragon</h1><p>Available version: <b>${esc(version)}</b></p><p>${esc(notes)}</p><p><a href="${esc(apkUrl)}" rel="noopener">Download SnapDragon update</a></p></body></html>`;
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

    if ((url.pathname === "/" || url.pathname === "/admin") && request.method === "GET") {
      const html = `<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#10131d">
<title>SnapDragon Cloud</title>
<style>
:root{color-scheme:dark;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;background:#10131d;color:#f5f6fa}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:radial-gradient(ellipse at 50% -15%,#34304d 0,transparent 55%),#10131d}
main{width:min(100%,440px);border:1px solid #343747;background:linear-gradient(160deg,#202433,#171b27 72%);border-radius:28px;padding:30px;box-shadow:0 24px 80px #0008}
.mark{width:66px;height:66px;border-radius:20px;display:grid;place-items:center;background:linear-gradient(145deg,#8d6cff,#543bd0);font-size:35px;box-shadow:0 10px 30px #7657ef55}
h1{font-size:27px;margin:20px 0 6px;letter-spacing:.2px} .sub{color:#aeb4c5;font-size:14px;margin:0 0 26px}
.panel{border:1px solid #34394b;border-radius:18px;padding:18px;background:#121722}
.panel h2{font-size:16px;margin:0 0 8px}.panel p{color:#b9bfd0;font-size:14px;line-height:1.8;margin:0}
a.primary{display:flex;justify-content:center;align-items:center;gap:10px;text-decoration:none;margin-top:20px;border-radius:14px;padding:16px 18px;background:linear-gradient(100deg,#19a974,#087f68);color:white;font-weight:800;box-shadow:0 10px 28px #0a9b7050}a.primary:active{transform:translateY(1px)}
a.secondary{display:block;text-align:center;color:#aeb4c5;text-decoration:none;font-size:13px;margin-top:18px}
.foot{color:#777f93;text-align:center;font-size:12px;margin-top:24px}
</style>
</head>
<body><main>
<div class="mark" aria-hidden="true">🐉</div>
<h1>SnapDragon Cloud</h1>
<p class="sub">منصة إدارة SnapDragon</p>
<section class="panel">
<h2>SnapDragon — تطبيقك المفضل</h2>
<p>حمّل تطبيق SnapDragon مباشرةً على هاتفك، واستمتع بالتنزيل والمشاهدة من مكان واحد.</p>
</section>
<a class="primary" href="/update"><span aria-hidden="true">⬇</span><span>تنزيل SnapDragon APK</span></a>
<a class="secondary" href="/health">حالة خدمة المنصة</a>
<div class="foot">SnapDragon • Secure Control Platform</div>
</main></body></html>`;
      return withHeaders(new Response(html, { headers: { "Content-Type": "text/html; charset=utf-8" } }), origin, allowedOrigin);
    }

    return withHeaders(new Response("Not Found", { status: 404 }), origin, allowedOrigin);
  }

export default {
  fetch: handleRequest,
  scheduled(_controller: ScheduledController, env: Env, ctx: ExecutionContext) {
    // Deliver due in-app notifications even when no customer opens the notifications screen.
    ctx.waitUntil(
      env.DB.prepare(
        "UPDATE platform_notifications SET status='sent',sent_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE status='scheduled' AND scheduled_at IS NOT NULL AND scheduled_at<=strftime('%Y-%m-%dT%H:%M:%fZ','now')"
      ).run()
    );
  }
} satisfies ExportedHandler<Env>;
