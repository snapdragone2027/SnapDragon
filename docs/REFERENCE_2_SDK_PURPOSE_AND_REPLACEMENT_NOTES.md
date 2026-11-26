# Reference 2 — SDK Purpose Notes (App-Owned Evidence)

Date: 2026-11-26
Branch: admin/dashboard-update-release
Evidence: static call-site artifact from workflow run 45785263401 (artifact SHA-256 cb71433ba98fd1d3b9ee6fbc9f6b05941bbf031d7a0e03f58dd7eef607ce546b).

## 1. InMobi advertising SDK

- App-owned wrapper: `com/snaptube/ads/inmobi/InmobiSdk.java`.
- What it does: calls the InMobi SDK initializer, reads an app ID from shared preferences key `/inmobi/app_id` (with a built-in fallback), records initialization success/failure, and registers a bidding adapter.
- In plain terms: prepares an external ad network so the app can request/serve ads and participate in ad bidding.
- What is not yet proven: which screens/ad placements invoke this wrapper, whether the stored ID is production or test, and whether initialization runs in a normal app session.
- Proposed SnapDragon action: if SnapDragon will not use InMobi, replace the ad integration only after mapping all ad placements and choosing a supported alternative (or an explicit no-ads behavior). Do not merely erase the SDK classes or ID.
- Current decision: investigate caller chain; no change.

## 2. Pangle / ByteDance advertising SDK

- App-owned wrapper: `com/snaptube/ads/pangle/PangleSDK.java`.
- What it does: reads `/pangle/app_id` (fallback from app resources), checks the `/pangle/enable` preference, builds a PAGConfig, and calls `PAGSdk.init(...)`.
- In plain terms: initializes a second ad network that can supply ads through the app's ad/mediation system. The enable flag defaults to false when no preference exists.
- What is not yet proven: who writes the enable flag, who invokes the initializer, which placements use Pangle, and whether the app ID is production.
- Proposed SnapDragon action: decide whether Pangle is retained, replaced, or disabled; then migrate placement/configuration and consent behavior as a unit.
- Current decision: investigate caller/config source; no change.

## 3. SensorsData analytics

- App-owned initialization method: `o/oz2.java`, method `j(Application, String, String, boolean, int)`.
- What it does: accepts an analytics endpoint and remote-config URL, starts SensorsData, registers advertising and visual protocols, enables automatic APP_START and APP_END events, and installs a tracking callback/lifecycle callbacks.
- In plain terms: records app usage events and can send them to an analytics service; the exact event contents and destination are supplied by the caller.
- What is not yet proven: the actual caller, endpoint strings, consent gating, user/device identifiers, and whether data is transmitted during real use.
- Proposed SnapDragon action: if analytics is required, use a SnapDragon-owned analytics project/endpoint with documented consent and data minimization. If not required, disable the app-owned initialization path safely after checking dependencies.
- Current decision: trace caller and privacy/configuration first; no change.

## 4. Firebase Crashlytics

- App-owned usage: `com/phoenix/slog/SnapTubeLogger.java`; direct calls include `FirebaseCrashlytics.getInstance().log(...)` and `recordException(...)`.
- What it does: sends diagnostic logs and non-fatal exception reports to the configured Firebase Crashlytics project, helping developers diagnose crashes and errors.
- In plain terms: error reporting, not a video playback or download feature.
- What is not yet proven: which Firebase project receives reports, its owner, and live delivery status.
- Proposed SnapDragon action: create/configure a SnapDragon-owned crash-reporting project, replace resource/configuration identifiers only after validating initialization and release-build behavior; alternatively remove crash reporting only if explicitly chosen and all direct callers are handled.
- Current decision: migration candidate; no change.

## 5. Firebase Performance — caution

- The broad report contains many references from third-party SDKs (including mediation/analytics networking) and request-related code.
- What it does: instruments network and app performance to measure latency/behavior.
- Why caution is needed: some references occur inside network libraries and could overlap protected video/search/extractor traffic. A text match is not proof that a SnapTube-owned call is safe to remove.
- Proposed SnapDragon action: do not remove it in this pass. First identify app-owned instrumentation boundaries and verify whether protected request paths are measured or wrapped.
- Current decision: protected-feature impact unresolved; leave untouched.

## Summary

| Component | Purpose | Next action | Change now? |
|---|---|---|---|
| InMobi | Ad serving/bidding | Trace placements and initializer callers | No |
| Pangle | Ad serving | Trace enable flag, callers, placements | No |
| SensorsData | Usage analytics | Trace endpoint, caller, consent and event data | No |
| Crashlytics | Crash/error reporting | Identify Firebase project and prepare SnapDragon migration | No |
| Firebase Performance | Performance/network measurement | Prove no overlap with protected network features | No |

All findings are static code evidence. No SDK, endpoint, APK, or protected feature has been modified.
