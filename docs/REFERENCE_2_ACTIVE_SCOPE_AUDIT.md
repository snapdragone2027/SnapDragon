# Reference 2 — Active-Scope Audit: Identity, Firebase, Ads and Analytics

Date: 2026-11-26  
Repository: xo6000/SnapDragon  
Branch: admin/dashboard-update-release  
Evidence: partial JADX artifact from workflow run 45749713693 (25,433 decompiled files; JADX exit 1 with 47 errors). Static analysis only; no runtime traffic capture was performed.

## Scope boundary
This report covers only the active scope in REFERENCE_2_REVISED_SCOPE.md. It deliberately does not investigate or propose changes to the six excluded feature groups: video metadata/quality, video search/lists, app config/URL rewrite, extractor availability, YouTube signature deciphering, notifications/app updates/bookmarks.

## 1. Android identity and branding

Previously recorded manifest/string audit evidence:
- Current application package: com.snaptube.premium.
- Manifest component names include SnapTubeOnlineConfigScheduleReceiver, CheckSelfUpgradeReceiver and FcmService.
- Provider authorities and other Android integration identifiers use the com.snaptube.premium namespace.
- Deep-link host references include www.snaptubeapp.com and snaptubeapp.com.

Interpretation:
- Changing the package ID is not a cosmetic rename. It changes provider authorities, app links, install/update identity, signing continuity, and may break integrations.
- A package-ID change should be treated as a separate migration with a complete manifest/authority/intent-filter inventory and fresh signing/install tests.
- Do not rename or remove the listed receiver/service components in this active-scope task where they belong to excluded update/notification features.

Evidence limitation: the retained DEX artifact contains Java decompilation and integration inventories, not a decoded AndroidManifest.xml or resource tree. Branding resource inventory (launcher icons, splash screens, labels, legal/about strings) remains to be extracted directly from the original APK using apktool/aapt.

## 2. Firebase / Google services

Static code evidence:
- Firebase SDK classes are bundled, including Remote Config, Crashlytics and Performance.
- Firebase default-app initialization is implemented in decompiled class o/vt3.java. Its q(Context) path reads Firebase options from the Android resources/provider configuration and initializes the default FirebaseApp when options exist.
- Crashlytics is directly used by com.snaptube.premium.activity.LandingActivity.onCreate() to record a log string.
- com.phoenix.slog.SnapTubeLogger references FirebaseCrashlytics for logs and non-fatal exception reporting.
- The earlier string/manifest audit recorded the Firebase database host snaptube-eb104.firebaseio.com. The exact host was not located in the partial Java source text search.

Classification:
- Firebase is more than an unused bundled library: Crashlytics has direct application call sites.
- The Firebase project ID, google_app_id, sender ID, database rules, project ownership and live runtime activity are not established by this artifact.
- Remote Config and Performance SDK presence alone does not prove that the app actively fetches or reports data through them.

Safe next step:
- Extract google-services resource values and provider metadata from the APK resources/manifest; map all app-owned Firebase call sites and distinguish Firebase SDK internals from application initialization.
- Do not reuse the old Firebase project or credentials. If SnapDragon needs crash reporting/configuration, provision a SnapDragon-owned project/service first, then migrate only after test validation.

## 3. Advertising and mediation SDKs

Direct application integration evidence:
- com/snaptube/ads/inmobi/InmobiSdk.java calls InMobiSdk.init(...). It reads an InMobi app ID from the shared-preference key /inmobi/app_id and falls back to a hard-coded default app ID. The code also records initialization success/failure and registers the InMobi bidding adapter.
- com/snaptube/ads/pangle/PangleSDK.java calls PAGSdk.init(...), builds a PAGConfig from an app ID, and gates initialization using the /pangle/enable preference.
- Pangle has a test app ID constant in this wrapper. The runtime production app ID is read from preferences/resources.
- The decompiled tree contains Pubnative mediation adapters and models for InMobi, Pangle and SnapTube-network ads.

Classification:
- InMobi and Pangle are integrated SDKs with application-owned initializer wrappers; they are not merely arbitrary strings.
- The actual production ad IDs, remote mediation configuration, ad placements, consent flags, and whether each SDK initializes in a real session remain unverified.
- Removing these libraries or disabling initialization may affect monetization and ad-dependent UI. No such change has been made.

Safe next step:
- Trace only the ad initializer callers, placement owners, consent/privacy gates and ad configuration sources. Decide whether SnapDragon retains ads, replaces the mediation stack, or disables ads. Test before changing the APK.

## 4. Analytics and telemetry

Direct application integration evidence:
- Decompiled class o/oz2.java builds Sensors Analytics SAConfigOptions using an endpoint string and remote-config URL supplied by its caller.
- It registers advertising and visual module protocols, calls SensorsDataAPI.startWithConfigOptions(...), enables APP_START and APP_END automatic events, installs a tracking callback and notifies DySensorsInitHelper.
- SensorsData SDK classes are bundled throughout the decompiled source tree.

Classification:
- SensorsData has an application-level initialization path and enables automatic app lifecycle events when that path is invoked.
- The actual endpoint values, invocation timing, event schema, user/device identifiers, consent state and live event delivery are not established from this partial artifact.

Safe next step:
- Trace the caller that supplies the SensorsData endpoint and config, enumerate app-owned event producers and identifier collection, and document consent/privacy behavior. Do not redirect telemetry until a SnapDragon-owned analytics endpoint and privacy policy are ready.

## 5. Other remaining third-party integrations

The extracted URL inventory includes Firebase service families, InMobi/Pangle-related network families, Google/YouTube and social platform hosts, and legacy SnapTube/thejeu hosts.
- Google/YouTube/social endpoints must not be treated as SnapTube-owned backend infrastructure.
- Thejeu/SnapTube API endpoints tied to the six excluded feature groups are out of scope for this report.
- Other hosts require owner/purpose classification before any change; a string literal is not proof of a runtime request.

## 6. Current disposition

| Area | Static finding | Change made |
|---|---|---|
| App package/manifest identity | Existing com.snaptube.premium namespace and SnapTube components previously observed | None |
| Firebase | Bundled SDK; direct Crashlytics call sites; project ownership unresolved | None |
| InMobi | App initializer and ID lookup confirmed | None |
| Pangle | App initializer and ID lookup confirmed | None |
| SensorsData | App initialization method and APP_START/APP_END auto-track setup confirmed | None |
| Remaining external hosts | Mixed first-party/third-party references; runtime status unresolved | None |

## 7. Next technical task (active scope only)
1. Decode original APK manifest/resources to inventory visible branding, package metadata, authorities, app links, permissions and Firebase resource IDs.
2. Trace the app-level callers and configuration sources for Firebase, InMobi, Pangle and SensorsData.
3. Produce a change-impact matrix and SnapDragon-owned replacement plan.
4. Only after the replacement decisions and tests are approved, make changes to a derived APK copy.

No APK contents, original split APK parts, endpoints, SDKs, permissions, signing identity or excluded feature groups were modified. No merge to main was performed.
