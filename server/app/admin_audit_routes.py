"""Read-only, authenticated administrator audit history."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from psycopg import Connection

from app.database import get_database_connection
from app.security.authentication import AuthenticationError, require_admin_principal

router = APIRouter(prefix="/admin/audit", tags=["administrator-audit"])


@router.get("")
def list_audit_events(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10000),
    authorization: str | None = Header(default=None, alias="Authorization"),
    connection: Connection = Depends(get_database_connection),
) -> dict[str, object]:
    """Return a bounded page of audit metadata; never expose IPs or event details."""
    try:
        require_admin_principal(connection, authorization=authorization)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    rows = connection.execute(
        """
        SELECT event_id, actor_admin_user_id, action, resource_type,
               resource_id, outcome, occurred_at
        FROM admin_audit_events
        ORDER BY occurred_at DESC, id DESC
        LIMIT %s OFFSET %s
        """,
        (limit, offset),
    ).fetchall()

    events = [
        {
            "event_id": str(row[0]),
            "actor_admin_user_id": str(row[1]) if row[1] is not None else None,
            "action": row[2],
            "resource_type": row[3],
            "resource_id": row[4],
            "outcome": row[5],
            "occurred_at": row[6].isoformat(),
        }
        for row in rows
    ]
    return {"events": events, "limit": limit, "offset": offset}
