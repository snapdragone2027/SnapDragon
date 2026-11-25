# SnapDragon Cloud — isolated foundation

This directory contains a separate Cloudflare Workers + Static Assets starter for the SnapDragon control plane.

## Safety boundary

- This is a new branch and a separate deployment target. It does not change `main`, the existing Android app, or the existing FastAPI backend.
- The D1 schema in `migrations/0001_platform_foundation.sql` is for this control plane only. It is not connected to or shared with the existing app database.
- No production secrets, database credentials, or user data are included.
- `GET /health` checks the Worker; `GET /health/database` checks whether the configured D1 binding can answer a harmless query.
- All other `/api/*` routes intentionally return 404. Admin authentication, user management, database access, and app integration are not implemented here yet.
- No administrator is seeded. Do not create real admin accounts or connect real users until authentication, session handling, authorization, and security tests are implemented and reviewed.
- Audit events are append-only at the database layer.

## Local development

Requires Node.js and npm:

```sh
cd cloudflare/platform
npm install
npm run dev
```

## D1 setup

The `database_id` in `wrangler.toml` is an explicit placeholder, not a real database ID. Before any deployment, create a separate D1 database in a verified free account and replace the placeholder with its actual ID. Do not add a payment method or enable paid services.

Apply the migration only to this new control-plane database:

```sh
npx wrangler d1 migrations apply snapdragon-cloud-control-plane --remote
```

Never use the production app's database.

## Deployment

Deploy only after reviewing the Cloudflare account's current plan and limits and replacing the placeholder D1 ID. Do not add a payment method or enable paid services. From this directory, `npx wrangler deploy` publishes the Worker and its static dashboard assets.

## Free-tier caveat

Cloudflare's free plan has usage limits and is not an uptime guarantee. Check current plan limits before deployment. This project does not promise zero downtime or unlimited usage.
