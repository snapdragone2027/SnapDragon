"""Append-only PostgreSQL audit event writer for administrator security actions."""
from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from psycopg import Connection
from psycopg.types.json import Jsonb

_OUTCOMES = frozenset({"success", "denied", "failure"})


def record_admin_audit_event(
    connection: Connection,
    *,
    action: str,
    resource_type: str,
    outcome: str,
    actor_admin_user_id: UUID | None = None,
    resource_id: str | None = None,
    request_id: UUID | None = None,
    source_ip: str | None = None,
    details: dict[str, Any] | None = None,
) -> UUID:
    """Append one event; caller owns transaction and must never log credentials.

    Details are deliberately restricted to a JSON object. Callers must not put
    passwords, TOTP values/secrets, recovery codes, tokens, signatures or keys here.
    """
    if not isinstance(action, str) or not action.strip() or len(action) > 128:
        raise ValueError("action must be a non-empty string of at most 128 characters")
    if not isinstance(resource_type, str) or not resource_type.strip() or len(resource_type) > 128:
        raise ValueError("resource_type must be a non-empty string of at most 128 characters")
    if outcome not in _OUTCOMES:
        raise ValueError("unsupported audit outcome")
    if actor_admin_user_id is not None and not isinstance(actor_admin_user_id, UUID):
        raise TypeError("actor_admin_user_id must be a UUID or None")
    if request_id is not None and not isinstance(request_id, UUID):
        raise TypeError("request_id must be a UUID or None")
    if resource_id is not None and (not isinstance(resource_id, str) or len(resource_id) > 256):
        raise ValueError("resource_id must be a string of at most 256 characters")
    if source_ip is not None and not isinstance(source_ip, str):
        raise TypeError("source_ip must be a string or None")
    if details is None:
        details = {}
    if not isinstance(details, dict):
        raise TypeError("details must be a JSON object")

    event_id = uuid4()
    connection.execute(
        """
        INSERT INTO admin_audit_events (
            event_id, actor_admin_user_id, action, resource_type, resource_id,
            outcome, request_id, source_ip, details
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            event_id, actor_admin_user_id, action.strip(), resource_type.strip(),
            resource_id, outcome, request_id, source_ip, Jsonb(details),
        ),
    )
    return event_id
