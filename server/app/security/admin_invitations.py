"""Single-use administrator enrollment invitation primitives.

This module has no HTTP endpoint. Issuance must be called only by a controlled
bootstrap/operator workflow or an authenticated, authorized administrator.
The caller owns the PostgreSQL transaction. On consumption, create the pending
administrator in the same transaction before committing.
"""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from psycopg import Connection

_INVITATION_MARKER = "sd_inv_"  # Public format marker; not a credential.
_MIN_TTL_SECONDS = 300
_MAX_TTL_SECONDS = 86400


@dataclass(frozen=True)
class EnrollmentInvitation:
    id: UUID
    email: str
    expires_at: datetime


def _normalize_email(email: str) -> str:
    if not isinstance(email, str):
        raise TypeError("email must be a string")
    normalized = email.strip().lower()
    if (
        not normalized
        or len(normalized) > 320
        or normalized.count("@") != 1
        or any(ch.isspace() for ch in normalized)
        or normalized.startswith("@")
        or normalized.endswith("@")
    ):
        raise ValueError("email address is invalid")
    return normalized


def _token_digest(token: str) -> bytes:
    if not isinstance(token, str) or not token.startswith(_INVITATION_MARKER):
        raise ValueError("invitation token is invalid")
    if len(token) > 256:
        raise ValueError("invitation token is invalid")
    return hashlib.sha256(token.encode("utf-8")).digest()


def create_enrollment_invitation(
    connection: Connection,
    *,
    email: str,
    created_by_admin_user_id: UUID | None = None,
    ttl_seconds: int = 1800,
) -> tuple[EnrollmentInvitation, str]:
    """Create a one-time invitation and return its raw token exactly once.

    This is a repository primitive, not a public signup API. The caller must
    commit before delivering the token through a separate trusted channel.
    """
    normalized_email = _normalize_email(email)
    if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int):
        raise TypeError("ttl_seconds must be an integer")
    if not _MIN_TTL_SECONDS <= ttl_seconds <= _MAX_TTL_SECONDS:
        raise ValueError("ttl_seconds must be between 300 and 86400")
    if created_by_admin_user_id is not None and not isinstance(created_by_admin_user_id, UUID):
        raise TypeError("created_by_admin_user_id must be a UUID or None")

    invitation_id = uuid4()
    token = _INVITATION_MARKER + secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
    connection.execute(
        """
        INSERT INTO admin_enrollment_invitations (
            id, email_normalized, token_hash, created_by_admin_user_id, expires_at
        )
        VALUES (%s, %s, %s, %s, %s)
        """,
        (
            invitation_id,
            normalized_email,
            hashlib.sha256(token.encode("utf-8")).digest(),
            created_by_admin_user_id,
            expires_at,
        ),
    )
    return EnrollmentInvitation(invitation_id, normalized_email, expires_at), token


def consume_enrollment_invitation(
    connection: Connection,
    *,
    token: str,
) -> EnrollmentInvitation | None:
    """Atomically consume a live invitation once; caller creates admin then commits.

    A missing, expired, malformed, or already-consumed token returns None.
    The token itself is never persisted or included in logs.
    """
    try:
        digest = _token_digest(token)
    except (TypeError, ValueError):
        return None

    row = connection.execute(
        """
        UPDATE admin_enrollment_invitations
        SET consumed_at = now()
        WHERE token_hash = %s
          AND consumed_at IS NULL
          AND expires_at > now()
        RETURNING id, email_normalized, expires_at
        """,
        (digest,),
    ).fetchone()
    if row is None:
        return None
    return EnrollmentInvitation(*row)


def redeem_enrollment_invitation(
    connection: Connection,
    *,
    email: str,
    token: str,
    password_hash: str,
):
    """Atomically consume an email-bound invitation and create a pending admin.

    The caller owns the transaction and must roll it back if any subsequent
    device/MFA enrollment step fails. Invalid, expired, consumed, or
    email-mismatched invitations return None without creating an account.
    The supplied password must already be an Argon2id hash.
    """
    from app.security.admin_repository import create_admin_user
    from app.security.audit_repository import record_admin_audit_event

    normalized_email = _normalize_email(email)
    try:
        digest = _token_digest(token)
    except (TypeError, ValueError):
        return None

    # Claim the invitation only when both the secret and normalized email match.
    # The UPDATE lock serializes concurrent redemption attempts.
    row = connection.execute(
        """
        UPDATE admin_enrollment_invitations
        SET consumed_at = now()
        WHERE token_hash = %s
          AND email_normalized = %s
          AND consumed_at IS NULL
          AND expires_at > now()
        RETURNING id
        """,
        (digest, normalized_email),
    ).fetchone()
    if row is None:
        return None

    # This insert is in the same caller-owned transaction. If it fails (for
    # example, duplicate email), the caller must roll back the token claim too.
    admin = create_admin_user(
        connection,
        email=normalized_email,
        password_hash=password_hash,
    )
    record_admin_audit_event(
        connection,
        actor_admin_user_id=None,
        action="admin.invitation.redeemed",
        resource_type="admin_user",
        resource_id=str(admin.id),
        outcome="success",
        details={"enrollment": "invitation", "status": "pending"},
    )
    return admin
