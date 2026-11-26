# Reference 2 — Call-Site Map, Pass 1 (2026-11-26)

Scope: targeted review of the successfully decompiled Java files in artifact 15084803661. This is static code evidence only. JADX exited 1 with 47 errors, so unresolved paths remain. No APK was modified.

## Confirmed call-site mappings

| Host / route | Class and method | Observed behavior | Confidence / migration note |
|---|---|---|---|
| `http://api.snaptube.app/video/simple/list?ids[]=` | `com.snaptube.video.videoextractor.impl.MobiuspaceVideoExtractor.t(String)` | GET-like helper retrieves JSON array by video ID; caller reads sourceKey, title, cover.large, duration, id, url, then builds quality download entries. | High: direct call site. This is part of video metadata/extraction flow, not a generic analytics ping. Replacement requires API response compatibility and extractor regression tests. |
| Same route | `com.snaptube.video.videoextractor.impl.k.c(URI, Map)` | TikTok/musical.ly video extraction resolves metadata by ID and reads sourceKey/title/thumbnail/duration/url. | High: direct call site. Same compatibility requirements. |
| `http://d3rxegl586f1ks.cloudfront.net/{source}/{name}.mp4` | `MobiuspaceVideoExtractor.u(...)`, `k.s(...)` | Constructs 720p/480p/360p MP4 download URLs. | High: URL construction confirmed; actual CDN availability and authorization not tested. |
| `https://api.thejeu.com/onlineConfig/` and staging SnapTube config URLs | `com.snaptube.dataadapter.plugin.cache.PluginOnlineResourceManager` | Downloads `android_extractor_site_replacement_rules.json`; parses version/config and WebView URL rewrite rules; stores them in SharedPreferences. | High: direct request and parser. Must preserve schema/version/cache semantics before replacing. |
| Same online-config family | `o.qs7` | Builds online-config request URLs with app version, version code, user/device/config/channel/language/region/network and other query parameters; fetches and parses config. | High for URL/config role; full set of consumers needs further tracing. |
| `https://misc.api.thejeu.com/availability` | `com.snaptube.extractor.pluginlib.common.AvailabilityChecker` | Remote availability check, sets Accept-Language and tracks HTTP status/result with retry/backoff logic. | High: direct call site. Determine which extractor/plugin capability is gated before replacement. |
| `https://api.thejeu.com/v2/video/{type}/{id}` and `/v2/video/search` | `o.x29.a(...)`, `o.x29.b(...)` | Constructs video listing/search requests with page token, filter, duration, upload time, source, start and max. | High: endpoint construction. Response interface and UI consumers still need tracing. |
| `https://api.thejeu.com/v1/video/bsd2` | `o.snc.a(String, List)` | POSTs a JSON list with jsUrl/source/version and parses signDecrypted/signEncrypted fields for YouTube signature deciphering. | High: direct request and response fields. This is extraction support; replacement needs equivalent decipher service and platform-policy review. |
| `https://api.thejeu.com/v1/return/visit` | `o.qr5.n(...)` | Constructs a visit/return tracking request; further request fields and trigger conditions require full method review. | Medium: route and caller confirmed, semantic payload needs additional inspection. |
| `http://api.snaptube.app/sm-video/c/story/{timestamp}/{id}?url=...` | `o.jb9.a(...)` | Constructs a request using a timestamp, ID, URL and Referer header `api.snaptube.app`. | Medium: request construction confirmed; exact feature/response contract requires caller and response tracing. |
| `https://api.thejeu.com/adapter/v1/`, `https://api.thejeu.com/`, `https://plugins.thejeu.com` | `o.umb.g()`, `h()`, `j()` | Retrofit base URLs for adapter/API/plugin service clients. | High: service base URLs confirmed; interface method inventory still needed. |
| `https://api.thejeu.com` / staging API | `o.yo.a()`, `c()`, `b()`, `e()`, `f()` | Selects production/staging API, push, and upgrade hosts; constructs push-token upsert and bookmark-detail routes. | High for route construction. Push token and bookmark feature behavior need interface/caller tracing. |
| `https://push.thejeu.com` / staging push host | `o.yo.b()`, `o.yo.e()` | Push endpoint selection and `/push/token/v1/upsert` route. | High for route construction; server-side push subscription semantics remain unresolved. |
| `https://upgrade.thejeu.com` | `o.yo.c()` | Upgrade service base URL. | High for base URL; update manifest/version/signature protocol not yet mapped. |

## Important configuration behavior
- `PluginOnlineResourceManager` chooses production vs staging from the app's stored `api` preference. It downloads remote rewrite rules, compares `_version`, and persists URL rewrites and timestamps.
- `o.qs7` similarly selects production/staging config roots and adds device/app/region metadata to config requests.
- Replacing only host strings would not recreate these contracts. SnapDragon must implement compatible endpoints and schemas first.

## Still unresolved
1. Full Retrofit interface methods and DTOs for adapter, plugin, API, push, bookmark, upgrade and visit services.
2. Callers and response handling for `o.jb9`, `o.qr5`, `o.x29`, `o.yo` and obfuscated classes.
3. Exact manifest receiver/service/provider call chains, including FCM token lifecycle and upgrade scheduling.
4. Whether listed URLs are actually contacted at runtime; no runtime traffic capture was performed.
5. The `thejeu` domain's ownership/authorization is not established by APK contents. Do not reuse its services or credentials.
6. External YouTube/Google endpoints are not SnapTube backend endpoints and must not be indiscriminately redirected to SnapDragon.

## Next safe technical step
Continue targeted static tracing from the above classes to their Retrofit interfaces, DTOs, response parsers and callers. Produce endpoint contracts (method, path, headers, query/body, response fields, auth, feature) for SnapDragon-owned replacements. Do not change endpoint literals in the APK until those contracts and working replacement services are tested.
