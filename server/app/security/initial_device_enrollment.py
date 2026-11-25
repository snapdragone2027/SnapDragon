"""Safe first-device registration for a pending administrator."""
from uuid import UUID, uuid4

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519


def register_initial_admin_device(
    connection,
    *,
    admin_user_id: UUID,
    device_label: str,
    public_key_pem: bytes,
) -> UUID | None:
    """Register exactly one initial public key for a pending admin.

    The caller owns the transaction. Only public PEM keys are accepted; private
    keys and unsupported curves/algorithms are rejected before any database write.
    """
    if not isinstance(admin_user_id, UUID):
        raise TypeError("admin_user_id must be a UUID")
    if not isinstance(device_label, str):
        raise TypeError("device_label must be a string")
    label = device_label.strip()
    if not label or len(label) > 120:
        raise ValueError("device_label must contain 1 to 120 characters")
    if not isinstance(public_key_pem, bytes) or not 1 <= len(public_key_pem) <= 8192:
        raise ValueError("public_key_pem is malformed")
    try:
        key = serialization.load_pem_public_key(public_key_pem)
    except (ValueError, TypeError) as exc:
        raise ValueError("a valid PEM public key is required") from exc

    if isinstance(key, ed25519.Ed25519PublicKey):
        algorithm = "Ed25519"
    elif isinstance(key, ec.EllipticCurvePublicKey) and isinstance(key.curve, ec.SECP256R1):
        algorithm = "P-256"
    else:
        raise ValueError("only Ed25519 and P-256 public keys are supported")

    encoded_key = key.public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    if not 32 <= len(encoded_key) <= 512:
        raise ValueError("public key has an invalid encoded length")

    # Serialize first-device attempts for this admin to prevent concurrent duplicates.
    connection.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
        (str(admin_user_id),),
    )
    device_id = uuid4()
    row = connection.execute(
        """
        INSERT INTO admin_devices (id, admin_user_id, device_label, public_key, key_algorithm)
        SELECT %s, u.id, %s, %s, %s
        FROM admin_users AS u
        WHERE u.id = %s
          AND u.status = 'pending'
          AND NOT EXISTS (
              SELECT 1 FROM admin_devices AS d
              WHERE d.admin_user_id = u.id AND d.revoked_at IS NULL
          )
        RETURNING id
        """,
        (device_id, label, encoded_key, algorithm, admin_user_id),
    ).fetchone()
    return row[0] if row is not None else None
