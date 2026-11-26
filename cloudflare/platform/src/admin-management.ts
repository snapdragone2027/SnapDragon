import { sha256Hex } from "./auth-crypto";
import type { Env } from "./index";

type Admin = { admin_id: string; email: string; session_id: string };
const TABLES = {
  users: { table: "platform_app_users", id: "user_id", select: "user_id,email,display_name,status,created_at,updated_at,last_seen_at" },
  devices: { table: "platform_devices", id: "device_id", select: "device_id,user_id,device_label,platform,app_version,status,first_seen_at,last_seen_at" },
  ads: { table: "platform_ad_campaigns", id: "campaign_id", select: "campaign_id,title,message,placement,target_url,status,starts_at,ends_at,created_at,updated_at" },
  notifications: { table: "platform_notifications", id: "notification_id", select: "notification_id,title,body,audience,target_user_id,status,scheduled_at,sent_at,created_at" },
  releases: { table: "platform_app_releases", id: "release_id", select: "release_id,application_id,version_name,version_code,apk_url,sha256,release_notes,status,created_at,published_at" }
} as const;
type Kind = keyof typeof TABLES;

function json(body: unknown, status = 200): Response { return Response.json(body, { status, headers: { "Cache-Control": "no-store" } }); }
async function readBody(request: Request): Promise<Record<string, unknown> | null> {
  const length = Number(request.headers.get("Content-Length") ?? "0");
  if (length > 8192) return null;
  try {
    const value: unknown = await request.json();
    return value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null;
  } catch { return null; }
}
async function authenticate(request: Request, env: Env): Promise<Admin | null> {
  const match = /^Bearer ([A-Za-z0-9_-]{40,64})$/.exec(request.headers.get("Authorization") ?? "");
  if (!match) return null;
  const hash = await sha256Hex(match[1]);
  return await env.DB.prepare(`SELECT a.admin_id,a.email,s.session_id FROM platform_sessions s JOIN platform_admins a ON a.admin_id=s.admin_id WHERE s.token_hash=?1 AND s.revoked_at IS NULL AND s.expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now') AND a.status='active'`)
    .bind(hash).first<Admin>();
}
function validText(value: unknown, min: number, max: number): value is string {
  return typeof value === "string" && value.trim().length >= min && value.trim().length <= max;
}
function audit(env: Env, admin: Admin, action: string, type: string, id: string) {
  return env.DB.prepare("INSERT INTO platform_audit_events(event_id,actor_admin_id,action,resource_type,resource_id,outcome) VALUES(?1,?2,?3,?4,?5,'success')")
    .bind(crypto.randomUUID(), admin.admin_id, action, type, id);
}

