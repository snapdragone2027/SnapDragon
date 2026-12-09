import type { Env } from "./index";
import { sha256Hex } from "./auth-crypto";

// The Railway credential is only attached by this Worker; never forward client-supplied credentials.
const RATE_LIMIT = 120;
const RATE_WINDOW_SECONDS = 60;

function json(body: unknown, status = 200, headers?: HeadersInit): Response {
  return Response.json(body, { status, headers });
}

async function allowRequest(request: Request, env: Env): Promise<Response | null> {
  const ip = request.headers.get("CF-Connecting-IP");
  if (!ip) return json({ error: "client_identity_unavailable" }, 503);
  const key = await sha256Hex(`video:${ip}`);
  await env.DB.prepare(
    `INSERT INTO platform_login_throttles (throttle_key,failure_count,window_started_at,blocked_until)
     VALUES (?1,1,strftime('%Y-%m-%dT%H:%M:%fZ','now'),NULL)
     ON CONFLICT(throttle_key) DO UPDATE SET
       failure_count = CASE
         WHEN window_started_at <= strftime('%Y-%m-%dT%H:%M:%fZ','now','-1 minute') THEN 1
         ELSE failure_count + 1 END,
       window_started_at = CASE
         WHEN window_started_at <= strftime('%Y-%m-%dT%H:%M:%fZ','now','-1 minute')
           THEN strftime('%Y-%m-%dT%H:%M:%fZ','now') ELSE window_started_at END,
       blocked_until = CASE
         WHEN window_started_at <= strftime('%Y-%m-%dT%H:%M:%fZ','now','-1 minute') THEN NULL
         WHEN failure_count + 1 >= ${RATE_LIMIT}
           THEN strftime('%Y-%m-%dT%H:%M:%fZ','now','+1 minute')
         ELSE blocked_until END,
       updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now')`
  ).bind(key).run();
  const row = await env.DB.prepare(
    "SELECT failure_count,blocked_until FROM platform_login_throttles WHERE throttle_key=?1"
  ).bind(key).first<{ failure_count: number; blocked_until: string | null }>();
  if (row?.blocked_until && Date.parse(row.blocked_until) > Date.now()) {
    return json({ error: "rate_limited", retry_after_seconds: RATE_WINDOW_SECONDS }, 429, {
      "Retry-After": String(RATE_WINDOW_SECONDS)
    });
  }
  return null;
}

function isYoutubePageUrl(value: string | null): value is string {
  if (!value) return false;
  try {
    const host = new URL(value).hostname.toLowerCase().replace(/\.$/, "");
    return host === "youtube.com" || host.endsWith(".youtube.com")
      || host === "youtu.be" || host.endsWith(".youtu.be")
      || host === "youtube-nocookie.com" || host.endsWith(".youtube-nocookie.com");
  } catch { return false; }
}

function validMediaUrl(value: string | null): value is string {
  if (!value || value.length > 4096) return false;
  try {
    const parsed = new URL(value);
    const host = parsed.hostname.toLowerCase().replace(/\.$/, "");
    if (parsed.protocol !== "https:" || parsed.username || parsed.password
        || (parsed.port && parsed.port !== "443") || parsed.hash) return false;
    if (host === "localhost" || host.endsWith(".localhost") || host.endsWith(".local")
        || host.endsWith(".internal") || /^\d{1,3}(\.\d{1,3}){3}$/.test(host)
        || host.startsWith("[")) return false;
    // YouTube player/API endpoints carry protocol/session context and must stay on-device.
    if (host === "youtubei.googleapis.com" || host.endsWith(".youtubei.googleapis.com")
        || host === "youtube.googleapis.com" || host.endsWith(".youtube.googleapis.com")) return false;
    // Googlevideo URLs may be signed for the extracting device's source IP.
    // They must stay on-device; Railway is only a relay for generic public media.
    if (host === "googlevideo.com" || host.endsWith(".googlevideo.com") || parsed.searchParams.has("ip")) return false;
    return host.includes(".") && !host.startsWith(".") && !host.endsWith(".");
  } catch { return false; }
}

function upstreamError(status: number): Response {
  if (status === 400) return json({ error: "direct_media_url_required" }, 400);
  if (status === 401 || status === 403) return json({ error: "extractor_auth_failed" }, 502);
  if (status === 404) return json({ error: "video_not_found_or_no_formats" }, 404);
  if (status === 422) return json({ error: "video_unavailable" }, 422);
  if (status === 429) return json({ error: "extractor_busy" }, 503, { "Retry-After": "30" });
  if (status === 504) return json({ error: "extraction_timeout" }, 504);
  return json({ error: "extractor_unavailable" }, 502);
}

