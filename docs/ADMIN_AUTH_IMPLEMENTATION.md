# SnapDragon Admin Authentication — Implementation Blueprint

Status: design gate only. This document does not enable an endpoint, create an administrator, or claim that authentication is deployed.

## Required outcome

- Two separate administrator identities, each with an individual login and mandatory MFA.
- Both identities receive the same explicit `platform_admin` role and the same permissions. No shared account and no client-selected role.
- Admin access is for managing SnapDragon service data only. It is not remote control of a user's phone.
- The legacy SnapTube backend, accounts, credentials, and control panel are out of scope.

## Components and storage

Use managed PostgreSQL for durable identity/session/audit state and a shared Redis-compatible store for distributed abuse controls. Keep both private to the service network. Use a managed secret manager for signing keys and encryption keys.

Suggested relational records:

- `admin_users`: immutable UUID, unique normalized login, password hash (Argon2id), role constrained to `platform_admin`, enabled flag, created/updated timestamps.
- `admin_mfa`: admin UUID, MFA method, encrypted TOTP secret or passkey credential metadata, verified timestamp. Encryption key lives outside the database.
- `admin_recovery_codes`: admin UUID, one-way hash per single-use code, consumed timestamp.
- `admin_devices`: device UUID, admin UUID, public key, key algorithm, enrollment/revocation timestamps, last-seen metadata. Never store the device private key.
- `admin_sessions`: session UUID, admin UUID, hashed refresh-token family/identifier, created/rotated/expiry/revocation timestamps, device UUID, risk metadata.
- `admin_challenges`: one-time nonce hash, device UUID, expiry and consumed timestamp; enforce atomic consume to prevent replay.
- `admin_audit_events`: append-only event UUID, actor UUID, event type, target type/ID, timestamp, request correlation ID, redacted metadata. No passwords, MFA codes, raw tokens, private keys, or recovery codes.

## Authentication flow

1. Provision exactly two accounts through a one-time, audited operator process after deployment prerequisites are met. Do not expose public self-registration.
2. Verify password using a maintained Argon2id implementation with parameters calibrated on deployment hardware. Apply account/IP/device throttles in a shared store.
3. Require MFA on every new login; prefer passkeys (WebAuthn) where supported, otherwise TOTP with encrypted secret storage. Recovery codes are single-use and stored only as hashes.
4. Issue a short-lived access credential and an opaque high-entropy refresh token. Store only a keyed hash or cryptographic hash of refresh tokens; rotate on every use, detect reuse, revoke the token family on reuse, and support per-device/global logout.
5. Require an enrolled device proof for privileged sessions. Generate a per-install asymmetric key in Android Keystore; private key never leaves the device. The server issues a short-lived random challenge; the device signs a domain-separated payload including challenge, HTTP method, canonical path, body digest, session ID, and timestamp. Verify signature, expiry, session/device binding, and atomically consume the nonce.
6. Android Keystore keys can be invalidated or lost; provide a separately authenticated re-enrollment/recovery path with audit and step-up MFA. Attestation is a risk signal, never the only factor.
7. Authorize every request on the server. Reject unknown roles, disabled accounts, revoked sessions/devices, expired challenges, stale timestamps, reused nonces, and unavailable authorization dependencies (fail closed).
8. Require fresh step-up MFA for admin-account changes, key rotation, release publication, security configuration changes, and destructive operations.

## Abuse controls and observability

- Enforce distributed limits by IP, account, device, route, and global capacity at the CDN/WAF or gateway; use Redis/shared counters for application coordination.
- Use progressive delays and alerting for credential stuffing, MFA fatigue, challenge replay, refresh-token reuse, unusual device enrollment, and repeated authorization failures.
- Append an audit event for successful and failed authentication, MFA, recovery, device enrollment/revocation, session revocation, permission changes, and every administrative mutation.
- Redact logs and audit metadata. Never record secrets or full authorization headers.
- Keep security event logs and backups outside the application host; test restore and incident revocation procedures.

## API implementation sequence

1. Select and provision hosting, private PostgreSQL, shared Redis, secret manager, HTTPS ingress, and managed WAF/DDoS edge.
2. Add migrations and repository/service layers; test constraints and transaction behavior.
3. Implement password/MFA primitives with maintained libraries and known test vectors; no custom cryptography.
4. Implement session rotation/revocation and atomic one-time challenges.
5. Implement Android device enrollment/proof-of-possession and recovery.
6. Add authorization dependencies and only then expose narrowly scoped admin routes.
7. Add integration tests for concurrent refresh rotation, replay, account lockout, MFA recovery, device revocation, audit completeness, and fail-closed behavior.
8. Conduct independent security review and penetration test before public deployment.

## Release blockers

Do not create real admin accounts, expose admin routes, or publish the API until all infrastructure dependencies, migrations, MFA/session/device flows, audit storage, backups, monitoring, and edge protections are deployed and verified. GitHub CI status is not a production security certification.
