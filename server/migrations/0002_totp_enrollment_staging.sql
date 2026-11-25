-- Add a short-lived encrypted staging slot for TOTP enrollment.
-- Existing active MFA records remain valid; no plaintext secret is stored.
BEGIN;

ALTER TABLE admin_mfa
    DROP CONSTRAINT admin_mfa_check;

ALTER TABLE admin_mfa
    ADD COLUMN pending_totp_secret_ciphertext BYTEA,
    ADD COLUMN pending_totp_expires_at TIMESTAMPTZ;

ALTER TABLE admin_mfa
    ADD CONSTRAINT admin_mfa_active_secret_consistency CHECK (
        (totp_enabled_at IS NULL AND totp_secret_ciphertext IS NULL)
        OR
        (totp_enabled_at IS NOT NULL AND totp_secret_ciphertext IS NOT NULL)
    ),
    ADD CONSTRAINT admin_mfa_pending_consistency CHECK (
        (pending_totp_secret_ciphertext IS NULL AND pending_totp_expires_at IS NULL)
        OR
        (pending_totp_secret_ciphertext IS NOT NULL AND pending_totp_expires_at IS NOT NULL)
    ),
    ADD CONSTRAINT admin_mfa_pending_not_active CHECK (
        pending_totp_secret_ciphertext IS NULL OR totp_enabled_at IS NULL
    );

COMMIT;
