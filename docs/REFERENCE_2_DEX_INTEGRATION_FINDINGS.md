# Reference 2 — DEX Integration Findings (2026-11-26)

## Execution result
- GitHub Actions workflow run: 45749713693
- Branch: admin/dashboard-update-release
- Workflow job: dex-analysis — success
- Original APK assembly: success
- JADX process exit code: 1; it reported 47 decompilation errors near the end of processing.
- Partial output retained and uploaded as artifact `reference2-dex-integration-analysis` (artifact ID 15084803661).
- Decompiled source files present: 25,433.
- Therefore this is a substantial partial static-analysis result, not a complete decompilation and not proof of runtime traffic.

## Observed first-party / legacy service references
The extracted URL inventory includes:
- `api.snaptube.app` (including `/sm-video/c/story/` and `/video/simple/list`)
- `staging.api.snaptube.app` (adapter and online-config paths)
- `staging.push.snaptube.app`
- `api.thejeu.com` and `staging.api.thejeu.com` (adapter, onlineConfig, visit, video, bookmark and search paths)
- `misc.api.thejeu.com/availability`
- `img-app.thejeu.com` and `img-click.thejeu.com`
- `www.snaptubeapp.com`, `dl-master.snaptube.app`, and SnapTube social/deep-link references
- YouTube mobile/web endpoints are also present. Their presence may support user-requested video browsing/extraction features; do not classify them as SnapTube-owned infrastructure.

Source files containing selected thejeu/SnapTube host literals include:
- `com/snaptube/search/view/provider/SearchResultCardBuilder.java`
- `com/snaptube/premium/fragment/WebViewFragment.java`
- `com/snaptube/premium/activity/DeepLinkActivity.java`
- `com/snaptube/dataadapter/plugin/cache/PluginOnlineResourceManager.java`
- `com/snaptube/extractor/pluginlib/common/AvailabilityChecker.java`
- Several obfuscated `o/*` classes; these require call-site tracing before assigning a feature.

The Firebase Remote Config and Crashlytics SDK URL families are present in the URL inventory. The earlier manifest/string audit also observed the Firebase database hostname `snaptube-eb104.firebaseio.com`; the DEX text search did not locate that exact hostname in the partially decompiled Java sources. This difference is not evidence that Firebase is inactive.

## Third-party SDK evidence
- InMobi SDK/config/ads and telemetry URL families are present; extracted source tree contains many InMobi references.
- Pangle / ByteDance ad SDK URL families and classes are present, including `PangleNativeAdModel`.
- SensorsData SDK documentation/measurement references are present.
- Firebase Performance, Remote Config and Crashlytics references are present.
These are static references only. Runtime initialization, active requests, account ownership, and business necessity remain unverified.

## Classification and safe migration plan
| Group | Current classification | Required SnapDragon action |
|---|---|---|
| SnapTube / thejeu API, adapter, online config, push, image and download hosts | Legacy service candidates; exact feature ownership partly unresolved | Trace call sites and payloads, document each feature, then implement compatible SnapDragon-owned HTTPS endpoints before switching clients |
| Firebase Remote Config / Crashlytics / Performance | Third-party infrastructure references; project ownership and active use unverified | Identify Firebase project IDs and initialization paths; replace only with approved SnapDragon config/crash/performance services and test fallback behavior |
| InMobi / Pangle / other ad mediation | Third-party monetization SDKs | Do not silently remove; decide whether ads are retained, replaced, or disabled and test all ad-dependent flows |
| SensorsData | Analytics SDK | Map collected events/data and consent behavior; replace with SnapDragon analytics only after privacy and event parity review |
| YouTube / Google / social endpoints | External platform integrations | Preserve only where required for user-facing functionality and permitted by platform terms; do not treat as SnapTube backend |
| Deep links, receivers, providers, package authorities | Android integration surface | Map every manifest component and intent filter before changing package IDs or authorities |

## Hard safety gates before editing the APK
1. No endpoint or SDK is removed solely because its name contains SnapTube or a third-party brand.
2. For every candidate, record class/method call sites, feature, request/response shape, authentication, and runtime evidence.
3. Implement and test the SnapDragon replacement first, including offline/error behavior.
4. Do not embed server secrets in the APK.
5. Preserve the original split APK parts and checksum; work only on a derived copy.
6. A successful rebuild is not a successful migration: install, launch, exercise core flows, verify network destinations, and sign the final APK.
7. JADX's 47 errors mean unresolved code paths remain; repeat targeted analysis with smali/DEX inspection where necessary.

## Next analysis task
Build a call-site map for each legacy host and manifest component, starting with the non-obfuscated classes listed above. Separate confirmed feature mappings from unresolved/obfuscated references. No runtime migration or APK modification is authorized by this report alone.
