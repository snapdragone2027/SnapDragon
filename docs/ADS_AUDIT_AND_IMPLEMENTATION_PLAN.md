# SnapDragon Ads audit and implementation plan

Scope: static analysis of the supplied `ads-classes.txt` and `ads-domains.txt`, followed by a first-party client implementation on `feature/app-ads`. This document does not claim runtime observation.

## Evidence quality

- `ads-classes.txt` contains 3,847 matching Smali lines.
- The uploaded `ads-domains.txt` is 54,168,079 bytes and 297,628 lines. Its content is a broad Smali search dump, not a clean hostname-only inventory. URL strings were extracted from it separately.
- The report was generated after applying `SNAPDRAGON_AD_REMOVAL_INTEGRATED.patch`; it is static evidence. A method or SDK class being present does not, by itself, prove that it was invoked on a device.

## Classification

### Request paths — remain in the decoded code after the removal patch

| Location | Classification | Evidence / assessment |
|---|---|---|
| `com/snaptube/ads/activity/SplashAdActivity.smali` | Request trigger / app entry | References `INTERSTITIAL_LAUNCH`, `HOT_SPLASH`, and reads `SplashAdView.getAdData()`. This is a first-party launch-ad path and is not among the removal patch's targeted classes. Statically reachable; runtime invocation not measured. |
| `com/bytedance/sdk/openadsdk/adapter/PangleMediationAdapter.smali` | Request dispatch | Calls Pangle app-open, banner, native, interstitial, and reward adapter `loadAd()` methods. This is an executable mediation dispatch path, conditional on the SDK/adapter being initialized and selected. |
| `net/pubnative/mediation/adapter/network/PangleAppOpenNetworkAdapter.smali` | Request | Calls `PAGAppOpenAd.loadAd()`. |
| `net/pubnative/mediation/adapter/network/PangleBannerNetworkAdapter.smali` | Request | Calls `PAGBannerAd.loadAd()`. |
| `net/pubnative/mediation/adapter/network/PangleInterstitialNetworkAdapter.smali` | Request | Calls `PAGInterstitialAd.loadAd()`. |
| `net/pubnative/mediation/adapter/network/PangleNativeNetworkAdapter.smali` | Request | Calls `PAGNativeAd.loadAd()`. |
| `net/pubnative/mediation/adapter/network/PangleRewardNetworkAdapter.smali` | Request | Calls `PAGRewardedAd.loadAd()`. |
| `net/pubnative/mediation/adapter/network/InmobiBaseNetworkAdapter$request$1.smali` | Request | Calls `InmobiAdRequestManager.requestAd()`. |
| `net/pubnative/mediation/adapter/network/MintegralBaseNetworkAdapter$request$1$1.smali` | Request | Calls the Mintegral request manager's `requestAd()`. |
| `net/pubnative/mediation/adapter/network/VungleBaseAdapter.smali` | Request | Calls `VungleAdRequestManager.requestAd()`. |
| `net/pubnative/library/request/PubnativeRequest.smali` | Request infrastructure | Contains PubNative's native request base URL. Its presence alone does not establish that a request was sent. |
| `o/xr8.smali` | Request-to-display orchestration | Creates/configures `AdPlayerContainer`, assigns a placement, passes `PubnativeAdModel`, and invokes container binding methods. Strong evidence of an old player-ad pipeline outside the named first-party patch targets. |
| `net/pubnative/mediation/adapter/network/PangleMRECNetworkAdapter.smali` | Placement/request routing | References the `AUDIO_PREVIEW` placement. This is routing metadata; the adapter's actual load call is elsewhere in the mediation code. |

### Display paths — remain in the decoded code

