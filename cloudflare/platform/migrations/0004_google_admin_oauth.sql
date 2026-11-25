-- Google OpenID Connect sign-in for the SnapDragon Cloud administrator.
ALTER TABLE platform_admins ADD COLUMN google_sub TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS idx_platform_admins_google_sub
  ON platform_admins(google_sub) WHERE google_sub IS NOT NULL;

CREATE TABLE IF NOT EXISTS platform_google_oauth_states (
  state_hash TEXT PRIMARY KEY,
  nonce_hash TEXT NOT NULL,
  pkce_verifier TEXT NOT NULL,
  email TEXT NOT NULL COLLATE NOCASE,
  expires_at TEXT NOT NULL,
  consumed_at TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE INDEX IF NOT EXISTS idx_platform_google_oauth_states_expiry
  ON platform_google_oauth_states(expires_at);
