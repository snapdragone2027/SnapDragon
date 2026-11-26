# Reference 2 — Corrected Active-Scope Report Review

Date: 2026-11-26
Branch: admin/dashboard-update-release
Source workflow: https://github.com/xo6000/SnapDragon/actions/runs/45785263401
Artifact: reference2-active-scope-callers (SHA-256: cb71433ba98fd1d3b9ee6fbc9f6b05941bbf031d7a0e03f58dd7eef607ce546b)

## Scope protection

The six protected feature groups remain unchanged: video data/quality retrieval; search and video lists; app settings and link-conversion rules; extractor-service availability checks; YouTube URL signature handling; notifications, app updates, and favorites. This was a static, read-only audit. No APK, manifest, endpoint, SDK, or feature code was modified.

## Findings supported by this pass

- Firebase Crashlytics: `LandingActivity` imports FirebaseCrashlytics and calls `FirebaseCrashlytics.getInstance().log(...)` at line 60. This is direct application-code evidence for crash/log reporting.
- Firebase Performance: references appear in network/request code, including YouTube data adapter and extractor/network classes. These references include HTTP method constants and instrumentation wrappers; they are potentially coupled to protected network functionality. Do not remove or replace Firebase Performance until an impact map proves the six protected groups are unaffected.
- SensorsData: `ReportPropertyBuilder` contains reflective loading of `com.sensorsdata.analytics.android.sdk.SensorsDataAPI`. This confirms an integration path, but does not alone prove initialization, active transmission, or the configured endpoint.
- Ad SDK matches: the report contains many matches in vendor SDK packages and some app UI/data classes. Several matches are constants, imports, view keys, or metadata, not SDK initialization. Treat InMobi/Pangle/Pubnative/other ad network use as unverified until the exact initializer and caller chain are traced.
- Identity/link candidates: `IntentUtil` includes the legacy host `snaptubeapp.com` and constructs internal URLs using it. This is a concrete legacy-link candidate. Provider authorities and package-name references are also widespread and may be required by internal Android content/task flows.

## False-positive / interpretation controls

The artifact README explicitly says this is static evidence and matches do not prove runtime execution. Broad grep hits must not be interpreted as proof of an active network connection. In particular, ad SDK constants in UI classes and Firebase Performance HTTP method constants are not sufficient grounds for removal.

## Safe next steps

1. Trace the complete app-owned caller chain for each SDK initializer and configuration source.
2. Trace the legacy URL builder and enumerate every receiver, activity, provider, and deep-link consumer before changing hosts.
3. Map Firebase Performance wrappers to network code and mark any overlap with the six protected feature groups as a hard no-change zone.
4. Prepare SnapDragon-owned replacements and validate them in an isolated test build before cutover.
5. Do not change applicationId, provider authorities, deep links, permissions, or any SDK/network call as part of this static-audit stage.

## Current status

Audit completed successfully. Findings are partial and static. No production behavior has been changed; no claim of complete SnapDragon independence is made.
