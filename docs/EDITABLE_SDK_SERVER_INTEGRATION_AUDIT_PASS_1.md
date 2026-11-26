# Editable SDK — SnapDragon Server Integration Audit, Pass 1

Date: 2026-11-26  
Branch: `admin/dashboard-update-release`  
Baseline: `docs/EDITABLE_SDK_WORKING_BASELINE_AND_CHANGE_CONTROL.md`  
Source under inspection: immutable decoded artifact `snapdragon-editable-dex-workspace`, not `customer-android/`.

## 1. Scope and result

This pass inspected the original-APK-derived editable Smali workspace and compared its visible control-plane references with the SnapDragon Worker routes.

**Result:** the inspected SDK does not currently contain the SnapDragon Worker origin or the known SnapDragon client API paths. No direct integration was found for:

- `snapdragon-cloud-platform-2026.bbtt77290.workers.dev`
- `/api/client/auth/request-code`
- `/api/client/auth/verify-code`
- `/api/client/auth/me`
- `/api/client/devices/register`
- `/api/client/feed`
- `/api/client/ads/config`

This is a static string/call-site finding, not proof that dynamically assembled or native code cannot make other requests. The static inventory cannot prove live traffic.

## 2. Existing developer-linked service references — preserve pending review

The following are present in the editable SDK and must not be changed until their owners, callers, data contracts, and impact have been reviewed with the user.

| Source | Static evidence | Initial classification | Decision |
|---|---|---|---|
| `smali_classes4/o/yo.smali` | Production API base `https://api.thejeu.com`; staging `http://staging.api.thejeu.com`; push bases `https://push.thejeu.com` / `http://staging.push.snaptube.app`; upgrade base `https://upgrade.thejeu.com`; bookmark detail URL | Central legacy service-origin selector for API, push, upgrade, and bookmark-related functions | Preserve; trace callers and review with user before any change |
| `smali_classes4/com/snaptube/dataadapter/plugin/cache/PluginOnlineResourceManager.smali` | `/onlineConfig/` with `android_extractor_site_replacement_rules.json` | Remote site-rewrite/extractor configuration | Explicitly protected; no modification |
| `smali_classes4/o/qs7.smali` | `api.thejeu.com/onlineConfig/`, `online-config.thejeu.com/v2/onlineConfig`, staging equivalents | Additional remote configuration service | Preserve; identify exact consumers before proposing changes |
| `smali_classes4/o/umb.smali` | `api.thejeu.com/adapter/v1/`, `api.thejeu.com/`, `plugins.thejeu.com` | Adapter/plugin service roots | Treat as media-provider/extractor dependency; preserve |
| `smali_classes4/o/qr5.smali` | `POST/GET` construction begins for `/v1/return/visit` with query parameters `u` and `vc` | Developer-side visit/telemetry endpoint candidate | Preserve; inspect complete request and caller before any proposal |
| `smali/com/snaptube/account/ktx/AccountKt.smali` | OkHttp request to `https://gitlab.mobiuspace.net/`; success/failure converted to Boolean | Developer-hosted connectivity/service dependency candidate | Preserve; exact purpose and owner not yet established |
| `smali_classes4/com/snaptube/extractor/pluginlib/common/AvailabilityChecker*.smali` | `https://misc.api.thejeu.com/availability`; request includes network-country information | Extractor availability check | Protected because it may affect media-provider availability/download behavior |
| `smali_classes4/com/snaptube/premium/home/social/SocialConfigHelper.smali` | Multiple `intranet.thejeu.com` guide URLs for Pinterest and Twitter | Developer-managed social guide/config content | Preserve; do not replace with assumptions |
| `smali_classes5/o/x29.smali`, `smali_classes4/o/snc.smali`, `smali_classes5/com/snaptube/video/videoextractor/impl/*`, `smali_classes5/o/jb9.smali` | `/v2/video`, `/v2/video/search`, `/v1/video/bsd2`, `/video/simple/list`, `/sm-video/c/story/` | Video/search/extraction metadata and related media routes | Explicitly protected; no modification |

## 3. Protected platform and subscription behavior

The static inventory also contains public TikTok references (including `www.tiktok.com`), YouTube Music endpoints (including `music.youtube.com`), and many download/music-related references. Their presence is not a reason to edit them.

This pass did not identify a safe, isolated TikTok subscription implementation that can be replaced independently. Subscription-related behavior remains protected and requires dedicated call-chain evidence before any proposed change.

No download, music, TikTok, subscription, search, extraction, quality, or developer/vendor-linked behavior was changed.

## 4. Server-side integration target

The current SnapDragon Worker exposes a separate control-plane contract, including client email-code authentication, session identity/logout, device registration, feed/config, notification reads, and release metadata. The original SDK currently has no confirmed direct binding to that Worker in the inspected Smali source.

The existing `customer-android/` project contains a separate native Compose client shell with a `ClientApi.kt`; it is not the original-APK-derived SDK copy and must not be used as a substitute for the active editable artifact.

## 5. Next static trace before proposing changes

1. Trace the original SDK's account/profile/session UI and its callers; determine whether there is an existing user account flow and what data it owns.
2. Trace app startup and the central service-origin selectors to determine which SnapTube-owned services are initialized and which are merely constants.
3. Trace push-token registration and update/upgrade checks separately from protected download/media flows.
4. Map only SnapDragon account/device/control-plane functions to the Worker contract. Do not route general media, provider, search, extraction, or download requests through the Worker.
5. Produce a proposed file/method-level change list, including all developer-linked dependencies, for user review before changing any runtime Smali.

## 6. Change record

Audit-only. No editable Smali, resources, manifest, assets, original APK parts, Worker runtime, D1 data, developer/vendor configuration, or production service was modified.
