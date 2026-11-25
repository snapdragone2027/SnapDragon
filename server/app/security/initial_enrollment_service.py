"""Orchestrate the first administrator enrollment after an operator invitation.

This is a service primitive, not an HTTP route. The caller must apply shared
rate limits, own one PostgreSQL transaction, commit before returning the
provisioning URI, and never log the returned URI or invitation token.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from psycopg import Connection

from app.security.admin_enrollment import redeem_admin_invitation
from app.security.admin_repository import save_pending_totp_enrollment
from app.security.audit_repository import record_admin_audit_event
from app.security.initial_device_enrollment import register_initial_admin_device
from app.security.mfa_encryption import encrypt_totp_secret
from app.security.passwords import hash_password
from app.security.totp import build_totp_provisioning_uri, generate_totp_secret


@dataclass(frozen=True)
class InitialAdminEnrollment:
    admin_user_id: UUID
    device_id: UUID
    totp_provisioning_uri: str


def begin_initial_admin_enrollment(
    connection: Connection,
    *,
    invitation_token: str,
    password: str,
    device_label: str,
    device_public_key_pem: bytes,
    mfa_encryption_key: bytes,
    source_ip: str | None = None,
) -> InitialAdminEnrollment | None:
    """Redeem invite, register first device, and stage encrypted TOTP atomically.

    Invalid invitations return None. Any subsequent failure raises so the
    caller rolls back the entire transaction, including invitation consumption.
    The TOTP URI contains the plaintext secret and must be delivered exactly
    once over TLS with no-store and must never be logged.
    """
    password_hash = hash_password(password)
    admin = redeem_admin_invitation(
        connection,
        invitation_token=invitation_token,
        password_hash=password_hash,
        source_ip=source_ip,
    )
    if admin is None:
        return None

    device_id = register_initial_admin_device(
        connection,
        admin_user_id=admin.id,
        device_label=device_label,
        public_key_pem=device_public_key_pem,
    )
    if device_id is None:
        raise RuntimeError("initial device registration failed; caller must roll back")

    secret = generate_totp_secret()
    encrypted_secret = encrypt_totp_secret(
        secret=secret,
        key=mfa_encryption_key,
        admin_user_id=admin.id,
    )
    if not save_pending_totp_enrollment(
        connection,
        admin_user_id=admin.id,
        encrypted_secret=encrypted_secret,
    ):
        raise RuntimeError("TOTP staging failed; caller must roll back")

    record_admin_audit_event(
        connection,
        actor_admin_user_id=None,
        action="admin.enrollment.initial_device_registered",
        resource_type="admin_device",
        resource_id=str(device_id),
        outcome="success",
        source_ip=source_ip,
        details={"admin_user_id": str(admin.id), "key_registration": "public_key"},
    )

    return InitialAdminEnrollment(
        admin_user_id=admin.id,
        device_id=device_id,
        totp_provisioning_uri=build_totp_provisioning_uri(
            secret, admin.email
        ),
    )
