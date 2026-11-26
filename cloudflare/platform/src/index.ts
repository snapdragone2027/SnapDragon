import { handleAdminAuth } from "./admin-auth";
import { handleAdminManagement } from "./admin-management";
import { handleClientAuth } from "./client-auth";
import { handleClientContent } from "./client-content";

export interface Env {
  DB: D1Database;
  ASSETS: Fetcher;
  DASHBOARD_ORIGIN?: string;
  BOOTSTRAP_SECRET?: string;
  RESEND_API_KEY?: string;
  RESEND_FROM?: string;
}

const SECURITY_HEADERS: Record<string, string> = {
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "no-referrer",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
  "Cache-Control": "no-store",
  "Content-Security-Policy": "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
};

function withHeaders(response: Response, origin?: string, allowedOrigin?: string): Response {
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

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    const origin = request.headers.get("Origin") ?? undefined;
    const allowedOrigin = env.DASHBOARD_ORIGIN;

    if (request.method === "OPTIONS") {
      if (!origin || !allowedOrigin || origin !== allowedOrigin) {
        return withHeaders(new Response(null, { status: 403 }));
      }
      return withHeaders(new Response(null, { status: 204 }), origin, allowedOrigin);
    }

    if (request.method === "GET" && url.pathname === "/api/admin/app-update") {
      const metadataUrl = new URL("/admin-update.json", url.origin);
      const metadataRequest = new Request(metadataUrl, { method: "GET" });
      return withHeaders(await env.ASSETS.fetch(metadataRequest), origin, allowedOrigin);
    }

    if (request.method === "GET" && url.pathname === "/downloads/admin/latest.apk") {
      const apkUrl = new URL("/downloads/snapdragon-admin.apk", url.origin);
      const apkRequest = new Request(apkUrl, { method: "GET" });
      return withHeaders(await env.ASSETS.fetch(apkRequest), origin, allowedOrigin);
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
          "platform_admin_invites",
          "platform_app_users",
          "platform_devices",
          "platform_ad_campaigns",
          "platform_notifications",
          "platform_app_releases",
          "platform_client_auth_challenges",
          "platform_client_sessions",
          "platform_notification_reads",
          "platform_ad_mediation_config"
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

    try {
      const clientAuthResponse = await handleClientAuth(request, env, url);
      if (clientAuthResponse) return withHeaders(clientAuthResponse, origin, allowedOrigin);
      const clientContentResponse = await handleClientContent(request, env, url);
      if (clientContentResponse) return withHeaders(clientContentResponse, origin, allowedOrigin);
    } catch (error) {
      const errorName = error instanceof Error ? error.name : "UnknownError";
      console.error("client_api_unhandled_error", { path: url.pathname, method: request.method, error_name: errorName });
      return withHeaders(Response.json({ error: "internal_error" }, { status: 500 }), origin, allowedOrigin);
    }

    let authResponse: Response | null;
    try {
      authResponse = await handleAdminAuth(request, env, url.pathname);
    } catch (error) {
      // Log only route + exception metadata; never log request bodies, credentials, or headers.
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

    try {
      const managementResponse = await handleAdminManagement(request, env, url);
      if (managementResponse) return withHeaders(managementResponse, origin, allowedOrigin);
    } catch (error) {
      const errorName = error instanceof Error ? error.name : "UnknownError";
      console.error("admin_management_unhandled_error", { path: url.pathname, method: request.method, error_name: errorName });
      return withHeaders(Response.json({ error: "internal_error" }, { status: 500 }), origin, allowedOrigin);
    }

    if (url.pathname.startsWith("/api/")) {
      return withHeaders(Response.json({ error: "not_found" }, { status: 404 }), origin, allowedOrigin);
    }

    const appOnlyPage = `<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>SnapDragon Cloud</title></head>
<body style="font-family:system-ui,sans-serif;background:#101827;color:#f4f6fb;min-height:100vh;display:grid;place-items:center;margin:0">
<main style="max-width:560px;padding:32px;text-align:center"><h1>SnapDragon Cloud</h1><p>إدارة المنصة متاحة من تطبيق SnapDragon Admin فقط.</p><p>افتح التطبيق لتسجيل الدخول وإدارة خدمات المنصة.</p></main></body></html>`;
    return withHeaders(new Response(appOnlyPage, {
      headers: { "Content-Type": "text/html; charset=utf-8" }
    }), origin, allowedOrigin);
  }
} satisfies ExportedHandler<Env>;
