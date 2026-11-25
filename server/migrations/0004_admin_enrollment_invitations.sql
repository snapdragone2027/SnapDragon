-- One-time, email-scoped invitations for controlled administrator enrollment.
-- Store only a SHA-256 digest of a high-entropy invitation token.
-- Initial bootstrap invitations may be inserted by a controlled operator (created_by_admin_user_id NULL).
BEGIN;

CREATE TABLE admin_enrollment_invitations (
    id UUID PRIMARY KEY,
    email_normalized VARCHAR(320) NOT NULL,
    token_hash BYTEA NOT NULL UNIQUE,
    created_by_admin_user_id UUID REFERENCES admin_users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ,
    CHECK (email_normalized = lower(btrim(email_normalized))),
    CHECK (length(email_normalized) BETWEEN 3 AND 320),
    CHECK (octet_length(token_hash) = 32),
    CHECK (expires_at > created_at),
    CHECK (consumed_at IS NULL OR consumed_at >= created_at)
);

CREATE INDEX admin_enrollment_invitations_email_live_idx
    ON admin_enrollment_invitations(email_normalized, expires_at)
    WHERE consumed_at IS NULL;
CREATE INDEX admin_enrollment_invitations_expiry_idx
    ON admin_enrollment_invitations(expires_at)
    WHERE consumed_at IS NULL;

COMMIT;
