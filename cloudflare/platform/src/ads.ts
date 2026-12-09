import type { Env } from "./index";

type Admin = { admin_id: string; email: string };
type CampaignInput = {
  title?: unknown;
  message?: unknown;
  placement?: unknown;
  target_url?: unknown;
  media_url?: unknown;
  media_type?: unknown;
  type?: unknown;
  priority?: unknown;
  status?: unknown;
  starts_at?: unknown;
  ends_at?: unknown;
  advertiser_name?: unknown;
  source_type?: unknown;
  provider_name?: unknown;
  campaign_ref?: unknown;
  width_dp?: unknown;
  height_dp?: unknown;
  close_delay_seconds?: unknown;
};

function json(body: unknown, status = 200): Response {
  return Response.json(body, { status });
}

// Keep legacy Admin labels mapped to the canonical placement IDs requested by the customer APK.
const PLACEMENT_ALIASES: Record<string, string[]> = {
  NATIVE_MYFILE_ALL_PLAY_LIST: ["myfile_all_play_list", "my_files_banner", "play_list"],
  NATIVE_BROWSER_BANNER: ["browser_banner"],
  NATIVE_YOUTUBE_DETAILS_TOP_BANNER: ["youtube_details_top_banner"],
  NATIVE_YOUTUBE_DETAILS_BANNER: ["youtube_details_banner"],
  SEARCH_VIDEO_RESULT: ["search_video_result"],
  START_DOWNLOAD_INTERSTITIAL: ["start_download_interstitial", "download_start"],
  BANNER_VIDEO_INFO: ["banner_video_info"],
  INTERSTITIAL_LAUNCH: ["interstitial_launch", "splash_launch"],
  PHONE_BOOST_INTERSTITIAL: ["phone_boost_interstitial"],
  CLEAN_INTERSTITIAL: ["clean_interstitial"],
  BATTERY_SAVER_INTERSTITIAL: ["battery_saver_interstitial"],
  NATIVE_YOUTUBE_FEEDSTREAM: ["youtube_feedstream"],
  MY_FILE_TASK: ["my_file_task"],
  DOWNLOAD_OUTSIDE_REWARD: ["download_outside_reward"],
  AUDIO_PREVIEW: ["audio_preview"],
  BATCH_DOWNLOAD_REWARD: ["batch_download_reward"],
  HOT_SPLASH: ["hot_splash"]
};

function canonicalPlacement(value: string): string {
  const normalized = value.trim().toLowerCase();
  for (const [canonical, aliases] of Object.entries(PLACEMENT_ALIASES)) {
    if (normalized === canonical.toLowerCase() || aliases.includes(normalized)) return canonical;
  }
  // Keep all non-aliased legacy placement IDs case-insensitive as well.
  return normalized;
}

function placementQueryValues(value: string): string[] {
  const canonical = canonicalPlacement(value);
  const aliases = PLACEMENT_ALIASES[canonical] ?? [];
  return [canonical.toLowerCase(), ...aliases];
}

function validHttpsUrl(value: unknown, optional = false): string | null | undefined {
  if (value === undefined || value === null || value === "") return optional ? null : undefined;
  if (typeof value !== "string" || value.length > 2048) return undefined;
  try {
    const url = new URL(value);
    if (url.protocol !== "https:" || !url.hostname || url.username || url.password) return undefined;
    return url.toString();
  } catch {
    return undefined;
  }
}

function validDate(value: unknown): string | null | undefined {
  if (value === undefined || value === null || value === "") return null;
  if (typeof value !== "string" || value.length > 40 || !Number.isFinite(Date.parse(value))) return undefined;
  return new Date(value).toISOString();
}

async function readBody(request: Request): Promise<CampaignInput | null> {
  const length = request.headers.get("Content-Length");
  if (length && (!/^\d+$/.test(length) || Number(length) > 10000)) return null;
  if (!request.body) return null;
  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > 10000) {
        await reader.cancel();
        return null;
      }
      chunks.push(value);
    }
    const bytes = new Uint8Array(total);
    let offset = 0;
    for (const chunk of chunks) {
      bytes.set(chunk, offset);
      offset += chunk.byteLength;
    }
    const value: unknown = JSON.parse(new TextDecoder().decode(bytes));
    return value && typeof value === "object" && !Array.isArray(value) ? value as CampaignInput : null;
  } catch {
    return null;
  } finally {
    reader.releaseLock();
  }
}

