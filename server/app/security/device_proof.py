"""Verify device proof-of-possession signatures for trusted admin devices.

The caller must atomically consume the associated server-issued challenge in
PostgreSQL after signature verification. This module does not issue sessions.
"""
from __future__ import annotations

import base64
import binascii
from enum import StrEnum
from uuid import UUID

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519


class DeviceKeyAlgorithm(StrEnum):
    ED25519 = "Ed25519"
    P256 = "P-256"


_PURPOSES = frozenset({"login", "refresh", "sensitive_action", "initial_enrollment"})
_DOMAIN = b"SnapDragon-Admin-Device-Proof-v1\x00"


def build_device_proof_message(
    *, challenge_id: UUID, nonce: bytes, purpose: str
) -> bytes:
    """Build an unambiguous, domain-separated message for the device to sign."""
    if not isinstance(challenge_id, UUID):
        raise TypeError("challenge_id must be a UUID")
    if not isinstance(nonce, bytes) or len(nonce) != 32:
        raise ValueError("nonce must be exactly 32 random bytes")
    if not isinstance(purpose, str) or purpose not in _PURPOSES:
        raise ValueError("unsupported challenge purpose")
    return _DOMAIN + challenge_id.bytes + bytes([len(purpose)]) + purpose.encode("ascii") + nonce


def verify_device_proof(
    *,
    public_key_pem: bytes,
    algorithm: str,
    challenge_id: UUID,
    nonce: bytes,
    purpose: str,
    signature: bytes,
) -> bool:
    """Verify Ed25519 or ECDSA/SHA-256 P-256 proof; malformed inputs fail closed."""
    try:
        if not isinstance(public_key_pem, bytes) or not 1 <= len(public_key_pem) <= 2048:
            return False
        if not isinstance(signature, bytes) or not 1 <= len(signature) <= 256:
            return False
        message = build_device_proof_message(
            challenge_id=challenge_id, nonce=nonce, purpose=purpose
        )
        key = serialization.load_pem_public_key(public_key_pem)
        if algorithm == DeviceKeyAlgorithm.ED25519:
            if not isinstance(key, ed25519.Ed25519PublicKey):
                return False
            key.verify(signature, message)
        elif algorithm == DeviceKeyAlgorithm.P256:
            if not isinstance(key, ec.EllipticCurvePublicKey):
                return False
            if not isinstance(key.curve, ec.SECP256R1):
                return False
            key.verify(signature, message, ec.ECDSA(hashes.SHA256()))
        else:
            return False
        return True
    except (InvalidSignature, UnsupportedAlgorithm, ValueError, TypeError, binascii.Error):
        return False


def decode_nonce(encoded_nonce: str) -> bytes:
    """Decode an unpadded URL-safe base64 nonce supplied with a challenge."""
    if not isinstance(encoded_nonce, str) or not 40 <= len(encoded_nonce) <= 44:
        raise ValueError("invalid challenge nonce")
    try:
        padded = encoded_nonce + "=" * (-len(encoded_nonce) % 4)
        nonce = base64.b64decode(padded, altchars=b"-_", validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("invalid challenge nonce") from exc
    if len(nonce) != 32:
        raise ValueError("invalid challenge nonce")
    return nonce
