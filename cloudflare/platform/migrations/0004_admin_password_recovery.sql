-- One-time, short-lived administrator password reset challenges.
-- The earlier 0002 filename collided with the login-throttle migration sequence
-- and was never applied to the production D1 database.
CREATE TABLE IF NOT EXISTS platform_password_reset_challenges (
  challenge_id TEXT PRIMARY KEY,
  admin_id TEXT NOT NULL REFERENCES platform_admins(admin_id) ON DELETE CASCADE,
  code_hash TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0 AND attempts <= 5),
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  expires_at TEXT NOT NULL,
  consumed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_platform_password_reset_admin
  ON platform_password_reset_challenges(admin_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_platform_password_reset_expiry
  ON platform_password_reset_challenges(expires_at);
