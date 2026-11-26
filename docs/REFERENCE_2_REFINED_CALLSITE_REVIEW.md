# Reference 2 — Refined active-scope call-site review

Branch: `admin/dashboard-update-release`
Source: read-only JADX output from workflow run 45751027671.
Original APK: unchanged. This is static evidence, not proof of runtime execution.

## Findings with app-owned call sites

### Analytics
- `o/oz2.java`: initializes SensorsData with `SensorsDataAPI.startWithConfigOptions(...)`, configures APP_START/APP_END auto-track events, and installs a tracking callback. This is an app integration point, not merely bundled SDK code.
- `com/snaptube/dataadapter/plugin/push/logger/ReportPropertyBuilder.java`: reflectively loads SensorsDataAPI and invokes `track(...)`. This is an app-owned event-reporting caller.
- `o/w89.java` and `o/d27.java`: read Android ID through SensorsData utilities while building properties. Treat this as privacy-sensitive data collection; do not remove blindly until the event/property dependency is mapped.

### Firebase
- `com/snaptube/premium/activity/LandingActivity.java`: calls FirebaseCrashlytics.getInstance().log(...).
- `o/ss1.java`, `o/ts1.java`, `o/gu1.java`: contain Crashlytics logging, exception reporting, and custom-key calls.
- `o/sv3.java`: reads Firebase resource configuration values including google_app_id, google_api_key, firebase_database_url and related IDs.
- Numerous Firebase Performance references are HTTP method constants or instrumentation wrappers used by app networking and vendor mediation. They are not sufficient evidence that a request is sent to a Firebase backend. In particular, do not change HTTP request paths/methods or wrappers in YouTube/data-adapter code: these may overlap the six protected functions.

### Advertising / mediation
- `com/snaptube/ads/pangle/PangleSDK.java`: app-owned mediation initializer references PAGSdk and runs its initialization path.
- `net/pubnative/mediation/adapter/network/InmobiBaseNetworkAdapter$request$1.java` and `SnaptubeUnionAdapter.java`: mediation code calls the app's InmobiSdk wrapper.
- The earlier targeted scan also identified app wrappers `com/snaptube/ads/inmobi/InmobiSdk.java` and `com/snaptube/ads/pangle/PangleSDK.java`; vendor SDK source dominates the raw match counts. Pubnative, InMobi, Pangle and other vendor package matches must not be mistaken for independent app-owned initializers.

## Important false-positive / overlap controls
- The raw reports contain large numbers of vendor SDK imports, constants, generated metadata and library-internal references. A keyword hit alone is not a safe edit target.
- Firebase Performance's HttpMethod constants appear in YouTube/data-adapter networking. Those call sites are protected from modification because they may participate in the six functions the user explicitly requires to remain unchanged.
- The report `identity-and-owned-link-candidates.txt` is empty. Therefore this run did not establish safe package-name, manifest, deep-link or branding replacement targets.
- No live network capture was performed. Endpoint strings and static callers do not prove an endpoint is active at runtime.

## Safe next steps
1. Trace configuration values and call chains into the app-owned analytics, Firebase, and ad initializer entry points.
2. Identify exact Firebase project/database usage and each ad provider's app ID/placement configuration before planning any replacement.
3. Design SnapDragon-owned replacements and validate them independently before any cutover.
4. Keep all six protected feature groups byte-for-byte/behaviorally unchanged; do not edit shared networking, YouTube/data-adapter, extraction, search, link-conversion, service-check, notification/update, or favorites paths.
5. Do not change applicationId, providers, receivers, permissions, or deep links until dependency mapping and install/update compatibility checks are complete.

## Change status
No APK, manifest, SDK configuration, endpoint, package identity, or runtime behavior was changed by this audit.