async function currentAdmin(request: Request, env: Env): Promise<Admin | null> {
  // Ad management is restricted to enrolled Android admin devices.
  const authorization = request.headers.get("Authorization") ?? "";
  const token = authorization.startsWith("Bearer ") ? authorization.slice(7).trim() : "";
  // The current Android login flow still issues the established platform_sessions
  // bearer token. Accept it here exactly as admin-auth does, while retaining
  // support for the newer device-bound sd_at_ access tokens.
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
  const tokenHash = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token)));
  return env.DB.prepare(
    `SELECT a.admin_id, a.email
     FROM platform_admin_access_tokens t
     JOIN platform_admin_refresh_sessions s ON s.session_id = t.session_id
     JOIN platform_admins a ON a.admin_id = s.admin_id
     JOIN platform_admin_devices d ON d.device_id = s.device_id
     WHERE t.token_hash = ?1
       AND t.expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
       AND s.revoked_at IS NULL
       AND s.expires_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
       AND d.revoked_at IS NULL AND a.status = 'active'`
  ).bind(tokenHash).first<Admin>();
}

function validateInput(body: CampaignInput, partial: boolean): {
  values?: {
    title: string; message: string | null; placement: string; targetUrl: string | null;
    mediaUrl: string | null; mediaType: string | null; adFormat: string; priority: number; status: string;
    startsAt: string | null; endsAt: string | null;
    advertiserName: string | null; sourceType: string; providerName: string | null; campaignRef: string | null;
    widthDp: number; heightDp: number; closeDelaySeconds: number;
  };
  error?: string;
} {
  const title = body.title;
  if ((!partial || title !== undefined) && (typeof title !== "string" || title.trim().length < 1 || title.trim().length > 160)) return { error: "invalid_title" };
  const message = body.message;
  if (message !== undefined && message !== null && (typeof message !== "string" || message.length > 2000)) return { error: "invalid_message" };
  const rawPlacement = body.placement ?? "home";
  if (typeof rawPlacement !== "string" || !/^[a-z0-9_-]{1,40}$/i.test(rawPlacement)) return { error: "invalid_placement" };
  const placement = canonicalPlacement(rawPlacement);
  const targetUrl = validHttpsUrl(body.target_url, true);
  if (targetUrl === undefined) return { error: "target_url_must_be_https" };
  const mediaUrl = validHttpsUrl(body.media_url, true);
  if (mediaUrl === undefined) return { error: "media_url_must_be_https" };
  const adFormat = body.type ?? "banner";
  if (adFormat !== "banner" && adFormat !== "interstitial" && adFormat !== "native" && adFormat !== "video" && adFormat !== "notice") return { error: "invalid_ad_format" };
  const mediaType = body.media_type ?? (mediaUrl ? (adFormat === "video" ? "video" : "image") : null);
  if (mediaType !== null && mediaType !== "image" && mediaType !== "video") return { error: "invalid_media_type" };
  if (mediaUrl && !mediaType) return { error: "media_type_required" };
  if (!mediaUrl && mediaType) return { error: "media_url_required" };
  const rawPriority = body.priority ?? 0;
  const priority = typeof rawPriority === "number" ? rawPriority : Number(rawPriority);
  if (!Number.isInteger(priority) || priority < -100000 || priority > 100000) return { error: "invalid_priority" };
  const status = body.status ?? "draft";
  if (status !== "draft" && status !== "active" && status !== "paused" && status !== "archived") return { error: "invalid_status" };
  const startsAt = validDate(body.starts_at);
  const endsAt = validDate(body.ends_at);
  if (startsAt === undefined || endsAt === undefined) return { error: "invalid_schedule" };
  if (startsAt && endsAt && Date.parse(endsAt) <= Date.parse(startsAt)) return { error: "invalid_schedule_range" };
  const widthDp = Number(body.width_dp ?? 0);
  const heightDp = Number(body.height_dp ?? 0);
  const closeDelaySeconds = Number(body.close_delay_seconds ?? 0);
  if (!Number.isInteger(widthDp) || widthDp < 0 || widthDp > 2000 || !Number.isInteger(heightDp) || heightDp < 0 || heightDp > 2000 || !Number.isInteger(closeDelaySeconds) || closeDelaySeconds < 0 || closeDelaySeconds > 30) return { error: "invalid_presentation_settings" };
  if ((widthDp === 0) !== (heightDp === 0)) return { error: "custom_size_requires_width_and_height" };
  if (body.type !== "interstitial" && closeDelaySeconds !== 0) return { error: "close_delay_only_for_interstitial" };
  const advertiserName = body.advertiser_name == null || body.advertiser_name === "" ? null :
    (typeof body.advertiser_name === "string" && body.advertiser_name.trim().length <= 160 ? body.advertiser_name.trim() : undefined);
  // All campaigns are first-party SnapDragon inventory. Ignore legacy provider
  // metadata on writes so an old campaign cannot reactivate an external network.
  const sourceType = "first_party";
  const providerName = null;
  const campaignRef = body.campaign_ref == null || body.campaign_ref === "" ? null :
    (typeof body.campaign_ref === "string" && body.campaign_ref.trim().length <= 120 ? body.campaign_ref.trim() : undefined);
  if (advertiserName === undefined || campaignRef === undefined) return { error: "invalid_advertiser_metadata" };
  return {
    values: {
      title: typeof title === "string" ? title.trim() : "",
      message: typeof message === "string" ? message : null,
      placement, targetUrl: targetUrl ?? null, mediaUrl: mediaUrl ?? null,
      mediaType: typeof mediaType === "string" ? mediaType : null,
      adFormat: String(adFormat), priority, status, startsAt: startsAt ?? null, endsAt: endsAt ?? null,
      advertiserName, sourceType: String(sourceType), providerName, campaignRef, widthDp, heightDp, closeDelaySeconds
    }
  };
}

