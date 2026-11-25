"""Verify a device signature before atomically consuming its challenge.

The device public key is stored as PEM in admin_devices.public_key. The caller
owns the transaction and must commit/rollback the result.
"""
from __future__ import annotations

from uuid import UUID

from psycopg import Connection

from app.security.challenge_repository import consume_challenge
from app.security.device_proof import verify_device_proof


def verify_and_consume_device_challenge(
    connection: Connection,
    *,
    challenge_id: UUID,
    admin_user_id: UUID,
    device_id: UUID,
    nonce: bytes,
    purpose: str,
    signature: bytes,
) -> bool:
    """Verify registered-device proof, then consume the exact challenge once.

    Invalid signatures never consume the challenge. The challenge repository
    performs the final conditional UPDATE, preventing replay under concurrency.
    """
    row = connection.execute(
        """
        SELECT d.public_key, d.key_algorithm
        FROM admin_devices AS d
        JOIN admin_users AS a ON a.id = d.admin_user_id
        WHERE d.id = %s
          AND d.admin_user_id = %s
          AND d.revoked_at IS NULL
          AND a.status = 'active'
        """,
        (device_id, admin_user_id),
    ).fetchone()
    if row is None:
        return False

    public_key_pem, algorithm = row
    if not verify_device_proof(
        public_key_pem=bytes(public_key_pem),
        algorithm=algorithm,
        challenge_id=challenge_id,
        nonce=nonce,
        purpose=purpose,
        signature=signature,
    ):
        return False

    return consume_challenge(
        connection,
        challenge_id=challenge_id,
        admin_user_id=admin_user_id,
        device_id=device_id,
        nonce=nonce,
        purpose=purpose,
    )
