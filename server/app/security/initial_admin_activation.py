"""Atomic completion of first administrator TOTP enrollment."""
from datetime import datetime
from uuid import UUID

from psycopg import Connection

from app.security.admin_repository import (
    activate_pending_admin_account,
    activate_pending_totp_enrollment,
)
from app.security.mfa_encryption import decrypt_totp_secret
from app.security.totp import verify_totp_code


def complete_initial_admin_enrollment(
    connection: Connection,
    *,
    admin_user_id: UUID,
    code: str,
    encryption_key: bytes,
    now: datetime | None = None,
) -> bool:
    """Verify staged TOTP and activate the pending admin in the caller's transaction.

    Returns False for absent/expired enrollment or an invalid code. If the
    database cannot activate the account after TOTP promotion, raises so the
    caller must roll back; never commit a partially completed enrollment.
    """
    if not isinstance(admin_user_id, UUID):
        raise TypeError("admin_user_id must be a UUID")
    row = connection.execute(
        """
        SELECT pending_totp_secret_ciphertext
        FROM admin_mfa
        WHERE admin_user_id = %s
          AND totp_enabled_at IS NULL
          AND pending_totp_secret_ciphertext IS NOT NULL
          AND pending_totp_expires_at > now()
        """,
        (admin_user_id,),
    ).fetchone()
    if row is None:
        return False

    secret = decrypt_totp_secret(
        ciphertext=bytes(row[0]),
        key=encryption_key,
        admin_user_id=admin_user_id,
    )
    matched_step = verify_totp_code(secret, code, now=now)
    if matched_step is None:
        return False

    if not activate_pending_totp_enrollment(
        connection, admin_user_id=admin_user_id, matched_step=matched_step
    ):
        return False
    if not activate_pending_admin_account(connection, admin_user_id=admin_user_id):
        raise RuntimeError(
            "initial administrator activation failed; caller must roll back"
        )
    return True
