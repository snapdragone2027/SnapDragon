"""HTTP orchestration for administrator login, refresh, and logout.

Invitation issuance remains operator-only and is deliberately not exposed here.
All credentials are opaque, short-lived, device-bound, and returned only after
the database transaction commits successfully.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from psycopg import Connection

from app.database import get_database_connection
from app.runtime_security import (
    get_mfa_encryption_key,
    get_rate_limit_secret,
    get_redis_client,
)
from app.security.admin_login import AdminLoginDenied, AdminLoginUnavailable
from app.security.admin_repository import get_admin_by_email
from app.security.authentication import AuthenticationError, require_admin_principal
from app.security.challenge_repository import issue_challenge
from app.security.device_proof import decode_nonce
from app.security.rate_limits import (
    RedisEvalClient,
    build_rate_limit_key,
    consume_rate_limit,
)
from app.security.session_service import (
    login_and_issue_credentials,
    logout_admin_session,
    refresh_admin_credentials,
)

router = APIRouter(prefix="/admin/auth", tags=["administrator-auth"])


class LoginChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=320)
    device_id: UUID


class RefreshChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refresh_token: str = Field(min_length=60, max_length=128)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)
    totp_code: str = Field(pattern=r"^[0-9]{6}$")
    device_id: UUID
    challenge_id: UUID
    challenge_nonce: str = Field(min_length=40, max_length=44)
    device_signature: str = Field(min_length=40, max_length=512)


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refresh_token: str = Field(min_length=60, max_length=128)
    challenge_id: UUID
    challenge_nonce: str = Field(min_length=40, max_length=44)
    device_signature: str = Field(min_length=40, max_length=512)


def _source_ip(request: Request) -> str:
    # Deliberately ignore X-Forwarded-For; only trust the direct peer until a
    # specifically configured trusted-proxy chain is implemented.
    return request.client.host if request.client else "unknown"


def _decode_signature(encoded: str) -> bytes:
    if not isinstance(encoded, str) or not 40 <= len(encoded) <= 512:
        raise ValueError("invalid device signature")
    try:
        padded = encoded + "=" * (-len(encoded) % 4)
        value = base64.b64decode(padded, altchars=b"-_", validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("invalid device signature") from exc
    if not 32 <= len(value) <= 256:
        raise ValueError("invalid device signature")
    return value


def _throttle(
    redis: RedisEvalClient,
    *,
    secret: bytes,
    source_ip: str,
    identity: str,
    scope: str,
) -> None:
    try:
        ip_key = build_rate_limit_key(secret, scope=f"{scope}-ip", identity=source_ip)
        identity_key = build_rate_limit_key(secret, scope=scope, identity=identity)
        ip_ok, _, _ = consume_rate_limit(redis, key=ip_key, limit=30, window_seconds=900)
        identity_ok, _, _ = consume_rate_limit(
            redis, key=identity_key, limit=8, window_seconds=900
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is unavailable",
        ) from exc
    if not ip_ok or not identity_ok:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts",
            headers={"Retry-After": "900"},
        )


def _challenge_response(challenge) -> dict[str, object]:
    return {
        "challenge_id": str(challenge.id),
        "nonce": base64.urlsafe_b64encode(challenge.nonce).rstrip(b"=").decode("ascii"),
        "expires_at": challenge.expires_at.isoformat(),
    }


def _credentials_response(credentials) -> dict[str, object]:
    return {
        "access_token": credentials.access_token,
        "token_type": "Bearer",  # nosec B105 - protocol scheme label, not a secret
        "access_expires_at": credentials.access_expires_at.isoformat(),
        "refresh_token": credentials.refresh_token,
        "refresh_expires_at": credentials.refresh_expires_at.isoformat(),
        "session_id": str(credentials.session_id),
    }


@router.post("/challenge")
def create_login_challenge(
    payload: LoginChallengeRequest,
    request: Request,
    connection: Connection = Depends(get_database_connection),
    redis: RedisEvalClient = Depends(get_redis_client),
) -> dict[str, object]:
    """Issue a login proof challenge only for an active account/device."""
    source_ip = _source_ip(request)
    secret = get_rate_limit_secret()
    normalized_email = payload.email.strip().lower()
    _throttle(
        redis, secret=secret, source_ip=source_ip,
        identity=normalized_email, scope="admin-login-challenge",
    )
    try:
        admin = get_admin_by_email(connection, email=normalized_email)
    except (TypeError, ValueError):
        admin = None
    if admin is None or admin.status != "active":
        raise HTTPException(status_code=404, detail="Challenge unavailable")
    try:
        challenge = issue_challenge(
            connection, admin_user_id=admin.id, device_id=payload.device_id,
            purpose="login",
        )
        connection.commit()
    except (ValueError, TypeError):
        connection.rollback()
        raise HTTPException(status_code=404, detail="Challenge unavailable")
    except Exception:
        connection.rollback()
        raise HTTPException(status_code=503, detail="Authentication service unavailable")
    return _challenge_response(challenge)


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    connection: Connection = Depends(get_database_connection),
    redis: RedisEvalClient = Depends(get_redis_client),
) -> dict[str, object]:
    """Verify password, TOTP, and registered-device proof before issuing tokens."""
    try:
        credentials = login_and_issue_credentials(
            connection,
            email=payload.email,
            password=payload.password,
            totp_code=payload.totp_code,
            device_id=payload.device_id,
            challenge_id=payload.challenge_id,
            challenge_nonce=decode_nonce(payload.challenge_nonce),
            device_signature=_decode_signature(payload.device_signature),
            source_ip=_source_ip(request),
            redis=redis,
            rate_limit_secret=get_rate_limit_secret(),
            mfa_encryption_key=get_mfa_encryption_key(),
        )
        connection.commit()
    except (AdminLoginDenied, ValueError, TypeError):
        connection.rollback()
        raise HTTPException(
            status_code=401,
            detail="Invalid administrator credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except AdminLoginUnavailable:
        connection.rollback()
        raise HTTPException(status_code=503, detail="Authentication service unavailable")
    except Exception:
        connection.rollback()
        raise HTTPException(status_code=503, detail="Authentication service unavailable")
    return _credentials_response(credentials)


@router.post("/refresh/challenge")
def create_refresh_challenge(
    payload: RefreshChallengeRequest,
    request: Request,
    connection: Connection = Depends(get_database_connection),
    redis: RedisEvalClient = Depends(get_redis_client),
) -> dict[str, object]:
    """Issue a fresh device challenge bound to a live refresh session."""
    token = payload.refresh_token
    if not token.startswith("sd_rt_"):
        raise HTTPException(status_code=401, detail="Refresh credential rejected")
    try:
        digest = hashlib.sha256(token.encode("ascii")).digest()
    except UnicodeEncodeError:
        raise HTTPException(status_code=401, detail="Refresh credential rejected")
    source_ip = _source_ip(request)
    _throttle(
        redis, secret=get_rate_limit_secret(), source_ip=source_ip,
        identity=digest.hex(), scope="admin-refresh-challenge",
    )
    row = connection.execute(
        """
        SELECT s.admin_user_id, s.device_id, a.status
        FROM admin_sessions AS s
        JOIN admin_users AS a ON a.id = s.admin_user_id
        JOIN admin_devices AS d ON d.id = s.device_id
          AND d.admin_user_id = a.id AND d.revoked_at IS NULL
        WHERE s.refresh_token_hash = %s
          AND s.revoked_at IS NULL AND s.expires_at > now()
        """,
        (digest,),
    ).fetchone()
    if row is None or row[2] != "active":
        raise HTTPException(status_code=401, detail="Refresh credential rejected")
    try:
        challenge = issue_challenge(
            connection, admin_user_id=row[0], device_id=row[1], purpose="refresh"
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise HTTPException(status_code=503, detail="Authentication service unavailable")
    return _challenge_response(challenge)


@router.post("/refresh")
def refresh(
    payload: RefreshRequest,
    request: Request,
    connection: Connection = Depends(get_database_connection),
) -> dict[str, object]:
    """Rotate refresh credentials after fresh proof from the registered device."""
    try:
        nonce = decode_nonce(payload.challenge_nonce)
        signature = _decode_signature(payload.device_signature)
    except ValueError:
        raise HTTPException(status_code=401, detail="Refresh credential rejected")
    try:
        credentials = refresh_admin_credentials(
            connection,
            refresh_token=payload.refresh_token,
            challenge_id=payload.challenge_id,
            challenge_nonce=nonce,
            device_signature=signature,
            source_ip=_source_ip(request),
        )
        # Commit even on None: a replayed refresh token may have revoked its
        # entire family and that security response must persist.
        connection.commit()
    except Exception:
        connection.rollback()
        raise HTTPException(status_code=503, detail="Authentication service unavailable")
    if credentials is None:
        raise HTTPException(status_code=401, detail="Refresh credential rejected")
    return _credentials_response(credentials)


@router.post("/logout")
def logout(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    connection: Connection = Depends(get_database_connection),
) -> dict[str, bool]:
    """Revoke the current session; access is denied immediately after commit."""
    try:
        principal = require_admin_principal(connection, authorization=authorization)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=401,
            detail="Administrator authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    try:
        changed = logout_admin_session(
            connection,
            session_id=principal.session_id,
            admin_user_id=principal.admin_user_id,
            source_ip=_source_ip(request),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise HTTPException(status_code=503, detail="Authentication service unavailable")
    return {"revoked": changed}
