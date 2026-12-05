import type { Env } from "./index";

type Admin = { admin_id: string; email: string };
const json = (body: unknown, status = 200) => Response.json(body, { status });

async function currentAdmin(request: Request, env: Env): Promise<Admin | null> {
  const auth = request.headers.get("Authorization") ?? "";
  const token = auth.startsWith("Bearer ") ? auth.slice(7).trim() : "";
  // Keep the Android app's current platform_sessions bearer compatible with
  // the content API, and also accept device-bound sd_at_ tokens.
  if (/^[A-Za-z0-9_-]{40,64}$/.test(token)) {
    const legacyDigest = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token)));
    const legacyHash = Array.from(legacyDigest, (byte) => byte.toString(16).padStart(2, "0")).join("");
    const legacyAdmin = await env.DB.prepare(
      `SELECT a.admin_id, a.email FROM platform_sessions s
       JOIN platform_admins a ON a.admin_id = s.admin_id
       WHERE s.token_hash = ?1 AND s.revoked_at IS NULL
         AND s.expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
         AND a.status = 'active'`
    ).bind(legacyHash).first<Admin>();
    if (legacyAdmin) return legacyAdmin;
  }
  if (!token.startsWith("sd_at_") || token.length > 128) return null;
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token)));
  return env.DB.prepare(
    `SELECT a.admin_id, a.email
     FROM platform_admin_access_tokens t
     JOIN platform_admin_refresh_sessions s ON s.session_id = t.session_id
     JOIN platform_admins a ON a.admin_id = s.admin_id
     JOIN platform_admin_devices d ON d.device_id = s.device_id
     WHERE t.token_hash = ?1
       AND t.expires_at > strftime('%Y-%m-%dT%H:%M:%fZ','now')
       AND s.revoked_at IS NULL
       AND s.expires_at > strftime('%Y-%m-%dT%H:%M:%fZ','now')
       AND d.revoked_at IS NULL
       AND a.status = 'active'`
  ).bind(digest).first<Admin>();
}

async function bodyObject(request: Request): Promise<Record<string, unknown> | null> {
  const len = Number(request.headers.get("Content-Length") ?? "0");
  if (len > 16384) return null;
  try {
    const value: unknown = await request.json();
    return value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null;
  } catch { return null; }
}

async function audit(env: Env, admin: Admin, action: string, resourceType: string, resourceId: string | null) {
  await env.DB.prepare(
    "INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) VALUES (?1,?2,?3,?4,?5,'success')"
  ).bind(crypto.randomUUID(), admin.admin_id, action, resourceType, resourceId).run();
}

const safeText = (v: unknown, max: number) => typeof v === "string" && v.trim().length > 0 && v.trim().length <= max ? v.trim() : null;
const safeHttps = (v: unknown) => {
  if (typeof v !== "string" || v.length > 2048) return null;
  try { const u = new URL(v); return u.protocol === "https:" && !u.username && !u.password ? u.toString() : null; }
  catch { return null; }
};

