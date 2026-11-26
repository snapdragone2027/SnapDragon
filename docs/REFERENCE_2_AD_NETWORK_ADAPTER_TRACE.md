# Reference 2 — Ad Network Adapter-to-SDK Trace (Static Evidence)

Date: 2026-11-26
Branch: admin/dashboard-update-release
Source: corrected static caller artifact from workflow run 45785263401.
Artifact SHA-256: cb71433ba98fd1d3b9ee6fbc9f6b05941bbf031d7a0e03f58dd7eef607ce546b.

## 1. InMobi request path

Observed application/mediation classes:
- `net/pubnative/mediation/adapter/network/InmobiBaseNetworkAdapter$request$1.java`
- `net/pubnative/mediation/adapter/network/SnaptubeUnionAdapter.java`
- App-owned SDK wrapper: `com/snaptube/ads/inmobi/InmobiSdk.java`

Evidence from the decompiled call-site inventory:
- The InMobi request adapter imports the SnapTube wrapper and calls `InmobiSdk.v(context, ...)` before proceeding to `inmobiAdRequestManager.requestAd(...)`.
- `SnaptubeUnionAdapter` calls the wrapper's `p()` state/check method and its bidding-parameter path calls `q(...)`.

Meaning:
- InMobi is wired into the mediation request/bidding layer, not merely included as unused SDK files.
- The wrapper participates in preparing/checking InMobi before ad requests and bidding.
- This still does not identify which visible placement selected InMobi for a real session or prove that a live ad request was sent.

SnapDragon plan:
- Do not remove only the InMobi SDK or wrapper. First map the mediation adapter registry/configuration and the ad placements that can select this adapter.
- If SnapDragon replaces InMobi, replace/disable the adapter registration and its bidding hooks as one coherent unit, then test fallback behavior for every affected placement.

## 2. Pangle request path

Observed classes:
- `net/pubnative/mediation/adapter/network/PangleBaseNetworkAdapter$request$1.java`
- Pangle adapter implementations for app-open, reward, interstitial, banner, and native formats.
- App-owned wrapper: `com/snaptube/ads/pangle/PangleSDK.java`

Evidence:
- The Pangle base request adapter obtains the Pangle wrapper using `PangleSDK.c.b(context)`.
- Mediation adapter classes construct and return Pangle ad models for app-open, reward, interstitial, banner and native formats.

Meaning:
- Pangle has a request-time integration path through the mediation adapter layer and supports multiple ad formats in the bundled mediation implementation.
- This does not prove that every format is enabled in the live app configuration.

SnapDragon plan:
- Trace the mediation registry and remote configuration to learn which formats and placements are actually enabled.
- If replacing Pangle, replace the adapter selection/configuration and each used format's callback path. Do not remove generic ad containers until all their providers are accounted for.

## 3. What is still missing

The artifact is a broad static text-match report; it does not provide complete caller graphs or runtime configuration values. It does not establish:
- the app bootstrap method that invokes the InMobi/Pangle SDK initializers;
- the exact mediation placement-to-network mapping;
- the remote-config or server values choosing each network;
- consent gating, production app IDs, or actual network transmission.

The repository's GitHub code search did not return source matches for the decompiled artifact paths, so no source-level caller was inferred from that search.

## 4. Current decision

| Network | What is confirmed | Safe decision |
|---|---|---|
| InMobi | Request adapter invokes app-owned wrapper; union adapter checks state/builds bidding parameters | Keep until adapter registry/config and placements are mapped |
| Pangle | Base request adapter obtains app-owned wrapper; multiple format adapters exist | Keep until registry/config and used formats are mapped |
| Pubnative mediation | Mediator classes and placement/view models are present | Treat as mediation framework; map provider registry before replacement |

No SDK, ad placement, identifier, configuration, or APK code was changed. All six protected feature groups remain untouched.
