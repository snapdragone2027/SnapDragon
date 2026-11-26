# Reference 3 — audit pass 1: verified source findings

Branch: `admin/dashboard-update-release`
Scope: SnapDragon control plane only. Public video-site integrations and extraction behavior are excluded.

## Ownership and endpoint map

| Component | Source evidence | Current destination / dependency | Status |
|---|---|---|---|
| Worker API | `cloudflare/platform/wrangler.toml` | Worker name `snapdragon-cloud-platform`; D1 binding `DB` | Source configured; account ownership/deployment still unverified |
| D1 database | `wrangler.toml`, migrations 0001–0007 | `snapdragon-cloud-control-plane`, database ID `8362dc50-794f-4e15-8a92-f3609b311719` | Project-named D1 reference; account ownership and backups unverified |
| Admin Android API origin | `admin-android/app/build.gradle.kts` | Default `https://snapdragon-cloud-platform-2026.bbtt77290.workers.dev`; Gradle property can override | Points to project-named Worker; hardcoded default should eventually be centralized/configured, not silently changed |
| Admin dashboard | `cloudflare/platform/dashboard/app.js` | Relative `/api/admin/*` and `/health` routes | Same-origin to Worker assets; no second dashboard API origin seen in this file |
| Client auth/content | `cloudflare/platform/src/client-auth.ts`, `client-content.ts` | D1-backed client accounts, sessions, device registration, feed, notifications, ad config | Source route family present; actual customer APK integration not proven |
| Admin auth/management | `admin-auth.ts`, `admin-management.ts` | D1-backed admin sessions, service registry, audit, user/device/campaign/notification/release management | Source route family present; route contract gaps below |
| Email delivery | `client-auth.ts`, `admin-auth.ts` | `https://api.resend.com/emails` | External processor for verification/reset emails; Resend account/key ownership and data processing need verification |
| Admin APK updates | `index.ts`, `AdminUpdateApi.kt` | Same Worker origin: `/api/admin/app-update`, `/downloads/admin/latest.apk`; assets binding serves metadata/APK | Same-origin design; actual asset publication and release ownership need verification |
| Push delivery | Static reference `staging.push.snaptube.app` from Reference 2 audit | Not proven as active in current Worker source | Unresolved; trace FCM token lifecycle and callbacks before any migration |
| Other Firebase/telemetry/storage vendors | Prior static audit references | Active calls and data sent not yet established | Unresolved; do not redirect or remove based on strings |

## Important contract defects found in Admin Android vs current Worker

These are source-level mismatches, not guesses about runtime:

1. `AdminEnrollmentApi.kt` calls `/admin/enrollment/redeem`, `/admin/enrollment/challenge`, and `/admin/enrollment/complete`. The current Worker `admin-auth.ts` exposes `/api/admin/bootstrap-invite`, `/api/admin/bootstrap`, and `/api/admin/enroll`; it does not expose the three `/admin/enrollment/*` routes. The separate `docs/ADMIN_API_CONTRACT.md` describes a stronger enrollment/challenge design, but that document is not evidence those routes are deployed in this Worker.
2. `AdminAuthApi.kt` currently maps `refreshToken = accessToken`; it does not receive a distinct refresh token.
3. `AdminSessionApi.kt` implements `refresh()` by GET `/api/admin/me` and reuses the same token. The Worker source has no distinct admin refresh-token route in the inspected route list. This is not a true refresh-token rotation.
4. `AdminUpdateApi.kt` requests `/api/admin/app-update`, while `index.ts` serves that path from static `/admin-update.json`; the APK download is routed through the same Worker origin to static assets. No second update server is configured in this path.
5. Admin Android device proof uses an Android Keystore key pair (`DeviceKeyManager.kt`), which is device-local by design. The private key is not intended to leave the device. This is the correct ownership model, but end-to-end server verification must match the active Worker contract before the enrollment flow can be called complete.

## What can be stated now

- The intended architecture is one SnapDragon Worker control plane, one SnapDragon D1 database, a same-origin admin dashboard, and an Android Admin client configured to use that Worker.
- The current repository does not prove that the user's Cloudflare account owns the Worker/D1, that the production DNS/domain is user-controlled, or that the Resend account is user-controlled.
- The source does not establish that the original customer APK is already integrated with this Worker. The original APK audit explicitly says legacy references remain and compatible migration has not been performed.
- No third-party video/extraction routes were changed in this pass.

## Next implementation sequence

1. Resolve the admin enrollment and session contract mismatch without weakening the documented device-proof security model.
2. Verify deployed Worker/D1/account ownership and production variables using deployment metadata, not just repository names.
3. Trace customer APK's SnapDragon-only calls and map them to the Worker; preserve every public-site/extraction call.
4. Inventory external processors receiving account/device/admin data (email, push, telemetry, crash reports, object storage).
5. Only after those contracts are agreed, implement and test targeted changes on this branch; keep `main` untouched.
