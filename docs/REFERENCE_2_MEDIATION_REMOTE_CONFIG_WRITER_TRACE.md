# Reference 2 — Mediation Remote Configuration Writer Trace

Date: 2026-11-26
Branch: admin/dashboard-update-release
Evidence: corrected static call-site inventory, workflow run 45785263401, artifact SHA-256 cb71433ba98fd1d3b9ee6fbc9f6b05941bbf031d7a0e03f58dd7eef607ce546b.

## Confirmed static path

The decompiled call-site inventory contains the following app-owned integration:

1. `net.pubnative.mediation.config.PubnativeConfigManager` is wired into the app dependency graph in `com/snaptube/premium/app/b.java`.
2. `o/ms8.java` implements `fetchMediationConfig(String, ConfigFetchListener)`.
3. That method constructs a request using the supplied `str` URL and enqueues it through the app network service:
   `FirebasePerfOkHttpClient.enqueue(PhoenixApplication.C().F().a(new z19.a().t(str).b()), ...)`.
4. In the response callback, `o/ms8.java` calls:
   `PhoenixApplication.C().G().w(PubnativeAdModel.PREF_NAME, jSONObject, true)`.
   This writes the returned JSON into the same SharedPreferences namespace read by InMobi and Pangle wrappers.
5. `InmobiSdk` reads `/inmobi/enable` and `/inmobi/app_id`; `PangleSDK` reads `/pangle/enable` and `/pangle/app_id`.

## What this establishes

- The network enable flags and app IDs are not necessarily controlled only by hardcoded defaults.
- The mediation configuration response is persisted in the preferences namespace consumed by the SDK wrappers.
- The values can therefore be remotely supplied/overridden through the mediation config flow.

## What remains unverified

- The exact production URL passed as `str` into `fetchMediationConfig`.
- The live JSON payload and its current values.
- Whether a particular app session successfully fetched and applied the latest config.
- The final network-to-placement selection in a live session.

Static references to `getConfig` and a test-suit call do not by themselves establish production runtime state. The endpoint should be traced from the caller/config bootstrap and not guessed from unrelated URL strings.

## Safe next step

Trace the app-owned callers that pass the URL to `PubnativeConfigManager.getConfig` / `fetchMediationConfig`, then map the returned placement/network models. Keep InMobi, Pangle, mediation code, and all six protected feature groups unchanged until this map is complete.

No application code, preferences, SDKs, endpoints, ad placements, or APK artifacts were modified.
