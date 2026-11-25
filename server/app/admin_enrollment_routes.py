"""Controlled first-administrator enrollment over one-time invitations.

Invitation creation is intentionally not exposed. An operator must create and
deliver each invitation through a trusted out-of-band channel. Redemption
creates a pending account, binds one device key, and stages encrypted TOTP.
The account becomes active only after device proof and a valid TOTP code.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from psycopg import Connection

from app.database import get_database_connection
from app.runtime_security import (
    get_mfa_encryption_key,
    get_rate_limit_secret,
    get_redis_client,
)
from app.security.admin_enrollment import redeem_admin_invitation
from app.security.admin_repository import save_pending_totp_enrollment
from app.security.audit_repository import record_admin_audit_event
from app.security.challenge_repository import consume_challenge, issue_challenge
from app.security.device_proof import decode_nonce, verify_device_proof
from app.security.initial_admin_activation import complete_initial_admin_enrollment
from app.security.initial_device_enrollment import register_initial_admin_device
from app.security.mfa_encryption import encrypt_totp_secret
from app.security.passwords import hash_password
from app.security.rate_limits import (
    RedisEvalClient,
    build_rate_limit_key,
    consume_rate_limit,
)
from app.security.totp import build_totp_provisioning_uri, generate_totp_secret

router = APIRouter(prefix="/admin/enrollment", tags=["administrator-enrollment"])


class RedeemInvitationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invitation_token: str = Field(min_length=40, max_length=256)
    password: str = Field(min_length=12, max_length=1024)
    device_label: str = Field(min_length=1, max_length=120)
    public_key_pem: str = Field(min_length=32, max_length=8192)


class RenewEnrollmentChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    admin_user_id: UUID
    device_id: UUID


class CompleteEnrollmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    admin_user_id: str = Field(min_length=36, max_length=36)
    device_id: str = Field(min_length=36, max_length=36)
    challenge_id: str = Field(min_length=36, max_length=36)
    challenge_nonce: str = Field(min_length=40, max_length=44)
    device_signature: str = Field(min_length=40, max_length=512)
    totp_code: str = Field(pattern=r"^[0-9]{6}$")


def _source_ip(request: Request) -> str:
    # Do not trust forwarded headers until a specific proxy chain is configured.
    return request.client.host if request.client else "unknown"


def _redis_dependency():
    try:
        yield from get_redis_client()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Enrollment service is unavailable",
        ) from exc


def _security_secret() -> bytes:
    try:
        return get_rate_limit_secret()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Enrollment service is unavailable",
        ) from exc


def _rate_limit(
    redis: RedisEvalClient,
    *,
    secret: bytes,
    source_ip: str,
    identity: str,
) -> None:
    try:
        ip_key = build_rate_limit_key(
            secret, scope="admin-enrollment-ip", identity=source_ip
        )
        identity_key = build_rate_limit_key(
            secret, scope="admin-enrollment-identity", identity=identity
        )
        ip_ok, _, _ = consume_rate_limit(
            redis, key=ip_key, limit=20, window_seconds=900
        )
        identity_ok, _, _ = consume_rate_limit(
            redis, key=identity_key, limit=6, window_seconds=900
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Enrollment service is unavailable",
        ) from exc
    if not ip_ok or not identity_ok:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many enrollment attempts",
            headers={"Retry-After": "900"},
        )


def _decode_signature(encoded: str) -> bytes:
    if not isinstance(encoded, str) or not 40 <= len(encoded) <= 512:
        raise ValueError("invalid device signature")
    try:
        padded = encoded + "=" * (-len(encoded) % 4)
        signature = base64.b64decode(padded, altchars=b"-_", validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("invalid device signature") from exc
    if not 32 <= len(signature) <= 256:
        raise ValueError("invalid device signature")
    return signature


@router.post("/redeem", status_code=status.HTTP_201_CREATED)
def redeem_invitation(
    payload: RedeemInvitationRequest,
    request: Request,
    connection: Connection = Depends(get_database_connection),
    redis: RedisEvalClient = Depends(_redis_dependency),
) -> dict[str, object]:
    """Redeem one operator-issued invitation and stage device-bound TOTP."""
    source_ip = _source_ip(request)
    secret_key = _security_secret()
    token_identity = hashlib.sha256(payload.invitation_token.encode("utf-8")).hexdigest()
    _rate_limit(
        redis, secret=secret_key, source_ip=source_ip, identity=token_identity
    )

    try:
        password_hash = hash_password(payload.password)
        admin = redeem_admin_invitation(
            connection,
            invitation_token=payload.invitation_token,
            password_hash=password_hash,
            source_ip=source_ip,
        )
        if admin is None:
            connection.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invitation is invalid, expired, or already used",
            )

        device_id = register_initial_admin_device(
            connection,
            admin_user_id=admin.id,
            device_label=payload.device_label,
            public_key_pem=payload.public_key_pem.encode("utf-8"),
        )
        if device_id is None:
            connection.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invitation enrollment could not be completed",
            )

        totp_secret = generate_totp_secret()
        encrypted_secret = encrypt_totp_secret(
            secret=totp_secret,
            key=get_mfa_encryption_key(),
            admin_user_id=admin.id,
        )
        if not save_pending_totp_enrollment(
            connection,
            admin_user_id=admin.id,
            encrypted_secret=encrypted_secret,
        ):
            connection.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="MFA enrollment could not be staged",
            )

        challenge = issue_challenge(
            connection,
            admin_user_id=admin.id,
            device_id=device_id,
            purpose="initial_enrollment",
        )
        provisioning_uri = build_totp_provisioning_uri(
            totp_secret, admin.email
        )
        connection.commit()
    except HTTPException:
        raise
    except Exception as exc:
        connection.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Enrollment service is unavailable",
        ) from exc

    # The provisioning URI contains the TOTP secret. It is returned once only;
    # global API middleware sets Cache-Control: no-store.
    return {
        "admin_user_id": str(admin.id),
        "device_id": str(device_id),
        "provisioning_uri": provisioning_uri,
        "challenge_id": str(challenge.id),
        "challenge_nonce": base64.urlsafe_b64encode(challenge.nonce)
        .rstrip(b"=").decode("ascii"),
        "challenge_expires_at": challenge.expires_at.isoformat(),
        "next_step": "Sign the initial_enrollment challenge with the registered device and submit a current six-digit authenticator code.",
    }


@router.post("/challenge")
def renew_enrollment_challenge(
    payload: RenewEnrollmentChallengeRequest,
    request: Request,
    connection: Connection = Depends(get_database_connection),
    redis: RedisEvalClient = Depends(_redis_dependency),
) -> dict[str, object]:
    """Issue a fresh short-lived proof challenge for a still-pending enrollment."""
    source_ip = _source_ip(request)
    _rate_limit(
        redis,
        secret=_security_secret(),
        source_ip=source_ip,
        identity=str(payload.admin_user_id),
    )

    try:
        eligible = connection.execute(
            """
            SELECT 1
            FROM admin_users AS a
            JOIN admin_devices AS d ON d.admin_user_id = a.id
            JOIN admin_mfa AS m ON m.admin_user_id = a.id
            WHERE a.id = %s
              AND a.status = 'pending'
              AND d.id = %s
              AND d.revoked_at IS NULL
              AND m.totp_enabled_at IS NULL
              AND m.pending_totp_secret_ciphertext IS NOT NULL
              AND m.pending_totp_expires_at > now()
            """,
            (payload.admin_user_id, payload.device_id),
        ).fetchone()
        if eligible is None:
            connection.rollback()
            raise HTTPException(status_code=401, detail="Enrollment challenge unavailable")

        challenge = issue_challenge(
            connection,
            admin_user_id=payload.admin_user_id,
            device_id=payload.device_id,
            purpose="initial_enrollment",
        )
        record_admin_audit_event(
            connection,
            actor_admin_user_id=None,
            action="admin.enrollment.challenge_renewed",
            resource_type="admin_user",
            resource_id=str(payload.admin_user_id),
            outcome="success",
            source_ip=source_ip,
            details={"device_id": str(payload.device_id)},
        )
        connection.commit()
    except HTTPException:
        raise
    except Exception as exc:
        connection.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Enrollment service is unavailable",
        ) from exc

    return {
        "challenge_id": str(challenge.id),
        "challenge_nonce": base64.urlsafe_b64encode(challenge.nonce)
        .rstrip(b"=").decode("ascii"),
        "challenge_expires_at": challenge.expires_at.isoformat(),
    }


@router.post("/complete")
def complete_enrollment(
    payload: CompleteEnrollmentRequest,
    request: Request,
    connection: Connection = Depends(get_database_connection),
    redis: RedisEvalClient = Depends(_redis_dependency),
) -> dict[str, bool]:
    """Activate a pending admin only after device signature and TOTP proof."""
    from uuid import UUID

    try:
        admin_id = UUID(payload.admin_user_id)
        device_id = UUID(payload.device_id)
        challenge_id = UUID(payload.challenge_id)
        nonce = decode_nonce(payload.challenge_nonce)
        signature = _decode_signature(payload.device_signature)
    except (ValueError, TypeError):
        raise HTTPException(status_code=401, detail="Enrollment proof rejected")

    source_ip = _source_ip(request)
    _rate_limit(
        redis,
        secret=_security_secret(),
        source_ip=source_ip,
        identity=str(admin_id),
    )

    try:
        row = connection.execute(
            """
            SELECT d.public_key, d.key_algorithm
            FROM admin_users AS a
            JOIN admin_devices AS d ON d.admin_user_id = a.id
            WHERE a.id = %s
              AND a.status = 'pending'
              AND d.id = %s
              AND d.revoked_at IS NULL
            """,
            (admin_id, device_id),
        ).fetchone()
        if row is None or not verify_device_proof(
            public_key_pem=bytes(row[0]),
            algorithm=row[1],
            challenge_id=challenge_id,
            nonce=nonce,
            purpose="initial_enrollment",
            signature=signature,
        ):
            connection.rollback()
            raise HTTPException(status_code=401, detail="Enrollment proof rejected")

        if not consume_challenge(
            connection,
            challenge_id=challenge_id,
            admin_user_id=admin_id,
            device_id=device_id,
            nonce=nonce,
            purpose="initial_enrollment",
        ):
            connection.rollback()
            raise HTTPException(status_code=401, detail="Enrollment proof rejected")

        activated = complete_initial_admin_enrollment(
            connection,
            admin_user_id=admin_id,
            code=payload.totp_code,
            encryption_key=get_mfa_encryption_key(),
        )
        if not activated:
            connection.rollback()
            raise HTTPException(status_code=401, detail="Enrollment proof rejected")

        record_admin_audit_event(
            connection,
            actor_admin_user_id=admin_id,
            action="admin.enrollment.completed",
            resource_type="admin_user",
            resource_id=str(admin_id),
            outcome="success",
            source_ip=source_ip,
            details={"device_id": str(device_id), "mfa": "totp"},
        )
        connection.commit()
    except HTTPException:
        raise
    except Exception as exc:
        connection.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Enrollment service is unavailable",
        ) from exc

    return {"activated": True}
