# SnapDragon Cloud — isolated foundation

This directory contains a separate Cloudflare Workers + Static Assets starter for the SnapDragon control plane.

## Safety boundary

- This is the deployed SnapDragon control-plane Worker. The customer APK and its download/extractor routes remain outside the admin-auth migration scope.
- The D1 schema in `migrations/` belongs only to this control plane; it is not shared with the app database.
- No production secrets, database credentials, or user data are committed.
- `GET /health` checks the Worker; `GET /health/database` checks the configured D1 binding.
- Implemented admin endpoints include the legacy bootstrap/login routes, service/deployment management, audit history, MFA setup/activation, trusted-device enrollment and proof challenge renewal, device-bound login, signed refresh rotation, logout, and recovery-code account recovery.
- Password verification accepts PBKDF2-SHA256 and the Python service's Argon2id PHC format through the Cloudflare-compatible WebAssembly verifier. The Android admin client first uses the legacy session for controlled enrollment, then uses device-bound login. A successful device-bound login revokes remaining password-only `platform_sessions` for that admin.
- Audit events are append-only at the database layer.
- Service-control API: authenticated `GET /api/admin/services`, `POST /api/admin/services`, `PATCH /api/admin/services/{service_id}`, and `DELETE /api/admin/services/{service_id}`. Service deletion is blocked when deployment history exists. Authenticated `GET /api/admin/deployments` reads the deployment history. Every service mutation writes an immutable audit event.
- **Authentication status:** Worker routes now verify Ed25519/P-256 device signatures, enroll and verify TOTP with replay protection, issue five-minute access tokens, rotate 14-day refresh sessions, detect refresh reuse and revoke its family, and support one-time recovery codes. Recovery consumes one code, revokes every old device and both legacy/new sessions, then requires new-device proof and TOTP enrollment. MFA secrets use AES-256-GCM with `ADMIN_MFA_ENCRYPTION_KEY`; private device keys remain in Android Keystore. The Admin Android source on `admin/integrated-app-mainline` now uses these APIs, persists refresh credentials encrypted by Android Keystore, and supports recovery. The customer APK and its download/extractor behavior were not modified.
- **Remaining before full PostgreSQL retirement:** the repository does not expose a live production `SNAPDRAGON_DATABASE_URL` or a PostgreSQL service in the connected Railway project, so administrator rows, devices, recovery digests, sessions, access-token digests, challenges, and audit history have not been copied from PostgreSQL into D1. The old Python MFA encryption key must also be verified identical to the Worker key before ciphertext can be reused. A PostgreSQL-vs-D1 authorization parity test has been added; do not stop the old server until the full test run passes against the real source database and row-level migration counts reconcile. Real deployment execution and customer app/backend integration remain out of scope.

## Local development

Requires Node.js and npm:

```sh
cd cloudflare/platform
npm install
npm run dev
```

## D1 setup

The configured D1 database is the active SnapDragon control-plane database. Apply only additive migrations in order and verify the production schema before deploying code that depends on a new column.

Apply migrations only to the control-plane D1 database:

```sh
npx wrangler d1 migrations apply snapdragon-cloud-control-plane --remote
```

Never use the production app's database.

## Deployment

Deploy only after the Cloud CI typecheck, Argon2id compatibility test, D1 migration validation, and safe-deploy verification pass. Keep secrets in Cloudflare's secret store; never place them in GitHub source or either APK.

## Free-tier caveat

Cloudflare's free plan has usage limits and is not an uptime guarantee. This project does not promise zero downtime or unlimited usage.
