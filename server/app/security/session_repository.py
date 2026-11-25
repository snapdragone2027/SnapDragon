"""Atomic PostgreSQL refresh-session creation, rotation, and revocation.

Raw refresh tokens are never accepted here: callers must supply a SHA-256
digest of a cryptographically random token. Callers own transactions.
"""
from datetime import datetime
from uuid import UUID, uuid4

from psycopg import Connection


def _validate_digest(token_hash: bytes) -> None:
    if not isinstance(token_hash, bytes) or len(token_hash) != 32:
        raise ValueError("token_hash must be exactly 32 bytes")


def create_session(
    connection: Connection,
    *,
    admin_user_id: UUID,
    token_hash: bytes,
    expires_at: datetime,
    device_id: UUID | None = None,
    family_id: UUID | None = None,
) -> UUID:
    """Create a session only for an active admin and non-revoked device."""
    if not isinstance(admin_user_id, UUID):
        raise TypeError("admin_user_id must be a UUID")
    if device_id is not None and not isinstance(device_id, UUID):
        raise TypeError("device_id must be a UUID or None")
    _validate_digest(token_hash)
    if not isinstance(expires_at, datetime) or expires_at.tzinfo is None:
        raise ValueError("expires_at must be a timezone-aware datetime")

    row = connection.execute(
        """
        SELECT u.id
        FROM admin_users AS u
        WHERE u.id = %s AND u.status = 'active'
          AND (
            %s::uuid IS NULL OR EXISTS (
              SELECT 1 FROM admin_devices AS d
              WHERE d.id = %s AND d.admin_user_id = u.id
                AND d.revoked_at IS NULL
            )
          )
        """,
        (admin_user_id, device_id, device_id),
    ).fetchone()
    if row is None:
        raise ValueError("admin is not active or device is not trusted")

    session_id = uuid4()
    connection.execute(
        """
        INSERT INTO admin_sessions
            (id, admin_user_id, device_id, refresh_token_hash, family_id, expires_at)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (session_id, admin_user_id, device_id, token_hash, family_id or uuid4(), expires_at),
    )
    return session_id


def rotate_refresh_session(
    connection: Connection,
    *,
    token_hash: bytes,
    replacement_token_hash: bytes,
    replacement_expires_at: datetime,
) -> UUID | None:
    """Rotate one refresh token under row lock; replay revokes the whole family.

    Returns the replacement session UUID on success, or None on rejection.
    The caller must commit before issuing the replacement raw token to a client.
    """
    _validate_digest(token_hash)
    _validate_digest(replacement_token_hash)
    if token_hash == replacement_token_hash:
        raise ValueError("replacement token hash must differ")
    if not isinstance(replacement_expires_at, datetime) or replacement_expires_at.tzinfo is None:
        raise ValueError("replacement_expires_at must be a timezone-aware datetime")

    row = connection.execute(
        """
        SELECT s.id, s.admin_user_id, s.device_id, s.family_id,
               s.revoked_at, (s.expires_at > now()) AS not_expired,
               u.status,
               (s.device_id IS NOT NULL AND (d.id IS NULL OR d.revoked_at IS NOT NULL)) AS device_revoked
        FROM admin_sessions AS s
        JOIN admin_users AS u ON u.id = s.admin_user_id
        LEFT JOIN admin_devices AS d ON d.id = s.device_id
        WHERE s.refresh_token_hash = %s
        FOR UPDATE OF s
        """,
        (token_hash,),
    ).fetchone()
    if row is None:
        return None

    old_id, admin_id, device_id, family_id, revoked_at, not_expired, status, device_revoked = row
    if revoked_at is not None:
        # A previously consumed token is being replayed: revoke every session
        # in its family, including a concurrently-created replacement.
        connection.execute(
            """
            UPDATE admin_sessions
            SET revoked_at = COALESCE(revoked_at, now())
            WHERE family_id = %s
            """,
            (family_id,),
        )
        return None
    if not not_expired or status != "active" or device_revoked:
        connection.execute(
            "UPDATE admin_sessions SET revoked_at = now() WHERE id = %s",
            (old_id,),
        )
        return None

    new_id = uuid4()
    connection.execute(
        """
        INSERT INTO admin_sessions
            (id, admin_user_id, device_id, refresh_token_hash, family_id, expires_at)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (new_id, admin_id, device_id, replacement_token_hash, family_id, replacement_expires_at),
    )
    connection.execute(
        """
        UPDATE admin_sessions
        SET revoked_at = now(), last_used_at = now(), replaced_by_session_id = %s
        WHERE id = %s AND revoked_at IS NULL
        """,
        (new_id, old_id),
    )
    return new_id


def revoke_session(connection: Connection, *, session_id: UUID) -> bool:
    """Revoke one session idempotently."""
    if not isinstance(session_id, UUID):
        raise TypeError("session_id must be a UUID")
    row = connection.execute(
        """
        UPDATE admin_sessions SET revoked_at = COALESCE(revoked_at, now())
        WHERE id = %s AND revoked_at IS NULL
        RETURNING id
        """,
        (session_id,),
    ).fetchone()
    return row is not None


def revoke_all_admin_sessions(connection: Connection, *, admin_user_id: UUID) -> int:
    """Revoke all live sessions for an administrator."""
    if not isinstance(admin_user_id, UUID):
        raise TypeError("admin_user_id must be a UUID")
    rows = connection.execute(
        """
        UPDATE admin_sessions SET revoked_at = now()
        WHERE admin_user_id = %s AND revoked_at IS NULL
        RETURNING id
        """,
        (admin_user_id,),
    ).fetchall()
    return len(rows)
