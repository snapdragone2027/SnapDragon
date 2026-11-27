# SnapDragon Cloud — isolated foundation

This directory contains a separate Cloudflare Workers + Static Assets starter for the SnapDragon control plane.

## Safety boundary

- This is an isolated branch and deployment target. It does not change `main`, the Android app, or the existing FastAPI backend.
- The D1 schema in `migrations/` belongs only to this control plane; it is not shared with the app database.
- No production secrets, database credentials, or user data are committed.
- `GET /health` checks the Worker; `GET /health/database` checks the configured D1 binding.
- Implemented admin endpoints: `POST /api/admin/bootstrap-invite` (requires the private `BOOTSTRAP_SECRET` and only works before the first admin exists), `POST /api/admin/enroll` (single-use 30-minute invitation), `POST /api/admin/login`, `GET /api/admin/me`, `POST /api/admin/logout`, authenticated `GET/POST /api/admin/services` for the control-plane service registry, and authenticated `GET /api/admin/audit` with bounded cursor pagination (up to 50 events per page).
- Legacy login remains available for rollback. Password verification accepts the existing PBKDF2-SHA256 hashes and legacy Argon2id PHC hashes through a Cloudflare-compatible WebAssembly verifier. Both paths use hashed opaque credentials and Origin checks.
- Audit events are append-only at the database layer.
- Service-control API: authenticated `GET /api/admin/services`, `POST /api/admin/services`, `PATCH /api/admin/services/{service_id}`, and `DELETE /api/admin/services/{service_id}`. Service deletion is blocked when deployment history exists. Authenticated `GET /api/admin/deployments` reads the deployment history. Every service mutation writes an immutable audit event.
- **Authentication migration status:** additive D1 tables now exist for trusted devices, encrypted TOTP enrollment, recovery-code digests, one-use device challenges, rotating refresh-session families, and short-lived access-token digests. The existing cookie login and `platform_sessions` remain active for compatibility. These new tables are not yet wired to login/enrollment endpoints; do not treat device-bound MFA as enabled until Argon2id compatibility, cryptographic proof verification, session rotation/replay handling, and integration tests pass. The Python Argon2id verifier is not interchangeable with the current Worker PBKDF2 verifier.
- **Not yet implemented:** device/MFA/session endpoint cutover, execution of real deployments, and customer app/backend integration. The bootstrap secret must be configured privately before first-admin enrollment; never place it in GitHub source or the browser dashboard. No admin account exists until the invitation flow is deliberately run. Do not expose this as a production admin panel.

## Local development

Requires Node.js and npm:

```sh
cd cloudflare/platform
npm install
npm run dev
```

## D1 setup

The `database_id` in `wrangler.toml` is an explicit placeholder, not a real database ID. Before any deployment, create a separate D1 database in a verified free account and replace the placeholder with its actual ID. Do not add a payment method or enable paid services.

Apply migrations only to this new control-plane database:

```sh
npx wrangler d1 migrations apply snapdragon-cloud-control-plane --remote
```

Never use the production app's database.

## Deployment

Deploy only after reviewing the account's current plan and limits, replacing the placeholder D1 ID, configuring `DASHBOARD_ORIGIN` and the private `BOOTSTRAP_SECRET`, and reviewing the first-admin flow. Do not add a payment method or enable paid services. From this directory, `npx wrangler deploy` publishes the Worker and dashboard assets.

## Free-tier caveat

Cloudflare's free plan has usage limits and is not an uptime guarantee. This project does not promise zero downtime or unlimited usage.
