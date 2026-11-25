"""Tests for the fail-closed request-scoped database dependency."""

from unittest.mock import MagicMock

import psycopg
import pytest
from fastapi import HTTPException

from app.database import get_database_connection


def test_database_dependency_fails_when_url_is_missing(monkeypatch):
    monkeypatch.delenv("SNAPDRAGON_DATABASE_URL", raising=False)

    with pytest.raises(HTTPException) as error:
        next(get_database_connection())

    assert error.value.status_code == 503
    assert error.value.detail == "Database service is not configured"


def test_database_dependency_hides_connection_errors(monkeypatch):
    monkeypatch.setenv("SNAPDRAGON_DATABASE_URL", "postgresql://private.invalid/secret")
    monkeypatch.setattr(
        "app.database.psycopg.connect",
        MagicMock(side_effect=psycopg.OperationalError("sensitive driver detail")),
    )

    with pytest.raises(HTTPException) as error:
        next(get_database_connection())

    assert error.value.status_code == 503
    assert error.value.detail == "Database service is unavailable"
    assert "sensitive" not in error.value.detail
    assert "private.invalid" not in error.value.detail


def test_database_dependency_closes_connection(monkeypatch):
    connection = MagicMock()
    monkeypatch.setenv("SNAPDRAGON_DATABASE_URL", "postgresql://localhost/test")
    monkeypatch.setattr("app.database.psycopg.connect", MagicMock(return_value=connection))

    dependency = get_database_connection()
    assert next(dependency) is connection
    with pytest.raises(StopIteration):
        next(dependency)

    connection.close.assert_called_once_with()
