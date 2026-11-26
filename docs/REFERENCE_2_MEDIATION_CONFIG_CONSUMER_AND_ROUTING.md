# Reference 2 — Mediation Config Consumer and Placement Routing

Date: 2026-11-26
Branch: admin/dashboard-update-release
Evidence: corrected static call-site inventory, workflow run 45785263401, artifact SHA-256 cb71433ba98fd1d3b9ee6fbc9f6b05941bbf031d7a0e03f58dd7eef607ce546b.

## Confirmed findings

### 1. The app fetches a Pubnative mediation config using an embedded app token

Two app-owned callsites invoke `PubnativeConfigManager.getConfig(...)` with the same embedded app-token value:
- `o/zl1.java`: a coroutine-based config lookup. It accepts a placement-unit string, then reads that placement's `priority_rules`, resolves each rule's `network_code` to a `PubnativeNetworkModel`, and uses the model's adapter field.
- `o/si.java`: fetches config and specifically reads `AdsPos.INTERSTITIAL_LAUNCH`.

The embedded token is an app identifier/config credential, not evidence of a user password. It is intentionally not reproduced in this report.

### 2. Launch interstitial config pre-initializes selected SDKs

In `o/si.java`, the app iterates the launch-interstitial placement's `priority_rules`. For rules whose `network_code` matches supported providers and whose provider gate passes, it initializes:
- Pangle via `PangleSDK`
- Vungle via its SDK initializer
- Mintegral via `MintegralSdk`
- InMobi via `InmobiSdk`

This is stronger than merely finding bundled SDK classes: the app-owned launch-interstitial config consumer explicitly branches on the server-provided network code and initializes the corresponding provider.

### 3. Generic placement routing is data-driven

In `o/zl1.java`, the requested placement name is passed to `getPlacement(str)`. Its `priority_rules` are then mapped by `network_code` to network models, including the model's adapter name. Some rules are filtered/reordered by expected-price thresholds.

This confirms that provider selection is driven by mediation configuration per placement, rather than a single global InMobi/Pangle switch alone.

### 4. Remote config persistence path

The previously traced `o/ms8.java` delegate fetches the config URL supplied by PubnativeConfigManager and persists the returned JSON into the SharedPreferences namespace `PubnativeAdModel.PREF_NAME`, which the InMobi/Pangle wrappers read for provider flags and app IDs.

## What is not established

- The production URL value passed into `o/ms8.fetchMediationConfig(String, ...)` was not recovered from the current targeted artifact.
- The actual current server JSON, active placement rules, provider ordering, and production app IDs are unknown.
- Static code proves a routing/initialization path, not that every listed provider was initialized or delivered an ad in a particular runtime session.
- The full caller chain that triggers `o/si` and `o/zl1` still needs a dedicated call-graph pass.

## Per-element decision

| Element | Purpose/status | Safe decision |
|---|---|---|
| PubnativeConfigManager | Retrieves and parses remote mediation configuration; confirmed app integration | Keep until replacement mediation backend is implemented and tested |
| `o/ms8` config delegate | Fetches supplied config URL and persists returned JSON; confirmed | Keep; trace URL source before any endpoint migration |
| `o/si` launch-interstitial consumer | Reads launch interstitial priority rules and initializes selected SDKs; confirmed | Preserve launch/interstitial lifecycle; replace provider initialization only with mapped equivalent |
| `o/zl1` placement router | Resolves per-placement priority rules to network adapters; confirmed | Preserve placement/rule semantics during any mediation replacement |
| InMobi / Pangle / Vungle / Mintegral | Providers selected by config network codes in the launch-interstitial consumer; actual live selection unknown | Do not remove or globally disable yet |

## Protected functionality and change status

No source, APK, endpoint, ad SDK, ad placement, or runtime setting was modified by this audit. The six protected feature groups remain untouched:
1. Video data and quality retrieval.
2. Search and video-list display.
3. App settings and link-conversion rules.
4. Video extraction-service availability checks.
5. YouTube URL signature deciphering.
6. Notifications, app updates, and favorites.
