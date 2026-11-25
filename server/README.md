# SnapDragon API (initial scaffold)

This is the new, independent SnapDragon API service. It does not connect to legacy SnapTube administration, databases, credentials, or endpoints.

## Current status
- FastAPI application scaffold.
- Liveness endpoint: `GET /health`.
- Automated tests and GitHub Actions CI.
- Administrator security foundations include Argon2id password hashing, TOTP enrollment primitives, trusted-device proof challenges, refresh-session rotation/revocation, append-only audit storage, and short-lived opaque access-token storage with live parent-session/device checks.
- A fail-closed request-scoped PostgreSQL connection dependency, administrator login-factor service, and session orchestration primitives are wired into the authentication routes. The login service checks the active account and Argon2id password, requires encrypted TOTP plus a registered-device challenge signature, consumes the TOTP step and challenge, and applies shared Redis throttling that fails closed. Session orchestration creates short-lived access tokens and opaque refresh tokens, requires a fresh registered-device proof for refresh, rotates refresh sessions, and supports per-session/global logout. All operations require a caller-owned database transaction; callers must commit successful operations before returning raw credentials and preserve replay-triggered family revocation.
- The protected `GET /admin/me` route is wired to the strict Bearer verifier and returns only the authenticated administrator/session/device identifiers. This is a narrow identity-check endpoint, not a management console.
- Initial administrator enrollment is exposed through `POST /admin/enrollment/redeem`, `POST /admin/enrollment/challenge`, and `POST /admin/enrollment/complete`. The renewal route issues a new 120-second device challenge only while the account is pending, the registered device remains active, and the staged encrypted TOTP enrollment has not expired; it is rate-limited and audited. Redemption requires a controlled one-time invitation, hashes the password with Argon2id, registers one Ed25519/P-256 device key, stages encrypted TOTP, and returns a one-time provisioning URI plus a pending-account device challenge. Completion verifies the device signature before consuming the challenge, verifies TOTP, activates the account, and commits the audit event. Invitation issuance remains operator-only and is not exposed as public API.
- Single-use administrator invitation primitives generate high-entropy `sd_inv_` tokens, persist only SHA-256 digests, enforce email normalization and bounded expiry, and atomically consume an unexpired token once. Initial issuance is available only through `scripts/issue_admin_invitation.py` from a trusted operator shell, gated by `SNAPDRAGON_ALLOW_INVITATION_ISSUANCE=1` and a staging/production environment check; it requires explicit typed confirmation, writes an audit event, commits before showing the token once, and does not create a public invitation endpoint. Invitation consumption and pending-account creation share one database transaction.
- Runtime security providers are implemented in `app/runtime_security.py`: 32-byte HMAC and AES-256 keys are loaded from secret-manager-injected environment variables, and a bounded Redis client is provided. Production Redis requires `rediss://`. The authentication routes inject these dependencies and fail closed when required services are unavailable.
- HTTP authentication routes are now mounted: `POST /admin/auth/challenge`, `POST /admin/auth/login`, `POST /admin/auth/refresh/challenge`, `POST /admin/auth/refresh`, and `POST /admin/auth/logout`. Challenge issuance is rate-limited; login requires password + TOTP + a registered-device signature; refresh requires a fresh device proof and rotates the refresh token; logout revokes the current session. Successful credentials are returned only after commit, and failed login transactions roll back. The API CI run for the latest changes must pass before these routes are considered verified.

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
