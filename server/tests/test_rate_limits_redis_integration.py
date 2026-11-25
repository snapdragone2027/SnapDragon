"""Integration tests for the Redis Lua fixed-window rate limiter."""
import os
import uuid

import pytest
from redis import Redis

from app.security.rate_limits import build_rate_limit_key, consume_rate_limit


@pytest.fixture
def redis_client():
    redis_url = os.getenv("SNAPDRAGON_TEST_REDIS_URL")
    if not redis_url:
        pytest.skip("SNAPDRAGON_TEST_REDIS_URL is only configured in isolated CI")
    client = Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
    try:
        client.ping()
        yield client
    finally:
        client.close()


def test_real_redis_enforces_atomic_fixed_window_limit(redis_client):
    secret = b"r" * 32
    identity = f"integration-{uuid.uuid4().hex}"
    key = build_rate_limit_key(secret, scope="integration", identity=identity)

    first = consume_rate_limit(
        redis_client, key=key, limit=1, window_seconds=30
    )
    second = consume_rate_limit(
        redis_client, key=key, limit=1, window_seconds=30
    )

    assert first[0] is True
    assert first[1] == 1
    assert second[0] is False
    assert second[1] == 2
    assert 0 < second[2] <= 30
