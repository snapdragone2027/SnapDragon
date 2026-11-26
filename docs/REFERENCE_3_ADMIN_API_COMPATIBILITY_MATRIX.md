# Reference 3 — Admin Android ↔ Worker API Compatibility Matrix

Branch: `admin/dashboard-update-release`  
Repository: `xo6000/SnapDragon`  
Review type: static source-to-source contract audit. No live deployment or runtime request was performed.

## Scope

This matrix compares the editable SnapDragon Admin Android source with the Worker source in this branch. It does not authorize a production deployment, schema migration, credential rotation, or merge to `main`.

## Executive result

The basic password login, first-admin bootstrap, password-reset, protected identity, logout, and generic management routes have corresponding Worker handlers. There are two material contract defects:

1. The Android enrollment client calls three routes under `/admin/enrollment/*`; this Worker branch implements a different invitation/bootstrap flow under `/api/admin/bootstrap-invite`, `/api/admin/bootstrap`, and `/api/admin/enroll`. These are not interchangeable protocols.
2. Android's `refresh()` treats the existing access token as a refresh token and calls `GET /api/admin/me`. The Worker only validates the existing session there; it does not rotate credentials or issue a new token.

Do not paper over either defect by weakening device proof or inventing refresh credentials. Select and implement one coherent server/client protocol after reviewing the security and product requirements.

## Route compatibility

| Android method | Android request | Worker handler in this branch | Result |
|---|---|---|---|
| `AdminAuthApi.bootstrap()` | `POST /api/admin/bootstrap`; JSON `email,password`; header `X-SnapDragon-Bootstrap` | `admin-auth.ts` bootstrap handler; checks bootstrap secret, creates first admin + session + audit event | **Path and input align.** Worker returns `access_token,session_id,expires_in_seconds`; Android parses these. |
| `AdminAuthApi.login()` | `POST /api/admin/login`; JSON `email,password` | `admin-auth.ts` login handler; password verification, throttle, session + audit event | **Path and input align.** Worker returns one access token, session ID, and 12-hour expiry. |
| `AdminAuthApi.requestPasswordReset()` | `POST /api/admin/password-reset/request`; JSON `email` | Same route in `admin-auth.ts`; sends one-time code through configured Resend binding | **Path and input align.** Delivery depends on Worker email configuration. |
| `AdminAuthApi.confirmPasswordReset()` | `POST /api/admin/password-reset/confirm`; JSON `email,code,new_password` | Same route; validates one-time code, changes password, revokes existing sessions | **Path and input align.** |
| `AdminEnrollmentApi.redeem()` | `POST /admin/enrollment/redeem`; JSON `invitation_token,password,device_label,public_key_pem`; expects admin/device IDs, TOTP URI, challenge | No matching route. Worker has `POST /api/admin/bootstrap-invite`, `/api/admin/bootstrap`, and `/api/admin/enroll` with different bodies and state transitions | **Incompatible.** Android enrollment cannot complete against this Worker contract. |
| `AdminEnrollmentApi.complete()` | First calls `POST /admin/enrollment/challenge`, then `POST /admin/enrollment/complete`; expects device signature + TOTP activation | No matching challenge or completion routes in `admin-auth.ts` | **Incompatible.** No device-bound enrollment proof/TOTP activation is implemented by these Worker routes. |
| `AdminSessionApi.refresh()` | `GET /api/admin/me` with value named refresh token; reuses same token as access and refresh | `GET /api/admin/me` only validates the bearer session and returns admin + session ID | **Incorrect semantics.** No refresh endpoint, rotation, separate refresh token, or refresh expiry exists in this Worker branch. |
| `AdminSessionApi.logout()` | `POST /api/admin/logout` with bearer token | Same route; revokes matching session and returns `{status:"ok"}` | **Compatible.** Android's status check matches. |
| `AdminManagementApi.list(kind)` | `GET /api/admin/{kind}?limit=100` | `admin-management.ts` supports `users,devices,ads,notifications,releases`; `admin-auth.ts` separately supports `services` and `audit` | **Compatible for the five generic kinds.** Do not assume the generic parser applies to services/audit response shapes. |
| `AdminManagementApi.create(kind)` | `POST /api/admin/{kind}`; JSON varies by kind | Generic create handler supports the five kinds and returns `{status:"ok",id}` | **Route/response compatible; payloads must follow server validation.** Device creation requires `device_key`; release creation requires application/version/HTTPS APK URL/SHA-256. |
| `AdminManagementApi.setStatus(kind,id,status)` | `PATCH /api/admin/{kind}/{id}`; JSON `status` | Generic PATCH handler supports status transitions for the five kinds | **Compatible for allowed status values only.** Invalid values return 400; unknown IDs return 404. |
| Admin ad-mediation configuration | `GET/PATCH /api/admin/ads/config` | `admin-management.ts` validates and stores the config in D1 | **Worker route exists.** Confirm Android caller and payload model separately before declaring end-to-end compatibility. |
| Admin services | `GET/POST /api/admin/services` | `admin-auth.ts` protects and handles GET/POST | **Worker route exists.** Response shape differs from generic management list/create methods. |
| Admin audit | `GET /api/admin/audit` | `admin-auth.ts` returns bounded audit events and cursor/offset pagination | **Worker route exists.** Android must parse `events` and pagination fields, not a generic kind array. |

