# SnapDragon SDK ↔ Platform Server Integration — Pass 1

Branch: `admin/dashboard-update-release`  
Scope: editable SnapDragon SDK project under `customer-android/` and the platform API implementation it currently calls.  
Status: source-level integration review plus API-origin configurability. No production deployment or live-account verification was performed.

## Agreed work order

1. Finish the editable SDK/application integration with SnapDragon-owned server APIs.
2. Validate the SDK build and request/response contracts.
3. Only after this work is complete, resume the separate Admin Android workstream.

Do not change public video-site, search, extraction, download, or quality-selection behavior as part of this pass.

## Key repository finding: two server codebases exist

- `cloudflare/platform/` is the currently implemented platform API used by the SDK. Its Worker routes customer email-code authentication, device registration, feed, ad configuration, notification reads, and release metadata. It uses the D1 database `snapdragon-cloud-control-plane`.
- `server/` is a separate FastAPI service. Its current `server/app/main.py` mounts administrator, audit, authentication, and enrollment routers only. It does not currently mount the SDK's `/api/client/*` routes.
- Therefore, the SDK must continue to target the Cloudflare Worker unless and until the FastAPI service is deliberately extended with equivalent customer routes and database semantics. Do not point the SDK at the FastAPI service merely because it is also named SnapDragon API.

## SDK request/response contract review

| SDK method | Request | Worker implementation | Pass 1 result |
|---|---|---|---|
| `requestCode(email,name)` | `POST /api/client/auth/request-code`, JSON `email,display_name` | `client-auth.ts`; validates email/name, stores a hashed one-time code challenge, sends via configured Resend binding | Route and payload align |
| `verifyCode(email,code)` | `POST /api/client/auth/verify-code`, JSON `email,code` | `client-auth.ts`; validates six-digit code, consumes challenge, creates user/session, returns `access_token` and `user` | Route, payload, and parsed response align |
| `registerDevice(token,key)` | `POST /api/client/devices/register`, bearer token, JSON `device_key,device_label,app_version` | `client-content.ts`; requires active session and device key length 32–256; stores SHA-256 digest | Route and payload align; generated UUID is 36 characters and passes the server's current length check |
| `feed(token)` | `GET /api/client/feed` | Returns `ads,notifications,latest_release` | Route and parsed fields align |
| Ad config inside `feed()` | `GET /api/client/ads/config` | Returns `config` and update time; default config is disabled | Route and parsed field align |
| `markRead(token,id)` | `POST /api/client/notifications/{id}/read` | Validates notification ID path and records the read for the authenticated user | Route aligns |
| `logout(token)` | `POST /api/client/auth/logout` | Revokes the matching session token hash | Route aligns |

## Changes made in this pass

1. `customer-android/app/build.gradle.kts`
   - Added a public build-time `SNAPDRAGON_API_BASE_URL` property.
   - Default remains the existing Worker origin: `https://snapdragon-cloud-platform-2026.bbtt77290.workers.dev`.
   - Added an HTTPS-only build-time guard.
2. `customer-android/app/src/main/java/com/snapdragon/client/ClientApi.kt`
   - Removed the duplicated hard-coded origin from the API class.
   - It now reads `BuildConfig.SNAPDRAGON_API_BASE_URL`.

To build against another HTTPS origin without editing source, pass:
```bash
gradle :app:assembleDebug -PSNAPDRAGON_API_BASE_URL=https://your-owned-api.example
```
The origin is public routing configuration, not a secret. Never put API keys, bootstrap secrets, email-provider keys, database credentials, or signing credentials in the APK.

## Server-side dependencies still requiring operational verification

- Worker deployment name in the release workflow is `snapdragon-cloud-platform-2026`; Wrangler's local project name is `snapdragon-cloud-platform`. The workflow override explains the difference, but the deployed route must be verified before changing it.
- D1 migrations `0006_client_auth_and_feed.sql` and `0007_ad_mediation_handoff.sql` define the SDK's client sessions/feed and provider-neutral ad configuration tables. The CI workflow validates migrations in an ephemeral SQLite database; that does not prove production D1 has those migrations applied.
- Email-code registration depends on `RESEND_API_KEY`, `RESEND_FROM`, and `BOOTSTRAP_SECRET` Worker bindings. These remain server-side secrets.
- The Worker currently creates 30-day client sessions. There is no separate SDK refresh-token route in the inspected client API; expiry is handled by re-authentication when a protected call returns 401.
- The SDK's current UI is a small native Compose shell for login, ads, notifications, and release metadata. Provider-specific ad rendering is intentionally not implemented; ad mediation is disabled by default until an approved provider configuration and adapter exist.

## Validation status

- Static route and payload comparison: completed for the methods listed above.
- Android CI build after API-origin change: pending workflow result.
- Worker TypeScript/migration CI: pending workflow result.
- Production D1 migration state, Worker bindings, domain/account ownership, and live email delivery: not verified.
- No live user data, secrets, or production configuration were changed.

## Next implementation sequence

1. Verify the CI build after the API-origin change.
2. Add automated contract tests for SDK request paths, required fields, and response parsing against the Worker handlers.
3. Fix any failures and verify the complete SDK flow: request code, verify code, device registration, feed, ad config, notification read, logout.
4. Verify Worker environment bindings and D1 migration state without exposing secret values.
5. Only then consider a production release of the SDK.
