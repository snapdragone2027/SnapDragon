# SnapDragon API (initial scaffold)

This is the new, independent SnapDragon API service. It does not connect to legacy SnapTube administration, databases, credentials, or endpoints.

## Current status
- FastAPI application scaffold.
- Liveness endpoint: `GET /health`.
- Automated tests and GitHub Actions CI.
- Administrator security foundations include Argon2id password hashing, TOTP enrollment primitives, trusted-device proof challenges, refresh-session rotation/revocation, append-only audit storage, and short-lived opaque access-token storage with live parent-session/device checks.
- A fail-closed request-scoped PostgreSQL connection dependency, administrator login-factor service, and session orchestration primitives now exist. The login service checks the active account and Argon2id password, requires encrypted TOTP plus a registered-device challenge signature, consumes the TOTP step and challenge, and applies shared Redis throttling that fails closed. Session orchestration creates short-lived access tokens and opaque refresh tokens, requires a fresh registered-device proof for refresh, rotates refresh sessions, and supports per-session/global logout. All operations require a caller-owned database transaction; callers must commit successful operations before returning raw credentials and preserve replay-triggered family revocation.
- The protected `GET /admin/me` route is wired to the strict Bearer verifier and returns only the authenticated administrator/session/device identifiers. This is a narrow identity-check endpoint, not a management console.
- Runtime security-provider wiring is not yet implemented: the current settings loader does not load the Redis URL or HMAC/AES keys, and no Redis client factory exists. The login service accepts these dependencies by injection and fails closed if Redis throttling fails. Do not deploy or expose login routes until runtime providers are implemented and tested.
- Login challenge issuance, login/refresh/logout HTTP routes, broader route-level authorization, production database/Redis/secret-manager provisioning, administrator/device enrollment, and client integration remain unfinished. Do not treat authentication as available until the complete flow is wired and tested.

## Runtime security configuration
Runtime secret variables are planned but are not currently read by the application. Once the provider layer is implemented, Redis and encryption keys must be injected from a secret manager at runtime; never commit, print, or embed them in either APK.

## Run locally
```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

OpenAPI docs are available at `/docs` while the service is running.

## Production requirements before deployment
Apply migrations in order to a managed PostgreSQL database, use HTTPS ingress and secret-manager/environment injection, and configure backups and monitoring. Authentication routes must be integrated with strict authorization checks, operational rate limits, and reviewed transaction boundaries before deployment. Never put credentials in source control or in either APK. Do not expose this scaffold publicly as a production admin API.
