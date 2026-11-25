# SnapDragon API (initial scaffold)

This is the new, independent SnapDragon API service. It does not connect to legacy SnapTube administration, databases, credentials, or endpoints.

## Current status
- FastAPI application scaffold.
- Liveness endpoint: `GET /health`.
- Automated tests and GitHub Actions CI.
- Administrator security foundations include Argon2id password hashing, TOTP enrollment primitives, trusted-device proof challenges, refresh-session rotation/revocation, append-only audit storage, and short-lived opaque access-token storage with live parent-session/device checks.
- A fail-closed request-scoped PostgreSQL connection dependency, administrator login-factor service, and session orchestration primitives now exist. The login service checks the active account and Argon2id password, requires encrypted TOTP plus a registered-device challenge signature, consumes the TOTP step and challenge, and applies shared Redis throttling that fails closed. Session orchestration creates short-lived access tokens and opaque refresh tokens, requires a fresh registered-device proof for refresh, rotates refresh sessions, and supports per-session/global logout. All operations require a caller-owned database transaction; callers must commit successful operations before returning raw credentials and preserve replay-triggered family revocation.
- The protected `GET /admin/me` route is wired to the strict Bearer verifier and returns only the authenticated administrator/session/device identifiers. This is a narrow identity-check endpoint, not a management console.
- Initial administrator enrollment primitives now validate and register one Ed25519/P-256 public device key for a pending account, stage encrypted TOTP, verify the first code, and activate the account only when both MFA and a non-revoked device are present. The completion service requires the caller to roll back if the final activation step fails; callers own the transaction. These primitives are not yet exposed as HTTP routes.
- Single-use administrator invitation primitives now generate high-entropy `sd_inv_` tokens, persist only SHA-256 digests, enforce email normalization and bounded expiry, and atomically consume an unexpired token once. These are repository/service primitives only: no public invitation or signup route exists. Initial issuance must remain a controlled operator action; invitation consumption and pending-account creation must share one database transaction.
- Runtime security providers are implemented in `app/runtime_security.py`: 32-byte HMAC and AES-256 keys are loaded from secret-manager-injected environment variables, and a bounded Redis client is provided. Production Redis requires `rediss://`. These providers do not provision secrets or Redis themselves; authentication routes still need to inject and use them.
- Login challenge issuance, login/refresh/logout HTTP routes, broader route-level authorization, production database/Redis/secret-manager provisioning, HTTP invitation/device/MFA enrollment routes, production database/Redis/secret-manager provisioning, and client integration remain unfinished. Do not treat authentication as available until the complete flow is wired and tested.

## Runtime security configuration
- `SNAPDRAGON_REDIS_URL`: Redis URL; use `rediss://` in production.
- `SNAPDRAGON_RATE_LIMIT_HMAC_KEY`: URL-safe Base64 encoding of exactly 32 random bytes.
- `SNAPDRAGON_MFA_ENCRYPTION_KEY`: URL-safe Base64 encoding of exactly 32 random bytes.
- Inject these values from a secret manager at runtime. Never commit them, print them, or embed them in either APK.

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
