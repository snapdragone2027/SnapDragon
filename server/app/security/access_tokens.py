"""Short-lived opaque access tokens for administrator API requests.

Only SHA-256 token digests are persisted. Every authentication performs a live
database check against the parent session, administrator, and trusted device,
so revoking any of them immediately invalidates outstanding access tokens.
Callers own transaction boundaries.
"""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from psycopg import Connection

_TOKEN_PREFIX = "sd_at_"  #nosec B105 - public format marker, not a credential
_MIN_TTL_SECONDS = 60
_MAX_TTL_SECONDS = 900


@dataclass(frozen=True)
class IssuedAccessToken:
    token: str
    token_id: UUID
    expires_at: datetime


@dataclass(frozen=True)
class AccessPrincipal:
    admin_user_id: UUID
    session_id: UUID
    device_id: UUID


def _digest_token(token: str) -> bytes:
    if not isinstance(token, str) or not token.startswith(_TOKEN_PREFIX):
        raise ValueError("access token is malformed")
    if not 40 <= len(token) <= 96:
        raise ValueError("access token is malformed")
    try:
        token.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError("access token is malformed") from exc
    return hashlib.sha256(token.encode("ascii")).digest()


def issue_access_token(
    connection: Connection,
    *,
    session_id: UUID,
    ttl_seconds: int = 300,
) -> IssuedAccessToken:
    """Issue a 5-minute token by default for a live trusted-device session."""
    if not isinstance(session_id, UUID):
        raise TypeError("session_id must be a UUID")
    if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int):
        raise TypeError("ttl_seconds must be an integer")
    if not _MIN_TTL_SECONDS <= ttl_seconds <= _MAX_TTL_SECONDS:
        raise ValueError("ttl_seconds must be between 60 and 900")

    token = _TOKEN_PREFIX + secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("ascii")).digest()
    token_id = uuid4()
    row = connection.execute(
        """
        INSERT INTO admin_access_tokens (id, session_id, token_hash, expires_at)
        SELECT %s, s.id, %s, now() + (%s * interval '1 second')
        FROM admin_sessions AS s
        JOIN admin_users AS a ON a.id = s.admin_user_id
        JOIN admin_devices AS d
          ON d.id = s.device_id AND d.admin_user_id = a.id
        WHERE s.id = %s
          AND s.revoked_at IS NULL
          AND s.expires_at > now()
          AND a.status = 'active'
          AND d.revoked_at IS NULL
        RETURNING expires_at
        """,
        (token_id, token_hash, ttl_seconds, session_id),
    ).fetchone()
    if row is None:
        raise ValueError("session, administrator, or trusted device is not active")
    return IssuedAccessToken(token=token, token_id=token_id, expires_at=row[0])


def authenticate_access_token(
    connection: Connection,
    *,
    token: str,
) -> AccessPrincipal | None:
    """Return an authenticated principal only if token and all parents are live.

    No token claims are trusted from the client. Revoking the session, disabling
    the administrator, revoking the device, or expiring any parent denies access.
    """
    try:
        token_hash = _digest_token(token)
    except (TypeError, ValueError):
        return None

    row = connection.execute(
        """
        SELECT s.admin_user_id, s.id, d.id
        FROM admin_access_tokens AS t
        JOIN admin_sessions AS s ON s.id = t.session_id
        JOIN admin_users AS a ON a.id = s.admin_user_id
        JOIN admin_devices AS d
          ON d.id = s.device_id AND d.admin_user_id = a.id
        WHERE t.token_hash = %s
          AND t.expires_at > now()
          AND s.revoked_at IS NULL
          AND s.expires_at > now()
          AND a.status = 'active'
          AND d.revoked_at IS NULL
        """,
        (token_hash,),
    ).fetchone()
    if row is None:
        return None
    return AccessPrincipal(admin_user_id=row[0], session_id=row[1], device_id=row[2])
