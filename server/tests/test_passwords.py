from app.security.passwords import (
    hash_password,
    password_hash_needs_rehash,
    verify_password,
)


def test_argon2id_hash_verifies_without_storing_plaintext():
    password = "correct horse battery staple 2026"
    encoded = hash_password(password)

    assert encoded.startswith("$argon2id$")
    assert password not in encoded
    assert verify_password(password, encoded)
    assert not verify_password("a different password", encoded)
    assert not password_hash_needs_rehash(encoded)


def test_short_password_is_rejected():
    try:
        hash_password("too-short")
    except ValueError as exc:
        assert "12 characters" in str(exc)
    else:
        raise AssertionError("short password was accepted")


def test_malformed_hash_fails_closed():
    assert not verify_password("any password at all", "not-an-argon2-hash")
    assert password_hash_needs_rehash("not-an-argon2-hash")
