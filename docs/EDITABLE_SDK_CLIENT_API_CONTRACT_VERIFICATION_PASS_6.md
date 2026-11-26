# SnapDragon Client API Contract Verification — Pass 6

Date: 2026-11-26
Branch: `admin/dashboard-update-release`

Source reviewed:
- `cloudflare/platform/src/index.ts`
- `cloudflare/platform/src/client-auth.ts`
- `cloudflare/platform/src/client-content.ts`
- `cloudflare/platform/wrangler.toml`

This was source inspection only. No Worker deployment, D1 mutation, secret change, or APK modification occurred.

## Authentication contract

### Request email code
`POST /api/client/auth/request-code`
JSON:
`{"email":"user@example.com","display_name":"Optional name"}`

- Email syntax validated; max 254 chars.
- Optional display name max 80 chars.
- Code is six decimal digits.
- Code expires after 10 minutes.
- At most one unconsumed challenge per email per 60 seconds.
- Failed delivery consumes the challenge and returns `email_delivery_failed` (503).
- Missing RESEND_API_KEY, RESEND_FROM, or BOOTSTRAP_SECRET returns `email_auth_unavailable` (503).
- Other relevant errors: `invalid_request` (400).

### Verify code
`POST /api/client/auth/verify-code`
JSON:
`{"email":"user@example.com","code":"123456"}`

- Exactly six decimal digits.
- Challenge is one-time and expires after 10 minutes.
- Five failed attempts consume the challenge.
- Invalid/expired code: `code_invalid_or_expired` (400).
- Suspended account: `account_unavailable` (403).
- Success returns `access_token`, `token_type: "Bearer"`, `expires_in: 2592000`, and user fields.
- Server stores only the SHA-256 hash of the opaque token.
- Session expires after 30 days. No refresh route exists in the reviewed client auth source.

### Session
- `GET /api/client/auth/me` with `Authorization: Bearer <token>`.
- `POST /api/client/auth/logout` with the same bearer header.
- Missing/invalid/expired/revoked session returns `unauthorized` (401) on `/me`.
- Logout returns `{"status":"ok"}`, including when no matching token is supplied.

## Device contract

`POST /api/client/devices/register`, bearer required.

JSON:
`{"device_key":"<random per-install key>","device_label":"Optional label","app_version":"Optional version"}`

- device_key length 32–256 chars.
- device_label max 80 chars.
- app_version max 32 chars.
- Invalid input: `invalid_device` (400).
- Unavailable or assigned-to-another-user device: `device_unavailable` (409).
- Server hashes device_key and stores no raw device key.
- Client must generate a cryptographically random per-install key and persist it securely. Do not use IMEI, serial number, advertising ID, or other hardware identifiers.

## Feed, notification and ads boundaries

- `GET /api/client/feed`: bearer required; returns platform campaigns, notifications and optional latest release.
- Latest release lookup is hard-coded to application_id `com.snapdragon.client`.
- `POST /api/client/notifications/{id}/read`: bearer required.
- `GET /api/client/ads/config`: bearer required; returns a separate platform mediation config.

The client integration must not wire this mediation config into, replace, or modify existing SDK ad IDs, placements, consent, subscriptions, or monetization. Existing provider/media/extractor routes remain outside this API.

## CORS and native Android requests

The Worker adds CORS headers only when the request Origin exactly matches `DASHBOARD_ORIGIN`. Requests without an Origin header are not rejected by this CORS wrapper. A native Android HTTP client does not need browser CORS handling. Do not change DASHBOARD_ORIGIN as part of this client integration.

## Package identity blocker

The editable APK's actual package is `com.snaptube.premium`; Worker release lookup currently selects only `com.snapdragon.client`. Keep the APK package unchanged. Optional release metadata must remain absent until a reviewed server-side compatibility approach is approved and implemented separately.

## Client implementation requirements

1. Use HTTPS base URL `https://snapdragon-cloud-platform-2026.bbtt77290.workers.dev`.
2. Keep the auth/session implementation isolated from YouTube/Google account code.
3. Never log email codes, bearer tokens, device keys, or Authorization headers.
4. Store bearer token encrypted using Android Keystore-backed encryption; store only ciphertext in app preferences.
5. Generate a random 32-byte per-install device key and persist it in the same protected storage.
6. Handle the API errors above explicitly and allow retry without leaking secrets.
7. Do not add any refresh-token behavior; re-authenticate after session expiry.
8. Keep feed/release/ads optional and separate from the existing media, extractor, update, push and ad systems.

## Status

The Worker contract is now source-reviewed for the routes listed above. The Android screen and runtime integration are not implemented yet. No APK, server, D1, secret, signing, or production release state has changed.
