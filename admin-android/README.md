# SnapDragon Admin (Android)

Independent Android application for the SnapDragon platform administrators.

## Status

This is a foundation build only. It intentionally does not claim to authenticate or expose administrative operations yet.

## Build

Requires JDK 17, Android SDK platform 35, and Gradle 8.9 or newer.

```sh
gradle assembleDebug testDebugUnitTest lintDebug
```

## Security constraints

- The administrator API contract is documented in `../docs/ADMIN_API_CONTRACT.md`.
- Device private keys must be generated and retained in Android Keystore; never export them.
- No API, database, Redis, or MFA encryption secrets belong in this APK.
- Do not add administrative controls until matching server authorization, audit events, and tests exist.
- Release signing credentials must be supplied only by protected CI secrets; none are configured in this foundation.
