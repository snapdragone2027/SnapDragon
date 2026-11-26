# Reference 2 — Mediation Bootstrap and Configuration Ownership Trace

Branch: `admin/dashboard-update-release`
Source: original SnapTube APK 7.65.1.76571501, JADX partial decompilation (25,433 Java files; JADX exit code 1).
Scope: static evidence only; no runtime execution is claimed.

## Confirmed execution path

1. `PhoenixApplication.v()` registers `new si()` in the application task chain (`PhoenixApplication.java:750-752`).
2. `si.run()` obtains the application context and schedules `si.c()` (`o/si.java:71-80`).
3. `si.c()` calls `PubnativeConfigManager.getInstance(context).getConfig(...)` with app-token-like identifier `7ea75bf2...e5bd0f5` (`o/si.java:20-26`).
4. The callback reads the `INTERSTITIAL_LAUNCH` placement and iterates its priority rules; it initializes Pangle, Vungle, Mintegral, and InMobi only when their network code matches and their local enable gate allows it (`o/si.java:29-63`).
5. `PubnativeConfigManager.getConfig()` queues a request and calls `doNextConfigRequest()` (`PubnativeConfigManager.java:470-483`).
6. `downloadConfig()` builds a URI using `getConfigDownloadBaseUrl()`, appends request parameters and manufacturer, then calls the injected `PubnativeMediationDelegate.fetchMediationConfig()` (`PubnativeConfigManager.java:418-445`).
7. Dagger provider `xi.l()` supplies `new ms8()` as that delegate (`o/xi.java:87-91`). `ms8.fetchMediationConfig()` performs the OkHttp request (`o/ms8.java:59-62`), parses the JSON, stores it in `PubnativeAdModel.PREF_NAME`, and forwards the mediation_config + segment payload (`o/ms8.java:45-56`).
8. `zl1.a()` independently fetches the same config and maps placement priority rules to network adapter, params, active flag, expected price and priority (`o/zl1.java:54-97`).

## Confirmed URL and second configuration writer

- `PubnativeConfigManager.getConfigDownloadBaseUrl()` returns the fixed Falconnet URL `https://config.ad.falconnet.app/v2/config?configName=android_ads_for_mediation_merge.json` (`PubnativeConfigManager.java:489-492`).
- `qs7` also registers this exact URL as the `PubnativeAdModel.PREF_NAME` online-config source (`o/qs7.java:121-128`).
- `PhoenixApplication.G()` constructs `qs7` and calls `m()` (`PhoenixApplication.java:426-439`); the application configuration path therefore includes a second route capable of updating this preference namespace.
- `qs7.t()` explicitly triggers a preference refresh for this key (`o/qs7.java:308-312`); `qs7.w()` extracts the `ad_config` array and writes it into the same shared-preference namespace (`o/qs7.java:372-430`).
- The string `config_url.pubnative.prop` is declared as a field in `PubnativeConfigManager` but has no other Java-source reference in the decompiled output. It is not evidence of an active override. The effective URL found in the manager is hardcoded.

## Role and decision

| Item | Evidence status | Current decision | Replacement requirement |
|---|---|---|---|
| Falconnet mediation config URL | Confirmed hardcoded active URL in manager | Replace for an independently owned SnapDragon app; do not redirect until a compatible endpoint is deployed and tested | SnapDragon-owned HTTPS endpoint returning the expected version/config/placement/network/segment schema |
| Falconnet ad-config URL in `qs7` | Confirmed second writer path | Replace together with the manager URL; changing only one leaves a legacy route | Same owned endpoint or a separately tested compatible config service |
| App token-like identifier | Confirmed passed to config manager and DI provider | Do not reuse as a SnapDragon credential or assume it is secret/authentication | Generate a SnapDragon-specific app identifier; keep server secrets out of APK |
| `ms8` mediation delegate | Confirmed injected network transport and response adapter | Preserve the interface/contract or implement a compatible owned adapter | Request/error handling and JSON contract tests |
| `si` startup task | Confirmed registered in application task chain | Keep only if SnapDragon intends to run these ad networks; isolate from protected video/search/extractor flows | Test startup ordering, failure behavior, and network gates |
| `zl1` placement consumer | Confirmed mapping logic for placements and waterfall rules | Preserve behavior where the ad system is retained | Golden tests for priority, expected-price, active flags, missing network and empty config |

## Safety boundary

- No SDK, ad network, endpoint, or protected feature was modified in this audit.
- The six protected feature groups remain outside this change scope.
- Static JADX references do not prove a successful live network response, actual ad fill, or production values. No production config JSON was recovered.
- JADX reported errors; all findings must be checked against bytecode or runtime tests before a code replacement is accepted.
- A SnapDragon-owned compatible config service must be available before redirecting either of the two confirmed Falconnet routes. The new endpoint must be tested against both consumers and the existing preference schema.
