# SnapDragon Cloud — isolated foundation

This directory contains a separate Cloudflare Workers + Static Assets starter for the SnapDragon control plane.

## Safety boundary

- This is an isolated branch and deployment target. It does not change `main`, the Android app, or the existing FastAPI backend.
- The D1 schema in `migrations/` belongs only to this control plane; it is not shared with the app database.
- No production secrets, database credentials, or user data are committed.
- `GET /health` checks the Worker; `GET /health/database` checks the configured D1 binding.
- Implemented admin endpoints: `POST /api/admin/bootstrap-invite` (requires the private `BOOTSTRAP_SECRET` and only works before the first admin exists), `POST /api/admin/enroll` (single-use 30-minute invitation), `POST /api/admin/login`, `GET /api/admin/me`, `POST /api/admin/logout`, authenticated `GET/POST /api/admin/services` for the control-plane service registry, and authenticated `GET /api/admin/audit` with bounded cursor pagination (up to 50 events per page).
- Login uses PBKDF2-SHA256 password verification, an opaque HttpOnly/Secure/SameSite session cookie, hashed session tokens, and per-email/IP throttling. Login/logout enforce the configured dashboard Origin.
- Audit events are append-only at the database layer.
- **Not yet implemented:** MFA challenge verification, service/deployment management, and app/backend integration. The bootstrap secret must be configured privately before first-admin enrollment; never place it in GitHub source or the browser dashboard. No admin account exists until the invitation flow is deliberately run. Do not expose this as a production admin panel.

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

## Google administrator sign-in (in progress)

The isolated `auth/google-sign-in` branch adds a Google OpenID Connect flow for the single configured administrator. It uses authorization-code flow with PKCE, one-time state and nonce values, validates Google's JWT signature and identity claims, and creates the platform's normal 12-hour HttpOnly session. It does not ask the administrator to create a SnapDragon password. A random unusable marker is written only because the original schema currently requires a non-null `password_hash` column; it is not a user password or a password hash.

Before enabling this branch, configure these Worker runtime values privately:

- `GOOGLE_CLIENT_ID` — OAuth 2.0 Web application client ID.
- `GOOGLE_CLIENT_SECRET` — OAuth client secret (Cloudflare secret; never commit it).
- `ADMIN_ALLOWED_EMAIL` — the one exact Google account allowed to administer this platform.
- `GOOGLE_REDIRECT_URI` — `https://snapdragon-cloud-platform-2026.bbtt77290.workers.dev/api/admin/google/callback`.
- Keep the existing `DASHBOARD_ORIGIN` and `BOOTSTRAP_SECRET` values.

In Google Cloud Console, create an OAuth 2.0 Client ID of type **Web application**, add the exact redirect URI above to **Authorized redirect URIs**, and configure the OAuth consent screen for the intended test user/account. Do not share the client secret in chat or commit it to GitHub. Google may require the account to be added as a test user while the consent screen remains in testing.

The migration `0004_google_admin_oauth.sql` adds the Google subject identifier and short-lived OAuth state table. Apply it only to the separate SnapDragon Cloud control-plane D1 database. Do not merge this branch into production until the Worker typecheck/build, migration, callback URL, Google token verification, and successful sign-in/logout have all been tested. Existing password endpoints have intentionally not yet been removed while the Google flow is being validated.
