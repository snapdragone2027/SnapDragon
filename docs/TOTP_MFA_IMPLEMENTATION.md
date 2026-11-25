# Administrator TOTP MFA implementation

## Implemented primitives

- TOTP secrets are generated with the maintained `pyotp` library.
- Enrollment provisioning URIs use the `SnapDragon` issuer.
- Verification accepts six ASCII digits and a maximum clock window of one 30-second step in either direction.
- Successful verification returns the exact matched time-step counter. It does not authenticate a user by itself.

## Mandatory integration gates

1. Encrypt the generated secret with authenticated encryption backed by an external KMS/secret manager key before writing it to `admin_mfa.totp_secret_ciphertext`. Do not store plaintext secrets, put encryption keys in source control, or log provisioning URIs.
2. Show the provisioning URI/QR only during an authenticated, short-lived enrollment ceremony. Require the first valid code before setting `totp_enabled_at`.
3. After code verification, consume the returned counter atomically in the same database transaction before issuing a session. The update must be equivalent to:

   ```sql
   UPDATE admin_mfa
      SET last_accepted_totp_step = %(matched_step)s
    WHERE admin_user_id = %(admin_user_id)s
      AND totp_enabled_at IS NOT NULL
      AND (last_accepted_totp_step IS NULL
           OR last_accepted_totp_step < %(matched_step)s)
   RETURNING admin_user_id;
   ```

   Treat zero returned rows as rejected/replayed. This conditional update is the replay barrier; an in-memory check is not sufficient.
4. Rate-limit failed MFA attempts using shared server-side counters, and record outcomes in the append-only audit log without recording codes or secrets.
5. Recovery codes must be single-use, stored only as hashes, and require the same server-side atomic consume pattern.

## Not yet implemented

No enrollment/login routes, ciphertext adapter, KMS integration, TOTP repository consume method, recovery-code flow, sessions, or production administrator accounts are created by these primitives. Do not enable admin login until those gates and PostgreSQL concurrency tests are complete.