async function callExtractor(path: string, env: Env, request?: Request): Promise<Response> {
  if (!env.EXTRACTOR_API_KEY) return json({ error: "extractor_not_configured" }, 503);
  let extractorOrigin = env.EXTRACTOR_URL?.trim() ?? "";
  while (extractorOrigin.endsWith("/")) extractorOrigin = extractorOrigin.slice(0, -1);
  if (extractorOrigin !== "https://video-extractor-2027-production.up.railway.app") {
    return json({ error: "extractor_url_not_configured" }, 503);
  }
  const headers = new Headers({ "X-API-Key": env.EXTRACTOR_API_KEY });
  const range = request?.headers.get("Range");
  const ifRange = request?.headers.get("If-Range");
  if (range) headers.set("Range", range);
  // Preserve the validator paired with Range so a resumed transfer cannot
  // append bytes from a different upstream representation.
  if (ifRange) headers.set("If-Range", ifRange);
  try {
    const isMediaStream = path.startsWith("/download?") || path.startsWith("/audio?") || path.startsWith("/download-url?");
    return await fetch(`${extractorOrigin}${path}`, {
      method: "GET",
      headers,
      redirect: "manual",
      // Metadata calls are bounded; media streams live as long as the client remains connected.
      ...(isMediaStream ? {} : { signal: AbortSignal.timeout(120_000) })
    });
  } catch {
    return json({ error: "extractor_unreachable" }, 502);
  }
}

function mediaResponse(upstream: Response): Response {
  const headers = new Headers();
  for (const name of [
    "Content-Type", "Content-Length", "Content-Disposition", "Accept-Ranges",
    "Content-Range", "ETag", "Last-Modified"
  ]) {
    const value = upstream.headers.get(name);
    if (value) headers.set(name, value);
  }
  headers.set("Cache-Control", "private, no-store");
  headers.set("X-Content-Type-Options", "nosniff");
  return new Response(upstream.body, { status: upstream.status, headers });
}

export async function handleVideoProxy(request: Request, env: Env, url: URL): Promise<Response | null> {
  const route = url.pathname.replace(/\/+$/, "");
  if (!route.startsWith("/api/app/video/")) return null;
  if (request.method !== "GET") return json({ error: "method_not_allowed" }, 405, { Allow: "GET" });

  const limited = await allowRequest(request, env);
  if (limited) return limited;

  if (route === "/api/app/video/extract") {
    const pageUrl = url.searchParams.get("url");
    if (!isYoutubePageUrl(pageUrl)) return json({ error: "youtube_page_url_required" }, 400);
    const upstream = await callExtractor(`/extract?url=${encodeURIComponent(pageUrl)}`, env);
    if (!upstream.ok) return upstreamError(upstream.status);
    let payload: Record<string, unknown>;
    try {
      payload = await upstream.json() as Record<string, unknown>;
    } catch {
      return json({ error: "extractor_invalid_response" }, 502);
    }
    const formats = Array.isArray(payload.formats) ? payload.formats : [];
    const rewritten = formats.flatMap((entry) => {
      if (!entry || typeof entry !== "object") return [];
      const format = entry as Record<string, unknown>;
      const quality = typeof format.quality === "string" ? format.quality : "";
      if (!/^(144|240|360|480|720|1080|1440|2160)p$/.test(quality)) return [];
      return [{
        ...format,
        url: `${url.origin}/api/app/video/download?url=${encodeURIComponent(pageUrl)}&quality=${encodeURIComponent(quality)}`,
      }];
    });
    if (rewritten.length === 0) return json({ error: "no_supported_video_formats" }, 422);
    payload.formats = rewritten;
    payload.audio_url = `${url.origin}/api/app/video/audio?url=${encodeURIComponent(pageUrl)}`;
    return json(payload);
  }

  if (route === "/api/app/video/download" || route === "/api/app/video/audio") {
    const pageUrl = url.searchParams.get("url");
    if (!isYoutubePageUrl(pageUrl)) return json({ error: "youtube_page_url_required" }, 400);
    let path: string;
    if (route === "/api/app/video/download") {
      const quality = url.searchParams.get("quality") ?? "720p";
      if (!/^(144|240|360|480|720|1080|1440|2160)p$/.test(quality)) {
        return json({ error: "unsupported_quality" }, 400);
      }
      path = `/download?url=${encodeURIComponent(pageUrl)}&quality=${encodeURIComponent(quality)}`;
    } else {
      path = `/audio?url=${encodeURIComponent(pageUrl)}`;
    }
    const upstream = await callExtractor(path, env, request);
    // 416 is a meaningful range response: preserve its status and
    // Content-Range: bytes */length so the client can reconcile its partial file.
    if (!upstream.ok && upstream.status !== 416) return upstreamError(upstream.status);
    return mediaResponse(upstream);
  }

  if (route !== "/api/app/video/download-url") {
    return json({ error: "route_not_found" }, 404);
  }

  const mediaUrl = url.searchParams.get("url");
  if (!validMediaUrl(mediaUrl) || isYoutubePageUrl(mediaUrl)) {
    return json({ error: "direct_media_url_required" }, 400);
  }

  const upstream = await callExtractor(`/download-url?url=${encodeURIComponent(mediaUrl)}`, env, request);
  // If the optional relay is unavailable, preserve the original direct-media
  // path. A 307 keeps GET semantics and lets the Android downloader continue
  // with the same Range/If-Range request against the media origin.
  if (upstream.status === 502 || upstream.status === 503 || upstream.status === 504) {
    return new Response(null, {
      status: 307,
      headers: {
        Location: mediaUrl,
        "Cache-Control": "private, no-store",
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff"
      }
    });
  }
  // Do not collapse HTTP 416 into a generic 502; it is part of resumable
  // download negotiation and carries the authoritative remote length.
  if (!upstream.ok && upstream.status !== 416) return upstreamError(upstream.status);
  return mediaResponse(upstream);
}
