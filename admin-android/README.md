# SnapDragon Admin (Android)

Private, native Android control center for the SnapDragon owner. Package: `com.snapdragon.admin`.

## Native app capabilities

- Owner bootstrap from the Android app using the Cloudflare one-time bootstrap secret; browser registration is disabled.
- Password login followed by TOTP MFA and proof of possession from a device key held in Android Keystore.
- Rotating refresh sessions, recovery codes, and server-side logout/revocation.
- Overview metrics for customer accounts, campaigns, impressions, clicks, notifications, and published releases.
- Ad campaign create/edit/pause/archive, placement, type, priority, HTTPS media/target links, scheduling fields, impression/click metrics, advertiser name, source type, provider/network, and campaign reference.
- Customer account listing and suspend/reactivate controls.
- In-app notification authoring and cancellation.
- APK release metadata, SHA-256 validation, draft/publish/withdraw status.
- Remote app settings for maintenance mode, maintenance message, ads enablement, registration policy, and forced update.
- Service registry, deployment history, and immutable administrator audit log.

## Backend

The Admin app calls the dedicated API Worker at `https://snapdragon-cloud-platform-2026.bbtt77290.workers.dev` and sends the configured dashboard Origin `https://snapdragon.bbtt77290.workers.dev` for the existing origin policy. The default `wrangler.toml` targets the Admin Worker and sets `ADMIN_API_ENABLED=true`; `wrangler.customer.toml` targets the customer Worker and sets `ADMIN_API_ENABLED=false`. Both use the existing D1 control-plane database. The customer Worker serves the locked dashboard landing page, with no browser login or registration form.

Apply D1 migrations in order through `0009_advertiser_provenance.sql` before deploying the Worker. The CI workflow validates TypeScript and the full migration chain locally; it does not deploy production.

## Build

Requires JDK 17, Android SDK platform 35, and Gradle 8.9 or newer.

```sh
gradle --no-daemon :app:testDebugUnitTest :app:assembleDebug
```

The GitHub Actions workflow uploads a debug APK for testing. A signed release requires the separate Admin signing secrets; the customer APK signing key is never reused.

## Storage and messaging prerequisites

- Ad media supports HTTPS links and direct image/video uploads (JPEG, PNG, WebP, GIF, MP4, WebM; 20 MB maximum) through the Admin Worker. The R2 binding is prepared; enable R2 and create the bucket `snapdragon-admin-media` before production deployment.
- Notifications are stored for the in-app feed. Push delivery requires Firebase Cloud Messaging credentials and a delivery worker.
- Email verification requires an email-provider API key; the Admin app's first-owner bootstrap is protected by the Worker bootstrap secret and then requires TOTP MFA plus a device-bound key.

## Security

- Device private keys remain in Android Keystore.
- Access and refresh tokens are never committed to source.
- Privileged management APIs accept only device-bound access tokens; legacy browser cookies are not accepted for admin operations.
- Release signing credentials are supplied only through protected GitHub Actions secrets.
