# SnapDragon Admin Release Requirements

These requirements are mandatory for every future SnapDragon Admin delivery.

## Password recovery
- The Android Admin login screen must expose a visible, working "نسيت كلمة المرور؟" action.
- The action must call the dedicated SnapDragon Admin password-reset request and confirmation APIs.
- The flow must use expiring one-time verification codes, rate limits, generic account-enumeration-safe responses, password hashing, session revocation, and audit logging.
- Verify the email-delivery provider can deliver to the intended administrator addresses before calling the feature production-ready.

## In-app updates
- The installed SnapDragon Admin app must be able to check for a newer official Admin release from a trusted SnapDragon-controlled release source.
- When an update is available, the app should download the signed Admin APK, verify its integrity (SHA-256) and release metadata, then launch Android's package installer.
- Android requires the user to approve installation of an APK update; do not promise silent/background installation outside a managed-device or app-store update channel.
- Preserve the same applicationId and signing certificate across releases so Android accepts updates over the installed app without uninstalling it.
- Publish release metadata (versionCode, versionName, APK URL, SHA-256, release notes) together with each Admin APK.
- Never point the Admin updater at the customer APK or an unverified artifact.

## Mandatory build and delivery gate
- Every approved and verified Admin change must be included in the Admin APK build pipeline.
- Build only from the approved Admin branch and record the exact commit SHA used.
- Confirm the APK applicationId is `com.snapdragon.admin`, confirm the expected version and features are present, and verify the APK signature and checksum before sharing it.
- A successful CI job alone does not prove that the resulting APK is the correct Admin app or contains the requested changes.
- Do not share an installation link until the produced APK has passed these checks.
- Do not merge changes into `main` without explicit user approval.
