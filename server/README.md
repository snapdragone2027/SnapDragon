# SnapDragon API (initial scaffold)

This is the new, independent SnapDragon API service. It does not connect to legacy SnapTube administration, databases, credentials, or endpoints.

## Current status
- FastAPI application scaffold.
- Liveness endpoint: `GET /health`.
- Automated tests and GitHub Actions CI.
- No production database, administrator login, MFA, notification delivery, or client integration is implemented yet. Those features must not be treated as available until implemented and tested.

## Run locally
```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

OpenAPI docs are available at `/docs` while the service is running.

## Production requirements before deployment
Use a managed PostgreSQL database, HTTPS ingress, secret manager/environment injection, backups, monitoring, and a reviewed authentication implementation. Never put credentials in source control or in either APK. Do not expose this scaffold publicly as a production admin API.
