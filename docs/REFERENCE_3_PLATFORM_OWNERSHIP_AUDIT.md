# Reference 3 — SnapDragon-owned server, admin, and control plane

Status: **active working reference; audit and migration scope only until each dependency is traced and verified.**

Branch: `admin/dashboard-update-release`
Repository: `xo6000/SnapDragon`

## User-approved scope

Reference 3 means: make every SnapDragon-specific control-plane dependency belong to and terminate at the project's own infrastructure:
- SnapDragon customer app -> SnapDragon-owned API/Worker.
- SnapDragon Admin -> the same SnapDragon-owned control plane, with administrator-only routes.
- SnapDragon database -> the project's own D1 database and migrations.
- User/device identity, sessions, authorization, admin controls, service settings, notifications, and SnapDragon app-release metadata -> owned and managed by this project.

Do not alter the original app's unrelated public integrations or core functionality. In particular, preserve third-party video sites, search/extraction/quality resolution, and their required public service calls. Do not bulk-replace domains.

## Other critical control-plane dependencies to audit

Database is only one part. Audit all of these before declaring ownership complete:
1. API origin, custom domain, DNS, TLS, and route configuration.
2. Authentication, email delivery provider, challenge generation, session/token lifecycle, password/reset/bootstrap flows.
3. Device identity and device registration/revocation; ensure device keys are generated and held on each user's own device, never copied from the operator's device.
4. Authorization roles and server-side permission checks for every admin route.
5. Secrets and signing keys: Worker secrets, email-provider keys, bootstrap/HMAC secrets, APK signing keys. Never embed server secrets in APKs or commit them.
6. Database schema, migrations, backups/export/recovery, retention, and ownership/access controls.
7. File/object storage and APK release hosting, metadata, checksums, and update delivery.
8. Push provider/token registration and notification delivery callbacks.
9. Background jobs, scheduled tasks, queues, webhooks, and third-party callbacks.
10. Analytics, crash reporting, telemetry, and logs that might send SnapDragon account/device/admin data to another project.
11. CORS/origin allowlists, deep links/app links, OAuth redirect URIs, and callback URLs.
12. Deployment account/project ownership, environment separation, CI/CD permissions, rollback, monitoring, and health checks.

Third-party infrastructure may still be used as a vendor (for example, email delivery or hosting) only as an explicitly documented processor; it must not silently become another party's SnapDragon admin/control plane. Public video/extraction integrations remain outside this migration scope.

## Confirmed repository baseline (not a claim of full audit)

- Cloudflare Worker source exists under `cloudflare/platform/src/`.
- Worker Env currently includes D1 binding `DB`, static asset binding `ASSETS`, `DASHBOARD_ORIGIN`, `BOOTSTRAP_SECRET`, `RESEND_API_KEY`, and `RESEND_FROM`.
- The Worker has separate client auth/content and admin auth/management handlers.
- Client routes already include email-code auth, current-user/session operations, device registration, feed, ads config, and notification-read.
- Admin routes include bootstrap/auth and management handlers.
- Client email-code delivery currently calls Resend's API. This is a delivery vendor, not the SnapDragon database or control plane; document its account/key ownership and callback/data handling.
- The Worker database health check expects platform admin/session/audit/service/user/device/campaign/notification/release/client-auth/client-session/notification-read/ad-config tables.
- Existing APK route audit says the original APK contains legacy service references that have not yet been migrated. Presence of a string alone is not proof of an active request.
- Existing client Worker routes are not drop-in replacements for legacy video/search/extraction/quality APIs. Those functions are protected and must remain unchanged.

## Work rules

- Work on Reference 3 only. Do not expand into Reference 2 or unrelated app features.
- Keep all work on `admin/dashboard-update-release`; never merge to `main` without explicit approval.
- First trace each SnapDragon-specific endpoint/config/secret/device/admin dependency from app call site through server handler to database/provider and back.
- Classify each as: project-owned, third-party processor, legacy external control plane, unused/static reference, or unresolved.
- Do not change runtime endpoints or secrets until the full caller/contract and replacement are understood.
- Preserve original video-site integrations and extraction behavior.
- Never place private server/database/provider credentials in APKs, source control, or client-visible config.
- A device must authenticate as its own user/device. The operator's phone must not be a runtime dependency.
- Report only verified findings; distinguish static code evidence from live deployed/runtime evidence.

## First verification gates

1. Inventory all SnapDragon-owned URLs, API origins, admin URLs, update URLs, callbacks, and hardcoded project identifiers across the customer APK, Admin app, Worker, dashboard, workflows, and deployment config.
2. Trace all customer/admin routes to authorization and D1 queries; verify role separation and device ownership.
3. Inventory every external vendor/project receiving SnapDragon account, device, admin, telemetry, or release data.
4. Verify production Worker/D1/domain/deployment ownership from available project configuration and deployment metadata.
5. Produce a keep/replace/remove matrix. No changes to original extraction/public-site routes.
6. Only then implement approved changes and run CI/security/regression checks.

## Initial findings from source inspection

- `cloudflare/platform/src/index.ts` routes client requests to `handleClientAuth` and `handleClientContent`, then admin requests to `handleAdminAuth` and `handleAdminManagement`.
- `cloudflare/platform/src/client-auth.ts` stores client challenges and sessions in D1 and sends verification email through `https://api.resend.com/emails`.
- `cloudflare/platform/src/admin-auth.ts` stores administrator sessions in D1 and checks the configured bootstrap secret and dashboard origin.
- `cloudflare/platform/src/client-content.ts` stores device registration, feed, notification-read state, and ad config in D1.
- These are source-code observations only. Ownership of the connected Cloudflare account, D1 instance, Resend account, deployed Worker, DNS/domain, and production secrets still needs verification.
