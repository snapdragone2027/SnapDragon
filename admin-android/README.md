# SnapDragon Admin (Android)

Independent Android application for SnapDragon platform administrators.

## Current capabilities

- Device-bound administrator login with MFA and recovery flow.
- Encrypted refresh-token storage using Android Keystore.
- Reads service registry and deployment history from the Cloudflare control-plane Worker.
- Reads the immutable administrator audit log.
- Uses the HTTPS API origin `https://snapdragon-cloud-platform-2026.bbtt77290.workers.dev` by default; CI can override it with `SNAPDRAGON_API_BASE_URL`.

## Build

Requires JDK 17, Android SDK platform 35, and Gradle 8.9 or newer.

```sh
gradle assembleDebug testDebugUnitTest lintDebug
```

## Security

- Device private keys remain in Android Keystore.
- Access and refresh tokens are never committed to source.
- The application uses authenticated HTTPS requests to the Cloudflare control-plane API.
- Release signing credentials are supplied only through protected GitHub Actions secrets.