export async function handleAdminManagement(request: Request, env: Env, url: URL): Promise<Response | null> {
  const adConfigRoute = url.pathname === "/api/admin/ads/config";
  if (adConfigRoute) {
    const admin = await authenticate(request, env);
    if (!admin) return json({ error: "unauthorized" }, 401);
    if (request.method === "GET") {
      const row = await env.DB.prepare("SELECT config_json,updated_at FROM platform_ad_mediation_config WHERE config_key='default'").first<{config_json:string;updated_at:string}>();
      let config: unknown = null;
      try { config = row ? JSON.parse(row.config_json) : null; } catch { return json({error:"config_unavailable"},503); }
      return json({status:"ok",config,updated_at:row?.updated_at??null});
    }
    if (request.method === "PATCH") {
      const body = await readBody(request);
      if (!body || typeof body.enabled !== "boolean" ||
        !(body.provider === null || (typeof body.provider === "string" && /^[a-z0-9_-]{2,40}$/.test(body.provider))) ||
        !(body.app_id === null || (typeof body.app_id === "string" && body.app_id.length <= 256)) ||
        typeof body.consent_required !== "boolean" ||
        !body.placements || typeof body.placements !== "object" || Array.isArray(body.placements)) {
        return json({error:"invalid_ad_config"},400);
      }
      const entries = Object.entries(body.placements as Record<string,unknown>);
      if (entries.length > 20 || entries.some(([key,value]) =>
        !/^[a-z0-9_-]{2,40}$/.test(key) || typeof value !== "string" || value.length > 256)) {
        return json({error:"invalid_ad_placements"},400);
      }
      if (body.enabled && (!body.provider || !body.app_id || entries.length === 0 || entries.some(([,v]) => !String(v).trim()))) {
        return json({error:"publisher_setup_incomplete"},400);
      }
      const config = {schema_version:1,enabled:body.enabled,provider:body.provider,app_id:body.app_id,placements:body.placements,consent_required:body.consent_required};
      const saved = await env.DB.prepare("UPDATE platform_ad_mediation_config SET config_json=?1,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE config_key='default'")
        .bind(JSON.stringify(config)).run();
      if ((saved.meta?.changes ?? 0) !== 1) return json({error:"config_unavailable"},503);
      await audit(env,admin,"ads.config.update","ads","default");
      return json({status:"ok",config});
    }
    return json({error:"method_not_allowed"},405);
  }
\n  const match = /^\/api\/admin\/(users|devices|ads|notifications|releases)(?:\/([A-Za-z0-9-]+))?$/.exec(url.pathname);
  if (!match) return null;
  const admin = await authenticate(request, env);
  if (!admin) return json({ error: "unauthorized" }, 401);
  const kind = match[1] as Kind;
  const id = match[2];
  const spec = TABLES[kind];

  if (request.method === "GET" && !id) {
    const limitRaw = url.searchParams.get("limit") ?? "50";
    if (!/^\d{1,3}$/.test(limitRaw) || Number(limitRaw) < 1 || Number(limitRaw) > 100) return json({ error: "invalid_limit" }, 400);
    const limit = Number(limitRaw);
    const rows = await env.DB.prepare(`SELECT ${spec.select} FROM ${spec.table} ORDER BY rowid DESC LIMIT ?1`).bind(limit).all();
    return json({ status: "ok", [kind]: rows.results ?? [] });
  }

  if (request.method === "POST" && !id) {
    const body = await readBody(request);
    if (!body) return json({ error: "invalid_request" }, 400);
    const newId = crypto.randomUUID();
    let sql = "";
    let values: (string | number | null)[] = [];
    if (kind === "users") {
      if (!validText(body.display_name,2,80) || (body.email !== undefined && body.email !== null && (!validText(body.email,3,254) || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(body.email))))) return json({error:"invalid_user"},400);
      sql = "INSERT INTO platform_app_users(user_id,email,display_name) VALUES(?1,?2,?3)";
      values = [newId, body.email ? String(body.email).trim().toLowerCase() : null, String(body.display_name).trim()];
    } else if (kind === "devices") {
      if (!validText(body.device_key,16,256) || !validText(body.platform ?? "android",2,24)) return json({error:"invalid_device"},400);
      const keyHash = await sha256Hex(String(body.device_key));
      sql = "INSERT INTO platform_devices(device_id,user_id,device_key_hash,device_label,platform,app_version) VALUES(?1,?2,?3,?4,?5,?6)";
      values = [newId, validText(body.user_id,1,64) ? body.user_id : null, keyHash, validText(body.device_label,1,80) ? body.device_label : null, String(body.platform ?? "android"), validText(body.app_version,1,32) ? body.app_version : null];
    } else if (kind === "ads") {
      if (!validText(body.title,2,120) || !["home","search","player","download"].includes(String(body.placement ?? "home")) || (body.target_url !== undefined && body.target_url !== null && (!validText(body.target_url,10,2048) || !/^https:\/\//.test(body.target_url)))) return json({error:"invalid_campaign"},400);
      sql = "INSERT INTO platform_ad_campaigns(campaign_id,title,message,placement,target_url) VALUES(?1,?2,?3,?4,?5)";
      values = [newId,String(body.title).trim(),validText(body.message,1,1000)?body.message:null,String(body.placement??"home"),validText(body.target_url,10,2048)?body.target_url:null];
    } else if (kind === "notifications") {
      if (!validText(body.title,2,120) || !validText(body.body,2,2000) || !["all","active","specific"].includes(String(body.audience??"all"))) return json({error:"invalid_notification"},400);
      const audience = String(body.audience ?? "all");
      const targetUserId = body.target_user_id;
      if (audience === "specific") {
        if (!validText(targetUserId, 1, 64) || !await env.DB.prepare("SELECT user_id FROM platform_app_users WHERE user_id=?1 AND status='active'").bind(targetUserId).first()) return json({error:"invalid_notification_target"},400);
      } else if (targetUserId !== undefined && targetUserId !== null && targetUserId !== "") return json({error:"unexpected_notification_target"},400);
      sql = "INSERT INTO platform_notifications(notification_id,title,body,audience,target_user_id,scheduled_at,status) VALUES(?1,?2,?3,?4,?5,?6,?7)";
      values = [newId,String(body.title).trim(),String(body.body).trim(),audience,audience === "specific" ? String(targetUserId) : null,validText(body.scheduled_at,10,40)?body.scheduled_at:null,body.scheduled_at?"scheduled":"draft"];
    } else {
      if (!["com.snapdragon.client","com.snapdragon.admin"].includes(String(body.application_id)) || !validText(body.version_name,1,40) || !Number.isSafeInteger(body.version_code) || Number(body.version_code)<=0 || !validText(body.apk_url,10,2048) || !/^https:\/\//.test(String(body.apk_url)) || !validText(body.sha256,64,64) || !/^[a-f0-9]{64}$/i.test(String(body.sha256))) return json({error:"invalid_release"},400);
      sql = "INSERT INTO platform_app_releases(release_id,application_id,version_name,version_code,apk_url,sha256,release_notes) VALUES(?1,?2,?3,?4,?5,?6,?7)";
      values = [newId,String(body.application_id),String(body.version_name),Number(body.version_code),String(body.apk_url),String(body.sha256).toLowerCase(),validText(body.release_notes,0,2000)?body.release_notes:""];
    }
    try {
      await env.DB.batch([env.DB.prepare(sql).bind(...values),audit(env,admin,kind+".create",kind,newId)]);
    } catch { return json({error:"record_conflict"},409); }
    return json({status:"ok",id:newId},201);
  }

  if (request.method === "PATCH" && id) {
    const body = await readBody(request);
    if (!body) return json({error:"invalid_request"},400);
    const status = typeof body.status === "string" ? body.status : "";
    const allowed: Record<Kind,string[]> = {
      users:["active","suspended"], devices:["active","blocked"], ads:["draft","active","paused","archived"],
      notifications:["draft","scheduled","sent","cancelled"], releases:["draft","published","withdrawn"]
    };
    if (!allowed[kind].includes(status)) return json({error:"invalid_status"},400);
    let statusFields = "status=?1";
    if (kind === "users" || kind === "ads") statusFields += ",updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')";
    if (kind === "notifications") statusFields += ",sent_at=CASE WHEN ?1='sent' THEN strftime('%Y-%m-%dT%H:%M:%fZ','now') ELSE sent_at END";
    if (kind === "releases") statusFields += ",published_at=CASE WHEN ?1='published' THEN strftime('%Y-%m-%dT%H:%M:%fZ','now') ELSE published_at END";
    const updated = await env.DB.batch([
      env.DB.prepare("UPDATE " + spec.table + " SET " + statusFields + " WHERE " + spec.id + "=?2").bind(status,id),
      audit(env,admin,kind+".status",kind,id)
    ]);
    if ((updated[0]?.meta?.changes ?? 0) !== 1) return json({error:"not_found"},404);
    return json({status:"ok"});
  }
  return json({error:"method_not_allowed"},405);
}
