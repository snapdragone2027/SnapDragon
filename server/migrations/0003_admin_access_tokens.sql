-- Short-lived opaque access tokens are stored only as SHA-256 digests.
-- A token is valid only while its parent admin session and device remain active.
BEGIN;

CREATE TABLE admin_access_tokens (
    id UUID PRIMARY KEY,
    session_id UUID NOT NULL REFERENCES admin_sessions(id) ON DELETE CASCADE,
    token_hash BYTEA NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    CHECK (octet_length(token_hash) = 32),
    CHECK (expires_at > created_at)
);

CREATE INDEX admin_access_tokens_live_idx
    ON admin_access_tokens(session_id, expires_at);

COMMIT;
