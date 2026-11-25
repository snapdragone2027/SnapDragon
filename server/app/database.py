"""Request-scoped PostgreSQL connections for the SnapDragon API.

The database URL is supplied only by the server runtime environment. It must
never be embedded in an Android package or committed to the repository.
"""
from __future__ import annotations

import os
from collections.abc import Generator

import psycopg
from fastapi import HTTPException, status


def get_database_connection() -> Generator[psycopg.Connection, None, None]:
    """Yield one connection per request; fail closed when DB config is absent."""
    database_url = os.getenv("SNAPDRAGON_DATABASE_URL", "").strip()
    if not database_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database service is not configured",
        )

    try:
        connection = psycopg.connect(database_url, connect_timeout=5)
    except psycopg.Error as exc:
        # Do not expose DSNs, hostnames, credentials, or driver diagnostics.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database service is unavailable",
        ) from exc

    try:
        yield connection
    finally:
        connection.close()
