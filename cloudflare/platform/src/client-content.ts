import { sha256Hex } from "./auth-crypto";
import type { Env } from "./index";
import { requireClient } from "./client-auth";

function json(body: unknown,status=200){return Response.json(body,{status,headers:{"Cache-Control":"no-store"}});}
async function bodyOf(request:Request):Promise<Record<string,unknown>|null>{
  const length=Number(request.headers.get("Content-Length")??"0"); if(length>4096)return null;
  try{const value:unknown=await request.json();return value&&typeof value==="object"&&!Array.isArray(value)?value as Record<string,unknown>:null;}catch{return null;}
}
export async function handleClientContent(request:Request,env:Env,url:URL):Promise<Response|null>{
  if(url.pathname==="/api/client/devices/register"&&request.method==="POST"){
    const user=await requireClient(request,env); if(!user)return json({error:"unauthorized"},401);
    const body=await bodyOf(request);
    if(!body||typeof body.device_key!=="string"||body.device_key.length<32||body.device_key.length>256||
      (body.device_label!==undefined&&(typeof body.device_label!=="string"||body.device_label.length>80))||
      (body.app_version!==undefined&&(typeof body.app_version!=="string"||body.app_version.length>32)))return json({error:"invalid_device"},400);
    const keyHash=await sha256Hex(body.device_key);
    const existing=await env.DB.prepare("SELECT device_id,user_id,status FROM platform_devices WHERE device_key_hash=?1").bind(keyHash).first<{device_id:string;user_id:string|null;status:string}>();
    if(existing&&(existing.status!=="active"||(existing.user_id&&existing.user_id!==user.user_id)))return json({error:"device_unavailable"},409);
    const deviceId=existing?.device_id??crypto.randomUUID();
    if(existing){
      await env.DB.prepare("UPDATE platform_devices SET user_id=?1,device_label=?2,platform='android',app_version=?3,last_seen_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE device_id=?4 AND status='active'")
        .bind(user.user_id,typeof body.device_label==="string"?body.device_label:null,typeof body.app_version==="string"?body.app_version:null,deviceId).run();
    }else{
      await env.DB.prepare("INSERT INTO platform_devices(device_id,user_id,device_key_hash,device_label,platform,app_version) VALUES(?1,?2,?3,?4,'android',?5)")
        .bind(deviceId,user.user_id,keyHash,typeof body.device_label==="string"?body.device_label:null,typeof body.app_version==="string"?body.app_version:null).run();
    }
    return json({status:"ok",device_id:deviceId});
  }
  if(url.pathname==="/api/client/ads/config"&&request.method==="GET"){
    const user=await requireClient(request,env);if(!user)return json({error:"unauthorized"},401);
    const row=await env.DB.prepare("SELECT config_json,updated_at FROM platform_ad_mediation_config WHERE config_key='default'").first<{config_json:string;updated_at:string}>();
    let config:Record<string,unknown>={schema_version:1,enabled:false,provider:null,app_id:null,placements:{},consent_required:true};
    try { if(row) config=JSON.parse(row.config_json) as Record<string,unknown>; } catch { return json({error:"ad_config_unavailable"},503); }
    return json({status:"ok",config,updated_at:row?.updated_at??null});
  }
  if(url.pathname==="/api/client/feed"&&request.method==="GET"){
    const user=await requireClient(request,env);if(!user)return json({error:"unauthorized"},401);
    const [ads,notifications,release]=await Promise.all([
      env.DB.prepare("SELECT campaign_id,title,message,placement,target_url,starts_at,ends_at FROM platform_ad_campaigns WHERE status='active' AND (starts_at IS NULL OR starts_at<=strftime('%Y-%m-%dT%H:%M:%fZ','now')) AND (ends_at IS NULL OR ends_at>strftime('%Y-%m-%dT%H:%M:%fZ','now')) ORDER BY created_at DESC LIMIT 50").all(),
      env.DB.prepare("SELECT n.notification_id,n.title,n.body,n.created_at,CASE WHEN r.notification_id IS NULL THEN 0 ELSE 1 END AS is_read FROM platform_notifications n LEFT JOIN platform_notification_reads r ON r.notification_id=n.notification_id AND r.user_id=?1 WHERE n.status='sent' AND (n.target_user_id IS NULL OR n.target_user_id=?1) AND (n.audience IN ('all','active') OR n.target_user_id=?1) ORDER BY n.sent_at DESC,n.created_at DESC LIMIT 50").bind(user.user_id).all(),
      env.DB.prepare("SELECT version_name,version_code,apk_url,sha256,release_notes,published_at FROM platform_app_releases WHERE application_id='com.snapdragon.client' AND status='published' ORDER BY version_code DESC LIMIT 1").first()
    ]);
    return json({status:"ok",ads:ads.results??[],notifications:notifications.results??[],latest_release:release??null});
  }
  const readMatch=/^\/api\/client\/notifications\/([A-Za-z0-9-]+)\/read$/.exec(url.pathname);
  if(readMatch&&request.method==="POST"){
    const user=await requireClient(request,env);if(!user)return json({error:"unauthorized"},401);
    const result=await env.DB.prepare("INSERT OR IGNORE INTO platform_notification_reads(notification_id,user_id) SELECT notification_id,?1 FROM platform_notifications WHERE notification_id=?2 AND status='sent' AND (target_user_id IS NULL OR target_user_id=?1)")
      .bind(user.user_id,readMatch[1]).run();
    if((result.meta?.changes??0)!==1)return json({error:"not_found"},404);
    return json({status:"ok"});
  }
  return null;
}