| Location | Classification | Evidence / assessment |
|---|---|---|
| `com/snaptube/ads/activity/SplashAdActivity.smali` + `SplashAdView` | Display | Activity manipulates a `SplashAdView`, reads its ad model, and uses launch/hot-splash placements. |
| `o/xr8.smali` and `o/xr8$e.smali` | Request-to-display orchestration | Constructs/configures `AdPlayerContainer`, passes `PubnativeAdModel`, and manages callbacks. This orchestration remains, but its rendering sink is disabled by the patch below. |
| `com/snaptube/ads/view/AdPlayerContainer.smali` | Display component — patched off | The patch replaces `C0()` with `GONE` and disables its `onAttachedToWindow()` startup. This suppresses this particular legacy VAST/IMA rendering path even though callers and SDK references remain. |
| `com/snaptube/ads/nativead/AdView.smali` | Display component | Native-ad view used by first-party screens. References in the report include the YouTube details tab callback path. |
| `net/pubnative/mediation/adapter/model/SnaptubeNativeAdModel.smali` | Display / creative preparation | Owns an ad view group and contains render/video preparation paths. |
| `com/bytedance/sdk/openadsdk/adapter/PangleAppOpenAd.smali` | Display API | Exposes `showAd(Activity)`; callable when a loaded ad is available. |
| `com/bytedance/sdk/openadsdk/adapter/PangleInterstitialAd.smali` | Display API | Exposes `showAd(Activity)`. |
| `com/bytedance/sdk/openadsdk/adapter/PangleInterstitialRewardAd.smali` and `PangleRewardAd.smali` | Display API | Expose rewarded/interstitial display methods. |
| `com/bytedance/sdk/openadsdk/adapter/PangleBannerAd.smali` / `PangleNativeBannerAd.smali` | Display component | Banner/native-banner view path; SDK library code, with runtime use conditional on mediation. |

### Event tracking / measurement

| Location | Classification | Evidence |
|---|---|---|
| `com/snaptube/ads_log_v2/AdLogV2Action.smali`, `AdLogV2Event.smali`, `AdLogV2Action` references | Event tracking | Event/action model definitions and event mapping; not ad loading or rendering. |
| `net/pubnative/mediation/utils/AdQualityTracking.smali` | Event tracking | Ad-quality telemetry. |
| `net/pubnative/mediation/request/model/AdLogDataFromAdModel.smali` | Event tracking | Maps ad model data into log data. |
| `net/pubnative/mediation/monitor/BannerAutoRedirectMonitor*.smali` and `BannerRegistry*.smali` | Event tracking / attribution | Tracks ad-view-originated redirects and attribution. |
| `com/iab/omid/.../AdSession.registerAdView()` | Measurement | Registers a rendered view for OMID measurement; not a request or renderer. |

### Library / configuration only unless a caller is found

- `AdsPos.smali` and `AdFormFilterUtils.smali`: placement definitions and filters, not proof of a live request.
- `o/m35.smali`: references clean/boost interstitial placement identifiers; a mapping/routing clue, not proof of display.
- Pangle encryption, preload, JSON/GSON, OMID JavaScript, and model classes: SDK support code. Do not classify each such class as an active ad without a call path.
- InMobi/Vungle/Pangle telemetry and config endpoints: SDK configuration/measurement hosts, not necessarily creative-request endpoints.

## URL/host evidence

The broad URL scan includes ad-related hosts such as:
- PubNative: `api.pubnative.net`
- InMobi: `ads.inmobi.com`, `config.inmobi.com`, `telemetry.sdk.inmobi.com`, `log-activity.templates.inmobi.com`, `crash-metrics.sdk.inmobi.com`
- Vungle: `adx.ads.vungle.com`, `config.ads.vungle.com`, `events.ads.vungle.com`, `logs.ads.vungle.com`
- Pangle: `api16-access-sg.pangle.io`, `mediation-sg.pangle.io`

The config, crash, telemetry, and log hosts must not be confused with ad creative requests. Host strings are not runtime network traces. The APK patch pipeline currently contains hostname rewrite rules for several ad SDK hosts; those rewrites are not a substitute for disabling legacy request/display call sites, and they do not prove that the SDK is inactive.

## What is still active after the removal patch?

Static conclusion:
1. **The splash path remains present and unpatched** (`SplashAdActivity`, `SplashAdView`). The old player request/orchestration path (`o/xr8`) remains, but its `AdPlayerContainer` renderer is explicitly hidden by the patch.
2. **Mediation request dispatch remains present** for Pangle, InMobi, Mintegral, and Vungle.
3. **SDK display APIs remain present**, including Pangle `showAd()` methods. Their presence is conditional SDK capability, not proof of a displayed creative; the patched `AdPlayerContainer` path is suppressed.
4. Tracking/measurement code remains present.

