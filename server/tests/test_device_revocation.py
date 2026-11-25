from uuid import uuid4

from app.security.device_revocation import revoke_admin_device


class Result:
    def __init__(self, row=None):
        self.row = row
    def fetchone(self):
        return self.row


class Connection:
    def __init__(self, rows):
        self.rows = list(rows)
        self.calls = []
    def execute(self, query, params):
        self.calls.append((query, params))
        return Result(self.rows.pop(0) if self.rows else None)


def test_revokes_device_sessions_and_writes_audit_event(monkeypatch):
    actor, target, device = uuid4(), uuid4(), uuid4()
    audits = []
    monkeypatch.setattr(
        "app.security.device_revocation.record_admin_audit_event",
        lambda connection, **kwargs: audits.append(kwargs),
    )
    connection = Connection([(device,), (device,)])
    assert revoke_admin_device(
        connection, actor_admin_user_id=actor,
        target_admin_user_id=target, device_id=device,
        source_ip="192.0.2.10",
    ) is True
    assert len(connection.calls) == 3
    assert "actor.status = 'active'" in connection.calls[0][0]
    assert "UPDATE admin_devices" in connection.calls[1][0]
    assert "UPDATE admin_sessions" in connection.calls[2][0]
    assert connection.calls[2][1] == (device, target)
    assert audits[0]["action"] == "admin.device.revoked"
    assert audits[0]["actor_admin_user_id"] == actor


def test_does_not_revoke_device_when_actor_inactive_or_device_missing(monkeypatch):
    actor, target, device = uuid4(), uuid4(), uuid4()
    audits = []
    monkeypatch.setattr(
        "app.security.device_revocation.record_admin_audit_event",
        lambda connection, **kwargs: audits.append(kwargs),
    )
    connection = Connection([None])
    assert revoke_admin_device(
        connection, actor_admin_user_id=actor,
        target_admin_user_id=target, device_id=device,
    ) is False
    assert len(connection.calls) == 1
    assert audits == []
