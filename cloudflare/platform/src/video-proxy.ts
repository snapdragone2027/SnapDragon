import type { Env } from "./index";
import { sha256Hex } from "./auth-crypto";

// The Railway credential is only attached by this Worker; never forward client-supplied credentials.
const VIDEO_ID_RE = /^[A-Za-z0-9_-]{11}$/;
const QUALITY_RE = /^(144|240|360|480|720|1080|1440|2160)p$/;
const RATE_LIMIT = 30;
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

function validVideoId(value: string | null): value is string {
  return !!value && VIDEO_ID_RE.test(value);
}

function isYoutubePageUrl(value: string | null): boolean {
  if (!value) return false;
  try {
    const host = new URL(value).hostname.toLowerCase().replace(/\\.$/, "");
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
  if (range) headers.set("Range", range);
  try {
    return await fetch(`${extractorOrigin}${path}`, {
      method: "GET",
      headers,
      redirect: "manual",
      signal: AbortSignal.timeout(
        path.startsWith("/extract") || path.startsWith("/download-url") ? 120_000 : 600_000
      )
    });
  } catch {
    return json({ error: "extractor_unreachable" }, 502);
  }
}

export async function handleVideoProxy(request: Request, env: Env, url: URL): Promise<Response | null> {
  const route = url.pathname.replace(/\/+$/, "");
  if (!route.startsWith("/api/app/video/")) return null;
  if (request.method !== "GET") return json({ error: "method_not_allowed" }, 405, { Allow: "GET" });

  const limited = await allowRequest(request, env);
  if (limited) return limited;

  const id = url.searchParams.get("id");
  const mediaUrl = url.searchParams.get("url");
  if (!validVideoId(id) && !validMediaUrl(mediaUrl)) {
    return json({ error: "invalid_or_unsupported_media_url" }, 400);
  }
  // The direct relay accepts only a media CDN URL already resolved on-device.
  // Never send a YouTube page URL (or a video ID) to Railway's /download-url.
  if (route === "/api/app/video/download-url" && (validVideoId(id) || isYoutubePageUrl(mediaUrl))) {
    return json({ error: "direct_media_url_required" }, 400);
  }
  // Keep legacy YouTube-ID requests working for the optional /extract fallback.
  const mediaQuery = validVideoId(id)
    ? `url=${encodeURIComponent("https://www.youtube.com/watch?v=" + id)}`
    : `url=${encodeURIComponent(mediaUrl!)}`;
  const mediaKey = validVideoId(id) ? id! : "media";

  if (route === "/api/app/video/extract") {
    const upstream = await callExtractor(`/extract?${mediaQuery}`, env);
    if (!upstream.ok) return upstreamError(upstream.status);
    let payload: unknown;
    try { payload = await upstream.json(); } catch { return json({ error: "invalid_extractor_response" }, 502); }
    if (!payload || typeof payload !== "object" || !Array.isArray((payload as { formats?: unknown }).formats)) {
      return json({ error: "invalid_extractor_response" }, 502);
    }
    const data = payload as {
      title?: unknown;
      thumbnailUrl?: unknown;
      duration?: unknown;
      formats: Array<{ quality?: unknown; [key: string]: unknown }>;
    };
    const formats = data.formats.flatMap((format) => {
      if (typeof format.quality !== "string" || !QUALITY_RE.test(format.quality)) return [];
      return [{
        ...format,
        url: `${url.origin}/api/app/video/download?${mediaQuery}&quality=${encodeURIComponent(format.quality)}`,
        ext: "mp4"
      }];
    });
    if (!formats.length) return json({ error: "no_supported_formats" }, 404);
    return json({
      id: typeof (payload as { id?: unknown }).id === "string" ? (payload as { id: string }).id : mediaKey,
      title: typeof data.title === "string" ? data.title : mediaKey,
      thumbnailUrl: typeof data.thumbnailUrl === "string" ? data.thumbnailUrl : "",
      duration: typeof data.duration === "number" && Number.isFinite(data.duration) ? data.duration : 0,
      formats,
      audio_url: `${url.origin}/api/app/video/audio?${mediaQuery}`
    }, 200, { "Cache-Control": "private, max-age=30" });
  }

  if (route === "/api/app/video/download") {
    const quality = url.searchParams.get("quality") ?? "720p";
    if (!QUALITY_RE.test(quality)) return json({ error: "invalid_quality" }, 400);
    const upstream = await callExtractor(
      `/download?${mediaQuery}&quality=${encodeURIComponent(quality)}`, env, request
    );
    if (!upstream.ok) return upstreamError(upstream.status);
    const headers = new Headers();
    for (const name of ["Content-Type", "Content-Length", "Content-Disposition", "Accept-Ranges", "Content-Range"]) {
      const value = upstream.headers.get(name);
      if (value) headers.set(name, value);
    }
    headers.set("Cache-Control", "private, no-store");
    headers.set("X-Content-Type-Options", "nosniff");
    return new Response(upstream.body, { status: upstream.status, headers });
  }


  if (route === "/api/app/video/download-url") {
    const upstream = await callExtractor(`/download-url?${mediaQuery}`, env, request);
    if (!upstream.ok) return upstreamError(upstream.status);
    const headers = new Headers();
    for (const name of ["Content-Type", "Content-Length", "Content-Disposition", "Accept-Ranges", "Content-Range"]) {
      const value = upstream.headers.get(name);
      if (value) headers.set(name, value);
    }
    headers.set("Cache-Control", "private, no-store");
    headers.set("X-Content-Type-Options", "nosniff");
    return new Response(upstream.body, { status: upstream.status, headers });
  }

  if (route === "/api/app/video/audio") {
    const upstream = await callExtractor(`/audio?${mediaQuery}`, env, request);
    if (!upstream.ok) return upstreamError(upstream.status);
    const headers = new Headers();
    for (const name of ["Content-Type", "Content-Length", "Content-Disposition", "Accept-Ranges", "Content-Range"]) {
      const value = upstream.headers.get(name);
      if (value) headers.set(name, value);
    }
    headers.set("Content-Type", "audio/mpeg");
    headers.set("Cache-Control", "private, no-store");
    headers.set("X-Content-Type-Options", "nosniff");
    return new Response(upstream.body, { status: upstream.status, headers });
  }

  return json({ error: "not_found" }, 404);
}
