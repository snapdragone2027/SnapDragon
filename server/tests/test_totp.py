from datetime import datetime, timezone

import pyotp
import pytest

from app.security.totp import (
    build_totp_provisioning_uri,
    generate_totp_secret,
    verify_totp_code,
)

# 160-bit deterministic test-only secret (PyOTP enforces a 112-bit minimum).
TEST_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"


def test_generated_secret_is_valid_base32_and_provisioning_uri_is_usable():
    secret = generate_totp_secret()
    assert len(secret) >= 16
    uri = build_totp_provisioning_uri(secret, "admin@example.com")
    assert uri.startswith("otpauth://totp/")
    assert "issuer=SnapDragon" in uri


def test_verify_returns_the_exact_matched_counter():
    now = datetime.fromtimestamp(1_700_000_000, tz=timezone.utc)
    totp = pyotp.TOTP(TEST_SECRET, digits=6, interval=30)
    code = totp.at(now)

    matched = verify_totp_code(TEST_SECRET, code, now=now)
    assert matched == int(now.timestamp()) // 30


def test_verify_accepts_only_one_step_clock_skew():
    now = datetime.fromtimestamp(1_700_000_000, tz=timezone.utc)
    current_step = int(now.timestamp()) // 30
    totp = pyotp.TOTP(TEST_SECRET)
    prior_code = totp.generate_otp(current_step - 1)
    future_code = totp.generate_otp(current_step + 1)
    too_old_code = totp.generate_otp(current_step - 2)

    assert verify_totp_code(TEST_SECRET, prior_code, now=now) == current_step - 1
    assert verify_totp_code(TEST_SECRET, future_code, now=now) == current_step + 1
    assert verify_totp_code(TEST_SECRET, too_old_code, now=now) is None


@pytest.mark.parametrize("code", ["", "12345", "1234567", "１２３４５６", "abcdef", None])
def test_verify_rejects_malformed_codes(code):
    assert verify_totp_code(TEST_SECRET, code) is None


def test_provisioning_uri_rejects_empty_account_name():
    with pytest.raises(ValueError):
        build_totp_provisioning_uri(TEST_SECRET, " ")
