"""Runtime-only providers for administrator security dependencies.

Secrets are injected by the deployment secret manager. They are never stored
in source control, returned by an API, or included in an Android package.
"""
from __future__ import annotations

import base64
import binascii
import os
from collections.abc import Generator
from urllib.parse import urlsplit

from redis import Redis


def _secret_from_env(name: str) -> bytes:
    encoded = os.getenv(name, "").strip()
    if not encoded:
        raise RuntimeError(f"{name} is not configured")
    try:
        value = base64.b64decode(
            encoded + "=" * (-len(encoded) % 4),
            altchars=b"-_",
            validate=True,
        )
    except (ValueError, binascii.Error) as exc:
        raise RuntimeError(f"{name} is malformed") from exc
    if len(value) != 32:
        raise RuntimeError(f"{name} must decode to exactly 32 bytes")
    return value


def get_rate_limit_secret() -> bytes:
    """Load the 256-bit HMAC key from the runtime secret manager."""
    return _secret_from_env("SNAPDRAGON_RATE_LIMIT_HMAC_KEY")


def get_mfa_encryption_key() -> bytes:
    """Load the 256-bit AES-GCM key from the runtime secret manager."""
    return _secret_from_env("SNAPDRAGON_MFA_ENCRYPTION_KEY")


def get_redis_client() -> Generator[Redis, None, None]:
    """Yield a bounded Redis client; callers fail closed on Redis errors."""
    redis_url = os.getenv("SNAPDRAGON_REDIS_URL", "").strip()
    if not redis_url:
        raise RuntimeError("SNAPDRAGON_REDIS_URL is not configured")

    try:
        parsed = urlsplit(redis_url)
        valid_scheme = parsed.scheme in {"redis", "rediss"}
        valid_authority = bool(parsed.hostname) and parsed.port != 0
        valid_path = parsed.path in {"", "/"} or (
            parsed.path.startswith("/") and parsed.path[1:].isdigit()
        )
    except ValueError as exc:
        raise RuntimeError("SNAPDRAGON_REDIS_URL is malformed") from exc
    if not (valid_scheme and valid_authority and valid_path):
        raise RuntimeError("SNAPDRAGON_REDIS_URL is malformed")

    if os.getenv("SNAPDRAGON_ENV", "development").strip().lower() == "production" and parsed.scheme != "rediss":
        raise RuntimeError("SNAPDRAGON_REDIS_URL must use TLS in production")

    client = Redis.from_url(
        redis_url,
        socket_connect_timeout=2,
        socket_timeout=2,
        health_check_interval=30,
        decode_responses=False,
    )
    try:
        yield client
    finally:
        client.close()
