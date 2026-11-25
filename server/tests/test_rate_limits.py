"""Unit tests for shared Redis-backed authentication throttling."""
import pytest

from app.security.rate_limits import (
    build_rate_limit_key,
    consume_rate_limit,
)


class FakeRedis:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def eval(self, script, numkeys, *args):
        self.calls.append((script, numkeys, args))
        return self.result


def test_rate_limit_key_is_stable_scoped_and_does_not_expose_identity():
    secret = b"k" * 32
    first = build_rate_limit_key(
        secret, scope="admin-login", identity="Admin@Example.com"
    )
    second = build_rate_limit_key(
        secret, scope="admin-login", identity="Admin@Example.com"
    )
    other_scope = build_rate_limit_key(
        secret, scope="admin-mfa", identity="Admin@Example.com"
    )
    assert first == second
    assert first != other_scope
    assert "Admin@Example.com" not in first
    assert first.startswith("snapdragon:ratelimit:admin-login:")


def test_rate_limit_key_rejects_weak_secret_and_invalid_identity():
    with pytest.raises(ValueError, match="32 bytes"):
        build_rate_limit_key(b"short", scope="login", identity="person")
    with pytest.raises(ValueError, match="identity"):
        build_rate_limit_key(b"k" * 32, scope="login", identity="")


def test_rate_limit_allows_requests_through_limit():
    redis = FakeRedis([5, 41])
    allowed, count, ttl = consume_rate_limit(
        redis,
        key="snapdragon:ratelimit:login:" + "a" * 64,
        limit=5,
        window_seconds=60,
    )
    assert (allowed, count, ttl) == (True, 5, 41)
    assert redis.calls[0][1:] == (
        1,
        ("snapdragon:ratelimit:login:" + "a" * 64, 60),
    )


def test_rate_limit_denies_requests_above_limit():
    redis = FakeRedis([6, 40])
    assert consume_rate_limit(
        redis,
        key="snapdragon:ratelimit:login:" + "b" * 64,
        limit=5,
        window_seconds=60,
    ) == (False, 6, 40)


@pytest.mark.parametrize(
    "limit,window",
    [(0, 60), (-1, 60), (True, 60), (5, 0), (5, -1), (5, True)],
)
def test_rate_limit_rejects_invalid_limits(limit, window):
    with pytest.raises(ValueError):
        consume_rate_limit(
            FakeRedis([1, 60]),
            key="snapdragon:ratelimit:login:" + "c" * 64,
            limit=limit,
            window_seconds=window,
        )


def test_rate_limit_fails_closed_on_malformed_redis_response():
    with pytest.raises(RuntimeError, match="invalid"):
        consume_rate_limit(
            FakeRedis(["not-a-counter", 60]),
            key="snapdragon:ratelimit:login:" + "d" * 64,
            limit=5,
            window_seconds=60,
        )
