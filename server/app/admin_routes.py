"""Minimal protected administrator identity endpoint."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status
from psycopg import Connection

from app.database import get_database_connection
from app.security.authentication import AuthenticationError, require_admin_principal

router = APIRouter(prefix="/admin", tags=["administrator"])


@router.get("/me")
def read_admin_identity(
    authorization: str | None = Header(default=None, alias="Authorization"),
    connection: Connection = Depends(get_database_connection),
) -> dict[str, str]:
    """Return the identity bound to a live access token; expose no secrets."""
    try:
        principal = require_admin_principal(
            connection, authorization=authorization
        )
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    return {
        "admin_user_id": str(principal.admin_user_id),
        "session_id": str(principal.session_id),
        "device_id": str(principal.device_id),
        "role": "platform_admin",
    }
