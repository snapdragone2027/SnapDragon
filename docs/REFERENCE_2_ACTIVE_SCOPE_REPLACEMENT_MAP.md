# Reference 2 — Active-Scope Replacement Map (Preliminary)

Branch: `admin/dashboard-update-release`
Source APK: `com.snaptube.premium`, version `7.65.1.76571501`
Audit run: https://github.com/xo6000/SnapDragon/actions/runs/45750637654
Audit artifact: `reference2-original-apk-audit`
Status: evidence map only; no APK, manifest, endpoint, SDK, or permission changes have been made.

## Scope guard

This document follows the latest user instruction. The following six feature groups are explicitly excluded from this work and must not be inspected for modification or changed:
1. Video retrieval and quality selection.
2. Search and video listing.
3. App settings and URL conversion rules.
4. Video extraction service availability checks.
5. YouTube signature decoding.
6. Notifications, app updates, and favorites.

Active scope only: branding/identity; Firebase/database/service integrations; advertising SDKs; analytics/tracking; Android package identity, permissions and internal links; support/site/reference URLs; other integrations outside the six excluded groups.

## Confirmed static evidence

### Identity
- APK package ID is still `com.snaptube.premium`.
- APK label resources report `Snap Dragon` (including Arabic label set), so the display label appears already changed in this build.
- The manifest still contains package-scoped identifiers and components under the old package namespace. Changing the applicationId/package is a separate high-risk migration because it affects providers, authorities, permissions, intents, and update/install identity.
- Earlier manifest inspection found legacy deep-link host `www.snaptubeapp.com` and old-package component/authority names. These require a component-by-component mapping before edits.

### Firebase and service endpoints
- DEX analysis identified Firebase Remote Config, Crashlytics, and Performance SDK classes.
- Default Firebase initialization was located in `o/vt3.java`; Crashlytics is invoked from `LandingActivity.onCreate()`; `SnapTubeLogger` uses Firebase Crashlytics.
- Earlier static string audit found `snaptube-eb104.firebaseio.com`, `staging.api.snaptube.app`, `staging.push.snaptube.app`, `misc.api.thejeu.com`, `img-app.thejeu.com`, and `api.snapcleanerapp.com`.
- These are candidate references only. Static presence does not prove active runtime traffic, ownership, or that a service belongs to the feature groups in scope. In particular, do not alter an endpoint until its call site and feature ownership are verified.

### Advertising
- DEX analysis identified InMobi initialization in `com/snaptube/ads/inmobi/InmobiSdk.java`, including an app ID config lookup and fallback constant, plus a bidding adapter.
- Pangle initialization was identified in `com/snaptube/ads/pangle/PangleSDK.java`, including `PAGSdk.init` and a config flag lookup.
- Pubnative mediation adapters and other ad-network classes are bundled. Additional SDK classes appear in the APK inventory (including Mintegral/MBridge and Vungle references); their active initialization paths still need to be mapped.
- No ad SDK has been disabled or removed. Replacement requires the user's SnapDragon ad account/app IDs and a working approved integration; do not copy or reuse third-party publisher credentials.

### Analytics and tracking
- SensorsData initialization was identified in `o/oz2.java` using `SAConfigOptions`; endpoint and remote configuration are supplied by its caller.
- Automatic APP_START and APP_END events and a tracking callback are present in the analyzed code.
- No analytics endpoint or tracking behavior has been changed. Determine which events are emitted, where data is sent, and whether any events overlap the excluded six feature groups before proposing removal or replacement.

### Android permissions and manifest
- The manifest includes network/state, storage, overlay, usage stats, package visibility, package install/delete, foreground service, boot receiver, notification, Google advertising ID, Firebase messaging, and old-package custom permissions.
- Permissions must not be bulk-deleted. Each needs a call-site/use-case mapping. Preserve any permission needed by excluded features, even if those features are outside this project's active modification scope.
- Target SDK is 35; minimum SDK is 21.

## Safe replacement sequence (proposal; not executed)

1. **Identity inventory:** map launcher label/icon resources, package ID, authorities, exported components, intent filters, and deep links. Keep package ID unchanged until install/update and provider migration strategy is proven.
2. **Firebase ownership/config map:** identify each Firebase project/config source and exact call sites. Create a SnapDragon-owned Firebase project only for services actually needed in active scope. Prepare matching config and backend before switching any initialization.
3. **Analytics privacy map:** enumerate SensorsData initialization, endpoint, event names, device identifiers, consent behavior, and call sites. Replace with SnapDragon-owned telemetry or disable only after verifying no excluded feature depends on it.
4. **Ads map:** enumerate every ad SDK initializer, mediation adapter, placement, remote-config key, app ID, and network call. Select SnapDragon-owned ad accounts/placements first; then remove unused SDKs only after build and runtime verification.
5. **Links/support map:** classify each legacy host and URL by feature ownership. Replace only active-scope support/site/identity links; leave excluded feature endpoints untouched.
6. **Permission review:** map manifest permissions to active and excluded call sites. Remove only demonstrably unused permissions after regression testing.
7. **Validation:** produce a signed test APK on the working branch, compare manifest and package behavior, inspect network traffic, run install/launch/regression tests, and retain the original APK and rollback artifact.

## Required inputs before live service cutover

- SnapDragon-owned Firebase project/configuration (or explicit instruction to leave Firebase untouched).
- SnapDragon-owned ad network accounts and app/placement IDs, or instruction to disable advertising after dependency checks.
- Decision on analytics: SnapDragon-owned analytics endpoint/provider, or disable tracking where safe.
- Approved SnapDragon support/site/deep-link domains.
- Signing key/keystore availability must be handled through GitHub encrypted secrets; never commit secrets or place them in the APK.

## Current safety state

- Original APK parts and source artifact are preserved.
- Audit was read-only and succeeded.
- No SDK, endpoint, permission, manifest component, package ID, or application behavior was changed.
- No changes were made to any of the six excluded feature groups.
- Nothing has been merged into `main`.
