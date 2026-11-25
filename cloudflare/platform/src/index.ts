import { handleAdminAuth } from "./admin-auth";
import { handleGoogleAdminAuth } from "./google-auth";

export interface Env {
  ASSETS: Fetcher;
  DB: D1Database;
  DASHBOARD_ORIGIN?: string;
  BOOTSTRAP_SECRET?: string;
  GOOGLE_CLIENT_ID?: string;
  GOOGLE_CLIENT_SECRET?: string;
  GOOGLE_REDIRECT_URI?: string;
  ADMIN_ALLOWED_EMAIL?: string;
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
          "platform_google_oauth_states"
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

    const googleAuthResponse = await handleGoogleAdminAuth(request, env, url.pathname);
    if (googleAuthResponse) return withHeaders(googleAuthResponse, origin, allowedOrigin);

    const authResponse = await handleAdminAuth(request, env, url.pathname);
    if (authResponse) return withHeaders(authResponse, origin, allowedOrigin);

    if (url.pathname.startsWith("/api/")) {
      return withHeaders(Response.json({ error: "not_found" }, { status: 404 }), origin, allowedOrigin);
    }

    return withHeaders(await env.ASSETS.fetch(request), origin, allowedOrigin);
  }
} satisfies ExportedHandler<Env>;
