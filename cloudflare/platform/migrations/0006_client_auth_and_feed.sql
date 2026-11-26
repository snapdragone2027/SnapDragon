-- Customer email-code authentication and client session lifecycle.
CREATE TABLE IF NOT EXISTS platform_client_auth_challenges (
  challenge_id TEXT PRIMARY KEY,
  email TEXT NOT NULL COLLATE NOCASE,
  display_name TEXT,
  code_hash TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 5),
  ip_hash TEXT,
  consumed_at TEXT,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_client_challenge_email_created
  ON platform_client_auth_challenges(email, created_at DESC);
CREATE TABLE IF NOT EXISTS platform_client_sessions (
  session_id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES platform_app_users(user_id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  expires_at TEXT NOT NULL,
  revoked_at TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  last_seen_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_client_sessions_user
  ON platform_client_sessions(user_id, expires_at DESC);
ALTER TABLE platform_notifications ADD COLUMN target_user_id TEXT REFERENCES platform_app_users(user_id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS idx_client_notifications_feed
  ON platform_notifications(status, scheduled_at, target_user_id);
CREATE TABLE IF NOT EXISTS platform_notification_reads (
  notification_id TEXT NOT NULL REFERENCES platform_notifications(notification_id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES platform_app_users(user_id) ON DELETE CASCADE,
  read_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  PRIMARY KEY(notification_id,user_id)
);
