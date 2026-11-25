# Central administrator session boundary

## What the Cloudflare Worker currently protects

The Cloudflare Worker is the only implemented web login portal for the control-plane dashboard. It validates the opaque HttpOnly session against D1 before returning non-portal HTML documents served by the same Worker origin. The login portal remains public so an administrator can authenticate; the requested same-origin path is restored after login.

All privileged Worker API handlers must continue to validate the session server-side. Hiding dashboard controls or checking a cookie only in browser JavaScript is not authorization.

## What this does not protect

This gate does not protect:
- the separate FastAPI service or its routes;
- pages hosted on another hostname/origin;
- direct requests to a backend origin that bypass the Worker;
- Android app screens or APIs merely because the app has logged into the Worker.

A browser cookie is scoped by its domain/path and security attributes. It is not automatically sent to unrelated origins. Do not copy the Worker cookie into another service or accept a client-supplied admin ID/header as proof of identity.

## Existing FastAPI security contract

The FastAPI admin authentication flow currently requires password, TOTP, a server-issued challenge, and proof from a registered device key. It issues its own access/refresh credentials and has its own session/revocation model. Do not silently replace this with the Worker email/password session: that would weaken the existing trust boundary and remove MFA/device proof.

## Safe integration direction

To make the Worker the browser-facing entry point for backend administration, the backend must be reachable only through a trusted private ingress or a narrowly scoped Worker-to-backend channel. The Worker must validate its D1 session and then create a short-lived, cryptographically authenticated service assertion containing at least issuer, audience, admin subject, expiry, unique token ID, and permitted scope. The backend must verify the signature, audience, expiry, replay policy, and scope; reject all direct unauthenticated admin requests; and log the authenticated actor. The signing key must exist only in server-side secret stores, never in the APK, browser, or repository.

Before enabling that bridge, the actual backend deployment/origin and ingress controls must be identified and verified. This repository contains a FastAPI Dockerfile and application code but no checked-in production deployment manifest or verified public backend origin. Therefore this PR intentionally does not invent an origin, create a public proxy, disable the existing MFA/device-bound authentication, or claim cross-origin SSO is active.

## Client capability dependency

The repository snapshot used for this rollout contains the Cloudflare dashboard and FastAPI service, but no Android application source or browser-side registered-device signing implementation. The FastAPI login contract requires a device UUID, a server-issued challenge, the challenge nonce, and a signature from the registered private key. A web form that collects only email/password (or even email/password/TOTP) cannot satisfy that proof.

Do not emulate device proof in JavaScript, generate a replacement key in an untrusted browser, or treat a TOTP-only login as equivalent to the registered-device contract. The actual trusted admin client must perform the challenge-signing operation with its protected device key. Only after that proof and MFA succeed should a one-time, server-to-server handoff establish the Worker HttpOnly session. The handoff code must be single-use, short-lived, audience-bound, and redeemed server-side; long-lived access/refresh tokens and private keys must never be placed in URLs or browser storage.

## Verification status

The Cloudflare platform CI workflow runs TypeScript type checking and D1 schema/immutable-audit checks. A passing run verifies those checks only; it is not a live Cloudflare deployment or end-to-end authentication test. Production activation still requires deployment review and runtime tests for unauthenticated redirect, authenticated access, logout/revocation, API denial, and backend-origin bypass prevention.

## Single-login rollout decision

The intended user experience is one administrator entry point, not independent logins on every page. The security authority for that entry point must be the FastAPI administrator identity because it already enforces password, TOTP, and registered-device proof. The Cloudflare email/password-only bootstrap login is not an equivalent assurance level and must not be treated as a federated administrator identity for the FastAPI service.

The current Worker `/api/admin/login` implementation also issues its 12-hour session after email/password verification only; it does not perform TOTP or registered-device proof. Therefore the Worker session is currently suitable only for the limited same-origin control-plane gate described above. It must not be used to authorize FastAPI administration or other high-impact operations. Before calling the Worker portal the single secure administrator login, replace or extend this login flow so the existing FastAPI MFA/device challenge is completed before the Worker session is issued.

The safe rollout sequence is:

1. Keep the current Worker same-origin page gate and its fail-closed behavior.
2. Deploy the FastAPI service behind a verified private/trusted ingress, with production trusted-host, database, Redis, rate-limit, MFA-encryption, backup, and monitoring configuration.
3. Add a browser-facing authentication handoff that completes the existing FastAPI challenge, password, TOTP, and registered-device proof. The handoff must not expose refresh tokens or private signing material to page JavaScript.
4. After successful factor verification, establish a Worker session through a server-to-server, signed, short-lived assertion. Bind the assertion to issuer, audience, admin subject, session, expiry, unique ID, and narrow scopes; enforce replay protection and revocation checks at the backend.
5. Route protected pages and API requests through the trusted entry point. Ensure the backend origin cannot be reached around that entry point, and ensure logout/revocation invalidates the federated session promptly.
6. Run browser and API end-to-end tests for successful login, missing/invalid MFA, unknown device, expired session, logout, revoked session, direct-origin bypass, cross-origin requests, and replayed assertions.

Until these prerequisites are implemented and tested, the product must describe the current state as a same-origin Worker page gate plus a separate FastAPI authentication system—not as completed single sign-on. No credentials, tokens, MFA codes, or private keys should be shared between origins through browser storage or query strings.
