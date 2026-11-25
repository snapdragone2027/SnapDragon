from datetime import datetime, timezone
from uuid import uuid4

from app.security import admin_enrollment


def test_redeem_invitation_creates_pending_admin_and_audits_without_token(monkeypatch):
    invitation_id = uuid4()
    admin_id = uuid4()
    token = "sd_inv_do_not_log_this"
    calls = []

    class Invitation:
        id = invitation_id
        email = "first@example.com"

    class Admin:
        id = admin_id
        email = "first@example.com"
        status = "pending"

    def consume(connection, *, token):
        calls.append(("consume", token))
        return Invitation()

    def create(connection, *, email, password_hash):
        calls.append(("create", email, password_hash))
        return Admin()

    def audit(connection, **kwargs):
        calls.append(("audit", kwargs))
        return uuid4()

    monkeypatch.setattr(admin_enrollment, "consume_enrollment_invitation", consume)
    monkeypatch.setattr(admin_enrollment, "create_admin_user", create)
    monkeypatch.setattr(admin_enrollment, "record_admin_audit_event", audit)

    result = admin_enrollment.redeem_admin_invitation(
        object(),
        invitation_token=token,
        password_hash="$argon2id$encoded",
        source_ip="192.0.2.10",
    )

    assert result.id == admin_id
    assert result.status == "pending"
    assert calls[0] == ("consume", token)
    assert calls[1] == ("create", "first@example.com", "$argon2id$encoded")
    audit_call = calls[2][1]
    assert audit_call["action"] == "admin.enrollment.invitation_redeemed"
    assert audit_call["details"] == {"invitation_id": str(invitation_id)}
    assert token not in repr(audit_call)


def test_redeem_invalid_invitation_does_not_create_account_or_audit(monkeypatch):
    calls = []
    monkeypatch.setattr(
        admin_enrollment,
        "consume_enrollment_invitation",
        lambda connection, *, token: None,
    )
    monkeypatch.setattr(
        admin_enrollment,
        "create_admin_user",
        lambda *args, **kwargs: calls.append("create"),
    )
    monkeypatch.setattr(
        admin_enrollment,
        "record_admin_audit_event",
        lambda *args, **kwargs: calls.append("audit"),
    )

    result = admin_enrollment.redeem_admin_invitation(
        object(),
        invitation_token="invalid",
        password_hash="$argon2id$encoded",
    )

    assert result is None
    assert calls == []
