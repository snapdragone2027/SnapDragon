import type { Env } from "./index";

type Dispatch = (request: Request, env: Env) => Promise<Response>;

type Step = {
  name: string;
  request: { method: string; path: string; body?: unknown };
  response?: { status: number; body: unknown; set_cookie?: boolean };
  passed: boolean;
  error?: string;
};

export async function runSelfTest(env: Env, dispatch: Dispatch): Promise<Response> {
  const origin = "https://selftest.invalid";
  const bootstrapSecret = "snapdragon-selftest-only-secret-000000000000000000000000000000";
  const testEnv: Env = { ...env, DASHBOARD_ORIGIN: origin, BOOTSTRAP_SECRET: bootstrapSecret };
  const steps: Step[] = [];
  let cookie = "";
  let campaignId = "";
  const email = `selftest-${crypto.randomUUID()}@example.invalid`;
  const password = `SdTest-${crypto.randomUUID()}-Aa9!`;

  async function call(name: string, method: string, path: string, body?: unknown, auth = false): Promise<{status:number; body:any; headers:Headers}> {
    const headers = new Headers({ "Origin": origin });
    if (body !== undefined) headers.set("Content-Type", "application/json");
    if (name === "admin_bootstrap_invite") headers.set("X-SnapDragon-Bootstrap", testEnv.BOOTSTRAP_SECRET ?? "");
    if (auth && cookie) headers.set("Cookie", cookie);
    const request = new Request(new URL(path, origin), {
      method, headers, body: body === undefined ? undefined : JSON.stringify(body)
    });
    try {
      const response = await dispatch(request, testEnv);
      const raw = await response.text();
      let parsed: unknown;
      try { parsed = raw ? JSON.parse(raw) : null; } catch { parsed = raw; }
      const setCookie = response.headers.get("Set-Cookie");
      if (setCookie && name === "admin_login") cookie = setCookie.split(";")[0];
      const passed = response.status >= 200 && response.status < 300;
      steps.push({
        name, request: { method, path, ...(body === undefined ? {} : { body }) },
        response: { status: response.status, body: parsed, ...(Boolean(setCookie) ? { set_cookie: true } : {}) },
        passed
      });
      return { status: response.status, body: parsed, headers: response.headers };
    } catch (error) {
      steps.push({ name, request: { method, path, ...(body === undefined ? {} : { body }) }, passed: false, error: String(error) });
      return { status: 500, body: { error: String(error) }, headers: new Headers() };
    }
  }

  const count = await env.DB.prepare("SELECT COUNT(*) AS count FROM platform_admins").first<{count:number}>();
  if ((count?.count ?? 0) !== 0) {
    return Response.json({
      status: "blocked",
      reason: "first_admin_bootstrap_requires_empty_test_database",
      existing_admin_count: count?.count ?? 0,
      steps
    }, { status: 409 });
  }

  const invite = await call("admin_bootstrap_invite", "POST", "/api/admin/bootstrap-invite", { email });
  const inviteToken = invite.body && typeof invite.body === "object" ? invite.body.invite_token : null;
  if (invite.status !== 200 || typeof inviteToken !== "string") {
    return Response.json({ status: "failed", steps }, { status: 500 });
  }

  const enroll = await call("admin_first_enrollment", "POST", "/api/admin/enroll", {
    email, invite_token: inviteToken, password
  });
  if (enroll.status !== 201) return Response.json({ status: "failed", steps }, { status: 500 });

  const login = await call("admin_login", "POST", "/api/admin/login", { email, password });
  if (login.status !== 200 || !cookie) return Response.json({ status: "failed", steps }, { status: 500 });

  const me = await call("admin_session_check", "GET", "/api/admin/me", undefined, true);
  if (me.status !== 200) return Response.json({ status: "failed", steps }, { status: 500 });

  const created = await call("ad_create", "POST", "/api/admin/ads", {
    title: "SnapDragon self-test campaign",
    message: "Temporary internal test campaign",
    placement: "home",
    target_url: "https://example.com/selftest",
    type: "banner",
    priority: 98765,
    status: "active"
  }, true);
  campaignId = created.body && typeof created.body === "object" ? created.body.id : "";
  if (created.status !== 201 || typeof campaignId !== "string") return Response.json({ status: "failed", steps }, { status: 500 });

  const edited = await call("ad_update", "PATCH", `/api/admin/ads/${campaignId}`, {
    title: "SnapDragon self-test campaign updated",
    message: "Updated by internal test",
    priority: 98766,
    status: "active"
  }, true);
  if (edited.status !== 200) return Response.json({ status: "failed", steps }, { status: 500 });

  const feed = await call("active_ads_feed", "GET", "/api/app/ads");
  const found = Array.isArray(feed.body?.ads) && feed.body.ads.some((ad: any) => ad.id === campaignId && ad.title === "SnapDragon self-test campaign updated");
  steps[steps.length - 1].passed = feed.status === 200 && found;
  if (!steps[steps.length - 1].passed) return Response.json({ status: "failed", steps }, { status: 500 });

  const impression = await call("ad_impression", "POST", `/api/app/ads/${campaignId}/impression`);
  if (impression.status !== 202) return Response.json({ status: "failed", steps }, { status: 500 });

  const click = await call("ad_click", "POST", `/api/app/ads/${campaignId}/click`);
  if (click.status !== 200) return Response.json({ status: "failed", steps }, { status: 500 });

  const archived = await call("ad_archive", "DELETE", `/api/admin/ads/${campaignId}`, undefined, true);
  if (archived.status !== 200) return Response.json({ status: "failed", steps }, { status: 500 });

  const after = await call("active_ads_feed_after_archive", "GET", "/api/app/ads");
  const absent = Array.isArray(after.body?.ads) && !after.body.ads.some((ad: any) => ad.id === campaignId);
  steps[steps.length - 1].passed = after.status === 200 && absent;

  // Disable the temporary test administrator and revoke its test session.
  await env.DB.prepare("UPDATE platform_admins SET status='suspended' WHERE email=?1").bind(email).run();
  if (cookie) {
    const token = cookie.split("=")[1] ?? "";
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token));
    const hash = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join("");
    await env.DB.prepare("UPDATE platform_sessions SET revoked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE token_hash=?1").bind(hash).run();
  }

  // Exercise the customer-facing configuration and legacy update routes too.
  const config = await call("app_config", "GET", "/api/app/config");
  if (config.status !== 200) steps[steps.length - 1].passed = false;

  const release = await call("app_release", "GET", "/api/app/release");
  // 503 with updates_not_configured is the documented safe response when test
  // Worker update metadata has not been configured; the route itself is healthy.

  const legacyUpdate = await call("legacy_app_update", "GET", "/api/app/update");
  // Same expected configuration-dependent response for the legacy route.

  const notifications = await call("app_notifications", "GET", "/api/app/notifications");
  // No notifications handler is currently implemented in the platform router.
  if (notifications.status === 404) steps[steps.length - 1].passed = false;

  const passed = steps.every(step => step.passed);
  return Response.json({
    status: passed ? "passed" : "failed",
    test_mode: "internal_handler_dispatch_fetch_request",
    external_http_used: false,
    admin: { email, disabled_after_test: true },
    campaign_id: campaignId,
    steps,
    summary: { total: steps.length, passed: steps.filter(s => s.passed).length, failed: steps.filter(s => !s.passed).length }
  }, { status: passed ? 200 : 500 });
}
