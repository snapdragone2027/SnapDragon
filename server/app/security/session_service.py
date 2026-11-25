"""Orchestration for administrator session issuance and refresh.

All functions require a caller-owned PostgreSQL transaction. The caller must
commit before returning raw credentials to a client. Never log returned tokens.
"""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID

from psycopg import Connection

from app.security.access_tokens import IssuedAccessToken, issue_access_token
from app.security.admin_login import authenticate_admin_device
from app.security.audit_repository import record_admin_audit_event
from app.security.challenge_repository import consume_challenge
from app.security.device_challenge_service import verify_and_consume_device_challenge
from app.security.rate_limits import RedisEvalClient
from app.security.session_repository import (
    create_session,
    rotate_refresh_session,
    revoke_all_admin_sessions,
    revoke_session,
)


_REFRESH_TOKEN_PREFIX = "sd_rt_"
_REFRESH_TTL_DAYS = 14


@dataclass(frozen=True)
class AdminCredentials:
    access_token: str
    access_expires_at: datetime
    refresh_token: str
    refresh_expires_at: datetime
    session_id: UUID


def _new_refresh_token() -> tuple[str, bytes]:
    raw = _REFRESH_TOKEN_PREFIX + secrets.token_urlsafe(48)
    return raw, hashlib.sha256(raw.encode("ascii")).digest()


def _refresh_digest(raw: str) -> bytes | None:
    if not isinstance(raw, str) or not raw.startswith(_REFRESH_TOKEN_PREFIX):
        return None
    if not 60 <= len(raw) <= 128:
        return None
    try:
        encoded = raw.encode("ascii")
    except UnicodeEncodeError:
        return None
    return hashlib.sha256(encoded).digest()


def login_and_issue_credentials(
    connection: Connection,
    *,
    email: str,
    password: str,
    totp_code: str,
    device_id: UUID,
    challenge_id: UUID,
    challenge_nonce: bytes,
    device_signature: bytes,
    source_ip: str,
    redis: RedisEvalClient,
    rate_limit_secret: bytes,
    mfa_encryption_key: bytes,
) -> AdminCredentials:
    """Authenticate all factors and create session/access/refresh credentials."""
    admin_id = authenticate_admin_device(
        connection,
        email=email,
        password=password,
        totp_code=totp_code,
        device_id=device_id,
        challenge_id=challenge_id,
        challenge_nonce=challenge_nonce,
        device_signature=device_signature,
        source_ip=source_ip,
        redis=redis,
        rate_limit_secret=rate_limit_secret,
        mfa_encryption_key=mfa_encryption_key,
    )
    now = datetime.now(timezone.utc)
    refresh_token, refresh_hash = _new_refresh_token()
    session_id = create_session(
        connection,
        admin_user_id=admin_id,
        device_id=device_id,
        token_hash=refresh_hash,
        expires_at=now + timedelta(days=_REFRESH_TTL_DAYS),
    )
    access = issue_access_token(connection, session_id=session_id, ttl_seconds=300)
    record_admin_audit_event(
        connection,
        actor_admin_user_id=admin_id,
        action="admin.session.created",
        resource_type="admin_session",
        resource_id=str(session_id),
        outcome="success",
        source_ip=source_ip,
        details={"device_id": str(device_id), "refresh_ttl_days": _REFRESH_TTL_DAYS},
    )
    return AdminCredentials(
        access_token=access.token,
        access_expires_at=access.expires_at,
        refresh_token=refresh_token,
        refresh_expires_at=now + timedelta(days=_REFRESH_TTL_DAYS),
        session_id=session_id,
    )


def refresh_admin_credentials(
    connection: Connection,
    *,
    refresh_token: str,
    challenge_id: UUID,
    challenge_nonce: bytes,
    device_signature: bytes,
    source_ip: str,
) -> AdminCredentials | None:
    """Require a fresh proof from the session's registered device, then rotate.

    A replayed refresh token revokes its whole family. The caller must commit
    that revocation even though this function returns None. For all other
    rejected attempts, the caller should roll back. Raw credentials are returned
    only after the transaction has committed.
    """
    digest = _refresh_digest(refresh_token)
    if digest is None:
        return None

    row = connection.execute(
        """
        SELECT s.id, s.admin_user_id, s.device_id
        FROM admin_sessions AS s
        WHERE s.refresh_token_hash = %s
        """,
        (digest,),
    ).fetchone()
    if row is None:
        return None
    old_session_id, admin_id, device_id = row
    if device_id is None:
        return None

    if not verify_and_consume_device_challenge(
        connection,
        challenge_id=challenge_id,
        admin_user_id=admin_id,
        device_id=device_id,
        nonce=challenge_nonce,
        purpose="refresh",
        signature=device_signature,
    ):
        return None

    now = datetime.now(timezone.utc)
    new_refresh, new_refresh_hash = _new_refresh_token()
    new_expiry = now + timedelta(days=_REFRESH_TTL_DAYS)
    new_session_id = rotate_refresh_session(
        connection,
        token_hash=digest,
        replacement_token_hash=new_refresh_hash,
        replacement_expires_at=new_expiry,
    )
    if new_session_id is None:
        # This may represent refresh-token reuse; caller commits to preserve
        # the family revocation performed by the repository.
        return None

    access = issue_access_token(connection, session_id=new_session_id, ttl_seconds=300)
    record_admin_audit_event(
        connection,
        actor_admin_user_id=admin_id,
        action="admin.session.refreshed",
        resource_type="admin_session",
        resource_id=str(new_session_id),
        outcome="success",
        source_ip=source_ip,
        details={"previous_session_id": str(old_session_id), "device_id": str(device_id)},
    )
    return AdminCredentials(
        access_token=access.token,
        access_expires_at=access.expires_at,
        refresh_token=new_refresh,
        refresh_expires_at=new_expiry,
        session_id=new_session_id,
    )


def logout_admin_session(
    connection: Connection,
    *,
    session_id: UUID,
    admin_user_id: UUID,
    source_ip: str,
) -> bool:
    """Revoke one session and append an audit event in the same transaction."""
    row = connection.execute(
        "SELECT id FROM admin_sessions WHERE id = %s AND admin_user_id = %s",
        (session_id, admin_user_id),
    ).fetchone()
    if row is None:
        return False
    changed = revoke_session(connection, session_id=session_id)
    if changed:
        record_admin_audit_event(
            connection,
            actor_admin_user_id=admin_user_id,
            action="admin.session.revoked",
            resource_type="admin_session",
            resource_id=str(session_id),
            outcome="success",
            source_ip=source_ip,
        )
    return changed


def logout_all_admin_sessions(
    connection: Connection,
    *,
    admin_user_id: UUID,
    source_ip: str,
) -> int:
    """Revoke all sessions for one admin and audit the aggregate action."""
    count = revoke_all_admin_sessions(connection, admin_user_id=admin_user_id)
    record_admin_audit_event(
        connection,
        actor_admin_user_id=admin_user_id,
        action="admin.sessions.revoked_all",
        resource_type="admin_user",
        resource_id=str(admin_user_id),
        outcome="success",
        source_ip=source_ip,
        details={"revoked_session_count": count},
    )
    return count