export async function handleAdminContent(request: Request, env: Env, pathname: string): Promise<Response | null> {
  const isAdminContentRoute =
    pathname === "/api/admin/overview" ||
    pathname === "/api/admin/users" ||
    /^\/api\/admin\/users\/[A-Za-z0-9-]{1,64}$/.test(pathname) ||
    pathname === "/api/admin/notifications" ||
    /^\/api\/admin\/notifications\/[A-Za-z0-9-]{1,64}$/.test(pathname) ||
    pathname === "/api/admin/releases" ||
    /^\/api\/admin\/releases\/[A-Za-z0-9-]{1,64}$/.test(pathname) ||
    pathname === "/api/admin/settings" ||
    pathname === "/api/admin/services" ||
    pathname === "/api/admin/deployments" ||
    pathname === "/api/admin/admins" ||
    pathname === "/api/admin/admin-invites" ||
    /^\/api\/admin\/admins\/[A-Za-z0-9-]{1,64}$/.test(pathname);
  if (!isAdminContentRoute) return null;
  const admin = await currentAdmin(request, env);
  if (!admin) return json({ error: "unauthorized" }, 401);

  if (pathname === "/api/admin/services" && request.method === "GET") {
    const rows = await env.DB.prepare(
      `SELECT service_id, service_name, service_kind, status, repository, public_url
       FROM platform_services ORDER BY service_name COLLATE NOCASE ASC`
    ).all();
    return json({ status: "ok", services: rows.results ?? [] });
  }

  if (pathname === "/api/admin/deployments" && request.method === "GET") {
    const rawLimit = Number(new URL(request.url).searchParams.get("limit") ?? "50");
    const limit = Number.isInteger(rawLimit) ? Math.min(50, Math.max(1, rawLimit)) : 50;
    const rows = await env.DB.prepare(
      `SELECT d.deployment_id, s.service_name, d.status, d.source_revision, d.started_at, d.created_at
       FROM platform_deployments d
       JOIN platform_services s ON s.service_id = d.service_id
       ORDER BY d.created_at DESC LIMIT ?1`
    ).bind(limit).all();
    return json({ status: "ok", deployments: rows.results ?? [] });
  }

  if (pathname === "/api/admin/admins" && request.method === "GET") {
    const rows = await env.DB.prepare(
      "SELECT admin_id,email,status,created_at,last_login_at FROM platform_admins ORDER BY created_at ASC"
    ).all();
    return json({ status: "ok", admins: rows.results ?? [] });
  }

  if (pathname === "/api/admin/admin-invites" && request.method === "POST") {
    const body = await bodyObject(request);
    const email = typeof body?.email === "string" ? body.email.trim().toLowerCase() : "";
    if (email.length < 3 || email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      return json({ error: "invalid_email" }, 400);
    }
    const existing = await env.DB.prepare("SELECT 1 FROM platform_admins WHERE email=?1 COLLATE NOCASE")
      .bind(email).first();
    if (existing) return json({ error: "admin_already_exists" }, 409);
    const raw = new Uint8Array(32);
    crypto.getRandomValues(raw);
    const inviteToken = btoa(String.fromCharCode(...raw)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
    const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(inviteToken)));
    const tokenHash = Array.from(digest, (byte) => byte.toString(16).padStart(2, "0")).join("");
    const inviteId = crypto.randomUUID();
    await env.DB.prepare(
      "INSERT INTO platform_admin_invites (invite_id,token_hash,email,created_by,expires_at) VALUES (?1,?2,?3,?4,strftime('%Y-%m-%dT%H:%M:%fZ','now','+24 hours'))"
    ).bind(inviteId, tokenHash, email, admin.admin_id).run();
    await audit(env, admin, "admin.invite.create", "admin_invite", inviteId);
    return json({ status: "ok", invite_id: inviteId, email, invite_token: inviteToken, expires_in_seconds: 86400 }, 201);
  }

  const adminMatch = pathname.match(/^\/api\/admin\/admins\/([A-Za-z0-9-]{1,64})$/);
  if (adminMatch && request.method === "PATCH") {
    const body = await bodyObject(request);
    if (!body || !["active", "suspended"].includes(String(body.status))) return json({ error: "invalid_admin_status" }, 400);
    const targetId = adminMatch[1];
    if (targetId === admin.admin_id && body.status === "suspended") return json({ error: "cannot_suspend_self" }, 409);
    if (body.status === "suspended") {
      const active = await env.DB.prepare("SELECT COUNT(*) AS n FROM platform_admins WHERE status='active'")
        .first<{ n: number }>();
      if ((active?.n ?? 0) <= 1) return json({ error: "cannot_suspend_last_active_admin" }, 409);
    }
    const result = await env.DB.prepare("UPDATE platform_admins SET status=?1,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE admin_id=?2")
      .bind(body.status, targetId).run();
    if ((result.meta?.changes ?? 0) !== 1) return json({ error: "admin_not_found" }, 404);
    if (body.status === "suspended") {
      await env.DB.prepare("UPDATE platform_sessions SET revoked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE admin_id=?1 AND revoked_at IS NULL")
        .bind(targetId).run();
    }
    await audit(env, admin, "admin.status.update", "admin", targetId);
    return json({ status: "ok" });
  }

  if (pathname === "/api/admin/overview" && request.method === "GET") {
    const [users, activeUsers, ads, activeAds, impressions, clicks, notifications, releases] = await Promise.all([
      env.DB.prepare("SELECT COUNT(*) AS n FROM platform_app_users").first<{n:number}>(),
      env.DB.prepare("SELECT COUNT(*) AS n FROM platform_app_users WHERE status='active'").first<{n:number}>(),
      env.DB.prepare("SELECT COUNT(*) AS n FROM platform_ad_campaigns WHERE status!='archived'").first<{n:number}>(),
      env.DB.prepare("SELECT COUNT(*) AS n FROM platform_ad_campaigns WHERE status='active'").first<{n:number}>(),
      env.DB.prepare("SELECT COALESCE(SUM(impressions),0) AS n FROM platform_ad_campaigns").first<{n:number}>(),
      env.DB.prepare("SELECT COALESCE(SUM(clicks),0) AS n FROM platform_ad_campaigns").first<{n:number}>(),
      env.DB.prepare("SELECT COUNT(*) AS n FROM platform_notifications WHERE status IN ('draft','scheduled','sent')").first<{n:number}>(),
      env.DB.prepare("SELECT COUNT(*) AS n FROM platform_app_releases WHERE status='published'").first<{n:number}>()
    ]);
    return json({ status:"ok", overview:{
      users:users?.n??0, active_users:activeUsers?.n??0, ads:ads?.n??0, active_ads:activeAds?.n??0,
      impressions:impressions?.n??0, clicks:clicks?.n??0, notifications:notifications?.n??0, published_releases:releases?.n??0
    }});
  }

  if (pathname === "/api/admin/users" && request.method === "GET") {
    const rows = await env.DB.prepare(
      "SELECT user_id,email,display_name,status,created_at,last_seen_at FROM platform_app_users ORDER BY created_at DESC LIMIT 500"
    ).all();
    return json({ status:"ok", users:rows.results??[] });
  }
  const userMatch = pathname.match(/^\/api\/admin\/users\/([A-Za-z0-9-]{1,64})$/);
  if (userMatch && request.method === "PATCH") {
    const body = await bodyObject(request);
    if (!body || (body.status !== "active" && body.status !== "suspended")) return json({error:"invalid_user_status"},400);
    const result = await env.DB.prepare(
      "UPDATE platform_app_users SET status=?1,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE user_id=?2"
    ).bind(body.status,userMatch[1]).run();
    if ((result.meta?.changes??0)!==1) return json({error:"user_not_found"},404);
    await audit(env,admin,body.status==="suspended"?"user.suspend":"user.activate","app_user",userMatch[1]);
    return json({status:"ok"});
  }

  if (pathname === "/api/admin/notifications" && request.method === "GET") {
    const rows = await env.DB.prepare(
      "SELECT notification_id,title,body,audience,status,scheduled_at,sent_at,target_user_id,created_at FROM platform_notifications ORDER BY created_at DESC LIMIT 300"
    ).all();
    return json({status:"ok",notifications:rows.results??[]});
  }
  if (pathname === "/api/admin/notifications" && request.method === "POST") {
    const body = await bodyObject(request);
    const title=safeText(body?.title,120), message=safeText(body?.body,4000);
    const audience=body?.audience??"all";
    const target=typeof body?.target_user_id==="string"&&body.target_user_id.length<=64?body.target_user_id:null;
    const scheduledRaw=body?.scheduled_at;
    const scheduled=typeof scheduledRaw==="string"&&Number.isFinite(Date.parse(scheduledRaw))?new Date(scheduledRaw).toISOString():null;
    if(!title||!message||!["all","specific"].includes(String(audience))||(audience==="specific"&&!target)||(scheduledRaw&&!scheduled)) return json({error:"invalid_notification"},400);
    const id=crypto.randomUUID(), status=scheduled&&Date.parse(scheduled)>Date.now()?"scheduled":"sent";
    await env.DB.prepare(
      "INSERT INTO platform_notifications (notification_id,title,body,audience,status,scheduled_at,sent_at,target_user_id) VALUES (?1,?2,?3,?4,?5,?6,?7,?8)"
    ).bind(id,title,message,audience,status,scheduled,status==="sent"?new Date().toISOString():null,target).run();
    await audit(env,admin,"notification.create","notification",id);
    return json({status:"ok",notification_id:id,delivery:"in_app_feed"},201);
  }
  const notificationMatch=pathname.match(/^\/api\/admin\/notifications\/([A-Za-z0-9-]{1,64})$/);
  if(notificationMatch&&request.method==="PATCH"){
    const body=await bodyObject(request);
    if(!body||!["draft","cancelled","sent"].includes(String(body.status))) return json({error:"invalid_notification_status"},400);
    const next=String(body.status);
    const result=await env.DB.prepare(
      "UPDATE platform_notifications SET status=?1,sent_at=CASE WHEN ?1='sent' THEN strftime('%Y-%m-%dT%H:%M:%fZ','now') ELSE sent_at END WHERE notification_id=?2"
    ).bind(next,notificationMatch[1]).run();
    if((result.meta?.changes??0)!==1)return json({error:"notification_not_found"},404);
    await audit(env,admin,"notification.update","notification",notificationMatch[1]);
    return json({status:"ok"});
  }
  if(notificationMatch&&request.method==="DELETE"){
    const result=await env.DB.prepare(
      "DELETE FROM platform_notifications WHERE notification_id=?1"
    ).bind(notificationMatch[1]).run();
    if((result.meta?.changes??0)!==1)return json({error:"notification_not_found"},404);
    await audit(env,admin,"notification.delete","notification",notificationMatch[1]);
    return json({status:"ok",deleted:true});
  }

  if(pathname==="/api/admin/releases"&&request.method==="GET"){
    const rows=await env.DB.prepare(
      "SELECT release_id,application_id,version_name,version_code,apk_url,sha256,release_notes,status,created_at,published_at FROM platform_app_releases ORDER BY created_at DESC LIMIT 200"
    ).all();
    return json({status:"ok",releases:rows.results??[]});
  }
  if(pathname==="/api/admin/releases"&&request.method==="POST"){
    const body=await bodyObject(request);
    const app=body?.application_id;
    const version=safeText(body?.version_name,40);
    const apk=safeHttps(body?.apk_url);
    const sha=typeof body?.sha256==="string"?body.sha256.trim().toLowerCase():"";
    const code=Number(body?.version_code);
    const notes=typeof body?.release_notes==="string"?body.release_notes.slice(0,4000):"";
    if(!["com.snapdragon.customer","com.snapdragon.admin"].includes(String(app))||!version||!apk||!/^([a-f0-9]{64})$/.test(sha)||!Number.isSafeInteger(code)||code<1) return json({error:"invalid_release"},400);
    const id=crypto.randomUUID();
    try{
      await env.DB.prepare(
        "INSERT INTO platform_app_releases (release_id,application_id,version_name,version_code,apk_url,sha256,release_notes,status) VALUES (?1,?2,?3,?4,?5,?6,?7,'draft')"
      ).bind(id,app,version,code,apk,sha,notes).run();
    }catch{return json({error:"release_conflict"},409);}
    await audit(env,admin,"release.create","app_release",id);
    return json({status:"ok",release_id:id},201);
  }
  const releaseMatch=pathname.match(/^\/api\/admin\/releases\/([A-Za-z0-9-]{1,64})$/);
  if(releaseMatch&&request.method==="PATCH"){
    const body=await bodyObject(request);
    if(!body||!["draft","published","withdrawn"].includes(String(body.status)))return json({error:"invalid_release_status"},400);
    const status=String(body.status);
    const result=await env.DB.prepare(
      "UPDATE platform_app_releases SET status=?1,published_at=CASE WHEN ?1='published' THEN strftime('%Y-%m-%dT%H:%M:%fZ','now') ELSE published_at END WHERE release_id=?2"
    ).bind(status,releaseMatch[1]).run();
    if((result.meta?.changes??0)!==1)return json({error:"release_not_found"},404);
    await audit(env,admin,"release.update","app_release",releaseMatch[1]);
    return json({status:"ok"});
  }

  if(pathname==="/api/admin/settings"&&request.method==="GET"){
    const rows=await env.DB.prepare("SELECT setting_key,setting_value,updated_at FROM platform_app_settings ORDER BY setting_key").all();
    const settings:Record<string,string>={};
    for(const row of rows.results??[])settings[String(row.setting_key)]=String(row.setting_value);
    return json({status:"ok",settings});
  }
  if(pathname==="/api/admin/settings"&&request.method==="PUT"){
    const body=await bodyObject(request);
    const allowed=new Set(["maintenance_mode","maintenance_message","ads_enabled","allow_registration","force_update"]);
    if(!body||Object.keys(body).length===0||Object.keys(body).some(k=>!allowed.has(k)))return json({error:"invalid_settings"},400);
    const statements: D1PreparedStatement[] = [];
    for(const [key,value] of Object.entries(body)){
      if(["maintenance_mode","ads_enabled","allow_registration","force_update"].includes(key)&&typeof value!=="boolean")return json({error:"invalid_setting_value",key},400);
      if(key==="maintenance_message"&&(typeof value!=="string"||value.length>500))return json({error:"invalid_setting_value",key},400);
      statements.push(env.DB.prepare(
        "INSERT INTO platform_app_settings (setting_key,setting_value,updated_by,updated_at) VALUES (?1,?2,?3,strftime('%Y-%m-%dT%H:%M:%fZ','now')) ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value,updated_by=excluded.updated_by,updated_at=excluded.updated_at"
      ).bind(key,typeof value==="boolean"?(value?"true":"false"):String(value),admin.admin_id));
    }
    await env.DB.batch(statements);
    await audit(env,admin,"settings.update","app_settings","global");
    return json({status:"ok"});
  }

  return null;
}
