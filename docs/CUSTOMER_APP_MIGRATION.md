# SnapDragon customer app migration — API v1

## New first-party API surface

The Cloudflare Worker exposes these public bootstrap routes:

- `GET /api/app/config` — identifies the SnapDragon API, returns the API origin and versioned capability flags.
- `GET /api/app/release` — returns release metadata when the HTTPS APK URL and version are configured.

The existing `/api/app/update` route remains temporarily for compatibility. It is not a Firebase route and is not a connection to the previous provider.

## Current boundary

This change prepares the new backend connection point. It does not claim that the customer APK has been migrated. The repository currently has no customer Android Gradle source project, so its Firebase configuration and old network calls cannot yet be removed from the APK.

The latest signed customer build report records application ID `com.snapdragon.customer`. The supplied first-party `google-services.json` registers `com.snapdragon.client` in Firebase project `snapdragon-cf95c`. These package IDs do not match. Do not insert this Firebase config into the current customer APK unchanged: Firebase app registration must match the intended final package ID, or the app package must be deliberately aligned before building.

## Required next steps

1. Align the final customer application ID with the Firebase Android app registration. Prefer registering `com.snapdragon.customer` in the owned Firebase project if that is the package to keep.
2. Replace only the old Firebase project configuration values in the decoded customer workspace with the matching first-party Firebase configuration. Do not mass-delete Firebase SDK classes: many are dependencies used by the app and SDKs.
3. Replace old SnapTube service endpoints in first-party app call sites with the SnapDragon Worker origin only after each endpoint has a corresponding implemented API route.
4. Add the Android API client for `/api/app/config` and `/api/app/release`, with HTTPS-only networking and bounded timeouts.
5. Implement server-side device registration, push delivery, and any required account/session APIs before enabling those capabilities. They are explicitly reported as disabled in the bootstrap response.
6. Build and test a new APK, verify its package/signature/update path, then retire old client integrations after staged verification.

## Configuration

Set these Worker variables only after package alignment and a signed customer APK are confirmed:

- `CUSTOMER_APP_PACKAGE`
- `CUSTOMER_CONFIG_VERSION`
- `UPDATE_VERSION`
- `UPDATE_APK_URL` (HTTPS only)
- `UPDATE_NOTES`

No Firebase service-account key, private key, database credential, or admin secret belongs in the APK or Git repository.
