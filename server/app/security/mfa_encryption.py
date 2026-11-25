"""Authenticated encryption helpers for administrator TOTP secrets.

The 256-bit key must be supplied by a KMS/secret-manager integration at runtime.
This module deliberately does not load keys from source, environment files, or APKs.
Ciphertext format: version byte || 96-bit random nonce || AES-256-GCM ciphertext+tag.
"""
from __future__ import annotations

import secrets
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_VERSION = 1
_NONCE_BYTES = 12
_KEY_BYTES = 32
_AAD_PREFIX = b"SnapDragon/admin-mfa/totp/v1\x00"


def _validate_key(key: bytes) -> None:
    if not isinstance(key, bytes) or len(key) != _KEY_BYTES:
        raise ValueError("encryption key must be exactly 32 bytes")


def _associated_data(admin_user_id: UUID) -> bytes:
    if not isinstance(admin_user_id, UUID):
        raise TypeError("admin_user_id must be a UUID")
    return _AAD_PREFIX + admin_user_id.bytes


def encrypt_totp_secret(*, secret: str, key: bytes, admin_user_id: UUID) -> bytes:
    """Encrypt a Base32 TOTP secret using AES-256-GCM and identity-bound AAD."""
    _validate_key(key)
    if not isinstance(secret, str) or not secret or len(secret) > 128:
        raise ValueError("secret must be a non-empty bounded string")
    try:
        plaintext = secret.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError("TOTP secret must be ASCII") from exc
    nonce = secrets.token_bytes(_NONCE_BYTES)
    encrypted = AESGCM(key).encrypt(nonce, plaintext, _associated_data(admin_user_id))
    return bytes([_VERSION]) + nonce + encrypted


def decrypt_totp_secret(*, ciphertext: bytes, key: bytes, admin_user_id: UUID) -> str:
    """Decrypt a versioned TOTP ciphertext; authentication failures fail closed."""
    _validate_key(key)
    if not isinstance(ciphertext, bytes) or len(ciphertext) < 1 + _NONCE_BYTES + 16:
        raise ValueError("TOTP ciphertext is malformed")
    if ciphertext[0] != _VERSION:
        raise ValueError("unsupported TOTP ciphertext version")
    nonce = ciphertext[1 : 1 + _NONCE_BYTES]
    encrypted = ciphertext[1 + _NONCE_BYTES :]
    try:
        plaintext = AESGCM(key).decrypt(
            nonce, encrypted, _associated_data(admin_user_id)
        )
        return plaintext.decode("ascii")
    except (InvalidTag, UnicodeDecodeError) as exc:
        raise ValueError("TOTP ciphertext authentication failed") from exc
