# SnapDragon customer app migration — API v1

## New first-party API surface

The Cloudflare Worker exposes these public bootstrap routes:

- `GET /api/app/config` — identifies the SnapDragon API, returns the API origin and versioned capability flags.
- `GET /api/app/release` — returns release metadata when the HTTPS APK URL and version are configured.

The existing `/api/app/update` route remains temporarily for compatibility. It is not a Firebase route and is not a connection to the previous provider.

## Current boundary

This change prepares the new backend connection point. It does not claim that the customer APK has been migrated. The repository currently has no customer Android Gradle source project, so its Firebase configuration and old network calls cannot be safely edited or removed from the APK in this commit.

The Firebase client configuration supplied for the SnapDragon project must be placed into the actual customer Android source project after its package ID is verified. Do not copy a `google-services.json` file into the repository until the customer package name is confirmed and the Android Gradle Firebase plugin/dependencies are present.

## Required next steps

1. Recover or add the customer Android source project and confirm its application ID from `AndroidManifest.xml` / Gradle.
2. Replace old Firebase project configuration and old service endpoints in that source with the SnapDragon-owned project and the Worker origin.
3. Add the Android API client for `/api/app/config` and `/api/app/release`, with HTTPS-only networking and bounded timeouts.
4. Implement server-side device registration, push delivery, and any required account/session APIs before enabling those capabilities. They are explicitly reported as disabled in the bootstrap response.
5. Build and test a new APK, verify its package/signature/update path, then retire old client integrations after successful staged verification.

## Configuration

Set these Worker variables only after verifying the actual customer package ID and publishing a signed customer APK:

- `CUSTOMER_APP_PACKAGE`
- `CUSTOMER_CONFIG_VERSION`
- `UPDATE_VERSION`
- `UPDATE_APK_URL` (HTTPS only)
- `UPDATE_NOTES`

No Firebase service-account key, private key, database credential, or admin secret belongs in the APK or Git repository.
