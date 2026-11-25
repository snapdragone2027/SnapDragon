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

## Verification status

The Cloudflare platform CI workflow runs TypeScript type checking and D1 schema/immutable-audit checks. A passing run verifies those checks only; it is not a live Cloudflare deployment or end-to-end authentication test. Production activation still requires deployment review and runtime tests for unauthenticated redirect, authenticated access, logout/revocation, API denial, and backend-origin bypass prevention.
