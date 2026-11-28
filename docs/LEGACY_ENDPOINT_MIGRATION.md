# Legacy endpoint migration inventory

This inventory is derived from the decompiled customer APK audit. It is a migration contract, not evidence that replacements already exist.

## Non-negotiable migration rule

Keep each request path, HTTP method, query parameters, request body, response schema, status behavior, redirects, and caller-visible semantics unchanged. Change the host only after a SnapDragon replacement passes contract tests against captured, authorized fixtures and a staging smoke test. Do not replace unknown responses with placeholder JSON. Do not remove legacy routes until production parity is demonstrated.

## Endpoint groups

| Legacy host | Observed callers / paths | Existing responsibility | SnapDragon replacement status | Required work / dependency |
|---|---|---|---|---|
| `api.snaptube.app` | `/video/simple/list?ids[]=...`; `/sm-video/c/story/...` | Video metadata and story/content lookup used by extractor and content screens. | Not implemented. Current Worker has no video/content routes. | Identify authorized content data source/provider and exact response contract; implement compatible routes and integration tests. Video extraction itself is not supplied by the current Worker. |
| `staging.api.snaptube.app` | `/onlineConfig/`, `/v2/onlineConfig`, `/adapter/v1/` | Remote configuration, plugin/adapter metadata, and adapter resource discovery. | Not implemented. | Recover request/response schemas, config keys, adapter catalogue and update cadence from original app behavior or authorized provider docs; implement versioned config and adapter endpoints. |
| `snaptubeapp.com` / `www.snaptubeapp.com` | `/explore/`, `/detail?`, `/list/youtube/feed/trending`, Zendesk feedback, in-app WebView/deep-link routes | In-app landing pages, web content, link routing and feedback entry points. | No equivalent SnapDragon website/routes are deployed. | Recreate owned pages and route behavior; select a support/ticket provider for feedback and preserve query/fragment semantics. |
| `www.snaptube.com` | Short links such as `/nCs0VtlC`, `/Txsrmthd`, `/bJs0OtDB`, `/2xsnPtpp`; official URL config | Official site and campaign/share redirects. | No SnapDragon equivalent or redirect map exists. | Obtain the destination mapping and campaign behavior; host equivalent redirect rules and verify each destination. |
| `dl-master.snaptube.app` | `/installer/snaptube/latest/Click_me_to_install_SnapTube_tube_sns_share.apk` | Delivers the companion/share APK from in-app share surfaces. | A SnapDragon customer APK release exists, but this legacy route is not yet mapped to it. | Confirm the intended companion APK artifact and version policy; add a stable SnapDragon download route that redirects to the signed release asset. |
| `staging.push.snaptube.app` | Base host observed in push-related code | Push-related service/config integration. | Current Worker explicitly reports `push_notifications: false`; no push provider binding is configured. | Select/configure a push provider, register app credentials and device tokens, implement send/receive and deep-link contract tests. |
| `callback.ad.snaptube.app` | `/v1/event` | Ad event callback/measurement. | No compatible callback implementation. Existing app patch disables selected owner ad endpoints; do not silently restore ad traffic. | Decide whether ad measurement is required. If yes, obtain the authorized ad network event schema/credentials and implement it; otherwise keep the feature intentionally disabled and remove only unreachable callback code after validation. |

## Other findings

- The current Cloudflare Worker at `https://snapdragon.bbtt77290.workers.dev` currently exposes customer config and release metadata routes (`/api/app/config`, `/api/app/release`, compatibility `/api/app/update`, and `/update`). It does not implement the seven service groups above.
- The current Worker config response advertises `push_notifications: false` and `device_registration: false`.
- The repository's `server/` directory documents an initial FastAPI scaffold, not a deployed production content/video API.
- No Cloudflare DNS zone/custom domain was present in the account audit. A `workers.dev` hostname can be used for new routes, but it does not grant ownership of the old domains or make old hostnames resolve to SnapDragon.
- The existing APK intentionally retains `snaptube://` and `snaptube.intent.action.*` compatibility identifiers. These are internal URI/action contracts, not web service hosts, and must not be renamed as part of this migration.

## Release gate

The APK must not be pointed at replacement hosts until each required service has:
1. A documented request/response contract based on observed app calls.
2. A real upstream source or provider (not mock data).
3. A deployed SnapDragon endpoint with authentication, rate limits, logging and privacy controls appropriate to that service.
4. Contract tests covering success, empty, error, pagination, redirects and timeout cases.
5. An end-to-end test from the customer APK.
6. A rollback path to the previous host until the replacement is proven stable.

No legacy endpoint is removed by this inventory. This is intentional to avoid breaking existing app behavior.
