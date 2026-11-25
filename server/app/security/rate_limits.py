"""Shared Redis-backed authentication throttling primitives.

Use a dedicated Redis deployment shared by all API instances. Never replace
this with process-local counters in a multi-instance production deployment.
"""
from __future__ import annotations

import hashlib
import hmac
from typing import Protocol


_FIXED_WINDOW_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
  redis.call('EXPIRE', KEYS[1], ARGV[1])
end
local ttl = redis.call('TTL', KEYS[1])
return {count, ttl}
"""


class RedisEvalClient(Protocol):
    def eval(self, script: str, numkeys: int, *keys_and_args: object) -> object: ...


def build_rate_limit_key(
    secret: bytes,
    *,
    scope: str,
    identity: str,
) -> str:
    """Create a non-reversible Redis key; do not store raw email/IP identifiers."""
    if not isinstance(secret, bytes) or len(secret) < 32:
        raise ValueError("rate-limit key secret must contain at least 32 bytes")
    if not isinstance(scope, str) or not scope.strip() or len(scope) > 64:
        raise ValueError("scope must be a non-empty string of at most 64 characters")
    if not isinstance(identity, str) or not identity or len(identity) > 512:
        raise ValueError("identity must be a non-empty string of at most 512 characters")
    digest = hmac.new(
        secret,
        f"{scope.strip()}\0{identity}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"snapdragon:ratelimit:{scope.strip()}:{digest}"


def consume_rate_limit(
    redis: RedisEvalClient,
    *,
    key: str,
    limit: int,
    window_seconds: int,
) -> tuple[bool, int, int]:
    """Atomically increment a shared fixed-window counter.

    Returns (allowed, current_count, ttl_seconds). A request at the exact limit
    is allowed; subsequent requests in the same window are denied.
    """
    if not isinstance(key, str) or not key.startswith("snapdragon:ratelimit:"):
        raise ValueError("key must be a namespaced SnapDragon rate-limit key")
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("limit must be a positive integer")
    if isinstance(window_seconds, bool) or not isinstance(window_seconds, int) or window_seconds < 1:
        raise ValueError("window_seconds must be a positive integer")

    result = redis.eval(_FIXED_WINDOW_SCRIPT, 1, key, window_seconds)
    if not isinstance(result, (list, tuple)) or len(result) != 2:
        raise RuntimeError("Redis returned an invalid rate-limit response")
    count, ttl = result
    if isinstance(count, bool) or not isinstance(count, int):
        raise RuntimeError("Redis returned an invalid counter")
    if isinstance(ttl, bool) or not isinstance(ttl, int):
        raise RuntimeError("Redis returned an invalid TTL")
    return count <= limit, count, max(ttl, 0)
