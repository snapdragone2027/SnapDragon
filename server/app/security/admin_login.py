"""Atomic administrator login-factor verification.

This service is intentionally not exposed as an HTTP route yet. The caller
must wrap it in a PostgreSQL transaction and commit only on success. A denied
attempt must be rolled back so a partially consumed challenge/MFA step cannot
be persisted.
"""
from __future__ import annotations

from uuid import UUID

from psycopg import Connection

from app.security.admin_repository import get_admin_by_email, consume_totp_step
from app.security.audit_repository import record_admin_audit_event
from app.security.device_challenge_service import verify_and_consume_device_challenge
from app.security.mfa_encryption import decrypt_totp_secret
from app.security.passwords import verify_password
from app.security.rate_limits import (
    RedisEvalClient,
    build_rate_limit_key,
    consume_rate_limit,
)
from app.security.totp import verify_totp_code


class AdminLoginDenied(Exception):
    """Generic login rejection; do not reveal which factor failed."""


class AdminLoginUnavailable(Exception):
    """A required security dependency is unavailable; fail closed."""


def authenticate_admin_device(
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
) -> UUID:
    """Verify password, TOTP, and trusted-device proof as one DB transaction.

    Redis throttling is shared across API instances and fails closed. The raw
    TOTP secret is decrypted only in memory. Device proof is verified before
    the one-time challenge and TOTP counter are consumed.
    """
    if not isinstance(device_id, UUID) or not isinstance(challenge_id, UUID):
        raise TypeError("device_id and challenge_id must be UUIDs")
    if not isinstance(source_ip, str) or not source_ip or len(source_ip) > 64:
        raise ValueError("source_ip must be a bounded non-empty string")
    if not isinstance(password, str) or len(password) > 1024:
        raise ValueError("password must be a bounded string")

    try:
        email_key = build_rate_limit_key(
            rate_limit_secret, scope="admin-login-email", identity=email.strip().lower()
        )
        ip_key = build_rate_limit_key(
            rate_limit_secret, scope="admin-login-ip", identity=source_ip
        )
        email_allowed, _, _ = consume_rate_limit(
            redis, key=email_key, limit=8, window_seconds=900
        )
        ip_allowed, _, _ = consume_rate_limit(
            redis, key=ip_key, limit=30, window_seconds=900
        )
    except Exception as exc:
        # Redis outages or malformed responses must never disable throttling.
        raise AdminLoginUnavailable("authentication service unavailable") from exc

    if not email_allowed or not ip_allowed:
        raise AdminLoginDenied("invalid administrator credentials")

    admin = get_admin_by_email(connection, email=email)
    if admin is None or admin.status != "active":
        raise AdminLoginDenied("invalid administrator credentials")
    if not verify_password(password, admin.password_hash):
        raise AdminLoginDenied("invalid administrator credentials")

    mfa_row = connection.execute(
        """
        SELECT totp_secret_ciphertext
        FROM admin_mfa
        WHERE admin_user_id = %s
          AND totp_enabled_at IS NOT NULL
        """,
        (admin.id,),
    ).fetchone()
    if mfa_row is None or mfa_row[0] is None:
        raise AdminLoginDenied("invalid administrator credentials")

    try:
        totp_secret = decrypt_totp_secret(
            ciphertext=bytes(mfa_row[0]),
            key=mfa_encryption_key,
            admin_user_id=admin.id,
        )
    except (TypeError, ValueError) as exc:
        raise AdminLoginUnavailable("authentication service unavailable") from exc

    matched_step = verify_totp_code(totp_secret, totp_code)
    if matched_step is None:
        raise AdminLoginDenied("invalid administrator credentials")

    proof_valid = verify_and_consume_device_challenge(
        connection,
        challenge_id=challenge_id,
        admin_user_id=admin.id,
        device_id=device_id,
        nonce=challenge_nonce,
        purpose="login",
        signature=device_signature,
    )
    if not proof_valid:
        raise AdminLoginDenied("invalid administrator credentials")

    if not consume_totp_step(
        connection, admin_user_id=admin.id, matched_step=matched_step
    ):
        # Caller must roll back the transaction, including challenge consumption.
        raise AdminLoginDenied("invalid administrator credentials")

    record_admin_audit_event(
        connection,
        actor_admin_user_id=admin.id,
        action="admin.login.factors_verified",
        resource_type="admin_session",
        outcome="success",
        source_ip=source_ip,
        details={"device_id": str(device_id), "mfa": "totp", "device_proof": True},
    )
    return admin.id
