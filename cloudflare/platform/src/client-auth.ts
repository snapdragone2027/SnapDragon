import { createOpaqueToken, sha256Hex } from "./auth-crypto";
import type { Env } from "./index";

type ClientUser = { user_id: string; email: string; display_name: string; status: string };
const SESSION_DAYS = 30;
const MAX_BODY = 4096;

function json(body: unknown, status = 200): Response {
  return Response.json(body, { status, headers: { "Cache-Control": "no-store" } });
}
async function bodyOf(request: Request): Promise<Record<string, unknown> | null> {
  const length = Number(request.headers.get("Content-Length") ?? "0");
  if (length > MAX_BODY) return null;
  try {
    const value: unknown = await request.json();
    return value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null;
  } catch { return null; }
}
function validEmail(value: unknown): value is string {
  return typeof value === "string" && value.length <= 254 && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim());
}
async function codeHash(challengeId: string, code: string, env: Env): Promise<string> {
  if (!env.BOOTSTRAP_SECRET || env.BOOTSTRAP_SECRET.length < 32) throw new Error("client_auth_key_unavailable");
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(env.BOOTSTRAP_SECRET), {name:"HMAC",hash:"SHA-256"}, false, ["sign"]);
  const bytes = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode("snapdragon-client-email-code:" + challengeId + ":" + code));
  return Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2,"0")).join("");
}
function equal(a: string,b: string): boolean {
  let d=a.length^b.length; for(let i=0;i<Math.max(a.length,b.length);i++) d|=(a.charCodeAt(i)||0)^(b.charCodeAt(i)||0); return d===0;
}
async function clientFromRequest(request: Request, env: Env): Promise<ClientUser | null> {
  const match=/^Bearer ([A-Za-z0-9_-]{40,64})$/.exec(request.headers.get("Authorization")??"");
  if(!match) return null;
  const row=await env.DB.prepare(`SELECT u.user_id,u.email,u.display_name,u.status
    FROM platform_client_sessions s JOIN platform_app_users u ON u.user_id=s.user_id
    WHERE s.token_hash=?1 AND s.revoked_at IS NULL AND s.expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now') AND u.status='active'`)
    .bind(await sha256Hex(match[1])).first<ClientUser>();
  return row??null;
}
export async function handleClientAuth(request: Request, env: Env, url: URL): Promise<Response | null> {
  if(url.pathname==="/api/client/auth/request-code" && request.method==="POST") {
    if(!env.RESEND_API_KEY || !env.RESEND_FROM || !env.BOOTSTRAP_SECRET) return json({error:"email_auth_unavailable"},503);
    const body=await bodyOf(request);
    if(!body || !validEmail(body.email) || (body.display_name!==undefined && (typeof body.display_name!=="string" || body.display_name.trim().length>80))) return json({error:"invalid_request"},400);
    const email=String(body.email).trim().toLowerCase();
    const name=typeof body.display_name==="string" && body.display_name.trim() ? body.display_name.trim() : null;
    const recent=await env.DB.prepare("SELECT challenge_id FROM platform_client_auth_challenges WHERE email=?1 AND consumed_at IS NULL AND created_at>strftime('%Y-%m-%dT%H:%M:%fZ','now','-60 seconds') LIMIT 1").bind(email).first();
    if(!recent) {
      const id=crypto.randomUUID();
      const random=crypto.getRandomValues(new Uint32Array(1))[0];
      const code=String(random%1000000).padStart(6,"0");
      const digest=await codeHash(id,code,env);
      const ip=request.headers.get("CF-Connecting-IP")??"unknown";
      const ipHash=await sha256Hex("snapdragon-client-ip:"+ip);
      await env.DB.batch([
        env.DB.prepare("UPDATE platform_client_auth_challenges SET consumed_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE email=?1 AND consumed_at IS NULL").bind(email),
        env.DB.prepare("INSERT INTO platform_client_auth_challenges(challenge_id,email,display_name,code_hash,ip_hash,expires_at) VALUES(?1,?2,?3,?4,?5,strftime('%Y-%m-%dT%H:%M:%fZ','now','+10 minutes'))").bind(id,email,name,digest,ipHash)
      ]);
      try {
        const sent=await fetch("https://api.resend.com/emails",{method:"POST",headers:{"Authorization":"Bearer "+env.RESEND_API_KEY,"Content-Type":"application/json"},body:JSON.stringify({
          from:env.RESEND_FROM,to:[email],subject:"SnapDragon — رمز تسجيل الدخول",
          text:"رمز تسجيل الدخول إلى SnapDragon: "+code+"\nالرمز صالح لمدة 10 دقائق ويستخدم مرة واحدة. لا تشاركه مع أي شخص.",
          html:`<div dir="rtl" style="font-family:Arial,sans-serif"><h2>تسجيل الدخول إلى SnapDragon</h2><p>رمز التحقق:</p><p style="font-size:30px;font-weight:bold;letter-spacing:6px">${code}</p><p>صالح لمدة 10 دقائق ويستخدم مرة واحدة.</p></div>`
        })});
        if(!sent.ok) throw new Error("email_delivery_failed");
      } catch {
        await env.DB.prepare("UPDATE platform_client_auth_challenges SET consumed_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE challenge_id=?1").bind(id).run();
        return json({error:"email_delivery_failed"},503);
      }
    }
    return json({status:"ok",message:"إذا كان البريد صالحاً فسيصلك رمز تحقق خلال لحظات.",expires_in_seconds:600});
  }
  if(url.pathname==="/api/client/auth/verify-code" && request.method==="POST") {
    const body=await bodyOf(request);
    if(!body || !validEmail(body.email) || typeof body.code!=="string" || !/^\d{6}$/.test(body.code)) return json({error:"invalid_request"},400);
    const email=String(body.email).trim().toLowerCase();
    const challenge=await env.DB.prepare("SELECT challenge_id,display_name,code_hash,attempts FROM platform_client_auth_challenges WHERE email=?1 AND consumed_at IS NULL AND expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now') ORDER BY created_at DESC LIMIT 1").bind(email).first<{challenge_id:string;display_name:string|null;code_hash:string;attempts:number}>();
    if(!challenge || challenge.attempts>=5) return json({error:"code_invalid_or_expired"},400);
    const digest=await codeHash(challenge.challenge_id,body.code,env);
    if(!equal(digest,challenge.code_hash)) {
      await env.DB.prepare("UPDATE platform_client_auth_challenges SET attempts=attempts+1,consumed_at=CASE WHEN attempts+1>=5 THEN strftime('%Y-%m-%dT%H:%M:%fZ','now') ELSE consumed_at END WHERE challenge_id=?1").bind(challenge.challenge_id).run();
      return json({error:"code_invalid_or_expired"},400);
    }
    const existing=await env.DB.prepare("SELECT user_id,email,display_name,status FROM platform_app_users WHERE email=?1").bind(email).first<ClientUser>();
    if(existing?.status==="suspended") return json({error:"account_unavailable"},403);
    const userId=existing?.user_id??crypto.randomUUID();
    const displayName=existing?.display_name??(challenge.display_name||email.split("@")[0].slice(0,80));
    const token=createOpaqueToken();
    const sessionId=crypto.randomUUID();
    await env.DB.batch([
      env.DB.prepare("UPDATE platform_client_auth_challenges SET consumed_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE challenge_id=?1 AND consumed_at IS NULL").bind(challenge.challenge_id),
      env.DB.prepare("INSERT INTO platform_app_users(user_id,email,display_name) VALUES(?1,?2,?3) ON CONFLICT(email) DO UPDATE SET updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now'),last_seen_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')").bind(userId,email,displayName),
      env.DB.prepare("INSERT INTO platform_client_sessions(session_id,user_id,token_hash,expires_at) VALUES(?1,?2,?3,strftime('%Y-%m-%dT%H:%M:%fZ','now','+30 days'))").bind(sessionId,userId,await sha256Hex(token))
    ]);
    return json({status:"ok",access_token:token,token_type:"Bearer",expires_in:SESSION_DAYS*86400,user:{user_id:userId,email,display_name:displayName}});
  }
  if(url.pathname==="/api/client/auth/me" && request.method==="GET") {
    const user=await clientFromRequest(request,env);
    return user?json({status:"ok",user}):json({error:"unauthorized"},401);
  }
  if(url.pathname==="/api/client/auth/logout" && request.method==="POST") {
    const match=/^Bearer ([A-Za-z0-9_-]{40,64})$/.exec(request.headers.get("Authorization")??"");
    if(match) await env.DB.prepare("UPDATE platform_client_sessions SET revoked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE token_hash=?1 AND revoked_at IS NULL").bind(await sha256Hex(match[1])).run();
    return json({status:"ok"});
  }
  return null;
}
export async function requireClient(request:Request,env:Env) { return clientFromRequest(request,env); }
