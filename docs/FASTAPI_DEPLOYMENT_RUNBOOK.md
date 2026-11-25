# SnapDragon API deployment runbook

This runbook prepares a controlled deployment. It does **not** claim that the API is deployed or safe for public administrator access.

## Current deployment boundary

- Build context: `server/`; Dockerfile: `server/Dockerfile`. The Dockerfile COPY paths are relative to `server/`.
- Container command: `uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers`.
- Liveness: `GET /health`. This is not a database/Redis readiness check.
- The API is a separate trust boundary from the Cloudflare Worker. Do not treat the Worker cookie as an API credential.
- Do not create production admin accounts or issue enrollment invitations until every gate below has been verified.

## Required managed services

Provision these in the chosen hosting account, in the same region where possible:

1. A private managed PostgreSQL database with TLS and automated backups.
2. A managed Redis-compatible service with TLS (`rediss://`).
3. An HTTPS application ingress with a private/restricted origin, WAF, request limits, and access logs.
4. A secret manager for runtime configuration.

Do not expose PostgreSQL or Redis publicly. Do not use an ephemeral filesystem for application state.

## Runtime environment variables

Set these in the hosting provider's secret/environment settings, never in Git:

| Variable | Value |
|---|---|
| `SNAPDRAGON_ENV` | `production` |
| `SNAPDRAGON_TRUSTED_HOSTS` | Exact API hostname only, without scheme or path |
| `SNAPDRAGON_CORS_ORIGINS` | Exact HTTPS browser origins that truly need browser access; otherwise leave empty |
| `SNAPDRAGON_DATABASE_URL` | Managed PostgreSQL connection string with TLS required |
| `SNAPDRAGON_REDIS_URL` | Managed Redis TLS URL beginning `rediss://` |
| `SNAPDRAGON_RATE_LIMIT_HMAC_KEY` | URL-safe Base64 encoding of exactly 32 cryptographically random bytes |
| `SNAPDRAGON_MFA_ENCRYPTION_KEY` | URL-safe Base64 encoding of a separate 32 cryptographically random bytes |

Generate the two independent keys inside a trusted terminal or provider secret manager; do not send them in chat, commit them, reuse one for both purposes, or put them in the APK. Example generation command:

```sh
python -c 'import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("="))'
```

Run it twice and store each output directly in its matching secret field. Never paste the outputs into an issue, pull request, build log, or source file.

## Build and health verification

1. Build with `server/` as the Docker build context and `server/Dockerfile` as the Dockerfile path. Do not use the repository root as the context.
2. Confirm the container starts with the required environment variables and a non-root user.
3. Verify `GET /health` returns `{"status":"ok","service":"snapdragon-api"}`.
4. Verify production docs are disabled (`/docs`, `/redoc`, and `/openapi.json` must not expose API documentation).
5. Verify an untrusted Host header is rejected.
6. Verify production startup fails when trusted hosts, database, Redis, or either 32-byte key is missing or malformed.
7. Verify Redis uses TLS and PostgreSQL enforces TLS.
8. Confirm the public ingress cannot be bypassed to reach the origin directly.

## Database rollout

The ordered SQL files are:

1. `server/migrations/0001_admin_foundation.sql`
2. `server/migrations/0002_totp_enrollment_staging.sql`
3. `server/migrations/0003_admin_access_tokens.sql`
4. `server/migrations/0004_admin_enrollment_invitations.sql`

Before applying them, review the SQL and take a restorable backup. Apply in ascending order using a dedicated migration identity with schema ownership:

```sh
for migration in server/migrations/[0-9][0-9][0-9][0-9]_*.sql; do
  psql "$SNAPDRAGON_MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 -f "$migration"
done
```

The runtime database identity must not own schema/migration objects. Grant only reviewed minimum privileges. In particular, deny ordinary UPDATE, DELETE, and TRUNCATE on the append-only audit table to the runtime role. Test restore from backup before production.

## Administrator enrollment and client gate

- No admin account is seeded by migrations.
- Invitation issuance is an operator-only script; do not expose it as a public route.
- The Android client must create and retain an Ed25519 or P-256 private key in Android Keystore and sign the documented one-time device challenges. Never simulate this in JavaScript or ship private keys.
- Login requires password, TOTP, and registered-device proof. Refresh requires fresh device proof and rotates credentials.
- Verify session revocation, challenge replay rejection, rate limits, audit writes, and fail-closed behavior end to end.
- Keep the Cloudflare Worker session separate until a reviewed, short-lived, single-use server-to-server handoff is implemented and tested. Cookies do not cross unrelated origins.

## Production release gates

Do not announce SSO or enable public administrator access until all are true:

- [ ] Android source/client implementation for secure device-key signing is available and reviewed.
- [ ] API is deployed behind HTTPS/WAF with private/restricted origin.
- [ ] PostgreSQL and Redis are private, TLS-enabled, backed up, and monitored.
- [ ] Runtime secrets are configured in a secret manager and are not present in Git or image layers.
- [ ] Database migrations and least-privilege runtime grants are verified.
- [ ] Two individually identifiable administrator accounts are enrolled through the controlled process.
- [ ] End-to-end login, MFA, device proof, refresh rotation, logout/revocation, replay rejection, rate limiting, and audit tests pass.
- [ ] Cloudflare-to-API handoff (if cross-origin SSO is required) has issuer/audience/expiry/one-time-use/revocation checks and private ingress enforcement.
- [ ] Backup restoration, alerting, incident response, and security review are complete.

CI passing is necessary but is not a live deployment, penetration test, or production security certification.
