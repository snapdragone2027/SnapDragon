# Reference 2 — Ad Network Configuration Flags

Date: 2026-11-26
Branch: admin/dashboard-update-release
Evidence source: corrected static caller inventory from workflow 45785263401 (artifact SHA-256 cb71433ba98fd1d3b9ee6fbc9f6b05941bbf031d7a0e03f58dd7eef607ce546b).

## InMobi

The app-owned `com.snaptube.ads.inmobi.InmobiSdk` reads configuration from the SharedPreferences file named by `PubnativeAdModel.PREF_NAME`:
- `/inmobi/enable`: fallback default is `true` (the method first returns false on Android API levels below 23).
- `/inmobi/app_id`: fallback default is `acce4d666c4d44fbbd5ee2c94dca7f83`.

The wrapper calls the InMobi SDK initializer and has request-adapter references. This establishes a real integration path and a permissive code fallback, not the actual runtime value. A remote/configuration writer may override these preferences.

## Pangle

The app-owned `com.snaptube.ads.pangle.PangleSDK` reads the same mediation preferences:
- `/pangle/enable`: fallback default is `false`.
- `/pangle/app_id`: fallback is the app resource `pangle_app_id`.

The Pangle wrapper builds a `PAGConfig` using the resolved app ID and calls `PAGSdk.init`. The Pangle mediation request adapter obtains the wrapper. This establishes an integration path, but does not prove that the network is enabled in a production session.

A separate Pangle native-video preference `/pangle/nativeVideo` is read with fallback `true`; it is a format-level switch and must not be mistaken for the network-wide enable flag.

## Configuration ownership — unresolved

The static caller inventory does not identify the authoritative writer for these SharedPreferences keys, nor does it reveal live production values. Therefore:
- Do not treat the fallback defaults as current production settings.
- Do not hardcode new SnapDragon IDs or alter these flags yet.
- Next trace: find the mediation remote-config/bootstrap writer for the preference keys, then map the resulting provider/placement configuration.

## Safety decision

Keep both SDK integrations intact pending configuration-writer and placement mapping. No code, preferences, SDKs, placements, or APK artifacts were changed. The six protected feature groups remain untouched.
