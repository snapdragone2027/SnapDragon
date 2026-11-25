from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

from app.security.device_proof import (
    DeviceKeyAlgorithm,
    build_device_proof_message,
    verify_device_proof,
)


def _pem(public_key):
    return public_key.public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )


@pytest.mark.parametrize("algorithm", ["Ed25519", "P-256"])
def test_valid_device_proof_verifies(algorithm):
    challenge_id, nonce, purpose = uuid4(), b"n" * 32, "login"
    message = build_device_proof_message(
        challenge_id=challenge_id, nonce=nonce, purpose=purpose
    )
    if algorithm == DeviceKeyAlgorithm.ED25519:
        private_key = ed25519.Ed25519PrivateKey.generate()
        signature = private_key.sign(message)
    else:
        private_key = ec.generate_private_key(ec.SECP256R1())
        signature = private_key.sign(message, ec.ECDSA(hashes.SHA256()))

    assert verify_device_proof(
        public_key_pem=_pem(private_key.public_key()),
        algorithm=algorithm,
        challenge_id=challenge_id,
        nonce=nonce,
        purpose=purpose,
        signature=signature,
    )


def test_proof_cannot_be_reused_for_another_challenge_or_purpose():
    private_key = ed25519.Ed25519PrivateKey.generate()
    challenge_id, nonce = uuid4(), b"x" * 32
    message = build_device_proof_message(
        challenge_id=challenge_id, nonce=nonce, purpose="login"
    )
    signature = private_key.sign(message)
    common = dict(
        public_key_pem=_pem(private_key.public_key()),
        algorithm="Ed25519",
        nonce=nonce,
        signature=signature,
    )
    assert not verify_device_proof(
        **common, challenge_id=uuid4(), purpose="login"
    )
    assert not verify_device_proof(
        **common, challenge_id=challenge_id, purpose="refresh"
    )


def test_rejects_wrong_key_type_curve_and_algorithm():
    ed_key = ed25519.Ed25519PrivateKey.generate()
    assert not verify_device_proof(
        public_key_pem=_pem(ed_key.public_key()),
        algorithm="P-256",
        challenge_id=uuid4(),
        nonce=b"z" * 32,
        purpose="login",
        signature=b"not-a-signature",
    )
    p384 = ec.generate_private_key(ec.SECP384R1())
    assert not verify_device_proof(
        public_key_pem=_pem(p384.public_key()),
        algorithm="P-256",
        challenge_id=uuid4(),
        nonce=b"z" * 32,
        purpose="login",
        signature=b"not-a-signature",
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"nonce": b"short", "purpose": "login"},
        {"nonce": b"x" * 32, "purpose": "unknown"},
    ],
)
def test_message_rejects_invalid_challenge_fields(kwargs):
    with pytest.raises(ValueError):
        build_device_proof_message(challenge_id=uuid4(), **kwargs)


def test_malformed_signature_fails_closed():
    private_key = ed25519.Ed25519PrivateKey.generate()
    assert not verify_device_proof(
        public_key_pem=_pem(private_key.public_key()),
        algorithm="Ed25519",
        challenge_id=uuid4(),
        nonce=b"a" * 32,
        purpose="login",
        signature=b"invalid",
    )
