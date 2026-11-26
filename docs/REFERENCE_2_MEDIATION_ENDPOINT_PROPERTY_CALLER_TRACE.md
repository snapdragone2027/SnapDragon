# Reference 2 — Mediation Endpoint Property and Caller Trace

Date: 2026-11-26
Branch: admin/dashboard-update-release
Evidence: corrected static call-site inventory, workflow run 45785263401, artifact SHA-256 cb71433ba98fd1d3b9ee6fbc9f6b05941bbf031d7a0e03f58dd7eef607ce546b.

## New confirmed finding

The decompiled Pubnative mediation manager declares the property key:

`config_url.pubnative.prop`

It also stores mediation state under preferences named `net.pubnative.mediation`, with keys including `config`, `appToken`, `mediation.config`, `config.timestamp`, and `refresh`.

The fetch flow ultimately calls the app delegate with a URL string supplied to `fetchMediationConfig(String, ...)`. The app delegate `o/ms8.java` performs the HTTP request using that string and persists the returned JSON in `PubnativeAdModel.PREF_NAME`.

## Important limitation

The current targeted call-site artifact contains the declaration of `config_url.pubnative.prop`, but does not contain a confirmed app-owned read/write callsite for that property, nor a confirmed caller that supplies the production URL. Therefore the production URL cannot yet be stated reliably.

The only concrete production-like callers visible in the current targeted output are:
- `o/si.java`, which requests the launch-interstitial placement using the embedded mediation app token.
- `o/zl1.java`, which requests a caller-supplied placement name using the same token.
- `com/snaptube/ad/test/suit/MediationTestSuitActivity.java`, a test/suit screen; do not treat it as proof of ordinary production startup.

The artifact does not establish who calls `o/si` or `o/zl1` in the ordinary app lifecycle. Broad text matches are insufficient to infer a call graph.

## Next audit target

A dedicated DEX-level cross-reference/call-graph pass is needed for:
1. Reads/writes of `config_url.pubnative.prop`.
2. References to `o/si.c(Context, si)` and `o/zl1.a(String, float, Continuation)`.
3. The app bootstrap path that constructs/injects `PubnativeMediationDelegate`.
4. The endpoint value after any property/remote-config resolution.

Do not guess an endpoint from unrelated legacy URL strings. Do not modify mediation configuration, ad SDKs, placements, or app behavior until the endpoint and call graph are established.

No application code or APK was changed. All six protected feature groups remain untouched.