const ACTIVE_WHERE = `status = 'active'
  AND (starts_at IS NULL OR starts_at <= strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
  AND (ends_at IS NULL OR ends_at > strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))`;

export async function handleAds(request: Request, env: Env, pathname: string, adminEnabled = true): Promise<Response | null> {
  if (pathname === "/api/app/ads" && request.method === "GET") {
    const setting = await env.DB.prepare(
      "SELECT setting_value FROM platform_app_settings WHERE setting_key='ads_enabled'"
    ).first<{ setting_value: string }>();
    if (setting?.setting_value === "false") return json({ status: "ok", ads: [] });
    const requestedPlacementValue = new URL(request.url).searchParams.get("placement");
    if (requestedPlacementValue !== null && !/^[a-z0-9_-]{1,40}$/i.test(requestedPlacementValue)) {
      return json({ error: "invalid_placement" }, 400);
    }
    const requestedPlacement = requestedPlacementValue === null ? null : canonicalPlacement(requestedPlacementValue);
    const baseQuery = `SELECT campaign_id AS id, title, message, placement, target_url, media_url, media_type, ad_format AS type, priority, source_type, width_dp, height_dp, close_delay_seconds
       FROM platform_ad_campaigns WHERE ${ACTIVE_WHERE} AND source_type = 'first_party'`;
    const result = requestedPlacement
      ? await env.DB.prepare(
          baseQuery + ` AND LOWER(placement) IN (${placementQueryValues(requestedPlacement).map((_, index) => `?${index + 1}`).join(",")}) ORDER BY priority DESC, created_at ASC LIMIT 100`
        ).bind(...placementQueryValues(requestedPlacement)).all()
      : await env.DB.prepare(baseQuery + " ORDER BY priority DESC, created_at ASC LIMIT 100").all();
    const ads = (result.results ?? []).map((item) => ({
      ...item,
      placement: canonicalPlacement(String(item.placement ?? ""))
    }));
    return json({ status: "ok", ads });
  }

  const eventMatch = pathname.match(/^\/api\/app\/ads\/([A-Za-z0-9-]{1,64})\/(impression|click)$/);
  if (eventMatch && request.method === "POST") {
    const [, campaignId, eventType] = eventMatch;
    const column = eventType === "impression" ? "impressions" : "clicks";
    const result = await env.DB.prepare(
      `UPDATE platform_ad_campaigns SET ${column} = ${column} + 1
       WHERE campaign_id = ?1 AND ${ACTIVE_WHERE}`
    ).bind(campaignId).run();
    if ((result.meta?.changes ?? 0) !== 1) return json({ error: "ad_not_available" }, 404);
    if (eventType === "click") {
      const ad = await env.DB.prepare("SELECT target_url FROM platform_ad_campaigns WHERE campaign_id = ?1")
        .bind(campaignId).first<{ target_url: string | null }>();
      return json({ status: "ok", target_url: ad?.target_url ?? null });
    }
    return json({ status: "ok" }, 202);
  }

  const adminPath = pathname.replace(/^\/api\/ads(?=\/|$)/, "/api/admin/ads");
  if (!adminPath.startsWith("/api/admin/ads") || !adminEnabled) return null;
  const admin = await currentAdmin(request, env);
  if (!admin) return json({ error: "unauthorized" }, 401);

  if (adminPath === "/api/admin/ads" && request.method === "GET") {
    const result = await env.DB.prepare(
      `SELECT campaign_id AS id, title, message, placement, target_url, media_url, media_type, ad_format AS type,
              priority, status, starts_at, ends_at, impressions, clicks, advertiser_name, source_type, provider_name, campaign_ref, width_dp, height_dp, close_delay_seconds, created_at, updated_at
       FROM platform_ad_campaigns ORDER BY priority DESC, created_at DESC LIMIT 500`
    ).all();
    return json({ status: "ok", ads: result.results ?? [] });
  }

  if (adminPath === "/api/admin/ads" && request.method === "POST") {
    const body = await readBody(request);
    if (!body) return json({ error: "invalid_request" }, 400);
    const parsed = validateInput(body, false);
    if (!parsed.values) return json({ error: parsed.error }, 400);
    const v = parsed.values;
    const id = crypto.randomUUID();
    await env.DB.batch([
      env.DB.prepare(
        `INSERT INTO platform_ad_campaigns
         (campaign_id,title,message,placement,target_url,media_url,media_type,ad_format,priority,status,starts_at,ends_at,advertiser_name,source_type,provider_name,campaign_ref,width_dp,height_dp,close_delay_seconds)
         VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12,?13,?14,?15,?16,?17,?18,?19)`
      ).bind(id,v.title,v.message,v.placement,v.targetUrl,v.mediaUrl,v.mediaType,v.adFormat,v.priority,v.status,v.startsAt,v.endsAt,v.advertiserName,v.sourceType,v.providerName,v.campaignRef,v.widthDp,v.heightDp,v.closeDelaySeconds),
      env.DB.prepare(
        "INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) VALUES (?1,?2,'ad.create','ad',?3,'success')"
      ).bind(crypto.randomUUID(),admin.admin_id,id)
    ]);
    return json({ status: "ok", id }, 201);
  }

  const itemMatch = adminPath.match(/^\/api\/admin\/ads\/([A-Za-z0-9-]{1,64})$/);
  if (itemMatch && (request.method === "PATCH" || request.method === "PUT")) {
    const body = await readBody(request);
    if (!body) return json({ error: "invalid_request" }, 400);
    const existing = await env.DB.prepare(
      "SELECT title,message,placement,target_url,media_url,media_type,ad_format AS type,priority,status,starts_at,ends_at,advertiser_name,source_type,provider_name,campaign_ref,width_dp,height_dp,close_delay_seconds FROM platform_ad_campaigns WHERE campaign_id=?1"
    ).bind(itemMatch[1]).first<CampaignInput>();
    if (!existing) return json({ error: "ad_not_found" }, 404);
    const parsed = validateInput({ ...existing, ...body }, false);
    if (!parsed.values) return json({ error: parsed.error }, 400);
    const v = parsed.values;
    await env.DB.batch([
      env.DB.prepare(
        `UPDATE platform_ad_campaigns SET title=?2,message=?3,placement=?4,target_url=?5,
         media_url=?6,media_type=?7,ad_format=?8,priority=?9,status=?10,starts_at=?11,ends_at=?12,
         advertiser_name=?13,source_type=?14,provider_name=?15,campaign_ref=?16,width_dp=?17,height_dp=?18,close_delay_seconds=?19,
         updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE campaign_id=?1`
      ).bind(itemMatch[1],v.title,v.message,v.placement,v.targetUrl,v.mediaUrl,v.mediaType,v.adFormat,v.priority,v.status,v.startsAt,v.endsAt,v.advertiserName,v.sourceType,v.providerName,v.campaignRef,v.widthDp,v.heightDp,v.closeDelaySeconds),
      env.DB.prepare(
        "INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) VALUES (?1,?2,'ad.update','ad',?3,'success')"
      ).bind(crypto.randomUUID(),admin.admin_id,itemMatch[1])
    ]);
    return json({ status: "ok" });
  }

  if (itemMatch && request.method === "DELETE") {
    const existing = await env.DB.prepare(
      "SELECT campaign_id FROM platform_ad_campaigns WHERE campaign_id=?1"
    ).bind(itemMatch[1]).first<{ campaign_id: string }>();
    if (!existing) return json({ error: "ad_not_found" }, 404);
    await env.DB.batch([
      env.DB.prepare("DELETE FROM platform_ad_campaigns WHERE campaign_id=?1").bind(itemMatch[1]),
      env.DB.prepare(
        "INSERT INTO platform_audit_events (event_id,actor_admin_id,action,resource_type,resource_id,outcome) VALUES (?1,?2,'ad.delete','ad',?3,'success')"
      ).bind(crypto.randomUUID(),admin.admin_id,itemMatch[1])
    ]);
    return json({ status: "ok", deleted: true });
  }

  return json({ error: "method_not_allowed" }, 405);
}
