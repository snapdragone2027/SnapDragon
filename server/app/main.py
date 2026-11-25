from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="SnapDragon API",
    version="0.1.0",
    description=(
        "Independent SnapDragon API scaffold. Administrative routes are intentionally "
        "not exposed until authentication and authorization are implemented."
    ),
)

# No wildcard CORS policy: browser origins must be explicitly configured
# when an actual web admin client is introduced.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/health", tags=["operations"])
async def health() -> dict[str, str]:
    """Liveness check; it does not imply database or dependency readiness."""
    return {"status": "ok", "service": "snapdragon-api"}
