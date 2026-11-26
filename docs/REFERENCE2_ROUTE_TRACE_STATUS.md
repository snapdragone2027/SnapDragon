# Reference 2 — Route Trace Status

Branch: `admin/dashboard-update-release`

## Scope and evidence rules

This is a first verified static trace from the decoded Smali workspace for the original APK (package `com.snaptube.premium`, version `7.65.1.76571501`). It is not a runtime network capture. A route is marked code-confirmed only where the Smali shows URL construction and a request helper/caller. No endpoint is replaced by this change.

## Confirmed code paths

| Feature | Route / host | Code evidence | Request / response evidence | Status |
|---|---|---|---|---|
| Search and video lists | `https://api.thejeu.com/v2/video` | `o/x29.smali` builds the URL; `o/cs9.smali` calls the builder | `IHttpHelper.httpGetByteStream`; response passed to `o/g49`; pagination token is read and returned | Builder and GET caller confirmed; exact server schema and runtime availability unresolved |
| Search filters | `https://api.thejeu.com/v2/video/search` | `o/x29.smali`; caller `o/cs9.smali` | GET byte stream; query parameters include `q`, `type=VIDEOS`, `mode=VERTICAL`, optional `pageToken`, `filter`, `duration`, `uploadTime`, and `from` | Builder and GET caller confirmed; full response schema unresolved |
| Video metadata | `http://api.snaptube.app/video/simple/list?ids[]=` | `com/snaptube/video/videoextractor/impl/MobiuspaceVideoExtractor.smali` and `com/snaptube/video/videoextractor/impl/k.smali` | Calls `o/rbc.A`; `o/rbc.A` delegates to `o/rbc.C`, which explicitly selects GET; response is parsed as a JSON array and the first object is used. Empty array and malformed JSON throw feature exceptions | GET and parser confirmed; server schema/runtime availability unresolved |
| Story/share extraction | `http://api.snaptube.app/sm-video/c/story/` | `o/jb9.smali`; callers include `o/kb9.smali` and `o/lb9.smali` | URL includes timestamp, story identifier, encoded source URL and optional `webUserId`; adds `Referer: api.snaptube.app`; delegates to `o/rbc.C` (GET) | URL construction and GET helper confirmed; caller feature semantics still being traced |
| Availability check | `https://misc.api.thejeu.com/availability` | `AvailabilityChecker.smali`, `AvailabilityChecker$b.smali`, and `o/en8.smali` | Request includes optional `networkCountryIso`, `vc`, `gl`, `udid`; sends `Accept-Language`; response HTTP status is evaluated (200/204 success path; 418 treated as unavailable), status/latency recorded; exceptions handled | Request construction and status-based result confirmed; transport implementation and runtime availability unresolved |
| Online configuration | `https://api.thejeu.com/onlineConfig/`, `http://staging.api.snaptube.app/onlineConfig/`, `https://online-config.thejeu.com/v2/onlineConfig` | `o/qs7.smali`, `PluginOnlineResourceManager.smali`, scheduled receiver | Environment selection uses `BaseDragonActivity.U1()`; config names include switches, client config, player guide, ads config and extractor-site replacement rules | Config sources and selection confirmed; each fetcher, JSON contract, cache/fallback and caller chain still being traced |
| YouTube extraction/signature handling | Google/YouTube `youtubei` endpoints | `Parser.smali`, `o/ar7.smali`, `o/rl1.smali`, YouTube data-adapter classes | Player requests and `signatureCipher` parsing are present; YouTube client/header/context variants are involved | External third-party protocol; do not redirect through SnapDragon Worker or rewrite without a separate compatibility and policy review |
| Bookmark detail | `https://api.thejeu.com/v2/video/bookmark/detail` | URL factory in `o/yo.smali`; consumed by request builder `o/tlb.smali` | Builder adds pagination `start` and `max` (defaults 0 and 20) and optional `data`; inherited transport/response parser still being traced | URL factory and request-builder caller confirmed; full transport/response contract unresolved |
| Visit reporting | `https://api.thejeu.com/v1/return/visit` | `o/qr5.smali` | Query builder includes visit URL and version code; caller/response behavior not yet fully confirmed | Reference found; not yet fully traced |

## Update and notification configuration findings

- The original app's force-upgrade flow reads `key.app_coordinator_config` from shared preferences. `AppCoordinatorUtil` parses `app_upgrade_apk_url_map` and chooses a URL by package name; it has a hard-coded legacy fallback download URL. This is not the same contract as the Worker release query, which currently selects the published `com.snapdragon.client` release.
- Online configuration also supplies switches, client configuration, player-guide settings, and ad configuration. The exact notification/push delivery chain and update metadata writer are not yet fully traced.

## SnapDragon Worker compatibility gap

The current Cloudflare Worker implements SnapDragon client account/session routes, device registration, feed, ads configuration, notification reads, and app update delivery. Its client routes include:

- `POST /api/client/auth/request-code`
- `POST /api/client/auth/verify-code`
- `GET /api/client/auth/me`
- `POST /api/client/auth/logout`
- `POST /api/client/devices/register`
- `GET /api/client/feed`
- `GET /api/client/ads/config`
- `POST /api/client/notifications/{id}/read`

These routes do not currently implement the legacy video/search, metadata, availability, online-config, bookmark, or YouTube request/response contracts. They are not interchangeable. In particular, a successful client login or feed response is not a replacement for a legacy video API.

## Required before any endpoint migration

1. Finish caller-chain tracing for every route, including request headers/body, response fields, auth/signature use, error/fallback handling and feature entry points.
2. Mark dynamic/remote-config/native/reflection paths as unresolved where static evidence cannot prove the final URL.
3. Add explicit Worker compatibility adapters with contract fixtures for each approved first-party route.
4. Test old and new responses against the APK parser before switching any route.
5. Keep external YouTube/Google services separate; do not proxy or replace them as if they were SnapDragon-owned APIs.
6. Make changes only in the editable copy. Preserve the original APK and its DEX files unchanged.

## Limitations

- Static Smali confirms code references and local call structure, not that a request was observed on a live device.
- No runtime HTTP capture, live endpoint health check, successful response sample, or Android installation/launch test is claimed here.
- Some routes are only partially traced; this document is a progress report, not a declaration that every path is complete.
