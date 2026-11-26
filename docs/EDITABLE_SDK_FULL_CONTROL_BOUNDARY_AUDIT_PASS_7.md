# SDK Full Control-Boundary Audit — Pass 7

Date: 2026-11-26
Repository: `xo6000/SnapDragon`
Branch: `admin/dashboard-update-release`

## Executive finding

The editable APK is a third-party Snaptube-derived application package, not yet a SnapDragon-native client. Static search found **zero** occurrences of:
- `SnapDragon` / `snapdragon`
- the SnapDragon Worker hostname
- `/api/client/auth` routes

The package is `com.snaptube.premium`, application class `com.snaptube.premium.app.PhoenixApplication`, version `7.65.1.76571501`.

Manifest inventory: 118 activities, 28 services, 28 receivers, 11 providers, 26 declared permissions. The decoded tree contains 53,184 files and 253 distinct URL host strings in the scanned Smali/resources/assets set. This is a static string inventory, not a runtime network trace.

## Baseline preservation

A separate derived workspace was created at `/mnt/data/sd_workspace/snapdragon-derived` from the editable artifact.

- Baseline: `reference2-dex-artifacts/editable`
- Derived copy: `snapdragon-derived`
- File count in each: 53,184
- Path set equality: yes
- SHA-256 equality for every file at copy time: yes
- Differences at copy time: 0

The original APK and original DEX remain immutable. The derived copy is the only permitted target for future edits. No runtime files have been changed yet.

## Four ownership domains found in the SDK

### A. Core user-facing media and discovery — preserve

These are the application's core product functions and must not be redirected to SnapDragon's Worker or disabled as part of platform integration.

- YouTube / YouTube Music data, login and extraction:
  - `com/snaptube/dataadapter/youtube/`
  - `com/snaptube/dataadapter/plugin/login/YTWebViewSignInPluginImpl.smali`
  - `com/snaptube/extractor/pluginlib/youtube/`
  - `youtube.com`, `youtubei.googleapis.com`, `music.youtube.com`, `googlevideo.com`
- TikTok extraction/data:
  - `com/snaptube/video/videoextractor/impl/l.smali`
  - `o/i80.smali`, `o/j80.smali`, `o/w8c.smali`
  - `tiktok.com`, `tiktokv.com`, TikTok CDN hosts
- Facebook / Instagram / X-Twitter / Pinterest / Reddit / Vimeo / Dailymotion / SoundCloud / Deezer / Tidal and other site extractors:
  - `com/snaptube/video/videoextractor/impl/`
  - `com/snaptube/extractor/pluginlib/sites/`
  - `assets/full_sites.json`
- Search, browse, playlist, player, downloads and local music:
  - `com/snaptube/search/`
  - `com/snaptube/premium/`
  - `com/phoenix/download/`
  - `com/snaptube/premium/localplay/`

**Rule:** do not change these endpoints, cookies, extractors, site adapters, parser rules, download services, media player flows, or account state while adding SnapDragon platform identity.

### B. Existing application-vendor control plane — classify and protect pending separate approval

These endpoints appear to support existing application infrastructure. Some may supply data/configuration that affects extractors or app behavior; a host name alone does not prove that a route is safe to replace.

| Existing service family | Static evidence | Required treatment |
|---|---|---|
| API / bookmarks / video metadata | `o/yo.smali`, `o/x29.smali`, `o/snc.smali`, `o/tlb.smali`, `api.thejeu.com` | Preserve; review each route independently |
| Remote online config | `o/qs7.smali`, `PluginOnlineResourceManager.smali`, `api.thejeu.com/onlineConfig/`, `online-config.thejeu.com` | Preserve; can affect feature flags, extractor rules and app behavior |
| Plugin / adapter delivery | `o/umb.smali`, `plugins.thejeu.com`, `api.thejeu.com/adapter/v1/` | Preserve; do not point at SnapDragon Worker |
| Extractor availability | `AvailabilityChecker.smali`, `misc.api.thejeu.com` | Preserve |
| Push registration/delivery | `o/yo.smali`, `/push/token/v1/upsert`, `push.thejeu.com` | Preserve existing push flow |
| App upgrade | `o/yo.smali`, `o/tv.smali`, `upgrade.thejeu.com` | Preserve existing upgrade flow |
| Visit/telemetry candidate | `o/qr5.smali`, `/v1/return/visit` | Purpose not proven; do not redirect without runtime trace and review |
| Developer/staff account gate | `AccountKt.smali`, `gitlab.mobiuspace.net`, staff-domain allowlists | Not SnapDragon end-user auth; do not bypass or repurpose |
| Social guide/config | `SocialConfigHelper.smali`, `intranet.thejeu.com` | Preserve |

The `BaseDragonActivity` environment preference selects legacy online/staging behavior for multiple existing service families. It is not a SnapDragon endpoint selector. Do not repurpose it as a global server switch.

### C. Advertising, analytics and monetization — preserve

The package contains several ad/mediation/measurement SDK families and their own service hosts, including InMobi, Vungle, Pangle/ByteDance, PubNative, Mintegral, Google Ads/IMA, Firebase Analytics/Crashlytics, and app self-build ad services.

**Rule:** do not replace existing ad IDs, app IDs, SDK initialization, placements, mediation config, consent, attribution, subscription, revenue or analytics paths. SnapDragon's `/api/client/ads/config` is a separate platform endpoint and must not be wired into the existing ad SDK stack.

### D. SnapDragon-owned platform plane — add independently

The Worker already exposes a separate client contract:
- Email code request/verification
- Client session `me` / logout
- Per-install device registration
- SnapDragon platform feed and notifications
- Optional platform mediation configuration

The app currently contains none of these route strings or the Worker hostname. Add a separate SnapDragon account entry and isolated implementation. Do not reuse or modify YouTube's `setting_account`, `setting_account_profile`, `YtbUserAccountViewModel`, Google sign-in or YouTube cookie/session state.

## Required implementation boundary

The intended architecture is:

1. Existing SDK core continues serving media/search/download/music and site extraction using its current integrations.
2. Existing vendor configuration, plugin, push, upgrade, telemetry and monetization paths remain intact unless a specific route is independently proven to belong to SnapDragon and separately approved.
3. SnapDragon owns only its new account/session/device/platform-feed functions through the SnapDragon Worker.
4. SnapDragon credentials and device keys are isolated, encrypted and never shared with YouTube/Google.
5. No broad domain replacement, no global base-URL rewrite, and no use of the existing developer environment selector as a SnapDragon switch.

## Verification and tooling limits

- Static inventory and file-by-file baseline equality completed.
- This environment currently has Java but no `apktool`, `smali`, `baksmali`, `d8` or `aapt2` executable available on PATH. Therefore no new APK rebuild or binary validation is claimed in this pass.
- Do not attempt to fake a build result or publish an unsigned/untested APK.
- Next technical step: establish a reproducible build toolchain for the derived copy, then implement the isolated SnapDragon UI/client in small verifiable increments. Run static checks and protected-file fingerprints after each increment. Signing and device runtime validation remain separate gates.

## Explicitly unchanged

No change was made to:
- Original APK or DEX
- Package ID, version code or version name
- Existing third-party endpoints, tokens, IDs, credentials or SDKs
- Worker production deployment, D1 schema/data or secrets
- Branch `main`, release publication or app signing configuration

This pass is a comprehensive static ownership-boundary audit and derived-copy preparation, not a completed app integration.
