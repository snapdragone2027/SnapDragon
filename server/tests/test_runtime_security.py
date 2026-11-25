import base64

import pytest

from app import runtime_security


def test_secret_loader_requires_exactly_32_bytes(monkeypatch):
    secret = b"s" * 32
    monkeypatch.setenv(
        "SNAPDRAGON_RATE_LIMIT_HMAC_KEY",
        base64.urlsafe_b64encode(secret).decode().rstrip("="),
    )
    assert runtime_security.get_rate_limit_secret() == secret


@pytest.mark.parametrize("value", ["", "not-base64!", base64.urlsafe_b64encode(b"short").decode()])
def test_secret_loader_rejects_missing_malformed_or_short_values(monkeypatch, value):
    monkeypatch.setenv("SNAPDRAGON_MFA_ENCRYPTION_KEY", value)
    with pytest.raises(RuntimeError):
        runtime_security.get_mfa_encryption_key()


def test_redis_provider_requires_configuration(monkeypatch):
    monkeypatch.delenv("SNAPDRAGON_REDIS_URL", raising=False)
    with pytest.raises(RuntimeError, match="not configured"):
        next(runtime_security.get_redis_client())


@pytest.mark.parametrize("url", ["http://localhost:6379", "redis://", "redis://localhost:notaport"])
def test_redis_provider_rejects_invalid_urls(monkeypatch, url):
    monkeypatch.setenv("SNAPDRAGON_REDIS_URL", url)
    with pytest.raises(RuntimeError, match="malformed"):
        next(runtime_security.get_redis_client())


def test_production_redis_requires_tls(monkeypatch):
    monkeypatch.setenv("SNAPDRAGON_ENV", "production")
    monkeypatch.setenv("SNAPDRAGON_REDIS_URL", "redis://localhost:6379/0")
    with pytest.raises(RuntimeError, match="TLS"):
        next(runtime_security.get_redis_client())


def test_redis_provider_closes_client(monkeypatch):
    class FakeRedis:
        closed = False

        @classmethod
        def from_url(cls, url, **kwargs):
            instance = cls()
            instance.url = url
            instance.kwargs = kwargs
            return instance

        def close(self):
            self.closed = True

    monkeypatch.setattr(runtime_security, "Redis", FakeRedis)
    monkeypatch.setenv("SNAPDRAGON_ENV", "test")
    monkeypatch.setenv("SNAPDRAGON_REDIS_URL", "redis://localhost:6379/0")

    provider = runtime_security.get_redis_client()
    client = next(provider)
    assert client.kwargs["socket_connect_timeout"] == 2
    assert client.kwargs["socket_timeout"] == 2
    assert client.kwargs["decode_responses"] is False
    provider.close()
    assert client.closed
