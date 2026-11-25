# Database migrations

Migrations are ordered SQL files and are applied once, in ascending filename order, by a controlled deployment identity. The ordered chain is `0001_admin_foundation.sql`, `0002_totp_enrollment_staging.sql`, `0003_admin_access_tokens.sql`, then `0004_admin_enrollment_invitations.sql`. Each migration has a unique sequence number; do not apply a migration out of order.

## Initial schema

The schema creates administrator identity and MFA state, recovery-code hashes, registered device public keys, refresh-session families, one-time challenges, an append-only audit event table, short-lived access-token digests, and email-scoped one-time enrollment invitations.

Important invariants:
- Both human administrators use individual accounts with the same `platform_admin` role. No shared login is represented.
- No administrator accounts, invitation tokens, or production credentials are inserted by migrations.
- Enrollment invitations are scoped to a normalized email, expire, are single-use, and store only a SHA-256 token digest. The initial bootstrap invitation must be created by a controlled operator outside the public API; no self-service administrator signup is permitted.
- Passwords are stored only as password-hashing-library output (Argon2id parameters are set by application policy).
- TOTP secrets are ciphertext only; encryption keys belong in a secret manager/KMS, never in PostgreSQL or either APK.
- Refresh tokens, recovery codes, and challenge nonces are stored as SHA-256 hashes of high-entropy random values, never as plaintext.
- Device records contain public keys only. Private keys remain in Android Keystore.
- The audit trigger rejects ordinary UPDATE and DELETE statements. Production grants must also deny UPDATE, DELETE, and TRUNCATE on this table to the runtime role; the migration owner/superuser remains capable of bypassing database controls.

## Apply in a controlled environment

Review the SQL, take a verified backup, then apply it using a dedicated migration identity with schema ownership:

```sh
for migration in migrations/[0-9][0-9][0-9][0-9]_*.sql; do
  psql "$SNAPDRAGON_MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 -f "$migration"
done
```

The runtime API identity must not own the schema or migration objects. Grant only the minimum required table and sequence privileges after the application query layer is implemented and reviewed.

## Not yet implemented

These migrations are a schema foundation, not a working enrollment or login system. Invitation issuance/consumption services, device enrollment, HTTP authentication endpoints, complete MFA verification flows, session rotation/revocation handlers, route-level authorization, and production database/secret-manager provisioning still require implementation and testing. Do not deploy it as a public admin service or create the two administrator accounts until those controls are implemented and tested.
