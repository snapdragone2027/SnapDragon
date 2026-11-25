"""Small, parameterized PostgreSQL repository for platform administrator records.

Callers own the connection and transaction boundary. Passwords must already be
Argon2id hashes; plaintext passwords are never accepted by this module.
"""
from dataclasses import dataclass
from uuid import UUID, uuid4

from psycopg import Connection


@dataclass(frozen=True)
class AdminUser:
    id: UUID
    email: str
    password_hash: str
    role: str
    status: str


def _normalize_email(email: str) -> str:
    if not isinstance(email, str):
        raise TypeError("email must be a string")
    normalized = email.strip().lower()
    if not normalized or len(normalized) > 320 or "@" not in normalized:
        raise ValueError("email address is invalid")
    return normalized


def _validate_password_hash(password_hash: str) -> None:
    if not isinstance(password_hash, str) or not password_hash.startswith("$argon2id$"):
        raise ValueError("password_hash must be an encoded Argon2id hash")
    if not 20 <= len(password_hash) <= 512:
        raise ValueError("password_hash has an invalid length")


def create_admin_user(
    connection: Connection,
    *,
    email: str,
    password_hash: str,
) -> AdminUser:
    """Insert a pending platform_admin; caller must commit or roll back."""
    normalized_email = _normalize_email(email)
    _validate_password_hash(password_hash)
    user_id = uuid4()
    row = connection.execute(
        """
        INSERT INTO admin_users (id, email_normalized, password_hash, role, status)
        VALUES (%s, %s, %s, 'platform_admin', 'pending')
        RETURNING id, email_normalized, password_hash, role, status
        """,
        (user_id, normalized_email, password_hash),
    ).fetchone()
    return AdminUser(*row)


def get_admin_by_email(connection: Connection, *, email: str) -> AdminUser | None:
    """Fetch one administrator by normalized email using a bound SQL parameter."""
    normalized_email = _normalize_email(email)
    row = connection.execute(
        """
        SELECT id, email_normalized, password_hash, role, status
        FROM admin_users
        WHERE email_normalized = %s
        """,
        (normalized_email,),
    ).fetchone()
    return AdminUser(*row) if row is not None else None


def save_pending_totp_enrollment(
    connection: Connection,
    *,
    admin_user_id: UUID,
    encrypted_secret: bytes,
) -> bool:
    """Save only encrypted TOTP material for a 10-minute pending enrollment.

    The caller must encrypt using a KMS-provided key and own the transaction.
    Existing enabled MFA cannot be replaced through this enrollment operation.
    """
    if not isinstance(admin_user_id, UUID):
        raise TypeError("admin_user_id must be a UUID")
    if not isinstance(encrypted_secret, bytes) or len(encrypted_secret) < 29:
        raise ValueError("encrypted_secret is malformed")
    row = connection.execute(
        """
        INSERT INTO admin_mfa (
            admin_user_id, pending_totp_secret_ciphertext, pending_totp_expires_at
        )
        SELECT id, %s, now() + interval '10 minutes'
        FROM admin_users
        WHERE id = %s AND status IN ('pending', 'active')
        ON CONFLICT (admin_user_id) DO UPDATE
        SET pending_totp_secret_ciphertext = EXCLUDED.pending_totp_secret_ciphertext,
            pending_totp_expires_at = EXCLUDED.pending_totp_expires_at
        WHERE admin_mfa.totp_enabled_at IS NULL
        RETURNING admin_user_id
        """,
        (encrypted_secret, admin_user_id),
    ).fetchone()
    return row is not None


