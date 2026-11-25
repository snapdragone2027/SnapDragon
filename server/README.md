# SnapDragon API (initial scaffold)

This is the new, independent SnapDragon API service. It does not connect to legacy SnapTube administration, databases, credentials, or endpoints.

## Current status
- FastAPI application scaffold.
- Liveness endpoint: `GET /health`.
- Automated tests and GitHub Actions CI.
- Administrator security foundations include Argon2id password hashing, TOTP enrollment primitives, trusted-device proof challenges, refresh-session rotation/revocation, append-only audit storage, and short-lived opaque access-token storage with live parent-session/device checks.
- Access-token issuance and verification plus strict HTTP Bearer parsing are implemented as security primitives. They are not yet wired into FastAPI routes. There is not yet an administrator login/API route, complete route-level authorization middleware, production database, MFA delivery, notification delivery, or client integration. Do not treat those features as available until implemented and tested.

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
