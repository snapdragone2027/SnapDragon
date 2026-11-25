from uuid import uuid4

import pytest

from app.security.mfa_encryption import decrypt_totp_secret, encrypt_totp_secret


def test_totp_secret_round_trips_with_aes_gcm():
    key = b"k" * 32
    admin_id = uuid4()
    ciphertext = encrypt_totp_secret(
        secret="JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP",
        key=key,
        admin_user_id=admin_id,
    )
    assert ciphertext[0] == 1
    assert decrypt_totp_secret(
        ciphertext=ciphertext,
        key=key,
        admin_user_id=admin_id,
    ) == "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"


def test_totp_ciphertext_is_bound_to_admin_identity():
    key = b"k" * 32
    ciphertext = encrypt_totp_secret(
        secret="JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP",
        key=key,
        admin_user_id=uuid4(),
    )
    with pytest.raises(ValueError, match="authentication failed"):
        decrypt_totp_secret(
            ciphertext=ciphertext,
            key=key,
            admin_user_id=uuid4(),
        )


def test_totp_ciphertext_rejects_wrong_key_and_tampering():
    admin_id = uuid4()
    ciphertext = encrypt_totp_secret(
        secret="JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP",
        key=b"a" * 32,
        admin_user_id=admin_id,
    )
    with pytest.raises(ValueError, match="authentication failed"):
        decrypt_totp_secret(
            ciphertext=ciphertext,
            key=b"b" * 32,
            admin_user_id=admin_id,
        )

    tampered = ciphertext[:-1] + bytes([ciphertext[-1] ^ 1])
    with pytest.raises(ValueError, match="authentication failed"):
        decrypt_totp_secret(
            ciphertext=tampered,
            key=b"a" * 32,
            admin_user_id=admin_id,
        )


@pytest.mark.parametrize(
    "ciphertext",
    [b"", b"\x02" + b"x" * 40, b"\x01short"],
)
def test_totp_ciphertext_rejects_malformed_or_unknown_version(ciphertext):
    with pytest.raises(ValueError):
        decrypt_totp_secret(
            ciphertext=ciphertext,
            key=b"k" * 32,
            admin_user_id=uuid4(),
        )


def test_totp_encryption_rejects_invalid_inputs():
    with pytest.raises(ValueError, match="32 bytes"):
        encrypt_totp_secret(
            secret="SECRET",
            key=b"short",
            admin_user_id=uuid4(),
        )
    with pytest.raises(ValueError, match="ASCII"):
        encrypt_totp_secret(
            secret="غير صالح",
            key=b"k" * 32,
            admin_user_id=uuid4(),
        )
