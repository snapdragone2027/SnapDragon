-- Temporary encrypted TOTP enrollment material, separate from active MFA.
-- Pending values expire after ten minutes and are promoted only after proof.
BEGIN;

ALTER TABLE admin_mfa
    ADD COLUMN pending_totp_secret_ciphertext BYTEA,
    ADD COLUMN pending_totp_expires_at TIMESTAMPTZ;

ALTER TABLE admin_mfa
    ADD CONSTRAINT admin_mfa_pending_totp_pair_check
    CHECK (
        (pending_totp_secret_ciphertext IS NULL AND pending_totp_expires_at IS NULL)
        OR
        (pending_totp_secret_ciphertext IS NOT NULL AND pending_totp_expires_at IS NOT NULL)
    );

ALTER TABLE admin_mfa
    ADD CONSTRAINT admin_mfa_pending_totp_ciphertext_check
    CHECK (
        pending_totp_secret_ciphertext IS NULL
        OR octet_length(pending_totp_secret_ciphertext) >= 29
    );

COMMIT;