## Important schema and behavior details

### Enrollment protocol mismatch

The Android implementation requires:
- an invitation token, password, device label, and Android Keystore public key;
- a staged TOTP provisioning URI;
- a fresh server challenge;
- a device signature and six-digit TOTP before activation.

The Worker implementation on this branch instead supports:
- `bootstrap-invite`: first-admin invitation token, protected by the configured bootstrap secret and dashboard Origin;
- `bootstrap`: creates the first admin and a 12-hour bearer session;
- `enroll`: consumes an invitation to create an admin record, but does not register a device key, stage TOTP, issue a challenge, or return a session.

The two flows must not be mixed. The existing `docs/ADMIN_API_CONTRACT.md` describes a stronger route family but explicitly identifies a different branch and is not proof that those routes exist here.

### Session model mismatch

The Worker stores a hash of one opaque bearer token in `platform_sessions`, with a 12-hour expiry. `/api/admin/me` validates that same token. There is no implemented refresh-token family or rotation endpoint in the inspected Worker source. Android currently labels the same token as both access and refresh credentials and fabricates a new 12-hour client-side expiry after `/me` succeeds. That must be corrected before relying on automatic session refresh.

### Error handling note

The Android HTTP wrappers throw `AdminApiException(status)` for non-2xx responses and discard the Worker JSON error body. This does not create a route mismatch, but it makes server-side validation and setup failures harder to diagnose in the Admin UI. A later client change can safely parse a bounded, non-sensitive error code without logging credentials or response secrets.


### Additional confirmed blocker: Android token storage rejects Worker-issued tokens

The Worker `createOpaqueToken()` returns 32 random bytes encoded as unpadded base64url, which is 43 characters and has no `sd_rt_` prefix. The Worker uses that value as the bearer token and its middleware accepts 40–64 base64url characters.

Android's `RefreshTokenStore.save()` accepts only values beginning with `sd_rt_` and having length 60–128. `AdminAuthApi.credentials()` currently assigns the Worker access token to `refreshToken`, and `MainActivity` immediately persists that value through `RefreshTokenStore.save()` after login/bootstrap. Therefore the current Android login callback will reject the Worker-issued token at local persistence, before the authenticated screen is established. This is a deterministic source-level contract mismatch, not a runtime test result.

Do not fix this by merely adding a prefix client-side: the server hashes and validates the exact opaque token, and a client-invented prefix would be a different credential. The token format and separate access/refresh semantics must be designed together on both sides.

### Additional confirmed mismatch: audit page-size validation

Android's `AdminAuditApi.listEvents()` permits `limit` values 1–100. Worker `/api/admin/audit` accepts only 1–50. The default Android value (50) is compatible, but callers requesting 51–100 receive HTTP 400. Align the client maximum with the server or deliberately change and test the server bound.

## Safe implementation sequence

1. Confirm the intended administrator enrollment policy: retain the device-bound challenge + TOTP flow, or explicitly approve the simpler invite/bootstrap flow. Do not silently downgrade.
2. Write one canonical API contract for the chosen flow, including exact paths, request JSON, response JSON, expiry semantics, replay behavior, and error codes.
3. Implement the server routes and D1 schema/migrations first, with tests for one-time invitation use, challenge expiry/replay, device proof, MFA, throttling, audit atomicity, and session revocation.
4. Update the Android API clients to that exact contract. Implement real refresh rotation or remove the refresh-token abstraction; never reuse an access token under a different name.
5. Add contract tests that compare Android request/response models with Worker handlers.
6. Verify required D1 migrations and deployment ownership before any release. Do not deploy from this audit.

## Files inspected

- `admin-android/app/src/main/java/com/snapdragon/admin/network/AdminEnrollmentApi.kt`
- `admin-android/app/src/main/java/com/snapdragon/admin/network/AdminAuthApi.kt`
- `admin-android/app/src/main/java/com/snapdragon/admin/network/AdminSessionApi.kt`
- `admin-android/app/src/main/java/com/snapdragon/admin/network/AdminManagementApi.kt`
- `cloudflare/platform/src/admin-auth.ts`
- `cloudflare/platform/src/admin-management.ts`
- `cloudflare/platform/src/index.ts`
- `docs/ADMIN_API_CONTRACT.md` (reference comparison only; not the active Worker implementation)

## Change record

This document is an audit artifact only. No application source, Worker runtime source, secrets, D1 data, migrations, or deployed services were changed.
