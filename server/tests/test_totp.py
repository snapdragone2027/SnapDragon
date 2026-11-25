from datetime import datetime, timezone

import pyotp
import pytest

from app.security.totp import (
    build_totp_provisioning_uri,
    generate_totp_secret,
    verify_totp_code,
)


def test_generated_secret_is_valid_base32_and_provisioning_uri_is_usable():
    secret = generate_totp_secret()
    assert len(secret) >= 16
    uri = build_totp_provisioning_uri(secret, "admin@example.com")
    assert uri.startswith("otpauth://totp/")
    assert "issuer=SnapDragon" in uri


def test_verify_returns_the_exact_matched_counter():
    secret = "JBSWY3DPEHPK3PXP"
    now = datetime.fromtimestamp(1_700_000_000, tz=timezone.utc)
    totp = pyotp.TOTP(secret, digits=6, interval=30)
    code = totp.at(now)

    matched = verify_totp_code(secret, code, now=now)
    assert matched == int(now.timestamp()) // 30


def test_verify_accepts_only_one_step_clock_skew():
    secret = "JBSWY3DPEHPK3PXP"
    now = datetime.fromtimestamp(1_700_000_000, tz=timezone.utc)
    current_step = int(now.timestamp()) // 30
    prior_code = pyotp.TOTP(secret).generate_otp(current_step - 1)
    future_code = pyotp.TOTP(secret).generate_otp(current_step + 1)
    too_old_code = pyotp.TOTP(secret).generate_otp(current_step - 2)

    assert verify_totp_code(secret, prior_code, now=now) == current_step - 1
    assert verify_totp_code(secret, future_code, now=now) == current_step + 1
    assert verify_totp_code(secret, too_old_code, now=now) is None


@pytest.mark.parametrize("code", ["", "12345", "1234567", "１２３４５６", "abcdef", None])
def test_verify_rejects_malformed_codes(code):
    assert verify_totp_code("JBSWY3DPEHPK3PXP", code) is None


def test_provisioning_uri_rejects_empty_account_name():
    with pytest.raises(ValueError):
        build_totp_provisioning_uri("JBSWY3DPEHPK3PXP", " ")