Runtime conclusion: no device/network trace was supplied, so it is not possible to state that a request was actually sent or that a creative was actually displayed in a live session. The paths above are the high-confidence candidates to disable or replace next; they are not a claim of observed runtime traffic.

## Locked implementation plan for feature/app-ads

1. Keep the Worker client first-party and use only `GET /api/app/ads`, `POST /api/app/ads/{id}/impression`, and `POST /api/app/ads/{id}/click`.
2. Keep the new layer independent of PubNative, Pangle, InMobi, Mintegral, and Vungle SDK classes.
3. Use short connection/read timeouts, HTTPS-only media/target URLs, bounded response sizes, background I/O, and fail-open exception handling.
4. Implement a banner renderer for image, video, or text-only campaigns. Match the campaign's exact `placement`; do not display on a mismatch. Count an impression only after attachment/visibility.
5. Implement an interstitial dialog exposed through a separate entry point. Call it only from a deliberate, natural screen transition; never block app launch, playback, or downloads. Apply a per-placement cooldown.
6. Record click before opening the validated HTTPS target URL. Analytics failures must never block the user action.
7. In a separate follow-up change, wire banner entry points to known screen containers and interstitial entry points to approved transition methods. Do not guess obfuscated Smali method signatures; inspect the exact decoded methods first.
8. Then disable the remaining legacy call paths identified above, rather than relying on hostname substitution alone.
9. Validate Java compilation and DEX injection in GitHub Actions; only after static checks pass should a separate request authorize APK build/signing.

## Implementation status in this commit series

- Added `ads/SnapDragonAds.java`: asynchronous Worker client, banner view, interstitial dialog, HTTPS validation, best-effort impression/click, and bounded timeouts.
- Added `scripts/inject-snapdragon-ads-dex.sh`: compiles the Java class with Android 35 APIs and injects a new DEX without overwriting existing DEX files.
- Updated `patch.sh` to run the DEX injector after the existing updater DEX injector.
- No APK was assembled, decoded, rebuilt, signed, or uploaded by these changes.
- No branch other than `feature/app-ads` and no Cloudflare resource was modified.


## Follow-up implementation on `feature/app-ads`

The following source-verified changes supersede the earlier "call sites not wired" note above:

- Added `scripts/apply-snapdragon-ads-smali-patches.py`. It replaces the five Pangle mediation `load*Ad` entry points, the InMobi/Mintegral/Vungle `request(Context)` entry points, and `SplashAdView.S1()` with immediate returns. It replaces the exact `VideoWebViewFragment.d5(View, boolean)` body with a first-party browser banner hook.
- The browser hook keeps the existing application and feature gates, makes the known browser banner host visible, removes the legacy `AdView` from its parent before attachment, then calls `SnapDragonAds.loadBanner(..., "browser_banner")`. The Java client wraps the creative in a dedicated FrameLayout container; it does not reuse `AdPlayerContainer`.
- Added `ads/snapdragon_ads_config.json` as the sole endpoint configuration for this client. `SnapDragonAds.java` reads `server_url` from that asset. Missing/invalid config, non-HTTPS values, HTTP errors including 404, malformed JSON, and I/O failures produce no ad and no visible error.
- Updated `patch.sh` to apply this separate Smali patch runner after the existing integrated patch and copy the config into the decoded APK assets. `SNAPDRAGON_AD_REMOVAL_INTEGRATED.patch` itself was not changed.
- Added `build-and-sign.sh` for local Termux use. It assembles the pinned original APK, prints its signer SHA-256, decodes/patches/builds locally, aligns and signs with environment-provided local keystore variables, then prints the new signer SHA-256. The keystore is not read from or written to the repository. The script was not run.
- The DEX injectors accept Termux SDK/tool overrides. The build script prefers native Termux `d8`, `zipalign`, and `apksigner` from `PATH`, and uses Termux `aapt2` when available. A local `APKTOOL_JAR` can be supplied to keep the project on Apktool 3.0.3.

### Explicitly not wired yet (missing source evidence)

