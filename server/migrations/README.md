# Database migrations

Migrations are ordered SQL files and are applied once, in ascending filename order, by a controlled deployment identity. The ordered chain is `0001_admin_foundation.sql`, `0002_totp_enrollment_staging.sql`, then `0003_admin_access_tokens.sql`. Each migration has a unique sequence number; do not apply a migration out of order.

## Initial schema

The initial schema creates the administrator identity, MFA state, single-use recovery-code hashes, registered device public keys, refresh-session families, one-time challenges, and an append-only audit event table.

Important invariants:
- Both human administrators use individual accounts with the same `platform_admin` role. No shared login is represented.
- No administrator accounts or production credentials are inserted by migrations.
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

This migration is a schema foundation, not a working login system. There are no authentication endpoints, MFA verification flows, session rotation/revocation handlers, device proof-of-possession verification, authorization middleware, audit writer, or production database connection yet. Do not deploy it as a public admin service or create the two administrator accounts until those controls are implemented and tested.
