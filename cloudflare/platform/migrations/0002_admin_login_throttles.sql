-- Authentication abuse controls for the independent control plane.
-- Store keyed digests only; never store raw email addresses or IP addresses here.
CREATE TABLE IF NOT EXISTS platform_login_throttles (
  throttle_key TEXT PRIMARY KEY,
  failure_count INTEGER NOT NULL DEFAULT 0 CHECK (failure_count >= 0),
  window_started_at TEXT NOT NULL,
  blocked_until TEXT,
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_platform_login_throttles_blocked
  ON platform_login_throttles(blocked_until);
