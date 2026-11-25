# SnapDragon administrator API contract

This contract describes the independent API on the `architecture/independent-platform` branch. It is not a deployment declaration. All routes require HTTPS at the production ingress; every response is marked `Cache-Control: no-store` by the API middleware.

## Enrollment (no existing administrator session)

### `POST /admin/enrollment/redeem`

Redeem a single-use invitation delivered out of band. The invitation email determines the account email.

Request JSON:
- `invitation_token`: one-time operator-issued token.
- `password`: 12–1024 characters.
- `device_label`: 1–120 characters.
- `public_key_pem`: registered Ed25519 or P-256 public key in PEM form.

Success: HTTP 201 with `admin_user_id`, `device_id`, one-time `provisioning_uri`, `challenge_id`, `challenge_nonce`, `challenge_expires_at`, and `next_step`.

The provisioning URI contains the TOTP secret. Display it only during enrollment, do not persist it in client logs or analytics, and do not cache it. The API stores only encrypted TOTP material.

### `POST /admin/enrollment/challenge`

Renew the initial proof challenge after expiry while enrollment is still eligible.

Request JSON:
- `admin_user_id`: UUID.
- `device_id`: UUID.

Success: HTTP 200 with `challenge_id`, `challenge_nonce`, and `challenge_expires_at`. This route is rate-limited and only accepts a pending administrator, its active registered device, and a non-expired staged TOTP enrollment.

### `POST /admin/enrollment/complete`

Activate the pending account after proof of possession and MFA.

Request JSON:
- `admin_user_id`, `device_id`, `challenge_id`: UUID strings.
- `challenge_nonce`: base64url nonce from the challenge response.
- `device_signature`: base64url signature made by the enrolled device key over the challenge protocol message.
- `totp_code`: current six-digit authenticator code.

Success: HTTP 200 `{"activated": true}`. The challenge is single-use. A successful activation is committed with an audit event.

## Administrator authentication

### `POST /admin/auth/challenge`

Request JSON: `email`, `device_id`.

Success: HTTP 200 with `challenge_id`, `nonce`, `expires_at`. Only active administrator/device pairs receive a challenge.

### `POST /admin/auth/login`

Request JSON: `email`, `password`, `totp_code` (six digits), `device_id`, `challenge_id`, `challenge_nonce`, `device_signature`.

Success: HTTP 200 with `access_token`, `token_type` (`Bearer`), `access_expires_at`, `refresh_token`, `refresh_expires_at`, and `session_id`. Tokens are returned only after transaction commit.

### `POST /admin/auth/refresh/challenge`

Request JSON: `refresh_token`.

Success: HTTP 200 with `challenge_id`, `nonce`, `expires_at`, bound to the active session and registered device.

### `POST /admin/auth/refresh`

Request JSON: `refresh_token`, `challenge_id`, `challenge_nonce`, `device_signature`.

Success: HTTP 200 with a rotated credential pair and expiry timestamps. Refresh-token replay revokes the token family.

### `POST /admin/auth/logout`

Requires `Authorization: Bearer <access_token>`.

Success: HTTP 200 `{"revoked": true|false}`. Session revocation takes effect immediately after commit.

## Protected identity

### `GET /admin/me`

Requires `Authorization: Bearer <access_token>`.

Success: HTTP 200 with `admin_user_id`, `session_id`, `device_id`, and `role`. It exposes no credentials or personal profile fields.


## Administrator audit history

### `GET /admin/audit`

Requires `Authorization: Bearer <access_token>`. Returns a bounded page of audit metadata ordered newest first. Optional query parameters: `limit` (1–100, default 50) and `offset` (0–10000, default 0). The response deliberately omits source IP addresses and free-form event details. This is read-only and does not mutate the append-only audit log.

## Common failure behavior

- `400`: invalid, expired, or already-used invitation.
- `401`: rejected authentication, device proof, challenge, or enrollment proof.
- `409`: enrollment state conflict.
- `429`: rate limit exceeded; honor `Retry-After`.
- `503`: required database, Redis, or security configuration unavailable; fail closed.
- `422`: request validation failed.

Clients must not distinguish account existence using detailed login errors. Never log passwords, invitation/access/refresh tokens, TOTP values or secrets, recovery codes, private keys, or device signatures.

## Client integration requirements

- Keep private device keys in Android Keystore (hardware-backed where available); never send or store private keys on the server.
- Store refresh credentials only in platform-protected storage. Keep access credentials in memory where practical.
- Treat a changed device as a new enrollment/recovery event; do not copy private keys between devices.
- Use the same API contract for both administrators. Both accounts receive the same `platform_admin` role; do not implement a hidden super-admin role in the client.
- The client is not an authorization boundary. Enforce authorization and audit requirements on the server.
- Do not ship API secrets, database credentials, Redis credentials, or MFA encryption keys in either APK.

## Current scope exclusions

This API does not yet expose user-management, app-content, announcements, push-notification, APK-release, download-statistics, device-revocation, or audit-query management endpoints. Do not render those controls as operational in the admin client until their server-side authorization, audit, and tests are implemented.
