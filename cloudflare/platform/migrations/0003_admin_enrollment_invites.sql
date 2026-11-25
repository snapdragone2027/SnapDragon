-- Single-use administrator enrollment invitations.
-- Only a cryptographic hash of each random invitation token is stored.
CREATE TABLE IF NOT EXISTS platform_admin_invites (
  invite_id TEXT PRIMARY KEY,
  token_hash TEXT NOT NULL UNIQUE,
  email TEXT NOT NULL COLLATE NOCASE,
  created_by TEXT REFERENCES platform_admins(admin_id) ON DELETE SET NULL,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  expires_at TEXT NOT NULL,
  consumed_at TEXT,
  revoked_at TEXT,
  CHECK (consumed_at IS NULL OR revoked_at IS NULL)
);
CREATE INDEX IF NOT EXISTS idx_platform_admin_invites_email ON platform_admin_invites(email, expires_at);
CREATE INDEX IF NOT EXISTS idx_platform_admin_invites_expiry ON platform_admin_invites(expires_at);
