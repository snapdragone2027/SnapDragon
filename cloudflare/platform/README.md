# SnapDragon Cloud — isolated foundation

This directory contains a separate Cloudflare Workers + Static Assets starter for the SnapDragon control plane.

## Safety boundary

- This is an isolated branch and deployment target. It does not change `main`, the Android app, or the existing FastAPI backend.
- The D1 schema in `migrations/` belongs only to this control plane; it is not shared with the app database.
- No production secrets, database credentials, or user data are committed.
- `GET /health` checks the Worker; `GET /health/database` checks the configured D1 binding.
- Implemented admin endpoints: `POST /api/admin/login`, `GET /api/admin/me`, and `POST /api/admin/logout`.
- Login uses PBKDF2-SHA256 password verification, an opaque HttpOnly/Secure/SameSite session cookie, hashed session tokens, and per-email/IP throttling. Login/logout enforce the configured dashboard Origin.
- Audit events are append-only at the database layer.
- **Not yet implemented:** secure first-admin enrollment/invitation issuance, MFA challenge verification, service/deployment management, and app/backend integration. No admin account exists yet. Do not expose this as a production admin panel.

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

Deploy only after reviewing the account's current plan and limits, replacing the placeholder D1 ID, configuring `DASHBOARD_ORIGIN`, and implementing/reviewing first-admin enrollment. Do not add a payment method or enable paid services. From this directory, `npx wrangler deploy` publishes the Worker and dashboard assets.

## Free-tier caveat

Cloudflare's free plan has usage limits and is not an uptime guarantee. This project does not promise zero downtime or unlimited usage.
