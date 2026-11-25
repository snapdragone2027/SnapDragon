# Administrator device challenges

The challenge repository in `server/app/security/challenge_repository.py` provides
short-lived, one-use nonces bound to an administrator, a registered device, and
one of the allowed purposes (`login`, `refresh`, or `sensitive_action`).

## Required verification order

1. Issue a challenge only for an active administrator and a non-revoked device.
2. Return the raw 32-byte nonce to the device once; the database stores only its
   SHA-256 digest.
3. Build the signed message with
   `build_device_proof_message(challenge_id, nonce, purpose)` and verify it
   against the registered device public key using `verify_device_proof`.
4. Only after the signature is valid, call `consume_challenge` in the same
   database transaction used by the caller's authenticated operation.
5. Commit the transaction. A second attempt, wrong identity, wrong purpose,
   wrong nonce, expired challenge, or revoked device must be rejected.

Do not consume a challenge before signature verification: otherwise an
unauthenticated party could burn a valid challenge and cause denial of service.
The repository functions do not issue access or refresh tokens and do not expose
HTTP endpoints; those belong in the later authentication service layer.

The default challenge lifetime is 120 seconds. Callers may choose 30–300
seconds. The caller owns transaction boundaries and must roll back on failure.
