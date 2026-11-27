# SnapDragon customer app migration — API v1

## New first-party API surface

The Cloudflare Worker exposes these public bootstrap routes:

- `GET /api/app/config` — identifies the SnapDragon API, returns the API origin and versioned capability flags.
- `GET /api/app/release` — returns release metadata when the HTTPS APK URL and version are configured.

The existing `/api/app/update` route remains temporarily for compatibility. It is not a Firebase route and is not a connection to the previous provider.

## Current boundary

This change prepares the new backend connection point. It does not claim that the customer APK has been migrated. The repository currently has no customer Android Gradle source project, so its Firebase configuration and old network calls cannot yet be removed from the APK.

The latest signed customer build report records application ID `com.snapdragon.customer`. The supplied first-party `google-services.json` registers `com.snapdragon.client` in Firebase project `snapdragon-cf95c`. These package IDs do not match. Do not insert this Firebase config into the current customer APK unchanged: Firebase app registration must match the intended final package ID, or the app package must be deliberately aligned before building.

## Authentication decision

Firebase Authentication is the selected identity provider for the SnapDragon customer app. Resend is not part of this migration.

- Use Firebase Authentication Email/Password for customer account creation and sign-in, with Firebase email verification required before enabling verified-account features.
- Use the Firebase Android configuration registered for the exact final application ID. The currently supplied config for `com.snapdragon.client` is not valid for the reported customer package `com.snapdragon.customer`.
- Firebase email verification is a verification link flow; do not describe it as a numeric OTP.
- The Android app must obtain the Firebase ID token from the signed-in Firebase user and send it as a Bearer token only to a SnapDragon API route that explicitly verifies Firebase ID tokens server-side.
- Cloudflare remains responsible for SnapDragon application data, device records, authorization policy, and platform APIs. Firebase identity alone must not grant administrative privileges.
- Do not add Firebase service-account credentials or private keys to the APK or repository. Any server-side Firebase token verification must use protected Worker-side configuration or a trusted verification mechanism.
- Do not remove legacy authentication/configuration or disable the old service until the migrated APK has passed registration, sign-in, email-verification, API-token verification, logout/session, and upgrade-path tests.

## Required next steps

1. Register a Firebase Android app for `com.snapdragon.customer` in project `snapdragon-cf95c` (or deliberately align the final package ID first), then obtain its matching `google-services.json`.
2. Enable Email/Password in Firebase Authentication and configure the email verification flow.
3. Implement a protected customer-auth API route in the Cloudflare Worker that verifies Firebase ID tokens and applies SnapDragon customer/device authorization. The current config/release routes do not provide authentication.
4. Replace only the old Firebase project configuration values in the decoded customer workspace with the matching first-party Firebase configuration. Do not mass-delete Firebase SDK classes: many are dependencies used by the app and SDKs.
5. Replace old SnapTube service endpoints in first-party app call sites with the SnapDragon Worker origin only after each endpoint has a corresponding implemented API route.
6. Add the Android API client for `/api/app/config` and `/api/app/release`, with HTTPS-only networking and bounded timeouts.
7. Implement server-side device registration, push delivery, and any required account/session APIs before enabling those capabilities. They are explicitly reported as disabled in the bootstrap response.
8. Build and test a new APK, verify its package/signature/update path, then retire old client integrations after staged verification.

## Configuration

Set these Worker variables only after package alignment and a signed customer APK are confirmed:

- `CUSTOMER_APP_PACKAGE`
- `CUSTOMER_CONFIG_VERSION`
- `UPDATE_VERSION`
- `UPDATE_APK_URL` (HTTPS only)
- `UPDATE_NOTES`

No Firebase service-account key, private key, database credential, or admin secret belongs in the APK or Git repository.
