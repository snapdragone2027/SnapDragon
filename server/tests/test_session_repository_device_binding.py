from datetime import datetime, timezone
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.security.session_repository import create_session


def test_create_session_requires_a_registered_device():
    connection = MagicMock()

    with pytest.raises(TypeError, match="device_id must be a UUID"):
        create_session(
            connection,
            admin_user_id=uuid4(),
            device_id=None,
            token_hash=b"h" * 32,
            expires_at=datetime.now(timezone.utc),
        )

    connection.execute.assert_not_called()


def test_create_session_binds_session_to_active_admin_and_device():
    connection = MagicMock()
    connection.execute.return_value.fetchone.return_value = (uuid4(),)
    admin_id = uuid4()
    device_id = uuid4()

    session_id = create_session(
        connection,
        admin_user_id=admin_id,
        device_id=device_id,
        token_hash=b"h" * 32,
        expires_at=datetime.now(timezone.utc),
    )

    assert session_id is not None
    first_sql, first_params = connection.execute.call_args_list[0].args
    assert "JOIN admin_devices" in first_sql
    assert "d.revoked_at IS NULL" in first_sql
    assert first_params == (device_id, admin_id)
    assert connection.execute.call_count == 2
