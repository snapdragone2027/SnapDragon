from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.config import Settings
from app.admin_routes import router as admin_router
from app.admin_audit_routes import router as admin_audit_router
from app.admin_auth_routes import router as admin_auth_router
from app.admin_enrollment_routes import router as admin_enrollment_router

settings = Settings.from_env()

app = FastAPI(
    title="SnapDragon API",
    version="0.1.0",
    description=(
        "Independent SnapDragon API. Administrator authentication is protected by "
        "short-lived device-bound credentials, MFA, and database-backed sessions."
    ),
    docs_url=None if settings.environment == "production" else "/docs",
    redoc_url=None if settings.environment == "production" else "/redoc",
    openapi_url=None if settings.environment == "production" else "/openapi.json",
)

# Host allow-list is mandatory in production. Never trust arbitrary Host headers.
if settings.trusted_hosts:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.trusted_hosts))

# Browser origins are explicit and empty by default. Native clients do not need CORS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    if request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.get("/health", tags=["operations"])
async def health() -> dict[str, str]:
    """Liveness only; does not disclose configuration or imply dependency readiness."""
    return {"status": "ok", "service": "snapdragon-api"}


app.include_router(admin_router)
app.include_router(admin_audit_router)
app.include_router(admin_auth_router)
app.include_router(admin_enrollment_router)
