# SnapDragon Cloud — isolated foundation

This directory contains a separate Cloudflare Workers + Static Assets starter for the SnapDragon control plane.

## Safety boundary

- This is a new branch and a separate deployment target. It does not change `main`, the existing Android app, or the existing FastAPI backend.
- No production secrets, database credentials, or user data are included.
- The only API implemented in this foundation is `GET /health`.
- All other `/api/*` routes intentionally return 404. Admin authentication, user management, database access, and app integration are not implemented here yet.
- Do not connect real users or issue administrator invitations until authentication, persistence, authorization, and security tests are implemented and reviewed.

## Local development

Requires Node.js and npm:

```sh
cd cloudflare/platform
npm install
npm run dev
```

## Deployment

Deploy only after reviewing the Cloudflare account's current plan and limits. Do not add a payment method or enable paid services. From this directory, `npx wrangler deploy` publishes the Worker and its static dashboard assets.

## Free-tier caveat

Cloudflare's free plan has usage limits and is not an uptime guarantee. Check current plan limits before deployment. This project does not promise zero downtime or unlimited usage.
