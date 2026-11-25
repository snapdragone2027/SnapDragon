"""Environment-backed runtime configuration; no secrets are shipped in the APK or source."""
from dataclasses import dataclass
import os
from urllib.parse import urlsplit


def _csv(name: str) -> tuple[str, ...]:
    return tuple(value.strip() for value in os.getenv(name, "").split(",") if value.strip())


def _valid_trusted_host(host: str) -> bool:
    if any(char.isspace() for char in host) or "://" in host:
        return False
    if "*" in host and not (host.startswith("*.") and host.count("*") == 1):
        return False
    try:
        parsed = urlsplit("//" + host)
        # Accessing .port also rejects malformed and out-of-range ports.
        _ = parsed.port
        return (
            bool(parsed.hostname)
            and parsed.path == ""
            and parsed.query == ""
            and parsed.fragment == ""
        )
    except ValueError:
        return False


def _valid_cors_origin(origin: str) -> bool:
    try:
        parsed = urlsplit(origin)
        # An Origin is a scheme + authority only: no credentials, path, query, or fragment.
        return (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and parsed.path == ""
            and parsed.query == ""
            and parsed.fragment == ""
            and parsed.port != 0
        )
    except ValueError:
        return False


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
        if any(not _valid_trusted_host(host) for host in trusted_hosts):
            raise RuntimeError("SNAPDRAGON_TRUSTED_HOSTS contains an invalid or wildcard host")
        if any(origin == "*" for origin in cors_origins):
            raise RuntimeError("Wildcard CORS origins are forbidden")
        if any(not _valid_cors_origin(origin) for origin in cors_origins):
            raise RuntimeError("CORS origins must be valid HTTPS origins without paths or credentials")

        return cls(
            environment=environment,
            trusted_hosts=trusted_hosts,
            cors_origins=cors_origins,
        )
