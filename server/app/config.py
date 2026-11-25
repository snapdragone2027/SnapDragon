"""Environment-backed runtime configuration; no secrets are shipped in the APK or source."""
from dataclasses import dataclass
import os


def _csv(name: str) -> tuple[str, ...]:
    return tuple(value.strip() for value in os.getenv(name, "").split(",") if value.strip())


@dataclass(frozen=True)
class Settings:
    environment: str
    trusted_hosts: tuple[str, ...]
    cors_origins: tuple[str, ...]

    @classmethod
    def from_env(cls) -> "Settings":
        environment = os.getenv("SNAPDRAGON_ENV", "development").strip().lower()
        if environment not in {"development", "test", "staging", "production"}:
            raise RuntimeError("SNAPDRAGON_ENV must be development, test, staging, or production")

        trusted_hosts = _csv("SNAPDRAGON_TRUSTED_HOSTS")
        cors_origins = _csv("SNAPDRAGON_CORS_ORIGINS")

        if environment == "production" and not trusted_hosts:
            raise RuntimeError("SNAPDRAGON_TRUSTED_HOSTS is required in production")
        if any(origin == "*" for origin in cors_origins):
            raise RuntimeError("Wildcard CORS origins are forbidden")
        if any(not origin.startswith("https://") for origin in cors_origins):
            raise RuntimeError("CORS origins must use HTTPS")

        return cls(
            environment=environment,
            trusted_hosts=trusted_hosts,
            cors_origins=cors_origins,
        )
