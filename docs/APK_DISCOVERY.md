# APK Discovery Notes (Initial Static Scan)

## Input examined
- Repository: `xo6000/SnapDragon`, branch `main`.
- Uploaded source APK: `base(1).apk`, 30,413,522 bytes.
- ZIP entries: 3,519.
- DEX files: `classes.dex` through `classes6.dex`.

## Confirmed static observations
- The APK includes references to SnapTube branding and legacy service identifiers.
- URL strings include domains under `thejeu.com`, SnapTube-related domains, Firebase endpoints/services, Google/YouTube domains, and advertising-provider domains.
- Relevant strings previously identified include `api.thejeu.com`, `img-app.thejeu.com`, `staging.api.snaptube.app`, and Firebase project references associated with `snaptube-eb104`.
- APK content includes assets such as `assets/ads_guide.json` and `assets/full_sites.json`.
- The package includes multiple DEX files and substantial obfuscated/compiled code.

## What this does not prove
A string or SDK embedded in an APK does not prove that the endpoint is currently reachable, that a particular feature is active, or that the user owns or can administer the remote service. Static scanning cannot establish live request/response behavior. No credentials, private admin access, or server-side source code have been recovered from this scan.

## Next forensic steps
- Decode and inspect `AndroidManifest.xml` using the repository's reproducible build tooling or a dedicated analysis workflow.
- Map declared permissions, activities, services, receivers, providers, intent filters, package name, and application label.
- Identify Firebase project configuration and messaging setup without exposing secrets.
- Map client call sites to endpoints and classify each by confidence and feature.
- Use a controlled test environment and authorized network inspection to confirm which requests are actually made.
- Keep third-party endpoints out of the new production path unless there is a documented, authorized reason to retain them.

## Ownership and compatibility guardrail
The new SnapDragon backend should reproduce required user-facing capabilities through newly authored APIs and data models. Do not copy private server code, reuse old credentials, bypass access controls, or represent a third-party service as SnapDragon-owned.
