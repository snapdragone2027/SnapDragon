# SnapDragon original APK — service-route migration audit

Branch: `admin/dashboard-update-release`

Status: **audit baseline only — no service endpoint has been rewritten in the original APK yet.**

## Non-negotiable build boundary

The current `patch.sh` rebuilds the three original APK parts and changes only the visible app label/resources. `verify-apk-preservation.sh` requires every original `classes*.dex` file to remain byte-identical. Therefore, a real endpoint migration inside the APK cannot pass the current preservation check: changing Java/DEX call sites necessarily changes DEX bytes. Do not weaken or remove the preservation check to make an unverified patch appear safe.

The original package is `com.snaptube.premium`, version `7.65.1.76571501`. The available repository does not contain the original Android source project. Decompiled JADX output is partial and is not equivalent to the original buildable source. Any DEX/smali change must be isolated, reviewed, rebuilt, signed with the project-owned key, installed, and regression-tested before release.

## Observed legacy service references

The following strings/references were found during the prior APK inspection. A string's presence alone does not prove that a live request is made, that the endpoint is still active, or that it is safe to replace.

| Observed reference | Known/possible role | Migration status | Required proof before changing |
|---|---|---|---|
| `https://config.ad.falconnet.app/v2/config?configName=android_ads_for_mediation_merge.json` | Legacy Pubnative mediation configuration URL | **Do not redirect now.** It feeds a specific legacy JSON contract, not the SnapDragon campaign/config API. | Identify every caller and both consumers; document exact response schema; implement an equivalent SnapDragon-owned endpoint and test disabled/no-fill behavior. |
| `snaptube-eb104.firebaseio.com` | Firebase endpoint/reference | Unresolved | Identify Firebase SDK use, project ownership, paths, auth rules, and feature dependencies. |
| `staging.api.snaptube.app` | Staging API reference | Unresolved | Trace request builders/callers and map each API operation to a SnapDragon-owned equivalent. |
| `staging.push.snaptube.app` | Staging push reference | Unresolved | Trace FCM registration, token lifecycle, notification payloads, and delivery callbacks. |
| `www.snaptubeapp.com` | Website/deep-link reference | Unresolved | Trace manifest intent filters and in-app link handling; establish SnapDragon-owned domain and compatible routes first. |
| `misc.api.thejeu.com` | Miscellaneous API reference | Unresolved | Trace exact methods, request/response models, and dependent features. |
| `img-app.thejeu.com` | Image/media host reference | Unresolved | Trace image/resource consumers and verify replacement assets, redirects, TLS, and caching. |
| `api.snapcleanerapp.com` | Separate service reference | Unresolved | Prove whether the original app calls it and which user-visible feature depends on it before any change. |

## SnapDragon-owned infrastructure already present

- Worker: `https://snapdragon-cloud-platform-2026.bbtt77290.workers.dev`
- Existing client feed: `GET /api/client/feed` — campaign/notification/release feed, **not** a drop-in replacement for legacy downloader, Firebase, push, or mediation APIs.
- Ad config handoff: `GET /api/client/ads/config` and authenticated admin `GET/PATCH /api/admin/ads/config`; disabled by default.
- D1 ad config stores provider-neutral settings. It is not an ad network and does not itself serve monetized ads.
- The current Worker does not establish compatible replacements for the legacy service references listed above.

## Protected behavior — regression tests required

1. Video metadata and quality retrieval.
2. Search and video lists.
3. App settings and URL conversion rules.
4. Extraction-service availability checks.
5. YouTube URL signature deciphering.
6. Notifications, app updates, and favorites.

## Safe migration sequence

1. Produce a call-site inventory for each observed endpoint: DEX class/method, request method, path, headers/auth, request model, response model, retry/cache behavior, and dependent feature.
2. Mark each reference as active request, deep link, analytics/measurement, SDK configuration, or unused string. Do not infer from a string match.
3. Implement a SnapDragon-owned compatible endpoint only where its contract is understood. Keep a feature flag/rollback path and fail safely when the service is unavailable.
4. Change one service family at a time in the original APK; never bulk-replace domains.
5. Rebuild and sign using a SnapDragon-owned signing key. Verify package identity, manifest/permissions, DEX integrity against the reviewed patch, and install/launch.
6. Run the six protected feature regression checks plus network inspection proving requests reach only the intended SnapDragon-owned endpoint for that migrated feature.
7. Keep the ad mediation route disabled/open for later publisher onboarding. Add a real provider SDK, consent flow, and publisher-issued IDs only after the app is otherwise release-ready.

## Current release gate

**Not release-ready:** current preservation artifact is unsigned and branding-only. It proves a reproducible rebuild and unchanged protected DEX/permissions; it does not prove endpoint migration, removal of legacy network calls, ad delivery, or production signing.

Do not publish or distribute this artifact as the finished customer APK.
