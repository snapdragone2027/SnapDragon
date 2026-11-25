"""Emergency trusted-device revocation for lost or stolen administrator phones."""
from uuid import UUID

from psycopg import Connection

from app.security.audit_repository import record_admin_audit_event


def revoke_admin_device(
    connection: Connection,
    *,
    actor_admin_user_id: UUID,
    target_admin_user_id: UUID,
    device_id: UUID,
    source_ip: str | None = None,
) -> bool:
    """Revoke a device and every session bound to it in one caller-owned transaction.

    Any active platform administrator may revoke a device, including their own.
    Access tokens become unusable immediately because authentication joins through
    the now-revoked device; refresh sessions are also explicitly revoked.
    """
    for name, value in (
        ("actor_admin_user_id", actor_admin_user_id),
        ("target_admin_user_id", target_admin_user_id),
        ("device_id", device_id),
    ):
        if not isinstance(value, UUID):
            raise TypeError(f"{name} must be a UUID")

    # Lock the target device to serialize concurrent revocation attempts.
    row = connection.execute(
        """
        SELECT d.id
        FROM admin_devices AS d
        JOIN admin_users AS actor
          ON actor.id = %s AND actor.status = 'active'
        WHERE d.id = %s AND d.admin_user_id = %s
          AND d.revoked_at IS NULL
        FOR UPDATE OF d
        """,
        (actor_admin_user_id, device_id, target_admin_user_id),
    ).fetchone()
    if row is None:
        return False

    changed = connection.execute(
        """
        UPDATE admin_devices
        SET revoked_at = now()
        WHERE id = %s AND admin_user_id = %s AND revoked_at IS NULL
        RETURNING id
        """,
        (device_id, target_admin_user_id),
    ).fetchone()
    if changed is None:
        return False

    connection.execute(
        """
        UPDATE admin_sessions
        SET revoked_at = COALESCE(revoked_at, now())
        WHERE device_id = %s AND admin_user_id = %s
          AND revoked_at IS NULL
        """,
        (device_id, target_admin_user_id),
    )
    record_admin_audit_event(
        connection,
        actor_admin_user_id=actor_admin_user_id,
        action="admin.device.revoked",
        resource_type="admin_device",
        resource_id=str(device_id),
        outcome="success",
        source_ip=source_ip,
        details={"target_admin_user_id": str(target_admin_user_id),
                 "reason": "device_lost_or_stolen"},
    )
    return True
