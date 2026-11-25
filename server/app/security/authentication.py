"""HTTP bearer authentication helpers for protected administrator routes.

Route handlers must inject a request-scoped PostgreSQL connection and call
`require_admin_principal`. The opaque token is checked against the live session,
account, and trusted-device state on every request.
"""
from __future__ import annotations

from psycopg import Connection

from app.security.access_tokens import AccessPrincipal, authenticate_access_token


class AuthenticationError(Exception):
    """Raised when an administrator bearer credential is absent or invalid."""


def extract_bearer_token(authorization: str | None) -> str:
    """Parse exactly one RFC-style Bearer credential; reject ambiguous headers."""
    if not isinstance(authorization, str):
        raise AuthenticationError("missing bearer credential")
    scheme, separator, credential = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer":
        raise AuthenticationError("invalid authorization scheme")
    if not credential or credential.strip() != credential:
        raise AuthenticationError("malformed bearer credential")
    if any(char.isspace() for char in credential):
        raise AuthenticationError("malformed bearer credential")
    return credential


def require_admin_principal(
    connection: Connection,
    *,
    authorization: str | None,
) -> AccessPrincipal:
    """Authenticate a request and return its live administrator principal."""
    token = extract_bearer_token(authorization)
    principal = authenticate_access_token(connection, token=token)
    if principal is None:
        raise AuthenticationError("invalid or expired bearer credential")
    return principal