def activate_pending_totp_enrollment(
    connection: Connection,
    *,
    admin_user_id: UUID,
    matched_step: int,
) -> bool:
    """Activate a pending enrollment after the caller verifies its TOTP code.

    The pending ciphertext is promoted atomically and the proving time-step is
    consumed in the same UPDATE. Expired enrollments and replayed steps fail.
    Caller must commit before reporting enrollment success.
    """
    if not isinstance(admin_user_id, UUID):
        raise TypeError("admin_user_id must be a UUID")
    if isinstance(matched_step, bool) or not isinstance(matched_step, int):
        raise TypeError("matched_step must be an integer")
    if matched_step < 0:
        raise ValueError("matched_step must be non-negative")
    row = connection.execute(
        """
        UPDATE admin_mfa
        SET totp_secret_ciphertext = pending_totp_secret_ciphertext,
            totp_enabled_at = now(),
            last_accepted_totp_step = %s,
            pending_totp_secret_ciphertext = NULL,
            pending_totp_expires_at = NULL
        WHERE admin_user_id = %s
          AND totp_enabled_at IS NULL
          AND pending_totp_secret_ciphertext IS NOT NULL
          AND pending_totp_expires_at > now()
          AND (last_accepted_totp_step IS NULL
               OR last_accepted_totp_step < %s)
        RETURNING admin_user_id
        """,
        (matched_step, admin_user_id, matched_step),
    ).fetchone()
    return row is not None


def consume_totp_step(
    connection: Connection,
    *,
    admin_user_id: UUID,
    matched_step: int,
) -> bool:
    """Atomically accept a TOTP time-step at most once.

    The caller owns the transaction and must commit the successful update.
    """
    if not isinstance(admin_user_id, UUID):
        raise TypeError("admin_user_id must be a UUID")
    if isinstance(matched_step, bool) or not isinstance(matched_step, int):
        raise TypeError("matched_step must be an integer")
    if matched_step < 0:
        raise ValueError("matched_step must be non-negative")
    row = connection.execute(
        """
        UPDATE admin_mfa
        SET last_accepted_totp_step = %s
        WHERE admin_user_id = %s
          AND totp_enabled_at IS NOT NULL
          AND (last_accepted_totp_step IS NULL
               OR last_accepted_totp_step < %s)
        RETURNING admin_user_id
        """,
        (matched_step, admin_user_id, matched_step),
    ).fetchone()
    return row is not None


def store_recovery_code_hash(
    connection: Connection,
    *,
    admin_user_id: UUID,
    code_hash: bytes,
) -> UUID:
    """Store only a SHA-256-sized recovery-code digest, never the raw code."""
    if not isinstance(admin_user_id, UUID):
        raise TypeError("admin_user_id must be a UUID")
    if not isinstance(code_hash, bytes) or len(code_hash) != 32:
        raise ValueError("code_hash must be exactly 32 bytes")
    code_id = uuid4()
    connection.execute(
        """
        INSERT INTO admin_recovery_codes (id, admin_user_id, code_hash)
        VALUES (%s, %s, %s)
        """,
        (code_id, admin_user_id, code_hash),
    )
    return code_id


def consume_recovery_code(
    connection: Connection,
    *,
    admin_user_id: UUID,
    code_hash: bytes,
) -> bool:
    """Atomically consume a recovery-code digest once; caller owns transaction."""
    if not isinstance(admin_user_id, UUID):
        raise TypeError("admin_user_id must be a UUID")
    if not isinstance(code_hash, bytes) or len(code_hash) != 32:
        raise ValueError("code_hash must be exactly 32 bytes")
    row = connection.execute(
        """
        UPDATE admin_recovery_codes
        SET used_at = now()
        WHERE admin_user_id = %s
          AND code_hash = %s
          AND used_at IS NULL
        RETURNING id
        """,
        (admin_user_id, code_hash),
    ).fetchone()
    return row is not None



def activate_pending_admin_account(
    connection,
    *,
    admin_user_id: UUID,
) -> bool:
    """Activate only after TOTP is enabled and a non-revoked device exists."""
    if not isinstance(admin_user_id, UUID):
        raise TypeError("admin_user_id must be a UUID")
    row = connection.execute(
        """
        UPDATE admin_users AS u
        SET status = 'active', updated_at = now()
        WHERE u.id = %s
          AND u.status = 'pending'
          AND EXISTS (
              SELECT 1 FROM admin_mfa AS m
              WHERE m.admin_user_id = u.id
                AND m.totp_enabled_at IS NOT NULL
                AND m.totp_secret_ciphertext IS NOT NULL
          )
          AND EXISTS (
              SELECT 1 FROM admin_devices AS d
              WHERE d.admin_user_id = u.id AND d.revoked_at IS NULL
          )
        RETURNING u.id
        """,
        (admin_user_id,),
    ).fetchone()
    return row is not None
