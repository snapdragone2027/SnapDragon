export interface Env {
  ASSETS: Fetcher;
}

interface ReleaseManifest {
  version: string;
  versionCode: number;
  md5: string;
  size: number;
  parts: string[];
  changelog: string;
}

const NO_STORE = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" };

async function loadRelease(env: Env, requestUrl: URL): Promise<ReleaseManifest | null> {
  const response = await env.ASSETS.fetch(new Request(new URL("/release.json", requestUrl)));
  if (!response.ok) return null;

  const value = await response.json() as Partial<ReleaseManifest>;
  if (
    typeof value.version !== "string" ||
    !/^\d+\.\d+\.\d+\.\d+$/.test(value.version) ||
    !Number.isSafeInteger(value.versionCode) ||
    typeof value.md5 !== "string" ||
    !/^[a-f0-9]{32}$/i.test(value.md5) ||
    !Number.isSafeInteger(value.size) ||
    !Array.isArray(value.parts) ||
    value.parts.length < 1 ||
    !value.parts.every((part) => typeof part === "string" && /^snapdragon\.apk\.part\d{3}$/.test(part))
  ) return null;

  return {
    version: value.version,
    versionCode: value.versionCode,
    md5: value.md5,
    size: value.size,
    parts: value.parts,
    changelog: typeof value.changelog === "string" ? value.changelog : "SnapDragon update"
  };
}

function streamApk(env: Env, requestUrl: URL, parts: string[]): ReadableStream<Uint8Array> {
  let partIndex = 0;
  let reader: ReadableStreamDefaultReader<Uint8Array> | null = null;

  return new ReadableStream<Uint8Array>({
    async pull(controller) {
      try {
        while (true) {
          if (reader === null) {
            if (partIndex >= parts.length) {
              controller.close();
              return;
            }
            const partName = parts[partIndex++];
            const partResponse = await env.ASSETS.fetch(
              new Request(new URL(`/releases/${partName}`, requestUrl))
            );
            if (!partResponse.ok || !partResponse.body) {
              throw new Error(`Missing APK release part: ${partName}`);
            }
            reader = partResponse.body.getReader();
          }

          const chunk = await reader.read();
          if (chunk.done) {
            reader.releaseLock();
            reader = null;
            continue;
          }

          controller.enqueue(chunk.value);
          return;
        }
      } catch (error) {
        controller.error(error);
      }
    },
    async cancel() {
      if (reader) await reader.cancel();
    }
  });
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);

    if (url.pathname === "/health" && request.method === "GET") {
      return Response.json({ status: "ok", service: "snapdragon-internal-updates" }, { headers: NO_STORE });
    }

    if (
      (url.pathname === "/v2/upgrade" || url.pathname === "/v2/upgrade/latest") &&
      request.method === "GET"
    ) {
      const release = await loadRelease(env, url);
      if (!release) {
        return Response.json({ error: "release_unavailable" }, { status: 503, headers: NO_STORE });
      }

      const rawVersionCode = url.searchParams.get("versionCode");
      const parsedVersionCode = rawVersionCode === null ? 0 : Number(rawVersionCode);
      const currentVersionCode = Number.isSafeInteger(parsedVersionCode) && parsedVersionCode >= 0
        ? parsedVersionCode
        : 0;

      const update = currentVersionCode < release.versionCode;
      return Response.json({
        update,
        stop: false,
        meta: {
          version: release.version,
          title: "SnapDragon",
          subTitle: "تحديث التطبيق",
          changeLog: release.changelog,
          isForceUpdate: false,
          notifyInterval: 0,
          popupInterval: 0,
          priority: "NORMAL"
        },
        fullInfo: {
          status: "ready",
          backoff: 0,
          packageInfo: {
            url: `${url.origin}/download/snapdragon.apk?v=${release.versionCode}`,
            md5: release.md5,
            size: release.size
          }
        },
        patchInfo: null
      }, { headers: NO_STORE });
    }

    if (url.pathname === "/download/snapdragon.apk" && (request.method === "GET" || request.method === "HEAD")) {
      const release = await loadRelease(env, url);
      if (!release) {
        return Response.json({ error: "release_unavailable" }, { status: 503, headers: NO_STORE });
      }

      const headers = new Headers({
        ...NO_STORE,
        "Content-Type": "application/vnd.android.package-archive",
        "Content-Disposition": 'attachment; filename="SnapDragon.apk"',
        "Content-Length": String(release.size),
        "Accept-Ranges": "none"
      });

      if (request.method === "HEAD") return new Response(null, { headers });
      return new Response(streamApk(env, url, release.parts), { status: 200, headers });
    }

    return Response.json({ error: "not_found" }, { status: 404, headers: NO_STORE });
  }
} satisfies ExportedHandler<Env>;
