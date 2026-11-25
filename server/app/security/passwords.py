"""Password hashing helpers backed by the maintained argon2-cffi library.

These helpers do not implement login, rate limiting, MFA, or session handling.
"""
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError


# Argon2id parameters: 64 MiB memory, 3 iterations, 2 lanes.
# Recalibrate on production hardware before provisioning real accounts.
_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


def hash_password(password: str) -> str:
    """Return an encoded Argon2id hash; never return or persist the password."""
    if not isinstance(password, str):
        raise TypeError("password must be a string")
    if len(password) < 12:
        raise ValueError("password must contain at least 12 characters")
    if len(password) > 1024:
        raise ValueError("password is too long")
    return _password_hasher.hash(password)


def verify_password(password: str, encoded_hash: str) -> bool:
    """Verify a password without leaking malformed-hash or mismatch details."""
    if not isinstance(password, str) or not isinstance(encoded_hash, str):
        return False
    try:
        return _password_hasher.verify(encoded_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def password_hash_needs_rehash(encoded_hash: str) -> bool:
    """Signal when a stored hash should be upgraded to current parameters."""
    try:
        return _password_hasher.check_needs_rehash(encoded_hash)
    except (VerificationError, InvalidHashError):
        return True