- `SplashAdActivity.onCreate()` is not yet changed to finish and return to the app's actual launcher activity. The supplied subset omitted `AndroidManifest.xml`, so the launcher/root activity and activity declarations cannot be verified. `SplashAdView.S1()` is already disabled, so its verified `loadAd` request entry point returns immediately.
- The YouTube details banner is not yet wired. `YtbVideoDetailsFragment.I5()` inserts an adapter-backed item through `Lo/h9.i(...)`; the relevant adapter helper and its data/layout classes were not included. The sticky header method is not a proven independent banner host.
- The post-download interstitial is not yet wired. The listener references `TaskInfo.TaskStatus` and the generated enum switch map, but those files are absent, so the success branch cannot be identified conclusively.
- No APK build, signing, install, workflow run, release upload, Worker update, production change, or `main` change was performed as part of this follow-up.


## Current pre-build status (2026-12-01)

### Verified from the supplied `smali-subset.zip`

- The exact Smali files and method signatures for the five Pangle mediation load entry points exist once each in `smali_classes2/com/bytedance/sdk/openadsdk/adapter/PangleMediationAdapter.smali`.
- The exact `request(Context)` entry points exist once each in the InMobi, Mintegral, and Vungle adapter files under `smali_classes5/net/pubnative/mediation/adapter/network/`.
- `SplashAdView.S1()` and `VideoWebViewFragment.d5(View, boolean)` exist once each at the expected paths.
- The subset does not include `AndroidManifest.xml`, any `res/` resources, `o/h9.smali`, `o/uw6.smali`, `TaskInfo.smali`, `TaskInfo$TaskStatus.smali`, or `DownloadedTaskFragment$downloadingTaskListener$1$a.smali`.

### Still deliberately not wired

- `SplashAdActivity.onCreate()`: do not replace it with a bare `finish()` until the manifest proves whether it can be a task root and identifies the real launcher activity. A bare finish could close the app instead of returning to Home.
- YouTube details banner: `YtbVideoDetailsFragment.I5()` inserts a card through `Lo/h9;->i(Lo/uw6;...)`. Without the adapter helper, adapter class, and corresponding layout resources, no correct independent host/ViewHolder can be inserted.
- Download-completion interstitial: `DownloadedTaskFragment$downloadingTaskListener$1.i(TaskInfo)` reads `TaskInfo$TaskStatus` through a generated switch-map class. The enum and switch map are absent, so the success status cannot be mapped safely.

### Test signing and Termux tool bootstrap

- `build-and-sign.sh` now prints a TEST-APK warning first and creates a random local PKCS#12 key automatically with `keytool -genkeypair -noprompt`. The key and mode-600 password file are stored under `$HOME/.local/share/snapdragon-test-signing/`, outside the repository; subsequent local test builds reuse that key.
- It bootstraps Termux packages for OpenJDK, Apktool dependencies, native AAPT/AAPT2, D8, and apksigner; downloads the official Apktool 3.0.3 JAR with a pinned SHA-256; obtains the Android SDK command-line tools from Google's official download with the checksum used by Termux's own SDK setup script; and asks sdkmanager for Android API 35 and Build-Tools 37.0.0.
- The script checks the required commands and versions before any APK assembly. This is a scripted preflight, not proof that the user's particular Termux installation has run successfully. No Termux device/session is available here to execute those commands.
- A test-signed APK has a different certificate from the original APK and cannot update the existing installation. It is for a separate test install only.

### Required source files to finish the remaining hooks

1. `apk_decoded/AndroidManifest.xml`
2. `apk_decoded/smali*/o/h9.smali`
3. `apk_decoded/smali*/o/uw6.smali`
4. `apk_decoded/smali*/com/snaptube/taskManager/datasets/TaskInfo.smali`
5. `apk_decoded/smali*/com/snaptube/taskManager/datasets/TaskInfo$TaskStatus.smali`
6. `apk_decoded/smali_classes4/com/snaptube/premium/files/downloaded/DownloadedTaskFragment$downloadingTaskListener$1$a.smali`
7. `apk_decoded/res/values/public.xml` and the `res/layout/` XML files referenced by the YouTube details fragment's layout IDs.
