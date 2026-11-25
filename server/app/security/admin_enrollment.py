"""Atomic invitation redemption for pending administrator account creation.

The caller owns the PostgreSQL transaction and must commit before reporting
success. This module deliberately does not expose public HTTP signup or create
an active administrator: device registration and MFA proof must follow.
"""
from __future__ import annotations

from uuid import UUID

from psycopg import Connection

from app.security.admin_invitations import consume_enrollment_invitation
from app.security.admin_repository import AdminUser, create_admin_user
from app.security.audit_repository import record_admin_audit_event


def redeem_admin_invitation(
    connection: Connection,
    *,
    invitation_token: str,
    password_hash: str,
    request_id: UUID | None = None,
    source_ip: str | None = None,
) -> AdminUser | None:
    """Consume an invitation and create its email-bound pending admin atomically.

    The raw invitation token is never logged or persisted. If account creation
    or audit insertion fails, the caller must roll back the same transaction,
    restoring the invitation's unconsumed state.
    """
    invitation = consume_enrollment_invitation(
        connection, token=invitation_token
    )
    if invitation is None:
        return None

    admin = create_admin_user(
        connection,
        email=invitation.email,
        password_hash=password_hash,
    )
    record_admin_audit_event(
        connection,
        action="admin.enrollment.invitation_redeemed",
        resource_type="admin_user",
        resource_id=str(admin.id),
        outcome="success",
        actor_admin_user_id=None,
        request_id=request_id,
        source_ip=source_ip,
        details={"invitation_id": str(invitation.id)},
    )
    return admin
