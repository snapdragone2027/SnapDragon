# SnapDragon Independent Platform Plan

## Goal
Build an independently operated SnapDragon platform with three components:
1. SnapDragon Android client.
2. SnapDragon API/server and database.
3. A separate SnapDragon Admin Android app for two named administrators with equal permissions.

The old SnapTube administrator and old control panel must not be part of the new runtime path. The new system must use newly created SnapDragon-owned credentials, endpoints, database records, signing/deployment secrets, and administrator accounts.

## GitHub-only project workflow
All source changes, reviews, version history, CI builds, and release artifacts are managed in the `xo6000/SnapDragon` GitHub repository. GitHub Actions can test and package code. GitHub itself is not a production application server: a live API requires a separately provisioned hosting runtime and database. Deployment credentials must be stored as GitHub Actions secrets and never committed.

## Target architecture
```
SnapDragon Android app
        | HTTPS + authenticated API
        v
SnapDragon API (new deployment)
        | service layer
        v
SnapDragon database
        ^
        | HTTPS + individual admin sessions
SnapDragon Admin app (separate APK)
        |-- Administrator A (full admin role)
        |-- Administrator B (full admin role)
```

Both administrators have the same explicit role and capabilities, but separate accounts and separate MFA credentials. Every privileged action is attributed to its actor in an immutable audit log. Either account can be disabled or have sessions revoked independently.

## Functional areas to inventory and rebuild
These are candidate areas to verify against the APK and any authorized documentation; their presence in an APK does not prove that a live backend feature is active:
- Remote application configuration and feature flags.
- Push notification registration and delivery.
- Advertisement configuration and placements.
- App version/update metadata.
- Download-related app settings and user-facing configuration.
- User/account support and moderation operations, where the client actually exposes them.
- Operational health, audit history, and administrator account management.

Do not assume the old provider's private endpoints, credentials, databases, or admin access are available or authorized. Reimplement equivalent product behavior behind new SnapDragon-owned APIs. Do not proxy new users through the old admin or old service.

## Initial API contract (to implement and version)
- `GET /v1/app/config` — public, versioned client configuration.
- `POST /v1/devices/register` — register an app installation and push token.
- `GET /v1/app/release` — current release metadata and minimum supported version.
- `POST /v1/admin/auth/login` — individual administrator authentication.
- `POST /v1/admin/auth/logout` — revoke current session.
- `GET /v1/admin/overview` — operational summary.
- `GET|PUT /v1/admin/settings` — read/update approved application settings.
- `GET|POST /v1/admin/notifications` — manage notification campaigns.
- `GET|POST|PATCH /v1/admin/ads` — manage ad configuration.
- `GET /v1/admin/audit-log` — review attributed administrative actions.

Every admin endpoint must enforce server-side authorization; hiding UI controls is not authorization. Validate input, rate-limit authentication, use short-lived sessions/rotating refresh credentials, and require re-authentication for sensitive changes. Never embed server secrets in either APK.

## Security and cutover requirements
- New server, database, API hostname, signing/deployment secrets, and administrator identities.
- HTTPS only; encrypted secret storage; least-privilege service credentials.
- Two separate administrator identities with equivalent role grants and MFA.
- Audit log for every privileged mutation, including timestamp, actor, target, and outcome.
- Backups and a tested restore procedure.
- No production cutover until API, app, admin, permissions, notifications, and update flows pass tests.
- Remove old endpoints from the new client only after replacements are implemented and verified.
- Do not disable or modify third-party systems or accounts without the owner's authorization.

## Current repository baseline
The default branch currently contains APK split parts, assembly/patch/sign scripts, and one Android APK build workflow. It does not currently contain an Android Gradle source project, server source, database schema, or Admin app source. The first build workflow produces a patched/signed APK from the supplied binary; it is not a source rebuild of the Android application.

## Work sequence
1. Inventory the APK's manifest, permissions, package identity, network endpoints, remote-config/push integrations, and exposed client features.
2. Record confirmed observations separately from hypotheses.
3. Create server and database source with tests and an OpenAPI contract.
4. Create the separate Admin app and two-account authorization model.
5. Integrate the client through supported/configurable API seams; preserve package identity and signing continuity.
6. Run CI, integration tests, and staged deployment.
7. Cut over only after independent SnapDragon operation is verified.
