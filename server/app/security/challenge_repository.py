"""PostgreSQL-backed, single-use challenges for trusted administrator devices.

The raw nonce is returned once to the caller. Only its SHA-256 digest is stored.
Callers must verify the device signature before calling consume_challenge().
The caller owns the transaction boundary.
"""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from psycopg import Connection

_PURPOSES = frozenset({"login", "refresh", "sensitive_action", "initial_enrollment"})


@dataclass(frozen=True)
class IssuedChallenge:
    id: UUID
    nonce: bytes
    expires_at: datetime


def issue_challenge(
    connection: Connection,
    *,
    admin_user_id: UUID,
    device_id: UUID,
    purpose: str,
    ttl_seconds: int = 120,
) -> IssuedChallenge:
    """Issue a short-lived challenge only to an active admin's non-revoked device."""
    if not isinstance(admin_user_id, UUID) or not isinstance(device_id, UUID):
        raise TypeError("admin_user_id and device_id must be UUIDs")
    if not isinstance(purpose, str) or purpose not in _PURPOSES:
        raise ValueError("unsupported challenge purpose")
    if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int):
        raise TypeError("ttl_seconds must be an integer")
    if not 30 <= ttl_seconds <= 300:
        raise ValueError("ttl_seconds must be between 30 and 300")

    challenge_id = uuid4()
    nonce = secrets.token_bytes(32)
    nonce_hash = hashlib.sha256(nonce).digest()
    row = connection.execute(
        """
        INSERT INTO admin_challenges
            (id, admin_user_id, device_id, nonce_hash, purpose, expires_at)
        SELECT %s, a.id, d.id, %s, %s,
               now() + (%s * interval '1 second')
        FROM admin_users AS a
        JOIN admin_devices AS d ON d.admin_user_id = a.id
        WHERE a.id = %s
          AND a.status = CASE WHEN %s = 'initial_enrollment' THEN 'pending' ELSE 'active' END
          AND d.id = %s
          AND d.revoked_at IS NULL
        RETURNING id, expires_at
        """,
        (
            challenge_id,
            nonce_hash,
            purpose,
            ttl_seconds,
            admin_user_id,
            purpose,
            device_id,
        ),
    ).fetchone()
    if row is None:
        raise ValueError("administrator or trusted device is not active")
    return IssuedChallenge(id=row[0], nonce=nonce, expires_at=row[1])


def consume_challenge(
    connection: Connection,
    *,
    challenge_id: UUID,
    admin_user_id: UUID,
    device_id: UUID,
    nonce: bytes,
    purpose: str,
) -> bool:
    """Atomically consume a matching, unexpired challenge exactly once."""
    if not all(isinstance(value, UUID) for value in (challenge_id, admin_user_id, device_id)):
        raise TypeError("challenge and identity fields must be UUIDs")
    if not isinstance(nonce, bytes) or len(nonce) != 32:
        raise ValueError("nonce must be exactly 32 bytes")
    if not isinstance(purpose, str) or purpose not in _PURPOSES:
        raise ValueError("unsupported challenge purpose")

    nonce_hash = hashlib.sha256(nonce).digest()
    row = connection.execute(
        """
        UPDATE admin_challenges
        SET consumed_at = now()
        WHERE id = %s
          AND admin_user_id = %s
          AND device_id = %s
          AND nonce_hash = %s
          AND purpose = %s
          AND consumed_at IS NULL
          AND expires_at > now()
        RETURNING id
        """,
        (challenge_id, admin_user_id, device_id, nonce_hash, purpose),
    ).fetchone()
    return row is not None
